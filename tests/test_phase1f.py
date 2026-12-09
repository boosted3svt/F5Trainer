import json
from io import StringIO
from pathlib import Path

import pytest

from simulator.cli.shell import build_registry, replay
from simulator.engine.repository import Repository
from simulator.engine.state import ObjectKey, Property
from simulator.modules.ltm.views import register

REFERENCE = Path(__file__).parents[1] / "fixtures/ltm/owner-example-001.json"


@pytest.fixture
def exercise(tmp_path):
    data = json.loads(REFERENCE.read_text())
    repo = Repository(tmp_path / "exercise.sqlite")
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        observations = {}
        for kind in ("node", "pool"):
            resource = data[kind]
            key = ObjectKey(("Common",), "ltm." + kind, resource["name"])
            edit.create(key, {name: Property(value) for name, value in resource["configuration"].items()})
            observations[key.pack()] = {name: value for name, value in resource.items()
                                        if name in ("Status", "Traffic", "members")}
        state.facts["ltm-observations"] = {"appliance": observations}
        edit.set_runtime(state)
    registry = build_registry()
    register(registry, repo)
    return repo, registry


def run(registry, commands):
    out, err = StringIO(), StringIO()
    status = replay(commands, registry, out, err)
    return status, out.getvalue(), err.getvalue()


def test_configuration_and_operational_views(exercise):
    repo, registry = exercise
    status, out, err = run(registry, ["list ltm node web_node_01", "show ltm node web_node_01",
                                     "list ltm pool web_app_pool"])
    assert status == 0 and not err
    assert 'description "Primary Web Server 01"' in out
    assert "Ltm::Node: web_node_01 (10.10.20.11)" in out
    assert "Reason : Node address is available" in out
    assert "Total Requests : 112.5K" in out
    assert "members {\n        web_node_01:443 {" in out
    assert "load-balancing-mode least-connections-member" in out
    with repo.read("appliance") as view:
        assert view.revision == 1


def test_pool_members_switch_and_traffic_section(exercise):
    _, registry = exercise
    status, summary, _ = run(registry, ["show ltm pool web_app_pool"])
    assert status == 0
    assert "Ltm::Pool Member:" not in summary
    _, details, _ = run(registry, ["show ltm pool web_app_pool members"])
    assert details.startswith(summary)
    assert details.count("Ltm::Pool Member:") == 2
    member = details.split("Ltm::Pool Member: web_node_02:443")[1]
    assert "Total Requests" not in member.split("Traffic")[0]
    assert "Total Requests : 112.6K" in member.split("Traffic")[1]
    assert "Current Sessions : 9" in member.split("Traffic")[1]


def test_edit_and_observation_are_read_from_persistence(exercise):
    repo, _ = exercise
    key = ObjectKey(("Common",), "ltm.node", "web_node_01")
    with repo.edit("appliance") as edit:
        props = edit.get(key)
        props["description"] = Property("Instructor revision")
        edit.replace(key, props)
        state = edit.runtime()
        state.facts["ltm-observations"]["appliance"][key.pack()]["Traffic"]["Current Connections"] = "13"
        edit.set_runtime(state)
    registry = build_registry()
    register(registry, Repository(repo.path))
    status, out, err = run(registry, ["cd ltm", "list node web_node_01", "show node web_node_01"])
    assert not status and not err
    assert 'description "Instructor revision"' in out
    assert "Current Connections : 13" in out


@pytest.mark.parametrize("command", ["show ltm node missing", "show ltm node web_node_01 members"])
def test_unsupported_inputs_fail_without_mutation(exercise, command):
    repo, registry = exercise
    with repo.read("appliance") as view:
        before = view.records(), view.runtime().pack(), view.revision
    status, _, err = run(registry, [command])
    assert status == 1 and "Simulator error" in err
    with repo.read("appliance") as view:
        assert before == (view.records(), view.runtime().pack(), view.revision)


def test_missing_observations_report_unknown(exercise):
    repo, registry = exercise
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        state.facts.clear()
        edit.set_runtime(state)
    status, out, err = run(registry, ["show ltm node web_node_01", "pwd"])
    assert status == 0 and "Availability : unknown" in out and not err


def test_tmos17_template_orders_status_and_labels_server_side_traffic(exercise):
    _, registry = exercise
    status, out, err = run(registry, ["show ltm pool web_app_pool members"])
    assert status == 0 and not err
    pool, member = out.split("Ltm::Pool Member:", 1)
    assert "Traffic                    ServerSide" in pool
    assert pool.index("Current Active Members : 2") < pool.index("Available Members : 2")
    assert pool.index("Total Requests : 225.1K") < pool.index("Traffic")
    assert member.index("Status") < member.index("Monitor Status : up") < member.index("Traffic")
    assert member.index("Traffic") < member.index("Total Requests : 112.5K")
