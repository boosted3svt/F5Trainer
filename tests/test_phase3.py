import json
import subprocess
import sys
from io import StringIO
from pathlib import Path

import pytest

from simulator.cli.shell import build_registry, replay
from simulator.modules.ltm.commands import register, open_repository
from simulator.modules.ltm.views import register as views
from simulator.diagnostics.commands import register as diagnostics
from simulator.training.scenario import load_scenario, prepare_scenario
from simulator.training.tracking import install
from simulator.training.control import step, inject, report
from simulator.engine.state import ObjectKey

EXAMPLE = Path(__file__).parents[1] / "scenarios/failed-web-member.json"
POOL = ObjectKey(("Common",), "ltm.pool", "training_pool")


@pytest.fixture
def repo(tmp_path):
    return load_scenario(tmp_path / "world", EXAMPLE)


def cli(repo, *commands):
    registry = build_registry()
    register(registry, repo)
    views(registry, repo)
    diagnostics(registry, repo)
    install(registry, repo)
    out, err = StringIO(), StringIO()
    code = replay(commands, registry, out, err)
    return code, out.getvalue(), err.getvalue()


@pytest.mark.parametrize("mitigation", [
    "modify ltm pool training_pool members modify { web02:80 { session user-disabled } }",
    "modify ltm pool training_pool members modify { web02:80 { state user-down session user-disabled } }",
    "modify ltm node web02 session user-disabled",
    "modify ltm pool training_pool members delete { web02:80 }",
])
def test_grade_accepts_equivalent_solutions_and_records_changes(repo, mitigation):
    assert not report(repo, "grade")["passed"]
    assert cli(repo, "show ltm pool training_pool members", mitigation)[0] == 0
    result = report(repo, "review")
    assert result["grade"]["passed"]
    assert len(result["history"]) == 2
    assert result["history"][1]["changes"]
    assert result["faults"][0]["member"] == "web02:80"
    assert "understanding" in result["grade"]["observation_note"]


def test_observation_requires_actual_member_exposure(repo):
    cli(repo, "show ltm pool training_pool")
    grade = report(repo, "grade")
    assert not grade["objectives"][0]["passed"]
    cli(repo, "show ltm pool training_pool members")
    assert report(repo, "grade")["objectives"][0]["passed"]


def test_failed_commands_do_not_satisfy_objective_or_mutate_config(repo):
    with repo.read("appliance") as view:
        before = view.records()
    assert cli(repo, "show ltm pool absent members",
               "modify ltm pool training_pool members modify { missing:80 { session user-disabled } }")[0] == 1
    with repo.read("appliance") as view:
        assert view.records() == before
    review = report(repo, "review")
    assert not review["grade"]["passed"]
    assert all(not entry["success"] for entry in review["history"])


def test_instructor_faults_scheduling_recovery_and_status(repo):
    inject(repo, pool="training_pool", member="web02:80", healthy=True)
    inject(repo, pool="training_pool", member="web01:80", healthy=False, at=5)
    step(repo, seconds=10, requests=20, pool="training_pool")
    state = report(repo, "status")
    assert state["simulation_time"] == 10 and state["pending"] == []
    review = report(repo, "review")
    events = [entry for entry in review["events"] if entry["event"] == "health" and entry["member"] == "web01:80"]
    assert events[-1]["clock"] == 5
    assert cli(repo, "show ltm pool training_pool members")[0] == 0


def test_checkpoint_reset_replays_logs_rng_history_and_grade(repo, tmp_path):
    baseline = tmp_path / "baseline"
    repo.checkpoint(baseline)
    def exercise():
        step(repo, seconds=5, requests=6, pool="training_pool")
        cli(repo, "show ltm pool training_pool members",
            "modify ltm node web02 session user-disabled")
        with repo.read("appliance") as view:
            return view.records(), view.runtime().pack(), report(repo, "grade")
    first = exercise()
    repo.restore_checkpoint(baseline)
    assert exercise() == first


def test_synthetic_diagnostics_are_state_based_and_hide_rubric(repo, monkeypatch):
    import socket
    import os
    def forbidden(*args, **kwargs):
        raise AssertionError("host operation")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(os, "system", forbidden)
    code, out, err = cli(repo, "run util curl http://198.51.100.10/health",
                         "run util ping 192.0.2.10", "show sys log ltm")
    assert code == 0, err
    assert "Simulator synthetic curl" in out and "Simulator synthetic event log" in out
    assert "mitigate-member" not in out and "any_of" not in out
    assert cli(repo, "run util bash -c id", "show sys log /etc/passwd")[0] == 1


@pytest.mark.parametrize("objective", [
    {"id":"x","type":"python","target":{"kind":"ltm.pool","name":"training_pool"}},
    {"id":"x","type":"state_assertion","target":{"kind":"ltm.pool","name":"training_pool"},"any_of":[{"code":"exec"}]},
    {"id":"x","type":"observation","target":{"kind":"ltm.pool","name":"training_pool","member":"missing"}},
])
def test_invalid_rubric_never_publishes_database(tmp_path, objective):
    data = json.loads(EXAMPLE.read_text())
    data["objectives"] = [objective]
    path = tmp_path / "never-created"
    with pytest.raises(ValueError):
        prepare_scenario(path, data)
    assert not path.exists()


def test_real_cli_instructor_and_trainee_review(tmp_path):
    path = tmp_path / "cli"
    instructor = [sys.executable, "-m", "simulator.training", "--database", str(path)]
    def control(*args):
        result = subprocess.run(instructor + list(args), text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
        return result.stdout
    control("prepare", "--scenario", str(EXAMPLE))
    control("advance", "--seconds", "5", "--requests", "3", "--pool", "training_pool")
    trainee = subprocess.run([sys.executable, "-m", "simulator", "--database", str(path)],
        input="show ltm pool training_pool members\nmodify ltm node web02 session user-disabled\nquit\n",
        text=True, capture_output=True)
    assert trainee.returncode == 0, trainee.stderr
    assert json.loads(control("grade"))["passed"]
    assert json.loads(control("review"))["history"]
    control("recover", "--pool", "training_pool", "--member", "web02:80")
    assert json.loads(control("status"))["simulation_time"] == 5


def test_same_time_events_preserve_input_order_and_past_schedule_rejected(repo):
    inject(repo, pool="training_pool", member="web02:80", healthy=True, at=3)
    inject(repo, pool="training_pool", member="web02:80", healthy=False, at=3)
    step(repo, seconds=3)
    review = report(repo, "review")
    at_three = [entry for entry in review["events"] if entry["clock"] == 3 and entry["event"] == "health"]
    assert [entry["healthy"] for entry in at_three] == [True, False]
    with pytest.raises(ValueError):
        inject(repo, pool="training_pool", member="web02:80", healthy=True, at=2)


def test_trace_failure_rolls_back_command_and_audit(repo, monkeypatch):
    registry = build_registry()
    register(registry, repo)
    install(registry, repo)
    from simulator.cli.registry import Context
    from simulator.cli.parser import parse
    with repo.read("appliance") as view:
        before = view.records(), view.runtime().pack(), view.revision
    def failed(*args):
        raise RuntimeError("audit storage unavailable")
    registry.command_finish = failed
    with pytest.raises(RuntimeError):
        registry.execute(parse("modify ltm node web02 session user-disabled"), Context())
    with repo.read("appliance") as view:
        assert (view.records(), view.runtime().pack(), view.revision) == before


def test_syntax_failures_are_recorded_but_not_observed(repo):
    assert cli(repo, "}", "show ltm pool training_pool members {")[0] == 1
    history = report(repo, "review")["history"]
    assert len(history) == 2
    assert not any(entry["success"] or entry["observed"] for entry in history)


def test_separate_training_databases_and_unknown_targets_do_not_probe(repo, tmp_path):
    peer = load_scenario(tmp_path / "peer", EXAMPLE)
    cli(repo, "show ltm pool training_pool members")
    assert len(report(repo, "review")["history"]) == 1
    assert report(peer, "review")["history"] == []
    code, out, err = cli(repo, "run util curl https://external.example.invalid/health")
    assert code == 0 and '"matches": []' in out and not err


def test_configuration_objectives_compare_structured_values(tmp_path):
    document = json.loads(EXAMPLE.read_text())
    document["objectives"] = [{
        "id": "correct-profile-set", "type": "state_assertion",
        "target": {"kind": "ltm.virtual", "name": "training_vip"},
        "any_of": [{"profiles": ["tcp", "http"], "source-address-translation": {"type": "automap"}}]
    }]
    repo = prepare_scenario(tmp_path / "structured", document)
    assert report(repo, "grade")["passed"]


def test_instructor_probe_and_status_negative_paths(tmp_path):
    path = tmp_path / "missing"
    command = [sys.executable, "-m", "simulator.training", "--database", str(path)]
    result = subprocess.run(command + ["advance", "--seconds", "1"], text=True, capture_output=True)
    assert result.returncode == 1 and not path.exists()
    result = subprocess.run(command + ["prepare", "--scenario", str(EXAMPLE)], text=True, capture_output=True)
    assert result.returncode == 0
    repo = open_repository(path)
    assert cli(repo,
        'create ltm monitor https health defaults-from https interval 5 timeout 16 send GET recv OK',
        "modify ltm pool training_pool monitor health")[0] == 0
    result = subprocess.run(command + ["probe", "--pool", "training_pool", "--member", "web01:80", "--response", "OK"], text=True, capture_output=True)
    assert result.returncode == 0, result.stderr
    result = subprocess.run(command + ["advance", "--seconds", "-1"], text=True, capture_output=True)
    assert result.returncode == 1


def test_missing_state_field_does_not_pass_null_assertion(tmp_path):
    data = json.loads(EXAMPLE.read_text())
    data["objectives"] = [{
        "id": "missing-is-not-null", "type": "state_assertion",
        "target": {"kind": "ltm.node", "name": "web01"}, "any_of": [{"monitor": None}]
    }]
    repo = prepare_scenario(tmp_path / "null", data)
    assert not report(repo, "grade")["passed"]


def test_reported_flat_member_form_has_actionable_error_and_nested_form_works(repo):
    with repo.read("appliance") as view:
        before = view.records()
    code, out, err = cli(repo, "modify ltm pool training_pool members modify { web02:80 session user-disabled state user-down }")
    assert code == 1 and "nested blocks" in err
    assert "MEMBER:PORT {" in err
    with repo.read("appliance") as view:
        assert view.records() == before
    code, out, err = cli(repo, "modify ltm pool training_pool members modify { web02:80 { session user-disabled state user-down } }",
                        "show ltm pool training_pool members")
    assert code == 0, err
    member = out.split("Ltm::Pool Member: web02:80")[1]
    assert "Availability : offline" in member and "State : forced-offline" in member
