"""ADR-142: a receipt says what the act did. A write to a section says what it changed of who reads it and what each
place carries, as it was and as it is; a question asked where she is says it has not been asked until she says it.
On the fixture world (in memory); dm-a is the owner's DM."""
from types import SimpleNamespace

import pytest

from asuna import carried, memory_tiers, questions, visibility
from asuna.role_tools import RoleTools

PERSONA = 'P1'


@pytest.fixture
def home(world, monkeypatch):
    world.config['chat'] = {**(world.config.get('chat') or {}), 'person_id': 'A', 'persona': PERSONA}
    monkeypatch.setattr(carried, 'limit', lambda store, persona: 50000)
    coordinator = SimpleNamespace(store=world, scheduler=None, context=SimpleNamespace(),
                                  _update=lambda ep, **changes: world.put('episodes', {**ep, **changes},
                                                                         expected=ep['revision'], stream=ep['_id']))
    return SimpleNamespace(store=world, tools=RoleTools(coordinator), serial=[0])


def call(home, tool, **args):
    home.serial[0] += 1
    ep_id = 'ep-142-%d' % home.serial[0]
    home.store.put('episodes', {
        '_id': ep_id, 'scene_id': 'dm-a', 'scope_key': 'scene:dm-a', 'policy_epoch': 1, 'persona': PERSONA,
        'person_id': 'A', 'episode_kind': 'external', 'state': 'TURN', 'source_event_id': 'evt-' + ep_id,
        'monologue_refs': [], 'context': {}, 'manifest': {'session_class': visibility.OWNER_PRIVATE},
        'turn_tools': ['think', 'write_document', 'ask.ask'], 'turn_thought': True, 'tool_calls': {}}, stream=ep_id)
    return home.tools.call(ep_id, ep_id + ':0', tool, args)[0]


def sizes(home):
    return carried.identity(home.store, PERSONA)


def test_a_private_section_made_public_says_who_reads_it_now_and_did_not(home):
    first = call(home, 'write_document', doc='self', do='append_section', heading='家规', content='字' * 300, why='mine',
                 visibility='owner_private')
    assert first['now']['places'] == '家里、线' and 'was' not in first
    before = sizes(home)
    out = call(home, 'write_document', doc='self', do='replace_section', section=first['sid'], content='字' * 360,
               why='mine', visibility='public')
    after = sizes(home)
    assert out['was'] == {'visibility': 'owner_private', 'places': '家里、线'}, 'the tags did not change'
    assert out['now']['places'] == '家里、外面的群、线、私聊'
    group, own = ('group', visibility.PUBLIC), ('home', visibility.OWNER_PRIVATE)
    said = dict(zip(('家里', '外面的群', '线', '私聊'), out['room'].split('。', 1)[1].split('｜')))
    assert '这次多了 %s，原来不带它' % carried.number(after[group] - before[group]) in said['外面的群']
    assert '这次多了 %s）' % carried.number(after[own] - before[own]) in said['家里'], 'carried before as well'


def test_a_rewrite_that_brings_a_section_back_and_a_let_go_say_what_each_place_took_and_freed(home):
    made = call(home, 'write_document', doc='self', do='append_section', heading='旧节', content='字' * 300, why='mine',
                visibility='public', tags=['place:home'])
    full = sizes(home)
    freed = call(home, 'write_document', doc='self', do='let_go', section=made['sid'], why='mine')
    low = sizes(home)
    own = ('home', visibility.OWNER_PRIVATE)
    assert freed['room'].endswith('带它的地方：无。不再带它：家里（腾出 %s）' % carried.number(full[own] - low[own]))
    back = call(home, 'write_document', doc='self', do='replace_section', section=made['sid'], content='字' * 400,
                why='mine')
    assert memory_tiers.Tiers(home.store, PERSONA).item('self', made['sid'])['place'] == memory_tiers.CARRIED
    assert '这次多了 %s，原来不带它' % carried.number(sizes(home)[own] - low[own]) in back['room']


def test_a_question_asked_here_is_not_said_to_have_been_asked(home):
    out = call(home, 'ask', do='ask', question='几点回来？', to=['这里'], patience='一天')
    assert out['note'] == questions.ASKED_HERE and not out['note'].startswith(questions.ASKED[:4])
    there = questions.asked_note([{'kind': 'here'}, {'kind': 'home'}])
    assert questions.asked_note([{'kind': 'home'}]) == questions.ASKED and there.startswith(questions.ASKED_HERE)
