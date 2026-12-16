"""Deterministic instructor inputs and derived LTM views. No external I/O."""
from copy import deepcopy

from simulator.engine.events import record
from simulator.engine.state import ObjectKey, Property, StateError
from simulator.engine.snapshot import snapshot
from .availability import member_status
from .objects import key_for
from simulator.modules.net.runtime import sampled, sample

COUNTERS = ("Bits In", "Bits Out", "Packets In", "Packets Out", "Current Connections",
            "Maximum Connections", "Total Connections", "Total Requests", "Current Sessions")


def observe(edit, key, *, member=None, healthy):
    """Record a synthetic probe result. Callers advance the clock explicitly."""
    if healthy is not None and type(healthy) is not bool:
        raise StateError("health must be true, false or unknown")
    props = edit.get(key)
    if member is not None and member not in props["members"].value:
        raise StateError("pool member does not exist")
    from simulator.diagnostics.transitions import log_transitions
    log_transitions(edit)
    state = edit.runtime()
    health = state.facts.setdefault("ltm-health", {}).setdefault(edit.appliance, {})
    health.setdefault(key.pack(), {})[member or ""] = healthy
    if healthy is not False:
        state.facts.get("ltm-probe-failures", {}).get(edit.appliance, {}).get(key.pack(), {}).pop(member or "", None)
    state.event_cursor += 1
    record(state, edit.appliance, "health", object=key.pack(), member=member, healthy=healthy)
    edit.set_runtime(state, changed=[key])
    log_transitions(edit)


def _status(healthy):
    availability = {True: "available", False: "offline", None: "unknown"}[healthy]
    return {"Availability": availability, "State": "enabled",
            "Monitor Status": {True: "up", False: "down", None: "unchecked"}[healthy],
            "Session Status": "enabled"}


def _health(view, key, member, recorded):
    overrides = view.runtime().facts.get("ltm-health", {}).get(view.appliance, {}).get(key.pack(), {})
    status = recorded.get("Status", {}).get("Monitor Status")
    healthy = overrides.get(member, {"up": True, "down": False}.get(status))
    from simulator.training.environment import node_reachable
    if key.kind == "ltm.node" and key in set(view.keys()):
        if node_reachable(view,view.get(key)["address"].value) is False:
            healthy = False
    modeled = view.runtime().facts.get("environment-monitors",{}).get(view.appliance,{}).get(key.pack(),{}).get(member)
    if modeled is not None and healthy is not False:
        healthy = modeled["healthy"]
    faults = view.runtime().facts.get("instructor-live", {}).get("faults", {})
    clock = view.runtime().clock
    for fault in faults.values():
        if (fault["active"] and fault["device"] == view.appliance
                and fault["key"] == key.pack() and fault["member"] == member):
            elapsed = clock - fault["started"]
            if fault["behavior"] == "down" or elapsed % (fault["down"] + fault["up"]) < fault["down"]:
                healthy = False
    topology = sampled(view, key, member)
    if topology is not None:
        path = topology["reachable"]
        if path is False:
            return False
        if path is None and healthy is not False:
            return None
    return healthy


def _member_health(view, key, member, recorded):
    healthy = _health(view, key, member, recorded)
    node = key_for("ltm.node", member.rsplit(":", 1)[0], key.scope)
    node_recorded = view.runtime().facts.get("ltm-observations", {}).get(view.appliance, {}).get(node.pack(), {})
    if _health(view, node, "", node_recorded) is False:
        return False
    return healthy


def node_disables_member(view, pool, member):
    node = key_for("ltm.node", member.rsplit(":", 1)[0], pool.scope)
    if node not in set(view.keys()):
        return False
    properties = view.get(node)
    recorded = view.runtime().facts.get("ltm-observations", {}).get(view.appliance, {}).get(node.pack(), {})
    return (_health(view, node, "", recorded) is False
            or properties.get("session", Property(None)).value == "user-disabled"
            or properties.get("state", Property(None)).value == "user-down")


def member_configuration(properties):
    """Project administrative fields consistently, including legacy records."""
    result = deepcopy(properties)
    for member, values in result.get("members", Property({})).value.items():
        if values.get("session") not in ("user-enabled", "user-disabled"):
            values["session"] = "user-enabled"
        if values.get("state") not in ("user-up", "user-down"):
            values["state"] = "user-up"
    return result


def _traffic(view, key, member, recorded):
    stored = view.runtime().facts.get("ltm-counters", {}).get(view.appliance, {}).get(key.pack(), {})
    if member in stored:
        return {name: str(value) for name, value in stored[member].items()}
    return deepcopy(recorded.get("Traffic", {name: "0" for name in COUNTERS}))


def _observations(view, key):
    view = snapshot(view)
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
                if key_for("ltm.node", member.rsplit(":", 1)[0], pool_key.scope) == key:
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
            healthy = _member_health(view, key, name, baseline)
            node = key_for("ltm.node", name.rsplit(":", 1)[0], key.scope)
            status = {**baseline.get("Status", {}), **_status(healthy)}
            # Parent health affects availability, not this member's own probe result.
            status["Monitor Status"] = _status(_health(view, key, name, baseline))["Monitor Status"]
            outcome = view.runtime().facts.get("environment-monitors",{}).get(view.appliance,{}).get(key.pack(),{}).get(name)
            if outcome and status["Monitor Status"] == "down":
                status["Reason"] = "Simulator: " + outcome["reason"]
            topology = sampled(view, key, name)
            if topology is not None and topology["reachable"] is not True:
                status["Reason"] = "Simulator: " + topology["reason"]
            status.update({"Pool Name": key.name, "IP Address": config["address"],
                           "Port": name.rsplit(":", 1)[1]})
            node_props = {}
            if node in set(view.keys()):
                node_props = {k: p.value for k, p in view.get(node).items()}
            effective = dict(config)
            if node_props.get("state") == "user-down":
                effective["state"] = "user-down"
            if node_disables_member(view, key, name):
                effective["session"] = "user-disabled(parent)"
                effective["parent-reason"] = ("Simulator: parent node forced offline"
                                              if node_props.get("state") == "user-down"
                                              else "Simulator: parent node unavailable or disabled")
            members[name] = member_status(effective, {"Status": status,
                          "Traffic": _traffic(view, key, name, baseline)})
        active = sum(m["Status"]["Availability"] == "available" and
                     m["Status"]["State"] == "enabled" and
                     m["Status"]["Session Status"] == "enabled" for m in members.values())
        unknown = any(m["Status"]["Availability"] == "unknown" and
                      m["Status"]["State"] == "enabled" and
                      m["Status"]["Session Status"] == "enabled" for m in members.values())
        status = deepcopy(recorded.get("Status", {}))
        status.update({"Availability": "available" if active or unknown else "unavailable",
                       "State": "enabled", "Available Members": str(active),
                       "Current Active Members": str(active), "Total Members": str(len(members))})
        if not active or any(m["Status"]["Availability"] != "available" or m["Status"]["State"] != "enabled"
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
        pool = key_for("ltm.pool", props["pool"].value, key.scope)
        dependent = observations(view, pool)
        return {"Status": {"Availability": dependent["Status"]["Availability"], "State": "enabled"},
                "Traffic": _traffic(view, key, "", {})}
    raise StateError("no operational evaluator for this kind")


def observations(view, key):
    view = snapshot(view)
    result = _observations(view, key)
    baseline = view.runtime().facts.get("ltm-stat-resets", {}).get(view.appliance, {}).get(key.pack())
    if baseline:
        def apply(data, previous):
            for section in ("Status", "Traffic"):
                for field, old in previous.get(section, {}).items():
                    if field in data.get(section, {}) and field in COUNTERS:
                        if field in ("Current Connections", "Current Sessions"):
                            continue
                        if field == "Maximum Connections":
                            data[section][field] = str(previous.get("peak", 0))
                        else:
                            data[section][field] = str(max(0, int(data[section][field]) - int(old)))
            for member, values in data.get("members", {}).items():
                if member in previous.get("members", {}):
                    apply(values, previous["members"][member])
        apply(result, baseline)
    return result


def reset_statistics(edit, key):
    data = _observations(edit, key)
    def validate(values):
        for section in ("Status", "Traffic"):
            for field, value in values.get(section, {}).items():
                if field in COUNTERS and not value.isdigit():
                    raise StateError("reset requires raw integer counters")
        values["peak"] = int(values.get("Traffic", {}).get("Current Connections", "0"))
        for member in values.get("members", {}).values():
            validate(member)
    validate(data)
    state = edit.runtime()
    state.facts.setdefault("ltm-stat-resets", {}).setdefault(edit.appliance, {})[key.pack()] = data
    edit.set_runtime(state, changed=[key])


def workload_target(view, pool, virtual):
    """Resolve attribution once before sampling or advancing the exercise."""
    if virtual is not None:
        props = view.get(virtual)
        if "pool" not in props:
            raise StateError("workload VIP requires a default pool")
        selected = key_for("ltm.pool", props["pool"].value, virtual.scope)
        if pool is not None and pool != selected:
            raise StateError("workload pool does not match the VIP default pool")
        view.get(selected)
        return selected, virtual
    if pool is None:
        raise StateError("workload requires a pool or VIP")
    view.get(pool)
    candidates = [key for key in view.keys() if key.kind == "ltm.virtual"
                  and (props := view.get(key)).get("pool")
                  and key_for("ltm.pool", props["pool"].value, key.scope) == pool]
    if len(candidates) > 1:
        raise StateError("pool is shared by multiple VIPs; select a VIP for workload attribution")
    return pool, candidates[0] if candidates else None


def counter_values(data):
    values = {field: data.get(field, "0") for field in COUNTERS}
    if any(not value.isdigit() for value in values.values()):
        raise StateError("workload requires raw integer counters")
    return {field: int(value) for field, value in values.items()}


def _advance_step(edit, *, seconds, requests=0, pool=None, virtual=None):
    """Instructor workload: completed synthetic requests, no network activity."""
    if type(seconds) is not int or seconds < 0 or type(requests) is not int or requests < 0:
        raise StateError("nonnegative integer seconds and request count required")
    if requests and pool is None:
        raise StateError("workload requires positive time and a pool")
    from simulator.diagnostics.transitions import log_transitions
    log_transitions(edit)
    state = edit.runtime()
    if pool is not None:
        data = _observations(edit, pool)
        eligible = [name for name, value in data["members"].items()
                    if value["Status"]["Availability"] in ("available", "unknown")
                    and value["Status"]["State"] == "enabled"
                    and value["Status"]["Session Status"] == "enabled"]
        counters = state.facts.setdefault("ltm-counters", {}).setdefault(edit.appliance, {}).setdefault(pool.pack(), {})
        for name in data["members"]:
            if name not in counters:
                counters[name] = counter_values(data["members"][name]["Traffic"])
        vip_counters = None
        if virtual is not None and requests:
            stored = state.facts["ltm-counters"][edit.appliance].setdefault(virtual.pack(), {})
            if "" not in stored:
                stored[""] = counter_values(_traffic(edit, virtual, "", {}))
            vip_counters = stored[""]
        for _ in range(requests):
            if not eligible:
                break
            member = state.generator.choice(eligible)
            size = state.generator.randint(128, 1024)
            recipients = [counters[member]]
            if vip_counters is not None:
                recipients.append(vip_counters)
            for values in recipients:
                values["Bits In"] += size * 8
                values["Bits Out"] += size * 16
                values["Packets In"] += 1
                values["Packets Out"] += 2
                values["Maximum Connections"] = max(values["Maximum Connections"], 1)
                values["Total Connections"] += 1
                values["Total Requests"] += 1
            resets = state.facts.get("ltm-stat-resets", {}).get(edit.appliance, {})
            if virtual is not None and virtual.pack() in resets:
                resets[virtual.pack()]["peak"] = 1
            if pool.pack() in resets:
                resets[pool.pack()]["peak"] = max(1, resets[pool.pack()].get("peak", 0))
                if member in resets[pool.pack()].get("members", {}):
                    resets[pool.pack()]["members"][member]["peak"] = 1
            node = key_for("ltm.node", member.rsplit(":", 1)[0], pool.scope)
            if node.pack() in resets:
                resets[node.pack()]["peak"] = 1
    if requests:
        record(state, edit.appliance, "workload", object=pool.pack(), requested=requests,
               completed=requests if eligible else 0, virtual=virtual.pack() if virtual else None)
    state.clock += seconds
    pending = []
    for event in state.pending:
        if (event.get("type") == "health" and event["at"] <= state.clock
                and event.get("appliance", edit.appliance) == edit.appliance):
            key = ObjectKey.unpack(event["pool"])
            if key not in set(edit.keys()) or event["member"] not in edit.get(key)["members"].value:
                state.event_cursor += 1
                record(state, edit.appliance, "obsolete-event", object=event["pool"], member=event["member"])
                continue
            state.facts.setdefault("ltm-health", {}).setdefault(edit.appliance, {}).setdefault(key.pack(), {})[event["member"]] = event["healthy"]
            state.event_cursor += 1
            record(state, edit.appliance, "health", object=event["pool"], member=event["member"], healthy=event["healthy"])
        else:
            pending.append(event)
    state.pending = pending
    failures = state.facts.get("ltm-probe-failures", {}).get(edit.appliance, {})
    health = state.facts.setdefault("ltm-health", {}).setdefault(edit.appliance, {})
    for packed, members in failures.items():
        for member, failure in members.items():
            if state.clock - failure["since"] >= failure["timeout"]:
                if health.get(packed, {}).get(member) is not False:
                    record(state, edit.appliance, "monitor-timeout", object=packed, member=member)
                health.setdefault(packed, {})[member] = False
    state.event_cursor += 1
    edit.set_runtime(state)
    from simulator.training.environment import sample as sample_environment
    sample_environment(edit)
    log_transitions(edit)


def advance(edit, *, seconds, requests=0, pool=None, virtual=None, peers=()):
    """Advance in event/deadline order, distributing completed workload over time."""
    if type(seconds) is not int or seconds < 0 or type(requests) is not int or requests < 0:
        raise StateError("nonnegative integer seconds and request count required")
    if requests and (not seconds or (pool is None and virtual is None)):
        raise StateError("workload requires positive time and a pool or VIP")
    if requests:
        pool, virtual = workload_target(edit, pool, virtual)
    from simulator.training.environment import sample as sample_environment
    for device in (edit, *peers):
        sample(device)
        sample_environment(device)
    state = edit.runtime()
    start = state.clock
    end = start + seconds
    boundaries = {end}
    devices = {device.appliance for device in (edit, *peers)}
    for event in state.pending:
        if event.get("type") == "health" and event.get("appliance", edit.appliance) in devices:
            if start <= event["at"] <= end:
                boundaries.add(event["at"])
    for appliance in devices:
        for members in state.facts.get("ltm-probe-failures", {}).get(appliance, {}).values():
            for failure in members.values():
                deadline = failure["since"] + failure["timeout"]
                if start <= deadline <= end:
                    boundaries.add(deadline)
    allocated = 0
    for boundary in sorted(boundaries):
        count = (requests * (boundary - start) // seconds) if seconds else 0
        _advance_step(edit, seconds=boundary-edit.runtime().clock, requests=count-allocated, pool=pool, virtual=virtual)
        for device in peers:
            _advance_step(device, seconds=0)
        allocated = count


def probe(edit, pool, member, response):
    """Supply a synthetic HTTPS response. A failure must last through timeout."""
    if not isinstance(response, str) and response is not None:
        raise StateError("response must be text or absent")
    props = edit.get(pool)
    if member not in props["members"].value:
        raise StateError("pool member does not exist")
    sample(edit, pool=pool, member=member)
    if props.get("monitor", Property(None)).value in (None, "none", "http", "/Common/http"):
        raise StateError("synthetic HTTPS response requires a custom HTTPS monitor")
    from simulator.training.environment import monitor_key
    monitor = monitor_key(edit,props["monitor"].value,pool.scope)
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


def reconcile_configuration(state, appliance, old, new):
    """Keep per-appliance observations only while their configuration is valid."""
    keys = old.keys() | new.keys()
    changed = {key for key in keys if old.get(key) != new.get(key)}
    observation_buckets = ("ltm-health", "ltm-probe-failures", "ltm-observations", "network-probes")
    all_buckets = (*observation_buckets, "ltm-counters", "ltm-stat-resets")
    for key in keys:
        packed = key.pack()
        def discard(buckets):
            for bucket in buckets:
                state.facts.get(bucket, {}).get(appliance, {}).pop(packed, None)
        if key in changed and (key not in old or key not in new or (
            key.kind == "ltm.node" and old[key].get("address") != new[key].get("address")
        )):
            discard(all_buckets)
        elif key.kind == "ltm.pool" and key in new and key in old:
            before, after = old[key], new[key]
            monitor = after.get("monitor")
            if before.get("monitor") != monitor or (
                monitor and any(key_for("ltm.monitor."+protocol, monitor.value, key.scope) in changed for protocol in ("http","https"))
            ):
                discard(observation_buckets)
            old_members, new_members = before["members"].value, after["members"].value
            removed = {member for member in old_members
                       if member not in new_members or old_members[member]["address"] != new_members[member]["address"]}
            for member in removed:
                for bucket in ("ltm-health", "network-probes", "ltm-probe-failures", "ltm-counters"):
                    state.facts.get(bucket, {}).get(appliance, {}).get(packed, {}).pop(member, None)
                for bucket in ("ltm-stat-resets", "ltm-observations"):
                    state.facts.get(bucket, {}).get(appliance, {}).get(packed, {}).get("members", {}).pop(member, None)
