from io import StringIO

import pytest

from simulator.cli.shell import build_registry, replay
from simulator.engine.state import ObjectKey
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.views import register as views
from simulator.modules.ltm.runtime import observe, advance, observations, probe

POOL = ObjectKey(("Common",), "ltm.pool", "p")
VIP = ObjectKey(("Common",), "ltm.virtual", "v")
VA = ObjectKey(("Common",), "ltm.virtual-address", "10.0.0.1")


def cli(repo, *lines):
    registry = build_registry()
    register(registry, repo)
    views(registry, repo)
    out, err = StringIO(), StringIO()
    code = replay(lines, registry, out, err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def repo(tmp_path):
    repo = open_repository(tmp_path / "world")
    code, _, err = cli(repo,
        "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 192.0.2.2:80 }",
        "create ltm virtual v destination 10.0.0.1:80 profiles add { tcp http } pool p source-address-translation { type automap }")
    assert code == 0, err
    return repo


def test_health_admin_pool_virtual_propagation(repo):
    with repo.read("appliance") as view:
        assert observations(view, VIP)["Status"]["Availability"] == "available"
    with repo.edit("appliance") as edit:
        observe(edit, POOL, member="192.0.2.1:80", healthy=True)
        observe(edit, POOL, member="192.0.2.2:80", healthy=False)
    with repo.read("appliance") as view:
        data = observations(view, POOL)
        assert data["Status"]["Available Members"] == "1"
        assert observations(view, VIP)["Status"]["Availability"] == "available"
    assert cli(repo, "modify ltm pool p members modify { 192.0.2.1:80 { session user-disabled } }")[0] == 0
    with repo.read("appliance") as view:
        data = observations(view, POOL)
        assert data["Status"]["Available Members"] == "0"
        assert data["Status"]["Current Active Members"] == "0"
        assert data["Status"]["Availability"] == "unavailable"
        assert observations(view, VIP)["Status"]["State"] == "enabled"
    assert cli(repo, "modify ltm pool p members modify { 192.0.2.1:80 { state user-down session user-disabled } }")[0] == 0
    with repo.read("appliance") as view:
        assert observations(view, VIP)["Status"]["Availability"] == "unavailable"
    assert cli(repo, "modify ltm pool p members modify { 192.0.2.1:80 { state user-up session user-enabled } }")[0] == 0
    with repo.read("appliance") as view:
        assert observations(view, VIP)["Status"]["Availability"] == "available"


def test_shared_virtual_address_and_reference_deletion(repo):
    assert cli(repo, "create ltm virtual second destination 10.0.0.1:443 profiles add { tcp http } pool p source-address-translation { type automap }")[0] == 0
    assert cli(repo, "delete ltm pool p")[0] == 1
    assert cli(repo, "delete ltm virtual-address 10.0.0.1")[0] == 1
    assert cli(repo, "delete ltm virtual v")[0] == 0
    with repo.read("appliance") as view:
        assert view.get(VA)["auto-delete"].value == "true"
    assert cli(repo, "delete ltm virtual second", "delete ltm pool p", "delete ltm node 192.0.2.1")[0] == 0
    with repo.read("appliance") as view:
        assert VA not in view.records()


def test_collections_and_atomic_invalid_add(repo):
    assert cli(repo, "modify ltm pool p members add { 192.0.2.3:80 }")[0] == 0
    with repo.read("appliance") as view:
        before = view.records(), view.revision
    assert cli(repo, "modify ltm pool p members add { 192.0.2.4:80 missing:80 }")[0] == 1
    with repo.read("appliance") as view:
        assert (view.records(), view.revision) == before
    assert cli(repo, "modify ltm pool p members delete { 192.0.2.3:80 }",
               "modify ltm pool p members replace-all-with { 192.0.2.5:80 }")[0] == 0
    with repo.read("appliance") as view:
        assert list(view.get(POOL)["members"].value) == ["192.0.2.5:80"]


def test_workload_checkpoint_replay_and_counters(repo, tmp_path):
    with repo.edit("appliance") as edit:
        for member in edit.get(POOL)["members"].value:
            observe(edit, POOL, member=member, healthy=True)
    repo.checkpoint(tmp_path / "copy")
    copy = open_repository(tmp_path / "copy")
    for database in (repo, copy):
        with database.edit("appliance") as edit:
            advance(edit, seconds=5, requests=20, pool=POOL)
    with repo.read("appliance") as one, copy.read("appliance") as two:
        assert one.runtime().pack() == two.runtime().pack()
        data = observations(one, POOL)
        assert data["Status"]["Total Requests"] == "20"
        assert sum(int(v["Traffic"]["Total Requests"]) for v in data["members"].values()) == 20
        assert one.runtime().clock == 5


def test_synthetic_https_timeout_and_recovery(repo):
    assert cli(repo,
        'create ltm monitor https health defaults-from https interval 5 timeout 16 send "GET /health" recv "200 OK"',
        "modify ltm pool p monitor health")[0] == 0
    with repo.edit("appliance") as edit:
        probe(edit, POOL, "192.0.2.1:80", "200 OK")
        probe(edit, POOL, "192.0.2.1:80", None)
        advance(edit, seconds=15)
    with repo.read("appliance") as view:
        assert observations(view, POOL)["members"]["192.0.2.1:80"]["Status"]["Availability"] == "available"
    with repo.edit("appliance") as edit:
        advance(edit, seconds=1)
    with repo.read("appliance") as view:
        assert observations(view, POOL)["members"]["192.0.2.1:80"]["Status"]["Availability"] == "offline"
    with repo.edit("appliance") as edit:
        probe(edit, POOL, "192.0.2.1:80", "200 OK")
    code, out, err = cli(repo, "show ltm virtual v", "show ltm pool p members")
    assert code == 0 and "Availability : available" in out and not err


def test_monitor_reconfiguration_invalidates_old_health(repo):
    assert cli(repo,
        'create ltm monitor https health defaults-from https interval 5 timeout 16 send "GET /" recv "OK"',
        "modify ltm pool p monitor health")[0] == 0
    with repo.edit("appliance") as edit:
        probe(edit, POOL, "192.0.2.1:80", "OK")
    assert cli(repo, 'modify ltm monitor https health recv "NEW"')[0] == 0
    with repo.read("appliance") as view:
        assert observations(view, POOL)["Status"]["Availability"] == "available"


def test_deleted_member_does_not_reuse_old_health(repo):
    with repo.edit("appliance") as edit:
        observe(edit, POOL, member="192.0.2.1:80", healthy=True)
    assert cli(repo, "modify ltm pool p members delete { 192.0.2.1:80 }",
               "modify ltm pool p members add { 192.0.2.1:80 }")[0] == 0
    with repo.read("appliance") as view:
        assert observations(view, POOL)["members"]["192.0.2.1:80"]["Status"]["Availability"] == "unknown"


def test_node_workload_counters_agree_with_members(repo):
    with repo.edit("appliance") as edit:
        observe(edit, POOL, member="192.0.2.1:80", healthy=True)
        observe(edit, POOL, member="192.0.2.2:80", healthy=False)
        advance(edit, seconds=1, requests=3, pool=POOL)
    with repo.read("appliance") as view:
        node = ObjectKey(("Common",), "ltm.node", "192.0.2.1")
        assert observations(view, node)["Traffic"]["Total Requests"] == "3"


def test_crud_monitor_node_virtual_and_reference_rollback(repo):
    assert cli(repo,
        "modify ltm node 192.0.2.1 description primary",
        "modify ltm node 192.0.2.1 session user-disabled",
        'create ltm monitor https m defaults-from https interval 5 timeout 16 send "GET /" recv OK',
        "modify ltm pool p monitor m")[0] == 0
    assert cli(repo, "delete ltm monitor https m")[0] == 1
    assert cli(repo,
        "modify ltm pool p monitor http",
        "delete ltm monitor https m",
        "modify ltm virtual v pool absent")[0] == 1
    with repo.read("appliance") as view:
        assert view.get(VIP)["pool"].value == "p"
    assert cli(repo, "delete ltm virtual v", "delete ltm pool p",
               "delete ltm node 192.0.2.1", "delete ltm node 192.0.2.2")[0] == 0
    with repo.read("appliance") as view:
        assert not view.records()


def test_management_workflow_never_invokes_network_or_host_commands(repo, monkeypatch):
    import os
    import socket
    import subprocess

    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected host process or network operation")

    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    monkeypatch.setattr(os, "system", forbidden)
    assert cli(repo,
        'create ltm monitor https synthetic defaults-from https interval 5 timeout 16 send GET recv OK',
        "modify ltm pool p monitor synthetic")[0] == 0
    with repo.edit("appliance") as edit:
        probe(edit, POOL, "192.0.2.1:80", "OK")
        advance(edit, seconds=5, requests=10, pool=POOL)
    assert cli(repo, "show ltm virtual v", "list ltm pool p", "show ltm pool p members")[0] == 0
