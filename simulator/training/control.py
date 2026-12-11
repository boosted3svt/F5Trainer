"""Instructor-only event, clock and review operations."""
from copy import deepcopy

from simulator.engine.state import StateError
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import advance, observe, probe
from .scenario import health_input
from .grading import grade


def step(repo, *, seconds, requests=0, pool=None, virtual=None, appliance="appliance"):
    from simulator.modules.cm.pair import other, peer_ids
    from .completion import check
    if check(repo):
        raise StateError("This exercise is completed. Start a scenario or restore an earlier checkpoint for another attempt.")
    target = key_for("ltm.pool", pool, ("Common",)) if pool else None
    vip = key_for("ltm.virtual", virtual, ("Common",)) if virtual else None
    with repo.command(), repo.edit(appliance) as edit:
        state = edit.runtime()
        if "instructor-live" in state.facts and not state.facts["instructor-live"]["paused"]:
            raise StateError("Pause the live exercise before manually advancing time.")
        config = state.facts.get("ha")
        def advance_attempt(peers=()):
            graded = any(training.get("objectives") for training in state.facts.get("training", {}).values())
            if graded and type(seconds) is int and seconds > 0 and type(requests) is int and requests >= 0:
                advance(edit, seconds=0, peers=peers)
                if check(repo):
                    return
                allocated = 0
                for elapsed in range(1, seconds + 1):
                    count = requests * elapsed // seconds
                    advance(edit, seconds=1, requests=count-allocated, pool=target, virtual=vip, peers=peers)
                    allocated = count
                    if check(repo):
                        break
            else:
                advance(edit, seconds=seconds, requests=requests, pool=target, virtual=vip, peers=peers)
                check(repo)
        if config:
            if requests and peer_ids(config)[config["owner"]] != appliance:
                raise StateError("workload must target the traffic-group owner")
            with repo.edit(other(appliance)) as peer:
                advance_attempt((peer,))
        else:
            advance_attempt()


def inject(repo, *, pool, member, healthy, at=None, appliance="appliance"):
    value = {"pool": pool, "member": member, "healthy": healthy}
    if at is not None:
        value["at"] = at
    key = health_input(value, timed=at is not None)
    with repo.command(), repo.edit(appliance) as edit:
        if member not in edit.get(key)["members"].value:
            raise StateError("fault references a missing pool member")
        if at is None:
            observe(edit, key, member=member, healthy=healthy)
        else:
            state = edit.runtime()
            if at < state.clock:
                raise StateError("cannot schedule an event in the past")
            state.pending.append({"type": "health", "appliance": appliance, "at": at,
                                  "pool": key.pack(), "member": member, "healthy": healthy})
            state.pending.sort(key=lambda event: event["at"])
            edit.set_runtime(state, changed=[])
        from .completion import check
        check(repo)


def report(repo, action, appliance="appliance"):
    with repo.read(appliance) as view:
        state = view.runtime()
        if action == "grade":
            return grade(view)
        training = state.facts.get("training", {}).get(appliance, {})
        if action == "review":
            return {"grade": grade(view), "history": deepcopy(training.get("history", [])),
                    "events": deepcopy(state.facts.get("ltm-log", {}).get(appliance, [])),
                    "faults": deepcopy(training.get("faults", []))}
        return {"simulation_time": state.clock, "event_cursor": state.event_cursor,
                "pending": deepcopy(state.pending), "scenario": training.get("id"),
                "completion": deepcopy(state.facts.get("exercise-completion")),
                "commands_recorded": len(training.get("history", []))}


def probe_response(repo, *, pool, member, response, appliance="appliance"):
    with repo.command(), repo.edit(appliance) as edit:
        probe(edit, key_for("ltm.pool", pool, ("Common",)), member, response)
        from .completion import check
        check(repo)
