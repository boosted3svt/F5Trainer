"""Allowlisted synthetic diagnostics. No host files, processes or probes."""
import json
from urllib.parse import urlsplit

from simulator.cli.registry import Arguments, Operation, Result, word
from simulator.cli.parser import CommandError
from simulator.modules.ltm.runtime import observations


def register(registry, repo, appliance="appliance"):
    def logs(bucket):
        def show(_context, _args):
            with repo.read(appliance) as view:
                entries = view.runtime().facts.get(bucket, {}).get(appliance, [])
            return Result("Simulator synthetic event log\n" + "\n".join(json.dumps(entry, sort_keys=True) for entry in entries))
        return show

    def diagnose(tool):
        def run(_context, args):
            target = args.positional[0]
            try:
                parsed = urlsplit(target if "://" in target else "//" + target)
                host = parsed.hostname
                port = parsed.port
            except ValueError as error:
                raise CommandError("invalid diagnostic target") from error
            if not host:
                raise CommandError("diagnostic target is required")
            matches = []
            with repo.read(appliance) as view:
                for key, props in view.records().items():
                    if key.kind == "ltm.node" and props.get("address") and props["address"].value == host:
                        matches.append((key, observations(view, key)))
                    if key.kind == "ltm.virtual":
                        address, service = props["destination"].value.rsplit(":", 1)
                        requested_port = port
                        if tool == "curl" and requested_port is None:
                            requested_port = 443 if parsed.scheme == "https" else 80
                        if address == host and (requested_port is None or int(service) == requested_port):
                            matches.append((key, observations(view, key)))
            status = [{"object": "/"+"/".join((*key.scope, key.name)),
                       "availability": data["Status"]["Availability"]} for key, data in matches]
            return Result("Simulator synthetic " + tool + "\n" + json.dumps(
                {"target": target, "matches": status, "result": "unknown" if not matches else
                 "available" if any(item["availability"] == "available" for item in status) else "unavailable"},
                sort_keys=True))
        return run
    registry.register(Operation("show", ("sys", "log", "ltm"), Arguments(), logs("ltm-log")))
    registry.register(Operation("show", ("sys", "log", "audit"), Arguments(), logs("audit-log")))
    for tool in ("ping", "curl"):
        registry.register(Operation("run", ("util", tool), Arguments((word,)), diagnose(tool)))
