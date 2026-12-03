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


# ADR-122 §12: while a conversation is carried, nothing of its scene reaches the Host.

LINE = {'_id': 'in-line-1', 'scene_id': 'dm-a', 'event': {'channel': {'id': 'c', 'sender_id': 'A'}}}


def projected_contexts(worker):
    """Where each projected line goes, as the scene's context when it is sent (channel_input routes by it)."""
    worker.navigation_ready.set()
    sent = []
    worker._project = lambda row: sent.append(scene_records.get(worker.app.store, 'dm-a').get('character_context')) or True
    return sent


def test_a_line_during_a_carry_is_sent_to_the_new_session_once_the_host_has_made_it(worker):
    sent = projected_contexts(worker)
    host_call = worker.host_call
    worker.host_call = lambda method, args: (worker.project_input(LINE), host_call(method, args))
    successor = worker.dispatch('session.rotate', {'session_id': 'old'})['successor']
    new = session_records.get(worker.app.store, successor, native=True)
    assert sent == [new['character_context']], 'set aside while carried, then sent where the carry left the scene'


def test_a_line_during_a_carry_that_is_undone_goes_to_the_old_session(worker):
    sent = projected_contexts(worker)
    context = scene_records.get(worker.app.store, 'dm-a').get('character_context')

    def refuse(method, args):
        worker.project_input(LINE)
        raise RuntimeError('ASUNA_CONVERSATION_BUSY')
    worker.host_call = refuse
    with pytest.raises(RuntimeError):
        worker.dispatch('session.rotate', {'session_id': 'old'})
    assert sent == [context]


def test_a_stage_waits_for_the_carry_and_then_picks_the_new_session(worker):
    import threading
    picked, passed = [], threading.Event()

    def stage():
        release = worker.scene_pass('dm-a')
        picked.append(worker.continued_session('old'))
        passed.set()
        release()

    def host_call(method, args):
        threading.Thread(target=stage).start()
        assert not passed.wait(0.2), 'no stage of the scene chooses its session while it is carried'
    worker.host_call = host_call
    successor = worker.dispatch('session.rotate', {'session_id': 'old'})['successor']
    assert passed.wait(5) and picked == [successor]


def test_a_carry_waits_for_a_stage_already_choosing_its_session(worker):
    import threading
    release = worker.scene_pass('dm-a')
    done = threading.Event()
    threading.Thread(target=lambda: (worker.dispatch('session.rotate', {'session_id': 'old'}), done.set())).start()
    assert not done.wait(0.2) and worker.calls == [], 'the carry changes nothing while a stage is being sent'
    release()
    assert done.wait(5) and [method for method, _ in worker.calls] == ['carry_session']
