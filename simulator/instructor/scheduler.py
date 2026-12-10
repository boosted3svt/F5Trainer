"""Single container-owned wall-clock adapter for the deterministic live engine."""
import fcntl
from pathlib import Path
import signal
import time

from simulator.appliance import open_repository
from simulator.training import live


def main():
    root = Path("/data/world")
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    with (root / "scheduler.lock").open("a") as singleton:
        fcntl.flock(singleton, fcntl.LOCK_EX | fcntl.LOCK_NB)
        repo = open_repository(root / "exercise.sqlite")
        with live.control_lock(root):
            live.initialize(repo)
        generation = None
        anchor = time.monotonic()
        while running:
            time.sleep(.2)
            with live.control_lock(root):
                with repo.read("appliance") as view:
                    cfg = live.snapshot(view)
                now = time.monotonic()
                if cfg["generation"] != generation or cfg["paused"]:
                    generation, anchor = cfg["generation"], now
                elif now - anchor >= 1:
                    live.tick(repo)
                    # Discard service downtime and long stalls instead of replaying a backlog.
                    anchor = now if now - anchor >= 2 else anchor + 1


if __name__ == "__main__":
    main()
