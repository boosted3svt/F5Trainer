from io import StringIO

import pytest

from simulator.cli.shell import build_registry, replay
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.views import register as views
from simulator.engine.state import ObjectKey


@pytest.fixture
def repo(tmp_path):
    return open_repository(tmp_path / "phase2")


def run(repo, *commands):
    registry = build_registry()
    register(registry, repo)
    views(registry, repo)
    out, err = StringIO(), StringIO()
    code = replay(commands, registry, out, err)
    return code, out.getvalue(), err.getvalue()


def test_profile_inheritance_crud_and_cycles(repo):
    code, out, err = run(repo,
        "create ltm profile tcp base defaults-from tcp idle-timeout 60",
        "create ltm profile tcp child defaults-from base description custom",
        "list ltm profile tcp child all-properties",
        "modify ltm profile tcp base idle-timeout 90",
        "list ltm profile tcp child all-properties")
    assert code == 0, err
    assert "idle-timeout 60" in out and "idle-timeout 90" in out
    assert run(repo, "delete ltm profile tcp base")[0] == 1
    assert run(repo, "modify ltm profile tcp base defaults-from child")[0] == 1
    assert run(repo, "delete ltm profile tcp child", "delete ltm profile tcp base")[0] == 0


def test_virtual_custom_profiles_and_snat_refs(repo):
    code, _, err = run(repo,
        "create ltm profile tcp web_tcp defaults-from tcp idle-timeout 60",
        "create ltm persistence cookie web_cookie defaults-from cookie method insert",
        "create ltm snatpool outbound members add { 192.0.2.20 192.0.2.21 }",
        "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.10:80 }",
        "create ltm virtual v destination 198.51.100.10:80 profiles add { web_tcp http } persist add { web_cookie } pool p source-address-translation { type snat pool outbound }")
    assert code == 0, err
    for command in ("delete ltm profile tcp web_tcp", "delete ltm persistence cookie web_cookie", "delete ltm snatpool outbound"):
        assert run(repo, command)[0] == 1
    assert run(repo, "delete ltm virtual v", "delete ltm profile tcp web_tcp",
               "delete ltm persistence cookie web_cookie", "delete ltm snatpool outbound")[0] == 0


def test_partition_and_folder_isolation(repo):
    code, out, err = run(repo, "create auth partition Tenant", "create sys folder /Tenant/app",
        "cd /Tenant/app", "create ltm node same address 192.0.2.10", "list ltm node /Tenant/app/same",
        "cd /Common", "create ltm node same address 192.0.2.11", "list ltm node same")
    assert code == 0, err
    assert "192.0.2.10" in out and "192.0.2.11" in out
    with repo.read("appliance") as view:
        assert view.get(ObjectKey(("Tenant","app"), "ltm.node","same"))["address"].value == "192.0.2.10"


def test_snat_and_data_group_collections(repo):
    code, out, err = run(repo,
        'create ltm data-group internal names type string records add { one { data first } }',
        'modify ltm data-group internal names records add { two { data "two words" } }',
        'list ltm data-group internal names one-line',
        "create ltm snatpool s members add { 192.0.2.1 }",
        "modify ltm snatpool s members add { 192.0.2.2 }",
        "modify ltm snatpool s members delete { 192.0.2.1 }",
        "list ltm snatpool s")
    assert code == 0, err
    assert '"two words"' in out and "members { 192.0.2.2 }" in out


def test_missing_profile_or_snat_rolls_back(repo):
    assert run(repo,"create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 }")[0] == 0
    for args in ("profiles add { missing http } source-address-translation { type automap }",
                 "profiles add { tcp http } source-address-translation { type snat pool absent }"):
        assert run(repo, "create ltm virtual invalid destination 198.51.100.1:80 pool p " + args)[0] == 1
    with repo.read("appliance") as view:
        assert not any(key.kind == "ltm.virtual" for key in view.keys())


def test_irule_body_preserved_and_never_executed(repo):
    body = ' when HTTP_REQUEST {\n    log local0. "hello"; set x [exec id]\n } '
    code, out, err = run(repo, "create ltm rule audit {" + body + "}", "list ltm rule audit",
        "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 }",
        "create ltm virtual v destination 198.51.100.1:80 profiles add { tcp http } rules { audit } pool p source-address-translation { type automap }")
    assert code == 0, err
    assert "{" + body + "}" in out
    assert run(repo, "delete ltm rule audit")[0] == 1
    assert run(repo, "delete ltm virtual v", "modify ltm rule audit { when CLIENT_ACCEPTED { return } }",
               "delete ltm rule audit")[0] == 0


def test_ssl_metadata_dependencies(repo):
    from simulator.modules.ltm.objects import store_metadata
    with repo.edit("appliance") as edit:
        store_metadata(edit, "sys.file.ssl-cert", "synthetic.crt", subject="CN=training", expires="2030-01-01")
        store_metadata(edit, "sys.file.ssl-key", "synthetic.key", algorithm="RSA", bits=2048)
    code, out, err = run(repo,
        "create ltm profile client-ssl tls defaults-from clientssl cert-key-chain add { pair { cert synthetic.crt key synthetic.key } }",
        "list ltm profile client-ssl tls", "list sys file ssl-cert synthetic.crt")
    assert code == 0, err
    assert "CN=training" in out and "cert-key-chain" in out
    from simulator.engine.state import StateError
    with pytest.raises(StateError), repo.edit("appliance") as edit:
        edit.delete(ObjectKey(("Common",), "sys.file.ssl-cert", "synthetic.crt"))


def test_partition_deletion_and_missing_partition_rollback(repo):
    assert run(repo, "create auth partition Tenant",
               "create ltm profile http /Tenant/http_child defaults-from /Common/http")[0] == 0
    assert run(repo, "delete auth partition Tenant")[0] == 1
    assert run(repo, "create ltm node /Missing/node address 192.0.2.1")[0] == 1
    with repo.read("appliance") as view:
        assert ObjectKey(("Missing",), "ltm.node", "node") not in view.records()


def test_phase2_save_reopen_and_load(repo):
    assert run(repo,
        "create ltm profile udp datagrams defaults-from udp idle-timeout 90",
        "create ltm persistence cookie c defaults-from cookie method insert",
        "save sys config",
        "modify ltm profile udp datagrams idle-timeout 120",
        "load sys config")[0] == 0
    code, out, err = run(open_repository(repo.path), "list ltm profile udp datagrams all-properties")
    assert code == 0, err
    assert "idle-timeout 90" in out and "120" not in out


def test_qualified_names_relative_module_and_bad_paths(repo):
    code, out, err = run(repo, "cd ltm",
                         "create node /Common/n address 192.0.2.30", "list node /Common/n")
    assert code == 0, err
    assert "192.0.2.30" in out
    assert run(repo, "create ltm node /Common/../escape address 192.0.2.3")[0] == 1


def test_statistics_reset_is_scoped_and_future_activity_counts(repo):
    from simulator.modules.ltm.runtime import observe, advance, observations
    pool = ObjectKey(("Common",), "ltm.pool", "p")
    node = ObjectKey(("Common",), "ltm.node", "192.0.2.1")
    assert run(repo, "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 }")[0] == 0
    with repo.edit("appliance") as edit:
        observe(edit, pool, member="192.0.2.1:80", healthy=True)
        advance(edit, seconds=1, requests=10, pool=pool)
    assert run(repo, "reset-stats ltm pool p")[0] == 0
    with repo.read("appliance") as view:
        assert observations(view, pool)["Status"]["Total Requests"] == "0"
        assert observations(view, node)["Traffic"]["Total Requests"] == "10"
        assert observations(view, pool)["Status"]["Availability"] == "available"
    with repo.edit("appliance") as edit:
        advance(edit, seconds=1, requests=3, pool=pool)
    with repo.read("appliance") as view:
        assert observations(view, pool)["Status"]["Total Requests"] == "3"
        assert observations(view, node)["Traffic"]["Total Requests"] == "13"
        assert observations(view, pool)["Traffic"]["Maximum Connections"] == "1"


def test_phase2_entrypoint_and_existing_profile_upgrade(tmp_path):
    import subprocess
    import sys
    import sqlite3
    from simulator.engine.repository import Repository
    from simulator.modules.ltm.commands import SCHEMA
    path = tmp_path / "existing"
    core = Repository(path)
    # Existing core data is preserved while the expanded profile indexes are installed.
    from simulator.engine.state import Property
    with core.edit("appliance") as edit:
        edit.create(ObjectKey(("Common",), "ltm.node", "legacy"), {"address": Property("192.0.2.3")})
    process = subprocess.run([sys.executable, "-m", "simulator", "--database", str(path)],
                             input="create ltm profile tcp web defaults-from tcp idle-timeout 45\n"
                                   "list ltm profile tcp web all-properties\n"
                                   "list ltm node /Common/legacy\nsave sys config\nquit\n",
                             text=True, capture_output=True)
    assert process.returncode == 0, process.stderr
    assert "idle-timeout 45" in process.stdout and "192.0.2.3" in process.stdout
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT name FROM dependency_profile").fetchone() == (SCHEMA.profile,)


def test_unknown_property_and_collection_error_are_atomic(repo):
    assert run(repo, "create ltm snatpool s members add { 192.0.2.1 }")[0] == 0
    with repo.read("appliance") as view:
        before = view.records(), view.revision
    for command in ("modify ltm snatpool s members add { 192.0.2.2 192.0.2.1 }",
                    "modify ltm snatpool s invented value",
                    "list ltm snatpool s all-properties non-default-properties"):
        assert run(repo, command)[0] == 1
    with repo.read("appliance") as view:
        assert (view.records(), view.revision) == before


def test_stored_rule_and_metadata_do_not_call_host_or_network(repo, monkeypatch):
    import socket
    import subprocess
    def forbidden(*args, **kwargs):
        raise AssertionError("unexpected execution")
    monkeypatch.setattr(socket, "socket", forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    assert run(repo, 'create ltm rule dangerous { when HTTP_REQUEST { exec "id" } }',
               "list ltm rule dangerous",
               "create ltm data-group internal text type string records add { host { data 192.0.2.1 } }")[0] == 0


def test_standalone_snat_configuration(repo):
    code, out, err = run(repo, "create ltm snat outbound translation 192.0.2.50 origins add { 198.51.100.0/24 { } }",
                         "list ltm snat outbound",
                         "modify ltm snat outbound origins add { 203.0.113.0/24 { } }",
                         "delete ltm snat outbound")
    assert code == 0, err
    assert "translation 192.0.2.50" in out and "198.51.100.0/24" in out


def test_statistics_and_address_cleanup_respect_partitions(repo):
    from simulator.modules.ltm.runtime import observe, advance, observations
    for partition, requests in (("One", 2), ("Two", 3)):
        code, _, err = run(repo, f"create auth partition {partition}", f"cd /{partition}",
            "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 }",
            "create ltm virtual v destination 198.51.100.1:80 profiles add { tcp http } pool p source-address-translation { type automap }")
        assert code == 0, err
        with repo.edit("appliance") as edit:
            pool = ObjectKey((partition,), "ltm.pool", "p")
            observe(edit, pool, member="192.0.2.1:80", healthy=True)
            advance(edit, seconds=1, requests=requests, pool=pool)
    with repo.read("appliance") as view:
        assert observations(view, ObjectKey(("One",), "ltm.node", "192.0.2.1"))["Traffic"]["Total Requests"] == "2"
    assert run(repo, "delete ltm virtual /One/v")[0] == 0
    with repo.read("appliance") as view:
        assert ObjectKey(("One",), "ltm.virtual-address", "198.51.100.1") not in view.records()
        assert ObjectKey(("Two",), "ltm.virtual-address", "198.51.100.1") in view.records()
