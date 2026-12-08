from io import StringIO
from pathlib import Path

import pytest

from simulator.cli.shell import build_registry, replay
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.views import register as views
from simulator.modules.ltm.runtime import observe, advance, observations
from simulator.training.scenario import load_scenario
from simulator.engine.state import ObjectKey

POOL = ObjectKey(("Common",), "ltm.pool", "training_pool")
VIP = ObjectKey(("Common",), "ltm.virtual", "training_vip")


def cli(repo, *commands):
    registry = build_registry()
    register(registry, repo)
    views(registry, repo)
    out, err = StringIO(), StringIO()
    result = replay(commands, registry, out, err)
    assert result == 0, err.getvalue()
    return out.getvalue()


@pytest.fixture
def repo(tmp_path):
    return load_scenario(tmp_path / "world", Path(__file__).parents[1] / "scenarios/basic-web.json")


def assert_virtual(repo, availability):
    text = cli(open_repository(repo.path), "show ltm virtual training_vip")
    assert f"Availability : {availability}" in text
    assert "State : enabled" in text


def test_reported_all_disabled_command_and_recovery(repo):
    assert_virtual(repo, "available")
    cli(repo, "modify ltm pool training_pool members modify { web01:80 { session user-disabled } web02:80 { session user-disabled } }")
    assert_virtual(repo, "unavailable")
    with repo.read("appliance") as view:
        data = observations(view, POOL)
        assert data["Status"]["Available Members"] == "0"
        assert data["Status"]["Current Active Members"] == "0"
        assert all(member["Status"]["Monitor Status"] == "up" for member in data["members"].values())
    with repo.edit("appliance") as edit:
        advance(edit, seconds=1, requests=10, pool=POOL)
    with repo.read("appliance") as view:
        assert observations(view, POOL)["Status"]["Total Requests"] == "0"
    cli(repo, "modify ltm pool training_pool members modify { web01:80 { session user-enabled state user-up } }")
    assert_virtual(repo, "available")


def test_empty_pool_is_unavailable_and_repopulates(repo):
    cli(repo, "modify ltm pool training_pool members delete { web01:80 web02:80 }")
    assert_virtual(repo, "unavailable")
    with repo.read("appliance") as view:
        assert observations(view, POOL)["Status"]["Total Members"] == "0"
    cli(repo, "modify ltm pool training_pool members add { web01:80 }")
    assert_virtual(repo, "unknown")
    with repo.edit("appliance") as edit:
        observe(edit, POOL, member="web01:80", healthy=True)
    assert_virtual(repo, "available")


@pytest.mark.parametrize("failure", ["health", "disabled", "forced"])
def test_node_failure_reaches_members_pool_and_vip(repo, failure):
    for name in ("web01", "web02"):
        if failure == "health":
            with repo.edit("appliance") as edit:
                observe(edit, ObjectKey(("Common",), "ltm.node", name), healthy=False)
        else:
            state = " state user-down" if failure == "forced" else ""
            cli(repo, f"modify ltm node {name} session user-disabled{state}")
    assert_virtual(repo, "unavailable")
    with repo.read("appliance") as view:
        assert observations(view, POOL)["Status"]["Current Active Members"] == "0"
    if failure == "health":
        with repo.edit("appliance") as edit:
            observe(edit, ObjectKey(("Common",), "ltm.node", "web01"), healthy=True)
    else:
        cli(repo, "modify ltm node web01 session user-enabled state user-up")
    assert_virtual(repo, "available")


def test_unknown_health_on_disabled_members_is_not_unknown_vip(repo):
    with repo.edit("appliance") as edit:
        for member in ("web01:80", "web02:80"):
            observe(edit, POOL, member=member, healthy=None)
    assert_virtual(repo, "unknown")
    cli(repo, "modify ltm pool training_pool members modify { web01:80 { session user-disabled } web02:80 { session user-disabled } }")
    assert_virtual(repo, "unavailable")


@pytest.mark.parametrize("failure", ["health", "disabled", "forced"])
def test_parent_marker_and_recovery_preserve_member_override(repo, failure):
    cli(repo, "modify ltm pool training_pool members modify { web01:80 { session user-disabled } }")
    if failure == "health":
        with repo.edit("appliance") as edit:
            observe(edit, ObjectKey(("Common",), "ltm.node", "web01"), healthy=False)
    else:
        fields = "session user-disabled" if failure == "disabled" else "state user-down"
        cli(repo, "modify ltm node web01 " + fields)
    text = cli(repo, "list ltm pool training_pool", "show ltm pool training_pool members")
    assert "session user-disabled(parent)" in text
    assert "Session Status : disabled(parent)" in text
    with repo.read("appliance") as view:
        assert view.get(POOL)["members"].value["web01:80"]["session"] == "user-disabled"
    if failure == "health":
        with repo.edit("appliance") as edit:
            observe(edit, ObjectKey(("Common",), "ltm.node", "web01"), healthy=True)
    else:
        cli(repo, "modify ltm node web01 session user-enabled state user-up")
    text = cli(repo, "list ltm pool training_pool")
    assert "session user-disabled(parent)" not in text
    assert "session user-disabled" in text


def test_shared_node_parent_failure_reaches_every_pool(repo):
    cli(repo, "modify ltm node web01 state user-down")
    for pool in ("training_pool", "training_second_pool"):
        text = cli(repo, f"list ltm pool {pool}")
        assert "session user-disabled(parent)" in text
    with repo.read("appliance") as view:
        single = ObjectKey(("Common",), "ltm.pool", "training_second_pool")
        assert observations(view, single)["Status"]["Availability"] == "unavailable"


def test_parent_health_failure_does_not_count_as_manual_mitigation(tmp_path):
    from simulator.training.control import report
    source = Path(__file__).parents[1] / "scenarios/failed-web-member.json"
    repo = load_scenario(tmp_path / "graded", source)
    with repo.edit("appliance") as edit:
        observe(edit, ObjectKey(("Common",), "ltm.node", "web02"), healthy=False)
    objective = report(repo, "grade")["objectives"][1]
    assert not objective["passed"]
    assert objective["evidence"]["administratively_disabled"] is False
    cli(repo, "modify ltm node web02 session user-disabled")
    assert report(repo, "grade")["objectives"][1]["passed"]
