"""Persist derived LTM status transitions during mutations, never during reads."""
from simulator.engine.events import record
from simulator.modules.ltm.runtime import observations

FIELDS = ("Availability","State","Monitor Status","Session Status")



class StatusSnapshot:
    """Reuse one immutable runtime/configuration read across recursive projections."""
    def __init__(self, view):
        self.appliance = view.appliance
        self.state = view.runtime()
        self.objects = view.records()

    def runtime(self):
        return self.state

    def records(self):
        return self.objects

    def keys(self):
        return self.objects.keys()

    def get(self, key):
        return self.objects[key]

def log_transitions(edit):
    snapshot = StatusSnapshot(edit)
    current = {}
    reasons = {}
    for key in sorted(snapshot.keys(), key=lambda key:key.pack()):
        if key.kind not in ("ltm.node","ltm.pool","ltm.virtual"):
            continue
        data = observations(snapshot,key)
        name = "/" + "/".join((*key.scope,key.name))
        rows = [("",data)]
        rows.extend(data.get("members",{}).items())
        for member, values in rows:
            status = {field:values["Status"][field] for field in FIELDS if field in values["Status"]}
            identifier = key.pack() + "#" + member
            props = snapshot.get(key)
            monitor = props.get("monitor")
            address = props["members"].value[member]["address"] if member else props.get("address")
            if hasattr(address,"value"):
                address = address.value
            reason = values["Status"].get("Reason","Simulator health observation changed")
            if status.get("Monitor Status") == "down" and ("administratively" in reason or "parent node" in reason):
                reason = "Simulator health observation failed"
            reasons[identifier] = reason
            current[identifier] = {
                "object":name,"kind":"ltm.pool-member" if member else key.kind,
                "member":member,"status":status,"monitor":monitor.value if monitor else None,"address":address}
    state = snapshot.state
    cache = state.facts.setdefault("ltm-status-cache",{})
    previous = cache.get(edit.appliance)
    changes = []
    for identifier,entry in current.items():
        before = previous.get(identifier) if previous else None
        changed = before is not None and before["status"] != entry["status"]
        entry["changed_at"] = state.clock if changed or before is None else before.get("changed_at",state.clock)
        monitor_changed = before is None or before["status"].get("Monitor Status") != entry["status"].get("Monitor Status")
        entry["monitor_changed_at"] = state.clock if monitor_changed else before.get("monitor_changed_at",before.get("changed_at",state.clock))
        if changed:
            changes.append((identifier,entry,before))
    order = {"ltm.node":0,"ltm.pool-member":1,"ltm.pool":2,"ltm.virtual":3}
    for identifier,entry,before in sorted(changes,key=lambda row:(order[row[1]["kind"]],row[0])):
        record(state,edit.appliance,"status-transition",object=entry["object"],
               kind=entry["kind"],member=entry["member"],monitor=entry["monitor"],address=entry["address"],
               previous=before["status"],current=entry["status"],previous_since=before.get("monitor_changed_at",before.get("changed_at",state.clock)),
               reason=reasons[identifier])
    cache[edit.appliance] = current
    edit.set_runtime(state,changed=[])
