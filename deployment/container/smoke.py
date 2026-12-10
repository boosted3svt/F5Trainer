"""Exercise the published ports and data volume of a disposable trainer container."""
import base64
import http.client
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
        deadline = time.monotonic() + 30
        while True:
            try:
                if self.http("/")[0] == 401:
                    break
            except OSError:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError(run("docker", "logs", self.name))
            time.sleep(.2)
        password = run("docker", "exec", self.name, "cat", "/data/instructor/password")
        self.auth = "Basic " + base64.b64encode(("instructor:" + password).encode()).decode()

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

    def connect(self, known=False):
        return subprocess.Popen(
            ["ssh", "-F", "/dev/null", "-tt", "-oBatchMode=yes", "-oIdentitiesOnly=yes",
             "-oHostKeyAlias=f5trainer-test", "-oUserKnownHostsFile=" + str(self.tmp / "known"),
             "-oStrictHostKeyChecking=" + ("yes" if known else "accept-new"),
             "-p", str(self.ssh_port), "-i", str(self.key), "f5trainee@127.0.0.1"],
            env=dict(os.environ, TERM="dumb"), stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def until(process, expected):
    collected = b""
    end = time.monotonic() + 20
    while expected not in collected:
        if not select.select([process.stdout], [], [], max(0, end - time.monotonic()))[0]:
            raise RuntimeError("SSH timeout: " + repr(collected))
        chunk = os.read(process.stdout.fileno(), 65536)
        if not chunk:
            raise RuntimeError("SSH disconnected: " + repr(collected))
        collected += chunk


def command(process, line, expected):
    process.stdin.write(line.encode() + b"\n")
    process.stdin.flush()
    until(process, expected)


def smoke(lab):
    lab.start()
    for page in ("exercise", "scenarios", "checkpoints", "review"):
        assert lab.http("/" + page, True)[0] == 200, page
    assert lab.http("/", True, {"action": "advance"})[0] == 403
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
        assert lab.act("/exercise", action="advance", seconds="7", requests="0", pool="")[0] == 303
        command(trainee, "exit", b"closed")
    assert "ssh_check" in lab.http("/review", True)[1]
    auth = lab.auth
    run("docker", "rm", "-f", lab.name)
    lab.start()
    assert lab.auth == auth and "7s" in lab.http("/", True)[1]
    with lab.connect(known=True) as trainee:
        until(trainee, b"(tmos)#")
        command(trainee, "list ltm node ssh_check", b"address 192.0.2.75")
        command(trainee, "exit", b"closed")
    print("Passed SSH auto-launch, instructor controls, session guard and volume replacement.")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        lab = Deployment(sys.argv[1], directory)
        try:
            smoke(lab)
        finally:
            subprocess.run(["docker", "rm", "-f", lab.name], stdout=subprocess.DEVNULL)
            subprocess.run(["docker", "volume", "rm", lab.volume], stdout=subprocess.DEVNULL)
