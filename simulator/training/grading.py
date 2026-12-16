"""Declarative objectives. No evaluation of code supplied by a scenario."""
from simulator.engine.state import StateError, encode
from simulator.engine.snapshot import snapshot
from simulator.modules.ltm.objects import key_for, SPECS, effective
from simulator.modules.ltm.runtime import observations
from simulator.modules.net.objects import SPECS as NET_SPECS

KINDS = {"ltm.node", "ltm.pool", "ltm.virtual", "ltm.monitor.https", "ltm.monitor.http", "ltm.rule"} | {spec.kind for spec in (*SPECS, *NET_SPECS)}


def target_key(target):
    if not isinstance(target, dict) or set(target) - {"kind", "name", "member"}:
        raise StateError("invalid objective target")
    if target.get("kind") not in KINDS or not isinstance(target.get("name"), str):
        raise StateError("objective target requires a supported kind and name")
    if "member" in target and (target["kind"] != "ltm.pool" or not isinstance(target["member"], str)):
        raise StateError("member target requires a pool")
    return key_for(target["kind"], target["name"], ("Common",))


def fields_for(target):
    if "member" in target:
        return {"exists", "address", "session", "state", "availability", "administratively_disabled"}
    kind = target["kind"]
    fields = {"exists"}
    for spec in (*SPECS, *NET_SPECS):
        if spec.kind == kind:
            fields.update(spec.fields)
    legacy = {
        "ltm.node": {"address", "description", "monitor", "session", "state"},
        "ltm.pool": {"monitor", "members", "member_count", "member_names", "load-balancing-mode"},
        "ltm.virtual": {"destination", "pool", "profiles", "persist", "rules", "source-address-translation"},
        "ltm.monitor.https": {"defaults-from", "interval", "timeout", "send", "recv"},
        "ltm.monitor.http": {"defaults-from", "interval", "timeout", "send", "recv"},
        "ltm.rule": {"body"},
    }
    fields.update(legacy.get(kind, set()))
    if kind in ("ltm.node", "ltm.pool", "ltm.virtual"):
        fields.update(("availability", "administratively_disabled"))
    return fields


def validate(objectives, view):
    if not isinstance(objectives, list):
        raise StateError("objectives must be a list")
    ids = set()
    for objective in objectives:
        if not isinstance(objective, dict) or set(objective) - {"id", "type", "target", "any_of", "operation", "description", "allow_missing"}:
            raise StateError("invalid objective fields")
        if not isinstance(objective.get("id"), str) or not objective["id"] or objective["id"] in ids:
            raise StateError("objective IDs must be nonempty and unique")
        ids.add(objective["id"])
        key = target_key(objective.get("target"))
        allow_missing = objective.get("allow_missing",False)
        if type(allow_missing) is not bool:
            raise StateError("allow_missing must be boolean")
        if key not in set(view.keys()):
            if not allow_missing:
                raise StateError("objective references a missing object")
        else:
            props = view.get(key)
            if "member" in objective["target"] and objective["target"]["member"] not in props["members"].value and not allow_missing:
                raise StateError("objective references a missing member")
        if objective.get("type") == "observation":
            if objective.get("operation", "show") not in ("list", "show"):
                raise StateError("observation operation must be list or show")
            if "any_of" in objective:
                raise StateError("observation objective cannot have state conditions")
        elif objective.get("type") == "state_assertion":
            if "operation" in objective:
                raise StateError("state objective cannot specify an operation")
            alternatives = objective.get("any_of")
            if not isinstance(alternatives, list) or not alternatives:
                raise StateError("state objective requires any_of alternatives")
            for alternative in alternatives:
                if not isinstance(alternative, dict) or not alternative or alternative.keys() - fields_for(objective["target"]):
                    raise StateError("unknown state assertion")
                for field, value in alternative.items():
                    if field in ("exists", "administratively_disabled") and type(value) is not bool:
                        raise StateError("invalid assertion value type")
                    if field == "member_count" and (type(value) is not int or value < 0):
                        raise StateError("member_count must be a nonnegative integer")
                    if field == "member_names" and (not isinstance(value,list) or any(not isinstance(v,str) for v in value) or len(value) != len(set(value))):
                        raise StateError("member_names must be unique strings")
                    encode(value)
        else:
            raise StateError("unsupported objective type")



def matches(actual, field, expected):
    if field not in actual:
        return False
    observed = actual[field]
    if field in ("member_names","profiles") and isinstance(expected,list) and isinstance(observed,list):
        return sorted(observed,key=repr) == sorted(expected,key=repr)
    return observed == expected


def grade(view):
    view = snapshot(view)
    training = view.runtime().facts.get("training", {}).get(view.appliance)
    if training is None:
        raise StateError("this exercise has no training rubric")
    trace = training.get("history", [])
    results = []
    keys = set(view.keys())
    for objective in training["objectives"]:
        target = objective["target"]
        key = target_key(target)
        member = target.get("member")
        identifier = key.pack() + ("#" + member if member else "")
        if objective["type"] == "observation":
            passed = any(entry["success"] and entry["operation"] == objective.get("operation", "show")
                         and identifier in entry.get("observed", []) for entry in trace)
        else:
            actual = {"exists": key in keys}
            if actual["exists"]:
                props = effective(view, key)
                if member:
                    values = props["members"].value.get(member)
                    actual["exists"] = values is not None
                    if values:
                        actual.update(values)
                else:
                    actual.update({field: prop.value for field, prop in props.items()})
                    if key.kind == "ltm.pool":
                        actual["member_count"] = len(props["members"].value)
                        actual["member_names"] = sorted(props["members"].value)
                if actual["exists"] and key.kind in ("ltm.node", "ltm.pool", "ltm.virtual"):
                    data = observations(view, key)
                    if member:
                        data = data["members"][member]
                    actual["availability"] = data["Status"]["Availability"]
                    disabled = actual.get("session") == "user-disabled" or actual.get("state") == "user-down"
                    if member:
                        node = key_for("ltm.node", member.rsplit(":", 1)[0], key.scope)
                        if node in keys:
                            node_props = view.get(node)
                            disabled = disabled or any(
                                node_props.get(field) and node_props[field].value == value
                                for field, value in (("session", "user-disabled"), ("state", "user-down")))
                    actual["administratively_disabled"] = bool(disabled)
            passed = any(all(matches(actual, field, value) for field, value in alternative.items())
                         for alternative in objective["any_of"])
        results.append({"id": objective["id"], "description":objective.get("description",objective["id"]), "passed": passed, "type": objective["type"],
                        "target": target,
                        "evidence": {"viewed": passed} if objective["type"] == "observation" else actual,
                        "accepted_conditions": objective.get("any_of", [])})
    return {"scenario": training["id"], "simulation_time": view.runtime().clock,
            "passed": bool(results) and all(result["passed"] for result in results),
            "completion": view.runtime().facts.get("exercise-completion"),
            "objectives": results,
            "observation_note": "Recorded output exposure does not establish trainee understanding."}
