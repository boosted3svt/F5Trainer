"""Synthetic event records shared by runtime and virtual log projections."""

LOG_LIMIT = 200


def _trim(state, bucket, appliance, entries):
    removed = max(0, len(entries) - LOG_LIMIT)
    if removed:
        del entries[:-LOG_LIMIT]
        counts = state.facts.setdefault("log-rotation", {}).setdefault(bucket, {})
        counts[appliance] = counts.get(appliance, 0) + removed


def rotate(state):
    """Compact legacy logs at startup without discarding configuration/evidence."""
    for appliance, entries in state.facts.get("ltm-log", {}).items():
        traffic = [event for event in entries if event["event"] == "workload"]
        if traffic:
            state.facts.setdefault("workload-log", {}).setdefault(appliance, []).extend(traffic)
            entries[:] = [event for event in entries if event["event"] != "workload"]
        _trim(state, "ltm-log", appliance, entries)
    for appliance, entries in state.facts.get("workload-log", {}).items():
        _trim(state, "workload-log", appliance, entries)


def record(state, appliance, event, **details):
    bucket = "workload-log" if event == "workload" else "ltm-log"
    entries = state.facts.setdefault(bucket, {}).setdefault(appliance, [])
    sequence = entries[-1]["sequence"] + 1 if entries else 1
    entries.append({"sequence": sequence, "clock": state.clock, "event": event, **details})
    _trim(state, bucket, appliance, entries)
