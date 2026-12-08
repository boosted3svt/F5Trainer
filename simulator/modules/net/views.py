"""Explicitly synthetic network operational views."""
import json
from simulator.cli.registry import Arguments, Operation, Result
from simulator.cli.parser import CommandError
from simulator.engine.state import StateError
from simulator.modules.ltm.objects import identity, key_for
from .runtime import interface_status


def register(registry, repo, appliance="appliance"):
    def interfaces(context, args):
        try:
            with repo.read(appliance) as view:
                keys = [key_for("net.interface", args.positional[0], ("Common",))] if args.positional else [
                    key for key in view.keys() if key.kind == "net.interface"]
                values = [{"interface": key.name, **interface_status(view, key)} for key in keys]
            return Result("Simulator synthetic interface status\n" + json.dumps(values, sort_keys=True))
        except StateError as error:
            raise CommandError(str(error)) from error

    def routes(context, args):
        with repo.read(appliance) as view:
            values = []
            for key, props in view.records().items():
                if key.scope != context.scope:
                    continue
                if key.kind == "net.route":
                    values.append({"name": key.name, "network": props["network"].value, "gateway": props["gw"].value,
                                   "type": "static"})
                elif key.kind == "net.self":
                    from ipaddress import IPv4Interface
                    values.append({"name": key.name, "network": str(IPv4Interface(props["address"].value).network),
                                   "vlan": props["vlan"].value, "type": "connected"})
        return Result("Simulator synthetic routing table\n" + json.dumps(values, sort_keys=True))

    registry.register(Operation("show", ("net", "interface"), Arguments((identity,), optional_positional=1),
                                interfaces, object_kind="net.interface"))
    registry.register(Operation("show", ("net", "route"), Arguments(), routes, object_kind="net.route"))
