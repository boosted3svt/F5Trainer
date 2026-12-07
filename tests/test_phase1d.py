import sqlite3
from dataclasses import replace
from io import StringIO

import pytest

from simulator.cli.parser import CommandError
from simulator.cli.registry import Arguments, Operation, Result, word
from simulator.cli.shell import build_registry, replay
from simulator.engine.dependencies import DependencySchema, Edge, Influence, Relation
from simulator.engine.repository import Repository
from simulator.engine.state import ObjectKey, Property, StateError


def key(kind, name):
    return ObjectKey(("exercise",), kind, name)


def links(prop):
    def extract(source, props):
        return [ObjectKey.unpack(packed) for packed in props.get(prop, Property([])).value]
    return extract


def refs(*targets):
    return Property([target.pack() for target in targets])


def implicit(_key):
    return {"weight": Property(3)}


PART = key("part", "part")
GROUP = key("group", "group")
REPORT = key("report", "report")
MEMBER = key("entry", "member")
UNRELATED = key("part", "other")
SCHEMA = DependencySchema("lab-v1", [
    Relation("entry", "input", "part", links("inputs"), Influence.TARGET_TO_SOURCE, implicit=implicit),
    Relation("entry", "owner", "group", links("owner"), Influence.SOURCE_TO_TARGET),
    Relation("report", "summary", "group", links("summary"), Influence.TARGET_TO_SOURCE),
    Relation("part", "note", "part", links("note")),
    Relation("part", "observed", "part", links("observed"), Influence.TARGET_TO_SOURCE, required=False),
])


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "world.sqlite", dependencies=SCHEMA)


def populate(repo):
    with repo.edit("a") as edit:
        edit.create(REPORT, {"summary": refs(GROUP)})
        edit.create(MEMBER, {"owner": refs(GROUP), "inputs": refs(PART, PART)})
        edit.create(GROUP, {})
        edit.create(UNRELATED, {"weight": Property(100)})


def test_indexes_and_implicit_creation(repo):
    populate(repo)
    with repo.read("a") as view:
        assert view.get(PART) == implicit(PART)
        assert view.dependencies.incoming(PART) == (Edge(MEMBER, "input", PART),)
        assert view.dependencies.outgoing(MEMBER) == (
            Edge(MEMBER, "input", PART), Edge(MEMBER, "owner", GROUP))
        assert view.dependencies.affected([PART]) == (PART, MEMBER, GROUP, REPORT)


def test_restrict_delete_then_reassign_in_one_command(repo):
    populate(repo)
    with pytest.raises(StateError, match="requires.*via input"), repo.edit("a") as edit:
        edit.delete(PART)
        edit.replace(MEMBER, edit.get(MEMBER))
    with repo.edit("a") as edit:
        edit.delete(PART)
        edit.replace(MEMBER, {"inputs": refs(UNRELATED), "owner": refs(GROUP)})
    assert edit.affected == (MEMBER, GROUP, REPORT)
    with repo.read("a") as view:
        assert view.dependencies.incoming(PART) == ()
        assert view.dependencies.incoming(UNRELATED) == (Edge(MEMBER, "input", UNRELATED),)
        assert PART not in view.records()


def test_all_dependent_state_rolls_back(repo):
    populate(repo)
    new_part = replace(PART, name="implicit")
    with repo.read("a") as view:
        before = view.records(), view.runtime().pack(), view.revision
    with pytest.raises(StateError, match="requires"), repo.edit("a") as edit:
        state = edit.runtime()
        state.clock += 1
        edit.set_runtime(state)
        edit.replace(MEMBER, {"inputs": refs(new_part), "owner": refs(replace(GROUP, name="absent"))})
    assert not edit.affected
    with repo.read("a") as view:
        assert (view.records(), view.runtime().pack(), view.revision) == before
        assert view.dependencies.incoming(PART) == (Edge(MEMBER, "input", PART),)
        assert not view.dependencies.incoming(new_part)


def test_candidate_scope_appliance_and_type(repo):
    populate(repo)
    with pytest.raises(StateError, match="wrong target kind"), repo.edit("a") as edit:
        edit.replace(MEMBER, {"owner": refs(PART)})
    with pytest.raises(StateError, match="requires"), repo.edit("b") as edit:
        edit.create(REPORT, {"summary": refs(GROUP)})
    with pytest.raises(StateError, match="requires"), repo.edit("a") as edit:
        edit.replace(REPORT, {"summary": refs(replace(GROUP, scope=("other",)))})


def test_removed_influence_and_unaffected_neighbor(repo):
    populate(repo)
    second = replace(GROUP, name="new")
    with repo.edit("a") as edit:
        edit.create(second, {})
        edit.replace(MEMBER, {"inputs": refs(PART), "owner": refs(second)})
    assert set(edit.affected) == {MEMBER, GROUP, REPORT, second}
    assert edit.affected.index(GROUP) < edit.affected.index(REPORT)
    assert edit.affected.index(MEMBER) < edit.affected.index(second)
    with repo.edit("a") as edit:
        edit.delete(MEMBER)
    assert edit.affected == (second,)
    with repo.read("a") as view:
        assert view.dependencies.incoming(PART) == ()
        assert view.dependencies.incoming(second) == ()


def test_cycle_policy_and_weak_target_removal(repo):
    with repo.edit("a") as edit:
        edit.create(PART, {"note": refs(UNRELATED), "observed": refs(UNRELATED)})
        edit.create(UNRELATED, {"note": refs(PART)})
    with pytest.raises(StateError, match="cyclic"), repo.edit("a") as edit:
        edit.replace(UNRELATED, {"observed": refs(PART)})
    with repo.edit("a") as edit:
        edit.replace(PART, {"observed": refs(UNRELATED)})
        edit.delete(UNRELATED)
    assert edit.affected == (PART,)
    with repo.edit("a") as edit:
        edit.create(UNRELATED, {})
    assert edit.affected == (UNRELATED, PART)


def test_deterministic_incremental_matches_full_evaluation(repo):
    populate(repo)
    second = replace(MEMBER, name="branch")
    with repo.edit("a") as edit:
        edit.create(second, {"inputs": refs(PART), "owner": refs(GROUP)})

    def evaluate(view, order, values):
        for obj in order:
            if obj.kind == "part":
                values[obj] = view.get(obj)["weight"].value + view.runtime().facts.get(obj.pack(), 0)
            elif obj.kind == "group":
                values[obj] = sum(values[e.source] for e in view.dependencies.incoming(obj)
                                  if e.role == "owner")
            else:
                values[obj] = sum(values[e.target] for e in view.dependencies.outgoing(obj)
                                  if e.role in ("input", "summary"))
        return values

    with repo.read("a") as view:
        initial = evaluate(view, view.dependencies.affected(view.records()), {})
    with repo.edit("a") as edit:
        state = edit.runtime()
        state.facts[PART.pack()] = 7
        edit.set_runtime(state, changed=[PART])
    assert edit.affected == (PART, second, MEMBER, GROUP, REPORT)
    with repo.read("a") as view:
        full_order = view.dependencies.affected(reversed(view.records()))
        assert full_order == view.dependencies.affected(view.records())
        incremental = evaluate(view, edit.affected, initial.copy())
        assert incremental == evaluate(view, full_order, {})
        assert incremental[REPORT] == 20 and initial[REPORT] == 6


def test_load_rebuild_and_checkpoint(repo, tmp_path):
    populate(repo)
    repo.save("a")
    with repo.edit("a") as edit:
        edit.delete(REPORT)
        edit.replace(MEMBER, {})
        edit.delete(GROUP)
    repo.load("a")
    snapshot = tmp_path / "copy.sqlite"
    repo.checkpoint(snapshot)
    with Repository(snapshot, dependencies=SCHEMA).read("a") as view:
        assert view.dependencies.affected([PART]) == (PART, MEMBER, GROUP, REPORT)
    with pytest.raises(StateError, match="profile"):
        Repository(snapshot)
    with sqlite3.connect(repo.path) as db:
        db.execute("DELETE FROM saved_objects WHERE key=?", (PART.pack(),))
    with pytest.raises(StateError, match="requires"):
        repo.load("a")
    with repo.read("a") as view:
        assert view.dependencies.affected([PART]) == (PART, MEMBER, GROUP, REPORT)
        assert view.revision == 3


def test_dependency_error_through_shell(repo):
    populate(repo)
    registry = build_registry()

    def remove(_context, bound):
        try:
            with repo.edit("a") as edit:
                edit.delete(key("part", bound.positional[0]))
        except StateError as exc:
            raise CommandError(str(exc)) from exc
        return Result()

    registry.register(Operation("remove", ("lab", "part"), Arguments((word,)), remove))
    out, err = StringIO(), StringIO()
    assert replay(["remove lab part part", "pwd"], registry, out, err) == 1
    assert "requires 'part' via input" in err.getvalue() and out.getvalue() == "/\n"
    with repo.read("a") as view:
        assert view.revision == 1


@pytest.mark.parametrize("valid", [True, False])
def test_v1_migration_is_atomic(repo, valid):
    populate(repo)
    repo.save("a")
    with sqlite3.connect(repo.path) as db:
        db.execute("DROP TABLE edges")
        db.execute("DROP TABLE dependency_profile")
        db.execute("PRAGMA user_version=1")
        if not valid:
            db.execute("DELETE FROM objects WHERE key=?", (GROUP.pack(),))
    if valid:
        reopened = Repository(repo.path, dependencies=SCHEMA)
        with reopened.read("a") as view:
            assert view.dependencies.affected([PART]) == (PART, MEMBER, GROUP, REPORT)
            assert view.revision == 1
        reopened.load("a", 1)
    else:
        with pytest.raises(StateError, match="requires"):
            Repository(repo.path, dependencies=SCHEMA)
        with sqlite3.connect(repo.path) as db:
            assert db.execute("PRAGMA user_version").fetchone() == (1,)
            assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='edges'").fetchone()


def test_implicit_rules_reject_type_cycles():
    rule = Relation("a", "link", "b", links("link"), implicit=implicit)
    with pytest.raises(ValueError, match="type cycle"):
        DependencySchema("bad", [rule, replace(rule, source_kind="b", target_kind="a")])


def test_reopening_with_changed_relation_contract_fails(repo):
    with pytest.raises(StateError, match="profile"):
        Repository(repo.path, dependencies=DependencySchema(SCHEMA.profile, ()))


def test_multiple_implicit_targets_validated_in_final_state(tmp_path):
    def make_branch(_key):
        return {"inputs": refs(PART)}

    schema = DependencySchema("implicit-chain", [
        Relation("report", "branch", "entry", links("entries"), implicit=make_branch),
        Relation("entry", "input", "part", links("inputs"), implicit=implicit),
        Relation("report", "input", "part", links("inputs")),
    ])
    repo = Repository(tmp_path / "chain", dependencies=schema)
    with repo.edit("a") as edit:
        edit.create(REPORT, {"entries": refs(MEMBER), "inputs": refs(PART)})
    with repo.read("a") as view:
        assert set(view.keys()) == {REPORT, MEMBER, PART}
        assert {e.source for e in view.dependencies.incoming(PART)} == {REPORT, MEMBER}


def test_unspecified_runtime_roots_invalidate_this_appliance(repo):
    populate(repo)
    with repo.edit("peer") as edit:
        edit.create(key("part", "peer-only"), {})
    with repo.edit("a") as edit:
        edit.set_runtime(edit.runtime())
    assert set(edit.affected) == {PART, MEMBER, GROUP, REPORT, UNRELATED}
