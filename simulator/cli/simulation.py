"""Explicit simulator-only controls shared with the instructor dashboard."""
from simulator.engine.state import StateError
from simulator.training import live

from .parser import CommandError
from .registry import Arguments, Operation, Result


def register(registry, repo, appliance):
    last_status = "PAUSED"

    def status():
        nonlocal last_status
        try:
            with repo.read(appliance) as view:
                facts = view.runtime().facts
                paused = facts.get("instructor-live", {}).get("paused", False)
                last_status = "PAUSED" if paused or facts.get("exercise-completion") else "RUNNING"
        except StateError:
            # Rendering must not enter prompt-toolkit's exception dialog during
            # a transient read/open failure. Commands still report storage
            # errors normally; the next redraw retries this read-only label.
            pass
        return last_status

    def handler(action):
        def control(context, args):
            try:
                # Registry command transactions serialize this setting with
                # ticks and GUI writes. Do not acquire the GUI file lock after
                # the database writer lock: that would invert scheduler order.
                live.configure(repo, appliance, {"action": action})
            except StateError as error:
                raise CommandError(str(error)) from error
            return Result("Simulator paused." if action == "pause" else "Simulator running.")
        return control

    registry.simulation_status = status
    for name, action in (("simpause", "pause"), ("simrun", "resume")):
        registry.register(Operation(name, (), Arguments(), handler(action)))


def prompt(registry, context, hostname):
    status = getattr(registry, "simulation_status", lambda: "PAUSED")()
    if context.shell == "bash":
        return f"[trainee@{hostname}][{status}] ~ $ "
    location = "/" + "/".join(context.module)
    return f"trainee@({hostname})({status})({location})(tmos)# "
