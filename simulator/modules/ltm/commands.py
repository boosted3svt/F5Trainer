"""Bounded create forms supplied by owner reference LTM-COMMAND-002."""
from copy import deepcopy
from dataclasses import dataclass
from ipaddress import IPv4Address

from simulator.cli.parser import Atom, CommandError, Group
from simulator.cli.registry import Arguments, Operation, Result, fields, keyword, word
from simulator.engine.dependencies import DependencySchema, Influence, Relation
from simulator.engine.repository import Repository
from simulator.cli.values import described, reference, sequence
from . import objects
from .administration import record_changes
from simulator.engine.state import ObjectKey, Property, Origin, StateError


def name(node):
    return objects.identity(node)


def address(node):
    try:
        return str(IPv4Address(word(node)))
    except ValueError as error:
        raise CommandError("this slice requires an IPv4 address") from error


def choice(*values):
    def convert(node):
        value = keyword(node)
        if value not in values:
            raise CommandError(f"supported values: {', '.join(values)}")
        return value
    convert.choices = values
    return convert


def atom_group(node):
    if not isinstance(node, Group):
        raise CommandError("expected a collection block", node.span)
    values = [name(item) for item in node.items]
    if not values or len(set(values)) != len(values):
        raise CommandError("collection must contain distinct entries")
    return values


address.value_hint = "IPv4 address"
name.value_hint = "object name"


def endpoint(value):
    host, separator, port = value.rpartition(":")
    if not separator or not port.isascii() or not port.isdigit() or not 1 <= int(port) <= 65535:
        raise CommandError("this slice requires an IPv4 or node endpoint with a numeric port")
    return host, int(port)


def destination(node):
    value = word(node)
    host, port = endpoint(value)
    try:
        return f"{IPv4Address(host)}:{port}"
    except ValueError as error:
        raise CommandError("this slice requires an IPv4 destination") from error


def node_targets(source, properties):
    for member in properties.get("members", Property({})).value:
        host, _ = endpoint(member)
        yield objects.key_for("ltm.node", host, source.scope)


def pool_targets(source, properties):
    if "pool" in properties:
        yield objects.key_for("ltm.pool", properties["pool"].value, source.scope)


def monitor_targets(source, properties):
    value = properties.get("monitor", Property(None)).value
    if value not in (None, "none", "http", "/Common/http"):
        yield objects.key_for("ltm.monitor.https", value, source.scope)


def virtual_address_targets(source, properties):
    if "virtual-address" in properties:
        yield ObjectKey(source.scope, "ltm.virtual-address", properties["virtual-address"].value)


def snat_targets(source, props):
    translation = props.get("source-address-translation", Property({})).value
    if translation.get("type") == "snat":
        yield objects.key_for("ltm.snatpool", translation["pool"], source.scope)


def persistence_targets(source, props):
    for value in props.get("persist", Property([])).value:
        if value not in ("cookie", "/Common/cookie"):
            yield objects.key_for("ltm.persistence.cookie", value, source.scope)


def rule_targets(source, props):
    for value in props.get("rules", Property([])).value:
        yield objects.key_for("ltm.rule", value, source.scope)


def partition_targets(source, props):
    if source.scope[0] != "Common":
        yield ObjectKey(("Common",), "auth.partition", source.scope[0])


def folder_targets(source, props):
    if len(source.scope) > 1:
        yield ObjectKey(source.scope[:-1], "sys.folder", source.scope[-1])


RELATIONS = (
    Relation("ltm.pool", "member-node", "ltm.node", node_targets, Influence.TARGET_TO_SOURCE),
    Relation("ltm.pool", "monitor", "ltm.monitor.https", monitor_targets, Influence.TARGET_TO_SOURCE, alternatives=("ltm.monitor.http",)),
    Relation("ltm.virtual", "destination-address", "ltm.virtual-address", virtual_address_targets),
    Relation("ltm.virtual", "default-pool", "ltm.pool", pool_targets, Influence.TARGET_TO_SOURCE),
    *(Relation("ltm.virtual", "profile-" + spec.kind, spec.kind,
               lambda source, props, kind=spec.kind: (
                   key for key in objects.profile_targets(source, props) if key.kind == kind),
               Influence.TARGET_TO_SOURCE) for spec in objects.SPECS if spec.kind.startswith("ltm.profile.")),
    Relation("ltm.virtual", "snat", "ltm.snatpool", snat_targets),
    Relation("ltm.virtual", "persistence", "ltm.persistence.cookie", persistence_targets),
    Relation("ltm.virtual", "rules", "ltm.rule", rule_targets),
    *(Relation(kind, "partition", "auth.partition", partition_targets)
      for kind in ("ltm.node", "ltm.pool", "ltm.virtual", "ltm.monitor.https", "ltm.monitor.http", "ltm.rule",
                   "sys.folder", "sys.file.ssl-cert", "sys.file.ssl-key", *(spec.kind for spec in objects.SPECS if spec.route[0] == "ltm"))),
    *(Relation(kind, "folder", "sys.folder", folder_targets)
      for kind in ("ltm.node", "ltm.pool", "ltm.virtual", "ltm.monitor.https", "ltm.monitor.http", "ltm.rule",
                   "sys.folder", "sys.file.ssl-cert", "sys.file.ssl-key", *(spec.kind for spec in objects.SPECS if spec.route[0] == "ltm"))),
    *objects.RELATIONS,
)
SCHEMA = DependencySchema("ltm-fidelity-v4", RELATIONS)


@dataclass(frozen=True)
class CreateSpec:
    kind: str
    arguments: Arguments
    required: tuple[str, ...]




def open_repository(path, *, seed=0):
    from simulator.appliance import open_repository as open_appliance
    return open_appliance(path, seed=seed)


def positive_integer(node):
    value = keyword(node)
    if not value.isascii() or not value.isdigit() or int(value) < 1:
        raise CommandError("expected a positive integer")
    return str(int(value))


MEMBER_PROPERTIES = Arguments(options={
    "session": (choice("user-disabled", "user-enabled"),),
    "state": (choice("user-down", "user-up"),),
})


MEMBER_CREATE_PROPERTIES = Arguments(options={"address": (address,), **MEMBER_PROPERTIES.options})


def member_entries(node):
    """Endpoint atoms and optional property blocks share one collection codec."""
    if not isinstance(node, Group) or not node.items:
        raise CommandError("expected a nonempty member collection block")
    entries = {}
    index = 0
    while index < len(node.items):
        host, port = endpoint(name(node.items[index]))
        member = f"{host}:{port}"
        if member in entries:
            raise CommandError("duplicate member endpoint")
        index += 1
        fields = {}
        if index < len(node.items) and isinstance(node.items[index], Group):
            bound = MEMBER_CREATE_PROPERTIES.bind(node.items[index].items)
            fields = {field: values[0] for field, values in bound.options.items()}
            index += 1
        entries[member] = fields
    return entries


def member_payload(node):
    if isinstance(node, Group) and all(isinstance(item, Atom) for item in node.items):
        return atom_group(node)
    return member_entries(node)


member_payload.arguments = MEMBER_CREATE_PROPERTIES
member_payload.action_arguments = {"modify": MEMBER_PROPERTIES, "delete": Arguments()}
member_entries.arguments = MEMBER_CREATE_PROPERTIES
member_entries.collection_field = "members"
member_entries.entry_kind = "ltm.node"
member_entries.entry_suffix = ":"
member_payload.entry_kind = "ltm.node"
member_payload.entry_suffix = ":"
member_payload.collection_field = "members"


PROFILE_COLLECTION = sequence(atom_group, reference(
    name, *(spec.kind for spec in objects.SPECS if spec.kind.startswith("ltm.profile.")),
    builtins=tuple(objects.BUILTIN_PROFILES)))
PROFILE_COLLECTION.collection_field = "profiles"


def profile_key(view, profile, scope):
    builtin = profile.removeprefix("/Common/")
    if builtin in objects.BUILTIN_PROFILES and profile in (builtin, "/Common/" + builtin):
        return ObjectKey(("Common",), objects.BUILTIN_PROFILES[builtin], builtin)
    candidates = [key for key in view.keys() if key.kind.startswith("ltm.profile.")
                  and key == objects.key_for(key.kind, profile, scope)]
    if len(candidates) != 1:
        raise StateError(f"missing or ambiguous profile {profile}")
    return candidates[0]


def profile_kinds(view, profiles, scope):
    kinds, seen = {}, set()
    for profile in profiles:
        key = profile_key(view, profile, scope)
        if key in seen:
            raise StateError("profile collection contains duplicate identities")
        seen.add(key)
        if not (key.scope == ("Common",) and objects.BUILTIN_PROFILES.get(key.name) == key.kind):
            kinds[profile] = key.kind
    return kinds


SPECS = (
    CreateSpec("node", Arguments((name,), {"address": (address,)}), ("address",)),
    CreateSpec("pool", Arguments((name,), {
        "load-balancing-mode": (choice("round-robin", "least-connections-member"),),
        "monitor": (reference(name, "ltm.monitor.https", "ltm.monitor.http", builtins=("http", "/Common/http", "none")),),
        "members": (choice("add"), member_entries),
    }), ("members",)),
    CreateSpec("virtual", Arguments((name,), {
        "destination": (destination,),
        "profiles": (choice("add"), PROFILE_COLLECTION),
        "pool": (reference(name, "ltm.pool"),),
        "source-address-translation": (fields(Arguments(options={"type": (choice("automap", "snat"),), "pool": (reference(objects.identity, "ltm.snatpool"),)})),),
        "persist": (choice("add"), sequence(atom_group, reference(name, "ltm.persistence.cookie", builtins=("cookie", "/Common/cookie")))),
        "rules": (sequence(objects.collection, reference(name, "ltm.rule")),),
    }), ("destination", "profiles", "pool", "source-address-translation")),
)


MONITOR_ARGS = Arguments((name,), {
    "defaults-from": (choice("http", "https"),),
    "interval": (positive_integer,),
    "timeout": (positive_integer,),
    "send": (word,),
    "recv": (word,),
})

MONITOR_SCHEMAS = {protocol: Arguments(MONITOR_ARGS.positional,
                   {**MONITOR_ARGS.options,"defaults-from":(choice(protocol),)})
                   for protocol in ("http","https")}


destination.value_hint = "IPv4:port"
positive_integer.value_hint = "positive integer"


def resolve_members(edit, entries, scope):
    members = {}
    incoming = entries.items() if isinstance(entries, dict) else ((entry, {}) for entry in entries)
    for entry, fields in incoming:
        host, port = endpoint(entry)
        node_key = objects.key_for("ltm.node", host, scope)
        explicit = fields.get("address")
        try:
            ip = str(IPv4Address(host))
        except ValueError:
            if node_key in edit.records():
                ip = edit.get(node_key)["address"].value
            elif explicit is not None:
                ip = explicit
            else:
                raise StateError("named member requires an existing node or explicit address")
        if explicit is not None and explicit != ip:
            raise StateError("member address conflicts with its node address")
        if node_key not in edit.records():
            edit.create(node_key, {"address": Property(ip)})
        elif edit.get(node_key)["address"].value != ip:
            raise StateError("node identity has a different address")
        canonical = f"{host}:{port}"
        if canonical in members:
            raise StateError("duplicate member endpoint")
        members[canonical] = {**fields, "address": ip}
    return members


def invalidate_health(edit, pool):
    state = edit.runtime()
    for bucket in ("ltm-health", "ltm-probe-failures", "ltm-observations"):
        state.facts.get(bucket, {}).get(edit.appliance, {}).pop(pool.pack(), None)
    edit.set_runtime(state, changed=[pool])


def register(registry, repository, *, appliance="appliance", scope=("Common",)):
    """Compatibility entry point; composition belongs to the appliance provider."""
    from simulator.appliance import register_commands
    register_commands(registry, repository, appliance=appliance, scope=scope)


def register_ltm(registry, repository, *, appliance="appliance", scope=("Common",)):
    objects.register(registry, repository, appliance)
    def create(spec):
        def run(_context, args):
            target = objects.key_for("ltm." + spec.kind, args.positional[0], _context.scope)
            scope = target.scope
            missing = set(spec.required) - args.options.keys()
            if missing:
                raise CommandError("this slice requires " + ", ".join(sorted(missing)))
            props = {key: Property(values[0]) for key, values in args.options.items()}
            if spec.kind == "virtual":
                profiles = args.options["profiles"][1]
                props["profiles"] = Property(profiles)
                translation = args.options["source-address-translation"][0]
                translation_type = translation.options.get("type", (None,))[0]
                if translation_type == "automap" and set(translation.options) == {"type"}:
                    props["source-address-translation"] = Property({"type": "automap"})
                elif translation_type == "snat" and set(translation.options) == {"type", "pool"}:
                    props["source-address-translation"] = Property({"type": "snat", "pool": translation.options["pool"][0]})
                else:
                    raise CommandError("translation requires automap or snat with pool")
                if "persist" in args.options:
                    props["persist"] = Property(args.options["persist"][1])
            try:
                with repository.edit(appliance) as edit:
                    if spec.kind == "pool":
                        members = resolve_members(edit, args.options["members"][1], scope)
                        props["members"] = Property(members)
                        props.setdefault("load-balancing-mode", Property("round-robin", Origin.DEFAULT))
                    if spec.kind == "virtual":
                        props["profile-kinds"] = Property(profile_kinds(edit, profiles, scope))
                        ip = props["destination"].value.rsplit(":", 1)[0]
                        address_key = ObjectKey(scope, "ltm.virtual-address", ip)
                        if address_key not in set(edit.keys()):
                            edit.create(address_key, {"address": Property(ip), "auto-delete": Property("true")})
                        props["virtual-address"] = Property(ip)
                    edit.create(target, props)
            except (StateError, KeyError) as error:
                raise CommandError(str(error)) from error
            return Result()
        return run

    for spec in SPECS:
        registry.register(Operation("create", ("ltm", spec.kind), spec.arguments, create(spec), object_kind="ltm." + spec.kind))

    def create_monitor(protocol):
        def run(_context, args):
            key = objects.key_for("ltm.monitor." + protocol, args.positional[0], _context.scope)
            if args.options.keys() != MONITOR_ARGS.options.keys():
                raise CommandError("this slice requires defaults-from, interval, timeout, send and recv")
            if args.options["defaults-from"][0] != protocol:
                raise CommandError("monitor parent must match its protocol")
            try:
                with repository.edit(appliance) as edit:
                    other = objects.key_for("ltm.monitor." + ("http" if protocol == "https" else "https"),key.name,key.scope)
                    if other in set(edit.keys()):
                        raise StateError("monitor name already exists with another protocol")
                    props = {name: Property(values[0]) for name, values in args.options.items()}
                    edit.create(key, props)
            except StateError as error:
                raise CommandError(str(error)) from error
            return Result()
        return run

    def modify_pool(_context, args):
        if not args.options:
            raise CommandError("this slice requires monitor or members")
        try:
            with repository.edit(appliance) as edit:
                key = objects.key_for("ltm.pool", args.positional[0], _context.scope)
                scope = key.scope
                props = edit.get(key)
                before = deepcopy(props)
                if "monitor" in args.options:
                    props["monitor"] = Property(args.options["monitor"][0])
                if "members" in args.options:
                    members = props["members"].value
                    action, payload = args.options["members"]
                    if action == "modify":
                        if not isinstance(payload, dict):
                            raise StateError("member edits require nested blocks: members modify { MEMBER:PORT { session user-disabled state user-down } }")
                        for member, changes in payload.items():
                            if member not in members:
                                raise StateError(f"pool member {member!r} does not exist")
                            if not changes or set(changes) - MEMBER_PROPERTIES.options.keys():
                                raise StateError("member modify supports nonempty session/state blocks only")
                            members[member].update(changes)
                    else:
                        if action == "delete":
                            if isinstance(payload, dict) and any(payload.values()):
                                raise StateError("member deletion does not accept property values")
                            for entry in payload:
                                host, port = endpoint(entry)
                                del members[f"{host}:{port}"]
                        else:
                            additions = resolve_members(edit, payload, scope)
                            if action == "replace-all-with":
                                members.clear()
                            elif set(additions) & members.keys():
                                raise StateError("pool member already exists")
                            members.update(additions)
                edit.replace(key, props)
                record_changes(edit, key, before, props)
                if "monitor" in args.options:
                    invalidate_health(edit, key)
                elif "members" in args.options and args.options["members"][0] != "modify":
                    state = edit.runtime()
                    for bucket in ("ltm-health", "ltm-probe-failures", "ltm-counters", "network-probes"):
                        entries = state.facts.get(bucket, {}).get(appliance, {}).get(key.pack(), {})
                        for member in set(entries) - members.keys():
                            del entries[member]
                    edit.set_runtime(state, changed=[key])
        except (StateError, KeyError) as error:
            raise CommandError(str(error)) from error
        return Result()

    for protocol in ("http","https"):
        registry.register(Operation("create", ("ltm","monitor",protocol), MONITOR_SCHEMAS[protocol], create_monitor(protocol)))
    registry.register(Operation("modify", ("ltm", "pool"),
                                Arguments((name,), {"monitor": (reference(name, "ltm.monitor.https", "ltm.monitor.http", builtins=("http", "/Common/http", "none")),),
                                                    "members": (choice("modify", "add", "delete", "replace-all-with"), member_payload)}), modify_pool, object_kind="ltm.pool"))

    def delete(kind):
        def run(_context, args):
            try:
                with repository.edit(appliance) as edit:
                    key = objects.key_for("ltm." + kind, args.positional[0], _context.scope)
                    props = edit.get(key)
                    edit.delete(key)
                    if kind == "virtual" and "virtual-address" in props:
                        ip = props["virtual-address"].value
                        others = [record for record, values in edit.records().items()
                                  if record.kind == "ltm.virtual" and record.scope == key.scope and
                                  values.get("virtual-address", Property(None)).value == ip]
                        address_key = ObjectKey(key.scope, "ltm.virtual-address", ip)
                        if not others and edit.get(address_key).get("auto-delete", Property("true")).value == "true":
                            edit.delete(address_key)
                    state = edit.runtime()
                    for bucket in ("ltm-observations", "ltm-health", "ltm-counters", "ltm-probe-failures", "ltm-stat-resets", "network-probes"):
                        state.facts.get(bucket, {}).get(appliance, {}).pop(key.pack(), None)
                    edit.set_runtime(state)
            except StateError as error:
                raise CommandError(str(error)) from error
            return Result()
        return run

    for kind in ("node", "pool", "virtual", "virtual-address", "monitor.https", "monitor.http"):
        route = ("ltm", *kind.split("."))
        registry.register(Operation("delete", route, Arguments((name,)), delete(kind), object_kind="ltm." + kind))

    def modify_fields(kind, schema):
        def run(_context, args):
            if not args.options:
                raise CommandError("at least one property required")
            try:
                with repository.edit(appliance) as edit:
                    key = objects.key_for("ltm." + kind, args.positional[0], _context.scope)
                    props = edit.get(key)
                    if kind.startswith("monitor.") and "defaults-from" in args.options:
                        if args.options["defaults-from"][0] != kind.split(".")[-1]:
                            raise CommandError("monitor parent must match its protocol")
                    before = deepcopy(props)
                    props.update({field: Property(value[0]) for field, value in args.options.items() if field != "profiles"})
                    if kind == "virtual" and "profiles" in args.options:
                        action, requested = args.options["profiles"]
                        profile_kinds(edit, requested, key.scope)
                        current = before.get("profiles", Property([])).value
                        attached = {profile_key(edit, p, key.scope): p for p in current}
                        incoming = {profile_key(edit, p, key.scope): p for p in requested}
                        if action == "add":
                            if attached.keys() & incoming.keys():
                                raise StateError("profile already attached")
                            updated = [*current, *requested]
                        elif action == "delete":
                            if incoming.keys() - attached.keys():
                                raise StateError("profile is not attached")
                            updated = [p for identity, p in attached.items() if identity not in incoming]
                        else:
                            updated = requested
                        if not updated:
                            raise StateError("this slice requires at least one virtual profile")
                        props["profiles"] = Property(updated)
                        props["profile-kinds"] = Property(profile_kinds(edit, updated, key.scope))
                    if kind == "virtual" and "destination" in args.options:
                        ip = props["destination"].value.rsplit(":",1)[0]
                        address_key = ObjectKey(key.scope,"ltm.virtual-address",ip)
                        if address_key not in set(edit.keys()):
                            edit.create(address_key,{"address":Property(ip),"auto-delete":Property("true")})
                        props["virtual-address"] = Property(ip)
                    edit.replace(key, props)
                    if kind == "virtual" and before.get("virtual-address") != props.get("virtual-address"):
                        old = before.get("virtual-address")
                        if old:
                            address_key = ObjectKey(key.scope,"ltm.virtual-address",old.value)
                            used = any(record.kind=="ltm.virtual" and record.scope==key.scope and
                                       values.get("virtual-address",Property(None)).value==old.value
                                       for record,values in edit.records().items())
                            if not used and edit.get(address_key).get("auto-delete",Property("true")).value=="true":
                                edit.delete(address_key)
                    record_changes(edit, key, before, props)
                    if kind.startswith("monitor."):
                        for edge in edit.dependencies.incoming(key):
                            invalidate_health(edit, edge.source)
            except StateError as error:
                raise CommandError(str(error)) from error
            return Result()
        return run

    for kind, schema in (
        ("node", Arguments((name,), {"description": (word,), **MEMBER_PROPERTIES.options})),
        ("virtual", Arguments((name,), {"pool": (reference(name, "ltm.pool"),), "destination": (destination,),
                                        "profiles": (choice("add", "delete", "replace-all-with"), PROFILE_COLLECTION)})),
        ("monitor.https", MONITOR_SCHEMAS["https"]),
        ("monitor.http", MONITOR_SCHEMAS["http"]),
    ):
        registry.register(Operation("modify", ("ltm", *kind.split(".")), schema,
                                    modify_fields(kind, schema), object_kind="ltm." + kind))

    def reset_stats(kind):
        def run(context, args):
            from .runtime import reset_statistics
            try:
                with repository.edit(appliance) as edit:
                    reset_statistics(edit, objects.key_for("ltm." + kind, args.positional[0], context.scope))
            except (StateError, ValueError) as error:
                raise CommandError(str(error)) from error
            return Result()
        return run

    for kind in ("node", "pool", "virtual"):
        registry.register(Operation("reset-stats", ("ltm", kind), Arguments((name,)), reset_stats(kind)))

    def save(_context, _args):
        repository.save(appliance)
        return Result()

    def load(_context, _args):
        from .runtime import reconcile_configuration

        try:
            with repository.command():
                with repository.read(appliance) as view:
                    previous = view.records()
                repository.load(appliance)
                with repository.edit(appliance) as edit:
                    state = edit.runtime()
                    reconcile_configuration(state, appliance, previous, edit.records())
                    edit.set_runtime(state, changed=[])
        except StateError as error:
            raise CommandError(str(error)) from error
        return Result()

    registry.register(Operation("load", ("sys", "config"), Arguments(), load))
    registry.register(Operation("save", ("sys", "config"), Arguments(), save))
