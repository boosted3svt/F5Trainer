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
