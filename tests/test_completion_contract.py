"""Whole-command-surface completion acceptance, including live reference values."""
from pathlib import Path
from io import StringIO
import pytest
from prompt_toolkit.document import Document
from prompt_toolkit.formatted_text import to_plain_text

from simulator.cli.shell import build_registry, replay
from simulator.cli.registry import Context, Arguments
from simulator.cli.completion import ShellCompleter
from simulator.cli.completion_audit import inventory
from simulator.cli.parser import parse, CommandError
from simulator.appliance import register_commands
from simulator.modules.ltm.views import register as views
from simulator.modules.ltm.objects import store_metadata
from simulator.training.scenario import load_scenario


@pytest.fixture
def exercise(tmp_path):
    repo = load_scenario(tmp_path/'world', Path(__file__).parents[1]/'scenarios/basic-web.json')
    registry = build_registry(); register_commands(registry, repo); views(registry, repo)
    commands = [
        'create ltm profile tcp custom_tcp defaults-from tcp idle-timeout 42',
        'create ltm profile udp custom_udp defaults-from udp',
        'create ltm persistence cookie custom_cookie defaults-from cookie',
        'create ltm snatpool custom_snat members add { 192.0.2.200 }',
        'create ltm rule custom_rule { when HTTP_REQUEST { } }',
        'create ltm monitor https custom_monitor defaults-from https interval 5 timeout 16 send GET recv OK',
    ]
    assert replay(commands, registry, StringIO(), StringIO()) == 0
    with repo.edit('appliance') as edit:
        store_metadata(edit, 'sys.file.ssl-cert', 'training.crt', subject='sanitized')
        store_metadata(edit, 'sys.file.ssl-key', 'training.key', algorithm='synthetic')
    return repo, registry


def suggestions(registry, text, context=None):
    return list(ShellCompleter(registry, context or Context()).get_completions(Document(text), None))


def texts(registry, text, context=None):
    return {item.text for item in suggestions(registry, text, context) if item.text}


def test_reported_virtual_pool_reference_and_execution(exercise):
    repo, registry = exercise
    prefix='modify ltm virtual training_vip pool '
    assert texts(registry, prefix) == {'training_pool','training_second_pool','third_pool'}
    assert texts(registry, prefix+'training_') == {'training_pool','training_second_pool'}
    registry.execute(parse(prefix+'training_second_pool'),Context())
    assert texts(registry,'modify virtual training_vip pool ',Context(('ltm',))) == texts(registry,prefix)
    registry.execute(parse('delete ltm pool third_pool'),Context())
    assert 'third_pool' not in texts(registry,prefix)


@pytest.mark.parametrize('prefix,expected,excluded',[
    ('create ltm virtual new pool ', {'training_pool'}, {'custom_tcp'}),
    ('modify ltm pool training_pool monitor ', {'http','custom_monitor'}, {'custom_cookie'}),
    ('create ltm virtual new profiles add { ', {'tcp','custom_tcp','custom_udp'}, {'custom_cookie'}),
    ('create ltm virtual new persist add { ', {'cookie','custom_cookie'}, {'custom_tcp'}),
    ('create ltm virtual new rules { ', {'custom_rule'}, {'custom_tcp'}),
    ('create ltm virtual new source-address-translation { pool ', {'custom_snat'}, {'training_pool'}),
    ('create ltm profile tcp new defaults-from ', {'tcp','custom_tcp'}, {'custom_udp'}),
    ('create ltm persistence cookie new defaults-from ', {'cookie','custom_cookie'}, {'custom_tcp'}),
    ('create ltm profile client-ssl new cert-key-chain add { chain { cert ', {'training.crt'}, {'training.key'}),
    ('create ltm profile client-ssl new cert-key-chain add { chain { key ', {'training.key'}, {'training.crt'}),
])
def test_reference_types_at_every_nested_value(exercise,prefix,expected,excluded):
    _,registry=exercise
    choices=texts(registry,prefix)
    assert expected <= choices
    assert not choices & excluded
    for value in expected:
        assert value in texts(registry,prefix+value[:2])


def test_namespace_quote_cursor_and_no_read_side_effects(exercise):
    repo,registry=exercise
    assert replay(['create auth partition Other','cd /Other','create ltm pool elsewhere members add { 192.0.2.99:80 }'], registry,StringIO(),StringIO())==0
    prefix='modify ltm virtual training_vip pool '
    assert '/Other/elsewhere' in texts(registry,prefix)
    choices=texts(registry,prefix+'"training_p')
    assert choices == {'training_pool"'}
    completer=ShellCompleter(registry,Context())
    document=Document(prefix+'training_pool',cursor_position=len(prefix+'training_p'))
    candidates=list(completer.get_completions(document,None))
    picked=next(item for item in candidates if to_plain_text(item.display)=='training_pool')
    reconstructed=document.text_before_cursor[:picked.start_position]+picked.text+document.text_after_cursor
    assert reconstructed==prefix+'training_pool'
    with repo.read('appliance') as view: before=view.runtime().pack()
    suggestions(registry,prefix)
    with repo.read('appliance') as view: assert view.runtime().pack()==before


def test_nested_collection_options_and_repeatable_entries(exercise):
    _,r=exercise
    assert texts(r,'create ltm data-group internal x records add ') == {'{'}
    assert texts(r,'create ltm data-group internal x records add { key ') == {'{'}
    assert texts(r,'create ltm data-group internal x records add { key { ') == {'data'}
    assert texts(r,'create ltm profile client-ssl x cert-key-chain add { chain { ') == {'cert','key'}
    assert texts(r,'create ltm profile client-ssl x cert-key-chain add { chain { cert training.crt ') == {'key'}
    assert texts(r,'create ltm virtual x profiles add { tcp ') >= {'http','custom_tcp'}
    assert 'tcp' not in texts(r,'create ltm virtual x profiles add { tcp ')
    assert texts(r,'modify ltm pool training_pool members modify { web01:80 { session ') == {'user-disabled','user-enabled'}
    assert texts(r,'modify ltm pool training_pool members modify { web01:80 { state ') == {'user-down','user-up'}


def test_arbitrary_values_have_noninserting_hints(exercise):
    _,r=exercise
    for prefix in ['create ltm node new address ', 'create ltm monitor https new timeout ',
                   'create ltm profile tcp new description ', 'create ltm rule new { ',
                   'create ltm data-group internal x records add { key { data ']:
        result=suggestions(r,prefix)
        assert result and all(item.text=='' for item in result)
        assert all('value' in to_plain_text(item.display_meta) for item in result)


def test_all_registered_routes_and_option_keywords_are_reachable(exercise):
    _,r=exercise
    checked=set()
    for route,operation in r.operations.items():
        # Every verb/module/type word is offered at each route prefix.
        for index,word in enumerate(route):
            prefix=' '.join(route[:index])+(' ' if index else '')
            assert word in texts(r,prefix),(route,prefix,word)
        positional=' '.join('sample' for _ in operation.arguments.positional)
        prefix=' '.join(route)+' '+positional+(' ' if positional else '')
        choices=texts(r,prefix)
        assert set(operation.arguments.options)<=choices,(route,operation.arguments.options,choices)
        checked.add(route)
    assert len(checked)==len(r.operations)


def test_every_declared_finite_value_and_nested_schema_is_reachable(exercise):
    _,r=exercise
    visited=[]
    def check_schema(schema,prefix):
        prefix += 'sample '*len(schema.positional)
        assert set(schema.options)<=texts(r,prefix)
        for field,codecs in schema.options.items():
            current=prefix+field+' '
            for codec in codecs:
                expected=set(getattr(codec,'choices',()))
                assert expected<=texts(r,current),(current,expected,texts(r,current))
                nested=getattr(codec,'arguments',None)
                shape=getattr(codec,'completion_shape',None)
                if nested or shape in ('sequence','opaque'):
                    assert '{' in texts(r,current),current
                if nested:
                    block=current+'{ '
                    if shape=='entries' or getattr(codec,'collection_field',None):
                        block+='sample:80 { ' if getattr(codec,'entry_suffix',None) else 'sample { '
                    check_schema(nested,block)
                visited.append(current)
                current += (sorted(expected)[0] if expected else '{}')+' '
    for route,op in r.operations.items():
        check_schema(op.arguments,' '.join(route)+' ')
    assert "modify ltm virtual sample pool " in visited
    assert any("cert-key-chain" in path and " cert " in path for path in visited)


def test_offline_catalog_labels_and_rejection(exercise):
    repo,r=exercise
    items=suggestions(r,'list ltm ')
    nat=next(item for item in items if item.text=='nat')
    assert 'not implemented' in to_plain_text(nat.display_meta)
    assert 'not implemented' not in to_plain_text(next(item for item in items if item.text=='pool').display_meta)
    assert 'http' in texts(r,'create ltm monitor ')
    with repo.read('appliance') as view: before=view.records()
    with pytest.raises(CommandError):r.execute(parse('create ltm nat sample'),Context())
    with repo.read('appliance') as view:assert view.records()==before
    assert len(r.reference_catalog.routes)==139
    assert inventory(r)


def test_future_descriptor_reuses_reference_and_nested_contract(exercise):
    from simulator.cli.values import reference
    from simulator.cli.registry import Operation, Result, word, fields
    _,r=exercise
    r.register(Operation('edit',('future','widget'),Arguments((word,),{
        'target':(reference(word,'ltm.pool'),),
        'settings':(fields(Arguments(options={'parent':(reference(word,'ltm.profile.tcp'),)})),),
    }),lambda context,args:Result(str(args.options))))
    assert 'training_pool' in texts(r,'edit future widget new target ')
    assert 'custom_tcp' in texts(r,'edit future widget new settings { parent ')
    assert r.execute(parse('edit future widget new target training_pool'),Context()).text


def test_namespace_navigation_and_non_ltm_schemas(tmp_path):
    from simulator.appliance import open_repository
    from simulator.modules.net.runtime import initialize
    repo=open_repository(tmp_path/'net-world')
    with repo.edit('appliance') as edit:
        initialize(edit,{'enabled':True,'interfaces':{'1.1':{'enabled':True,'link':'up'}}})
    r=build_registry();register_commands(r,repo)
    commands=['create net vlan backend tag 20 interfaces add { 1.1 { untagged } }',
              'create auth partition Other','cd /Other','create sys folder app']
    assert replay(commands,r,StringIO(),StringIO())==0
    assert texts(r,'create net self new vlan ') == {'backend'}
    assert texts(r,'modify net vlan backend interfaces add { ') == {'1.1'}
    assert texts(r,'modify net vlan backend interfaces add { 1.1 { ') == {'tagged','untagged'}
    assert texts(r,'modify net vlan backend interfaces delete { ') == {'1.1'}
    assert '/Other/app' in texts(r,'cd /Other/')


def test_catalog_leaf_does_not_invent_property_syntax(exercise):
    _,r=exercise
    result=suggestions(r,'modify ltm nat unknown ')
    assert result and all(item.text=='' for item in result)
    assert 'not implemented' in to_plain_text(result[0].display_meta)


def test_all_completion_queries_are_offline_and_nonmutating(exercise,monkeypatch):
    import socket,subprocess
    repo,r=exercise
    def forbidden(*args,**kwargs):raise AssertionError('host/network execution')
    monkeypatch.setattr(socket,'socket',forbidden)
    monkeypatch.setattr(subprocess,'Popen',forbidden)
    with repo.read('appliance') as view:before=(view.revision,view.runtime().pack(),view.records())
    for text in ['list ltm ', 'create ltm profile ', 'modify ltm virtual training_vip pool ',
                 'create ltm virtual new source-address-translation { pool ',
                 'create ltm profile client-ssl x cert-key-chain add { x { key ']:
        suggestions(r,text)
    with repo.read('appliance') as view:assert (view.revision,view.runtime().pack(),view.records())==before


def test_missing_reference_inventory_never_suggests_a_closing_brace(tmp_path):
    from simulator.appliance import open_repository
    r=build_registry();register_commands(r,open_repository(tmp_path/'empty'))
    prefix='create ltm virtual new source-address-translation { pool '
    result=suggestions(r,prefix)
    assert result and all(item.text=='' for item in result)
    assert 'no matching' in to_plain_text(result[0].display)


def test_reference_catalog_respects_relative_and_absolute_module_navigation(exercise):
    _,r=exercise
    assert 'icmp' in texts(r,'create monitor ',Context(('ltm',)))
    assert 'icmp' in texts(r,'create ltm monitor ',Context(('ltm',)))
    assert 'icmp' in texts(r,'create ',Context(('ltm','monitor')))
    assert 'nat' in texts(r,'list ltm ',Context(('ltm','profile')))
