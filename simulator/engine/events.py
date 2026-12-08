"""Synthetic event records shared by runtime and virtual log projections."""


def record(state, appliance, event, **details):
    entries = state.facts.setdefault("ltm-log", {}).setdefault(appliance, [])
    entries.append({"sequence": len(entries) + 1, "clock": state.clock, "event": event, **details})
