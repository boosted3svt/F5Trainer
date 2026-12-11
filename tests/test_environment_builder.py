from dataclasses import replace
import itertools
import json
from pathlib import Path

import pytest

from simulator.appliance import open_repository, SCHEMA
from simulator.cli import bash
from simulator.cli.parser import parse, CommandError
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.shell import output
from simulator.diagnostics.curl import parse_curl
from simulator.engine.dependencies import DependencySchema
from simulator.engine.repository import Repository
from simulator.engine.state import StateError
from simulator.instructor.builder import build
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observations
from simulator.training import live
from simulator.training.scenario import prepare_scenario


def draft(protocol="http",port=80):
    return {"name":"builder-web","description":"Repair the web application","vip_name":"web",
            "pool_name":"POOL-web","vip_ip":"198.51.100.10","vip_port":80,"vip_protocol":protocol,
            "monitor_protocol":protocol,"monitor_host":"example.com","monitor_uri":"/health","receive":"healthy",
            "interval":5,"timeout":16,"lb_mode":"round-robin","rate":0,
            "servers":[{"node":"web01","address":"192.0.2.10","port":port,"member_port":port,
                        "protocol":protocol,"hostnames":"example.com","routes":{"/health":"healthy"}}]}


def run(repo,text):
    session=TraineeSession(repo)
    return output(bash.execute(text,session.registry,Context(shell="bash")),session.registry).text


def status(repo):
    with repo.read("appliance") as view:
        return observations(view,key_for("ltm.pool","POOL-web",("Common",)))["Status"]["Availability"]


def test_curl_flags_all_orders_and_clusters():
    url="https://192.0.2.10:80/health"
    units=[["-I"],["-v"],["-k"],["-H","Host: example.com "],[url]]
    for order in itertools.permutations(units):
        args=[arg for unit in order for arg in unit]
        request=parse_curl(args)
        assert request.url==url and request.method=="HEAD" and request.verbose and request.insecure
        assert request.headers=={"host":"example.com"}
    assert parse_curl(["-IvkH","Host: example.com",url])==parse_curl([url,"-H","Host: example.com","-Ivk"])


def test_http_environment_and_curl_host_uri_body(tmp_path):
    doc=build(draft())
    repo=prepare_scenario(tmp_path/"world",doc)
    assert status(repo)=="available"
    assert run(repo,'curl -H "Host: example.com" http://192.0.2.10/health')=="healthy"
    for command in ('curl -IvkH "Host: wrong.com" http://192.0.2.10/health',
                    'curl http://192.0.2.10/wrong -I -H "Host: example.com"'):
        assert "HTTP/1.1 404 Not Found" in run(repo,command)
    assert run(repo,'curl -H "Host: example.com" http://198.51.100.10/health')=="healthy"
    assert "Content-Length: 7" in run(repo,'tmsh run util curl http://192.0.2.10/health -Ivk -H "Host: example.com"')
    assert "Ltm::Monitor::HTTP" in run(repo,"tmsh show ltm monitor http MON-web")


def test_https_on_nonstandard_port_and_tls_flag(tmp_path):
    config=draft("https",80)
    config["servers"][0]["tls_trusted"]=False
    repo=prepare_scenario(tmp_path/"world",build(config))
    commands=[
        'curl -IvkH "Host: example.com " https://192.0.2.10:80/health',
        'curl -I -v -k -H "Host: example.com " https://192.0.2.10:80/health',
        'curl -H "Host: example.com " https://192.0.2.10:80/health -Ivk']
    outputs=[run(repo,command) for command in commands]
    assert outputs[0]==outputs[1]==outputs[2]
    assert "HTTP/1.1 200 OK" in outputs[0]
    assert "certificate verification failed" in run(repo,'curl -H "Host: example.com" https://192.0.2.10:80/health')
    assert "protocol does not match" in run(repo,'curl -H "Host: example.com" http://192.0.2.10:80/health')


def test_wrong_port_and_receive_configuration_are_repairable(tmp_path):
    config=draft()
    config["servers"][0]["member_port"]=81
    repo=prepare_scenario(tmp_path/"port",build(config))
    assert status(repo)=="unavailable"
    assert run(repo,'curl -H "Host: example.com" http://192.0.2.10/health')=="healthy"
    assert "connection refused" in run(repo,'curl -H "Host: example.com" http://192.0.2.10:81/health')
    run(repo,"tmsh modify ltm pool POOL-web members replace-all-with { web01:80 }")
    live.tick(repo)
    assert status(repo)=="available"
    config=draft()
    config["receive"]="missing string"
    repo=prepare_scenario(tmp_path/"receive",build(config))
    assert status(repo)=="unavailable"
    assert run(repo,'curl -H "Host: example.com" http://192.0.2.10/health')=="healthy"
    run(repo,'tmsh modify ltm monitor http MON-web recv "healthy"')
    for _ in range(5):
        live.tick(repo)
    assert status(repo)=="available"
    run(repo,'tmsh modify ltm monitor http MON-web recv "missing"')
    for _ in range(5):
        live.tick(repo)
    assert status(repo)=="available"  # timeout follows the first failed probe
    for _ in range(16):
        live.tick(repo)
    assert status(repo)=="unavailable"


def test_administrative_node_and_preloaded_live_faults(tmp_path):
    config=draft()
    config["servers"][0]["problem"]="offline"
    repo=prepare_scenario(tmp_path/"admin",build(config))
    assert status(repo)=="unavailable"
    assert run(repo,'curl -H "Host: example.com" http://192.0.2.10/health')=="healthy"
    run(repo,"tmsh modify ltm node web01 state user-up session user-enabled")
    assert status(repo)=="available"
    config=draft()
    config["servers"][0].update(problem="member-flap",down=2,up=2)
    config["rate"]=3
    repo=prepare_scenario(tmp_path/"live",build(config))
    assert status(repo)=="unavailable"
    live.tick(repo);live.tick(repo)
    assert status(repo)=="available"
    assert "service is unavailable" not in run(repo,'curl -H "Host: example.com" http://192.0.2.10/health')


def test_monitor_family_dependencies_and_legacy_upgrade(tmp_path):
    class LegacySchema(DependencySchema):
        def signature(self):
            return json.dumps([row[:6] for row in json.loads(super().signature())],separators=(",",":"))
    rules=[replace(rule,alternatives=()) for kind in ("ltm.pool","ltm.node","ltm.virtual","ltm.monitor.https")
           for rule in SCHEMA.rules(kind)]
    legacy=Repository(tmp_path/"legacy",dependencies=LegacySchema("appliance-network-v2",rules))
    from simulator.training.scenario import apply_commands
    apply_commands(legacy,"appliance",[
        "create ltm node old_node address 192.0.2.44",
        'create ltm monitor https old_monitor defaults-from https interval 5 timeout 16 send "GET /" recv "OK"',
        "create ltm pool old_pool monitor old_monitor members add { old_node:443 }"])
    run(legacy,"tmsh save sys ucs legacy")
    legacy.checkpoint(tmp_path/"old-checkpoint")
    upgraded=open_repository(legacy.path)
    assert upgraded.schema.profile=="appliance-network-v3"
    upgraded.restore_checkpoint(tmp_path/"old-checkpoint")
    assert "old_node:443" in run(upgraded,"tmsh list ltm pool old_pool")
    run(upgraded,"tmsh load sys ucs legacy")
    assert "old_monitor" in run(upgraded,"tmsh list ltm monitor https old_monitor")
    repo=prepare_scenario(tmp_path/"world",build(draft()))
    with pytest.raises(CommandError):
        run(repo,"tmsh delete ltm monitor http MON-web")
    with pytest.raises(CommandError):
        run(repo,'tmsh create ltm monitor https MON-web defaults-from https interval 5 timeout 16 send "GET /" recv "OK"')
    run(repo,"tmsh save sys ucs current")
    run(repo,"tmsh load sys ucs current")


def test_bad_environment_does_not_publish_scenario(tmp_path):
    doc=build(draft())
    doc["environment"]["servers"][0]["protocol"]="ftp"
    with pytest.raises(StateError):
        prepare_scenario(tmp_path/"bad",doc)
    assert not (tmp_path/"bad").exists()


def test_native_style_ltm_log_format_and_recovery(tmp_path):
    repo=prepare_scenario(tmp_path/"world",build(draft()))
    live.configure(repo,"appliance",{"action":"failure","kind":"node","node":"web01","behavior":"down"})
    down=run(repo,"cat /var/log/ltm")
    assert "notice mcpd[0]:" in down and "monitor status down." in down
    assert "01010028:3: No members available for pool /Common/POOL-web" in down
    assert "SIM-VIP: Virtual /Common/web availability changed" in down
    assert '"event":' not in down
    live.configure(repo,"appliance",{"action":"stop-fault","id":"1"})
    up=run(repo,"cat /var/log/ltm")
    assert "01010221:5: Pool /Common/POOL-web now has available members" in up
    assert run(repo,"tail -n 2 /var/log/ltm").splitlines()==up.splitlines()[-2:]


def test_explicit_fault_input_still_blocks_service_with_environment(tmp_path):
    from simulator.training.control import inject
    repo=prepare_scenario(tmp_path/"world",build(draft()))
    inject(repo,pool="POOL-web",member="web01:80",healthy=False)
    assert "service is unavailable" in run(repo,'curl -H "Host: example.com" http://192.0.2.10/health')
    inject(repo,pool="POOL-web",member="web01:80",healthy=True)
    assert run(repo,'curl -H "Host: example.com" http://192.0.2.10/health')=="healthy"
