"""Schema-driven IPv4/default-domain topology configuration."""
from dataclasses import dataclass
from ipaddress import IPv4Address, IPv4Interface, IPv4Network

from simulator.cli.parser import CommandError, Group
from simulator.cli.registry import Arguments, Operation, Result, keyword, word
from simulator.cli.values import reference, entries, described
from simulator.engine.dependencies import Relation, Influence
from simulator.engine.state import ObjectKey, Property, StateError
from simulator.modules.ltm.objects import identity, key_for, one_of


def bounded(low, high):
    def parse(node):
        value = keyword(node)
        if not value.isascii() or not value.isdigit() or not low <= int(value) <= high:
            raise CommandError(f"expected integer {low}..{high}")
        return str(int(value))
    parse.value_hint = f"integer {low}..{high}"
    return parse


def _ipv4_value(kind, value):
    try:
        return str(kind(value))
    except ValueError as error:
        raise CommandError("expected a supported IPv4 address or prefix") from error


def ipv4(node):
    return _ipv4_value(IPv4Address, word(node))


def prefix(node):
    value = word(node)
    if "/" not in value:
        raise CommandError("explicit IPv4 address/prefix required")
    return _ipv4_value(IPv4Interface, value)


def network(node):
    value = word(node)
    return "default" if value == "default" else _ipv4_value(IPv4Network, value)


def interfaces(node):
    if not isinstance(node, Group) or len(node.items) % 2:
        raise CommandError("expected interface { tagged|untagged } pairs")
    result = {}
    for index in range(0, len(node.items), 2):
        name, block = identity(node.items[index]), node.items[index + 1]
        if name in result or not isinstance(block, Group):
            raise CommandError("invalid or duplicate interface membership")
        bound = Arguments(options={"tagged": (), "untagged": ()}).bind(block.items)
        if len(bound.options) > 1:
            raise CommandError("choose tagged or untagged")
        result[name] = {flag: None for flag in bound.options}
    return result

interfaces = entries(interfaces, reference(identity, "net.interface"), Arguments(options={"tagged": (), "untagged": ()}), field="interfaces", actions={"delete": Arguments()})
ipv4.value_hint = "IPv4 address"
prefix.value_hint = "IPv4 address/prefix"
network.value_hint = "IPv4 network/prefix or default"


@dataclass(frozen=True)
class Spec:
    kind: str
    fields: dict
    required: tuple = ()

    @property
    def route(self):
        return tuple(self.kind.split("."))


SPECS = (
    Spec("net.interface", {"description": (word,), "enabled": (), "disabled": ()}),
    Spec("net.vlan", {"tag": (bounded(1, 4094),), "description": (word,),
                      "interfaces": (one_of("add", "delete", "replace-all-with"), interfaces)}, ("tag", "interfaces")),
    Spec("net.self", {"address": (prefix,), "vlan": (reference(identity, "net.vlan"),), "description": (word,)}, ("address", "vlan")),
    Spec("net.route", {"network": (network,), "gw": (ipv4,), "description": (word,)}, ("network", "gw")),
)


def interface_targets(source, props):
    for name in props.get("interfaces", Property({})).value:
        # Physical interfaces are appliance-global, unlike VLANs/self IPs/routes.
        yield key_for("net.interface", name, ("Common",))


def vlan_targets(source, props):
    if "vlan" in props:
        yield key_for("net.vlan", props["vlan"].value, source.scope)


RELATIONS = (
    Relation("net.vlan", "interface", "net.interface", interface_targets, Influence.TARGET_TO_SOURCE),
    Relation("net.self", "vlan", "net.vlan", vlan_targets, Influence.TARGET_TO_SOURCE),
)


@dataclass(frozen=True)
class Configuration:
    kind: str
    name: str
    values: dict


def _value(value):
    if isinstance(value, dict):
        return "{ " + " ".join(name + ("" if item is None else " " + _value(item))
                                for name, item in value.items()) + " }"
    import json
    return json.dumps(value) if not value or any(c.isspace() or c in '{}"' for c in value) else value


def render(view):
    return view.kind.replace(".", " ") + " " + view.name + " {\n" + "\n".join(
        "    " + name + ("" if value is None else " " + _value(value))
        for name, value in view.values.items()) + "\n}"


def register(registry, repo, appliance="appliance"):
    registry.renderer.register("network", Configuration, render)

    def handler(spec, verb):
        def run(context, args):
            try:
                key = key_for(spec.kind, args.positional[0], ("Common",) if spec.kind == "net.interface" else context.scope)
                if spec.kind == "net.interface" and key.scope != ("Common",):
                    raise StateError("physical interfaces are appliance-global")
                if verb == "list":
                    with repo.read(appliance) as view:
                        values = view.get(key)
                    return Result(view=Configuration(spec.kind, "/" + "/".join((*key.scope, key.name)),
                                  {field: prop.value for field, prop in values.items()}), profile="network")
                with repo.edit(appliance) as edit:
                    if verb == "delete":
                        edit.delete(key)
                        return Result()
                    props = {} if verb == "create" else edit.get(key)
                    if verb == "create" and set(spec.required) - args.options.keys():
                        raise StateError("this slice requires " + ", ".join(spec.required))
                    if verb == "modify" and not args.options:
                        raise StateError("at least one supported property required")
                    if {"enabled", "disabled"} <= args.options.keys():
                        raise StateError("conflicting interface administration")
                    for field, values in args.options.items():
                        if field == "interfaces":
                            action, incoming = values
                            prior = props.get(field, Property({})).value
                            if action == "delete" and verb == "create":
                                raise StateError("cannot delete during creation")
                            updated = {} if action == "replace-all-with" else dict(prior)
                            for name, attributes in incoming.items():
                                if action == "delete":
                                    if name not in updated:
                                        raise StateError("interface is not a VLAN member")
                                    del updated[name]
                                else:
                                    if name in updated:
                                        raise StateError("interface is already a VLAN member")
                                    if len(attributes) != 1:
                                        raise StateError("explicit tagged or untagged membership required")
                                    updated[name] = attributes
                            props[field] = Property(updated)
                        elif field in ("enabled", "disabled"):
                            props.pop("disabled" if field == "enabled" else "enabled", None)
                            props[field] = Property(None)
                        else:
                            if spec.kind == "net.route" and field == "network" and verb == "modify" and props[field].value != values[0]:
                                raise StateError("route network cannot be changed; replace the route")
                            props[field] = Property(values[0])
                    # One untagged VLAN per physical interface, within this bounded model.
                    if spec.kind == "net.vlan":
                        for other, fields in edit.records().items():
                            if other.kind != "net.vlan" or other == key:
                                continue
                            for name, attributes in props["interfaces"].value.items():
                                if "untagged" in attributes and "untagged" in fields["interfaces"].value.get(name, {}):
                                    raise StateError("interface already belongs to an untagged VLAN")
                    (edit.create if verb == "create" else edit.replace)(key, props)
                return Result()
            except (StateError, ValueError) as error:
                raise CommandError(str(error)) from error
        return run

    for spec in SPECS:
        verbs = ("list", "modify") if spec.kind == "net.interface" else ("create", "modify", "delete", "list")
        for verb in verbs:
            registry.register(Operation(verb, spec.route,
                               Arguments((identity,), spec.fields if verb in ("create", "modify") else {}),
                               handler(spec, verb), object_kind=spec.kind))
