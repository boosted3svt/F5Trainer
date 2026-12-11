"""Versioned JSON exercise input, validated in a disposable staging database."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from simulator.cli.parser import parse, Atom
from simulator.cli.shell import build_registry
from simulator.cli.registry import Context
from simulator.engine.state import StateError
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observe


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise StateError(f"duplicate JSON key {key}")
        result[key] = value
    return result


def health_input(value, *, timed):
    allowed = {"pool", "member", "healthy"} | ({"at"} if timed else set())
    if not isinstance(value, dict) or set(value) != allowed:
        raise StateError("health inputs require pool, member, healthy and at for events")
    if not isinstance(value["pool"], str) or not isinstance(value["member"], str):
        raise StateError("pool and member must be strings")
    if value["healthy"] is not None and type(value["healthy"]) is not bool:
        raise StateError("healthy must be true, false or null")
    if timed and (type(value["at"]) is not int or value["at"] < 0):
        raise StateError("event time must be a nonnegative integer")
    return key_for("ltm.pool", value["pool"], ("Common",))


def prepare_scenario(destination, document):
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    if not isinstance(document, dict):
        raise StateError("scenario must be an object")
    version = document.get("version")
    if type(version) is not int or version not in (1, 2):
        raise StateError("expected scenario version 1 or 2")
    allowed = {"version", "seed", "commands", "health", "events"}
    if version == 2:
        allowed |= {"id", "description", "objectives", "faults", "network", "ha", "environment", "live"}
        if not isinstance(document.get("id"), str) or not document["id"]:
            raise StateError("version 2 requires a scenario id")
    if set(document) - allowed:
        raise StateError("unknown scenario fields")
    if "description" in document and not isinstance(document["description"], str):
        raise StateError("description must be a string")
    seed = document.get("seed", 42)
    if type(seed) is not int:
        raise StateError("seed must be an integer")
    health, events = document.get("health", []), document.get("events", [])
    if not isinstance(health, list) or not isinstance(events, list):
        raise StateError("health and events must be lists")
    with TemporaryDirectory(dir=destination.parent, prefix=".f5-scenario-") as staging:
        repo = open_repository(Path(staging) / "world", seed=seed)
        seed_appliance(repo, "appliance", document)
        if "ha" in document:
            from simulator.modules.cm.pair import initialize, peer_ids, SECONDARY
            seed_appliance(repo, SECONDARY, document)
            spec = document["ha"]
            initialize(repo, spec)
            for device, inputs in spec.get("peer_setup", {}).items():
                if not isinstance(inputs, dict) or inputs.keys() - {"commands", "health"}:
                    raise StateError("ha peer_setup accepts commands and health")
                appliance = peer_ids(spec)[device]
                apply_commands(repo, appliance, inputs.get("commands", []))
                with repo.edit(appliance) as edit:
                    health = inputs.get("health", [])
                    if not isinstance(health, list):
                        raise StateError("peer health must be a list")
                    for value in health:
                        pool = health_input(value, timed=False)
                        observe(edit, pool, member=value["member"], healthy=value["healthy"])
                    from simulator.modules.net.runtime import sample
                    sample(edit)
                repo.save(appliance)
        repo.checkpoint(destination)
    return open_repository(destination)


def apply_commands(repo, appliance, commands):
    if not isinstance(commands, list) or any(not isinstance(line, str) for line in commands):
        raise StateError("commands must be a list of simulator commands")
    registry, context = build_registry(), Context()
    register(registry, repo, appliance=appliance)
    for command in commands:
        nodes = parse(command)
        if not nodes or not isinstance(nodes[0], Atom) or nodes[0].value not in ("create", "modify", "cd"):
            raise StateError("scenario commands may only create, modify or navigate")
        registry.execute(nodes, context)


def seed_appliance(repo, appliance, document):
    """Apply the same starting inputs separately, including peer-local observations."""
    commands = document.get("commands")
    health, events = document.get("health", []), document.get("events", [])
    version = document["version"]
    if "network" in document:
        from simulator.modules.net.runtime import initialize
        with repo.edit(appliance) as edit:
            initialize(edit, document["network"])
    if "environment" in document:
        from .environment import initialize
        with repo.edit(appliance) as edit:
            initialize(edit,document["environment"])
    apply_commands(repo, appliance, commands)
    with repo.edit(appliance) as edit:
        for value in health:
            pool = health_input(value, timed=False)
            observe(edit, pool, member=value["member"], healthy=value["healthy"])
        faults = document.get("faults", [])
        if not isinstance(faults, list):
            raise StateError("faults must be a list")
        for value in faults:
            pool = health_input(value, timed=False)
            observe(edit, pool, member=value["member"], healthy=value["healthy"])
        from simulator.modules.net.runtime import sample
        sample(edit)
        from .environment import sample as sample_environment
        from simulator.diagnostics.transitions import log_transitions
        log_transitions(edit)
        sample_environment(edit, initial=True)
        log_transitions(edit)
        state = edit.runtime()
        if version == 2:
            from .grading import validate
            objectives = document.get("objectives", [])
            validate(objectives, edit)
            state.facts.setdefault("training", {})[appliance] = {
                "id": document["id"], "description": document.get("description", ""),
                "objectives": objectives, "faults": faults, "history": []}
        for value in events:
            pool = health_input(value, timed=True)
            if value["member"] not in edit.get(pool)["members"].value:
                raise StateError("event references a missing pool member")
            state.pending.append({"type": "health", "appliance": appliance,
                                  "at": value["at"], "pool": pool.pack(),
                                  "member": value["member"], "healthy": value["healthy"]})
        state.pending.sort(key=lambda event: event["at"])
        edit.set_runtime(state)
    if "live" in document:
        from .live import configure
        controls = document["live"]
        if not isinstance(controls,list):
            raise StateError("scenario live controls must be a list")
        for values in controls:
            if not isinstance(values,dict) or values.get("action") not in ("traffic","failure"):
                raise StateError("scenario live control must configure traffic or failure")
            configure(repo,appliance,values)
    repo.save(appliance)


def load_scenario(destination, source):
    source = Path(source)
    if source.stat().st_size > 1024 * 1024:
        raise StateError("scenario file exceeds 1 MiB")
    document = json.loads(source.read_text(), object_pairs_hook=unique_keys)
    return prepare_scenario(destination, document)
