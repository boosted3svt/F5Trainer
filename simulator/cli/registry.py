"""Route resolution and declarative argument binding shared by all modules."""
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace

from simulator.rendering.renderer import Renderer

from .parser import Atom, CommandError, Group, Node

Path = tuple[str, ...]
Codec = Callable[[Node], object]


def word(node: Node) -> str:
    if isinstance(node, Atom):
        return node.value
    raise CommandError("expected a value", node.span)


def keyword(node: Node) -> str:
    if isinstance(node, Atom) and not node.quoted:
        return node.value
    raise CommandError("expected an unquoted keyword", node.span)


word.value_hint = "text"
keyword.value_hint = "keyword"


@dataclass(frozen=True)
class Arguments:
    positional: tuple[Codec, ...] = ()
    # An empty tuple declares a flag. Other entries consume typed arguments.
    options: Mapping[str, tuple[Codec, ...]] = field(default_factory=dict)
    optional_positional: int = 0
    variadic: Codec | None = None

    def bind(self, nodes: tuple[Node, ...]) -> "Bound":
        if len(nodes) < len(self.positional) - self.optional_positional:
            raise CommandError("missing command argument")
        values = tuple(codec(node) for codec, node in zip(self.positional, nodes))
        if self.variadic is not None:
            if self.options:
                raise CommandError("variadic arguments cannot also declare named options")
            return Bound(values + tuple(self.variadic(node) for node in nodes[len(values):]), {})
        options = {}
        index = len(values)
        while index < len(nodes):
            key = nodes[index]
            name = keyword(key)
            if name not in self.options:
                raise CommandError(f"unsupported option {name!r}", key.span)
            if name in options:
                raise CommandError(f"repeated option {name!r}", key.span)
            codecs = self.options[name]
            index += 1
            if index + len(codecs) > len(nodes):
                raise CommandError(f"missing argument for {name!r}", key.span)
            options[name] = tuple(codec(node) for codec, node in zip(codecs, nodes[index:]))
            index += len(codecs)
        return Bound(values, options)


def fields(schema: Arguments) -> Codec:
    """Bind a property block using the same rules as top-level arguments."""
    def bind_group(node: Node) -> Bound:
        if not isinstance(node, Group):
            raise CommandError("expected a property block", node.span)
        return schema.bind(node.items)
    bind_group.arguments = schema
    return bind_group


@dataclass(frozen=True)
class Bound:
    positional: tuple[object, ...]
    options: Mapping[str, tuple[object, ...]]


@dataclass
class Context:
    module: Path = ()
    scope: Path = ("Common",)
    shell: str = "tmsh"


@dataclass(frozen=True)
class Result:
    text: str = ""
    exit_requested: bool = False
    view: object | None = None
    profile: str = "simulator"

    def __post_init__(self):
        if self.text and self.view is not None:
            raise ValueError("result must have one output source")


@dataclass(frozen=True)
class Operation:
    verb: str
    route: Path
    arguments: Arguments
    handler: Callable[[Context, Bound], Result]
    object_kind: str | None = None


class Registry:
    def __init__(self) -> None:
        self.input_error = None
        self.command_context = None
        self.command_start = None
        self.command_finish = None
        self.collection_names = None
        self.object_names = None
        self.scope_exists = None
        self.scope_names = None
        self.reference_catalog = None
        self.renderer = Renderer()
        self.operations: dict[Path, Operation] = {}
        self.modules: set[Path] = {()}

    def register_module(self, path: Path) -> None:
        self.modules.update(path[:i] for i in range(1, len(path) + 1))

    def register(self, operation: Operation) -> None:
        if operation.verb == "list" and operation.object_kind and operation.arguments.positional:
            original = operation.handler
            kind = operation.object_kind
            def list_handler(context, bound):
                if bound.positional:
                    return original(context, bound)
                names = sorted(self.object_names(kind, context)) if self.object_names else []
                results = [original(context, Bound((name,), bound.options)) for name in names]
                text = []
                for result in results:
                    if result.view is None:
                        text.append(result.text)
                    else:
                        text.append(self.renderer.render(result.view, result.profile).text)
                return Result("\n".join(text))
            operation = replace(operation, handler=list_handler,
                                arguments=replace(operation.arguments, optional_positional=1))
        key = (operation.verb, *operation.route)
        if key in self.operations:
            raise ValueError(f"duplicate operation {key}")
        self.operations[key] = operation
        self.register_module(operation.route[:-1])

    def routes(self, context: Context) -> Iterator[tuple[Path, Operation]]:
        for key, operation in self.operations.items():
            yield key, operation
            depth = len(context.module)
            if depth and operation.route[:depth] == context.module:
                yield (operation.verb, *operation.route[depth:]), operation

    def resolve(self, nodes: tuple[Node, ...], context: Context) -> Result:
        words = []
        for node in nodes:
            if not isinstance(node, Atom) or node.quoted:
                break
            words.append(node.value)
        matches = [(len(path), op) for path, op in self.routes(context)
                   if tuple(words[:len(path)]) == path]
        if not matches:
            raise CommandError("unsupported command", nodes[0].span)
        length = max(size for size, _ in matches)
        candidates = [op for size, op in matches if size == length]
        if len(candidates) != 1:
            raise CommandError("ambiguous command", nodes[0].span)
        op = candidates[0]
        return op, op.arguments.bind(nodes[length:])


    def _execute_recorded(self, nodes: tuple[Node, ...], context: Context) -> Result:
        if not nodes:
            return Result()
        token = self.command_start(nodes, context) if self.command_start else None
        operation, bound = None, None
        try:
            operation, bound = self.resolve(nodes, context)
            result = operation.handler(context, bound)
        except CommandError as error:
            if self.command_finish:
                self.command_finish(token, nodes, context, operation, bound, False, str(error), None)
            raise
        if self.command_finish:
            self.command_finish(token, nodes, context, operation, bound, True, None, result)
        return result


    def execute(self, nodes: tuple[Node, ...], context: Context) -> Result:
        if not self.command_context:
            return self._execute_recorded(nodes, context)
        failure = None
        with self.command_context():
            try:
                result = self._execute_recorded(nodes, context)
            except CommandError as error:
                failure = error
        if failure is not None:
            raise failure
        return result
