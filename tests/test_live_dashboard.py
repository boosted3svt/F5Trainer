import json
from pathlib import Path

import pytest

from simulator.appliance import open_repository
from simulator.cli.parser import parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.engine.state import StateError
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observations
from simulator.training import control, live
from simulator.training.scenario import prepare_scenario

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"


@pytest.fixture
def repo(tmp_path):
    document = json.loads((SCENARIOS / "basic-web.json").read_text())
    document["events"] = []
    return prepare_scenario(tmp_path / "world", document)


def state(repo):
    with repo.read("appliance") as view:
        return view.runtime()


def data(repo, kind, name, device="appliance"):
    with repo.read(device) as view:
        return observations(view, key_for("ltm." + kind, name, ("Common",)))


def configure(repo, action, device="appliance", **values):
    live.configure(repo, device, dict(action=action, **values))


def fault(repo, **values):
    configure(repo, "failure", kind="member", pool="training_pool", member="web02:80",
              behavior="flap", down="2", up="3", **values)


def test_independent_streams_aggregate_and_paused_ticks_are_noops(repo):
    session = TraineeSession(repo)
    session.registry.execute(parse("create ltm virtual other destination 198.51.100.11:80 profiles add { tcp http } pool training_pool source-address-translation { type automap }"), Context())
    configure(repo, "traffic", virtual="training_vip", rate="3")
    configure(repo, "traffic", virtual="other", rate="5")
    for _ in range(3):
        live.tick(repo)
    assert state(repo).clock == 3
    assert data(repo,"virtual","training_vip")["Traffic"]["Packets In"] == "9"
    assert data(repo,"virtual","other")["Traffic"]["Packets In"] == "15"
    assert data(repo,"pool","training_pool")["Traffic"]["Packets In"] == "24"
    configure(repo,"pause")
    before = state(repo).pack()
    live.tick(repo)
    assert state(repo).pack() == before
    configure(repo,"resume")
    live.tick(repo)
    assert data(repo,"pool","training_pool")["Traffic"]["Packets In"] == "32"


def test_cycling_overlay_preserves_baseline_and_administration(repo):
    fault(repo)
    assert data(repo,"pool","training_pool")["members"]["web02:80"]["Status"]["Monitor Status"] == "down"
    live.tick(repo)
    live.tick(repo)
    assert data(repo,"pool","training_pool")["members"]["web02:80"]["Status"]["Monitor Status"] == "up"
    session = TraineeSession(repo)
    session.registry.execute(parse("modify ltm pool training_pool members modify { web02:80 { session user-disabled } }"), Context())
    for _ in range(3):
        live.tick(repo)
    member = data(repo,"pool","training_pool")["members"]["web02:80"]
    assert member["Status"]["Monitor Status"] == "down"
    assert member["Status"]["Session Status"] == "disabled"
    configure(repo,"stop-fault",id="1")
    member = data(repo,"pool","training_pool")["members"]["web02:80"]
    assert member["Status"]["Monitor Status"] == "up"
    assert member["Status"]["Session Status"] == "disabled"
    assert any(e["event"] == "fault-healthy-interval" for e in state(repo).facts["ltm-log"]["appliance"])


def test_node_overlay_inherits_and_stopping_preserves_underlying_failure(repo):
    control.inject(repo,pool="training_pool",member="web02:80",healthy=False)
    configure(repo,"failure",kind="node",node="web01",behavior="down")
    member = data(repo,"pool","training_pool")["members"]["web01:80"]["Status"]
    assert member["Availability"] == "offline"
    assert member["Session Status"] == "disabled(parent)"
    assert data(repo,"virtual","training_vip")["Status"]["Availability"] == "unavailable"
    configure(repo,"delete-fault",id="1")
    assert data(repo,"pool","training_pool")["members"]["web01:80"]["Status"]["Availability"] == "available"
    assert data(repo,"pool","training_pool")["members"]["web02:80"]["Status"]["Monitor Status"] == "down"


def test_checkpoint_replay_legacy_restore_and_stale_targets(repo,tmp_path):
    fault(repo)
    configure(repo,"traffic",virtual="training_vip",rate="2")
    live.tick(repo)
    repo.checkpoint(tmp_path/"checkpoint")
    for _ in range(5):
        live.tick(repo)
    expected = state(repo).pack()
    reopened = open_repository(repo.path)
    reopened.restore_checkpoint(tmp_path/"checkpoint")
    for _ in range(5):
        live.tick(reopened)
    assert state(reopened).pack() == expected
    session = TraineeSession(repo)
    session.registry.execute(parse("delete ltm virtual training_vip"),Context())
    live.tick(repo)
    stream = next(iter(state(repo).facts["instructor-live"]["streams"].values()))
    assert not stream["active"] and stream["error"]
    baseline = prepare_scenario(tmp_path/"legacy",{"version":1,"commands":[]})
    repo.restore_checkpoint(baseline.path)
    live.tick(repo)
    assert state(repo).clock == 1
    assert state(repo).facts["instructor-live"]["streams"] == {}


def test_invalid_forms_are_atomic_and_targets_cannot_overlap(repo):
    fault(repo)
    before = state(repo).pack()
    with pytest.raises(StateError,match="already"):
        fault(repo)
    with pytest.raises(StateError):
        configure(repo,"traffic",virtual="absent",rate="50")
    with pytest.raises(StateError):
        configure(repo,"traffic",virtual="training_vip",rate="-1")
    assert state(repo).pack() == before
    with pytest.raises(StateError,match="Pause"):
        control.step(repo,seconds=2)
    configure(repo,"pause")
    control.step(repo,seconds=2)
    assert state(repo).clock == 2


def test_pair_owner_local_workloads_and_faults(tmp_path):
    doc = json.loads((SCENARIOS/"ha-web.json").read_text())
    repo = prepare_scenario(tmp_path/"pair",doc)
    configure(repo,"traffic",virtual="web_vip",rate="3")
    configure(repo,"traffic",device="peer",virtual="web_vip",rate="5")
    live.tick(repo)
    assert data(repo,"virtual","web_vip")["Traffic"]["Packets In"] == "3"
    assert data(repo,"virtual","web_vip","peer")["Traffic"]["Packets In"] == "0"
    session = TraineeSession(repo)
    session.registry.execute(parse("run sys failover standby"),Context())
    live.tick(repo)
    assert data(repo,"virtual","web_vip")["Traffic"]["Packets In"] == "3"
    assert data(repo,"virtual","web_vip","peer")["Traffic"]["Packets In"] == "5"


def test_bad_counter_input_stops_only_generator_and_clock_keeps_running(repo):
    from simulator.modules.ltm.runtime import COUNTERS
    with repo.edit("appliance") as edit:
        runtime = edit.runtime()
        key = key_for("ltm.pool","training_pool",("Common",))
        traffic = {name:"0" for name in COUNTERS}
        traffic["Bits In"] = "1.2G"
        runtime.facts.setdefault("ltm-observations",{}).setdefault("appliance",{})[key.pack()] = {
            "members":{"web01:80":{"Traffic":traffic}}}
        edit.set_runtime(runtime)
    configure(repo,"traffic",virtual="training_vip",rate="2")
    live.tick(repo)
    runtime = state(repo)
    stream = next(iter(runtime.facts["instructor-live"]["streams"].values()))
    assert not stream["active"]
    assert "raw integer" in stream["error"]
    assert runtime.clock == 1
