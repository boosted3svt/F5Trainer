"""Latch successful graded attempts and freeze their shared exercise clock."""
from simulator.engine.events import record
from .grading import grade


def check(repo):
    """Called by mutations, never rendering. Paired rubrics must all pass."""
    with repo.command():
        with repo.read("appliance") as view:
            state = view.runtime()
            if state.facts.get("exercise-completion"):
                return True
            devices = [device for device, training in state.facts.get("training", {}).items()
                       if training.get("objectives")]
        results = {}
        for device in devices:
            with repo.read(device) as view:
                results[device] = grade(view)
        if not results or not all(result["passed"] for result in results.values()):
            return False
        from .live import settings
        with repo.edit("appliance") as edit:
            state = edit.runtime()
            state.facts["exercise-completion"] = {
                "version": 1, "clock": state.clock,
                "devices": {device: {"scenario": result["scenario"],
                                     "objectives": len(result["objectives"])}
                            for device, result in results.items()}}
            cfg = settings(state)
            cfg["paused"] = True
            cfg["generation"] += 1
            for device in results:
                record(state, device, "exercise-completed", objectives=len(results[device]["objectives"]))
            edit.set_runtime(state, changed=[])
        return True
