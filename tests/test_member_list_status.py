from io import StringIO

from simulator.cli.shell import build_registry, replay
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.views import register as views
from simulator.modules.ltm.runtime import observe
from simulator.engine.state import ObjectKey

POOL = ObjectKey(("Common",), "ltm.pool", "p")


def cli(repo, *commands):
    registry = build_registry()
    register(registry, repo)
    views(registry, repo)
    out, err = StringIO(), StringIO()
    code = replay(commands, registry, out, err)
    assert code == 0, err.getvalue()
    return out.getvalue()


def test_first_listing_all_members_and_health_changes(tmp_path):
    repo = open_repository(tmp_path / "legacy")
    cli(repo, "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 192.0.2.2:80 }")
    with repo.read("appliance") as view:
        original = view.records(), view.runtime().pack(), view.revision
        assert all("state" not in member for member in view.get(POOL)["members"].value.values())
    text = cli(repo, "list ltm pool p")
    assert text.count("session user-enabled") == 2
    assert text.count("state user-up") == 2
    with repo.read("appliance") as view:
        assert (view.records(), view.runtime().pack(), view.revision) == original
    with repo.edit("appliance") as edit:
        observe(edit, POOL, member="192.0.2.1:80", healthy=True)
        observe(edit, POOL, member="192.0.2.2:80", healthy=False)
    for command in ("list ltm pool", "list ltm pool p", "list ltm pool p members"):
        text = cli(open_repository(repo.path), command)
        assert text.count("session user-enabled") == 2
        assert text.count("state user-up") == 2


def test_explicit_administration_is_preserved_in_all_transitions(tmp_path):
    repo = open_repository(tmp_path / "world")
    cli(repo, "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 192.0.2.2:80 }")
    with repo.edit("appliance") as edit:
        for member in edit.get(POOL)["members"].value:
            observe(edit, POOL, member=member, healthy=True)
    for session, state in (("user-disabled", "user-down"), ("user-disabled", "user-up"), ("user-enabled", "user-up")):
        text = cli(repo, f"modify ltm pool p members modify {{ 192.0.2.2:80 {{ session {session} state {state} }} }}",
                   "list ltm pool p")
        assert "session user-enabled" in text and "state user-up" in text
        assert f"session {session}" in text and f"state {state}" in text
    cli(repo, "save sys config")
    reopened = open_repository(repo.path)
    cli(reopened, "load sys config")
    text = cli(reopened, "list ltm pool p")
    assert "session user-enabled" in text and "state user-up" in text



def test_reenable_failed_member_keeps_monitor_down(tmp_path):
    repo = open_repository(tmp_path / "failed")
    cli(repo, "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 }")
    with repo.edit("appliance") as edit:
        observe(edit, POOL, member="192.0.2.1:80", healthy=False)
    cli(repo, "modify ltm pool p members modify { 192.0.2.1:80 { session user-disabled state user-down } }")
    text = cli(repo, "modify ltm pool p members modify { 192.0.2.1:80 { session user-enabled state user-up } }",
               "list ltm pool p", "show ltm pool p members")
    configuration, operational = text.split("Ltm::Pool:")
    assert "session user-enabled" in configuration and "state user-up" in configuration
    assert "Monitor Status : down" in operational and "Availability : offline" in operational


def test_legacy_monitor_fields_render_as_admin_defaults_without_rewrite(tmp_path):
    repo = open_repository(tmp_path / "old")
    cli(repo, "create ltm pool p load-balancing-mode round-robin monitor http members add { 192.0.2.1:80 }")
    with repo.edit("appliance") as edit:
        props = edit.get(POOL)
        props["members"].value["192.0.2.1:80"].update({"session":"monitor-enabled", "state":"down"})
        edit.replace(POOL, props)
    text = cli(open_repository(repo.path), "list ltm pool p")
    assert "session user-enabled" in text and "state user-up" in text
    with repo.read("appliance") as view:
        assert view.get(POOL)["members"].value["192.0.2.1:80"]["state"] == "down"
