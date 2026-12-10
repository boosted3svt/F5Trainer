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
    for key in sorted(snapshot.keys(), key=lambda key:key.pack()):
        if key.kind not in ("ltm.node","ltm.pool","ltm.virtual"):
            continue
        data = observations(snapshot,key)
        name = "/" + "/".join((*key.scope,key.name))
        rows = [("",data)]
        rows.extend(data.get("members",{}).items())
        for member, values in rows:
            status = {field:values["Status"][field] for field in FIELDS if field in values["Status"]}
            current[key.pack() + "#" + member] = {
                "object":name,"kind":"ltm.pool-member" if member else key.kind,
                "member":member,"status":status}
    state = snapshot.state
    cache = state.facts.setdefault("ltm-status-cache",{})
    previous = cache.get(edit.appliance)
    if previous is not None:
        for identifier, entry in current.items():
            before = previous.get(identifier)
            if before is not None and before["status"] != entry["status"]:
                record(state,edit.appliance,"status-transition",object=entry["object"],
                       kind=entry["kind"],member=entry["member"],
                       previous=before["status"],current=entry["status"],
                       reason="Simulator synthetic operational status change")
    cache[edit.appliance] = current
    edit.set_runtime(state,changed=[])
