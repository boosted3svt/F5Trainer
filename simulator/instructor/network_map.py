"""Read-only appliance inventory, relationship trees and instructor status icons."""
from copy import deepcopy
import html
import json
from urllib.parse import urlencode

from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observations

LABELS = {"ltm.virtual": "VIP", "ltm.pool": "Pool", "ltm.pool-member": "Pool member",
          "ltm.node": "Node", "ltm.rule": "iRule"}
STATUSES = (("", "Any status"), ("available", "Available"), ("unavailable", "Unavailable"),
            ("unknown", "Unknown"), ("disabled", "Manually disabled / forced offline"),
            ("inherited", "Blocked by a parent / dependency"), ("configuration", "Configuration only"))
LEGEND = (("green", "circle", "Available"), ("blue", "square", "Unknown"),
          ("yellow", "triangle", "Temporarily unavailable"), ("red", "diamond", "Unavailable"),
          ("black", "circle", "Disabled, available"), ("black", "diamond", "Disabled, unavailable / forced offline"),
          ("black", "square", "Disabled, unknown"), ("gray", "circle", "Parent / dependency blocked, health up"),
          ("gray", "square", "Parent / dependency blocked, health unknown"),
          ("gray", "triangle", "Parent / dependency blocked, health down"),
          ("neutral", "circle", "Configuration object; no health status"))


def esc(value):
    return html.escape(str(value), quote=True)


def full_name(key):
    return "/" + "/".join((*key.scope, key.name))


def name_matches(name, pattern):
    """Anchored, case-sensitive matching. Only * is special, never ? or []."""
    cursor = index = 0
    star = -1
    restart = 0
    while cursor < len(name):
        if index < len(pattern) and pattern[index] != "*" and pattern[index] == name[cursor]:
            cursor += 1
            index += 1
        elif index < len(pattern) and pattern[index] == "*":
            star, restart = index, cursor
            index += 1
        elif star >= 0:
            restart += 1
            cursor, index = restart, star + 1
        else:
            return False
    return all(character == "*" for character in pattern[index:])


def classify(properties, status, *, inherited=False, inherited_shape=None):
    availability = status.get("Availability", "unknown")
    shape = "circle" if availability == "available" else "square" if availability == "unknown" else "diamond"
    if properties.get("state") == "user-down":
        color, shape, code, label = "black", "diamond", "disabled", "Forced offline"
    elif properties.get("session") == "user-disabled":
        color, code, label = "black", "disabled", "Disabled · " + availability
    elif inherited:
        health = status.get("Monitor Status")
        shape = inherited_shape or ("circle" if health == "up" else "triangle" if health == "down" else "square")
        color, code, label = "gray", "inherited", "Blocked by parent / dependency"
    elif availability == "available":
        color, code, label = "green", "available", "Available"
    elif availability == "unknown":
        color, code, label = "blue", "unknown", "Unknown"
    else:
        color, code, label = "red", "unavailable", "Unavailable"
    return dict(color=color, shape=shape, code=code, label=label)


class Snapshot:
    """Detached read interface: reuse state/records during recursive health evaluation."""
    def __init__(self, view):
        self.appliance, self.dependencies = view.appliance, view.dependencies
        self._records, self._runtime = view.records(), view.runtime()

    def records(self):
        return self._records

    def keys(self):
        return iter(self._records)

    def get(self, key):
        return deepcopy(self._records[key])

    def runtime(self):
        return self._runtime


def project(view):
    """Project one consistent device snapshot; never sample probes or write state."""
    view = Snapshot(view)
    records = view.records()
    items = {}
    pool_data = {}
    for key, props in records.items():
        config = {name: deepcopy(prop.value) for name, prop in props.items()}
        item = dict(id=key.pack(), name=key.name, qualified=full_name(key), kind=key.kind,
                    config=config, status={}, children=[], references=[
                        dict(role=edge.role, name=full_name(edge.target), kind=edge.target.kind)
                        for edge in view.dependencies.outgoing(key)])
        if key.kind in ("ltm.node", "ltm.pool", "ltm.virtual"):
            data = observations(view, key)
            item["status"] = data["Status"]
            item["icon"] = classify(config, data["Status"])
            if key.kind == "ltm.pool":
                pool_data[key] = data
        else:
            item["icon"] = dict(color="neutral", shape="circle", code="configuration", label="Configuration only")
        items[key] = item
    used_nodes, used_pools, used_rules = set(), set(), set()
    for key, data in pool_data.items():
        pool = items[key]
        members = []
        for name, config in sorted(pool["config"]["members"].items()):
            node = key_for("ltm.node", name.rsplit(":", 1)[0], key.scope)
            status = data["members"][name]["Status"]
            member = dict(id=json.dumps([key.pack(), name]), name=name.rsplit("/", 1)[-1],
                          qualified=name if name.startswith("/") else "/" + "/".join((*key.scope, name)), kind="ltm.pool-member",
                          config=deepcopy(config), status=status, references=[], children=[])
            member["icon"] = classify(config, status, inherited="(parent)" in status.get("Session Status", ""))
            if node in items:
                member["children"].append(items[node])
                used_nodes.add(node)
            members.append(member)
        pool["children"] = members
        blocked = [member for member in members if member["icon"]["code"] in ("disabled", "inherited")]
        if pool["status"]["Availability"] in ("offline", "unavailable") and blocked:
            # Gray represents dependency blocking rather than changing the shared health evaluator.
            shape = "circle" if any(m["status"].get("Monitor Status") == "up" for m in blocked) else (
                "square" if any(m["status"].get("Monitor Status") not in ("up", "down") for m in blocked) else "triangle")
            pool["icon"] = classify(pool["config"], pool["status"], inherited=True, inherited_shape=shape)
    for key, item in items.items():
        if key.kind != "ltm.virtual":
            continue
        children = []
        edges = view.dependencies.outgoing(key)
        for edge in edges:
            if edge.role == "default-pool" and edge.target in items:
                pool = items[edge.target]
                children.append(pool)
                used_pools.add(edge.target)
                if pool["icon"]["code"] == "inherited":
                    item["icon"] = classify(item["config"], item["status"], inherited=True,
                                            inherited_shape=pool["icon"]["shape"])
        for edge in edges:
            if edge.role == "rules" and edge.target in items:
                children.append(items[edge.target])
                used_rules.add(edge.target)
        item["children"] = children
    groups = [("Virtual servers", [item for key, item in items.items() if key.kind == "ltm.virtual"]),
              ("Unassigned pools", [item for key, item in items.items() if key.kind == "ltm.pool" and key not in used_pools]),
              ("Unassigned nodes", [item for key, item in items.items() if key.kind == "ltm.node" and key not in used_nodes]),
              ("Unassigned iRules", [item for key, item in items.items() if key.kind == "ltm.rule" and key not in used_rules])]
    for kind in sorted({key.kind for key in records} - LABELS.keys()):
        groups.append((kind.replace(".", " "), [item for key, item in items.items() if key.kind == kind]))
    flat = {item["id"]: item for item in items.values()}
    for item in items.values():
        for member in item["children"] if item["kind"] == "ltm.pool" else []:
            flat[member["id"]] = member
    return groups, flat


def filtered(groups, pattern="", kind="", status=""):
    def direct(item):
        return ((not pattern or name_matches(item["name"], pattern) or name_matches(item["qualified"], pattern))
                and (not kind or item["kind"] == kind)
                and (not status or item["icon"]["code"] == status
                     or status == "unavailable" and item["status"].get("Availability") in ("offline", "unavailable")
                     or status == "unknown" and item["status"].get("Availability") == "unknown"))
    def prune(item, context=False):
        hit = direct(item)
        children = [result for child in item["children"] if (result := prune(child, context or hit)) is not None]
        if context or hit or children:
            return dict(item, matched=hit, children=children)
        return None
    return [(label, visible) for label, roots in groups
            if (visible := [result for root in roots if (result := prune(root)) is not None])]


def icon_html(icon):
    return f'<span class="map-icon {esc(icon["color"])} {esc(icon["shape"])}" role="img" aria-label="{esc(icon["label"])}"></span>'


def tree_html(item, path=(), highlight=False):
    path = (*path, item["id"])
    label = LABELS.get(item["kind"], item["kind"].replace(".", " "))
    endpoint = item["config"].get("destination") or item["config"].get("address") or ""
    detail = ''
    if item["status"]:
        detail += '<h4>Operational status</h4><dl>' + ''.join(
            f'<dt>{esc(name)}</dt><dd>{esc(value)}</dd>' for name, value in item["status"].items()) + '</dl>'
    detail += '<h4>Configuration</h4><pre>' + esc(json.dumps(item["config"], indent=2, ensure_ascii=False)) + '</pre>'
    if item["references"]:
        detail += '<h4>References</h4><ul>' + ''.join(
            f'<li>{esc(ref["role"])} → {esc(ref["name"])} <small>({esc(ref["kind"])})</small></li>' for ref in item["references"]) + '</ul>'
    children = '<ul class="map-branches">' + ''.join(tree_html(child, path, highlight) for child in item["children"]) + '</ul>' if item["children"] else ''
    return ('<li class="map-entry' + (' map-match' if highlight and item["matched"] else '') + '" data-map-kind="' + esc(item["kind"]) +
            '" data-map-name="' + esc(item["qualified"]) + '" data-map-status="' + esc(item["icon"]["code"]) + '">' +
            f'<details class="map-object" data-map-key="{esc(json.dumps(path))}"><summary><span class="map-identity">' + icon_html(item["icon"]) +
            f'<span class="map-name">{esc(item["qualified"])}</span></span><span class="map-type">{esc(label)}</span>' +
            f'<span class="map-endpoint">{esc(endpoint)}</span><span class="map-health">{esc(item["icon"]["label"])}</span></summary>' +
            '<div class="map-detail">' + detail + '</div></details>' + children + '</li>')


def render(repo, device, peer, query, field, select):
    pattern = query.get("search", "").strip()
    kind, status = query.get("type", ""), query.get("status", "")
    if len(pattern) > 256 or len(kind) > 128:
        raise ValueError("Use up to 256 characters for a map search.")
    if status not in dict(STATUSES):
        raise ValueError("Choose a supported map status.")
    with repo.read(device) as view:
        groups, flat = project(view)
        clock, revision = view.runtime().clock, view.revision
    kinds = sorted({item["kind"] for item in flat.values()} | LABELS.keys() | ({kind} if kind else set()))
    types = [("", "Any type"), *((name, LABELS.get(name, name.replace(".", " "))) for name in kinds)]
    clear = '/network-map?' + esc(urlencode({"peer": peer}))
    controls = ('<form class="map-search" method="get" action="/network-map">'
                f'<input type="hidden" name="peer" value="{esc(peer)}">' +
                field("Search by object name", "search", value=pattern) +
                select("Type", "type", types, kind) + select("Status", "status", STATUSES, status) +
                '<button type="submit">Search / refresh</button><a href="' + clear + '">Clear</a></form>'
                '<p class="scenario-help">Blank search shows all configuration. Names match exactly; use * for any characters: '
                '<code>web01</code>, <code>*web01</code>, <code>web01*</code>, <code>*web01*</code>. '
                'Matching is case-sensitive. Expand an object to inspect its configuration.</p>')
    visible = filtered(groups, pattern, kind, status)
    shown = {}
    def collect(item):
        shown[item["id"]] = item
        for child in item["children"]:
            collect(child)
    for _, roots in visible:
        for item in roots:
            collect(item)
    matched = sum(item["matched"] for item in shown.values())
    counts = ', '.join(f'{sum(item["kind"] == family for item in flat.values())} {label.lower()}s' for family, label in LABELS.items())
    results = (f'<div data-network-map><div class="map-snapshot"><strong>{matched} matched · {len(shown)} visible · {len(flat)} total objects</strong>'
               f'<span>Exercise {clock}s · revision {revision} · live refresh every 2s</span></div>'
               f'<p class="scenario-help">Device inventory: {esc(counts)}. Ancestors and children retain relationship context; shared objects may appear in more than one branch.</p>')
    for label, roots in visible:
        results += '<div class="map-group"><h2>' + esc(label) + '</h2><div class="map-cards">' + ''.join(
            '<ul class="map-tree">' + tree_html(root, highlight=bool(pattern or kind or status)) + '</ul>' for root in roots) + '</div></div>'
    if not visible:
        results += ('<section class="map-empty"><h2>No matching objects</h2><p>Try a different name, use * wildcards, or clear the filters.</p></section>' if flat else
                    '<section class="map-empty"><h2>No configured objects yet</h2><p>Created objects will appear here automatically.</p></section>')
    results += '</div>'
    legend = ('<details class="map-legend"><summary>Status legend</summary><ul>' + ''.join(
        '<li>' + icon_html(dict(color=color, shape=shape, label=label)) + esc(label) + '</li>' for color, shape, label in LEGEND) +
        '</ul><p class="scenario-help">Health comes from the same operational state as show commands. Yellow temporary conditions such as connection limits are not simulated yet. '
        'Rules, monitors, profiles and other configuration-only objects have no availability status.</p></details>')
    return '<div class="network-map">' + controls + legend + results + '</div>'
