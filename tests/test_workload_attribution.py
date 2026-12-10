import json
from pathlib import Path

import pytest

from simulator.appliance import open_repository
from simulator.cli.parser import parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.shell import output
from simulator.engine.state import StateError
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import COUNTERS, observations
from simulator.training.control import inject, step
from simulator.training.scenario import prepare_scenario


def command(repo, text):
    session = TraineeSession(repo)
    result = output(session.registry.execute(parse(text), Context()), session.registry)
    assert not result.error, result.text
    return result.text


def stats(repo, kind, name, appliance="appliance"):
    with repo.read(appliance) as view:
        result = observations(view, key_for("ltm." + kind, name, ("Common",)))
    return {field: int(result["Traffic"].get(field, result["Status"].get(field, 0)))
            for field in COUNTERS}


@pytest.fixture
def repo(tmp_path):
    source = Path(__file__).resolve().parents[1] / "scenarios/basic-web.json"
    doc = json.loads(source.read_text())
    doc["events"] = []
    return prepare_scenario(tmp_path / "world", doc)


def second_vip(repo):
    command(repo, "create ltm virtual second destination 198.51.100.11:80 profiles add { tcp http } pool training_pool source-address-translation { type automap }")


def test_shared_pool_aggregates_vips_and_replays(repo, tmp_path):
    second_vip(repo)
    repo.checkpoint(tmp_path / "before")
    step(repo, seconds=2, requests=11, virtual="training_vip")
    first = stats(repo, "virtual", "training_vip")
    assert first["Packets In"] == 11 and first["Packets Out"] == 22
    pool = stats(repo, "pool", "training_pool")
    for field in ("Packets In", "Packets Out", "Bits In", "Bits Out", "Total Connections", "Total Requests"):
        assert first[field] == pool[field]
    step(repo, seconds=3, requests=7, virtual="second")
    other = stats(repo, "virtual", "second")
    pool = stats(repo, "pool", "training_pool")
    for field in ("Packets In", "Packets Out", "Bits In", "Bits Out", "Total Connections", "Total Requests"):
        assert pool[field] == first[field] + other[field]
    assert stats(repo, "virtual", "training_vip") == first
    assert "Packets In : 11" in command(repo, "show ltm virtual training_vip")
    assert "Packets In : 18" in command(repo, "show ltm pool training_pool")
    with repo.read("appliance") as view:
        expected = view.runtime().pack()
    reopened = open_repository(repo.path)
    reopened.restore_checkpoint(tmp_path / "before")
    step(reopened, seconds=2, requests=11, virtual="training_vip")
    step(reopened, seconds=3, requests=7, virtual="second")
    with reopened.read("appliance") as view:
        assert view.runtime().pack() == expected


def test_pool_target_inference_and_invalid_target_rollback(repo):
    step(repo, seconds=1, requests=4, pool="training_pool")
    assert stats(repo, "virtual", "training_vip")["Total Requests"] == 4
    second_vip(repo)
    with repo.read("appliance") as view:
        before = view.runtime().pack()
    for target in ({"pool": "training_pool"}, {"virtual": "absent"},
                   {"pool": "third_pool", "virtual": "training_vip"}):
        with pytest.raises(StateError):
            step(repo, seconds=10, requests=5, **target)
        with repo.read("appliance") as view:
            assert view.runtime().pack() == before


def test_resets_are_local_and_future_workload_is_counted(repo):
    step(repo, seconds=1, requests=9, virtual="training_vip")
    command(repo, "reset-stats ltm virtual training_vip")
    assert stats(repo, "virtual", "training_vip")["Packets In"] == 0
    assert stats(repo, "pool", "training_pool")["Packets In"] == 9
    step(repo, seconds=1, requests=3, virtual="training_vip")
    assert stats(repo, "virtual", "training_vip")["Packets In"] == 3
    assert stats(repo, "virtual", "training_vip")["Maximum Connections"] == 1
    command(repo, "reset-stats ltm pool training_pool")
    step(repo, seconds=1, requests=2, virtual="training_vip")
    assert stats(repo, "pool", "training_pool")["Packets In"] == 2
    assert stats(repo, "virtual", "training_vip")["Packets In"] == 5


def test_failed_members_stop_completed_traffic(repo):
    for name in ("web01:80", "web02:80"):
        inject(repo, pool="training_pool", member=name, healthy=False, at=2)
    step(repo, seconds=4, requests=12, virtual="training_vip")
    assert stats(repo, "virtual", "training_vip")["Packets In"] == 6
    assert stats(repo, "pool", "training_pool")["Packets In"] == 6
    step(repo, seconds=1, requests=5, virtual="training_vip")
    assert stats(repo, "virtual", "training_vip")["Packets In"] == 6


def test_legacy_pool_without_vip_still_accepts_workload(repo):
    inject(repo, pool="third_pool", member="web02:80", healthy=True)
    step(repo, seconds=1, requests=3, pool="third_pool")
    assert stats(repo, "pool", "third_pool")["Packets In"] == 3
    assert stats(repo, "virtual", "training_vip")["Packets In"] == 0


def test_cli_workload_and_ha_ownership(tmp_path):
    import subprocess
    import sys

    doc = json.loads((Path(__file__).resolve().parents[1] / "scenarios/ha-web.json").read_text())
    repo = prepare_scenario(tmp_path / "pair", doc)
    step(repo, seconds=2, requests=5, virtual="web_vip")
    assert stats(repo, "virtual", "web_vip")["Packets In"] == 5
    assert stats(repo, "virtual", "web_vip", "peer")["Packets In"] == 0
    with pytest.raises(StateError, match="owner"):
        step(repo, seconds=2, requests=3, virtual="web_vip", appliance="peer")
    command(repo, "run sys failover standby")
    result = subprocess.run([sys.executable, "-m", "simulator.training", "--database", str(repo.path),
                             "advance", "--seconds", "2", "--requests", "3",
                             "--virtual", "web_vip", "--peer", "bigip-b"],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert stats(repo, "virtual", "web_vip", "peer")["Packets In"] == 3
    assert stats(repo, "virtual", "web_vip")["Packets In"] == 5
