"""Atomic synthetic administration audit; never writes host log files."""
from simulator.engine.events import record
from .objects import key_for


def record_changes(edit, key, before, after):
    """Record actual administrative intent changes, separately from health."""
    changes = []
    if key.kind == "ltm.node":
        targets = [(None, {k: p.value for k, p in before.items()},
                    {k: p.value for k, p in after.items()})]
    elif key.kind == "ltm.pool":
        old = before["members"].value
        targets = [(member, old[member], values)
                   for member, values in after["members"].value.items() if member in old]
    else:
        return
    for member, old, new in targets:
        fields = {field: {"before": old.get(field, default), "after": new.get(field, default)}
                  for field, default in (("session", "user-enabled"), ("state", "user-up"))
                  if old.get(field, default) != new.get(field, default)}
        if fields:
            changes.append({"object": key.pack(), "member": member, "changes": fields})
    if not changes:
        return
    state = edit.runtime()
    audit = state.facts.setdefault("audit-log", {}).setdefault(edit.appliance, [])
    for change in changes:
        audit.append({"sequence": len(audit) + 1, "clock": state.clock,
                      "event": "administrative-change", **change})
        record(state, edit.appliance, "administrative-state-change", **change)
    if key.kind == "ltm.node":
        for pool, props in edit.records().items():
            if pool.kind != "ltm.pool":
                continue
            for member in props["members"].value:
                if key_for("ltm.node", member.rsplit(":", 1)[0], pool.scope) == key:
                    record(state, edit.appliance, "parent-administrative-state-change",
                           object=pool.pack(), member=member, parent=key.pack())
    edit.set_runtime(state, changed=[key])
    from simulator.diagnostics.transitions import log_transitions
    log_transitions(edit)
