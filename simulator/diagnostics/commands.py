"""Allowlisted synthetic diagnostics. No host files, processes or probes."""
import json
from urllib.parse import urlsplit

from simulator.cli.registry import Arguments, Operation, Result, word
from simulator.cli.parser import CommandError
from simulator.cli.values import reference
from simulator.modules.ltm.runtime import _health, _member_health, observations
from simulator.modules.net.runtime import enabled as topology_enabled, reachability


LOGS = {"/var/log/ltm": "ltm-log", "/var/log/audit": "audit-log"}


def log_text(view, path):
    entries = view.runtime().facts.get(LOGS[path], {}).get(view.appliance, [])
    return "Simulator synthetic event log\n" + "\n".join(json.dumps(entry, sort_keys=True) for entry in entries)


def diagnose(view, tool, target, scope):
    try:
        parsed = urlsplit(target if "://" in target else "//" + target)
        host, port = parsed.hostname, parsed.port
    except ValueError as error:
        raise CommandError("invalid diagnostic target") from error
    if not host:
        raise CommandError("diagnostic target is required")
    if tool == "curl" and parsed.scheme not in ("", "http", "https"):
        raise CommandError("simulated curl supports HTTP and HTTPS targets")
    requested_port = port or (443 if parsed.scheme == "https" else 80)
    records = view.records()
    nodes = [(key, props) for key, props in records.items() if key.kind == "ltm.node"
             and key.scope == scope and host in (props["address"].value, key.name)]
    address = nodes[0][1]["address"].value if len(nodes) == 1 else host
    topology = reachability(view, address, scope) if topology_enabled(view) else None
    matches = []
    for key, props in records.items():
        if key.scope != scope:
            continue
        if key.kind == "ltm.virtual":
            destination, service = props["destination"].value.rsplit(":", 1)
            if host not in (destination, key.name) or (tool == "curl" and int(service) != requested_port):
                continue
            matches.append({"object": "/" + "/".join((*key.scope,key.name)),
                            "availability": observations(view,key)["Status"]["Availability"]})
    for key, props in nodes:
        baseline = view.runtime().facts.get("ltm-observations", {}).get(view.appliance, {}).get(key.pack(), {})
        # Training contract: a configured node responds unless modeled node health
        # or topology contradicts reachability. Administration does not power it off.
        healthy = _health(view,key,"",baseline) is not False
        available = "available" if healthy else "unavailable"
        if tool == "curl" and healthy:
            services = []
            for pool, config in records.items():
                if pool.kind != "ltm.pool" or pool.scope != scope:
                    continue
                for member, values in config["members"].value.items():
                    if values["address"] != props["address"].value or int(member.rsplit(":",1)[1]) != requested_port:
                        continue
                    recorded = view.runtime().facts.get("ltm-observations", {}).get(view.appliance, {}).get(pool.pack(), {}).get("members",{}).get(member,{})
                    services.append(_member_health(view,pool,member,recorded))
            available = "unknown"
            if True in services and False not in services:
                available = "available"
            elif False in services and True not in services:
                available = "unavailable"
        matches.append({"object": "/" + "/".join((*key.scope,key.name)), "availability":available})
    availability = {item["availability"] for item in matches}
    result = "unknown"
    if availability == {"available"}:
        result = "available"
    elif availability and not availability.intersection({"available","unknown"}):
        result = "unavailable"
    if topology is not None and not any(
            key.kind == "ltm.virtual" and host in (key.name,props["destination"].value.rsplit(":",1)[0])
            for key,props in records.items() if key.scope == scope):
        if topology["reachable"] is False:
            result = "unavailable"
        elif topology["reachable"] is None:
            result = "unknown"
    payload = {"target":target,"matches":matches,"result":result}
    if topology is not None:
        payload["topology"] = topology
    return "Simulator synthetic " + tool + "\n" + json.dumps(payload,sort_keys=True)


def register(registry, repo, appliance="appliance"):
    registry.diagnostic_repository = repo
    registry.diagnostic_appliance = appliance
    def logs(path):
        def show(_context, _args):
            with repo.read(appliance) as view:
                return Result(log_text(view,path))
        return show

    def diagnostic(tool):
        def run(context,args):
            with repo.read(appliance) as view:
                return Result(diagnose(view,tool,args.positional[0],context.scope))
        return run

    def bash(context,_args):
        context.shell = "bash"
        return Result("Simulator bash environment. Use help for supported diagnostics.")

    registry.register(Operation("show", ("sys","log","ltm"),Arguments(),logs("/var/log/ltm")))
    registry.register(Operation("show", ("sys","log","audit"),Arguments(),logs("/var/log/audit")))
    registry.register(Operation("run", ("util","bash"),Arguments(),bash))
    for tool in ("ping","curl"):
        registry.register(Operation("run", ("util",tool),Arguments((reference(word,"ltm.node","ltm.virtual",hint="node, VIP, IP address or HTTP(S) URL"),)),diagnostic(tool)))
