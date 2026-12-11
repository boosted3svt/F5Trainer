"""Descriptor-driven LTM configuration families. No data-plane execution."""
import json
from ipaddress import IPv4Address, ip_network
from dataclasses import dataclass

from simulator.cli.parser import CommandError, Group
from simulator.cli.registry import Arguments, Operation, Result, keyword, word
from simulator.engine.dependencies import Relation, Influence
from simulator.cli.values import described, reference, sequence, entries, opaque
from simulator.engine.state import ObjectKey, Property, Origin, StateError


def identity(node):
    value = word(node)
    if not value or any(c.isspace() or c in '{}"\\' for c in value):
        raise CommandError("expected an object identity")
    if "/" in value:
        try:
            key_for("identity", value, ("Common",))
        except StateError as error:
            raise CommandError(str(error)) from error
    return value


def key_for(kind, text, scope):
    parts = text.split("/")
    if text.startswith("/"):
        if len(parts) < 3 or any(p in ("", ".", "..") for p in parts[1:]):
            raise StateError("expected /partition/name or /partition/folder/name")
        return ObjectKey(tuple(parts[1:-1]), kind, parts[-1])
    if "/" in text:
        raise StateError("relative folder names require validation")
    return ObjectKey(scope, kind, text)


def natural(node):
    value = keyword(node)
    if not value.isascii() or not value.isdigit():
        raise CommandError("expected a nonnegative integer")
    return value


def one_of(*values):
    def convert(node):
        value = keyword(node)
        if value not in values:
            raise CommandError(f"supported values: {', '.join(values)}")
        return value
    convert.choices = values
    return convert


def collection(node):
    if not isinstance(node, Group):
        raise CommandError("expected collection block")
    values = [identity(item) for item in node.items]
    if len(set(values)) != len(values):
        raise CommandError("duplicate collection entry")
    return values


def addresses(node):
    return [str(IPv4Address(value)) for value in collection(node)]


def records(node):
    if not isinstance(node, Group) or len(node.items) % 2:
        raise CommandError("expected record names with data blocks")
    result = {}
    for index in range(0, len(node.items), 2):
        record = word(node.items[index])
        block = node.items[index+1]
        if not isinstance(block, Group) or record in result:
            raise CommandError("invalid or duplicate data-group record")
        fields = Arguments(options={"data": (word,)}).bind(block.items)
        result[record] = fields.options.get("data", ("",))[0]
    return result


def origins(node):
    if not isinstance(node, Group) or len(node.items) % 2:
        raise CommandError("expected origin network and empty block pairs")
    result = {}
    for index in range(0, len(node.items), 2):
        network = str(ip_network(word(node.items[index]), strict=False))
        block = node.items[index+1]
        if not isinstance(block, Group) or block.items or network in result:
            raise CommandError("origin blocks must be empty and unique")
        result[network] = {}
    return result


def ipv4(node):
    return str(IPv4Address(word(node)))


def chain(node):
    if not isinstance(node, Group) or len(node.items) % 2:
        raise CommandError("expected named certificate/key chain blocks")
    result = {}
    for index in range(0, len(node.items), 2):
        label = identity(node.items[index])
        block = node.items[index+1]
        if not isinstance(block, Group) or label in result:
            raise CommandError("invalid certificate/key chain")
        bound = CHAIN_FIELDS.bind(block.items)
        if set(bound.options) != {"cert", "key"}:
            raise CommandError("chain requires cert and key")
        result[label] = {field: value[0] for field, value in bound.options.items()}
    return result


identity.value_hint = "object name"
natural.value_hint = "nonnegative integer"
ipv4.value_hint = "IPv4 address"
collection = sequence(collection, described(identity, hint="object name"))
addresses = sequence(addresses, ipv4)
records = entries(records, described(word, hint="record name"), Arguments(options={"data": (word,)}), field="records", actions={"delete": Arguments()})
origins = entries(origins, described(word, hint="network/prefix"), Arguments(), field="origins")
CHAIN_FIELDS = Arguments(options={"cert": (reference(identity, "sys.file.ssl-cert"),),
                                 "key": (reference(identity, "sys.file.ssl-key"),)})
chain = entries(chain, described(identity, hint="chain name"), CHAIN_FIELDS, field="cert-key-chain", actions={"delete": Arguments()})


@dataclass(frozen=True)
class ObjectSpec:
    route: tuple[str, ...]
    fields: dict
    builtin: str | None = None

    @property
    def kind(self):
        return ".".join(self.route)


SPECS = (
    ObjectSpec(("auth", "partition"), {}),
    ObjectSpec(("sys", "folder"), {}),
    ObjectSpec(("ltm", "profile", "tcp"), {"defaults-from": reference(identity, "ltm.profile.tcp", builtins=("tcp", "/Common/tcp")), "idle-timeout": natural, "description": word}, "tcp"),
    ObjectSpec(("ltm", "profile", "udp"), {"defaults-from": reference(identity, "ltm.profile.udp", builtins=("udp", "/Common/udp")), "idle-timeout": natural, "description": word}, "udp"),
    ObjectSpec(("ltm", "profile", "http"), {"defaults-from": reference(identity, "ltm.profile.http", builtins=("http", "/Common/http")), "description": word}, "http"),
    ObjectSpec(("ltm", "profile", "client-ssl"), {"defaults-from": reference(identity, "ltm.profile.client-ssl", builtins=("clientssl", "/Common/clientssl")), "description": word, "cert-key-chain": (one_of("add", "delete", "replace-all-with"), chain)}, "clientssl"),
    ObjectSpec(("ltm", "persistence", "cookie"), {"defaults-from": reference(identity, "ltm.persistence.cookie", builtins=("cookie", "/Common/cookie")), "method": one_of("insert", "rewrite", "passive", "hash"), "cookie-name": word}, "cookie"),
    ObjectSpec(("ltm", "data-group", "internal"), {"type": one_of("string"), "records": (one_of("add", "delete", "replace-all-with"), records)}),
    ObjectSpec(("ltm", "snat"), {"translation": ipv4, "origins": (one_of("add", "delete", "replace-all-with"), origins), "description": word}),
    ObjectSpec(("ltm", "snatpool"), {"members": (one_of("add", "delete", "replace-all-with"), addresses), "description": word}),
)
BUILTIN_PROFILES = {"tcp": "ltm.profile.tcp", "udp": "ltm.profile.udp",
                    "http": "ltm.profile.http", "clientssl": "ltm.profile.client-ssl",
                    "serverssl": "ltm.profile.server-ssl"}


def parent_targets(spec):
    def extract(source, props):
        if "defaults-from" in props:
            parent = key_for(spec.kind, props["defaults-from"].value, ("Common",) if props["defaults-from"].value == spec.builtin else source.scope)
            if not (parent.scope == ("Common",) and parent.name == spec.builtin):
                yield parent
    return extract


RELATIONS = tuple(Relation(spec.kind, "parent", spec.kind, parent_targets(spec),
                           Influence.TARGET_TO_SOURCE) for spec in SPECS if spec.builtin)


def effective(view, key, seen=None):
    seen = set() if seen is None else seen
    if key in seen:
        raise StateError("profile inheritance cycle")
    seen.add(key)
    values = view.get(key)
    spec = next((s for s in SPECS if s.kind == key.kind), None)
    if spec and spec.builtin and "defaults-from" in values:
        parent = key_for(key.kind, values["defaults-from"].value, ("Common",) if values["defaults-from"].value == spec.builtin else key.scope)
        if not (parent.scope == ("Common",) and parent.name == spec.builtin):
            inherited = effective(view, parent, seen)
            for field, prop in inherited.items():
                if field != "defaults-from" and field not in values:
                    values[field] = Property(prop.value, Origin.INHERITED)
    return values


def chain_targets(kind, field):
    def extract(source, props):
        for pair in props.get("cert-key-chain", Property({})).value.values():
            yield key_for(kind, pair[field], source.scope)
    return extract


RELATIONS += (
    Relation("ltm.profile.client-ssl", "certificate", "sys.file.ssl-cert",
             chain_targets("sys.file.ssl-cert", "cert")),
    Relation("ltm.profile.client-ssl", "key", "sys.file.ssl-key",
             chain_targets("sys.file.ssl-key", "key")),
)


def store_metadata(edit, kind, name, *, scope=("Common",), **metadata):
    if kind not in ("sys.file.ssl-cert", "sys.file.ssl-key"):
        raise StateError("unsupported synthetic metadata kind")
    allowed = {"subject", "issuer", "expires", "algorithm", "bits"}
    if metadata.keys() - allowed or not all(isinstance(value, (str, int)) for value in metadata.values()):
        raise StateError("only sanitized synthetic metadata fields are accepted")
    edit.create(key_for(kind, name, scope), {field: Property(value) for field, value in metadata.items()})


def profile_targets(source, props):
    for value in props.get("profiles", Property([])).value:
        if value in BUILTIN_PROFILES or value in ("/Common/" + n for n in BUILTIN_PROFILES):
            continue
        kind = props.get("profile-kinds", Property({})).value.get(value)
        if kind is None:
            raise StateError(f"profile kind unresolved for {value}")
        yield key_for(kind, value, source.scope)


@dataclass(frozen=True)
class ObjectView:
    route: tuple[str, ...]
    name: str
    fields: tuple
    one_line: bool


def render(view):
    parts = []
    for name, value in view.fields:
        if isinstance(value, dict):
            text = "{ " + " ".join(json.dumps(k) + " { " + (
                " ".join(field + " " + item for field, item in v.items()) if isinstance(v, dict)
                else "data " + json.dumps(v)) + " }" for k, v in value.items()) + " }"
        elif isinstance(value, list):
            text = "{ " + " ".join(value) + " }"
        else:
            text = json.dumps(value) if not value or any(c.isspace() or c in '{}"' for c in value) else value
        parts.append(f"{name} {text}")
    body = " ".join(parts) if view.one_line else "\n    " + "\n    ".join(parts) + "\n"
    return f"{' '.join(view.route)} {view.name} {{ {body} }}" if view.one_line else f"{' '.join(view.route)} {view.name} {{{body}}}"


def register(registry, repo, appliance="appliance"):
    def scope_exists(scope):
        if scope == ("Common",):
            return True
        with repo.read(appliance) as view:
            keys = set(view.keys())
        if ObjectKey(("Common",), "auth.partition", scope[0]) not in keys and scope[0] != "Common":
            return False
        return all(ObjectKey(scope[:index], "sys.folder", scope[index]) in keys for index in range(1, len(scope)))
    registry.scope_exists = scope_exists
    def scope_names():
        with repo.read(appliance) as view:
            names = {"/Common"}
            for key in view.keys():
                if key.kind == "auth.partition":
                    names.add("/" + key.name)
                elif key.kind == "sys.folder":
                    names.add("/" + "/".join((*key.scope, key.name)))
        return names
    registry.scope_names = scope_names

    def object_names(kind, context):
        with repo.read(appliance) as view:
            keys = [key for key in view.keys() if key.kind == kind]
        return [key.name if key.scope == context.scope or kind == "auth.partition" else "/" + "/".join((*key.scope, key.name))
                for key in keys]
    registry.object_names = object_names

    def collection_names(kind, target, field, context):
        try:
            with repo.read(appliance) as view:
                value = view.get(key_for(kind, target, context.scope))[field].value
            return list(value)
        except (StateError, KeyError):
            return []
    registry.collection_names = collection_names
    registry.renderer.register("ltm-objects", ObjectView, render)
    register_metadata(registry, repo, appliance)
    def handler(spec, verb):
        def run(context, args):
            scope = getattr(context, "scope", ("Common",))
            try:
                if spec.kind == "auth.partition":
                    if "/" in args.positional[0]:
                        raise StateError("partition commands require an unqualified partition name")
                    scope = ("Common",)
                key = key_for(spec.kind, args.positional[0], scope)
                if verb == "list":
                    if {"all-properties", "non-default-properties"} <= args.options.keys():
                        raise StateError("conflicting display policies")
                    with repo.read(appliance) as view:
                        values = effective(view, key) if "all-properties" in args.options else view.get(key)
                    fields = tuple((name, values[name].value) for name in spec.fields if name in values)
                    label = "/" + "/".join((*key.scope, key.name))
                    return Result(view=ObjectView(spec.route, label, fields, "one-line" in args.options), profile="ltm-objects")
                with repo.edit(appliance) as edit:
                    if verb == "delete":
                        edit.delete(key)
                    else:
                        props = {} if verb == "create" else edit.get(key)
                        if spec.kind == "auth.partition" and key.name == "Common":
                            raise StateError("Common is a built-in partition")
                        if not args.options and (spec.fields or verb != "create"):
                            raise StateError("at least one supported property required")
                        if spec.kind == "ltm.data-group.internal" and verb == "modify" and "type" in args.options:
                            if args.options["type"][0] != props.get("type", Property(None)).value:
                                raise StateError("data-group type cannot be changed")
                        for name, value in args.options.items():
                            if len(value) == 1:
                                props[name] = Property(value[0])
                            else:
                                action, incoming = value
                                prior = props.get(name, Property({} if isinstance(incoming, dict) else [])).value
                                if verb == "create" and action == "delete":
                                    raise StateError("cannot delete collection entries during creation")
                                if action == "replace-all-with":
                                    updated = incoming
                                elif isinstance(incoming, dict):
                                    updated = dict(prior)
                                    for item in incoming:
                                        if action == "delete":
                                            if item not in updated:
                                                raise StateError("record does not exist")
                                            del updated[item]
                                        elif item in updated:
                                            raise StateError("record already exists")
                                        else:
                                            updated[item] = incoming[item]
                                else:
                                    updated = list(prior)
                                    for item in incoming:
                                        if action == "delete":
                                            if item not in updated:
                                                raise StateError("collection entry does not exist")
                                            updated.remove(item)
                                        elif item in updated:
                                            raise StateError("collection entry already exists")
                                        else:
                                            updated.append(item)
                                props[name] = Property(updated)
                        if verb == "create":
                            edit.create(key, props)
                        else:
                            edit.replace(key, props)
                return Result()
            except (StateError, ValueError) as error:
                raise CommandError(str(error)) from error
        return run
    for spec in SPECS:
        for verb in ("create", "modify", "delete", "list"):
            fields = {"one-line": (), "all-properties": (), "non-default-properties": ()} if verb == "list" else {n: c if isinstance(c, tuple) else (c,) for n, c in spec.fields.items()} if verb != "delete" else {}
            registry.register(Operation(verb, spec.route, Arguments((identity,), fields), handler(spec, verb), object_kind=spec.kind))


@dataclass(frozen=True)
class RuleView:
    name: str
    body: str


def rule_body(node):
    if not isinstance(node, Group):
        raise CommandError("expected an iRule body block")
    return node.raw[1:-1]


rule_body = opaque(rule_body, "iRule source; execution is not simulated")


def register_metadata(registry, repo, appliance):
    registry.renderer.register("ltm-objects", RuleView, lambda v: "ltm rule " + v.name + " {" + v.body + "}")
    def rule(verb):
        def run(context, args):
            try:
                key = key_for("ltm.rule", args.positional[0], context.scope)
                if verb == "list":
                    if {"all-properties", "non-default-properties"} <= args.options.keys():
                        raise StateError("conflicting display policies")
                    with repo.read(appliance) as view:
                        body = view.get(key)["body"].value
                    return Result(view=RuleView(args.positional[0], body), profile="ltm-objects")
                with repo.edit(appliance) as edit:
                    if verb == "delete":
                        edit.delete(key)
                    else:
                        props = {"body": Property(args.positional[1])}
                        if verb == "create":
                            edit.create(key, props)
                        else:
                            edit.replace(key, props)
                return Result()
            except StateError as error:
                raise CommandError(str(error)) from error
        return run
    for verb in ("create", "modify", "list", "delete"):
        positional = (identity, rule_body) if verb in ("create", "modify") else (identity,)
        registry.register(Operation(verb, ("ltm", "rule"), Arguments(positional), rule(verb), object_kind="ltm.rule"))

    def metadata(kind):
        def run(context, args):
            try:
                with repo.read(appliance) as view:
                    values = view.get(key_for(kind, args.positional[0], context.scope))
                text = "Simulator synthetic metadata\n" + "\n".join(field + " " + json.dumps(prop.value)
                                                                             for field, prop in values.items())
                return Result(text)
            except StateError as error:
                raise CommandError(str(error)) from error
        return run
    for kind in ("sys.file.ssl-cert", "sys.file.ssl-key"):
        registry.register(Operation("list", tuple(kind.split(".")), Arguments((identity,)), metadata(kind), object_kind=kind))
