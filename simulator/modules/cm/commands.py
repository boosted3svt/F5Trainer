"""Bounded HA commands. Operational output is labeled until a 17.x capture exists."""
from simulator.cli.parser import CommandError
from simulator.cli.registry import Arguments, Operation, Result, word
from simulator.cli.values import reference
from simulator.engine.state import StateError
from . import pair


def register(registry, repo, appliance):
    def inventory(cfg):
        return {"cm.device": cfg["devices"], "cm.device-group": [cfg["device_group"]],
                "cm.traffic-group": [cfg["traffic_group"]]}

    previous = registry.object_names
    def names(kind, context):
        if kind in ("cm.device", "cm.device-group", "cm.traffic-group"):
            with repo.read(appliance) as view:
                return inventory(pair.pair(view))[kind]
        return previous(kind, context)
    registry.object_names = names

    def install(verb, route, args, handler):
        def execute(context, bound):
            try:
                return Result(handler(bound))
            except StateError as error:
                raise CommandError(str(error)) from error
        registry.register(Operation(verb, tuple(route.split()), args, execute))

    def status(args):
        values = pair.sync_status(repo, appliance)
        if values["status"] == "Disconnected":
            return "Simulator config-sync status: Disconnected"
        return (f"Simulator config-sync status: {values['status']}\n"
                f"Differing shared objects: {values['different_objects']}\n"
                f"Changed since last sync: local={values['local_changed']} peer={values['peer_changed']}")
    install("show", "cm sync-status", Arguments(), status)

    def inspect(kind, operational=False):
        def show(args):
            with repo.read(appliance) as view:
                cfg = pair.pair(view)
                available = inventory(cfg)[kind]
                selected = [args.positional[0].removeprefix("/Common/")] if args.positional else available
                lines = []
                for name in selected:
                    if name not in available:
                        raise StateError("unknown simulated " + kind)
                    if kind == "cm.device-group":
                        fields = "type sync-failover devices { " + " ".join(f"{n} {{ }}" for n in cfg["devices"]) + " }"
                    elif kind == "cm.device":
                        fields = f"hostname {name}"
                    else:
                        fields = ""
                    if operational and kind == "cm.device":
                        role = "active" if name == cfg["owner"] else "standby"
                        trust = "established" if cfg["trusted"] else "unavailable"
                        link = "up" if cfg["connected"] else "down"
                        lines.append(f"Simulator device: {name}\nRole: {role}\nPair trust: {trust}\nPeer link: {link}")
                    elif operational:
                        lines.append(f"Simulator traffic group: /Common/{name}\nActive device: {cfg['owner']}")
                    else:
                        lines.append(f"{kind.replace('.', ' ')} /Common/{name} {{ {fields} }}")
                return "\n".join(lines)
        return show
    for resource in ("device", "device-group", "traffic-group"):
        kind = "cm." + resource
        args = Arguments((reference(word, kind, fixed_scope="Common"),), optional_positional=1)
        install("list", "cm " + resource, args, inspect(kind))
        if resource in ("traffic-group", "device"):
            install("show", "cm " + resource, args, inspect(kind, operational=True))

    def role(args):
        with repo.read(appliance) as view:
            cfg = pair.pair(view)
            active = pair.peer_ids(cfg)[cfg["owner"]] == appliance
            return "Simulator failover state: " + ("active" if active else "standby")
    install("show", "sys failover", Arguments(), role)

    def failover(args):
        pair.standby(repo, appliance)
        return ""
    install("run", "sys failover standby", Arguments(), failover)

    def sync(push):
        def run(args):
            pair.synchronize(repo, appliance if push else pair.other(appliance),
                             args.positional[0], force="force-full-load-push" in args.options)
            return ""
        return run
    group = reference(word, "cm.device-group", fixed_scope="Common")
    install("run", "cm config-sync to-group", Arguments((group,), {"force-full-load-push": ()}), sync(True))
    install("run", "cm config-sync from-group", Arguments((group,)), sync(False))
