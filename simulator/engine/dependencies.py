"""Object-module contracts and deterministic traversal of the reference index."""
import heapq
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from simulator.compat import StringEnum
from graphlib import CycleError, TopologicalSorter
from typing import TYPE_CHECKING

from .state import ObjectKey, Property, StateError, encode

if TYPE_CHECKING:
    from .repository import Edit

Properties = dict[str, Property]


class Influence(StringEnum):
    NONE = "none"
    TARGET_TO_SOURCE = "target-to-source"
    SOURCE_TO_TARGET = "source-to-target"


@dataclass(frozen=True)
class Relation:
    source_kind: str
    role: str
    target_kind: str
    targets: Callable[[ObjectKey, Properties], Iterable[ObjectKey]]
    influence: Influence = Influence.NONE
    required: bool = True
    implicit: Callable[[ObjectKey], Properties] | None = None
    alternatives: tuple[str, ...] = ()


class DependencySchema:
    """Use a new profile ID whenever the semantics of a module hook change."""
    def __init__(self, profile: str, relations: Iterable[Relation]):
        if not profile:
            raise ValueError("dependency profile requires an ID")
        self.profile = profile
        self._rules = {}
        self._by_kind = defaultdict(list)
        creation = TopologicalSorter()
        factories = {}
        for rule in relations:
            key = (rule.source_kind, rule.role)
            if not all((*key, rule.target_kind)) or key in self._rules:
                raise ValueError(f"invalid or duplicate relation {key}")
            if not isinstance(rule.influence, Influence):
                raise ValueError(f"invalid influence for {key}")
            if rule.implicit is not None:
                if not rule.required:
                    raise ValueError("implicit creation requires a mandatory target")
                factory = factories.setdefault(rule.target_kind, rule.implicit)
                if factory is not rule.implicit:
                    raise ValueError(f"conflicting implicit factories for {rule.target_kind}")
                creation.add(rule.target_kind, rule.source_kind)
            self._rules[key] = rule
            self._by_kind[rule.source_kind].append(rule)
        try:
            creation.prepare()
        except CycleError as exc:
            raise ValueError("implicit creation rules form a type cycle") from exc

    def signature(self) -> str:
        return encode([[r.source_kind, r.role, r.target_kind, r.influence.value, r.required,
                        r.implicit is not None, list(r.alternatives)] for _, r in sorted(self._rules.items())])

    def rules(self, kind: str) -> Iterable[Relation]:
        return sorted(self._by_kind.get(kind, ()), key=lambda rule: rule.role)

    def relation(self, kind: str, role: str) -> Relation:
        return self._rules[kind, role]


@dataclass(frozen=True)
class Edge:
    source: ObjectKey
    role: str
    target: ObjectKey


class Dependencies:
    """Read-only graph for one appliance within its repository transaction."""
    def __init__(self, db: sqlite3.Connection, appliance: str, schema: DependencySchema):
        self._db = db
        self._appliance = appliance
        self._schema = schema

    def outgoing(self, key: ObjectKey) -> tuple[Edge, ...]:
        rows = self._db.execute("SELECT role, target FROM edges WHERE appliance=? AND source=?"
                                " ORDER BY role, target", (self._appliance, key.pack()))
        return tuple(Edge(key, role, ObjectKey.unpack(target)) for role, target in rows)

    def incoming(self, key: ObjectKey) -> tuple[Edge, ...]:
        rows = self._db.execute("SELECT source, role FROM edges WHERE appliance=? AND target=?"
                                " ORDER BY source, role", (self._appliance, key.pack()))
        return tuple(Edge(ObjectKey.unpack(source), role, key) for source, role in rows)

    def _exists(self, key: ObjectKey) -> bool:
        return self._db.execute("SELECT 1 FROM objects WHERE appliance=? AND key=?",
                                (self._appliance, key.pack())).fetchone() is not None

    def _effects(self, key: ObjectKey) -> set[ObjectKey]:
        result = set()
        for edge in self.incoming(key):
            rule = self._schema.relation(edge.source.kind, edge.role)
            if rule.influence == Influence.TARGET_TO_SOURCE:
                result.add(edge.source)
        for edge in self.outgoing(key):
            rule = self._schema.relation(key.kind, edge.role)
            if rule.influence == Influence.SOURCE_TO_TARGET and self._exists(edge.target):
                result.add(edge.target)
        return result

    def affected(self, roots: Iterable[ObjectKey]) -> tuple[ObjectKey, ...]:
        """Order the reachable influence graph, with prerequisites first."""
        pending = list(set(roots))
        effects = {}
        indegree = defaultdict(int)
        while pending:
            key = pending.pop()
            if key in effects:
                continue
            effects[key] = self._effects(key)
            for user in effects[key]:
                indegree[user] += 1
                pending.append(user)

        # Canonical packed keys give independent branches a stable tie-break.
        ready = [(key.pack(), key) for key in effects if not indegree[key]]
        heapq.heapify(ready)
        order = []
        visited = 0
        while ready:
            _, key = heapq.heappop(ready)
            visited += 1
            if self._exists(key):
                order.append(key)
            for user in effects[key]:
                indegree[user] -= 1
                if not indegree[user]:
                    heapq.heappush(ready, (user.pack(), user))
        if visited != len(effects):
            raise StateError("cyclic operational influence")
        return tuple(order)


def finalize(edit: "Edit", schema: DependencySchema, *, allow_implicit: bool) -> tuple[ObjectKey, ...]:
    """Materialize references from final candidate values before SQLite commit."""
    graph = edit.dependencies
    roots = set(edit._invalidated)
    check_targets = set(edit._changed)
    pending = sorted(edit._changed, key=ObjectKey.pack, reverse=True)
    while pending:
        source = pending.pop()
        roots.add(source)
        for edge in graph.outgoing(source):
            if schema.relation(source.kind, edge.role).influence == Influence.SOURCE_TO_TARGET:
                roots.add(edge.target)
        edit._db.execute("DELETE FROM edges WHERE appliance=? AND source=?",
                         (edit.appliance, source.pack()))
        if not graph._exists(source):
            continue
        properties = edit.get(source)
        for rule in schema.rules(source.kind):
            targets = set()
            for target in rule.targets(source, properties):
                if not isinstance(target, ObjectKey) or target.kind != rule.target_kind:
                    raise StateError(f"wrong target kind for relation {rule.role}")
                if rule.alternatives:
                    candidates = [ObjectKey(target.scope, kind, target.name, target.parents)
                                  for kind in (rule.target_kind, *rule.alternatives)]
                    existing = [candidate for candidate in candidates if graph._exists(candidate)]
                    if len(existing) > 1:
                        raise StateError(f"ambiguous target for relation {rule.role}")
                    if existing:
                        target = existing[0]
                targets.add(target)
            for target in sorted(targets, key=ObjectKey.pack):
                if (rule.implicit and allow_implicit and target not in edit._deleted
                        and not graph._exists(target)):
                    edit.create(target, rule.implicit(target))
                    pending.append(target)
                edit._db.execute("INSERT INTO edges VALUES (?, ?, ?, ?)",
                                 (edit.appliance, source.pack(), rule.role, target.pack()))
                check_targets.add(target)
                if rule.influence == Influence.SOURCE_TO_TARGET:
                    roots.add(target)

    for target in sorted(check_targets, key=ObjectKey.pack):
        if not graph._exists(target):
            for edge in graph.incoming(target):
                if schema.relation(edge.source.kind, edge.role).required:
                    raise StateError(f"{edge.source.name!r} requires {target.name!r} via {edge.role}")
    return graph.affected(roots)
