"""Exercise the normal trainee registry and instructor controls together."""
import json
from pathlib import Path

import pytest

from simulator.appliance import open_repository
from simulator.cli.parser import parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.shell import output
from simulator.training import control
from simulator.training.scenario import prepare_scenario


SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"
PAIR = {
    "devices": ["bigip-a", "bigip-b"],
    "device_group": "web-ha",
    "traffic_group": "traffic-group-1",
    "owner": "bigip-a",
    "start_peer": "bigip-a",
}
ROUTE = "create net route app_route network 203.0.113.0/24 gw 192.0.2.254"
VIP = "show ltm virtual training_vip"
POOL = "show ltm pool training_pool members"


def trainee(repo, *commands, name=None):
    session = TraineeSession(repo, name)
    context = Context()
    replies = []
    for command in commands:
        registry = session.registry
        reply = output(registry.execute(parse(command), context), registry)
        assert not reply.error, reply.text
        replies.append(reply.text)
    return replies


def network_pair(path):
    document = json.loads((SCENARIOS / "missing-backend-route.json").read_text())
    document["ha"] = PAIR
    return prepare_scenario(path, document)


def test_routes_and_faults_stay_local_through_sync_failover_and_checkpoint_replay(tmp_path):
    repo = network_pair(tmp_path / "exercise")
    start = tmp_path / "start"
    repo.checkpoint(start)

    def play(world):
        first = trainee(world, ROUTE, "modify ltm node app01 description used-by-both",
                        "run cm config-sync to-group web-ha", VIP)
        assert "Availability : unavailable" in first[-1]
        control.step(world, seconds=0)
        assert "Availability : available" in trainee(world, VIP)[0]
        peer = trainee(world, "simulator peer bigip-b", "list ltm node app01", VIP, "show cm sync-status")
        assert "used-by-both" in peer[1]
        assert "Availability : unavailable" in peer[2]
        assert "In Sync" in peer[3]

        trainee(world, "run sys failover standby")
        trainee(world, ROUTE, name="bigip-b")
        control.inject(world, pool="training_pool", member="app01:80", healthy=False, at=2)
        control.step(world, seconds=3, requests=9, pool="training_pool", appliance="peer")
        a = trainee(world, POOL)[0]
        b, owner = trainee(world, POOL, "show cm traffic-group", name="bigip-b")
        assert "Availability : unavailable" in a and "Monitor Status : down" in a
        assert "Availability : available" in b and "Total Requests : 9" in b
        assert "Active device: bigip-b" in owner
        review_a = control.report(world, "review")
        review_b = control.report(world, "review", appliance="peer")
        assert not review_a["grade"]["passed"] and review_b["grade"]["passed"]
        assert any(event["clock"] == 2 and event["event"] == "health" for event in review_a["events"])
        return a, b, owner, review_a, review_b

    expected = play(repo)
    reopened = open_repository(repo.path)
    reopened.restore_checkpoint(start)
    assert play(reopened) == expected


@pytest.mark.parametrize(("save", "load"), [
    ("save sys config", "load sys config"),
    ("save sys ucs baseline", "load sys ucs baseline"),
])
def test_config_restore_retires_observations_from_replaced_monitor(tmp_path, save, load):
    repo = network_pair(tmp_path / "exercise")
    trainee(repo, ROUTE,
            'create ltm monitor https health defaults-from https interval 5 timeout 16 send "GET /" recv ORIGINAL',
            "modify ltm pool training_pool monitor health", "run cm config-sync to-group web-ha", save)
    trainee(repo, 'modify ltm monitor https health recv REPLACEMENT')
    control.probe_response(repo, pool="training_pool", member="app01:80", response="REPLACEMENT")
    assert "Monitor Status : up" in trainee(repo, POOL)[0]
    control.inject(repo, pool="training_pool", member="app01:80", healthy=False, at=10)
    before = control.report(repo, "status")
    _, listing = trainee(repo, load, "list ltm monitor https health")
    assert 'recv "ORIGINAL"' in listing
    assert "Monitor Status : unchecked" in trainee(repo, POOL)[0]
    assert "In Sync" in trainee(repo, "show cm sync-status", name="bigip-b")[0]
    after = control.report(repo, "status")
    assert after["simulation_time"] == before["simulation_time"]
    assert after["pending"] == before["pending"]


def test_diagnostics_use_current_scope_and_eligible_unknown_member_health(tmp_path):
    repo = open_repository(tmp_path / "exercise")
    _, _, _, _, _, _, result = trainee(
        repo, "create ltm pool common members add { 192.0.2.1:80 }",
        "create ltm virtual common destination 198.51.100.10:80 profiles add { tcp http } pool common source-address-translation { type automap }",
        "create auth partition Tenant", "cd /Tenant",
        "create ltm pool tenant members add { 192.0.2.2:80 }",
        "create ltm virtual tenant destination 198.51.100.10:80 profiles add { tcp http } pool tenant source-address-translation { type automap }",
        "run util curl http://198.51.100.10",
    )
    payload = json.loads(result.splitlines()[1])
    assert payload["matches"] == [{"object": "/Tenant/tenant", "availability": "available"}]
    assert payload["result"] == "available"
