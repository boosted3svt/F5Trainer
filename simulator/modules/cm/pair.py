"""A two-device manual sync-failover exercise in one repository."""
import hashlib
import json
import re

from simulator.engine.events import record
from simulator.engine.state import StateError, pack_properties
from simulator.modules.ltm.objects import SPECS
from simulator.modules.ltm.runtime import reconcile_synced_objects

PRIMARY = "appliance"
SECONDARY = "peer"
SHARED_KINDS = frozenset(spec.kind for spec in SPECS) | {
    "ltm.node", "ltm.monitor.https", "ltm.pool", "ltm.virtual", "ltm.virtual-address",
    "ltm.rule", "sys.file.ssl-cert", "sys.file.ssl-key",
}


def eligible(records):
    return {key: props for key, props in records.items() if key.kind in SHARED_KINDS}


def digest(records):
    # Normalize map ordering, including nested member properties. Preserve lists
    # and property provenance. World revisions also change on reads with tracing.
    rows = {key.pack(): json.loads(pack_properties(props)) for key, props in records.items()}
    data = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(data).hexdigest()


def initialize(repo, spec):
    required = {"devices", "device_group", "traffic_group", "owner", "start_peer"}
    allowed = required | {"connected", "trusted", "peer_setup"}
    if not isinstance(spec, dict) or not required <= spec.keys() <= allowed:
        raise StateError("ha requires devices, device_group, traffic_group, owner and start_peer")
    devices = spec["devices"]
    if not isinstance(devices, list) or len(devices) != 2:
        raise StateError("ha devices must list two names")
    for name in [*devices, spec["device_group"], spec["traffic_group"]]:
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name):
            raise StateError("ha names must be simple names")
    if devices[0] == devices[1] or any(spec[k] not in devices for k in ("owner", "start_peer")):
        raise StateError("ha needs distinct devices and named owner/start_peer devices")
    setup = spec.get("peer_setup", {})
    if not isinstance(setup, dict) or setup.keys() - set(devices):
        raise StateError("ha peer_setup must name devices in the pair")
    if any(type(spec.get(field, True)) is not bool for field in ("connected", "trusted")):
        raise StateError("ha connected and trusted must be boolean")
    with repo.edit(PRIMARY) as edit:
        state = edit.runtime()
        state.facts["ha"] = {**{k: spec[k] for k in required}, "trusted": spec.get("trusted", True),
                             "connected": spec.get("connected", True),
                             "baseline": digest(eligible(edit.records()))}
        edit.set_runtime(state, changed=[])


def pair(view):
    config = view.runtime().facts.get("ha")
    if config is None:
        raise StateError("this scenario has no HA pair")
    return config


def peer_ids(config):
    return dict(zip(config["devices"], (PRIMARY, SECONDARY)))


def other(appliance):
    return SECONDARY if appliance == PRIMARY else PRIMARY


def resolve(repo, name=None):
    with repo.read(PRIMARY) as view:
        config = view.runtime().facts.get("ha")
    if not config and name is None:
        return PRIMARY
    if config:
        name = config["start_peer"] if name is None else name
        if name in peer_ids(config):
            return peer_ids(config)[name]
    raise StateError("unknown scenario peer")


def check_link(config):
    if not config["trusted"]:
        raise StateError("simulated device trust is unavailable")
    if not config["connected"]:
        raise StateError("simulated peer link is down")


def comparison(repo, appliance):
    with repo.read(appliance) as view:
        config = pair(view)
        local = eligible(view.records())
    with repo.read(other(appliance)) as remote:
        remote_records = remote.records()
    remote_shared = eligible(remote_records)
    differences = {key for key in local.keys() | remote_shared.keys()
                   if local.get(key) != remote_shared.get(key)}
    return config, local, remote_records, differences


def sync_status(repo, appliance):
    with repo.command():
        config, local, remote, differences = comparison(repo, appliance)
        if not config["trusted"] or not config["connected"]:
            return {"status": "Disconnected"}
        if not differences:
            status = "In Sync"
        else:
            status = "Changes Pending"
        return {"status": status, "different_objects": len(differences),
                "local_changed": digest(local) != config["baseline"],
                "peer_changed": digest(eligible(remote)) != config["baseline"]}


def event_on_both(state, event, **details):
    for appliance in (PRIMARY, SECONDARY):
        record(state, appliance, event, **details)


def synchronize(repo, source, group, *, force=False):
    with repo.command():
        config, shared, target_records, differences = comparison(repo, source)
        if group.removeprefix("/Common/") != config["device_group"]:
            raise StateError("unknown sync-failover device group")
        check_link(config)
        target = other(source)
        if differences and digest(eligible(target_records)) != config["baseline"] and not force:
            raise StateError("destination has independent changes; inspect both peers before an explicit full push")
        if differences:
            local_only = {key: props for key, props in target_records.items() if key.kind not in SHARED_KINDS}
            repo.replace_configuration(target, {**local_only, **shared})
        with repo.edit(target) as edit:
            state = edit.runtime()
            # Retire observations for removed endpoints and changed probes.
            reconcile_synced_objects(state, target, target_records, shared, differences)
            state.facts["ha"]["baseline"] = digest(shared)
            names = {device: name for name, device in peer_ids(config).items()}
            event_on_both(state, "config-sync", source=names[source], destination=names[target],
                          objects=len(differences))
            edit.set_runtime(state, changed=[])
    return len(differences)


def standby(repo, appliance):
    with repo.edit(appliance) as edit:
        state = edit.runtime()
        config = state.facts["ha"]
        check_link(config)
        devices = peer_ids(config)
        if devices[config["owner"]] != appliance:
            raise StateError("selected device already stands by")
        config["owner"] = next(name for name, device in devices.items() if device != appliance)
        event_on_both(state, "failover", owner=config["owner"], traffic_group=config["traffic_group"])
        edit.set_runtime(state, changed=[])


def set_condition(repo, field, available):
    if field not in ("trusted", "connected") or type(available) is not bool:
        raise StateError("expected boolean trust or link condition")
    with repo.edit(PRIMARY) as edit:
        pair(edit)
        state = edit.runtime()
        state.facts["ha"][field] = available
        event_on_both(state, "ha-condition", condition=field, available=available)
        edit.set_runtime(state, changed=[])
