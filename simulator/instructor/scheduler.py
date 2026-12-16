"""Single container-owned wall-clock adapter for the deterministic live engine."""
import fcntl
import logging
from pathlib import Path
import signal
import time

from simulator.appliance import open_repository
from simulator.training import live
from simulator.engine.state import StorageBusy


def run(root, stopped):
    with (root / "scheduler.lock").open("a") as singleton:
        fcntl.flock(singleton, fcntl.LOCK_EX | fcntl.LOCK_NB)
        repo = None
        while repo is None and not stopped():
            try:
                candidate = open_repository(root / "exercise.sqlite")
                with live.control_lock(root):
                    live.initialize(candidate)
                repo = candidate
            except StorageBusy as error:
                logging.warning("%s; scheduler initialization will retry", error)
                time.sleep(.2)
        generation = None
        anchor = time.monotonic()
        while not stopped():
            time.sleep(.2)
            try:
                with live.control_lock(root):
                    with repo.read("appliance") as view:
                        cfg = live.snapshot(view)
                    now = time.monotonic()
                    if cfg["generation"] != generation or cfg["paused"]:
                        generation, anchor = cfg["generation"], now
                    elif now - anchor >= 1:
                        live.tick(repo)
                        finished = time.monotonic()
                        # Slow ticks must leave breathing room, not schedule an
                        # immediate backlog that starves instructor/trainee edits.
                        anchor = finished if finished - now >= 1 or now - anchor >= 2 else anchor + 1
            except StorageBusy as error:
                logging.warning("%s; live tick will retry", error)
                anchor = time.monotonic()


def main():
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    run(Path("/data/world"), lambda: not running)


if __name__ == "__main__":
    main()
