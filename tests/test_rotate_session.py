"""ADR-122: a conversation whose log has grown past the line continues in a session the Host seeds with its window.
The worker's side (carry_session, `why` 'size'), on the fixture world in memory: the new binding carries nothing to
tell, the Host is asked for the window seed, and a Host that makes no session leaves the conversation where it was."""
import pytest

from asuna.native_worker import BusinessWorker
from asuna.records import scenes as scene_records
from asuna.records import sessions as session_records
from types import SimpleNamespace


@pytest.fixture
def worker(world):
    scene = scene_records.get(world, 'dm-a')
    made = BusinessWorker()
    made.app = SimpleNamespace(store=world, config=world.config)
    made.calls = []
    made.host_call = lambda method, args: made.calls.append((method, args))
    made.bind_session('old', {'lane': 'character', 'scene_id': 'dm-a', 'person_id': 'A', 'scope_key': scene['scope_key'],
                             'persona': 'P1', 'cwd': '.', 'native_title': 'home', 'policy_epoch': scene['policy_epoch'],
                             'character_context': None, 'main_conversation': True, 'retired': False})
    return made


def test_a_conversation_past_the_line_continues_from_its_window_with_nothing_to_tell(worker):
    successor = worker.dispatch('session.rotate', {'session_id': 'old'})['successor']
    [(method, args)] = worker.calls
    entry = args['plan']['entries'][0]
    assert method == 'carry_session' and entry['session_id'] == successor
    assert (entry['seed'], entry['from']) == ('window', 'old'), 'the Host seeds it with the old session\'s window'
    new = session_records.get(worker.app.store, successor, native=True)
    assert new['main_conversation'] and new['carry']['why'] == 'size'
    assert new['carry']['delivered'] == 'seeded', 'nothing is told: the seed holds what she reads'
    old = session_records.get(worker.app.store, 'old', native=True)
    assert old['retired'] and old['successor_id'] == successor
    assert worker.continued_session('old') == successor


def test_a_host_that_makes_no_session_leaves_the_conversation_where_it_was(worker):
    def refuse(method, args):
        raise RuntimeError('ASUNA_WINDOW_SEED_MISSING')
    worker.host_call = refuse
    context = scene_records.get(worker.app.store, 'dm-a').get('character_context')
    with pytest.raises(RuntimeError):
        worker.dispatch('session.rotate', {'session_id': 'old'})
    old = session_records.get(worker.app.store, 'old', native=True)
    assert old['main_conversation'] and not old['retired'] and 'successor_id' not in old
    assert scene_records.get(worker.app.store, 'dm-a').get('character_context') == context
    assert worker.continued_session('old') == 'old'
