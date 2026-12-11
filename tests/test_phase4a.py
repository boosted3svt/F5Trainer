"""Phase 4A: topology troubleshooting and actual configuration recovery."""
from copy import deepcopy
from io import StringIO
from pathlib import Path
import json

import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.completion import CompleteEvent

from simulator.appliance import open_repository
from simulator.cli.shell import build_registry, replay
from simulator.cli.registry import Context
from simulator.cli.completion import ShellCompleter
from simulator.modules.ltm.commands import register
from simulator.modules.ltm.views import register as views
from simulator.diagnostics.commands import register as diagnostics
from simulator.modules.ltm.runtime import observations, observe, advance
from simulator.modules.ltm.objects import key_for
from simulator.modules.net.runtime import reachability, sample
from simulator.training.scenario import load_scenario, prepare_scenario
from simulator.training.tracking import install
from simulator.training.control import report
from simulator.engine.state import StateError, Property, ObjectKey

SOURCE = Path(__file__).parents[1] / "scenarios/missing-backend-route.json"
POOL = key_for("ltm.pool", "training_pool", ("Common",))
VIP = key_for("ltm.virtual", "training_vip", ("Common",))
ROUTE = "create net route app_route network 203.0.113.0/24 gw 192.0.2.254"


def registry(repo, tracked=False):
    result = build_registry()
    views(result, repo)
    register(result, repo)
    diagnostics(result, repo)
    if tracked:
        install(result, repo)
    return result


def cli(repo, *commands, tracked=False, success=True):
    out, err = StringIO(), StringIO()
    code = replay(commands, registry(repo, tracked), out, err)
    assert (code == 0) == success, err.getvalue()
    return out.getvalue() if success else err.getvalue()


@pytest.fixture
def repo(tmp_path):
    return load_scenario(tmp_path / "world", SOURCE)


def availability(repo):
    with repo.read("appliance") as view:
        return observations(view, VIP)["Status"]["Availability"]


def test_missing_route_workflow_and_independent_fault(repo):
    assert availability(repo) == "unavailable"
    text = cli(repo, "show ltm pool training_pool members", "show net route", "run util ping 203.0.113.10", tracked=True)
    assert "no connected or static route" in text
    assert '"type": "connected"' in text
    assert not report(repo, "grade")["passed"]
    cli(repo, ROUTE)
    assert availability(repo) == "unavailable"  # Reads do not run synthetic probes.
    assert '"reachable": true' in cli(repo, "run util ping 203.0.113.10")
    with repo.edit("appliance") as edit:
        advance(edit, seconds=1)
    assert availability(repo) == "available"
    assert report(repo, "grade")["passed"]
    with repo.edit("appliance") as edit:
        observe(edit, POOL, member="app01:80", healthy=False)
        sample(edit)
    assert availability(repo) == "unavailable"  # A route does not cure an application fault.
    cli(repo, "delete net route app_route")
    with repo.edit("appliance") as edit:
        sample(edit)
        observe(edit, POOL, member="app01:80", healthy=True)
    assert availability(repo) == "unavailable"  # Nor does app recovery cure a missing route.


def test_interface_admin_link_and_parent_config_separation(repo):
    cli(repo, ROUTE)
    with repo.edit("appliance") as edit:
        sample(edit)
    before = cli(repo, "list ltm pool training_pool")
    cli(repo, "modify net interface 1.1 disabled")
    assert '"enabled": false' in cli(repo, "show net interface 1.1")
    with repo.edit("appliance") as edit:
        advance(edit, seconds=1)
    assert availability(repo) == "unavailable"
    assert cli(repo, "list ltm pool training_pool") == before
    cli(repo, "modify net interface 1.1 enabled")
    with repo.edit("appliance") as edit:
        sample(edit)
    assert availability(repo) == "available"
    for link, expected in (("down", "unavailable"), ("unknown", "available"), ("up", "available")):
        with repo.edit("appliance") as edit:
            state = edit.runtime()
            state.facts["network"]["appliance"]["links"]["1.1"] = link
            edit.set_runtime(state)
            sample(edit)
        assert availability(repo) == expected


def test_network_reference_deletion_and_invalid_edits_rollback(repo):
    for command in ("delete net vlan backend", "create net self bad address 10.0.0.1/24 vlan missing",
                    "create net vlan bad tag 5000 interfaces add { 1.1 { tagged } }",
                    "create net vlan bad tag 10 interfaces add { 1.2 { tagged } }",
                    "create net vlan bad tag 10 interfaces add { 1.1 { untagged } }",
                    "modify net vlan backend interfaces add { 1.1 { tagged } }",
                    "modify net interface 1.1 enabled disabled",
                    "create net interface 1.2 enabled"):
        with repo.read("appliance") as view:
            before, runtime = view.records(), view.runtime().pack()
        cli(repo, command, success=False)
        with repo.read("appliance") as view:
            assert view.records() == before
            assert view.runtime().pack() == runtime
    cli(repo, "delete net self backend_self", "delete net vlan backend")


def test_longest_prefix_direct_gateway_and_ambiguous_paths(repo):
    cli(repo, "create net route default_route network default gw 192.0.2.254", ROUTE,
        "create net route broken_host network 203.0.113.10/32 gw 10.10.10.1")
    with repo.read("appliance") as view:
        data = reachability(view, "203.0.113.10")
        assert data["reachable"] is False and "not directly connected" in data["reason"]
        assert reachability(view, "203.0.113.11")["reachable"] is True
        assert reachability(view, "192.0.2.100")["reachable"] is True
    cli(repo, "delete net route broken_host", "create net route duplicate network 203.0.113.0/24 gw 192.0.2.253")
    with repo.read("appliance") as view:
        assert reachability(view, "203.0.113.10")["reachable"] is None
        assert reachability(view, "host.example")["reachable"] is None


def test_network_namespace_isolation_and_lifetimes(repo):
    cli(repo, "create auth partition Other", "cd /Other",
        "create net vlan isolated tag 21 interfaces add { 1.1 { tagged } }",
        "create net self isolated_self address 10.10.10.1/24 vlan isolated",
        "create net route isolated_route network 203.0.113.0/24 gw 10.10.10.254")
    with repo.read("appliance") as view:
        assert reachability(view, "203.0.113.10", ("Other",))["reachable"] is True
        assert reachability(view, "203.0.113.10", ("Common",))["reachable"] is False
    cli(repo, "delete auth partition Other", success=False)


def test_topology_and_archive_completion(repo):
    cli(repo, "save sys ucs exercise")
    completer = ShellCompleter(registry(repo), Context())
    def choices(text):
        return [c.text for c in completer.get_completions(Document(text), CompleteEvent())]
    assert choices("list net ") == ["interface", "route", "self", "vlan"]
    assert choices("list net vlan ba") == ["backend"]
    assert "interfaces" in choices("modify net vlan backend ")
    assert "tagged" in choices("modify net vlan backend interfaces add { 1.1 { t")
    assert choices("load sys ucs ex") == ["exercise.ucs"]


def test_configuration_archive_restores_deleted_and_modified_objects(repo):
    cli(repo, ROUTE, "create ltm profile tcp custom defaults-from tcp idle-timeout 45", "save sys ucs working")
    with repo.read("appliance") as view:
        before = view.records()
    cli(repo, "delete ltm virtual training_vip", "delete ltm pool training_pool", "delete ltm node app01",
        "delete net route app_route", "modify ltm profile tcp custom idle-timeout 99",
        "modify net interface 1.1 disabled", "create ltm node unwanted address 10.0.0.2")
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        state.clock += 21
        state.facts["instructor-test"] = {"hidden-fault": True}
        edit.set_runtime(state)
    with repo.read("appliance") as view:
        runtime = view.runtime()
    text = cli(open_repository(repo.path), "load sys ucs working")
    assert "Simulator" in text
    with repo.read("appliance") as view:
        assert view.records() == before
        restored = view.runtime()
        assert restored.clock == runtime.clock
        assert restored.generator.getstate() == runtime.generator.getstate()
        assert restored.pending == runtime.pending
        assert restored.facts["training"] == runtime.facts["training"]
        assert restored.facts["instructor-test"] == {"hidden-fault": True}
        assert restored.facts["ltm-health"] == runtime.facts["ltm-health"]
    # Restored dependency index rejects deletion; restored save survives load sys config.
    cli(repo, "delete ltm pool training_pool", success=False)
    cli(repo, "load sys config")
    with repo.read("appliance") as view:
        assert view.records() == before


@pytest.mark.parametrize("command", ["load sys ucs absent", "delete sys ucs absent", "save sys ucs ../escape",
                                     "save sys ucs /tmp/escape", "save sys ucs exercise no-private-key"])
def test_archive_errors_leave_state_unchanged(repo, command):
    with repo.read("appliance") as view:
        before, runtime = view.records(), view.runtime().pack()
    cli(repo, command, success=False)
    with repo.read("appliance") as view:
        assert view.records() == before
        assert view.runtime().pack() == runtime


def test_archive_no_overwrite_delete_and_invalid_restore_atomicity(repo):
    cli(repo, "save sys ucs first")
    cli(repo, "save sys ucs first", success=False)
    assert "first.ucs" in cli(repo, "list sys ucs")
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        rows = state.facts["configuration-archives"]["appliance"]["first.ucs"]["records"]
        rows[:] = [row for row in rows if ObjectKey.unpack(row[0]).kind != "net.vlan"]
        edit.set_runtime(state)
    cli(repo, "load sys ucs first", success=False)
    assert "backend" in cli(repo, "list net vlan backend")
    cli(repo, "delete sys ucs first")
    assert "first.ucs" not in cli(repo, "list sys ucs")


def test_checkpoint_restores_topology_archives_and_probe_sampling(repo, tmp_path):
    cli(repo, "save sys ucs initial")
    snapshot = tmp_path / "checkpoint"
    repo.checkpoint(snapshot)
    cli(repo, ROUTE, "delete sys ucs initial")
    with repo.edit("appliance") as edit:
        advance(edit, seconds=20)
    assert availability(repo) == "available"
    repo.restore_checkpoint(snapshot)
    assert availability(repo) == "unavailable"
    assert "initial.ucs" in cli(repo, "list sys ucs")


def test_legacy_scenarios_do_not_enforce_topology(tmp_path):
    repo = load_scenario(tmp_path / "legacy", SOURCE.with_name("basic-web.json"))
    assert availability(repo) == "available"
    with repo.edit("appliance") as edit:
        sample(edit)
        advance(edit, seconds=1)
    assert availability(repo) == "available"


def test_network_scenario_validation_does_not_publish_bad_database(tmp_path):
    document = json.loads(SOURCE.read_text())
    document["network"]["interfaces"]["1.1"]["link"] = "invented"
    path = tmp_path / "invalid"
    with pytest.raises(StateError):
        prepare_scenario(path, document)
    assert not path.exists()


def test_no_host_execution_and_read_only_topology_views(repo, monkeypatch):
    import socket
    import subprocess
    def forbidden(*args, **kwargs):
        raise AssertionError("host execution/network is forbidden")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    cli(repo, ROUTE, "save sys ucs safe", "load sys ucs safe")
    with repo.edit("appliance") as edit:
        advance(edit, seconds=1, requests=5, pool=POOL)
    with repo.read("appliance") as view:
        before = view.runtime().pack()
    cli(repo, "list net vlan", "list net self", "show net route", "show net interface",
        "show ltm virtual training_vip", "run util ping 203.0.113.10", "list sys ucs")
    with repo.read("appliance") as view:
        assert view.runtime().pack() == before


def test_prior_ltm_database_and_read_only_checkpoint_upgrade(tmp_path):
    from simulator.engine.repository import Repository
    from simulator.modules.ltm.commands import SCHEMA as LEGACY
    path, snapshot = tmp_path / "old-world", tmp_path / "old-checkpoint"
    old = Repository(path, dependencies=LEGACY)
    node = ObjectKey(("Common",), "ltm.node", "legacy")
    with old.edit("appliance") as edit:
        edit.create(node, {"address": Property("192.0.2.10")})
    old.checkpoint(snapshot)
    original = snapshot.read_bytes()
    current = open_repository(path)
    cli(current, "modify ltm node legacy description changed")
    current.restore_checkpoint(snapshot)
    with current.read("appliance") as view:
        assert view.get(node) == {"address": Property("192.0.2.10")}
    assert snapshot.read_bytes() == original


def test_archive_restore_preserves_other_appliance(repo):
    peer = ObjectKey(("Common",), "ltm.node", "peer")
    with repo.edit("peer-appliance") as edit:
        edit.create(peer, {"address": Property("192.0.2.40")})
    cli(repo, "save sys ucs local")
    with repo.edit("peer-appliance") as edit:
        edit.replace(peer, {"address": Property("192.0.2.41")})
    cli(repo, "load sys ucs local")
    with repo.read("peer-appliance") as view:
        assert view.get(peer)["address"].value == "192.0.2.41"


def test_https_probe_cannot_override_unreachable_path(repo):
    from simulator.modules.ltm.runtime import probe
    cli(repo, 'create ltm monitor https check defaults-from https interval 5 timeout 16 send "GET /" recv "200 OK"',
        "modify ltm pool training_pool monitor check")
    with repo.edit("appliance") as edit:
        probe(edit, POOL, "app01:80", "200 OK")
    assert availability(repo) == "unavailable"
    cli(repo, ROUTE)
    with repo.edit("appliance") as edit:
        probe(edit, POOL, "app01:80", "200 OK")
    assert availability(repo) == "available"


def test_vlan_collection_edits_and_route_immutability(repo):
    cli(repo, ROUTE, "modify net vlan backend interfaces delete { 1.1 { } }")
    with repo.edit("appliance") as edit:
        sample(edit)
    assert availability(repo) == "unavailable"
    cli(repo, "modify net vlan backend interfaces replace-all-with { 1.1 { tagged } }")
    with repo.edit("appliance") as edit:
        sample(edit)
    assert availability(repo) == "available"
    cli(repo, "modify net route app_route network 203.0.114.0/24", success=False)
    cli(repo, "modify net route app_route gw 192.0.2.253")
    with repo.read("appliance") as view:
        assert reachability(view, "203.0.113.10")["gateway"] == "192.0.2.253"


def test_invalid_address_codecs_report_errors_without_crashing_shell(repo):
    for command in (
        "create net self bad address not-an-ip/24 vlan backend",
        "create net self bad address 2001:db8::1/64 vlan backend",
        "create net self bad address 192.0.2.2 vlan backend",
        "create net route bad network not-a-prefix gw 192.0.2.254",
        "create net route bad network 203.0.113.1/24 gw 192.0.2.254",
        "create net route bad network 203.0.113.0/24 gw not-an-ip",
    ):
        error = cli(repo, command, "quit", tracked=True, success=False)
        assert "Simulator error" in error
