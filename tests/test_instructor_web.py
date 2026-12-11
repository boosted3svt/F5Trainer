from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode

import pytest

from simulator.instructor.app import Instructor
from simulator.training.scenario import load_scenario


@pytest.fixture
def console(tmp_path):
    library = Path(__file__).resolve().parents[1] / "scenarios"
    (tmp_path / "world").mkdir()
    app = Instructor(tmp_path, library, "testing")
    load_scenario(app.db, library / "failed-web-member.json")
    return app


def request(app, path="/", data=None, query=""):
    encoded = urlencode(dict(data, csrf=app.csrf)).encode() if data else b""
    response = []
    body = app({"PATH_INFO": path, "QUERY_STRING": query, "HTTP_AUTHORIZATION": app.auth.decode(),
                "REQUEST_METHOD": "POST" if data else "GET", "CONTENT_LENGTH": str(len(encoded)),
                "wsgi.input": BytesIO(encoded)}, lambda status, headers: response.append(status))
    return int(response[0][:3]), body[0].decode()


def test_author_and_launch(console):
    data = {"action": "author", "name": "custom", "document": '{"version":1,"commands":[]}'}
    assert request(console, data=dict(data, document='{"version":17}'))[0] == 400
    assert request(console, data=dict(data, name="../custom"))[0] == 400
    assert not console.scenarios().get("custom")
    assert request(console, data=data)[0] == 303
    assert request(console, data=data)[0] == 400
    assert "failed-web-member" in request(console)[1]
    assert request(console, data={"action": "launch", "scenario": "custom"})[0] == 303
    assert "training_pool" not in request(console)[1]
    assert "no grading rubric" in request(console, "/review")[1]


def test_scheduled_fault_and_checkpoint(console):
    target = '["/Common/training_pool", "web01:80"]'
    assert request(console, data={"action": "fault", "target": target, "at": 7})[0] == 303
    assert "At 7s · training_pool / web01:80 · unhealthy" in request(console)[1]
    assert request(console, data={"action": "checkpoint", "name": "before"})[0] == 303
    assert request(console, data={"action": "advance", "seconds": 9, "requests": 0, "pool": ""})[0] == 303
    assert "No pending events" in request(console)[1]
    assert request(console, data={"action": "restore", "checkpoint": "before"})[0] == 303
    assert "At 7s" in request(console)[1]
    assert request(console, data={"action": "restore", "checkpoint": "../world/exercise"})[0] == 400


def test_peer_controls(console):
    assert request(console, data={"action": "launch", "scenario": "ha-web"})[0] == 303
    assert request(console, query="peer=unknown")[0] == 400
    assert request(console, data={"action": "connected", "condition": "down"}, query="peer=bigip-b")[0] == 303
    assert "Current condition: down" in request(console, query="peer=bigip-a")[1]


def test_launch_resets_clock_and_rearms_events(console):
    import json
    from simulator.appliance import open_repository
    from simulator.modules.ltm.objects import key_for
    from simulator.modules.ltm.runtime import observations

    document = json.loads((console.library / "basic-web.json").read_text())
    document["events"][0]["at"] = 15
    assert request(console, data={"action": "author", "name": "timed",
                                 "document": json.dumps(document)})[0] == 303
    assert request(console, data={"action": "advance", "seconds": 60, "requests": 0, "pool": ""})[0] == 303
    assert request(console, "/scenarios", {"action": "launch", "scenario": "timed"})[0] == 303
    assert "0s</strong>" in request(console)[1]
    assert "At 15s" in request(console)[1]
    repo = open_repository(console.db)
    with repo.read("appliance") as view:
        assert view.runtime().clock == 0
        assert len(view.runtime().pending) == 1
    assert request(console, data={"action": "pause"})[0] == 303
    assert request(console, data={"action": "advance", "seconds": 14, "requests": 0, "pool": ""})[0] == 303
    assert "At 15s" in request(console)[1]
    pool = key_for("ltm.pool", "training_pool", ("Common",))
    with repo.read("appliance") as view:
        assert observations(view, pool)["members"]["web02:80"]["Status"]["Monitor Status"] == "up"
    assert request(console, data={"action": "advance", "seconds": 1, "requests": 0, "pool": ""})[0] == 303
    assert "No pending events" in request(console)[1]

    with repo.read("appliance") as view:
        assert observations(view, pool)["members"]["web02:80"]["Status"]["Monitor Status"] == "down"
    assert request(console, "/scenarios", {"action": "launch", "scenario": "timed"})[0] == 303
    with repo.read("appliance") as view:
        assert view.runtime().clock == 0
        assert len(view.runtime().pending) == 1
        assert observations(view, pool)["members"]["web02:80"]["Status"]["Monitor Status"] == "up"


def test_blocked_start_preserves_selection_for_retry(console):
    import fcntl
    from simulator.appliance import open_repository

    assert request(console, data={"action": "advance", "seconds": 60, "requests": 0, "pool": ""})[0] == 303
    with (console.db.parent / "session.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        status, body = request(console, "/scenarios", {"action": "launch", "scenario": "ha-web"})
        assert status == 400
        assert "Refreshing this page does not apply the change" in body
        assert '<option value="ha-web" selected>' in body
    assert "60s</strong>" in request(console)[1]
    assert request(console, "/scenarios", {"action": "launch", "scenario": "ha-web"})[0] == 303
    with open_repository(console.db).read("appliance") as view:
        assert view.runtime().clock == 0


def test_gui_targets_virtual_traffic(console):
    from simulator.appliance import open_repository
    from simulator.modules.ltm.objects import key_for
    from simulator.modules.ltm.runtime import observations

    assert 'name="virtual"' in request(console)[1]
    assert request(console, data={"action": "advance", "seconds": 2, "requests": 6,
                                 "virtual": "/Common/training_vip"})[0] == 303
    with open_repository(console.db).read("appliance") as view:
        data = observations(view, key_for("ltm.virtual", "training_vip", ("Common",)))
        assert data["Traffic"]["Packets In"] == "6"


def test_default_admin_login_and_packaged_controls(console):
    import base64
    app = Instructor(console.root, console.library)
    assert app.auth == b"Basic " + base64.b64encode(b"admin:admin")
    response = []
    body = app({"HTTP_AUTHORIZATION": "Basic " + base64.b64encode(b"instructor:admin").decode()},
               lambda status, headers: response.append(status))
    assert response == ["401 Unauthorized"]
    assert body
    status, script = request(app, "/controls.js")
    assert status == 200 and "vip.required" in script


def test_live_forms_and_inline_errors(console):
    assert request(console, data={"action":"traffic","virtual":"/Common/training_vip","rate":"4"})[0] == 303
    assert "4 requests / s" in request(console)[1]
    status, body = request(console, data={"action":"traffic","virtual":"","rate":"4"})
    assert status == 400
    assert 'data-live-panels' in body and 'id="submitted"' in body
    assert request(console, data={"action":"failure","kind":"member","pool":"training_pool",
                                 "member":"web01:80","behavior":"flap","down":"3","up":"2"})[0] == 303
    assert "Down 3s / healthy 2s" in request(console)[1]
    status, body = request(console, data={"action":"failure","kind":"member","pool":"training_pool",
                                        "member":"web01:80","behavior":"down"})
    assert status == 400 and "already has a fault" in body
    assert request(console, data={"action":"stop-fault","id":"1"})[0] == 303
    assert "Stopped" in request(console)[1]
    assert request(console, data={"action":"delete-fault","id":"1"})[0] == 303


def test_builder_save_start_and_blocked_publication(console):
    import fcntl
    import json

    draft={"name":"built","vip_name":"web","pool_name":"POOL-web","vip_ip":"198.51.100.10",
           "vip_port":80,"vip_protocol":"http","monitor_protocol":"http","monitor_host":"example.com",
           "monitor_uri":"/health","receive":"healthy","interval":5,"timeout":16,"lb_mode":"round-robin",
           "servers":[{"node":"web01","address":"192.0.2.10","port":80,"member_port":81,
                       "protocol":"http","hostnames":"example.com","routes":{"/health":"healthy"}}]}
    assert request(console,"/builder")[0]==200
    with (console.db.parent/"session.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_SH)
        status,body=request(console,"/builder",{"action":"wizard-start","draft":json.dumps(draft)})
        assert status==400 and "End the trainee SSH session" in body
        assert "built" not in console.scenarios()
    assert request(console,"/builder",{"action":"wizard-start","draft":json.dumps(draft)})[0]==303
    assert "built" in console.scenarios()
    assert "unavailable" in request(console)[1]
    draft["name"]="saved"
    assert request(console,"/builder",{"action":"wizard-save","draft":json.dumps(draft)})[0]==303


def test_delete_saved_scenario_confirmation_and_running_world_isolation(console):
    import fcntl
    from simulator.appliance import open_repository
    document = (console.library / "failed-web-member.json").read_text()
    assert request(console, "/scenarios", {"action": "author", "name": "saved-copy", "document": document})[0] == 303
    assert request(console, "/scenarios", {"action": "launch", "scenario": "saved-copy"})[0] == 303
    assert request(console, data={"action": "checkpoint", "name": "retained"})[0] == 303
    with open_repository(console.db).read("appliance") as view:
        before = view.runtime().pack(), view.records()
    status, body = request(console, "/scenarios", query="delete=saved-copy&template=saved-copy")
    assert status == 200 and 'id="delete-confirmation"' in body and "Confirm deletion" in body
    assert "saved-copy" in console.scenarios()  # GET is confirmation only.
    with (console.db.parent / "session.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_SH)
        assert request(console, "/scenarios", {"action": "delete-scenario", "scenario": "saved-copy"})[0] == 303
    assert "saved-copy" not in console.scenarios()
    assert request(console, "/scenarios", query="template=saved-copy")[0] == 200
    assert (console.checkpoints / "retained.sqlite").is_file()
    with open_repository(console.db).read("appliance") as view:
        assert (view.runtime().pack(), view.records()) == before


def test_scenario_deletion_rejects_bundled_paths_symlinks_and_repeated_requests(console, tmp_path):
    for name in ["basic-web", "absent", "../basic-web", "/tmp/outside"]:
        assert request(console, "/scenarios", {"action": "delete-scenario", "scenario": name})[0] == 400
    outside = tmp_path / "preserved.json"
    outside.write_text('{"version":1,"commands":[]}')
    (console.custom / "linked.json").symlink_to(outside)
    assert request(console, "/scenarios", {"action": "delete-scenario", "scenario": "linked"})[0] == 400
    assert outside.is_file() and (console.library / "basic-web.json").is_file()
    assert request(console, "/scenarios", query="delete=basic-web")[0] == 400


def test_completion_banner_and_fresh_start(console):
    from simulator.appliance import open_repository
    from simulator.cli.parser import parse
    from simulator.cli.peers import TraineeSession
    from simulator.cli.registry import Context
    from simulator.training import live
    repo = open_repository(console.db)
    live.tick(repo)
    session = TraineeSession(repo)
    for line in ["show ltm pool training_pool members", "modify ltm node web02 session user-disabled"]:
        session.registry.execute(parse(line), Context())
    for path in ["/", "/review", "/scenarios"]:
        status, body = request(console, path)
        assert status == 200 and "Exercise completed · 1s" in body and "All 2 objectives passed" in body
    assert "Resume exercise" not in request(console)[1]
    assert request(console, data={"action": "resume"})[0] == 400
    assert request(console, "/scenarios", {"action": "launch", "scenario": "failed-web-member"})[0] == 303
    body = request(console)[1]
    assert "Exercise completed" not in body and "0s</strong>" in body and "Exercise running" in body


def test_network_map_read_only_search_and_escaping(console):
    from simulator.appliance import open_repository
    repo = open_repository(console.db)
    with repo.read("appliance") as view:
        before = view.records(), view.runtime().pack(), view.revision
    status, body = request(console, "/network-map")
    assert status == 200 and '<h1>Network map</h1>' in body and "data-network-map" in body
    assert "Unassigned pools" in body and "training_second_pool" in body and "third_pool" in body
    status, body = request(console, "/network-map", query="search=web01")
    assert status == 200 and 'data-map-name="/Common/web01"' in body
    assert 'data-map-name="/Common/web02"' not in body
    assert 'data-map-kind="ltm.virtual"' in body
    assert 'data-map-name="/Common/training_second_pool"' in body  # Unassigned parent context.
    status, body = request(console, "/network-map", query=urlencode({"search": '"><script>alert(1)</script>'}))
    assert status == 200 and "No matching objects" in body and '<script>alert(1)</script>' not in body
    assert request(console, "/network-map", query=urlencode({"search": "a" * 257}))[0] == 400
    assert request(console, "/network-map", query="status=made-up")[0] == 400
    with repo.read("appliance") as view:
        assert (view.records(), view.runtime().pack(), view.revision) == before


def test_network_map_starts_empty_and_is_authenticated(console):
    assert request(console, "/scenarios", {"action": "author", "name": "empty-map", "document": '{"version":1,"commands":[]}'})[0] == 303
    assert request(console, "/scenarios", {"action": "launch", "scenario": "empty-map"})[0] == 303
    status, body = request(console, "/network-map")
    assert status == 200 and "No configured objects yet" in body
    result = []
    console({"PATH_INFO": "/network-map", "REQUEST_METHOD": "GET"}, lambda status, headers: result.append(status))
    assert result == ["401 Unauthorized"]
