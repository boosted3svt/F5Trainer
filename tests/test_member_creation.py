from io import StringIO
import sqlite3

import pytest
from prompt_toolkit.document import Document
from simulator.cli.completion import ShellCompleter
from simulator.cli.registry import Context
from simulator.cli.shell import build_registry, replay
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.views import register as views
from simulator.modules.ltm.objects import key_for
from simulator.engine.state import Origin, StateError
from simulator.modules.ltm.runtime import probe

EXACT = "create ltm pool newpool members add { 1.1.1.1:80 { address 1.1.1.1 } }"


def key(kind, name):
    return key_for("ltm." + kind, name, ("Common",))


def registry(repo):
    result = build_registry()
    register(result, repo)
    views(result, repo)
    return result


def run(repo, *commands, success=True):
    out, err = StringIO(), StringIO()
    result = replay(commands, registry(repo), out, err)
    assert (result == 0) == success, err.getvalue()
    return out.getvalue() if success else err.getvalue()


@pytest.fixture
def repo(tmp_path):
    return open_repository(tmp_path / "world")


def test_exact_reported_creation_and_persistence(repo):
    text = run(repo, EXACT, "list ltm pool newpool", "show ltm pool newpool members", "save sys config")
    assert "address 1.1.1.1" in text
    assert "load-balancing-mode round-robin" in text
    assert "Availability : unknown" in text
    reopened = open_repository(repo.path)
    reopened.load("appliance")
    with reopened.read("appliance") as view:
        props = view.get(key("pool", "newpool"))
        assert props["members"].value["1.1.1.1:80"]["address"] == "1.1.1.1"
        assert props["load-balancing-mode"].origin == Origin.DEFAULT
        assert "monitor" not in props  # Do not invent an HTTP association.
        assert view.get(key("node", "1.1.1.1"))["address"].value == "1.1.1.1"
        assert len(view.dependencies.outgoing(key("pool", "newpool"))) == 1
    with pytest.raises(StateError, match="custom HTTPS monitor"), reopened.edit("appliance") as edit:
        probe(edit, key("pool", "newpool"), "1.1.1.1:80", "200 OK")


def test_mixed_members_and_named_node_resolution(repo):
    run(repo, "create ltm node existing address 192.0.2.1",
        "create ltm pool mixed members add { existing:80 { address 192.0.2.1 } newnode:443 { address 192.0.2.2 session user-disabled state user-down } 192.0.2.3:80 }")
    with repo.read("appliance") as view:
        members = view.get(key("pool", "mixed"))["members"].value
        assert set(members) == {"existing:80", "newnode:443", "192.0.2.3:80"}
        assert members["newnode:443"]["state"] == "user-down"
        assert view.get(key("node", "newnode"))["address"].value == "192.0.2.2"


def test_nested_add_replace_and_delete_on_existing_pool(repo):
    run(repo, EXACT,
        "modify ltm pool newpool members add { newnode:80 { address 192.0.2.10 } }",
        "modify ltm pool newpool members replace-all-with { newnode:443 { address 192.0.2.10 } 192.0.2.20:80 { } }",
        "modify ltm pool newpool members delete { newnode:443 { } }")
    with repo.read("appliance") as view:
        assert set(view.get(key("pool", "newpool"))["members"].value) == {"192.0.2.20:80"}


@pytest.mark.parametrize("members", [
    "1.1.1.1:80 { address 2.2.2.2 }",
    "1.1.1.1:80 { address not-an-ip }",
    "1.1.1.1:80 { address 1.1.1.1 } 1.1.1.1:080 { }",
    "newnode:80 { address 192.0.2.10 } missing:80 { }",
    "1.1.1.1:80 { unsupported value }",
])
def test_bad_nested_creation_rolls_back_nodes_and_pool(repo, members):
    run(repo, "create ltm pool bad members add { " + members + " }", success=False)
    with repo.read("appliance") as view:
        assert view.records() == {}
        assert view.revision == 0


def test_conflict_with_existing_named_node_is_atomic(repo):
    run(repo, "create ltm node existing address 192.0.2.1")
    run(repo, "create ltm pool bad members add { 192.0.2.3:80 existing:80 { address 192.0.2.2 } }", success=False)
    with repo.read("appliance") as view:
        assert list(view.keys()) == [key("node", "existing")]


def test_creation_completion_through_braces_properties_and_prefixes(repo):
    run(repo, "create ltm node web address 192.0.2.1")
    completer = ShellCompleter(registry(repo), Context())
    def choices(source):
        return [item.text for item in completer.get_completions(Document(source), None)]
    assert choices("create ltm pool newpool members add ") == ["{"]
    assert choices("create ltm pool newpool members add { we") == ["web:"]
    assert choices("create ltm pool newpool members add { 1.1.1.1:80 ") == ["{"]
    assert choices("create ltm pool newpool members add { 1.1.1.1:80 { ") == ["address", "session", "state"]
    assert choices("create ltm pool newpool members add { 1.1.1.1:80 { a") == ["address"]
    assert choices("create ltm pool newpool members add { 1.1.1.1:80 { session user-d") == ["user-disabled"]
    run(repo, EXACT)
    assert choices("modify ltm pool newpool members add ") == ["{"]
    assert choices("modify ltm pool newpool members add { web:80 { a") == ["address"]
    assert choices("modify ltm pool newpool members modify { 1.1.1.1:80 { ") == ["session", "state"]


def test_earlier_profile_archive_remains_restorable_after_upgrade(repo):
    run(repo, EXACT, "save sys ucs prior")
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        state.facts["configuration-archives"]["appliance"]["prior.ucs"]["profile"] = "appliance-network-v1"
        edit.set_runtime(state)
    with sqlite3.connect(repo.path) as db:
        db.execute("UPDATE dependency_profile SET name='appliance-network-v1'")
    current = open_repository(repo.path)
    run(current, "modify ltm pool newpool members delete { 1.1.1.1:80 }", "load sys ucs prior")
    with current.read("appliance") as view:
        assert "1.1.1.1:80" in view.get(key("pool", "newpool"))["members"].value
