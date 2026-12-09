import json
import sqlite3
import subprocess
import sys
from io import StringIO
from pathlib import Path

import pytest

from simulator.cli.shell import build_registry, replay
from simulator.engine.repository import Repository
from simulator.engine.state import ObjectKey, Property, StateError
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.views import register as register_views

POOL = "create ltm pool HTTP_POOL load-balancing-mode round-robin monitor http members add { 192.168.1.10:80 192.168.1.11:80 }"
VIRTUAL = "create ltm virtual HTTP_VIP destination 10.10.10.100:80 profiles add { tcp http } pool HTTP_POOL source-address-translation { type automap }"


def key(kind, name):
    return ObjectKey(("Common",), "ltm." + kind, name)


def shell(repo, lines):
    registry = build_registry()
    register(registry, repo)
    register_views(registry, repo)
    out, err = StringIO(), StringIO()
    code = replay(lines, registry, out, err)
    return code, out.getvalue(), err.getvalue()


@pytest.fixture
def repo(tmp_path):
    return open_repository(tmp_path / "exercise.sqlite")


def test_supplied_workflow_and_saved_revision(repo):
    code, out, err = shell(repo, [
        POOL, VIRTUAL,
        VIRTUAL.replace("HTTP_VIP", "HTTPS_VIP").replace("10.10.10.100:80", "10.10.10.101:443")
               .replace("{ tcp http }", "{ tcp http clientssl }"),
        "list ltm pool HTTP_POOL", "list ltm virtual HTTP_VIP", "save sys config",
    ])
    assert code == 0 and not err
    assert "192.168.1.10:80" in out
    assert "profiles { tcp http }" in out
    assert "source-address-translation { type automap }" in out
    with repo.read("appliance") as view:
        assert len(view.records()) == 7
        assert len(view.dependencies.outgoing(key("pool", "HTTP_POOL"))) == 2
        assert view.dependencies.outgoing(key("virtual", "HTTP_VIP"))[0].target == key("pool", "HTTP_POOL")
    reopened = open_repository(repo.path)
    reopened.load("appliance")
    with reopened.read("appliance") as view:
        assert view.get(key("virtual", "HTTPS_VIP"))["profiles"].value == ["tcp", "http", "clientssl"]


def test_named_node_members(repo):
    code, _, err = shell(repo, [
        "create ltm node web address 10.10.20.11",
        "create ltm pool named load-balancing-mode least-connections-member monitor http members add { web:443 }",
    ])
    assert code == 0 and not err
    with repo.read("appliance") as view:
        assert len(view.records()) == 2
        assert view.get(key("pool", "named"))["members"].value["web:443"]["address"] == "10.10.20.11"


@pytest.mark.parametrize("command", [
    POOL.replace("192.168.1.11:80", "missing:80"),
    POOL.replace("192.168.1.11:80", "192.168.1.11:0"),
    POOL.replace("192.168.1.11:80", "192.168.1.10:080"),
    POOL.replace("monitor http", "monitor undefined"),
    VIRTUAL,
    VIRTUAL.replace("{ tcp http }", "{ tcp bogus }"),
    VIRTUAL.replace("{ type automap }", "{}"),
    "create ltm node broken address 300.1.2.3",
])
def test_failure_rolls_back_all_objects_runtime_and_revision(repo, command):
    code, _, err = shell(repo, [command])
    assert code == 1 and "Simulator error" in err
    with repo.read("appliance") as view:
        assert view.records() == {} and view.revision == 0
        assert view.runtime().clock == 0


def test_duplicate_pool_rolls_back_new_implicit_node(repo):
    assert shell(repo, [POOL])[0] == 0
    code, _, _ = shell(repo, [POOL.replace("192.168.1.11:80", "192.168.1.12:80")])
    assert code == 1
    with repo.read("appliance") as view:
        assert len(view.records()) == 3 and view.revision == 1
        assert not view.dependencies.incoming(key("node", "192.168.1.12"))


def test_referenced_deletions_rejected_by_engine(repo):
    assert shell(repo, [POOL, VIRTUAL])[0] == 0
    for target in [key("pool", "HTTP_POOL"), key("node", "192.168.1.10")]:
        with pytest.raises(StateError, match="requires"), repo.edit("appliance") as edit:
            edit.delete(target)
    with repo.read("appliance") as view:
        assert view.revision == 2


def test_core_world_upgrade_preserves_records(repo, tmp_path):
    path = tmp_path / "legacy"
    core = Repository(path)
    with core.edit("appliance") as edit:
        edit.create(key("node", "web"), {"address": Property("10.10.20.11")})
    upgraded = open_repository(path)
    with upgraded.read("appliance") as view:
        assert view.revision == 1 and len(view.records()) == 1


def test_failed_upgrade_preserves_profile(tmp_path):
    path = tmp_path / "bad-core"
    core = Repository(path)
    with core.edit("appliance") as edit:
        edit.create(key("virtual", "missing"), {"pool": Property("absent")})
    with pytest.raises(StateError, match="requires"):
        open_repository(path)
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT name FROM dependency_profile").fetchone() == ("core-v1",)
    with core.read("appliance") as view:
        assert len(view.records()) == 1


def test_normal_cli_entrypoint_and_reopen(tmp_path):
    path = tmp_path / "cli.sqlite"
    command = [sys.executable, "-m", "simulator", "--database", str(path)]
    first = subprocess.run(command, input=POOL + "\n" + VIRTUAL + "\nsave sys config\nquit\n",
                           text=True, capture_output=True)
    assert first.returncode == 0, first.stderr
    second = subprocess.run(command, input="list ltm pool HTTP_POOL\nlist ltm virtual HTTP_VIP\n",
                            text=True, capture_output=True)
    assert second.returncode == 0, second.stderr
    assert "ltm pool HTTP_POOL" in second.stdout and "ltm virtual HTTP_VIP" in second.stdout


def test_stale_core_handle_cannot_bypass_new_dependency_rules(tmp_path):
    path = tmp_path / "upgrade"
    core = Repository(path)
    upgraded = open_repository(path)
    with pytest.raises(StateError, match="reopen"), core.edit("appliance") as edit:
        edit.create(key("virtual", "invalid"), {"pool": Property("missing")})
    with upgraded.read("appliance") as view:
        assert view.records() == {}

MONITOR = r'create ltm monitor https custom_https_mon defaults-from https interval 5 timeout 16 send "GET /health HTTP/1.1\r\nHost: https://example.com\r\nConnection: Close\r\n\r\n" recv "200 OK"'


def test_https_create_attach_and_views(repo):
    code, out, err = shell(repo, [
        POOL, MONITOR, "modify ltm pool HTTP_POOL monitor custom_https_mon",
        "list ltm monitor https custom_https_mon", "show ltm monitor https custom_https_mon",
        "list ltm pool HTTP_POOL", "save sys config",
    ])
    assert code == 0, err
    assert 'recv "200 OK"' in out
    assert r'GET /health HTTP/1.1\r\nHost: https://example.com' in out
    assert "Ltm::Monitor::HTTPS /Common/custom_https_mon" in out
    assert "Receive String : 200 OK" in out
    assert "monitor custom_https_mon" in out
    with repo.read("appliance") as view:
        edges = view.dependencies.outgoing(key("pool", "HTTP_POOL"))
        assert any(e.role == "monitor" and e.target == key("monitor.https", "custom_https_mon")
                   for e in edges)
    with pytest.raises(StateError, match="requires"), repo.edit("appliance") as edit:
        edit.delete(key("monitor.https", "custom_https_mon"))


def test_missing_monitor_attachment_rolls_back(repo):
    assert shell(repo, [POOL])[0] == 0
    code, _, _ = shell(repo, ["modify ltm pool HTTP_POOL monitor absent"])
    assert code == 1
    with repo.read("appliance") as view:
        assert view.get(key("pool", "HTTP_POOL"))["monitor"].value == "http"
        assert view.revision == 1


@pytest.mark.parametrize("command", [
    MONITOR.replace("interval 5", "interval 0"),
    MONITOR.replace("timeout 16", "timeout garbage"),
    MONITOR.replace("defaults-from https", "defaults-from unknown"),
    "modify ltm pool HTTP_POOL",
])
def test_https_invalid_arguments(repo, command):
    assert shell(repo, [command])[0] == 1
    with repo.read("appliance") as view:
        assert view.records() == {} and view.revision == 0


def test_attachment_discards_old_observation_and_reopen(repo):
    assert shell(repo, [POOL, MONITOR])[0] == 0
    pool = key("pool", "HTTP_POOL")
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        state.facts["ltm-observations"] = {"appliance": {pool.pack(): {"old": True}}}
        edit.set_runtime(state)
    assert shell(repo, ["modify ltm pool HTTP_POOL monitor custom_https_mon"])[0] == 0
    with open_repository(repo.path).read("appliance") as view:
        assert pool.pack() not in view.runtime().facts["ltm-observations"]["appliance"]


def test_https_output_uses_resolved_scope_and_preserves_literal_escapes(repo):
    monitor = (r"""create ltm monitor https /Tenant/app/health defaults-from https interval 5 timeout 16 """
               r"""send 'GET /health HTTP/1.1\r\nX-Example: "quoted"\r\n\r\n' recv "200 OK" """)
    code, out, err = shell(repo, [
        "create auth partition Tenant", "create sys folder /Tenant/app", monitor,
        "cd /Tenant/app", "show ltm monitor https health",
    ])
    assert code == 0, err
    assert out.splitlines() == [
        "Ltm::Monitor::HTTPS /Tenant/app/health",
        "  Defaults From : /Common/https",
        "  Interval : 5",
        "  Receive String : 200 OK",
        r'  Send String : GET /health HTTP/1.1\r\nX-Example: "quoted"\r\n\r\n',
        "  Timeout : 16",
    ]
    code, config, err = shell(repo, ["list ltm monitor https /Tenant/app/health"])
    assert code == 0, err
    assert config.startswith("ltm monitor https /Tenant/app/health {")
    assert r"""send 'GET /health HTTP/1.1\r\nX-Example: "quoted"\r\n\r\n'""" in config


def test_https_show_matches_illustrative_supported_fields(repo):
    source = Path(__file__).parents[1] / "fixtures/ltm/owner-https-example-003.json"
    fixture = json.loads(source.read_text())
    fields = fixture["fields"]
    create = (f"create ltm monitor https HTTPS_HEALTH_MON defaults-from https "
              f"interval {fields['Interval']} timeout {fields['Timeout']} "
              f"""send '{fields["Send String"]}' recv '{fields["Receive String"]}'""")
    code, out, err = shell(repo, [create, "show ltm monitor https HTTPS_HEALTH_MON"])
    assert code == 0, err
    assert out.splitlines() == [fixture["heading"], *(f"  {key} : {value}" for key, value in fields.items())]
