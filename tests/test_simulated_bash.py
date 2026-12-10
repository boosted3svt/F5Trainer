import json
from io import StringIO
from pathlib import Path

import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.completion import CompleteEvent

from simulator.appliance import open_repository
from simulator.cli import bash
from simulator.cli.parser import CommandError, parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.shell import SessionCompleter, replay
from simulator.training import live
from simulator.training.scenario import prepare_scenario


@pytest.fixture
def repo(tmp_path):
    doc = json.loads((Path(__file__).resolve().parents[1]/"scenarios/basic-web.json").read_text())
    doc["events"] = []
    return prepare_scenario(tmp_path/"world",doc)


def diagnostic(repo,command,scope=("Common",),device=None):
    session = TraineeSession(repo,device)
    result = bash.execute(command,session.registry,Context(scope=scope,shell="bash"))
    return json.loads(result.text.splitlines()[1])


def configure(repo,kind,target):
    values = {"node":target} if kind=="node" else {"pool":"training_pool","member":target}
    live.configure(repo,"appliance",dict(action="failure",kind=kind,behavior="flap",down="2",up="2",**values))


def test_node_fault_blocks_both_tools_and_recovers(repo):
    assert diagnostic(repo,"ping web01")["result"] == "available"
    assert diagnostic(repo,"ping -c 4 web01")["successful_echoes"] == 4
    assert diagnostic(repo,"curl http://192.0.2.10")["result"] == "available"
    configure(repo,"node","web01")
    assert diagnostic(repo,"ping -c 1 192.0.2.10")["result"] == "unavailable"
    assert diagnostic(repo,"curl http://web01")["result"] == "unavailable"
    live.tick(repo)
    live.tick(repo)
    assert diagnostic(repo,"ping web01")["result"] == "available"
    assert diagnostic(repo,"curl http://web01")["result"] == "available"


def test_member_fault_blocks_service_but_not_ping_or_other_port(repo):
    configure(repo,"member","web02:80")
    assert diagnostic(repo,"ping web02")["result"] == "available"
    assert diagnostic(repo,"curl http://192.0.2.11:80")["result"] == "unavailable"
    assert diagnostic(repo,"curl https://192.0.2.11:443")["result"] == "unknown"
    assert diagnostic(repo,"curl http://198.51.100.10")["result"] == "available"
    live.configure(repo,"appliance",{"action":"stop-fault","id":"1"})
    assert diagnostic(repo,"curl http://web02")["result"] == "available"


def test_virtual_logs_include_cascade_and_recovery_and_survive_reopen(repo):
    configure(repo,"node","web01")
    configure(repo,"node","web02")
    with repo.read("appliance") as view:
        events = view.runtime().facts["ltm-log"]["appliance"]
        transitions = [entry for entry in events if entry["event"]=="status-transition"]
        assert {"ltm.node","ltm.pool-member","ltm.pool","ltm.virtual"} <= {e["kind"] for e in transitions}
        assert any(e["kind"]=="ltm.virtual" and e["current"]["Availability"]=="unavailable" for e in transitions)
    live.configure(repo,"appliance",{"action":"stop-fault","id":"1"})
    session = TraineeSession(open_repository(repo.path))
    context = Context(shell="bash")
    all_logs = bash.execute("cat /var/log/ltm",session.registry,context).text
    assert '"Availability": "available"' in all_logs
    tail = bash.execute("tail -n 2 /var/log/ltm",session.registry,context).text
    assert len(tail.splitlines()) == 3
    assert tail.splitlines()[1:] == all_logs.splitlines()[-2:]


def test_mode_switching_replay_and_canonical_tmsh(repo):
    session = TraineeSession(repo)
    out,err = StringIO(),StringIO()
    code = replay(["run util bash","ping web01","tmsh list ltm pool training_pool","tmsh exit",
                   "cat /var/log/ltm","exit","list ltm node web01","exit"],
                  session.registry,out,err,peers=session)
    assert code == 0,err.getvalue()
    assert "Simulator bash environment" in out.getvalue()
    assert '"result": "available"' in out.getvalue()
    assert "ltm node web01" in out.getvalue()
    context = Context()
    session.registry.execute(parse("run util bash"),context)
    assert context.shell == "bash"
    bash.execute("tmsh",session.registry,context)
    assert context.shell == "tmsh"


@pytest.mark.parametrize("source",[
    "cat /etc/shadow","cat /data/instructor/password","python -c bad",
    "bash -c id","ping 192.0.2.10; id","cat /var/log/ltm | cat",
    "curl $(id)","cat /var/log/ltm > /tmp/x","tail -n -1 /var/log/ltm",
    "curl file:///etc/passwd","curl -o x http://192.0.2.10",
])
def test_shell_never_calls_host_or_network(repo,monkeypatch,source):
    import socket
    import subprocess
    def forbidden(*args,**kwargs):
        raise AssertionError("host execution or probing")
    monkeypatch.setattr(socket,"socket",forbidden)
    monkeypatch.setattr(subprocess,"Popen",forbidden)
    session = TraineeSession(repo)
    with pytest.raises(CommandError):
        bash.execute(source,session.registry,Context(shell="bash"))


def test_completion_for_bash_files_targets_and_tmsh_prefix(repo):
    session = TraineeSession(repo)
    context = Context(shell="bash")
    completer = SessionCompleter(session.registry,context)
    def choices(text):
        return [c.text for c in completer.get_completions(Document(text),CompleteEvent())]
    assert "cat" in choices("")
    assert choices("cat /var/log/l") == ["/var/log/ltm"]
    assert "web01" in choices("ping web")
    assert "192.0.2.10" in choices("ping 192")
    assert "training_pool" in choices("tmsh list ltm pool train")
    assert "bash" in choices("tmsh run util b")


def test_diagnostics_read_current_state_without_changing_clock(repo):
    session = TraineeSession(repo)
    with repo.read("appliance") as view:
        before = view.runtime().pack()
    for command in ("ping web01","curl http://web01","cat /var/log/ltm","tail /var/log/audit"):
        bash.execute(command,session.registry,Context(shell="bash"))
    with repo.read("appliance") as view:
        assert view.runtime().pack() == before


def test_tmsh_wrapper_preserves_literal_quoting(repo):
    session = TraineeSession(repo)
    bash.execute("tmsh modify ltm node web01 description 'literal $value'",session.registry,Context(shell="bash"))
    with repo.read("appliance") as view:
        node = next(key for key in view.keys() if key.kind=="ltm.node" and key.name=="web01")
        assert view.get(node)["description"].value == "literal $value"
