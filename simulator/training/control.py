"""Instructor-only event, clock and review operations."""
from copy import deepcopy

from simulator.engine.state import StateError
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import advance, observe, probe
from .scenario import health_input
from .grading import grade


def step(repo, *, seconds, requests=0, pool=None):
    with repo.edit("appliance") as edit:
        target = key_for("ltm.pool", pool, ("Common",)) if pool else None
        advance(edit, seconds=seconds, requests=requests, pool=target)


def inject(repo, *, pool, member, healthy, at=None):
    value = {"pool": pool, "member": member, "healthy": healthy}
    if at is not None:
        value["at"] = at
    key = health_input(value, timed=at is not None)
    with repo.edit("appliance") as edit:
        if member not in edit.get(key)["members"].value:
            raise StateError("fault references a missing pool member")
        if at is None:
            observe(edit, key, member=member, healthy=healthy)
        else:
            state = edit.runtime()
            if at < state.clock:
                raise StateError("cannot schedule an event in the past")
            state.pending.append({"type": "health", "appliance": "appliance", "at": at,
                                  "pool": key.pack(), "member": member, "healthy": healthy})
            state.pending.sort(key=lambda event: event["at"])
            edit.set_runtime(state, changed=[])


def report(repo, action):
    with repo.read("appliance") as view:
        state = view.runtime()
        if action == "grade":
            return grade(view)
        training = state.facts.get("training", {}).get("appliance", {})
        if action == "review":
            return {"grade": grade(view), "history": deepcopy(training.get("history", [])),
                    "events": deepcopy(state.facts.get("ltm-log", {}).get("appliance", [])),
                    "faults": deepcopy(training.get("faults", []))}
        return {"simulation_time": state.clock, "event_cursor": state.event_cursor,
                "pending": deepcopy(state.pending), "scenario": training.get("id"),
                "commands_recorded": len(training.get("history", []))}


def probe_response(repo, *, pool, member, response):
    with repo.edit("appliance") as edit:
        probe(edit, key_for("ltm.pool", pool, ("Common",)), member, response)
