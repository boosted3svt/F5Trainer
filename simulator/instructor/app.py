"""Server-rendered instructor forms for a single local training installation."""
import base64
import fcntl
import html
import json
import os
import re
import secrets
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlencode

from simulator.appliance import open_repository
from simulator.cli.parser import CommandError
from simulator.engine.state import ObjectKey, StateError
from simulator.modules.cm import pair
from simulator.training import control, live
from simulator.instructor import dashboard, builder, network_map
from simulator.training.scenario import load_scenario, unique_keys

PAGES = ("Exercise", "Network-map", "Builder", "Scenarios", "Checkpoints", "Review")
LIMIT = 1024 * 1024
STYLE = "\n".join(Path(__file__).with_name(name).read_text() for name in ("style.css", "network_map.css"))


def esc(value):
    return html.escape(str(value), quote=True)


def named_file(directory, name, suffix):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name):
        raise ValueError("Use up to 64 letters, digits, hyphens or underscores for the name.")
    return directory / (name + suffix)


def select(label, name, values, selected=None):
    options = "".join(f'<option value="{esc(k)}" {"selected" if k == selected else ""}>{esc(v)}</option>'
                      for k, v in values)
    return f'<label>{esc(label)}<select name="{name}">{options}</select></label>'


def field(label, name, kind="text", value="", required=False):
    return (f'<label>{esc(label)}<input type="{kind}" name="{name}" value="{esc(value)}" '
            f'{"required" if required else ""}></label>')


@contextmanager
def replace_world(root):
    with (root / "session.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise StateError("End the trainee SSH session, then click Start scenario or Restore checkpoint again. Refreshing this page does not apply the change.") from error
        yield


class Instructor:
    def __init__(self, root, library, password="admin"):
        self.root, self.library = Path(root), Path(library)
        if not password:
            raise ValueError("Instructor password required")
        self.auth = b"Basic " + base64.b64encode(("admin:" + password).encode())
        self.csrf = secrets.token_urlsafe(32)
        self.db = self.root / "world/exercise.sqlite"
        self.custom = self.root / "instructor/scenarios"
        self.checkpoints = self.root / "instructor/checkpoints"
        for folder in (self.custom, self.checkpoints):
            folder.mkdir(parents=True, exist_ok=True)

    def scenarios(self):
        return {p.stem: p for folder in (self.library, self.custom) for p in sorted(folder.glob("*.json"))}

    def act(self, repo, data, device):
        action = data["action"]
        if action in ("launch", "restore"):
            with replace_world(self.db.parent):
                if action == "restore":
                    repo.restore_checkpoint(named_file(self.checkpoints, data["checkpoint"], ".sqlite"))
                else:
                    with TemporaryDirectory(dir=self.custom) as tmp:
                        staged = load_scenario(Path(tmp) / "world", self.scenarios()[data["scenario"]])
                        repo.restore_checkpoint(staged.path)
                        with repo.edit("appliance") as edit:
                            state = edit.runtime()
                            state.facts["instructor-scenario"] = data["scenario"]
                            edit.set_runtime(state, changed=[])
            live.initialize(repo)
            return "Exercise restored" if action == "restore" else "Scenario started at 0s with its initial health and scheduled events restored"
        if action in ("wizard-save","wizard-start"):
            document = builder.build(json.loads(data["draft"],object_pairs_hook=unique_keys))
            name = document["id"]
            target = named_file(self.custom,name,".json")
            if name in self.scenarios():
                raise ValueError("Choose a new scenario name.")
            with TemporaryDirectory(dir=self.custom) as tmp:
                draft = Path(tmp)/"draft.json"
                draft.write_text(json.dumps(document,indent=2))
                load_scenario(Path(tmp)/"verify.sqlite",draft)
                if action == "wizard-start":
                    # Reserve the replacement before publishing the authored scenario.
                    published = False
                    try:
                        with replace_world(self.db.parent), repo.command():
                            repo.restore_checkpoint(Path(tmp)/"verify.sqlite")
                            live.initialize(repo)
                            os.link(draft,target)
                            published = True
                    except BaseException:
                        if published:
                            target.unlink()
                        raise
                else:
                    os.link(draft,target)
            return "Scenario saved and started" if action=="wizard-start" else "Scenario saved"
        if action == "author":
            name = data["name"]
            target = named_file(self.custom, name, ".json")
            if name in self.scenarios():
                raise ValueError("Choose a new scenario name.")
            document = json.loads(data["document"], object_pairs_hook=unique_keys)
            with TemporaryDirectory(dir=self.custom) as tmp:
                draft = Path(tmp) / "draft.json"
                draft.write_text(json.dumps(document, indent=2))
                load_scenario(Path(tmp) / "verify.sqlite", draft)
                os.link(draft, target)
            return "Validated and saved scenario"
        if action == "delete-scenario":
            target = named_file(self.custom, data["scenario"], ".json")
            if target.is_symlink() or not target.is_file():
                raise ValueError("Choose a saved scenario. Bundled templates cannot be deleted.")
            target.unlink()
            return "Deleted saved scenario " + data["scenario"] + ". The running exercise and checkpoints are unchanged."
        if action == "checkpoint":
            repo.checkpoint(named_file(self.checkpoints, data["name"], ".sqlite"))
            return "Checkpoint saved"
        if action in ("pause", "resume", "traffic", "failure", "start-fault", "stop-fault",
                      "delete-fault", "start-traffic", "stop-traffic", "delete-traffic"):
            live.configure(repo, device, data)
        elif action == "advance":
            seconds, requests = int(data["seconds"]), int(data["requests"])
            if requests > 100000:
                raise ValueError("Use at most 100000 requests per advance.")
            control.step(repo, seconds=seconds, requests=requests, pool=data.get("pool") or None, virtual=data.get("virtual") or None, appliance=device)
        elif action in ("fault", "recover", "probe"):
            pool, member = json.loads(data["target"])
            if action == "probe":
                control.probe_response(repo, pool=pool, member=member, response=data["response"] or None, appliance=device)
            else:
                control.inject(repo, pool=pool, member=member, healthy=action == "recover",
                               at=int(data["at"]) if data.get("at") else None, appliance=device)
        elif action in ("trusted", "connected") and data["condition"] in ("up", "down"):
            pair.set_condition(repo, action, data["condition"] == "up")
        else:
            raise ValueError("Unknown instructor action")
        messages = {"traffic": "Traffic generator updated", "failure": "Failure started",
                    "pause": "Exercise paused", "resume": "Exercise resumed",
                    "stop-fault": "Failure stopped", "start-fault": "Failure restarted",
                    "delete-fault": "Failure deleted", "stop-traffic": "Traffic stopped",
                    "start-traffic": "Traffic started", "delete-traffic": "Traffic generator deleted"}
        return messages.get(action, "Applied " + action)

    def page(self, repo, page, peer, device, query, message):
        with repo.read(device) as view:
            state = view.runtime()
            training = state.facts.get("training", {}).get(device, {})
            cfg = state.facts.get("ha")
            virtuals = ["/" + "/".join((*k.scope, k.name)) for k in view.keys()
                        if k.kind == "ltm.virtual" and "pool" in view.get(k)]
            pools = {"/" + "/".join((*k.scope, k.name)): v
                     for k, v in view.records().items() if k.kind == "ltm.pool"}
        def url(tab, **params):
            return "/" + tab.lower() + "?" + esc(urlencode({"peer": peer, **params}))
        def form(title, content, buttons, *, form_id=None):
            actions = "".join(f'<button name="action" value="{k}">{v}</button>' for k, v in buttons)
            identity = f' id="{esc(form_id)}"' if form_id else ''
            return (f'<form{identity} method="post" action="{url(page)}">' + (f"<h2>{title}</h2>" if title else "")
                    + f'<input type="hidden" name="csrf" value="{self.csrf}">{content}<footer>{actions}</footer></form>')
        labels = {"Builder": "Scenario builder", "Network-map": "Network map"}
        title = labels.get(page, page)
        nav = "".join(f'<a href="{url(tab)}" aria-current="{str(tab == page).lower()}">{labels.get(tab, tab)}</a>' for tab in PAGES)
        summary = f'<div class="summary"><b>{esc(training.get("id", state.facts.get("instructor-scenario", "Training exercise")))}</b><span>Elapsed exercise <strong>{state.clock}s</strong></span></div>'
        completion = state.facts.get("exercise-completion")
        completion_status = '<div data-completion-status role="status" aria-live="polite">'
        if completion:
            total = sum(item["objectives"] for item in completion["devices"].values())
            next_step = ("Results for this attempt are below. Start a scenario for a fresh attempt." if page == "Review"
                         else "Open the Review tab for results, or start a scenario for a fresh attempt.")
            completion_status += (f'<div class="completion-banner"><strong>Exercise completed · {completion["clock"]}s</strong>'
                                  f'<p>All {total} objectives passed. Exercise time, traffic and fault cycling are paused.</p>'
                                  f'<p>{next_step}</p></div>')
        completion_status += '</div>'
        body = []
        if cfg:
            links = " ".join(f'<a href="/{page.lower()}?{esc(urlencode({"peer": n}))}" aria-current="{str(pair.peer_ids(cfg)[n] == device).lower()}">{esc(n)}</a>' for n in cfg["devices"])
            body.append(f'<div class="peers">Device {links}</div>')
        if page == "Exercise":
            if training.get("description"):
                body.append('<p class="description">' + esc(training["description"]) + '</p>')
            body.append(dashboard.render(repo,device,form,field,select))
            targets = [(json.dumps([p,m]), f"{p} · {m}") for p in pools for m in pools[p]["members"].value]
            probe_targets = [(value, label) for value, label in targets
                             if (monitor := pools[json.loads(value)[0]].get("monitor"))
                             and monitor.value not in ("http", "/Common/http", "none")]
            if probe_targets:
                body.append('<details><summary>Synthetic HTTPS probe</summary>' +
                            form("HTTPS probe", select("Pool member","target",probe_targets) +
                                 field("Synthetic response (blank for failure)","response"),
                                 [("probe","Apply response")]) + '</details>')
            if cfg:
                for key, title in (("connected","Peer link"),("trusted","Device trust")):
                    body.append(form(title, f'<p>Current condition: {"up" if cfg[key] else "down"}</p>' +
                                     select("Condition","condition",[("up","Up"),("down","Down")]), [(key,"Apply")]))
            pending = [e for e in state.pending if e.get("appliance") == device]
            body.append('<section data-scheduled-events><h2>Scheduled events</h2>' + ("".join(
                f'<p>At {esc(e["at"])}s · {esc(ObjectKey.unpack(e["pool"]).name)} / {esc(e["member"])} · {"healthy" if e["healthy"] else "unhealthy" if e["healthy"] is False else "unknown"}</p>' for e in pending) or '<p>No pending events</p>')+'</section>')
        elif page == "Network-map":
            body.append(network_map.render(repo, device, peer, query, field, select))
        elif page == "Builder":
            body.append(form("Scenario builder",builder.render(field,select),
                             [("wizard-save","Save scenario"),("wizard-start","Save and start")]))
        elif page == "Scenarios":
            catalog = self.scenarios()
            choice = query.get("template","basic-web")
            if choice not in catalog:
                choice = next(iter(catalog))
            choices = [(n,n) for n in catalog]
            body.append(form("Start an exercise", '<p class="scenario-help">Run a saved scenario from the library. Disconnect the trainee first; starting resets the exercise to 0s.</p>' +
                             select("Scenario to run","scenario",choices,choice) +
                             '<p class="scenario-help">Save a checkpoint first if you want to return to the current exercise. <a href="#saved-scenarios">Manage saved scenarios</a>.</p>', [("launch","Start scenario")]))
            template_picker = (f'<form class="template-picker" method="get" action="/scenarios">'
                               f'<input type="hidden" name="peer" value="{esc(peer)}">' +
                               select("Editing template","template",choices,choice) +
                               '<button type="submit">Load template</button></form>')
            body.append('<section class="scenario-authoring"><h2>Author a scenario</h2>'
                        '<p class="scenario-help">Create a new scenario from an existing template or paste your own JSON. For guided setup, use the <a href="' + url("Builder") + '">Scenario builder</a>.</p>'
                        '<div class="scenario-template"><h3>1. Choose a template</h3>' + template_picker +
                        '<p class="scenario-help">Loading replaces the editor contents. Save your edits before loading another template.</p></div>' +
                        form("", '<h3>2. Edit your copy</h3>' + field("New scenario name","name",required=True) +
                             '<p class="scenario-help">Use a unique library name: up to 64 letters, digits, hyphens or underscores.</p>' +
                             f'<label class="scenario-json">Scenario JSON<textarea name="document" rows="18" spellcheck="false">{esc(catalog[choice].read_text())}</textarea></label>' +
                             '<div class="scenario-save"><h3>3. Save to the library</h3><p class="scenario-help">Validation checks the scenario before saving. Saving does not start an exercise.</p></div>',
                             [("author","Validate and save")]) + '</section>')
            saved = [name for name, path in catalog.items() if path.parent == self.custom]
            removal = query.get("delete")
            if removal:
                if removal not in saved:
                    raise ValueError("Choose a saved scenario. Bundled templates cannot be deleted.")
                body.append(form("Delete saved scenario?", '<p>Remove <strong>' + esc(removal) +
                                 '</strong> from the library? Its JSON file will be deleted. The running exercise and checkpoints are unchanged.</p>' +
                                 f'<input type="hidden" name="scenario" value="{esc(removal)}">' +
                                 f'<a href="{url(page,template=choice)}">Cancel</a>', [("delete-scenario","Confirm deletion")], form_id="delete-confirmation"))
            body.append('<section class="saved-scenarios" id="saved-scenarios"><h2>Saved scenarios</h2>'
                        '<p class="scenario-help">Manage scenarios you saved or imported. Bundled templates stay available in the selectors above.</p>' +
                        (''.join('<div class="saved-scenario"><span>' + esc(name) + '</span><a class="delete-scenario" href="' +
                                 url(page,template=choice,delete=name) + '#delete-confirmation">Delete<span class="visually-hidden"> ' + esc(name) + '</span></a></div>' for name in saved)
                         if saved else '<p>No custom scenarios saved yet.</p>') + '</section>')
        elif page == "Checkpoints":
            body.append(form("Save exercise",field("Checkpoint name","name",required=True),[("checkpoint","Save checkpoint")]))
            files = sorted(p.stem for p in self.checkpoints.glob("*.sqlite"))
            if files:
                body.append(form("Restore exercise",select("Checkpoint","checkpoint",[(n,n) for n in files]) +
                                 '<p>Restores both configuration and instructor progress.</p>',[("restore","Restore checkpoint")]))
        elif training:
            review = control.report(repo,"review",device)
            objectives = review["grade"]["objectives"]
            body.append("<section data-objectives><h2>Objectives</h2>" + ("".join(f'<p>{esc(o.get("description",o["id"]))} · {"Passed" if o["passed"] else "Pending"}</p>' for o in objectives) or "<p>Ungraded exercise</p>")+"</section>")
            body.append("<section data-review-history><h2>Command history</h2>" + ("".join(f'<p><small>{e["clock"]}s · {"OK" if e["success"] else "Rejected"}</small><br><code>{esc(e["command"])}</code></p>' for e in reversed(review["history"])) or "<p>No commands recorded</p>")+"</section>")
            body.append("<section data-review-events><h2>Exercise events</h2><p class=\"hint\">Latest 200 operational events. Traffic counters and command history retain the full attempt.</p>"+ "".join(f'<p>{esc(e["clock"])}s · {esc(e["event"])}</p>' for e in reversed(review["events"]))+"</section>")
        else:
            body.append("<section>This scenario has no grading rubric.</section>")
        return (f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f'<title>{title} · F5Trainer</title><style>{STYLE}</style><header>F5Trainer <small>Instructor console</small></header>'
                f'<main><nav>{nav}</nav><h1>{title}</h1>{summary}{completion_status}<p role="status">{esc(message)}</p>'
                f'<div class="grid live-page{" scenario-page" if page == "Scenarios" else ""}">{"".join(body)}</div></main><script src="/controls.js" defer></script><script src="/builder.js" defer></script></html>')

    def __call__(self, env, start):
        headers = [("Cache-Control","no-store"), ("X-Content-Type-Options","nosniff"),
                   ("Content-Security-Policy","default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")]
        def reply(status, body="", extra=()):
            start(status, headers + list(extra) + [("Content-Type","text/html; charset=utf-8")])
            return [body.encode()]
        if not secrets.compare_digest(env.get("HTTP_AUTHORIZATION","").encode(), self.auth):
            return reply("401 Unauthorized","Instructor sign-in required",[("WWW-Authenticate",'Basic realm="F5Trainer instructor"')])
        if env.get("PATH_INFO") in ("/controls.js","/builder.js") and env["REQUEST_METHOD"] == "GET":
            start("200 OK", headers + [("Content-Type", "text/javascript; charset=utf-8")])
            return [Path(__file__).with_name(env["PATH_INFO"].lstrip("/")).read_bytes()]
        page = env.get("PATH_INFO","/").strip("/").capitalize() or "Exercise"
        if page not in PAGES:
            return reply("404 Not Found","Page unavailable")
        try:
            query = dict((k,v[-1]) for k,v in parse_qs(env.get("QUERY_STRING", ""),max_num_fields=8).items())
            repo = open_repository(self.db)
            peer = query.get("peer","")
            device = pair.resolve(repo, peer or None)
            if env["REQUEST_METHOD"] == "POST":
                length = int(env.get("CONTENT_LENGTH") or 0)
                if not 0 < length <= LIMIT:
                    return reply("413 Payload Too Large","Form size exceeds limit")
                data = {k:v[-1] for k,v in parse_qs(env["wsgi.input"].read(length).decode(), keep_blank_values=True,max_num_fields=16).items()}
                if not secrets.compare_digest(data.get("csrf","").encode(), self.csrf.encode()):
                    return reply("403 Forbidden","Reload the page before submitting")
                try:
                    with live.control_lock(self.db.parent):
                        message = self.act(repo,data,device)
                        if data["action"] not in ("author", "delete-scenario", "checkpoint", "wizard-save"):
                            from simulator.training.completion import check
                            check(repo)
                except (ValueError, KeyError, OSError, CommandError, TypeError) as error:
                    if data["action"] == "launch" and data.get("scenario") in self.scenarios():
                        query["template"] = data["scenario"]
                    content = self.page(repo,page,peer,device,query,str(error))
                    content = content.replace("</main>", '<div id="submitted" hidden data-values="' + esc(json.dumps(data)) + '"></div></main>')
                    return reply("400 Bad Request", content)
                destination = "exercise" if data["action"] in ("launch", "restore", "wizard-start") else page.lower()
                location = "/" + destination + "?" + urlencode({"message":message,
                    "peer":"" if data["action"] in ("launch","restore","wizard-start") else peer})
                return reply("303 See Other",extra=[("Location",location)])
            if env["REQUEST_METHOD"] != "GET":
                return reply("405 Method Not Allowed")
            return reply("200 OK",self.page(repo,page,peer,device,query,query.get("message","")))
        except (ValueError, KeyError, OSError, CommandError, TypeError) as error:
            return reply("400 Bad Request",f'<h1>Action unavailable</h1><p>{esc(error)}</p><a href="/">Return to exercise</a>')


def create_app():
    return Instructor(Path("/data"), Path("/opt/f5trainer/scenarios"), "admin")
