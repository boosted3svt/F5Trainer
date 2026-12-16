"""Persistent instructor controls and deterministic one-second live ticks."""
from contextlib import contextmanager
from copy import deepcopy
import fcntl

from simulator.engine.events import record, rotate
from simulator.diagnostics.transitions import log_transitions
from simulator.engine.state import ObjectKey, StateError
from simulator.modules.cm import pair
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import _advance_step, advance, workload_target
from .completion import check as check_completion


def settings(state):
    return state.facts.setdefault("instructor-live", {
        "version": 1, "paused": False, "generation": 0, "streams": {}, "faults": {}, "next_id": 0})


@contextmanager
def control_lock(root):
    with (root / "control.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def initialize(repo):
    with repo.command(), repo.edit("appliance") as edit:
        state = edit.runtime()
        rotate(state)
        cfg = settings(state)
        cfg["generation"] += 1
        edit.set_runtime(state, changed=[])
        check_completion(repo)


def snapshot(view):
    return deepcopy(settings(view.runtime()))


def target_exists(view, key, member):
    return key in set(view.keys()) and (not member or member in view.get(key)["members"].value)


def configure(repo, device, data):
    action = data["action"]
    with repo.edit(device) as edit:
        log_transitions(edit)
        state = edit.runtime()
        cfg = settings(state)
        if action in ("pause", "resume"):
            if action == "resume" and state.facts.get("exercise-completion"):
                raise StateError("This exercise is completed. Start a scenario or restore an earlier checkpoint for another attempt.")
            cfg["paused"] = action == "pause"
            cfg["generation"] += 1
        elif action == "traffic":
            vip = key_for("ltm.virtual", data["virtual"], ("Common",))
            workload_target(edit, None, vip)
            rate = int(data["rate"])
            if not 0 <= rate <= 1000:
                raise StateError("Choose a rate from 0 to 1000 requests per second.")
            name = device + ":" + vip.pack()
            cfg["streams"][name] = {"device": device, "virtual": vip.pack(),
                                     "rate": rate, "active": True, "error": ""}
        elif action == "failure":
            kind = data["kind"]
            if kind not in ("member", "node"):
                raise StateError("Choose a supported fault type.")
            key = key_for("ltm.pool" if kind == "member" else "ltm.node",
                          data["pool"] if kind == "member" else data["node"], ("Common",))
            member = data["member"] if kind == "member" else ""
            if not target_exists(edit, key, member):
                raise StateError("Choose an existing target.")
            behavior = data["behavior"]
            if behavior not in ("down", "flap"):
                raise StateError("Choose a supported failure behavior.")
            down = int(data.get("down") or 5)
            up = int(data.get("up") or 10)
            if not 1 <= down <= 3600 or not 1 <= up <= 3600:
                raise StateError("Durations must be from 1 to 3600 seconds.")
            if any(f["device"] == device and f["key"] == key.pack() and f["member"] == member
                   for f in cfg["faults"].values()):
                raise StateError("This target already has a fault. Use its Start, Stop or Delete control.")
            cfg["next_id"] += 1
            cfg["faults"][str(cfg["next_id"])] = {
                "device": device, "key": key.pack(), "member": member, "behavior": behavior,
                "down": down, "up": up, "started": state.clock, "active": True, "error": ""}
        elif action in ("start-fault", "stop-fault", "delete-fault"):
            identifier = data["id"]
            fault = cfg["faults"].get(identifier)
            if not fault or fault["device"] != device:
                raise StateError("Fault no longer exists on this device.")
            if action == "delete-fault":
                del cfg["faults"][identifier]
            else:
                if action == "start-fault" and not target_exists(edit, ObjectKey.unpack(fault["key"]), fault["member"]):
                    raise StateError("The fault target no longer exists.")
                fault.update(active=action == "start-fault", started=state.clock, error="")
        elif action in ("start-traffic", "stop-traffic", "delete-traffic"):
            identifier = data["id"]
            stream = cfg["streams"].get(identifier)
            if not stream or stream["device"] != device:
                raise StateError("Traffic generator no longer exists on this device.")
            if action == "delete-traffic":
                del cfg["streams"][identifier]
            else:
                if action == "start-traffic":
                    workload_target(edit, None, ObjectKey.unpack(stream["virtual"]))
                stream.update(active=action == "start-traffic", error="")
        else:
            raise StateError("Unknown live control.")
        record(state, device, "instructor-" + action, target=data.get("member") or data.get("node") or data.get("virtual") or data.get("id", ""))
        edit.set_runtime(state)
        log_transitions(edit)


def tick(repo):
    """One second for the entire world, with all owner-local streams."""
    with repo.command(), repo.edit("appliance") as primary:
        if check_completion(repo):
            return
        state = primary.runtime()
        cfg = settings(state)
        if cfg["paused"]:
            return
        ha = state.facts.get("ha")
        devices = ("appliance", "peer") if ha else ("appliance",)
        owner = pair.peer_ids(ha)[ha["owner"]] if ha else "appliance"
        # Apply due scenario events and sample topology before this interval's traffic.
        if ha:
            with repo.edit("peer") as peer:
                advance(primary, seconds=0, peers=(peer,))
        else:
            advance(primary, seconds=0)
        if check_completion(repo):
            return
        for device in devices:
            with repo.edit(device) as edit:
                state = edit.runtime()
                cfg = settings(state)
                for fault in cfg["faults"].values():
                    if fault["device"] == device and fault["active"]:
                        if not target_exists(edit, ObjectKey.unpack(fault["key"]), fault["member"]):
                            fault.update(active=False, error="Target removed")
                for stream in cfg["streams"].values():
                    if stream["device"] != device or not stream["active"]:
                        continue
                    try:
                        workload_target(edit, None, ObjectKey.unpack(stream["virtual"]))
                    except StateError:
                        stream.update(active=False, error="VIP or default pool removed")
                edit.set_runtime(state, changed=[])
                if device == owner:
                    for identifier, stream in list(cfg["streams"].items()):
                        if stream["device"] != device or not stream["active"] or not stream["rate"]:
                            continue
                        try:
                            with repo.edit(device) as workload:
                                pool, vip = workload_target(workload, None, ObjectKey.unpack(stream["virtual"]))
                                _advance_step(workload, seconds=0, requests=stream["rate"], pool=pool, virtual=vip)
                        except StateError as error:
                            state = edit.runtime()
                            settings(state)["streams"][identifier].update(active=False, error=str(error))
                            record(state, device, "traffic-stopped", target=stream["virtual"], reason=str(error))
                            edit.set_runtime(state, changed=[])
        if ha:
            with repo.edit("peer") as peer:
                advance(primary, seconds=1, peers=(peer,))
        else:
            advance(primary, seconds=1)
        state = primary.runtime()
        for fault in settings(state)["faults"].values():
            if not fault["active"]:
                continue
            elapsed = state.clock - fault["started"]
            failed = fault["behavior"] == "down" or elapsed % (fault["down"] + fault["up"]) < fault["down"]
            if failed != fault.get("last_failed", True):
                record(state, fault["device"], "fault-down" if failed else "fault-healthy-interval",
                       object=fault["key"], member=fault["member"])
            fault["last_failed"] = failed
        primary.set_runtime(state, changed=[])
        check_completion(repo)
