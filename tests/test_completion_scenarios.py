import json
from pathlib import Path

import pytest
from prompt_toolkit.document import Document

from simulator.cli.registry import Context
from simulator.cli.shell import ShellCompleter, build_registry
from simulator.engine.state import ObjectKey, StateError
from simulator.modules.ltm.commands import open_repository, register
from simulator.modules.ltm.views import register as views
from simulator.training.scenario import load_scenario, prepare_scenario

EXAMPLE = Path(__file__).parents[1] / "scenarios/basic-web.json"


@pytest.fixture
def exercise(tmp_path):
    repo = load_scenario(tmp_path / "world", EXAMPLE)
    registry = build_registry()
    register(registry, repo)
    views(registry, repo)
    return repo, registry


def completions(registry, source, context=None):
    return list(ShellCompleter(registry, context or Context()).get_completions(Document(source), None))


def test_components_are_alphabetical(exercise):
    _, registry = exercise
    names = [item.text for item in completions(registry, "list ltm ")]
    assert names == sorted(names)
    assert {"virtual", "pool", "node", "rule", "monitor", "profile"} <= set(names)
    assert all(str(item.display_meta) for item in completions(registry, "list ltm "))


def test_prefix_single_multiple_and_no_matches(exercise):
    _, registry = exercise
    all_pools = completions(registry, "list ltm pool ")
    assert [item.text for item in all_pools] == ["third_pool", "training_pool", "training_second_pool"]
    assert [item.text for item in completions(registry, "list ltm pool tr")] == ["training_pool", "training_second_pool"]
    single = completions(registry, "list ltm pool training_p")
    assert [item.text for item in single] == ["training_pool"]
    assert single[0].start_position == -len("training_p")
    assert completions(registry, "list ltm pool xyz") == []


def test_virtual_node_relative_and_qualified(exercise):
    repo, registry = exercise
    assert [x.text for x in completions(registry, "list ltm virtual ")] == ["training_vip"]
    assert [x.text for x in completions(registry, "list ltm node ")] == ["web01", "web02"]
    assert [x.text for x in completions(registry, "list pool tr", Context(("ltm",)))] == ["training_pool", "training_second_pool"]
    with repo.edit("appliance") as edit:
        from simulator.engine.state import Property
        edit.create(ObjectKey(("Common",), "auth.partition", "Other"), {})
        edit.create(ObjectKey(("Other",), "ltm.node", "web01"), {"address": Property("192.0.2.99")})
    assert [x.text for x in completions(registry, "list ltm node /Other/")] == ["/Other/web01"]


def test_names_refresh_after_delete(exercise):
    repo, registry = exercise
    from simulator.cli.parser import parse
    registry.execute(parse("delete ltm virtual training_vip"), Context())
    assert completions(registry, "list ltm virtual ") == []


def test_list_inventory_and_monitor_parent(exercise):
    _, registry = exercise
    from simulator.cli.parser import parse
    pools = registry.execute(parse("list ltm pool"), Context())
    assert all(name in pools.text for name in ("training_pool", "training_second_pool", "third_pool"))
    registry.execute(parse('create ltm monitor https custom defaults-from https interval 5 timeout 16 send GET recv OK'), Context())
    result = registry.execute(parse("list ltm monitor"), Context())
    assert "ltm monitor https custom" in result.text


def test_json_scenario_deterministic_and_replay(exercise, tmp_path):
    repo, _ = exercise
    peer = load_scenario(tmp_path / "peer", EXAMPLE)
    from simulator.modules.ltm.runtime import advance
    for database in (repo, peer):
        with database.edit("appliance") as edit:
            advance(edit, seconds=10)
    with repo.read("appliance") as first, peer.read("appliance") as second:
        assert first.records() == second.records()
        assert first.runtime().pack() == second.runtime().pack()


@pytest.mark.parametrize("change", [
    {"version": 3}, {"seed": True}, {"health": [{"pool": "training_pool", "member": "missing", "healthy": True}]},
    {"events": [{"pool": "missing", "member": "web01:80", "at": 2, "healthy": False}]},
    {"events": [{"pool": "training_pool", "member": "web01:80", "at": -1, "healthy": False}]},
    {"commands": ["create ltm node good address 192.0.2.1", "invalid"]},
    {"unexpected": "field"},
])
def test_bad_scenario_never_publishes_partial_database(tmp_path, change):
    document = json.loads(EXAMPLE.read_text())
    document.update(change)
    path = tmp_path / "never-created"
    with pytest.raises(ValueError):
        prepare_scenario(path, document)
    assert not path.exists()


def test_preserve_existing_database_and_reject_duplicate_keys(tmp_path):
    target = tmp_path / "world"
    target.write_bytes(b"preserve")
    with pytest.raises(FileExistsError):
        load_scenario(target, EXAMPLE)
    assert target.read_bytes() == b"preserve"
    source = tmp_path / "bad.json"
    source.write_text('{"version":1,"version":2}')
    with pytest.raises(StateError, match="duplicate"):
        load_scenario(tmp_path / "new", source)


def test_post_object_options_and_prefixes(exercise):
    _, registry = exercise
    assert [item.text for item in completions(registry, "list ltm pool training_pool ")] == ["members"]
    assert [item.text for item in completions(registry, "list ltm pool training_pool m")] == ["members"]
    assert completions(registry, "list ltm pool training_pool members ") == []
    assert [item.text for item in completions(registry, "list pool training_pool m", Context(("ltm",)))] == ["members"]


def test_schema_options_values_and_nested_blocks(exercise):
    _, registry = exercise
    assert "interval" in [item.text for item in completions(registry, "create ltm monitor https custom ")]
    assert [item.text for item in completions(registry, "create ltm monitor https custom defaults-from ")] == ["https"]
    assert [item.text for item in completions(registry, "modify ltm pool training_pool members ")] == ["add", "delete", "modify", "replace-all-with"]
    assert [item.text for item in completions(registry, "modify ltm pool training_pool members modify { web01:80 { s")] == ["session", "state"]
    assert [item.text for item in completions(registry, "modify ltm pool training_pool members modify { web01:80 { session user-d")] == ["user-disabled"]
    assert [item.text for item in completions(registry, "create ltm virtual v source-address-translation { type ")] == ["automap", "snat"]


def test_pool_list_member_projection_is_executable(exercise):
    _, registry = exercise
    from simulator.cli.parser import parse
    result = registry.execute(parse("list ltm pool training_pool members"), Context())
    rendered = registry.renderer.render(result.view, result.profile).text
    assert "web01:80" in rendered and "web02:80" in rendered
    assert "load-balancing-mode" not in rendered


def test_modify_pool_and_member_identity_completion(exercise):
    _, registry = exercise
    assert [c.text for c in completions(registry, "modify ltm pool tr")] == ["training_pool", "training_second_pool"]
    assert [c.text for c in completions(registry, "modify ltm pool training_pool members modify ")] == ["{"]
    assert [c.text for c in completions(registry, "modify ltm pool training_pool members modify { ")] == ["web01:80", "web02:80"]
    assert [c.text for c in completions(registry, "modify ltm pool training_pool members modify { web02")] == ["web02:80"]
    assert [c.text for c in completions(registry, "modify ltm pool training_pool members modify { web02:80 ")] == ["{"]
    assert [c.text for c in completions(registry, "modify ltm pool training_pool members modify { web02:80 { ")] == ["session", "state"]
    assert [c.text for c in completions(registry, "modify ltm pool training_pool members modify { web02:80 { state ")] == ["user-down", "user-up"]


def test_member_completion_after_completed_member_block(exercise):
    _, registry = exercise
    prefix = "modify ltm pool training_pool members modify { web01:80 { session user-disabled } "
    assert [c.text for c in completions(registry, prefix)] == ["web02:80"]
