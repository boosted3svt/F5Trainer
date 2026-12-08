"""Bounded topology reachability, independent from application health inputs."""
from ipaddress import IPv4Address, IPv4Interface, IPv4Network

from simulator.engine.events import record
from simulator.engine.state import ObjectKey, Property, StateError
from simulator.modules.ltm.objects import key_for


def initialize(edit, document):
    if not isinstance(document, dict) or set(document) != {"enabled", "interfaces"} or type(document["enabled"]) is not bool:
        raise StateError("network requires enabled boolean and interfaces map")
    inventory = document["interfaces"]
    if not isinstance(inventory, dict):
        raise StateError("interfaces must be a map of physical interface names")
    state = edit.runtime()
    links = {}
    for name, attributes in inventory.items():
        if (not isinstance(name, str) or not name or any(c not in "0123456789." for c in name)
                or not isinstance(attributes, dict) or set(attributes) != {"enabled", "link"}
                or type(attributes["enabled"]) is not bool or attributes["link"] not in ("up", "down", "unknown")):
            raise StateError("each interface requires a numeric name, enabled boolean and link up/down/unknown")
        edit.create(ObjectKey(("Common",), "net.interface", name),
                    {"enabled" if attributes["enabled"] else "disabled": Property(None)})
        links[name] = attributes["link"]
    state.facts.setdefault("network", {})[edit.appliance] = {"enabled": document["enabled"], "links": links}
    edit.set_runtime(state)


def enabled(view):
    return view.runtime().facts.get("network", {}).get(view.appliance, {}).get("enabled", False)


def interface_status(view, key):
    props = view.get(key)
    link = view.runtime().facts.get("network", {}).get(view.appliance, {}).get("links", {}).get(key.name, "unknown")
    return {"enabled": "disabled" not in props, "link": link}


def _vlan_path(view, key, records):
    if key not in records:
        return None
    outcomes = []
    for name in records[key].get("interfaces", Property({})).value:
        interface = key_for("net.interface", name, ("Common",))
        if interface not in records:
            outcomes.append(None)
            continue
        state = interface_status(view, interface)
        outcomes.append(False if not state["enabled"] or state["link"] == "down"
                        else True if state["link"] == "up" else None)
    return True if True in outcomes else None if None in outcomes else False


def reachability(view, address, scope=("Common",)):
    """Return a synthetic, non-packet path decision for one default-domain scope."""
    if not enabled(view):
        return {"reachable": None, "reason": "topology evaluation is disabled"}
    try:
        target = IPv4Address(address)
    except ValueError:
        return {"reachable": None, "reason": "only literal IPv4 topology targets are supported"}
    records = view.records()
    connected, candidates = [], []
    for key, props in records.items():
        if key.scope != scope:
            continue
        if key.kind == "net.self":
            subnet = IPv4Interface(props["address"].value).network
            vlan = key_for("net.vlan", props["vlan"].value, key.scope)
            entry = (subnet, vlan, key)
            connected.append(entry)
            if target in subnet:
                candidates.append((subnet.prefixlen, 1, entry))
        elif key.kind == "net.route":
            subnet = IPv4Network("0.0.0.0/0" if props["network"].value == "default" else props["network"].value)
            if target in subnet:
                candidates.append((subnet.prefixlen, 0, (key, props)))
    if not candidates:
        return {"reachable": False, "reason": "no connected or static route"}
    best = max((entry[0], entry[1]) for entry in candidates)
    selected = [entry for entry in candidates if entry[:2] == best]
    if len(selected) != 1:
        return {"reachable": None, "reason": "equal-prefix paths require validation; ECMP is not simulated"}
    _, direct, details = selected[0]
    if direct:
        _, vlan, source = details
        result = _vlan_path(view, vlan, records)
        return {"reachable": result, "reason": "connected path" if result else "connected VLAN path is down or unknown",
                "self": source.pack(), "vlan": vlan.pack()}
    route, props = details
    gateway = IPv4Address(props["gw"].value)
    paths = [entry for entry in connected if gateway in entry[0]]
    if not paths:
        return {"reachable": False, "reason": "route gateway is not directly connected", "route": route.pack()}
    length = max(entry[0].prefixlen for entry in paths)
    paths = [entry for entry in paths if entry[0].prefixlen == length]
    if len(paths) != 1:
        return {"reachable": None, "reason": "ambiguous gateway path", "route": route.pack()}
    _, vlan, source = paths[0]
    result = _vlan_path(view, vlan, records)
    return {"reachable": result, "reason": "static gateway path" if result else "gateway VLAN path is down or unknown",
            "route": route.pack(), "gateway": str(gateway), "self": source.pack(), "vlan": vlan.pack()}


def sample(edit, *, pool=None, member=None):
    """Explicit topology sampling; queries never mutate or advance the clock."""
    if not enabled(edit):
        return
    results = {}
    for key, props in edit.records().items():
        if key.kind != "ltm.pool" or (pool is not None and key != pool):
            continue
        for name, config in props["members"].value.items():
            if member is not None and name != member:
                continue
            results.setdefault(key.pack(), {})[name] = reachability(edit, config["address"], key.scope)
    state = edit.runtime()
    stored = state.facts.setdefault("network-probes", {}).setdefault(edit.appliance, {})
    for packed, members in results.items():
        for name, result in members.items():
            if stored.get(packed, {}).get(name) != result:
                record(state, edit.appliance, "topology-probe", object=packed, member=name, **result)
            stored.setdefault(packed, {})[name] = result
    edit.set_runtime(state, changed=[ObjectKey.unpack(key) for key in results])


def sampled(view, key, member):
    if not enabled(view):
        return None
    return view.runtime().facts.get("network-probes", {}).get(view.appliance, {}).get(key.pack(), {}).get(member)
