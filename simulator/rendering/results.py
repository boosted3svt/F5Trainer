"""Detached view data passed from handlers to output formatters."""
from dataclasses import dataclass
from simulator.compat import StringEnum

from simulator.engine.state import ObjectKey, Origin, Property, encode


class Display(StringEnum):
    CONFIGURED = "configured"
    ALL = "all"
    NON_DEFAULT = "non-default"


@dataclass(frozen=True)
class Field:
    name: str
    value: str


@dataclass(frozen=True)
class Configuration:
    key: ObjectKey
    fields: tuple[Field, ...]
    one_line: bool = False


def configuration(key: ObjectKey, properties: dict[str, Property], *,
                  order: tuple[str, ...], display: Display = Display.CONFIGURED,
                  one_line: bool = False) -> Configuration:
    """The provider supplies field order and resolved property origins."""
    if not isinstance(display, Display):
        raise ValueError("unknown display policy")
    selected = []
    for name in order:
        prop = properties.get(name)
        if prop is None:
            continue
        visible = (display == Display.ALL or
                   display == Display.CONFIGURED and prop.origin == Origin.EXPLICIT or
                   display == Display.NON_DEFAULT and prop.origin in (Origin.EXPLICIT, Origin.INHERITED))
        if visible:
            selected.append(Field(name, encode(prop.value)))
    return Configuration(key, tuple(selected), one_line)


@dataclass(frozen=True)
class Operational:
    key: ObjectKey
    fields: tuple[Field, ...]


@dataclass(frozen=True)
class Diagnostic:
    message: str
    line: int | None = None
    column: int | None = None


@dataclass(frozen=True)
class Text:
    value: str
