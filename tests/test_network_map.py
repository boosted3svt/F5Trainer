import json
from pathlib import Path

import pytest

from simulator.cli.parser import parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.instructor.network_map import classify, filtered, name_matches, project
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observe
from simulator.training import live
from simulator.training.scenario import prepare_scenario


@pytest.fixture
def repo(tmp_path):
    doc = {"version": 1, "commands": [
        "create ltm node web01 address 192.0.2.10",
        "create ltm node secureweb01 address 192.0.2.11",
        "create ltm node web012 address 192.0.2.12",
        "create ltm node orphan address 192.0.2.13",
        "create ltm node unused address 192.0.2.14",
        "create ltm pool shared monitor http members add { web01:80 secureweb01:80 web012:80 }",
        "create ltm pool unassigned monitor http members add { orphan:80 }",
        "create ltm pool empty members add { orphan:80 }",
        "modify ltm pool empty members delete { orphan:80 }",
        "create ltm rule attached { when HTTP_REQUEST { } }",
        "create ltm rule unattached { when HTTP_REQUEST { } }",
        "create ltm virtual vip_a destination 198.51.100.10:80 profiles add { tcp http } pool shared rules { attached } source-address-translation { type automap }",
        "create ltm virtual vip_b destination 198.51.100.11:80 profiles add { tcp http } pool shared source-address-translation { type automap }",
    ], "health": [
        {"pool": "shared", "member": "web01:80", "healthy": True},
        {"pool": "shared", "member": "secureweb01:80", "healthy": False},
        {"pool": "shared", "member": "web012:80", "healthy": None},
        {"pool": "unassigned", "member": "orphan:80", "healthy": True},
    ]}
    return prepare_scenario(tmp_path / "world", doc)


def snapshot(repo):
    with repo.read("appliance") as view:
        return project(view)


def flatten(groups):
    def children(item):
        yield item
        for child in item["children"]:
            yield from children(child)
    return [item for _, roots in groups for root in roots for item in children(root)]


def command(repo, text, device=None):
    TraineeSession(repo, device).registry.execute(parse(text), Context())


@pytest.mark.parametrize("pattern,expected", [
    ("web01", {"web01"}), ("*web01", {"web01", "secureweb01"}),
    ("web01*", {"web01", "web012"}), ("*web01*", {"web01", "secureweb01", "web012"}),
    ("/Common/web01", {"web01"}), ("WEB01", set()), ("web0?", set()), ("web0[12]", set()),
])
def test_exact_wildcard_search_and_qualified_names_keep_vip_context(repo, pattern, expected):
    groups, _ = snapshot(repo)
    result = filtered(groups, pattern)
    names = {item["name"] for item in flatten(result) if item["kind"] == "ltm.node"}
    assert names == expected
    assert {item["name"] for item in flatten(result) if item["kind"] == "ltm.virtual"} == ({"vip_a", "vip_b"} if expected else set())
    assert not any(item["name"] == "unassigned" for item in flatten(result))


@pytest.mark.parametrize("name,pattern,expected", [
    ("a?b", "a?b", True), ("acb", "a?b", False), ("a[bc]", "a[bc]", True),
    ("abc", "a[bc]", False), ("web01", "**web**01**", True),
    ("web01", "web*2", False), ("", "*", True), ("web01", "*", True),
])
def test_only_asterisk_has_wildcard_semantics(name, pattern, expected):
    assert name_matches(name, pattern) is expected


def test_blank_inventory_includes_all_records_members_unassigned_and_shared_paths(repo):
    groups, flat = snapshot(repo)
    result = filtered(groups)
    shown = {item["id"] for item in flatten(result)}
    assert shown == set(flat)
    with repo.read("appliance") as view:
        assert len(flat) == len(view.records()) + 4  # Four configured pool members.
    sections = dict(result)
    assert {item["name"] for item in sections["Unassigned pools"]} == {"unassigned", "empty"}
    assert {item["name"] for item in sections["Unassigned nodes"]} == {"unused"}
    assert {item["name"] for item in sections["Unassigned iRules"]} == {"unattached"}
    vips = sections["Virtual servers"]
    assert all(item["children"][0]["name"] == "shared" for item in vips)
    assert [child["kind"] for child in vips[0]["children"]] == ["ltm.pool", "ltm.rule"]
    for vip in vips:
        assert all(member["kind"] == "ltm.pool-member" and member["children"][0]["kind"] == "ltm.node"
                   for member in vip["children"][0]["children"])


def test_parent_search_expands_its_members_and_type_status_filters_keep_ancestors(repo):
    groups, _ = snapshot(repo)
    pool = filtered(groups, "shared")
    assert {item["name"] for item in flatten(pool) if item["kind"] == "ltm.pool-member"} == {"web01:80", "secureweb01:80", "web012:80"}
    failed = filtered(groups, kind="ltm.pool-member", status="unavailable")
    assert {item["name"] for item in flatten(failed) if item["kind"] == "ltm.pool-member"} == {"secureweb01:80"}
    assert {item["name"] for item in flatten(failed) if item["kind"] == "ltm.virtual"} == {"vip_a", "vip_b"}
    attached = filtered(groups, "attached")
    assert any(item["name"] == "attached" for item in flatten(attached))
    assert not any(item["kind"] == "ltm.pool" for item in flatten(attached))


@pytest.mark.parametrize("properties,status,inherited,color,shape", [
    ({}, {"Availability": "available"}, False, "green", "circle"),
    ({}, {"Availability": "unknown"}, False, "blue", "square"),
    ({}, {"Availability": "offline"}, False, "red", "diamond"),
    ({"session": "user-disabled"}, {"Availability": "available"}, False, "black", "circle"),
    ({"session": "user-disabled"}, {"Availability": "offline"}, False, "black", "diamond"),
    ({"state": "user-down"}, {"Availability": "unknown"}, False, "black", "diamond"),
    ({"session": "user-disabled"}, {"Availability": "unknown"}, False, "black", "square"),
    ({}, {"Availability": "offline", "Monitor Status": "up"}, True, "gray", "circle"),
    ({}, {"Availability": "unknown", "Monitor Status": "unchecked"}, True, "gray", "square"),
    ({}, {"Availability": "offline", "Monitor Status": "down"}, True, "gray", "triangle"),
])
def test_owner_supplied_status_color_and_shape_combinations(properties, status, inherited, color, shape):
    icon = classify(properties, status, inherited=inherited)
    assert (icon["color"], icon["shape"]) == (color, shape)


def test_live_changes_parent_disable_recovery_and_read_only_projection(repo):
    with repo.edit("appliance") as edit:
        observe(edit, key_for("ltm.node", "web01", ("Common",)), healthy=True)
    groups, flat = snapshot(repo)
    assert next(item for item in flat.values() if item["name"] == "web01:80")["icon"]["color"] == "green"
    command(repo, "modify ltm node web01 session user-disabled state user-down")
    _, flat = snapshot(repo)
    assert next(item for item in flat.values() if item["name"] == "web01")["icon"]["color"] == "black"
    assert next(item for item in flat.values() if item["name"] == "web01:80")["icon"]["color"] == "gray"
    # An enabled unknown member keeps the pool available while remaining unknown itself.
    assert next(item for item in flat.values() if item["name"] == "shared")["icon"]["color"] == "green"
    live.configure(repo, "appliance", {"action": "failure", "kind": "member", "pool": "unassigned", "member": "orphan:80", "behavior": "down"})
    _, flat = snapshot(repo)
    assert next(item for item in flat.values() if item["name"] == "orphan:80")["icon"]["color"] == "red"
    live.configure(repo, "appliance", {"action": "stop-fault", "id": "1"})
    command(repo, "modify ltm node web01 session user-enabled state user-up")
    _, flat = snapshot(repo)
    assert next(item for item in flat.values() if item["name"] == "orphan:80")["icon"]["color"] == "green"
    with repo.read("appliance") as view:
        before = view.records(), view.runtime().pack(), view.revision
        for _ in range(3):
            project(view)
        assert (view.records(), view.runtime().pack(), view.revision) == before


def test_health_and_disabled_dependency_propagate_to_pool_and_vips(repo):
    command(repo, "modify ltm pool shared members modify { web01:80 { session user-disabled } web012:80 { state user-down } }")
    _, flat = snapshot(repo)
    assert all(item["icon"]["color"] == "gray" for item in flat.values() if item["kind"] in ("ltm.pool", "ltm.virtual") and item["name"] in ("shared", "vip_a", "vip_b"))
    command(repo, "modify ltm pool shared members modify { web01:80 { session user-enabled } web012:80 { state user-up } }")
    live.configure(repo, "appliance", {"action": "failure", "kind": "member", "pool": "shared", "member": "web01:80", "behavior": "down"})
    # Resolve the third, previously unknown member down as well.
    with repo.edit("appliance") as edit:
        observe(edit, key_for("ltm.pool", "shared", ("Common",)), member="web012:80", healthy=False)
    _, flat = snapshot(repo)
    assert all(item["icon"]["color"] == "red" for item in flat.values() if item["name"] in ("shared", "vip_a", "vip_b"))


def test_peer_bound_map_and_future_object_inventory(tmp_path):
    path = Path(__file__).resolve().parents[1] / "scenarios/ha-web.json"
    repo = prepare_scenario(tmp_path / "pair", json.loads(path.read_text()))
    command(repo, "create ltm node a_only address 192.0.2.55", "bigip-a")
    command(repo, "create ltm profile tcp future_profile defaults-from tcp", "bigip-b")
    with repo.read("appliance") as view:
        _, primary = project(view)
    with repo.read("peer") as view:
        _, secondary = project(view)
    assert any(item["name"] == "a_only" for item in primary.values())
    assert not any(item["name"] == "a_only" for item in secondary.values())
    assert any(item["name"] == "future_profile" for item in secondary.values())
    assert not any(item["name"] == "future_profile" for item in primary.values())


def test_enabled_unknown_member_keeps_pool_and_vip_healthy_and_receives_workload(tmp_path):
    from simulator.modules.ltm.runtime import advance, observations
    repo = prepare_scenario(tmp_path / "unknown", {"version": 1, "commands": [
        "create ltm pool unknown_pool members add { 192.0.2.70:80 }",
        "create ltm virtual unknown_vip destination 198.51.100.70:80 profiles add { tcp http } pool unknown_pool source-address-translation { type automap }",
    ]})
    pool = key_for("ltm.pool", "unknown_pool", ("Common",))
    vip = key_for("ltm.virtual", "unknown_vip", ("Common",))
    with repo.read("appliance") as view:
        assert observations(view, pool)["Status"]["Availability"] == "available"
        assert observations(view, vip)["Status"]["Availability"] == "available"
        assert observations(view, pool)["members"]["192.0.2.70:80"]["Status"]["Availability"] == "unknown"
    _, flat = snapshot(repo)
    assert next(item for item in flat.values() if item["kind"] == "ltm.pool-member")["icon"]["color"] == "blue"
    assert all(item["icon"]["color"] == "green" for item in flat.values() if item["kind"] in ("ltm.pool", "ltm.virtual"))
    with repo.edit("appliance") as edit:
        advance(edit, seconds=1, requests=4, pool=pool, virtual=vip)
    with repo.read("appliance") as view:
        assert observations(view, vip)["Traffic"]["Packets In"] == "4"
    command(repo, "modify ltm pool unknown_pool members modify { 192.0.2.70:80 { session user-disabled } }")
    with repo.read("appliance") as view:
        assert observations(view, pool)["Status"]["Availability"] == "unavailable"
        assert observations(view, vip)["Status"]["Availability"] == "unavailable"
    _, flat = snapshot(repo)
    icon = next(item for item in flat.values() if item["kind"] == "ltm.pool-member")["icon"]
    assert (icon["color"], icon["shape"]) == ("black", "square")
