"""Read-only live dashboard projection and server-rendered control forms."""
import html
import json

from simulator.engine.state import ObjectKey
from simulator.modules.cm import pair
from simulator.modules.ltm.runtime import observations
from simulator.modules.ltm.objects import key_for
from simulator.training import live


def esc(value):
    return html.escape(str(value), quote=True)


def full_name(key):
    return "/" + "/".join((*key.scope, key.name))


def hidden(name, value):
    return f'<input type="hidden" name="{name}" value="{esc(value)}">'


def render(repo, device, form, field, select):
    with repo.read(device) as view:
        state = view.runtime()
        cfg = live.snapshot(view)
        ha = state.facts.get("ha")
        owner = pair.peer_ids(ha)[ha["owner"]] if ha else device
        pools = {full_name(k): list(v["members"].value) for k, v in view.records().items() if k.kind == "ltm.pool"}
        occupied = {(f["key"], f["member"]) for f in cfg["faults"].values() if f["device"] == device}
        available_pools = {}
        for name, members in pools.items():
            key = key_for("ltm.pool",name,("Common",))
            available_pools[name] = [member for member in members if (key.pack(),member) not in occupied]
        nodes = sorted(full_name(k) for k in view.keys() if k.kind == "ltm.node" and (k.pack(),"") not in occupied)
        vips = {}
        for key in sorted(view.keys(), key=lambda k: k.pack()):
            props = view.get(key)
            if key.kind == "ltm.virtual" and "pool" in props:
                pool = full_name(key_for("ltm.pool", props["pool"].value, key.scope))
                vips[full_name(key)] = pool
        rates = {full_name(ObjectKey.unpack(s["virtual"])): s["rate"]
                 for s in cfg["streams"].values() if s["device"] == device}
        info = esc(json.dumps({"pools": available_pools, "vips": vips, "rates": rates}))
        paused = cfg["paused"]
        completed = state.facts.get("exercise-completion")
        body = [f'<div id="live-inventory" data-inventory="{info}" hidden></div>']
        body.append('<div class="live-toolbar" data-exercise-toolbar><span class="badge" data-running-state>'
                    + ("Exercise completed" if completed else "Exercise paused" if paused else "Exercise running") + '</span>' +
                    ('' if completed else form("", "", [("resume" if paused else "pause", "Resume exercise" if paused else "Pause exercise")])) + '</div>')
        traffic = (
            '<p>Choose a VIP, then set its request rate.</p>' +
            select("Virtual server", "virtual", [("", "Choose a VIP…"), *((v, v) for v in vips)]) +
            '<div data-traffic-details hidden><p id="vip-pool" class="hint"></p>' +
            '<label>Requests per second <output id="rate-value">50</output>'
            '<input type="range" name="rate" min="0" max="1000" step="1" value="50"></label>'
            '<p class="hint">Apply a new rate to update a running generator.</p></div>')
        traffic_form = form("Traffic generator", traffic, [("traffic", "Start / apply rate")])
        fault = (
            '<p>Choose the fault type and target to reveal its controls.</p>' +
            select("Fault type", "kind", [("", "Choose a fault type…"), ("member", "Pool member health failure"), ("node", "Node health / reachability failure")]) +
            '<div data-pool-step hidden>' + select("Pool", "pool", [("", "Choose a pool…"), *((p,p) for p in sorted(pools))]) + '</div>' +
            '<div data-member-step hidden>' + select("Pool member", "member", [("", "Choose a member…")]) + '</div>' +
            '<div data-node-step hidden>' + select("Node", "node", [("", "Choose a node…"), *((n,n) for n in nodes)]) + '</div>' +
            '<div data-behavior-step hidden>' + select("Failure behavior", "behavior", [("down","Stay down"),("flap","Cycle between down and healthy")]) +
            '<div data-cycle-step class="inset" hidden><div class="columns">' +
            field("Down duration (seconds)", "down", "number", 5, True) +
            field("Healthy duration (seconds)", "up", "number", 10, True) +
            '</div></div><p class="hint">The underlying fault stays active after trainee mitigation until you stop it. A healthy interval exposes the underlying health inputs.</p></div>')
        fault_form = form("Inject a failure", fault, [("failure", "Start failure")])
        panels = []
        streams = []
        for identifier, stream in cfg["streams"].items():
            if stream["device"] != device:
                continue
            vip = ObjectKey.unpack(stream["virtual"])
            status = stream["error"] or ("Running" if stream["active"] and owner == device and not paused else
                       "Waiting for ownership" if stream["active"] and owner != device else "Paused" if stream["active"] else "Stopped")
            streams.append('<article class="issue"><h3>' + esc(full_name(vip)) + '</h3><p>' +
                           esc(str(stream["rate"]) + " requests / s · " + status) + '</p>' +
                           form("", hidden("id", identifier),
                                [("stop-traffic" if stream["active"] else "start-traffic", "Stop" if stream["active"] else "Start"),
                                 ("delete-traffic", "Delete")]) + '</article>')
        panels.append('<section class="card"><h2>Traffic generators</h2>' + ("".join(streams) or '<p>No traffic generators configured.</p>') + '</section>')
        faults = []
        for identifier, fault in cfg["faults"].items():
            if fault["device"] != device:
                continue
            key = ObjectKey.unpack(fault["key"])
            failed = fault["behavior"] == "down" or (state.clock-fault["started"]) % (fault["down"]+fault["up"]) < fault["down"]
            status = "Failing" if failed else "Healthy interval"
            if not fault["active"]:
                status = "Stopped"
            if fault["error"]:
                status = fault["error"]
            cycle = "Persistent health failure" if fault["behavior"] == "down" else f'Down {fault["down"]}s / healthy {fault["up"]}s'
            faults.append('<article class="issue"><h3>' + esc(fault["member"] or full_name(key)) + '</h3><p>' +
                          esc(full_name(key) + " · " + cycle) + '</p><span class="badge ' +
                          ("bad" if fault["active"] and failed else "") + '">' + esc(status) + '</span>' +
                          form("", hidden("id",identifier), [
                              ("stop-fault" if fault["active"] else "start-fault", "Stop" if fault["active"] else "Start"),
                              ("delete-fault","Delete")]) + '</article>')
        panels.append('<section class="card"><h2>Active issues</h2>' + ("".join(faults) or '<p>No failures configured. Start one using the controls.</p>') + '</section>')
        overview = []
        for key in sorted(view.keys(), key=lambda k: k.pack()):
            if key.kind not in ("ltm.pool", "ltm.virtual"):
                continue
            data = observations(view, key)
            overview.append('<article class="issue"><h3>' + esc(full_name(key)) + '</h3><p>' +
                            esc(data["Status"]["Availability"]) + '</p><p class="hint">Incoming packets ' +
                            esc(data["Traffic"]["Packets In"]) + ' · Total requests ' +
                            esc(data["Traffic"].get("Total Requests", data["Status"].get("Total Requests","0"))) + '</p>')
            if data.get("members"):
                overview.append('<details><summary>Member health</summary>')
            for name, member in data.get("members", {}).items():
                overview.append('<p class="hint">' + esc(name + " · Monitor " + member["Status"]["Monitor Status"] +
                                " · " + member["Status"].get("Session Status","enabled")) + '</p>')
            if data.get("members"):
                overview.append('</details>')
            overview.append('</article>')
        panels.append('<section class="card"><h2>Device overview</h2>' + ("".join(overview) or '<p>No LTM objects configured.</p>') + '</section>')
        events = [event for event in state.facts.get("ltm-log", {}).get(device, []) if event["event"] != "workload"][-8:]
        panels.append('<section class="card"><h2>Instructor activity</h2>' + "".join(
            '<p class="log">' + esc(str(e["clock"]) + "s · " + e["event"].replace("instructor-", "").replace("-", " ").capitalize() + " " + str(e.get("target") or e.get("member") or "")) + '</p>' for e in reversed(events)) + '</section>')
        body.append('<div class="live-layout"><div class="live-controls">' + traffic_form + fault_form +
                    '</div><div data-live-panels>' + "".join(panels) + '</div></div>')
        return "".join(body)
