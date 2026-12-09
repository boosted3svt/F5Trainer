import sqlite3
from dataclasses import replace
from io import StringIO

import pytest

from simulator.cli.parser import CommandError
from simulator.cli.registry import Arguments, Operation, Result, word
from simulator.cli.shell import build_registry, replay
from simulator.engine.repository import Repository
from simulator.engine.state import ObjectKey, Origin, Property, StateError

KEY = ObjectKey(("partition", "folder"), "lab.item", "A")
PROPS = {
    "label": Property("Original Spelling"),
    "limit": Property(0, Origin.DEFAULT),
    "nested": Property([{"source": "base"}], Origin.INHERITED),
    "unknown": Property(None, Origin.UNKNOWN),
}


@pytest.fixture
def repo(tmp_path):
    return Repository(tmp_path / "world.sqlite", seed=17)


def test_scoped_identity_and_provenance(repo):
    keys = [KEY, replace(KEY, kind="lab.other"), replace(KEY, scope=("partition/folder",)),
            replace(KEY, parents=(("lab.group", "B"),)), replace(KEY, name="a")]
    with repo.edit("first") as edit:
        for key in keys:
            edit.create(key, PROPS)
    with repo.edit("second") as edit:
        edit.create(KEY, {})
    with repo.read("first") as view:
        assert view.records() == dict.fromkeys(keys, PROPS)
        view.get(KEY)["nested"].value[0]["source"] = "detached"
        assert view.get(KEY) == PROPS
    with repo.read("second") as view:
        assert view.records() == {KEY: {}}


def advance(edit):
    state = edit.runtime()
    state.clock += 5
    state.event_cursor += 1
    state.pending.append({"clock": state.clock + 10, "sequence": state.event_cursor})
    state.facts["sample"] = state.generator.random()
    edit.set_runtime(state)
    return state.facts["sample"]


def test_failed_batch_rolls_back_config_runtime_and_revision(repo):
    with repo.edit("one") as edit:
        edit.create(KEY, PROPS)
    with repo.read("one") as view:
        checkpoint = view.runtime().pack()
    other = replace(KEY, name="other")
    with pytest.raises(StateError, match="already exists"), repo.edit("one") as edit:
        edit.create(other, {})
        edit.replace(KEY, {})
        advance(edit)
        edit.create(other, PROPS)
    with repo.read("one") as view:
        assert view.records() == {KEY: PROPS}
        assert view.runtime().pack() == checkpoint
        assert view.revision == 1


def test_configuration_history_and_reopen(repo):
    assert repo.save("first") == 0
    with repo.edit("first") as edit:
        edit.create(KEY, PROPS)
    revision = repo.save("first")
    assert revision == repo.save("first")
    with repo.edit("first") as edit:
        edit.delete(KEY)
        advance(edit)
    with repo.edit("peer") as edit:
        edit.create(KEY, {"label": Property("peer")})
    reopened = Repository(repo.path, seed=222)
    with reopened.read("first") as view:
        assert view.records() == {}
        runtime = view.runtime().pack()
    reopened.load("first")
    with reopened.read("first") as view:
        assert view.get(KEY) == PROPS
        assert view.runtime().pack() == runtime
        assert view.revision == 4
    reopened.load("first", 0)
    with reopened.read("first") as view:
        assert view.records() == {}
    with reopened.read("peer") as view:
        assert view.get(KEY)["label"].value == "peer"


def test_corrupt_save_rejected_after_partial_restore(repo):
    with repo.edit("one") as edit:
        edit.create(KEY, PROPS)
    revision = repo.save("one")
    with repo.edit("one") as edit:
        edit.replace(KEY, {})
    with sqlite3.connect(repo.path) as db:
        db.execute("INSERT INTO saved_objects VALUES (?, ?, ?, ?)",
                   ("one", revision, replace(KEY, name="broken").pack(), '{"bad":["unexpected",0]}'))
    with pytest.raises(StateError, match="invalid saved"):
        repo.load("one", revision)
    with repo.read("one") as view:
        assert view.records() == {KEY: {}}
        assert view.revision == 2


def test_checkpoint_replays_independently_including_saved_config(repo, tmp_path):
    with repo.edit("one") as edit:
        edit.create(KEY, PROPS)
        advance(edit)
    repo.save("one")
    path = tmp_path / "snapshot.sqlite"
    repo.checkpoint(path)
    clone = Repository(path)
    with repo.edit("one") as first, clone.edit("one") as second:
        assert first.revision == second.revision == 1
        assert first.runtime().pack() == second.runtime().pack()
        assert [advance(first) for _ in range(5)] == [advance(second) for _ in range(5)]
        assert first.runtime().pack() == second.runtime().pack()
        first.delete(KEY)
    clone.load("one", 1)
    with clone.read("one") as view:
        assert view.get(KEY) == PROPS
    with repo.read("one") as view:
        assert view.records() == {}
    with pytest.raises(FileExistsError):
        repo.checkpoint(path)


@pytest.mark.parametrize("action", ["replace", "delete", "load"])
def test_missing_record_or_revision(repo, action):
    with pytest.raises(StateError, match="does not exist"):
        if action == "load":
            repo.load("one")
        else:
            with repo.edit("one") as edit:
                if action == "delete":
                    edit.delete(KEY)
                else:
                    edit.replace(KEY, {})
    with repo.read("one") as view:
        assert view.revision == 0


@pytest.mark.parametrize("value", [float("nan"), {"nested": {2: "coercion"}}, ("tuple",)])
def test_reject_lossy_properties(repo, value):
    with pytest.raises(StateError), repo.edit("one") as edit:
        edit.create(KEY, {"bad": Property(value)})
    with repo.read("one") as view:
        assert view.records() == {}
        assert view.revision == 0


@pytest.mark.parametrize("sql", ["PRAGMA user_version=99", "CREATE TABLE unrelated(x)"])
def test_unsupported_database_preserved(tmp_path, sql):
    path = tmp_path / "other.sqlite"
    with sqlite3.connect(path) as db:
        db.execute(sql)
    before = path.read_bytes()
    with pytest.raises(StateError, match="unsupported"):
        Repository(path)
    assert path.read_bytes() == before


def test_synthetic_handler_uses_engine_through_shell(repo):
    registry = build_registry()

    def create(_context, arguments):
        key = replace(KEY, name=arguments.positional[0])
        try:
            with repo.edit("one") as edit:
                edit.create(key, PROPS)
        except StateError as exc:
            raise CommandError(str(exc)) from exc
        return Result()

    registry.register(Operation("make", ("test", "sample"), Arguments((word,)), create))
    out, err = StringIO(), StringIO()
    assert replay(["cd test", "make sample A", "make sample A", "pwd"], registry, out, err) == 1
    assert "already exists" in err.getvalue()
    assert out.getvalue() == "/test\n"
    with Repository(repo.path).read("one") as view:
        assert view.records() == {KEY: PROPS}
        assert view.revision == 1


def test_process_exit_with_uncommitted_command(repo):
    import subprocess
    import sys

    child = """
import os
import sys
from simulator.engine.repository import Repository
from simulator.engine.state import ObjectKey
db = Repository(sys.argv[1])
with db.edit("one") as edit:
    edit.create(ObjectKey((), "test", "uncommitted"), {})
    state = edit.runtime()
    state.clock += 9
    edit.set_runtime(state)
    os._exit(23)
"""
    with repo.edit("one") as edit:
        edit.create(KEY, PROPS)
    assert subprocess.run([sys.executable, "-c", child, str(repo.path)]).returncode == 23
    with Repository(repo.path).read("one") as view:
        assert view.records() == {KEY: PROPS}
        assert view.runtime().clock == 0
        assert view.revision == 1


def test_restore_newer_checkpoint_then_save_load_selects_new_revision(repo, tmp_path):
    with repo.edit("one") as edit:
        edit.create(KEY, PROPS)
    for _ in range(6):
        with repo.edit("one") as edit:
            advance(edit)
    old_save = repo.save("one")
    checkpoint = tmp_path / "newer.sqlite"
    repo.checkpoint(checkpoint)

    recovered = Repository(tmp_path / "recovered.sqlite")
    recovered.restore_checkpoint(checkpoint)
    with recovered.edit("one") as edit:
        edit.replace(KEY, {"description": Property("recovered change")})
    assert recovered.save("one") > old_save
    with recovered.edit("one") as edit:
        edit.delete(KEY)
    recovered.load("one")
    with recovered.read("one") as view:
        assert view.get(KEY) == {"description": Property("recovered change")}
