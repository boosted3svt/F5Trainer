"""Bounded read views based on owner examples. Unverified defaults stay absent."""
from dataclasses import dataclass
import json
import re

from simulator.cli.parser import CommandError
from simulator.cli.registry import Arguments, Bound, Operation, Result, word
from simulator.engine.state import StateError
from .runtime import observations, member_configuration
from .objects import key_for
from .tmos17 import PROFILE, render_block, render_config, render_monitor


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
HTTP_MONITOR = Resource("monitor http", "Monitor::HTTP", MONITOR.properties, MONITOR.quoted)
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


@dataclass(frozen=True)
class HTTPSMonitorView:
    name: str
    fields: tuple[tuple[str, str], ...]
    heading: str = "Monitor::HTTPS"


def display_name(key, *, qualified=False):
    if qualified or key.scope != ("Common",):
        return "/" + "/".join((*key.scope, key.name))
    return key.name


def _monitor_string(value):
    # The parser stores escape sequences verbatim. Pick a delimiter that
    # preserves the stored value when a list line is used in another command.
    for quote in ('"', "'"):
        pattern = r"(?:[^" + quote + r"\\]|\\[\s\S])*"
        if re.fullmatch(pattern, value):
            return quote + value + quote
    return json.dumps(value)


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
            rendered = _monitor_string(value) if resource in (MONITOR,HTTP_MONITOR) else json.dumps(value)
        else:
            rendered = _atom(value)
        fields.append((name, rendered))
    return ConfigView(resource, _atom(display_name(key)), tuple(fields))


def section(data, name):
    # Section order and labels come from the instructor's referenced observations.
    values = data[name]
    if not isinstance(values, dict) or not all(isinstance(v, str) for v in values.values()):
        raise StateError("operational observations must contain string field values")
    return name, tuple(values.items())


def operational_view(resource, key, properties, data, include_members):
    title = f"Ltm::{resource.heading}: {display_name(key)}"
    if resource == NODE:
        title += f" ({properties['address'].value})"
    children = []
    if include_members:
        for name, props in properties.get("members").value.items():
            observed = data["members"][name]
            address = props["address"]
            port = name.rsplit(":", 1)[1]
            children.append(Block(f"Ltm::Pool Member: {name} ({address}:{port})",
                                  sections(observed, server_side=True)))
    return Block(title, sections(data, server_side=resource in (NODE, POOL)), tuple(children))


def sections(data, *, server_side):
    status = section(data, "Status")
    heading, traffic = section(data, "Traffic")
    return status, (heading + "                    ServerSide" if server_side else heading, traffic)


def register(registry, repository, *, appliance="appliance", scope=("Common",)):
    """Install the illustrative profile and its scoped read forms."""
    register_monitor_inventory(registry)
    registry.renderer.register(PROFILE, ConfigView, render_config)
    registry.renderer.register(PROFILE, Block, render_block)
    registry.renderer.register(PROFILE, HTTPSMonitorView, render_monitor)

    def handler(resource, show):
        def run(_context, args):
            name = args.positional[0]
            kind = resource.kind.replace(" ", ".")
            key = key_for("ltm." + kind, name, _context.scope)
            try:
                with repository.read(appliance) as view:
                    props = view.get(key)
                    if show and resource in (MONITOR,HTTP_MONITOR):
                        fields = {name: str(props[name].value) for name in resource.properties if name in props}
                        if fields.get("defaults-from") in ("http","https"):
                            fields["defaults-from"] = "/Common/" + fields["defaults-from"]
                        result = HTTPSMonitorView(display_name(key, qualified=True), tuple(fields.items()), resource.heading)
                    elif show:
                        data = observations(view, key)
                        result = operational_view(resource, key, props, data, "members" in args.options)
                    else:
                        if resource == POOL:
                            props = member_configuration(props)
                        if resource == POOL and "members" in args.options:
                            props = {name: value for name, value in props.items() if name == "members"}
                        result = config_view(resource, key, props)
                return Result(view=result, profile=PROFILE)
            except (StateError, KeyError, TypeError, AttributeError, ValueError) as error:
                raise CommandError(f"LTM reference view unavailable: {error}") from error
        return run

    for resource in (NODE, POOL, VIRTUAL, MONITOR, HTTP_MONITOR, VIRTUAL_ADDRESS):
        for verb in (("list",) if resource == VIRTUAL_ADDRESS else ("list", "show")):
            options = {"members": ()} if resource == POOL else {}
            registry.register(Operation(verb, ("ltm", *resource.kind.split()), Arguments((word,), options),
                                        handler(resource, verb == "show"), object_kind="ltm." + resource.kind.replace(" ", ".")))


def register_monitor_inventory(registry):
    def run(context, args):
        blocks = []
        for operation in registry.operations.values():
            if operation.verb == "list" and operation.object_kind and operation.object_kind.startswith("ltm.monitor."):
                result = operation.handler(context, Bound((), {}))
                blocks.append(result.text)
        return Result("\n".join(block for block in blocks if block))
    registry.register(Operation("list", ("ltm", "monitor"), Arguments(), run))
