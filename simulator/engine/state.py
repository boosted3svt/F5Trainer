"""Storage types. Object modules supply canonical names and property semantics."""
import json
import random
from dataclasses import dataclass, field
from simulator.compat import StringEnum


class StateError(ValueError):
    """A simulator storage or validation error."""


class StorageBusy(StateError):
    """Another database operation held its lock past the bounded wait."""


def encode(value: object) -> str:
    """Accept lossless JSON data only (e.g. never coerce numeric map keys)."""
    try:
        text = json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        if json.loads(text) != value:
            raise StateError("value does not round-trip through JSON")
        return text
    except (TypeError, ValueError, RecursionError) as exc:
        raise StateError("expected finite JSON data with string keys") from exc


def _name(value: object) -> str:
    if not isinstance(value, str) or not value:
        raise StateError("expected a nonempty identity component")
    return value


@dataclass(frozen=True)
class ObjectKey:
    """A local identity within one appliance. Scope starts with the partition."""
    scope: tuple[str, ...]
    kind: str
    name: str
    parents: tuple[tuple[str, str], ...] = ()

    def __post_init__(self):
        if not isinstance(self.scope, tuple) or not isinstance(self.parents, tuple):
            raise StateError("scope and parent chain must be tuples")
        for component in (*self.scope, self.kind, self.name):
            _name(component)
        for pair in self.parents:
            if not isinstance(pair, tuple) or len(pair) != 2:
                raise StateError("expected parent kind and identity")
            for component in pair:
                _name(component)

    def pack(self) -> str:
        return encode([list(self.scope), self.kind, self.name, [list(p) for p in self.parents]])

    @classmethod
    def unpack(cls, text: str) -> "ObjectKey":
        scope, kind, name, parents = json.loads(text)
        if not isinstance(scope, list) or not isinstance(parents, list):
            raise StateError("invalid stored scope or parent chain")
        if any(not isinstance(pair, list) for pair in parents):
            raise StateError("invalid stored parent")
        return cls(tuple(scope), kind, name, tuple(tuple(pair) for pair in parents))


class Origin(StringEnum):
    EXPLICIT = "explicit"
    DEFAULT = "default"
    INHERITED = "inherited"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Property:
    value: object
    origin: Origin = Origin.EXPLICIT


def pack_properties(properties: dict[str, Property]) -> str:
    if not isinstance(properties, dict):
        raise StateError("expected a configuration property map")
    data = {}
    for name, prop in properties.items():
        _name(name)
        if not isinstance(prop, Property) or not isinstance(prop.origin, Origin):
            raise StateError("invalid configuration property")
        data[name] = [prop.origin.value, prop.value]
    return encode(data)


def unpack_properties(text: str) -> dict[str, Property]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise StateError("invalid configuration record")
    properties = {}
    for name, entry in data.items():
        if not isinstance(entry, list) or len(entry) != 2:
            raise StateError("invalid stored property")
        properties[_name(name)] = Property(entry[1], Origin(entry[0]))
    encode(data)
    return properties


@dataclass
class RuntimeState:
    """Detached runtime data for the entire exercise at a committed revision."""
    seed: int
    generator: random.Random
    clock: int = 0
    event_cursor: int = 0
    pending: list = field(default_factory=list)
    facts: dict = field(default_factory=dict)

    def pack(self) -> str:
        if type(self.seed) is not int:
            raise StateError("expected an integer seed")
        for number in (self.clock, self.event_cursor):
            if type(number) is not int or number < 0:
                raise StateError("expected a nonnegative clock and event cursor")
        if not isinstance(self.pending, list) or not isinstance(self.facts, dict):
            raise StateError("invalid runtime payload")
        version, internal, gaussian = self.generator.getstate()
        return encode([self.seed, [version, list(internal), gaussian], self.clock,
                       self.event_cursor, self.pending, self.facts])

    @classmethod
    def unpack(cls, text: str) -> "RuntimeState":
        seed, state, clock, cursor, pending, facts = json.loads(text)
        version, internal, gaussian = state
        generator = random.Random(0)
        generator.setstate((version, tuple(internal), gaussian))
        result = cls(seed, generator, clock, cursor, pending, facts)
        result.pack()
        return result
