import json
import subprocess
import sys
from io import StringIO
from pathlib import Path

import pytest
from prompt_toolkit.document import Document

from simulator.appliance import open_repository
from simulator.cli.completion import ShellCompleter
from simulator.cli.parser import CommandError, parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.shell import output, replay
from simulator.engine.state import StateError
from simulator.modules.cm import pair
from simulator.training import control
from simulator.training.scenario import load_scenario, prepare_scenario

SCENARIO = Path(__file__).resolve().parents[1] / "scenarios" / "ha-web.json"
A, B = "bigip-a", "bigip-b"
PUSH = "run cm config-sync to-group web-ha"
PULL = "run cm config-sync from-group /Common/web-ha"


@pytest.fixture
def repo(tmp_path):
    return load_scenario(tmp_path / "world", SCENARIO)


def run(repo, peer, *commands):
    session = TraineeSession(repo, peer)
    context = Context()
    responses = []
    for command in commands:
        registry = session.registry
        result = registry.execute(parse(command), context)
        responses.append(output(result, registry).text)
    return "\n".join(responses)


def records(repo, device):
    with repo.read(device) as view:
        return view.records()


def test_push_add_modify_delete_and_real_dependencies(repo):
    run(repo, A, "create ltm pool extra members add { 203.0.113.10:80 }",
        "modify ltm virtual web_vip pool extra", "modify ltm node web01 description changed")
    assert "extra" not in run(repo, B, "list ltm pool")
    assert "Changes Pending" in run(repo, B, "show cm sync-status")
    run(repo, B, PULL)
    assert records(repo, "appliance") == records(repo, "peer")
    assert "pool extra" in run(repo, B, "list ltm virtual web_vip")
    with pytest.raises(CommandError, match="requires"):
        run(repo, B, "delete ltm pool extra")
    run(repo, B, "modify ltm virtual web_vip pool web_pool", "delete ltm pool extra", PUSH)
    assert "extra" not in run(repo, A, "list ltm pool")
    assert "In Sync" in run(repo, A, "show cm sync-status")


def test_independent_changes_protected_and_explicit_full_push(repo):
    run(repo, A, "modify ltm node web01 description alpha")
    run(repo, B, "modify ltm node web01 description beta")
    for dev in (A, B):
        with pytest.raises(CommandError, match="independent changes"):
            run(repo, dev, PUSH)
    with pytest.raises(CommandError, match="unknown sync-failover"):
        run(repo, A, "run cm config-sync to-group other force-full-load-push")
    assert "beta" in run(repo, B, "list ltm node web01")
    run(repo, B, PUSH + " force-full-load-push")
    assert "beta" in run(repo, A, "list ltm node web01")


def test_network_config_archives_faults_and_saves_stay_local(repo):
    run(repo, B, "create net route local_route network 203.0.113.0/24 gw 192.0.2.254",
        "save sys config", "save sys ucs local_backup")
    control.inject(repo, appliance="peer", pool="web_pool", member="web01:80", healthy=False)
    assert "In Sync" in run(repo, A, "show cm sync-status")
    run(repo, A, "modify ltm node web01 description first", PUSH)
    assert "local_route" in run(repo, B, "list net route")
    assert "local_backup" not in run(repo, A, "list sys ucs")
    assert "unavailable" in run(repo, B, "show ltm virtual web_vip")
    assert "unavailable" not in run(repo, A, "show ltm virtual web_vip")
    run(repo, B, "load sys config")
    assert "first" not in run(repo, B, "list ltm node web01")
    assert "first" in run(repo, A, "list ltm node web01")


def test_invalid_destination_graph_rolls_back_whole_sync(repo):
    run(repo, A, "create auth partition App", PUSH)
    run(repo, B, "create net route /App/private network 203.0.113.0/24 gw 192.0.2.254")
    run(repo, A, "delete auth partition App", "modify ltm node web01 description pending")
    before = records(repo, "peer")
    with repo.read("peer") as view:
        baseline = pair.pair(view)["baseline"]
    with pytest.raises(CommandError, match="requires"):
        run(repo, A, PUSH)
    assert records(repo, "peer") == before
    with repo.read("peer") as view:
        assert pair.pair(view)["baseline"] == baseline
    assert "Changes Pending" in run(repo, A, "show cm sync-status")
    run(repo, B, "delete net route /App/private")
    run(repo, A, PUSH)
    assert "pending" in run(repo, B, "list ltm node web01")


@pytest.mark.parametrize("field", ["trusted", "connected"])
def test_faults_block_sync_and_takeover_until_recovered(repo, field):
    pair.set_condition(repo, field, False)
    run(repo, A, "modify ltm node web01 description pending")
    assert "Disconnected" in run(repo, B, "show cm sync-status")
    for command in (PUSH, PUSH + " force-full-load-push", "run sys failover standby"):
        with pytest.raises(CommandError, match="simulated"):
            run(repo, A, command)
    assert "pending" not in run(repo, B, "list ltm node web01")
    assert "active" in run(repo, A, "show sys failover")
    pair.set_condition(repo, field, True)
    run(repo, A, PUSH)
    assert "pending" in run(repo, B, "list ltm node web01")


def test_failover_preserves_divergence_runtime_checkpoint_and_reopen(repo, tmp_path):
    control.step(repo, seconds=1, requests=3, pool="web_pool")
    run(repo, A, "modify ltm node web01 description pending")
    snap = tmp_path / "before"
    repo.checkpoint(snap)
    run(repo, A, "run sys failover standby")
    repo = open_repository(repo.path)
    assert "active" in run(repo, B, "show sys failover")
    assert "bigip-b" in run(repo, A, "show cm traffic-group")
    assert "Changes Pending" in run(repo, B, "show cm sync-status")
    with pytest.raises(StateError, match="owner"):
        control.step(repo, seconds=1, requests=3, pool="web_pool")
    control.step(repo, appliance="peer", seconds=1, requests=7, pool="web_pool")
    with repo.read("peer") as view:
        counters = view.runtime().facts["ltm-counters"]
        for dev, count in (("appliance", 3), ("peer", 7)):
            assert next(iter(counters[dev].values()))["web01:80"]["Total Requests"] == count
    repo.restore_checkpoint(snap)
    assert "active" in run(repo, A, "show sys failover")
    assert "pending" not in run(repo, B, "list ltm node web01")
    with repo.read("peer") as view:
        assert view.runtime().clock == 1


def test_peer_events_share_one_clock_at_original_deadlines(repo):
    for dev, at in (("appliance", 2), ("peer", 5)):
        control.inject(repo, appliance=dev, pool="web_pool", member="web01:80", healthy=False, at=at)
    control.step(repo, seconds=10)
    for dev, at in (("appliance", 2), ("peer", 5)):
        rev = control.report(repo, "review", appliance=dev)
        assert rev["grade"]["simulation_time"] == 10
        assert any(e["event"] == "health" and e["clock"] == at for e in rev["events"])


def test_completion_switch_history_and_scope(repo):
    session = TraineeSession(repo)
    context = Context()
    def choices(prefix):
        return {c.text for c in ShellCompleter(session.registry, context).get_completions(Document(prefix), None)}
    for route in session.registry.operations:
        if "cm" in route or "failover" in route or route[0] == "simulator":
            for index, component in enumerate(route):
                prefix = " ".join(route[:index]) + (" " if index else "")
                assert component in choices(prefix)
    assert choices("run cm config-sync to-group /Com") == {"/Common/web-ha"}
    for line in ("list cm device-group ", "run cm config-sync to-group web", "run cm config-sync from-group "):
        assert choices(line) == {"web-ha"}
    assert choices("show cm traffic-group traffic") == {"traffic-group-1"}
    assert choices("simulator peer bigip-") == {A, B}
    assert choices(PUSH + " ") == {"force-full-load-push"}
    out, err = StringIO(), StringIO()
    assert replay(["create ltm node isolated address 203.0.113.5", "cd ltm", "simulator peer bigip-b",
                   "pwd", "list ltm node", "show sys failover"], session.registry, out, err, peers=session) == 0
    assert "isolated" not in out.getvalue() and "standby" in out.getvalue()
    assert "isolated" not in choices("list ltm node ")
    assert session.hostname == B
    assert control.report(repo, "review", "peer")["history"][-1]["command"] == "show sys failover"
    assert control.report(repo, "review")["history"][-1]["command"] == "simulator peer bigip-b"


def test_deleted_member_does_not_resurrect_local_health_after_resync(repo):
    run(repo, A, "modify ltm pool web_pool members delete { web01:80 }", PUSH)
    run(repo, A, "modify ltm pool web_pool members add { web01:80 }", PUSH)
    assert "unchecked" in run(repo, B, "show ltm pool web_pool members")


def test_scenario_can_start_on_divergent_peer_with_local_health(tmp_path):
    doc = json.loads(SCENARIO.read_text())
    doc["ha"].update(start_peer=B, trusted=False, peer_setup={B: {
        "commands": ["modify ltm node web01 description local"],
        "health": [{"pool": "web_pool", "member": "web01:80", "healthy": False}]}})
    repo = prepare_scenario(tmp_path / "world", doc)
    assert TraineeSession(repo).hostname == B
    assert "local" in run(repo, B, "list ltm node web01")
    assert "local" not in run(repo, A, "list ltm node web01")
    assert "unavailable" in run(repo, B, "show ltm virtual web_vip")
    assert "Disconnected" in run(repo, A, "show cm sync-status")
    pair.set_condition(repo, "trusted", True)
    assert "Changes Pending" in run(repo, A, "show cm sync-status")


@pytest.mark.parametrize("change", [{"devices": [A, A]}, {"owner": "other"}, {"trusted": "true"},
                                     {"peer_setup": {"other": {}}}, {"peer_setup": {B: {"health": 3}}}])
def test_invalid_pair_never_published(tmp_path, change):
    doc = json.loads(SCENARIO.read_text())
    doc["ha"].update(change)
    with pytest.raises(StateError):
        prepare_scenario(tmp_path / "world", doc)
    assert not (tmp_path / "world").exists()


def test_real_cli_entry_and_legacy_isolation(tmp_path):
    db = tmp_path / "world"
    def cli(module, *args, stdin="", ok=True):
        result = subprocess.run([sys.executable, "-m", module, "--database", str(db), *args],
                                input=stdin, text=True, capture_output=True)
        assert (result.returncode == 0) == ok, result.stderr
        return result.stdout + result.stderr
    cli("simulator.training", "prepare", "--scenario", str(SCENARIO))
    cli("simulator.training", "ha-link", "down")
    assert "Disconnected" in cli("simulator", "--peer", B, stdin="show cm sync-status\n")
    cli("simulator.training", "ha-link", "up")
    assert "Simulator viewpoint" in cli("simulator", stdin="simulator peer bigip-b\nshow sys failover\n")
    assert "unknown scenario peer" in cli("simulator", "--peer", "unknown", ok=False)
    db = tmp_path / "legacy"
    cli("simulator.training", "prepare")
    assert "unsupported command" in cli("simulator", stdin="run sys failover standby\n", ok=False)
