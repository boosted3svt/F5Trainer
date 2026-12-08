"""Structural input only. Interpretation of a block belongs to its descriptor."""
from dataclasses import dataclass
from importlib.resources import files

from lark import Lark, Tree, UnexpectedCharacters, UnexpectedToken


@dataclass(frozen=True)
class Span:
    start: int
    end: int
    line: int
    column: int


@dataclass(frozen=True)
class Atom:
    raw: str
    value: str
    span: Span

    @property
    def quoted(self) -> bool:
        return self.raw.startswith(("'", '"'))


@dataclass(frozen=True)
class Group:
    items: tuple["Node", ...]
    span: Span
    raw: str = ""


Node = Atom | Group


class CommandError(ValueError):
    def __init__(self, message: str, span: Span | None = None):
        super().__init__(message)
        self.span = span


class Incomplete(CommandError):
    """More input may complete this command."""


_GRAMMAR = Lark(files(__package__).joinpath("grammar.lark").read_text(),
                parser="lalr", propagate_positions=True)
MAX_CHARS = 16384
MAX_DEPTH = 64


def _node(tree: Tree, depth: int, source: str) -> Node:
    meta = tree.meta
    span = Span(meta.start_pos, meta.end_pos, meta.line, meta.column)
    if tree.data == "group":
        if depth >= MAX_DEPTH:
            raise CommandError("block nesting limit exceeded", span)
        return Group(tuple(_node(child, depth + 1, source) for child in tree.children), span, source[span.start:span.end])
    raw = str(tree.children[0])
    # Keep escapes verbatim until a release-specific codec interprets them.
    value = raw[1:-1] if raw.startswith(("'", '"')) else raw
    return Atom(raw, value, span)


def parse(source: str) -> tuple[Node, ...]:
    if len(source) > MAX_CHARS:
        raise CommandError("command length limit exceeded")
    if any(ord(char) < 32 and char not in "\t\r\n" or ord(char) == 127 for char in source):
        raise CommandError("unsupported control character")
    try:
        tree = _GRAMMAR.parse(source)
    except UnexpectedToken as exc:
        if exc.token.type == "$END":
            end = len(source)
            raise Incomplete("unclosed block", Span(end, end, source.count("\n") + 1,
                                                    end - source.rfind("\n"))) from None
        pos = exc.pos_in_stream
        raise CommandError("unexpected token", Span(pos, pos + 1, exc.line, exc.column)) from None
    except UnexpectedCharacters as exc:
        pos = exc.pos_in_stream
        span = Span(pos, pos + 1, exc.line, exc.column)
        if source[pos] in "\"'":
            raise Incomplete("unclosed quoted value", span) from None
        raise CommandError("unexpected character", span) from None
    return tuple(_node(child, 0, source) for child in tree.children)
