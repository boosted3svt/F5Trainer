import json
from pathlib import Path

import pytest
from prompt_toolkit.document import Document

from simulator.cli import bash
from simulator.cli.parser import CommandError, parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.shell import SessionCompleter
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observations
from simulator.training import live
from simulator.training.scenario import prepare_scenario, load_scenario

SCENARIOS=Path(__file__).parents[1]/'scenarios'


def run(session,line):
    return session.registry.execute(parse(line),Context())


def curl(session,line):
    return bash.execute(line,session.registry,Context(shell='bash')).text


def records(repo):
    with repo.read('appliance') as view:
        return view.records()


@pytest.fixture
def session(tmp_path):
    return TraineeSession(load_scenario(tmp_path/'world',SCENARIOS/'basic-web.json'))


def test_in_place_backend_tls_migration_preserves_vip_identity_and_counter_state(tmp_path):
    doc={'version':2,'id':'tls-migration','commands':[
        'create ltm node web address 192.0.2.20',
        'create ltm monitor http old defaults-from http interval 5 timeout 16 send "GET /health HTTP/1.1\\r\\nHost: app.example.com\\r\\n\\r\\n" recv ready',
        'create ltm pool p monitor old members add { web:80 }',
        'create ltm virtual v destination 198.51.100.20:80 profiles add { tcp http } pool p source-address-translation { type automap }'],
        'environment':{'servers':[{'name':'web','address':'192.0.2.20','port':8443,'protocol':'https','hostnames':['app.example.com'],'routes':{'/health':'ready'}}]}}
    repo=prepare_scenario(tmp_path/'world',doc);s=TraineeSession(repo)
    run(s,'create ltm monitor https new defaults-from https interval 5 timeout 16 send "GET /health HTTP/1.1\\r\\nHost: app.example.com\\r\\n\\r\\n" recv ready')
    run(s,'modify ltm pool p members replace-all-with { web:8443 } monitor new')
    for _ in range(6):live.tick(repo)
    assert 'protocol does not match' in curl(s,'curl -H "Host: app.example.com" http://198.51.100.20/health')
    key=key_for('ltm.virtual','v',('Common',))
    with repo.read('appliance') as view:
        before=view.get(key);clock=view.runtime().clock;counters=view.runtime().facts.get('ltm-counters')
    run(s,'modify ltm virtual v profiles add { serverssl }')
    assert curl(s,'curl -H "Host: app.example.com" http://198.51.100.20/health')=='ready'
    with repo.read('appliance') as view:
        after=view.get(key)
        assert after['profiles'].value==['tcp','http','serverssl']
        assert {k:v for k,v in before.items() if k not in ('profiles','profile-kinds')}=={k:v for k,v in after.items() if k not in ('profiles','profile-kinds')}
        assert view.runtime().clock==clock and view.runtime().facts.get('ltm-counters')==counters
    run(s,'modify ltm virtual v profiles delete { /Common/serverssl }')
    assert 'protocol does not match' in curl(s,'curl -H "Host: app.example.com" http://198.51.100.20/health')


def test_custom_reference_edges_are_rebuilt_for_add_delete_replace_and_archive(session):
    s=session;repo=s.repo
    run(s,'create ltm profile tcp custom_tcp defaults-from tcp idle-timeout 33')
    run(s,'modify ltm virtual training_vip profiles add { custom_tcp }')
    with pytest.raises(CommandError):run(s,'delete ltm profile tcp custom_tcp')
    run(s,'save sys ucs profiles-backup')
    run(s,'modify ltm virtual training_vip profiles replace-all-with { /Common/tcp /Common/http /Common/serverssl }')
    run(s,'delete ltm profile tcp custom_tcp')
    run(s,'load sys ucs profiles-backup')
    with pytest.raises(CommandError):run(s,'delete ltm profile tcp custom_tcp')
    run(s,'modify ltm virtual training_vip profiles delete { /Common/custom_tcp }')
    run(s,'delete ltm profile tcp custom_tcp')
    props=records(repo)[key_for('ltm.virtual','training_vip',('Common',))]
    assert props['profiles'].value==['tcp','http'] and props['profile-kinds'].value=={}


@pytest.mark.parametrize('suffix',[
    'profiles add { /Common/http }',
    'profiles add { not_a_profile }',
    'profiles delete { serverssl }',
    'profiles delete { tcp http }',
    'profiles replace-all-with { tcp /Common/tcp }',
    'profiles replace-all-with { http missing } destination 198.51.100.99:80',
])
def test_invalid_profile_changes_roll_back_all_configuration(session,suffix):
    before=records(session.repo)
    with pytest.raises(CommandError):run(session,'modify ltm virtual training_vip '+suffix)
    assert records(session.repo)==before


def test_profile_completion_is_schema_driven_for_actions_references_and_current_deletions(session):
    def choices(text):
        return {c.text for c in SessionCompleter(session.registry,Context()).get_completions(Document(text),None)}
    prefix='modify ltm virtual training_vip profiles '
    assert choices(prefix)=={'add','delete','replace-all-with'}
    assert choices(prefix+'add ')=={'{'}
    assert 'serverssl' in choices(prefix+'add { serv')
    assert 'http' not in choices(prefix+'add { ')
    assert choices(prefix+'delete { ')=={'tcp','http'}
    run(session,'modify ltm virtual training_vip profiles add { serverssl }')
    assert 'serverssl' in choices(prefix+'delete { ')
    assert {'tcp','http','serverssl'}<=choices(prefix+'replace-all-with { ')


def test_ambiguous_custom_profile_names_fail_atomically_and_peer_selection_isolated(tmp_path):
    s=TraineeSession(load_scenario(tmp_path/'ha',SCENARIOS/'ha-web.json'),'bigip-a')
    before=records(s.repo)
    run(s,'create ltm profile tcp duplicate defaults-from tcp')
    run(s,'create ltm profile http duplicate defaults-from http')
    with pytest.raises(CommandError,match='ambiguous'):run(s,'modify ltm virtual web_vip profiles add { duplicate }')
    run(s,'modify ltm virtual web_vip profiles add { serverssl }')
    with s.repo.read('peer') as view:
        assert 'serverssl' not in view.get(key_for('ltm.virtual','web_vip',('Common',)))['profiles'].value
