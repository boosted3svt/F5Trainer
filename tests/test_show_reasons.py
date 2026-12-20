import json
from pathlib import Path

import pytest

from simulator.cli.parser import parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.shell import output
from simulator.diagnostics.logs import render_ltm
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observations, observe
from simulator.training.scenario import prepare_scenario, load_scenario

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"


def run(repo, text):
    session = TraineeSession(repo)
    result = output(session.registry.execute(parse(text), Context()), session.registry)
    assert not result.error, result.text
    return result.text


def document(failure):
    doc = json.loads((SCENARIOS / "practice-01-wrong-member-port.json").read_text())
    doc["objectives"] = []
    if failure != "port":
        doc["commands"] = [command.replace('web01:8080', 'web01:80') for command in doc["commands"]]
    if failure == "protocol":
        doc["environment"]["servers"][0]["protocol"] = "https"
    changes = {"host": ('Host: app.training.example', 'Host: other.training.example'),
               "uri": ('GET /health HTTP/1.1', 'GET /not-served HTTP/1.1'),
               "recv": ('recv "app-ready"', 'recv "not-served"')}
    if failure in changes:
        old, new = changes[failure]
        doc["commands"] = [command.replace(old, new) for command in doc["commands"]]
    return doc


@pytest.mark.parametrize("failure", ["port", "protocol", "host", "uri", "recv"])
def test_probe_failure_reasons_do_not_reveal_environment_diagnosis(tmp_path, failure):
    repo = prepare_scenario(tmp_path / "world", document(failure))
    pool = key_for("ltm.pool", "web_pool", ("Common",))
    with repo.read("appliance") as view:
        internal = view.runtime().facts["environment-monitors"]["appliance"][pool.pack()]
        diagnosis = next(iter(internal.values()))["reason"]
        assert diagnosis and "marked down by a monitor" not in diagnosis
        observed = observations(view, pool)
        assert observed["Status"]["Reason"] == "The children pool member(s) are down"
        for member in observed["members"].values():
            assert member["Status"]["Reason"] == "Pool member has been marked down by a monitor"
    for text in ["show ltm pool web_pool", "show ltm pool web_pool members", "show ltm virtual web_vip", "show ltm node web01"]:
        result = run(repo, text)
        assert "Simulator:" not in result and diagnosis not in result
        assert "protocol does not match" not in result and "Receive string not found" not in result
    with repo.read("appliance") as view:
        assert view.runtime().facts["environment-monitors"]["appliance"][pool.pack()] == internal


def test_missing_route_has_same_appliance_monitor_symptom_not_answer(tmp_path):
    repo = load_scenario(tmp_path / "world", SCENARIOS / "missing-backend-route.json")
    with repo.read("appliance") as view:
        topology = view.runtime().facts["network-probes"]
    result = run(repo, "show ltm pool training_pool members")
    assert "Reason : Pool member has been marked down by a monitor" in result
    assert "Reason : The children pool member(s) are down" in result
    assert "Simulator:" not in result and "No matching route" not in result
    with repo.read("appliance") as view:
        assert view.runtime().facts["network-probes"] == topology


def test_healthy_disabled_forced_and_parent_statuses_remain_distinct(tmp_path):
    repo = load_scenario(tmp_path / "world", SCENARIOS / "basic-web.json")
    assert "Reason : The pool is available" in run(repo, "show ltm pool training_pool")
    assert "Reason : The virtual server is available" in run(repo, "show ltm virtual training_vip")
    assert "Reason : Pool member is available" in run(repo, "show ltm pool training_pool members")
    run(repo, "modify ltm pool training_pool members modify { web02:80 { session user-disabled } }")
    assert "Reason : Pool member is available, user disabled" in run(repo, "show ltm pool training_pool members")
    run(repo, "modify ltm pool training_pool members modify { web02:80 { state user-down } }")
    assert "Reason : Forced down" in run(repo, "show ltm pool training_pool members")
    run(repo, "modify ltm node web01 session user-disabled state user-down")
    result = run(repo, "show ltm pool training_pool members")
    assert "Session Status : disabled(parent)" in result and "Simulator:" not in result
    assert "Reason : The children pool member(s) are down" in run(repo, "show ltm virtual training_vip")
    assert "Reason : Forced down" in run(repo, "show ltm node web01")


def test_node_and_member_unknown_and_unverified_node_reason(tmp_path):
    repo = load_scenario(tmp_path / "world", SCENARIOS / "basic-web.json")
    assert "Reason : Node address does not have service checking enabled" in run(repo, "show ltm node web01")
    node = key_for("ltm.node", "web01", ("Common",))
    with repo.edit("appliance") as edit:
        observe(edit, node, healthy=True)
    assert "Reason : Node address is available" in run(repo, "show ltm node web01")
    with repo.edit("appliance") as edit:
        observe(edit, node, healthy=False)
    with repo.read("appliance") as view:
        status = observations(view, node)["Status"]
        assert status["Availability"] == "offline" and "Reason" not in status
    empty = prepare_scenario(tmp_path / "unknown", {"version": 1, "commands": [
        "create ltm pool p members add { 192.0.2.1:80 }",
        "create ltm virtual v destination 198.51.100.1:80 profiles add { tcp http } pool p source-address-translation { type automap }",
    ]})
    result = run(empty, "show ltm pool p members")
    assert "Reason : Pool member does not have service checking enabled" in result
    assert "Reason : The pool is available" in result  # Preserve owner-approved unknown-member eligibility.
    run(empty, "modify ltm pool p monitor http")
    assert "Reason : Pool member service checking is enabled, but result is not available yet" in run(empty, "show ltm pool p members")
    # The bounded create CLI requires a pool; legacy/internal records can omit it.
    virtual = key_for("ltm.virtual", "v", ("Common",))
    with empty.edit("appliance") as edit:
        properties = edit.get(virtual)
        properties.pop("pool")
        edit.replace(virtual, properties)
    assert "Reason" not in run(empty, "show ltm virtual v")


def test_legacy_recorded_reason_and_old_log_explanations_do_not_leak(tmp_path):
    repo = load_scenario(tmp_path / "world", SCENARIOS / "basic-web.json")
    node = key_for("ltm.node", "web01", ("Common",))
    secret = "Simulator: the correct backend port is 8443"
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        state.facts.setdefault("ltm-observations", {}).setdefault("appliance", {})[node.pack()] = {"Status": {"Reason": secret}}
        state.facts["ltm-log"]["appliance"].append({
            "sequence": 999, "clock": 0, "event": "status-transition", "kind": "ltm.pool-member",
            "object": "/Common/training_pool", "member": "web01:80", "monitor": "http",
            "previous": {"Monitor Status": "up"}, "current": {"Monitor Status": "down"}, "reason": secret})
        edit.set_runtime(state, changed=[])
    assert secret not in run(repo, "show ltm node web01")
    assert secret not in run(repo, "show sys log ltm")
    with repo.read("appliance") as view:
        assert state.facts["ltm-log"]["appliance"] == view.runtime().facts["ltm-log"]["appliance"]
        assert "monitor status down" in render_ltm(view)
        before = view.runtime().pack(), view.records(), view.revision
        observations(view, node)
        assert (view.runtime().pack(), view.records(), view.revision) == before


def test_sourced_reason_strings_are_recorded_and_internal_diagnoses_are_not_templates():
    evidence = json.loads((SCENARIOS.parent / "fixtures/ltm/reason-evidence-001.json").read_text())
    quotes = {quote for source in evidence["sources"] for quote in source["quotes"]}
    for phrase in ("Pool member is available, user disabled", "Forced down",
                   "Pool member has been marked down by a monitor", "Node address does not have service checking enabled"):
        assert phrase in quotes
    assert evidence["requires_validation"]
