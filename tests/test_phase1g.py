import sqlite3
import subprocess
import sys

import pytest

from simulator.engine.state import ObjectKey, StateError
from simulator.modules.ltm.commands import open_repository
from simulator.modules.ltm.runtime import advance, observations
from simulator.training.__main__ import prepare

POOL = ObjectKey(("Common",), "ltm.pool", "training_pool")


def snapshot(repo):
    with repo.read("appliance") as view:
        return view.records(), view.runtime().pack()


def test_minimal_scenario_reset_and_scheduled_replay(tmp_path):
    repo = prepare(tmp_path / "world")
    baseline = tmp_path / "baseline"
    repo.checkpoint(baseline)
    initial = snapshot(repo)
    with repo.edit("appliance") as edit:
        advance(edit, seconds=10, requests=20, pool=POOL)
    first = snapshot(repo)
    with repo.read("appliance") as view:
        assert observations(view, POOL)["Status"]["Available Members"] == "1"
        assert view.runtime().pending == []
    repo.restore_checkpoint(baseline)
    assert snapshot(repo) == initial
    with repo.edit("appliance") as edit:
        advance(edit, seconds=10, requests=20, pool=POOL)
    assert snapshot(repo) == first


def test_saved_configuration_restore_via_cli_after_restart(tmp_path):
    path = tmp_path / "world"
    prepare(path)
    command = [sys.executable, "-m", "simulator", "--database", str(path)]
    edit = subprocess.run(command, input="modify ltm node 192.0.2.10 description changed\n",
                          text=True, capture_output=True)
    assert edit.returncode == 0, edit.stderr
    loaded = subprocess.run(command,
        input="load sys config\nlist ltm node 192.0.2.10\nshow ltm pool training_pool members\nquit\n",
        text=True, capture_output=True)
    assert loaded.returncode == 0, loaded.stderr
    assert "changed" not in loaded.stdout and "Availability : available" in loaded.stdout


@pytest.mark.parametrize("corruption", ["format", "reference", "runtime"])
def test_failed_reset_preserves_current_world(tmp_path, corruption):
    repo = prepare(tmp_path / "world")
    baseline = tmp_path / "bad"
    repo.checkpoint(baseline)
    with sqlite3.connect(baseline) as db:
        if corruption == "format":
            db.execute("PRAGMA user_version=999")
        elif corruption == "reference":
            db.execute("DELETE FROM objects WHERE key=?", (ObjectKey(("Common",), "ltm.node", "192.0.2.10").pack(),))
        else:
            db.execute("UPDATE world SET runtime='{}'")
    before = snapshot(repo)
    with pytest.raises(StateError):
        repo.restore_checkpoint(baseline)
    assert snapshot(repo) == before


def test_prepare_preserves_existing_file(tmp_path):
    path = tmp_path / "existing"
    path.write_bytes(b"existing data")
    with pytest.raises(FileExistsError):
        prepare(path)
    assert path.read_bytes() == b"existing data"


def test_instructor_cli_reset_and_independent_database(tmp_path):
    path, baseline, peer = tmp_path / "world", tmp_path / "baseline", tmp_path / "peer"
    command = [sys.executable, "-m", "simulator.training", "--database", str(path)]
    for args in (["prepare"], ["checkpoint", "--checkpoint", str(baseline)]):
        result = subprocess.run(command + args, text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
    independent = prepare(peer)
    repo = open_repository(path)
    with repo.edit("appliance") as edit:
        advance(edit, seconds=12)
    reset = subprocess.run(command + ["reset", "--checkpoint", str(baseline)], text=True, capture_output=True)
    assert reset.returncode == 0, reset.stderr
    assert snapshot(open_repository(path)) == snapshot(independent)


def test_ssh_guard_rejects_remote_command(tmp_path, monkeypatch):
    monkeypatch.setenv("SSH_ORIGINAL_COMMAND", "id")
    result = subprocess.run([sys.executable, "-m", "simulator", "--ssh-login",
                             "--database", str(tmp_path / "never-created")],
                            text=True, input="pwd\n", capture_output=True)
    assert result.returncode == 1
    assert "requires an interactive shell" in result.stderr
    assert not (tmp_path / "never-created").exists()
