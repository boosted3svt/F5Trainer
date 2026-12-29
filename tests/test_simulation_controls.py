from io import StringIO
import json
from pathlib import Path

import pytest
from prompt_toolkit.document import Document

from simulator.appliance import open_repository
from simulator.cli import bash, shell
from simulator.cli.parser import CommandError, parse
from simulator.cli.peers import TraineeSession
from simulator.cli.registry import Context
from simulator.cli.simulation import prompt
from simulator.engine.state import StateError, StorageBusy
from simulator.instructor.app import Instructor
from simulator.modules.ltm.objects import key_for
from simulator.modules.ltm.runtime import observations
from simulator.training import live
from simulator.training.scenario import load_scenario, prepare_scenario
from test_instructor_web import request

SCENARIOS = Path(__file__).resolve().parents[1] / 'scenarios'


def runtime(repo):
    with repo.read('appliance') as view:
        return view.runtime()


def command(session, text, context=None):
    return session.registry.execute(parse(text), context or Context())


@pytest.fixture
def console(tmp_path):
    (tmp_path / 'world').mkdir()
    app = Instructor(tmp_path, SCENARIOS, 'testing')
    doc = json.loads((SCENARIOS / 'basic-web.json').read_text())
    doc.update(version=2, id='simulation-controls', objectives=[])
    doc['events'] = []
    prepare_scenario(app.db, doc)
    return app


def test_gui_and_trainee_controls_share_state_and_prompts_are_read_only(console):
    repo = open_repository(console.db)
    session = TraineeSession(repo)
    context = Context(module=('ltm',))
    before = runtime(repo).pack()
    assert '(RUNNING)(/ltm)(tmos)#' in prompt(session.registry, context, session.hostname)
    assert runtime(repo).pack() == before
    assert request(console, '/exercise', {'action': 'pause'})[0] == 303
    assert '(PAUSED)' in prompt(session.registry, context, session.hostname)
    assert command(session, 'simrun', context).text == 'Simulator running.'
    assert 'Exercise running' in request(console, '/exercise')[1]
    assert command(session, 'simpause', context).text == 'Simulator paused.'
    assert 'Exercise paused' in request(console, '/exercise')[1]
    assert request(console, '/exercise', {'action': 'resume'})[0] == 303
    assert '[RUNNING]' in prompt(session.registry, Context(shell='bash'), session.hostname)
    assert runtime(repo).clock == 0
    commands = runtime(repo).facts['training']['appliance']['history']
    assert [row['command'] for row in commands] == ['simrun', 'simpause']
    assert all(row['success'] and row['changes'] == [] for row in commands)


def test_pause_still_freezes_health_until_trainee_resumes(tmp_path):
    repo = load_scenario(tmp_path / 'world', SCENARIOS / 'practice-02-wrong-monitor-protocol.json')
    session = TraineeSession(repo)
    command(session, 'simpause')
    command(session, 'create ltm monitor https secure_https defaults-from https interval 5 timeout 16 send "GET /health HTTP/1.1\\r\\nHost: secure.training.example\\r\\nConnection: close\\r\\n\\r\\n" recv "secure-ready"')
    command(session, 'modify ltm pool secure_pool monitor secure_https')
    before = runtime(repo).pack()
    for _ in range(10):
        live.tick(repo)
    assert runtime(repo).pack() == before
    with repo.read('appliance') as view:
        pool = observations(view, key_for('ltm.pool', 'secure_pool', ('Common',)))
        assert pool['members']['secure01:443']['Status']['Monitor Status'] != 'up'
    command(session, 'simrun')
    for _ in range(6):
        live.tick(repo)
    with repo.read('appliance') as view:
        pool = observations(view, key_for('ltm.pool', 'secure_pool', ('Common',)))
        assert pool['members']['secure01:443']['Status']['Monitor Status'] == 'up'
    assert runtime(repo).clock == 6


def test_bash_controls_completion_help_and_rejected_arguments(console):
    repo = open_repository(console.db)
    session = TraineeSession(repo)
    out, err = StringIO(), StringIO()
    assert shell.replay(['run util bash', 'simpause', 'simrun', 'exit', 'simpause'],
                        session.registry, out, err, peers=session) == 0, err.getvalue()
    assert out.getvalue().count('Simulator paused.') == 2
    assert 'Simulator running.' in out.getvalue()
    assert runtime(repo).facts['instructor-live']['paused']
    assert 'simpause' in command(session, 'help').text and 'simrun' in bash.HELP
    for context in (Context(), Context(module=('ltm',)), Context(shell='bash')):
        completions = list(shell.SessionCompleter(session.registry, context).get_completions(Document('sim'), None))
        assert {'simpause', 'simrun'} <= {c.text for c in completions}
    settings = runtime(repo).facts['instructor-live']
    for text in ('simrun now', 'simpause now'):
        with pytest.raises(CommandError):
            command(session, text)
        with pytest.raises(CommandError):
            bash.execute(text, session.registry, Context(shell='bash'))
    assert runtime(repo).facts['instructor-live'] == settings


def test_completed_exercise_cannot_be_resumed_with_simrun(tmp_path):
    repo = load_scenario(tmp_path / 'world', SCENARIOS / 'failed-web-member.json')
    session = TraineeSession(repo)
    command(session, 'modify ltm node web02 session user-disabled')
    command(session, 'show ltm pool training_pool members')
    completed = runtime(repo).facts['exercise-completion']
    with pytest.raises(CommandError, match='completed'):
        command(session, 'simrun')
    assert runtime(repo).facts['exercise-completion'] == completed
    assert runtime(repo).facts['instructor-live']['paused']
    assert '(PAUSED)' in prompt(session.registry, Context(), session.hostname)
    assert runtime(repo).facts['training']['appliance']['history'][-1]['success'] is False


def test_run_state_is_global_across_peers_and_persists_on_reopen(tmp_path):
    repo = load_scenario(tmp_path / 'world', SCENARIOS / 'ha-web.json')
    a, b = TraineeSession(repo, 'bigip-a'), TraineeSession(repo, 'bigip-b')
    command(b, 'simpause')
    assert '(bigip-a)(PAUSED)' in prompt(a.registry, Context(), a.hostname)
    assert '(bigip-b)(PAUSED)' in prompt(b.registry, Context(), b.hostname)
    reopened = TraineeSession(open_repository(repo.path), 'bigip-a')
    assert '(PAUSED)' in prompt(reopened.registry, Context(), reopened.hostname)
    command(reopened, 'simrun')
    assert '(RUNNING)' in prompt(b.registry, Context(), b.hostname)
    assert runtime(repo).facts['instructor-live']['generation'] == 2


@pytest.mark.parametrize('failure', [StorageBusy, StateError])
def test_legacy_world_prompt_does_not_initialize_runtime_and_busy_keeps_label(tmp_path, monkeypatch, failure):
    repo = prepare_scenario(tmp_path / 'world', {'version': 1, 'commands': []})
    session = TraineeSession(repo)
    before = runtime(repo).pack()
    assert '(RUNNING)' in prompt(session.registry, Context(), session.hostname)
    assert runtime(repo).pack() == before
    with monkeypatch.context() as patch:
        def busy(*args, **kwargs):
            raise failure('test storage read failure')
        patch.setattr(repo, 'read', busy)
        assert '(RUNNING)' in prompt(session.registry, Context(), session.hostname)
    command(session, 'simpause')
    assert '(PAUSED)' in prompt(session.registry, Context(), session.hostname)
    assert '(PAUSED)' in prompt(shell.build_registry(), Context(), 'bigip-sim')


def test_interactive_prompt_refreshes_gui_changes_without_command_submission(console, monkeypatch, capsys):
    repo = open_repository(console.db)
    trainee = TraineeSession(repo)
    labels, options = [], {}
    sequence = iter(['run util bash', 'simrun', 'simpause', 'exit', 'exit'])
    class Prompts:
        def __init__(self, **kwargs):
            options.update(kwargs)
        def prompt(self, message):
            assert callable(message)
            labels.append(message())
            if len(labels) == 1:
                assert request(console, '/exercise', {'action': 'pause'})[0] == 303
                assert '(PAUSED)' in message()  # Same in-progress prompt, no trainee submission.
            return next(sequence)
    monkeypatch.setattr(shell, 'PromptSession', Prompts)
    assert shell.interactive(trainee.registry, peers=trainee) == 0
    assert options['refresh_interval'] == 1.0
    assert '(RUNNING)' in labels[0]
    assert '[PAUSED]' in labels[1] and '[RUNNING]' in labels[2]
    assert '[PAUSED]' in labels[3] and '(PAUSED)' in labels[4]
    assert 'Simulator running.' in capsys.readouterr().out
