"""Bounded read views based on owner examples. Unverified defaults stay absent."""
from dataclasses import dataclass
import json

from simulator.cli.parser import CommandError
from simulator.cli.registry import Arguments, Bound, Operation, Result, word
from simulator.engine.state import ObjectKey, StateError
from .runtime import observations, member_configuration
from .objects import key_for

PROFILE = "ltm-owner-example-001"


@dataclass(frozen=True)
class Resource:
    kind: str
    heading: str
    properties: tuple[str, ...]
    quoted: tuple[str, ...] = ()


NODE = Resource("node", "Node", ("address", "description", "monitor", "session", "state"),
                ("description",))
MONITOR = Resource("monitor https", "Monitor::HTTPS",
                   ("defaults-from", "interval", "timeout", "send", "recv"), ("send", "recv"))
VIRTUAL_ADDRESS = Resource("virtual-address", "Virtual Address", ("address", "auto-delete"))
VIRTUAL = Resource("virtual", "Virtual Server", ("destination", "pool", "profiles", "persist", "rules", "source-address-translation"))
POOL = Resource("pool", "Pool", ("load-balancing-mode", "members", "monitor"))


@dataclass(frozen=True)
class Block:
    title: str
    sections: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    children: tuple["Block", ...] = ()


@dataclass(frozen=True)
class ConfigView:
    resource: Resource
    name: str
    fields: tuple[tuple[str, str], ...]


def _atom(value):
    if not isinstance(value, str) or not value or any(c.isspace() or c in '{}"\\' for c in value):
        raise StateError("reference view requires a single unescaped atom")
    return value


def config_view(resource, key, properties):
    fields = []
    for name in resource.properties:
        if name not in properties:
            continue
        value = properties[name].value
        if name == "members":
            members = []
            for member, props in value.items():
                rows = []
                for prop in ("address", "session", "state"):
                    if prop in props:
                        rows.append(f"            {prop} {_atom(props[prop])}")
                members.append(f"        {_atom(member)} {{\n" + "\n".join(rows) + "\n        }")
            rendered = "{\n" + "\n".join(members) + "\n    }"
        elif name in ("profiles", "persist", "rules"):
            rendered = "{ " + " ".join(_atom(item) for item in value) + " }"
        elif name == "source-address-translation":
            rendered = "{ type " + _atom(value["type"]) + (" pool " + _atom(value["pool"]) if "pool" in value else "") + " }"
        elif name in resource.quoted:
            rendered = json.dumps(value)
            if resource == MONITOR:
                rendered = '"' + value + '"'
        else:
            rendered = _atom(value)
        fields.append((name, rendered))
    return ConfigView(resource, _atom(key.name), tuple(fields))


def render_config(view):
    body = "\n".join(f"    {name} {value}" for name, value in view.fields)
    return f"ltm {view.resource.kind} {view.name} {{\n{body}\n}}"


def render_block(view):
    rule = "-" * 68
    lines = [rule, view.title, rule]
    for heading, fields in view.sections:
        lines.append(heading)
        lines.extend(f"  {label} : {value}" for label, value in fields)
        lines.append("")
    for child in view.children:
        lines.extend("  | " + line for line in render_block(child).splitlines())
        lines.append("")
    return "\n".join(lines).rstrip()


def section(data, name):
    # Section order and labels come from the instructor's referenced observations.
    values = data[name]
    if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
        raise StateError("operational observations must contain string field values")
    return name, tuple(values.items())


def operational_view(resource, key, properties, data, include_members):
    title = f"Ltm::{resource.heading}: {key.name}"
    if resource == NODE:
        title += f" ({properties['address'].value})"
    children = []
    if include_members:
        for name, props in properties.get("members").value.items():
            observed = data["members"][name]
            address = props["address"]
            port = name.rsplit(":", 1)[1]
            children.append(Block(f"Ltm::Pool Member: {name} ({address}:{port})",
                                  tuple(section(observed, h) for h in ("Status", "Traffic"))))
    return Block(title, tuple(section(data, h) for h in ("Status", "Traffic")), tuple(children))


def register(registry, repository, *, appliance="appliance", scope=("Common",)):
    """Install read forms. Scope is supplied by the host until path rules are verified."""
    register_monitor_inventory(registry)
    registry.renderer.register(PROFILE, ConfigView, render_config)
    registry.renderer.register(PROFILE, Block, render_block)

    def handler(resource, show):
        def run(_context, args):
            name = args.positional[0]
            kind = "monitor.https" if resource == MONITOR else resource.kind
            key = key_for("ltm." + kind, name, _context.scope)
            try:
                with repository.read(appliance) as view:
                    props = view.get(key)
                    if show and resource == MONITOR:
                        labels = {"defaults-from": "Defaults From", "interval": "Interval",
                                  "timeout": "Timeout", "send": "Send String", "recv": "Receive String"}
                        pairs = tuple((labels[prop], str(props[prop].value))
                                      for prop in resource.properties if prop in props)
                        result = Block(f"Ltm::Monitor::HTTPS /{'/'.join(scope)}/{name}", (("", pairs),))
                    elif show:
                        data = observations(view, key)
                        result = operational_view(resource, key, props, data, "members" in args.options)
                    else:
                        if resource == POOL:
                            props = member_configuration(view, key, props)
                        if resource == POOL and "members" in args.options:
                            props = {name: value for name, value in props.items() if name == "members"}
                        result = config_view(resource, key, props)
                return Result(view=result, profile=PROFILE)
            except (StateError, KeyError, TypeError, AttributeError, ValueError) as error:
                raise CommandError(f"LTM reference view unavailable: {error}") from error
        return run

    for resource in (NODE, POOL, VIRTUAL, MONITOR, VIRTUAL_ADDRESS):
        for verb in (("list",) if resource == VIRTUAL_ADDRESS else ("list", "show")):
            options = {"members": ()} if resource == POOL else {}
            registry.register(Operation(verb, ("ltm", *resource.kind.split()), Arguments((word,), options),
                                        handler(resource, verb == "show"), object_kind="ltm." + ("monitor.https" if resource == MONITOR else resource.kind)))


def register_monitor_inventory(registry):
    def run(context, args):
        blocks = []
        for operation in registry.operations.values():
            if operation.verb == "list" and operation.object_kind and operation.object_kind.startswith("ltm.monitor."):
                result = operation.handler(context, Bound((), {}))
                blocks.append(result.text)
        return Result("\n".join(block for block in blocks if block))
    registry.register(Operation("list", ("ltm", "monitor"), Arguments(), run))
