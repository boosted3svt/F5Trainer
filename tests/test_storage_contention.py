from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import StringIO
import json
import multiprocessing
from pathlib import Path
import sqlite3
import threading
import time

import pytest

from simulator.appliance import open_repository
from simulator.cli import shell
from simulator.cli.parser import parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.engine.events import LOG_LIMIT, record
from simulator.engine.state import StorageBusy
from simulator.instructor.app import Instructor
from simulator.instructor import scheduler
from simulator.training import control, live
from simulator.training.scenario import load_scenario, prepare_scenario
from test_instructor_web import request

SCENARIOS = Path(__file__).resolve().parents[1] / "scenarios"


def runtime(repo):
    with repo.read("appliance") as view:
        return view.runtime()


@pytest.fixture
def repo(tmp_path):
    doc = json.loads((SCENARIOS / "basic-web.json").read_text())
    doc["events"] = []
    return prepare_scenario(tmp_path / "exercise.sqlite", doc)


def test_reader_does_not_block_writer_commit_and_keeps_consistent_snapshot(repo):
    with closing(sqlite3.connect(repo.path)) as sql:
        assert sql.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    with ThreadPoolExecutor(max_workers=1) as workers:
        with repo.read("appliance") as reader:
            assert reader.runtime().clock == 0
            def write():
                with repo.edit("appliance") as edit:
                    state = edit.runtime()
                    state.clock = 7
                    edit.set_runtime(state, changed=[])
            future = workers.submit(write)
            future.result(timeout=2)
            assert reader.runtime().clock == 0
    assert runtime(repo).clock == 7


def test_opening_repository_for_web_does_not_reserve_a_write_lock(repo):
    with repo.edit("appliance") as writer:
        state = writer.runtime()
        state.clock = 5
        writer.set_runtime(state, changed=[])
        other = open_repository(repo.path)
        assert runtime(other).clock == 0
    assert runtime(other).clock == 5


@pytest.mark.parametrize("source", ["modify ltm node web01 description rejected", "}"])
def test_interactive_busy_and_audit_failure_return_to_prompt(repo, source, monkeypatch, capsys):
    session = TraineeSession(repo)
    repo.lock_timeout = .02
    lock = sqlite3.connect(repo.path, isolation_level=None)
    lock.execute("BEGIN IMMEDIATE")
    calls = []
    class Prompts:
        def __init__(self, **_):
            pass
        def prompt(self, prompt):
            calls.append(prompt)
            if len(calls) == 1:
                return source
            lock.rollback()
            return "list ltm node web01" if len(calls) == 2 else "exit"
    monkeypatch.setattr(shell, "PromptSession", Prompts)
    try:
        assert shell.interactive(session.registry) == 0
    finally:
        lock.close()
    result = capsys.readouterr()
    assert len(calls) == 3
    assert "storage is busy" in result.err and "Traceback" not in result.err
    assert "address 192.0.2.10" in result.out and "description rejected" not in result.out


def test_replay_busy_command_is_atomic_and_next_command_succeeds(repo):
    session = TraineeSession(repo)
    repo.lock_timeout = .02
    with closing(sqlite3.connect(repo.path, isolation_level=None)) as lock:
        lock.execute("BEGIN IMMEDIATE")
        def lines():
            yield "modify ltm node web01 description rejected"
            lock.rollback()
            yield "list ltm node web01"
        out, err = StringIO(), StringIO()
        assert shell.replay(lines(), session.registry, out, err) == 1
    assert "storage is busy" in err.getvalue() and "Traceback" not in err.getvalue()
    assert "address 192.0.2.10" in out.getvalue() and "rejected" not in out.getvalue()


def test_operational_rotation_does_not_lose_health_to_traffic_or_reduce_counters(repo):
    state = runtime(repo)
    for i in range(500):
        record(state, "appliance", "health", member=str(i), healthy=True)
    last_sequence = state.facts["ltm-log"]["appliance"][-1]["sequence"]
    for i in range(1000):
        record(state, "appliance", "workload", completed=1000)
    assert len(state.facts["ltm-log"]["appliance"]) == LOG_LIMIT
    assert len(state.facts["workload-log"]["appliance"]) == LOG_LIMIT
    assert state.facts["ltm-log"]["appliance"][-1]["sequence"] == last_sequence
    record(state, "appliance", "health", member="newest", healthy=False)
    assert state.facts["ltm-log"]["appliance"][-1]["sequence"] == last_sequence + 1
    assert len({entry["sequence"] for entry in state.facts["ltm-log"]["appliance"]}) == LOG_LIMIT


def test_legacy_large_runtime_is_compacted_preserving_progress_and_checkpoint(tmp_path):
    repo = load_scenario(tmp_path / "exercise", SCENARIOS / "failed-web-member.json")
    session = TraineeSession(repo)
    session.registry.execute(parse("show ltm pool training_pool members"), Context())
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        state.clock = 12000
        state.facts["ltm-counters"] = {"kept": {"total": 123456}}
        state.facts["ltm-log"]["appliance"] = [dict(sequence=i+1, clock=i, event="workload" if i % 2 else "legacy", marker=i) for i in range(12000)]
        edit.set_runtime(state, changed=[])
    before = runtime(repo)
    with repo.read("appliance") as view:
        records = view.records()
    repo.checkpoint(tmp_path / "old-checkpoint")
    live.initialize(repo)
    state = runtime(repo)
    assert len(state.facts["ltm-log"]["appliance"]) == LOG_LIMIT
    assert len(state.facts["workload-log"]["appliance"]) == LOG_LIMIT
    assert state.clock == before.clock and state.pending == before.pending
    assert state.generator.getstate() == before.generator.getstate()
    for name in before.facts.keys() - {"ltm-log"}:
        assert state.facts[name] == before.facts[name]
    with repo.read("appliance") as view:
        assert view.records() == records
    assert control.report(repo, "grade")["objectives"][0]["passed"]
    repo.checkpoint(tmp_path / "new-checkpoint")
    repo.restore_checkpoint(tmp_path / "old-checkpoint")
    assert len(runtime(repo).facts["ltm-log"]["appliance"]) == 12000
    live.initialize(repo)
    assert len(runtime(repo).facts["ltm-log"]["appliance"]) == LOG_LIMIT
    repo.restore_checkpoint(tmp_path / "new-checkpoint")
    assert runtime(repo).facts["workload-log"] == state.facts["workload-log"]


def test_scheduler_retries_busy_and_slow_ticks_do_not_create_a_backlog(tmp_path, monkeypatch):
    root = tmp_path / "world"
    root.mkdir()
    repo = load_scenario(root / "exercise.sqlite", SCENARIOS / "basic-web.json")
    ticks, starts, times = [], [], [0.0]
    stopped = threading.Event()
    original = live.tick
    def pause(seconds):
        times[0] += seconds
    def tick(repo):
        starts.append(times[0])
        if len(starts) == 1:
            raise StorageBusy("test lock")
        if len(starts) == 2:
            times[0] += 2.5
        original(repo)
        ticks.append(runtime(repo).clock)
        if len(ticks) == 2:
            stopped.set()
    monkeypatch.setattr(scheduler.time, "sleep", pause)
    monkeypatch.setattr(scheduler.time, "monotonic", lambda: times[0])
    monkeypatch.setattr(live, "tick", tick)
    scheduler.run(root, stopped.is_set)
    assert ticks == [1, 2]
    assert starts[1] - starts[0] >= 1
    assert starts[2] - starts[1] >= 3.5  # 2.5s work, followed by a fresh 1s interval.


def traffic_process(path, ready, result):
    try:
        repo = open_repository(path)
        ready.set()
        for _ in range(100):
            live.tick(repo)
            time.sleep(.003)
        result.put(None)
    except BaseException as error:
        result.put(repr(error))


def test_concurrent_web_cli_and_traffic_remain_responsive_after_aged_restore(tmp_path):
    root = tmp_path
    (root / "world").mkdir()
    document = json.loads((SCENARIOS / "basic-web.json").read_text())
    document["events"] = []
    app = Instructor(root, SCENARIOS)
    repo = prepare_scenario(app.db, document)
    live.configure(repo, "appliance", dict(action="traffic", virtual="training_vip", rate="1000"))
    with repo.edit("appliance") as edit:
        state = edit.runtime()
        state.facts["ltm-log"]["appliance"] = [dict(sequence=i+1, clock=i, event="workload", completed=1000) for i in range(20000)]
        edit.set_runtime(state, changed=[])
    live.initialize(repo)
    ready, result = multiprocessing.Event(), multiprocessing.Queue()
    worker = multiprocessing.Process(target=traffic_process, args=(repo.path, ready, result))
    worker.start()
    try:
        assert ready.wait(5)
        session = TraineeSession(repo)
        for i in range(12):
            status, body = request(app, "/network-map")
            assert status == 200 and "data-network-map" in body
            session.registry.execute(parse(f"modify ltm node web01 description concurrent_{i}"), Context())
        worker.join(20)
        assert not worker.is_alive()
        assert result.get(timeout=1) is None
    finally:
        if worker.is_alive():
            worker.terminate()
            worker.join(5)
    state = runtime(repo)
    assert state.clock == 100
    assert len(state.facts["workload-log"]["appliance"]) == LOG_LIMIT
    from simulator.modules.ltm.objects import key_for
    from simulator.modules.ltm.runtime import observations
    with repo.read("appliance") as view:
        vip = key_for("ltm.virtual", "training_vip", ("Common",))
        assert observations(view, vip)["Traffic"]["Packets In"] == "100000"
        assert view.get(key_for("ltm.node", "web01", ("Common",)))["description"].value == "concurrent_11"
