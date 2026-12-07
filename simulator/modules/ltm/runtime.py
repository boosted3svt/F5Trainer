"""Deterministic instructor inputs and derived LTM views. No external I/O."""
from copy import deepcopy

from simulator.engine.state import ObjectKey, StateError
from .availability import member_status

COUNTERS = ("Bits In", "Bits Out", "Packets In", "Packets Out", "Current Connections",
            "Maximum Connections", "Total Connections", "Total Requests", "Current Sessions")


def observe(edit, key, *, member=None, healthy):
    """Record a synthetic probe result. Callers advance the clock explicitly."""
    if healthy not in (True, False, None):
        raise StateError("health must be true, false or unknown")
    props = edit.get(key)
    if member is not None and member not in props["members"].value:
        raise StateError("pool member does not exist")
    state = edit.runtime()
    health = state.facts.setdefault("ltm-health", {}).setdefault(edit.appliance, {})
    health.setdefault(key.pack(), {})[member or ""] = healthy
    state.event_cursor += 1
    edit.set_runtime(state, changed=[key])


def _status(healthy):
    availability = {True: "available", False: "offline", None: "unknown"}[healthy]
    return {"Availability": availability, "State": "enabled",
            "Monitor Status": {True: "up", False: "down", None: "unchecked"}[healthy],
            "Session Status": "enabled"}


def _health(view, key, member, recorded):
    overrides = view.runtime().facts.get("ltm-health", {}).get(view.appliance, {}).get(key.pack(), {})
    if member in overrides:
        return overrides[member]
    status = recorded.get("Status", {}).get("Monitor Status")
    return {"up": True, "down": False}.get(status)


def _traffic(view, key, member, recorded):
    stored = view.runtime().facts.get("ltm-counters", {}).get(view.appliance, {}).get(key.pack(), {})
    if member in stored:
        return {name: str(value) for name, value in stored[member].items()}
    return deepcopy(recorded.get("Traffic", {name: "0" for name in COUNTERS}))


def observations(view, key):
    props = view.get(key)
    recorded = view.runtime().facts.get("ltm-observations", {}).get(view.appliance, {}).get(key.pack(), {})
    if key.kind == "ltm.node":
        result = deepcopy(recorded)
        health = _health(view, key, "", recorded)
        result["Status"] = {**recorded.get("Status", {}), **_status(health)}
        if "ltm-health" in view.runtime().facts:
            result["Status"].pop("Reason", None)
        result["Traffic"] = _traffic(view, key, "", recorded)
        counters = view.runtime().facts.get("ltm-counters", {}).get(view.appliance, {})
        node_totals = {field: 0 for field in COUNTERS}
        found = False
        for packed, member_counters in counters.items():
            pool_key = ObjectKey.unpack(packed)
            if pool_key.kind != "ltm.pool":
                continue
            for member, values in member_counters.items():
                if member.rsplit(":", 1)[0] == key.name:
                    found = True
                    for field in COUNTERS:
                        node_totals[field] += values.get(field, 0)
        if found:
            result["Traffic"] = {field: str(value) for field, value in node_totals.items()}
        return member_status({k: p.value for k, p in props.items()}, result)
    if key.kind == "ltm.pool":
        members = {}
        for name, config in props["members"].value.items():
            baseline = recorded.get("members", {}).get(name, {})
            healthy = _health(view, key, name, baseline)
            node = ObjectKey(key.scope, "ltm.node", name.rsplit(":", 1)[0])
            node_overrides = view.runtime().facts.get("ltm-health", {}).get(view.appliance, {}).get(node.pack(), {})
            if node_overrides.get("") is False:
                healthy = False
            status = {**baseline.get("Status", {}), **_status(healthy)}
            status.update({"Pool Name": key.name, "IP Address": config["address"],
                           "Port": name.rsplit(":", 1)[1]})
            node_props = {}
            if node in set(view.keys()):
                node_props = {k: p.value for k, p in view.get(node).items()}
            effective = dict(config)
            if node_props.get("state") == "user-down":
                effective["state"] = "user-down"
            if node_props.get("session") == "user-disabled":
                effective["session"] = "user-disabled"
            members[name] = member_status(effective, {"Status": status,
                          "Traffic": _traffic(view, key, name, baseline)})
        available = sum(m["Status"]["Availability"] == "available" for m in members.values())
        active = sum(m["Status"]["Availability"] == "available" and
                     m["Status"]["Session Status"] == "enabled" for m in members.values())
        unknown = any(m["Status"]["Availability"] == "unknown" for m in members.values())
        status = deepcopy(recorded.get("Status", {}))
        status.update({"Availability": "available" if available else "unknown" if unknown else "offline",
                       "State": "enabled", "Available Members": str(available),
                       "Current Active Members": str(active), "Total Members": str(len(members))})
        if any(m["Status"]["Availability"] != "available" or m["Status"]["State"] != "enabled"
               for m in members.values()):
            status.pop("Reason", None)
        traffic = _traffic(view, key, "", recorded)
        if view.runtime().facts.get("ltm-counters", {}).get(view.appliance, {}).get(key.pack()):
            traffic = {field: str(sum(int(m["Traffic"][field]) for m in members.values()))
                       for field in COUNTERS}
        if view.runtime().facts.get("ltm-counters", {}).get(view.appliance, {}).get(key.pack()):
            for field in ("Total Requests", "Current Sessions"):
                status[field] = traffic.pop(field)
        return {"Status": status, "Traffic": traffic, "members": members}
    if key.kind == "ltm.virtual":
        if "pool" not in props:
            return {"Status": {"Availability": "unknown", "State": "enabled"},
                    "Traffic": _traffic(view, key, "", {})}
        pool = ObjectKey(key.scope, "ltm.pool", props["pool"].value)
        dependent = observations(view, pool)
        return {"Status": {k: v for k, v in dependent["Status"].items()
                           if k in ("Availability", "State")},
                "Traffic": _traffic(view, key, "", {})}
    raise StateError("no operational evaluator for this kind")


def advance(edit, *, seconds, requests=0, pool=None):
    """Instructor workload: completed synthetic requests, no network activity."""
    if type(seconds) is not int or seconds < 0 or type(requests) is not int or requests < 0:
        raise StateError("nonnegative integer seconds and request count required")
    if requests and (not seconds or pool is None):
        raise StateError("workload requires positive time and a pool")
    state = edit.runtime()
    if pool is not None:
        data = observations(edit, pool)
        eligible = [name for name, value in data["members"].items()
                    if value["Status"]["Availability"] == "available"
                    and value["Status"]["Session Status"] == "enabled"]
        counters = state.facts.setdefault("ltm-counters", {}).setdefault(edit.appliance, {}).setdefault(pool.pack(), {})
        for name in data["members"]:
            if name not in counters:
                values = data["members"][name]["Traffic"]
                if any(not values.get(field, "0").isdigit() for field in COUNTERS):
                    raise StateError("workload requires raw integer counters")
                counters[name] = {field: int(values.get(field, "0")) for field in COUNTERS}
        for _ in range(requests):
            if not eligible:
                break
            member = state.generator.choice(eligible)
            values = counters[member]
            size = state.generator.randint(128, 1024)
            values["Bits In"] += size * 8
            values["Bits Out"] += size * 16
            values["Packets In"] += 1
            values["Packets Out"] += 2
            values["Maximum Connections"] = max(values["Maximum Connections"], 1)
            values["Total Connections"] += 1
            values["Total Requests"] += 1
    state.clock += seconds
    pending = []
    for event in state.pending:
        if (event.get("type") == "health" and event["at"] <= state.clock
                and event.get("appliance", edit.appliance) == edit.appliance):
            key = ObjectKey.unpack(event["pool"])
            if key not in set(edit.keys()) or event["member"] not in edit.get(key)["members"].value:
                state.event_cursor += 1
                continue
            state.facts.setdefault("ltm-health", {}).setdefault(edit.appliance, {}).setdefault(key.pack(), {})[event["member"]] = event["healthy"]
            state.event_cursor += 1
        else:
            pending.append(event)
    state.pending = pending
    failures = state.facts.get("ltm-probe-failures", {}).get(edit.appliance, {})
    health = state.facts.setdefault("ltm-health", {}).setdefault(edit.appliance, {})
    for packed, members in failures.items():
        for member, failure in members.items():
            if state.clock - failure["since"] >= failure["timeout"]:
                health.setdefault(packed, {})[member] = False
    state.event_cursor += 1
    edit.set_runtime(state)


def probe(edit, pool, member, response):
    """Supply a synthetic HTTPS response. A failure must last through timeout."""
    if not isinstance(response, str) and response is not None:
        raise StateError("response must be text or absent")
    props = edit.get(pool)
    if member not in props["members"].value:
        raise StateError("pool member does not exist")
    monitor = ObjectKey(pool.scope, "ltm.monitor.https", props["monitor"].value)
    config = edit.get(monitor)
    timeout = int(config["timeout"].value)
    state = edit.runtime()
    failures = state.facts.setdefault("ltm-probe-failures", {}).setdefault(edit.appliance, {}).setdefault(pool.pack(), {})
    receive = config["recv"].value
    passed = response is not None and receive in response
    if passed:
        failures.pop(member, None)
    elif member not in failures:
        failures[member] = {"since": state.clock, "timeout": timeout}
    edit.set_runtime(state, changed=[pool])
    if passed:
        observe(edit, pool, member=member, healthy=True)
    elif state.clock - failures[member]["since"] >= timeout:
        observe(edit, pool, member=member, healthy=False)
