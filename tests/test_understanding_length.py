"""Her understanding of a person, its length in view (owner 2026-12-07): she could not see how long a layer was before
writing it and was refused by a few hundred characters. A write's result, recall's `person` (both layers) and the
one-to-one relationship block each say 「当前 N／limit 字」 beside the text; a layer not yet written says nothing of it.
On the fixture world in memory with her real coordinator (test_whose's)."""
import json
from datetime import datetime, timezone

from asuna import role_tools, understanding, whose
from asuna.context_budget import SINGLE_BODY_CHARS
from asuna.people import People
from asuna.records import heads as head_records
from asuna.records import scenes as scene_records
from test_her_clock import prepared
from test_intake import drawn
from test_whose import coordinator, home, line  # noqa: F401  (home, coordinator: fixtures)


def count(text):
    return '当前 %d／%d 字' % (len(text), SINGLE_BODY_CHARS)


def turn(store, person, key):
    """A turn of hers in g1 opened by `person`'s line, as the program prepares it."""
    event, ep_id = line(store, 'g1', person, key, group_context={'wake_reason': 'mentioned_account'})
    ep = store.put('episodes', {
        '_id': ep_id, 'scene_id': 'g1', 'scope_key': 'scene:g1', 'policy_epoch': 1, 'persona': 'P1',
        'person_id': person, 'episode_kind': 'external', 'state': 'TURN', 'source_event_id': key, 'monologue_refs': [],
        'context': {}, 'manifest': {'session_class': 'public', 'present': [person], 'persona_revision': 1},
        'tool_calls': {}, 'turn_thought': True, 'whose': whose.of_turn(store, None, event)}, stream=ep_id)
    return store.put('episodes', {**ep, 'turn_tools': role_tools.exposed(store, ep)}, expected=ep['revision'], stream=ep_id)


def call(coordinator, ep, name, args):
    n = len((coordinator.store.collection('episodes').get(ep['_id']) or {}).get('tool_calls') or {})
    return coordinator.tools.call(ep['_id'], '%s:%d' % (ep['_id'], n), name, args)[0]


def test_a_write_and_a_recall_say_how_long_each_layer_is_against_its_limit(coordinator):
    store = coordinator.store
    label = People(store, 'P1').copyable_author(scene_records.get(store, 'g1'), 'B')
    ep = turn(store, 'B', 'u1')
    before = understanding.read(store, scene_records.get(store, 'g1'), 'B')[0]
    assert (before['person']['text'], before['here']) == (understanding.NO_PERSON, {'text': understanding.NO_HERE})
    assert 'chars' not in before['person'], 'nothing written: no length'

    person_text = '造的：' + '他' * 3402                    # past the aim: the note and the count both say it
    written = call(coordinator, ep, 'understand_person', {'layer': 'person', 'content': person_text, 'short': '朋友'})
    assert written['state'] == 'COMMITTED' and written['chars'] == count(person_text) == '当前 3405／4000 字'
    assert '3405 字' in written['length'], written
    here_text = '造的：在这个群里话不多'
    written = call(coordinator, ep, 'understand_person', {'layer': 'here', 'content': here_text, 'short': '话少'})
    assert written['chars'] == count(here_text) and 'length' not in written, written

    read = call(coordinator, ep, 'recall', {'person': label})
    assert (read['person']['text'], read['person']['chars']) == (person_text, count(person_text))
    assert (read['here']['text'], read['here']['chars']) == (here_text, count(here_text))


def test_the_one_to_one_relationship_block_says_how_long_each_layer_is(world, monkeypatch):
    """dm-a: the fixture's here layer for A, and a person layer written for the test."""
    entity = understanding.person_entity(world.config, world, 'A') + '|' + understanding.PERSON_SCOPE
    body = '造的：一个老朋友'
    head_records.save_revision(world, {'_id': 'rev-pa', 'entity_key': entity, 'mutation_id': 'm-pa',
                                       'scope_key': understanding.PERSON_SCOPE,
                                       'created_at': datetime(2026, 9, 23, tzinfo=timezone.utc).isoformat(),
                                       'content': {'body': body, 'short': '老朋友'}, 'source_ids': [],
                                       'parent_revision_id': None}, stream='seed')
    head_records.save_head(world, {'_id': entity, 'scope_key': understanding.PERSON_SCOPE, 'revision_id': 'rev-pa'},
                           stream='seed')
    context = prepared(world, monkeypatch, 'dm-a')
    relationship = context['relationship']
    assert relationship['person']['text'] == body and relationship['person']['chars'] == count(body)
    assert relationship['here_chars'] == count(relationship['here']) and relationship['here'] != understanding.NO_HERE
    # Her notice, drawn by the plugin's render (ADR-137 D1), words both keys: neither reaches her under its code name.
    notice = drawn(context, 'dm')
    assert not notice['unknown'], notice['unknown']
    text = json.dumps(notice['notice'], ensure_ascii=False)
    assert '"字数": "%s"' % count(body) in text and '"你在这里对这个人的理解的字数": "%s"' % count(relationship['here']) in text
