import json
from pathlib import Path

import pytest

from simulator.appliance import open_repository
from simulator.cli.parser import parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.engine.state import StateError
from simulator.training import completion, control, live
from simulator.training.scenario import load_scenario, prepare_scenario

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"


def runtime(repo):
    with repo.read("appliance") as view:
        return view.runtime()


def command(session, text):
    session.registry.execute(parse(text), Context())


def test_final_observation_latches_time_and_freezes_traffic_faults_and_events(tmp_path):
    repo = load_scenario(tmp_path / "world", SCENARIOS / "failed-web-member.json")
    live.configure(repo, "appliance", {"action": "traffic", "virtual": "training_vip", "rate": "3"})
    live.configure(repo, "appliance", {"action": "failure", "kind": "member", "pool": "training_pool",
                                      "member": "web01:80", "behavior": "flap", "down": "1", "up": "2"})
    control.inject(repo, pool="training_pool", member="web01:80", healthy=False, at=30)
    live.tick(repo)
    live.tick(repo)
    session = TraineeSession(repo)
    command(session, "modify ltm node web02 session user-disabled")
    assert not runtime(repo).facts.get("exercise-completion")
    command(session, "show ltm pool training_pool members")
    state = runtime(repo)
    marker = state.facts["exercise-completion"]
    assert marker["clock"] == state.clock == 2
    assert marker["devices"]["appliance"]["objectives"] == 2
    assert state.facts["instructor-live"]["paused"]
    assert control.report(repo, "grade")["completion"] == marker
    before = state.pack()
    for _ in range(10):
        live.tick(repo)
        assert completion.check(repo)
    assert runtime(repo).pack() == before
    events = control.report(repo, "review")["events"]
    assert sum(event["event"] == "exercise-completed" for event in events) == 1
    with pytest.raises(StateError, match="completed"):
        live.configure(repo, "appliance", {"action": "resume"})
    with pytest.raises(StateError, match="completed"):
        control.step(repo, seconds=50)
    assert runtime(repo).pack() == before


def timed_document():
    doc = json.loads((SCENARIOS / "failed-web-member.json").read_text())
    doc["objectives"] = [{"id": "healthy", "type": "state_assertion",
                          "target": {"kind": "ltm.pool", "name": "training_pool", "member": "web02:80"},
                          "any_of": [{"availability": "available"}]}]
    doc["events"] = [{"at": 3, "pool": "training_pool", "member": "web02:80", "healthy": True},
                     {"at": 4, "pool": "training_pool", "member": "web02:80", "healthy": False}]
    return doc


@pytest.mark.parametrize("manual", [False, True])
def test_monitor_event_completion_stops_before_later_event(tmp_path, manual):
    repo = prepare_scenario(tmp_path / "world", timed_document())
    if manual:
        control.step(repo, seconds=100)
    else:
        for _ in range(10):
            live.tick(repo)
    state = runtime(repo)
    assert state.clock == state.facts["exercise-completion"]["clock"] == 3
    assert state.pending[0]["at"] == 4
    assert control.report(repo, "grade")["passed"]


@pytest.mark.parametrize("version", [1, 2])
def test_ungraded_scenarios_do_not_auto_complete(tmp_path, version):
    doc = {"version": version, "commands": []}
    if version == 2:
        doc.update(id="ungraded", objectives=[])
    repo = prepare_scenario(tmp_path / "world", doc)
    live.tick(repo)
    live.tick(repo)
    assert runtime(repo).clock == 2
    assert not runtime(repo).facts.get("exercise-completion")


def test_completion_survives_reopen_and_checkpoint_and_baseline_rearms(tmp_path):
    repo = prepare_scenario(tmp_path / "world", timed_document())
    repo.checkpoint(tmp_path / "baseline")
    control.step(repo, seconds=3)
    repo.checkpoint(tmp_path / "finished")
    repo = open_repository(repo.path)
    live.initialize(repo)
    marker = runtime(repo).facts["exercise-completion"]
    session = TraineeSession(repo)
    command(session, "modify ltm pool training_pool members modify { web02:80 { session user-disabled state user-down } }")
    assert not control.report(repo, "grade")["passed"]
    assert runtime(repo).facts["exercise-completion"] == marker
    live.tick(repo)
    assert runtime(repo).clock == 3
    repo.restore_checkpoint(tmp_path / "baseline")
    live.initialize(repo)
    assert not runtime(repo).facts.get("exercise-completion")
    live.tick(repo)
    assert runtime(repo).clock == 1
    repo.restore_checkpoint(tmp_path / "finished")
    live.initialize(repo)
    live.tick(repo)
    assert runtime(repo).facts["exercise-completion"] == marker
    assert runtime(repo).clock == 3


def test_paired_attempt_waits_for_both_device_rubrics(tmp_path):
    doc = json.loads((SCENARIOS / "ha-web.json").read_text())
    doc["objectives"] = [{"id": "fix", "type": "state_assertion",
                          "target": {"kind": "ltm.node", "name": "web01"},
                          "any_of": [{"description": "repaired"}]}]
    repo = prepare_scenario(tmp_path / "world", doc)
    command(TraineeSession(repo, "bigip-a"), "modify ltm node web01 description repaired")
    assert not runtime(repo).facts.get("exercise-completion")
    command(TraineeSession(repo, "bigip-b"), "modify ltm node web01 description repaired")
    assert set(runtime(repo).facts["exercise-completion"]["devices"]) == {"appliance", "peer"}
    assert runtime(repo).facts["instructor-live"]["paused"]
