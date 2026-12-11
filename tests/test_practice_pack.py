import json
from pathlib import Path
import re

import pytest

from simulator.cli.parser import parse, CommandError
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.shell import output
from simulator.engine.state import ObjectKey, StateError
from simulator.training import control, live
from simulator.training.scenario import prepare_scenario, load_scenario

SCENARIOS=Path(__file__).resolve().parents[1]/"scenarios"
FILES=sorted(SCENARIOS.glob("practice-*.json"))
GUIDE=(SCENARIOS/"PRACTICE_GUIDE.md").read_text()
FENCE=chr(96)*3
SOLUTIONS={name:block.strip().splitlines() for name,block in re.findall(
    r"## (practice-[^\n]+)\n.*?### Reference solution\n\n"+FENCE+r"tmsh\n(.*?)\n"+FENCE,GUIDE,re.S)}


def command(session,line):
    result=output(session.registry.execute(parse(line),Context()),session.registry)
    assert not result.error,result.text


@pytest.mark.parametrize("source",FILES,ids=lambda p:p.stem)
def test_practice_scenarios_can_be_completed_with_reference_solutions(tmp_path,source):
    repo=load_scenario(tmp_path/"world",source)
    assert not control.report(repo,"grade")["passed"]
    session=TraineeSession(repo)
    for line in SOLUTIONS[source.stem]:
        if source.stem=="practice-03-new-deployment":
            line=line.replace("profiles add { tcp http }","profiles add { http tcp }")
        command(session,line)
    for _ in range(6):
        live.tick(repo)
    grade=control.report(repo,"grade")
    assert grade["passed"],[objective for objective in grade["objectives"] if not objective["passed"]]
    assert all(objective["description"] for objective in grade["objectives"])


def test_future_objectives_require_explicit_opt_in(tmp_path):
    document=json.loads((SCENARIOS/"practice-03-new-deployment.json").read_text())
    document["objectives"][0].pop("allow_missing")
    with pytest.raises(StateError,match="missing"):
        prepare_scenario(tmp_path/"invalid",document)
    assert not (tmp_path/"invalid").exists()


def test_destination_edit_preserves_shared_addresses_and_rolls_back_invalid_pool(tmp_path):
    repo=load_scenario(tmp_path/"world",SCENARIOS/"practice-06-correct-vip-address.json")
    session=TraineeSession(repo)
    command(session,"create ltm virtual shared destination 198.51.100.69:81 profiles add { tcp http } pool web_pool source-address-translation { type automap }")
    command(session,"modify ltm virtual web_vip destination 198.51.100.61:80")
    old=ObjectKey(("Common",),"ltm.virtual-address","198.51.100.69")
    new=ObjectKey(("Common",),"ltm.virtual-address","198.51.100.61")
    with repo.read("appliance") as view:
        assert old in set(view.keys()) and new in set(view.keys())
        before=view.records()
    with pytest.raises(CommandError):
        command(session,"modify ltm virtual web_vip destination 198.51.100.62:80 pool absent")
    with repo.read("appliance") as view:
        assert view.records()==before
    command(session,"delete ltm virtual shared")
    with repo.read("appliance") as view:
        assert old not in set(view.keys()) and new in set(view.keys())
