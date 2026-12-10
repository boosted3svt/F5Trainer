import json
from io import StringIO
from pathlib import Path

import pytest

from simulator.cli.shell import build_registry, replay
from simulator.engine.state import ObjectKey, Property
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.views import register as views

POOL = ObjectKey(("Common",), "ltm.pool", "web_app_pool")


@pytest.fixture
def exercise(tmp_path):
    fixture = json.loads((Path(__file__).parents[1] / "fixtures/ltm/owner-example-001.json").read_text())
    repo = open_repository(tmp_path / "admin")
    with repo.edit("appliance") as edit:
        for name, address in (("web_node_01", "10.10.20.11"), ("web_node_02", "10.10.20.12")):
            edit.create(ObjectKey(("Common",), "ltm.node", name), {"address": Property(address)})
        edit.create(ObjectKey(("Common",), "ltm.monitor.https", "https_443_mon"), {})
        edit.create(POOL, {k: Property(v) for k, v in fixture["pool"]["configuration"].items()})
        state = edit.runtime()
        state.facts["ltm-observations"] = {"appliance": {POOL.pack(): {
            k: fixture["pool"][k] for k in ("Status", "Traffic", "members")}}}
        edit.set_runtime(state)
    return repo


def run(repo, *lines):
    registry = build_registry()
    register(registry, repo)
    views(registry, repo)
    out, err = StringIO(), StringIO()
    code = replay(lines, registry, out, err)
    return code, out.getvalue(), err.getvalue()


def command(properties, member="web_node_01:443"):
    return f"modify ltm pool web_app_pool members modify {{ {member} {{ {properties} }} }}"


def test_disable_offline_enable_and_reopen(exercise):
    repo = exercise
    with repo.read("appliance") as view:
        initial = view.runtime()
        initial.facts.pop("ltm-status-cache", None)
        original = initial.pack()
    for properties, expected, available in [
        ("session user-disabled", "disabled", "available"),
        ("state user-down session user-disabled", "forced-offline", "offline"),
        ("state user-up session user-enabled", "enabled", "available"),
    ]:
        code, _, err = run(repo, command(properties))
        assert code == 0, err
        reopened = open_repository(repo.path)
        code, out, err = run(reopened, "show ltm pool web_app_pool members")
        assert code == 0, err
        first = out.split("Ltm::Pool Member: web_node_01:443")[1].split("Ltm::Pool Member: web_node_02")[0]
        assert f"State : {expected}" in first and f"Availability : {available}" in first
        assert "Monitor Status : up" in first
        assert "Current Connections : 12" in first
        with repo.read("appliance") as view:
            state = view.runtime()
            state.facts.pop("audit-log", None)
            state.facts.pop("ltm-log", None)
            state.facts.pop("ltm-status-cache", None)
            assert state.pack() == original
    _, out, _ = run(repo, "list ltm pool web_app_pool")
    assert "session user-enabled" in out and "state user-up" in out


@pytest.mark.parametrize("edit", [
    "web_node_01:443 { session user-disabled } missing:443 { state user-down }",
    "web_node_01:443 { state invalid }",
    "web_node_01:443 { session user-disabled } web_node_01:443 { session user-enabled }",
])
def test_member_edit_atomicity(exercise, edit):
    with exercise.read("appliance") as view:
        before = view.records(), view.runtime().pack(), view.revision
    code, _, err = run(exercise, f"modify ltm pool web_app_pool members modify {{ {edit} }}")
    assert code == 1 and "Simulator error" in err
    with exercise.read("appliance") as view:
        assert (view.records(), view.runtime().pack(), view.revision) == before
