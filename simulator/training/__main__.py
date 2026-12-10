"""Instructor-only preparation and reset of the minimal MVP exercise."""
import argparse
import json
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
    parser.add_argument("action", choices=("prepare", "checkpoint", "reset", "advance", "fault", "recover", "probe", "status", "grade", "review", "ha-link", "ha-trust"))
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--scenario", type=Path, help="version-1 or version-2 JSON exercise for prepare")
    parser.add_argument("--seconds", type=int, default=0)
    parser.add_argument("--requests", type=int, default=0)
    parser.add_argument("--pool")
    parser.add_argument("--virtual", help="VIP receiving synthetic workload")
    parser.add_argument("--member")
    parser.add_argument("--at", type=int)
    parser.add_argument("--response", help="synthetic probe response; omission represents failure")
    parser.add_argument("condition", nargs="?", choices=("up", "down"), help="ha-link or ha-trust condition")
    parser.add_argument("--peer", help="device name for peer-local instructor controls")
    args = parser.parse_args()
    if (args.action in ("ha-link", "ha-trust")) != (args.condition is not None):
        parser.error("ha-link and ha-trust require up or down")
    if args.peer and args.action not in ("advance", "fault", "recover", "probe", "status", "grade", "review"):
        parser.error("--peer applies to peer-local instructor controls")
    if args.scenario and args.action != "prepare":
        parser.error("--scenario is only valid with prepare")
    if args.action in ("checkpoint", "reset") and not args.checkpoint:
        parser.error("--checkpoint is required")
    try:
        if args.action != "prepare" and not args.database.exists():
            raise StateError("exercise database does not exist")
        if args.scenario:
            from .scenario import load_scenario
            repo = load_scenario(args.database, args.scenario)
        else:
            repo = prepare(args.database) if args.action == "prepare" else open_repository(args.database)
        from simulator.modules.cm.pair import resolve, set_condition
        appliance = resolve(repo, args.peer)
        if args.action in ("ha-link", "ha-trust"):
            field = "connected" if args.action == "ha-link" else "trusted"
            set_condition(repo, field, args.condition == "up")
        elif args.action == "checkpoint":
            repo.checkpoint(args.checkpoint)
        elif args.action == "reset":
            repo.restore_checkpoint(args.checkpoint)
        elif args.action == "advance":
            from .control import step
            step(repo, seconds=args.seconds, requests=args.requests, pool=args.pool, virtual=args.virtual, appliance=appliance)
        elif args.action in ("fault", "recover"):
            if not args.pool or not args.member:
                raise StateError("fault/recover require --pool and --member")
            from .control import inject
            inject(repo, pool=args.pool, member=args.member, healthy=args.action == "recover", at=args.at, appliance=appliance)
        elif args.action == "probe":
            if not args.pool or not args.member:
                raise StateError("probe requires --pool and --member")
            from .control import probe_response
            probe_response(repo, pool=args.pool, member=args.member, response=args.response, appliance=appliance)
        elif args.action in ("status", "grade", "review"):
            from .control import report
            print(json.dumps(report(repo, args.action, appliance), indent=2, sort_keys=True))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Instructor error: {error}\n")


if __name__ == "__main__":
    main()
