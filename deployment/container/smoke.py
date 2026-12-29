"""Exercise the published ports and data volume of a disposable trainer container."""
import base64
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import select
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode


def run(*args):
    return subprocess.check_output(args, text=True).strip()


class TraineeSSH(subprocess.Popen):
    def __exit__(self, kind, value, traceback):
        # Surface failed assertions/timeouts instead of waiting indefinitely
        # for a still-interactive SSH client during context-manager cleanup.
        if kind is not None and self.poll() is None:
            try:
                self.kill()
            except ProcessLookupError:
                pass
        return super().__exit__(kind, value, traceback)


class Deployment:
    def __init__(self, image, tmp):
        self.image = image
        self.tmp = Path(tmp)
        self.name = "trainer-test-" + secrets.token_hex(5)
        self.volume = self.name + "-data"
        self.key = self.tmp / "key"
        run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", self.key)

    def start(self):
        run("docker", "create", "--name", self.name, "-v", self.volume + ":/data",
            "-p", "127.0.0.1::22", "-p", "127.0.0.1::8080", self.image)
        run("docker", "cp", str(self.key) + ".pub", self.name + ":/run/secrets/trainee.pub")
        run("docker", "start", self.name)
        self.web_port = self.port(8080)
        self.ssh_port = self.port(22)
        self.wait_for_web()
        self.auth = "Basic " + base64.b64encode(b"admin:admin").decode()

    def wait_for_web(self):
        deadline = time.monotonic() + 30
        while True:
            try:
                if self.http("/")[0] == 401:
                    break
            except OSError:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("Instructor console did not become ready")
            time.sleep(.2)

    def port(self, port):
        return int(run("docker", "port", self.name, str(port)).rsplit(":", 1)[1])

    def http(self, path, auth=False, data=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.web_port, timeout=5)
        headers = {"Authorization": self.auth} if auth else {}
        try:
            conn.request("POST" if data else "GET", path, urlencode(data) if data else None, headers)
            response = conn.getresponse()
            return response.status, response.read().decode()
        finally:
            conn.close()

    def act(self, path, **data):
        status, body = self.http(path, True)
        assert status == 200, body
        token = re.search(r'name="csrf" value="([^"]+)"', body)[1]
        return self.http(path, True, dict(data, csrf=token))

    def connect(self, known=False, askpass=None, term="dumb"):
        env = dict(os.environ, TERM=term)
        auth = ["-oBatchMode=yes", "-i", str(self.key)]
        if askpass:
            env.update(SSH_ASKPASS=str(askpass), SSH_ASKPASS_REQUIRE="force", DISPLAY=":0")
            auth = ["-oPreferredAuthentications=password", "-oNumberOfPasswordPrompts=1"]
        return TraineeSSH(
            ["ssh", "-F", "/dev/null", "-tt", *auth, "-oIdentitiesOnly=yes",
             "-oHostKeyAlias=f5trainer-test", "-oUserKnownHostsFile=" + str(self.tmp / "known"),
             "-oStrictHostKeyChecking=" + ("yes" if known else "accept-new"),
             "-p", str(self.ssh_port), "f5trainee@127.0.0.1"],
            env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def until(process, expected):
    collected = b""
    answered_cpr = 0
    end = time.monotonic() + 20
    while expected not in collected:
        if not select.select([process.stdout], [], [], max(0, end - time.monotonic()))[0]:
            raise RuntimeError("SSH timeout: " + repr(collected))
        chunk = os.read(process.stdout.fileno(), 65536)
        if not chunk:
            raise RuntimeError("SSH disconnected: " + repr(collected))
        collected += chunk
        # This pipe-driven SSH client emulates the terminal's cursor report.
        # Leaving CPR unanswered makes prompt-toolkit display a confirmation
        # prompt that can consume the unfinished-input test on slower runners.
        queries = collected.count(b"\x1b[6n")
        if queries > answered_cpr:
            process.stdin.write(b"\x1b[1;1R" * (queries - answered_cpr))
            process.stdin.flush()
            answered_cpr = queries
    return collected


def command(process, line, expected):
    process.stdin.write(line.encode() + b"\n")
    process.stdin.flush()
    return until(process, expected)


def smoke(lab):
    lab.start()
    for page in ("exercise", "network-map", "scenarios", "checkpoints", "review"):
        assert lab.http("/" + page, True)[0] == 200, page
    assert lab.http("/", True, {"action": "advance"})[0] == 403
    assert lab.act("/exercise", action="pause")[0] == 303
    assert lab.act("/checkpoints", action="checkpoint", name="original")[0] == 303
    assert lab.act("/scenarios", action="launch", scenario="ha-web")[0] == 303
    with lab.connect() as trainee:
        until(trainee, b"(tmos)#")
        command(trainee, "simulator peer bigip-b", b"Simulator viewpoint: bigip-b")
        command(trainee, "list ltm pool web_pool", b"members {")
        status, body = lab.act("/checkpoints", action="restore", checkpoint="original")
        assert status == 400 and "End the trainee SSH session" in body, body
        command(trainee, "exit", b"closed")
    assert lab.act("/checkpoints", action="restore", checkpoint="original")[0] == 303
    with lab.connect(known=True) as trainee:
        until(trainee, b"(tmos)#")
        command(trainee, "create ltm node ssh_check address 192.0.2.75", b"(tmos)#")
        command(trainee, "list ltm node ssh_check", b"address 192.0.2.75")
        command(trainee, "modify ltm virtual training_vip profiles add { serverssl }", b"(tmos)#")
        command(trainee, "list ltm virtual training_vip", b"serverssl")
        command(trainee, "modify ltm virtual training_vip profiles delete { /Common/serverssl }", b"(tmos)#")
        status, network_map = lab.http("/network-map?search=ssh_check", True)
        assert status == 200 and 'data-map-name="/Common/ssh_check"' in network_map
        assert 'data-map-kind="ltm.virtual"' not in network_map  # Unassigned node remains visible.
        status, network_map = lab.http("/network-map?search=web01", True)
        assert status == 200 and 'data-map-kind="ltm.virtual"' in network_map and 'data-map-name="/Common/web01:80"' in network_map
        assert lab.act("/exercise", action="advance", seconds="7", requests="6", virtual="/Common/training_vip")[0] == 303
        command(trainee, "show ltm virtual training_vip", b"Packets In : 6")
        shown = command(trainee, "show ltm pool training_pool members",
                        b"Reason : Pool member has been marked down by a monitor")
        assert b"Reason : Pool member has been marked down by a monitor" in shown, shown
        assert b"Simulator:" not in shown, shown
        command(trainee, "run util bash", b"Simulator bash environment")
        command(trainee, "pi\t -c 1 web01", b'"result": "available"')
        command(trainee, "curl http://192.0.2.10", b'"result": "available"')
        command(trainee, "cat /var/log/l\t", b"monitor status")
        command(trainee, "tail -n 2 /var/log/audit", b"Simulator synthetic event log")
        command(trainee, "tmsh show ltm virtual training_vip", b"Packets In : 6")
        command(trainee, "exit", b"(tmos)#")
        command(trainee, "exit", b"closed")
    assert "ssh_check" in lab.http("/review", True)[1]
    auth = lab.auth
    run("docker", "rm", "-f", lab.name)
    lab.start()
    assert lab.auth == auth and "Exercise paused" in lab.http("/", True)[1]
    with lab.connect(known=True) as trainee:
        until(trainee, b"(tmos)#")
        command(trainee, "list ltm node ssh_check", b"address 192.0.2.75")
        command(trainee, "exit", b"closed")
    print("Passed SSH auto-launch, instructor controls, session guard and volume replacement.")


def live_summary(lab):
    code = """import json
from simulator.appliance import open_repository
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observations
repo = open_repository('/data/world/exercise.sqlite')
with repo.read('appliance') as view:
    state = view.runtime()
    vip = observations(view, key_for('ltm.virtual','training_vip',('Common',)))
    pool = observations(view, key_for('ltm.pool','training_pool',('Common',)))
    cfg = state.facts['instructor-live']
    print(json.dumps({'clock':state.clock, 'packets':vip['Traffic']['Packets In'],
                      'monitor':pool['members']['web01:80']['Status']['Monitor Status'],
                      'streams':cfg['streams'], 'faults':cfg['faults']}))
"""
    return json.loads(run("docker","exec",lab.name,"python","-I","-c",code))


def live_smoke(lab):
    duplicate = subprocess.run(["docker","exec",lab.name,"python","-I","-m",
                                "simulator.instructor.scheduler"],capture_output=True,timeout=10)
    assert duplicate.returncode != 0, "Duplicate scheduler acquired the world"
    assert lab.act("/exercise", action="traffic", virtual="/Common/training_vip",rate="3")[0] == 303
    assert lab.act("/exercise", action="failure", kind="member",pool="/Common/training_pool",
                   member="web01:80",behavior="flap",down="1",up="2")[0] == 303
    before = live_summary(lab)
    assert lab.act("/exercise", action="resume")[0] == 303
    deadline = time.monotonic() + 15
    while True:
        current = live_summary(lab)
        if current["clock"] >= before["clock"] + 3 and int(current["packets"]) > int(before["packets"]):
            break
        if time.monotonic() > deadline:
            raise RuntimeError("Background traffic and clock did not progress")
        time.sleep(.3)
    assert lab.act("/exercise", action="pause")[0] == 303
    paused = live_summary(lab)
    time.sleep(1.5)
    assert live_summary(lab) == paused
    assert lab.act("/exercise", action="stop-fault",id="1")[0] == 303
    assert live_summary(lab)["monitor"] == "up"
    assert lab.act("/exercise", action="failure", kind="node",node="/Common/web01",behavior="down")[0] == 303
    status, network_map = lab.http("/network-map?search=web01", True)
    assert status == 200 and 'data-map-status="inherited"' in network_map and 'data-map-status="unavailable"' in network_map
    with lab.connect(known=True) as trainee:
        until(trainee,b"(tmos)#")
        command(trainee,"run util bash",b"Simulator bash environment")
        command(trainee,"ping web01",b'"result": "unavailable"')
        command(trainee,"curl http://192.0.2.10",b'"result": "unavailable"')
        assert lab.act("/exercise",action="stop-fault",id="2")[0] == 303
        command(trainee,"ping web01",b'"result": "available"')
        command(trainee,"curl http://192.0.2.10",b'"result": "available"')
        command(trainee,"cat /var/log/ltm",b"monitor status")
        command(trainee,"exit",b"(tmos)#")
        command(trainee,"exit",b"closed")
    persisted = live_summary(lab)
    run("docker","rm","-f",lab.name)
    lab.start()
    assert live_summary(lab) == persisted
    print("Passed background traffic/fault progression without browser or SSH, pause and persisted live controls.")


def simulation_controls_smoke(lab):
    assert lab.act("/exercise", action="pause")[0] == 303
    with lab.connect(known=True, term="xterm-256color") as trainee:
        until(trainee, b"(PAUSED)(/)(tmos)#")
        # GUI changes must redraw an idle prompt without losing unfinished input.
        trainee.stdin.write(b"list ltm node web")
        trainee.stdin.flush()
        assert lab.act("/exercise", action="resume")[0] == 303
        until(trainee, b"RUNNING")
        assert lab.act("/exercise", action="pause")[0] == 303
        until(trainee, b"PAUSED")
        command(trainee, "01", b"address 192.0.2.10")
        command(trainee, "simr\t", b"(RUNNING)(/)(tmos)#")
        assert "Exercise running" in lab.http("/exercise", True)[1]
        command(trainee, "run util bash", b"[RUNNING] ~ $")
        command(trainee, "simp\t", b"Simulator paused.")
        assert "Exercise paused" in lab.http("/exercise", True)[1]
        command(trainee, "simrun", b"Simulator running.")
        command(trainee, "exit", b"(RUNNING)(/)(tmos)#")
        command(trainee, "simpause", b"(PAUSED)(/)(tmos)#")
        command(trainee, "exit", b"closed")
    print("Passed CLI/GUI pause controls, live idle prompt refresh, preserved input and both-shell completion.")


def completion_and_library_smoke(lab):
    source = Path(__file__).resolve().parents[2] / "scenarios/failed-web-member.json"
    assert lab.act("/scenarios", action="author", name="completion-check", document=source.read_text())[0] == 303
    assert lab.act("/scenarios", action="launch", scenario="completion-check")[0] == 303
    assert lab.act("/exercise", action="traffic", virtual="training_vip", rate="3")[0] == 303
    assert lab.act("/exercise", action="failure", kind="member", pool="training_pool",
                   member="web01:80", behavior="flap", down="1", up="2")[0] == 303
    with lab.connect(known=True) as trainee:
        until(trainee, b"(tmos)#")
        command(trainee, "show ltm pool training_pool members", b"(tmos)#")
        command(trainee, "modify ltm node web02 session user-disabled", b"(tmos)#")
        assert "Exercise completed" in lab.http("/review", True)[1]
        finished = live_summary(lab)
        time.sleep(1.5)
        assert live_summary(lab) == finished
        status, body = lab.http("/scenarios?delete=completion-check", True)
        assert status == 200 and "Confirm deletion" in body
        assert lab.http("/scenarios", True, {"action": "delete-scenario", "scenario": "completion-check"})[0] == 403
        assert lab.act("/scenarios", action="delete-scenario", scenario="completion-check")[0] == 303
        assert 'value="completion-check"' not in lab.http("/scenarios", True)[1]
        assert live_summary(lab) == finished
        command(trainee, "exit", b"closed")
    run("docker", "rm", "-f", lab.name)
    lab.start()
    assert "Exercise completed" in lab.http("/review", True)[1]
    assert live_summary(lab) == finished
    assert lab.act("/exercise", action="resume")[0] == 400
    assert lab.act("/scenarios", action="launch", scenario="failed-web-member")[0] == 303
    assert "Exercise completed" not in lab.http("/review", True)[1]
    print("Passed SSH objective completion, frozen background runtime, saved-scenario deletion, completed restart persistence and fresh attempt.")


def aged_traffic_smoke(lab):
    assert lab.act("/exercise", action="pause")[0] == 303
    seed = """from simulator.appliance import open_repository
repo = open_repository('/data/world/exercise.sqlite')
with repo.edit('appliance') as edit:
    state = edit.runtime()
    state.clock = 36000
    state.facts['ltm-log']['appliance'] = [dict(sequence=i+1, clock=i, event='workload', completed=1000) for i in range(20000)]
    edit.set_runtime(state, changed=[])
"""
    run("docker", "exec", "--user", "instructor", lab.name, "python", "-I", "-c", seed)
    run("docker", "rm", "-f", lab.name)
    lab.start()  # Startup must repair legacy growth before opening either service.
    assert live_summary(lab)["clock"] == 36000
    assert lab.act("/exercise", action="traffic", virtual="training_vip", rate="1000")[0] == 303
    assert lab.act("/exercise", action="resume")[0] == 303
    before = live_summary(lab)
    with lab.connect(known=True) as trainee:
        until(trainee, b"(tmos)#")
        for i in range(12):
            assert lab.http("/network-map", True)[0] == 200
            assert lab.http("/review", True)[0] == 200
            command(trainee, "modify ltm node web01 description sustained_" + str(i), b"(tmos)#")
        command(trainee, "list ltm node web01", b"sustained_11")
        command(trainee, "exit", b"closed")
    deadline = time.monotonic() + 15
    while live_summary(lab)["clock"] < before["clock"] + 3:
        if time.monotonic() > deadline:
            raise RuntimeError("Aged exercise stopped progressing under concurrent SSH/HTTP")
        time.sleep(.2)
    assert lab.act("/exercise", action="pause")[0] == 303
    frozen = live_summary(lab)
    assert int(frozen["packets"]) >= int(before["packets"]) + 3000
    inspect = """import json
from simulator.appliance import open_repository
repo = open_repository('/data/world/exercise.sqlite')
with repo.read('appliance') as view:
    state = view.runtime()
    print(json.dumps([len(state.facts.get(bucket,{}).get('appliance',[])) for bucket in ('ltm-log','workload-log')]))
"""
    assert all(size <= 200 for size in json.loads(run("docker", "exec", "--user", "instructor", lab.name, "python", "-I", "-c", inspect)))
    run("docker", "rm", "-f", lab.name)
    lab.start()
    assert live_summary(lab) == frozen
    print("Passed aged-runtime repair, bounded logs, WAL permissions and sustained concurrent SSH/web traffic with restart persistence.")


def password_compose(lab):
    secret = lab.tmp / "trainee_password.txt"
    secret.touch(mode=0o600)
    secret.write_text(secrets.token_urlsafe(24) + "\n")
    answer = lab.tmp / "askpass"
    answer.write_text('#!/bin/sh\ncat "$(dirname "$0")/trainee_password.txt"\n')
    answer.chmod(0o700)
    env = dict(os.environ, TRAINEE_PASSWORD_FILE=str(secret), F5TRAINER_IMAGE=lab.image,
               SSH_BIND="127.0.0.1", SSH_PORT="0", INSTRUCTOR_BIND="127.0.0.1",
               INSTRUCTOR_PORT="0", F5TRAINER_VOLUME=lab.volume)
    compose = ["docker", "compose", "-p", lab.name, "-f",
               str(Path(__file__).resolve().parents[2] / "compose.yaml")]

    def invoke(*args):
        return subprocess.check_output([*compose, *args], env=env, text=True).strip()

    try:
        invoke("up", "-d", "--pull", "never")
        lab.ssh_port = int(invoke("port", "f5trainer", "22").rsplit(":", 1)[1])
        lab.web_port = int(invoke("port", "f5trainer", "8080").rsplit(":", 1)[1])
        lab.wait_for_web()
        # The earlier key-mode test used its own disposable host identity.
        (lab.tmp / "known").unlink(missing_ok=True)
        with lab.connect(askpass=answer) as trainee:
            until(trainee, b"(tmos)#")
            command(trainee, "list ltm pool training_pool", b"web01:80")
            command(trainee, "exit", b"closed")
        wrong = lab.tmp / "wrong-password"
        wrong.write_text("#!/bin/sh\necho incorrect-password\n")
        wrong.chmod(0o700)
        for askpass in (None, wrong):
            with lab.connect(known=True, askpass=askpass) as trainee:
                output, _ = trainee.communicate(timeout=10)
                assert trainee.returncode != 0 and b"Permission denied" in output, output
        print("Passed password-only Compose login, restricted prompt and mapped web port.")
    finally:
        invoke("down", "--volumes")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        lab = Deployment(sys.argv[1], directory)
        try:
            smoke(lab)
            live_smoke(lab)
            simulation_controls_smoke(lab)
            completion_and_library_smoke(lab)
            aged_traffic_smoke(lab)
        finally:
            subprocess.run(["docker", "rm", "-f", lab.name], stdout=subprocess.DEVNULL)
            subprocess.run(["docker", "volume", "rm", lab.volume], stdout=subprocess.DEVNULL)

        password_compose(lab)
