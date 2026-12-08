"""Instructor-only preparation and reset of the minimal MVP exercise."""
import argparse
from io import StringIO
from pathlib import Path

from simulator.cli.shell import build_registry, replay
from simulator.engine.state import ObjectKey, StateError
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.runtime import observe

COMMANDS = (
    "create ltm pool training_pool load-balancing-mode round-robin monitor http members add { 192.0.2.10:80 192.0.2.11:80 }",
    "create ltm virtual training_vip destination 198.51.100.10:80 profiles add { tcp http } pool training_pool source-address-translation { type automap }",
    'create ltm monitor https training_https defaults-from https interval 5 timeout 16 send "GET /health" recv "200 OK"',
    "modify ltm pool training_pool monitor training_https",
    "save sys config",
)


def prepare(path):
    path = Path(path)
    # Reserve a new file so a retry cannot overwrite an existing exercise.
    with path.open("xb"):
        pass
    repo = open_repository(path, seed=42)
    registry = build_registry()
    register(registry, repo)
    errors = StringIO()
    if replay(COMMANDS, registry, StringIO(), errors):
        raise StateError(errors.getvalue())
    pool = ObjectKey(("Common",), "ltm.pool", "training_pool")
    with repo.edit("appliance") as edit:
        for member in edit.get(pool)["members"].value:
            observe(edit, pool, member=member, healthy=True)
        state = edit.runtime()
        state.pending.append({"type": "health", "appliance": "appliance", "at": 10, "pool": pool.pack(),
                              "member": "192.0.2.11:80", "healthy": False})
        edit.set_runtime(state)
    return repo


def main():
    parser = argparse.ArgumentParser(description="F5Trainer instructor controls")
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("action", choices=("prepare", "checkpoint", "reset"))
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--scenario", type=Path, help="version-1 JSON exercise for prepare")
    args = parser.parse_args()
    if args.scenario and args.action != "prepare":
        parser.error("--scenario is only valid with prepare")
    if args.action != "prepare" and not args.checkpoint:
        parser.error("--checkpoint is required")
    try:
        if args.scenario:
            from .scenario import load_scenario
            repo = load_scenario(args.database, args.scenario)
        else:
            repo = prepare(args.database) if args.action == "prepare" else open_repository(args.database)
        if args.action == "checkpoint":
            repo.checkpoint(args.checkpoint)
        elif args.action == "reset":
            repo.restore_checkpoint(args.checkpoint)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Instructor error: {error}\n")


if __name__ == "__main__":
    main()
