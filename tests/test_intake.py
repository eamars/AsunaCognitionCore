"""ADR-137 D1, the worker's side. Without the plugin's table nothing changes; with it the worker's second system text has
no guide to the keys and keeps how a turn goes and the memory-source rules. The census: every key the code writes into
a notice has a row in the table, so none reaches her under its code name. And what would drift silently: the table's
words for wake reasons and roles against the program's own, and a place she cites mapped back to its id."""
import json
import re
from pathlib import Path

from asuna import attend, block_guide, intake
from asuna.context import cited, refs
from asuna.people import ROLE_NOTES

ROOT = Path(__file__).resolve().parents[1]
TABLE = ROOT / 'packages' / 'cognition-core' / 'src' / 'intake.json'
# Keys the context holds that never reach a notice (relabel pops them) and keys inside the turn's first dict literal.
POPPED = {'scene_id', 'scope_key', 'policy_epoch', 'person_id'}
NESTED = {'person', 'here', 'event_id', 'text', 'trusted_context_events'}


def test_the_worker_words_its_side_for_the_intake_only_with_the_plugins_table(world, monkeypatch):
    monkeypatch.delenv(intake.ENV, raising=False)
    assert intake.table() is None and intake.named('promotion_candidates') == 'promotion_candidates'
    today = block_guide.guide(world.config)
    assert '# 每次的资料' in today and '# 记忆的来源' in today

    monkeypatch.setenv(intake.ENV, str(TABLE))
    assert intake.version() == json.loads(TABLE.read_text(encoding='utf-8'))['version']
    drawn = block_guide.guide(world.config, intake=True)
    assert '# 每次的资料' not in drawn and '# 记忆的来源' in drawn and '# 记忆放在哪' in drawn
    for code in ('delivered_history', 'woken_by_program', '_from_program', 'reported_speech', 'source_event_ids'):
        assert code not in drawn, code
    # Today's text is the same with the table as without it: the plugin chooses which one it runs with.
    assert block_guide.guide(world.config) == today


def written_keys():
    """Every top-level key the code writes into a turn's context: `context['…']=`, a quoted `…_from_program` or
    `…_from_host` name, the turn's first dict literal (context.py), and the delivery's own keys (context-delivery.js)."""
    found = set()
    for path in (ROOT / 'src' / 'asuna').glob('*.py'):
        text = path.read_text(encoding='utf-8')
        found |= set(re.findall(r"context\[['\"]([a-z_]+)['\"]\]\s*=", text))
        found |= set(re.findall(r"['\"]([a-z_]+_from_(?:program|host))['\"]", text))
    source = (ROOT / 'src' / 'asuna' / 'context.py').read_text(encoding='utf-8')
    literal = source[source.index("context={'scene_id'"):source.index('line=calling_line(source,event)')]
    found |= set(re.findall(r"'([a-z_]+)':", literal)) - NESTED
    delivery = (ROOT / 'packages' / 'cognition-core' / 'src' / 'context-delivery.js').read_text(encoding='utf-8')
    found |= set(re.findall(r"'([a-z_]+_from_program)'", delivery)) | {'same_as_before'}
    return found - POPPED


def test_every_key_the_code_writes_into_a_notice_has_its_words_in_the_table():
    table = json.loads(TABLE.read_text(encoding='utf-8'))
    nested = set((table['blocks']['group_continuity_from_program'].get('keys') or {}))   # its wake's own sub-blocks
    found = written_keys()
    missing = sorted(key for key in found if key not in table['blocks'] and key not in nested)
    assert not missing, 'keys with no row in intake.json: %s' % missing
    assert len(found) >= 95, len(found)          # the census reads the code, not an empty tree


HAN = re.compile(r'[一-鿿]')
JS_STRING = re.compile(r"'((?:[^'\\\n]|\\.)*)'")
# Model-facing text that keeps a block's code name on purpose, by exactly how many times each file says it, so a new
# string in the same file fails: today's form, byte for byte, when the intake is off, each beside its intake twin
# (ADR-137 D1); the compaction instruction's one changeover sentence (D3); and a name that names code or a stored
# field, not a key of her notice (map §8: a code name stays where it names code).
OLD_FORM = {
    ('src/asuna/context_budget.py', 'delivered_history'): 3,      # CARRIED_WHY, CARRIED_NONE, CARRIED_NOTE
    ('src/asuna/context.py', 'delivered_history'): 1,             # the linked conversations' note
    ('src/asuna/context.py', 'memories'): 1,                      # the same note
    ('src/asuna/context.py', 'scene'): 1,                         # the same note
    ('src/asuna/context.py', 'speaker'): 1,                       # PROACTIVE_NOTE
    ('src/asuna/affect.py', 'ref_index'): 1,                      # a proposal's refusal
    ('src/asuna/reflection_map.py', 'errands_from_program'): 1,   # the map's sources
    ('src/asuna/wake_words.py', 'event'): 3,                      # WAKE_WORDS: task_feedback, consult, task_time
    ('src/asuna/render.py', 'relationship'): 1,                   # COMMON_PEOPLE, common.md's sentence it replaces
    ('packages/cognition-core/src/compaction.js', 'people_from_program'): 1,   # the changeover sentence
    ('packages/cognition-core/src/compaction.js', 'event'): 1,                 # the same sentence
    ('src/asuna/reflection_map.py', 'relationship'): 1,           # the stored entity relationship:…|person
    ('src/asuna/self_review.py', 'event'): 1,                     # the stored field event.group_context.reply_message_id
}
# The Web page's own words (the viewer's language), which no model reads.
NOT_MODEL_FACING = {'packages/cognition-core/src/client.js'}


def model_facing_strings():
    """(file, string) for every string literal with Chinese in it: Python's from its syntax tree (docstrings left out:
    they are not model-facing), the plugin's JS by its quoted strings, and the intake's system texts whole."""
    import ast
    for path in sorted((ROOT / 'src' / 'asuna').rglob('*.py')):
        name = path.relative_to(ROOT).as_posix()
        tree = ast.parse(path.read_text(encoding='utf-8'))
        docs = {id(node.body[0].value) for node in ast.walk(tree)
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body
                and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
        yield from ((name, node.value) for node in ast.walk(tree)
                    if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs
                    and HAN.search(node.value))
    for path in sorted((ROOT / 'packages' / 'cognition-core' / 'src').glob('*.js')):
        name = path.relative_to(ROOT).as_posix()
        if name in NOT_MODEL_FACING:
            continue
        for line in path.read_text(encoding='utf-8').splitlines():
            if not line.strip().startswith(('//', '*', '/*')):
                yield from ((name, value) for value in JS_STRING.findall(line) if HAN.search(value))
    for prompt in ('turn_intake.md', 'turn_intake_thinking.md'):
        path = ROOT / 'src' / 'asuna' / 'resources' / 'prompts' / prompt
        yield path.relative_to(ROOT).as_posix(), path.read_text(encoding='utf-8')


def test_no_model_facing_text_names_a_block_by_its_code_name():
    # ADR-137 D1's census counted the keys the code writes and missed six strings that named a block in her notices
    # and tools (found 2026-11-29, `compaction-map.md` §7). This reads the strings themselves, every block name, those
    # without an underscore too (`event`, `scene`, `speaker`, `memories`, `relationship`: the review found `event` in
    # what woke her).
    from collections import Counter
    table = json.loads(TABLE.read_text(encoding='utf-8'))
    names = sorted(table['blocks'], key=len, reverse=True)
    assert {'event', 'scene', 'speaker', 'memories', 'relationship'} <= set(names)
    code = re.compile(r'(?<![A-Za-z_.])(' + '|'.join(map(re.escape, names)) + r')(?![A-Za-z_])')
    found, read = Counter(), 0
    for name, value in model_facing_strings():
        read += 1
        found.update((name, hit) for hit in code.findall(value))
    assert read > 1000, read                     # it read the code, not an empty tree
    assert dict(found) == OLD_FORM, sorted(set(found.items()) ^ set(OLD_FORM.items()))


def test_with_the_intake_the_notes_about_a_checkpoint_name_it_by_its_mark(monkeypatch):
    # The census lets an old-form string stay beside its twin; this checks the twin is what she reads (ADR-137 D3).
    from asuna import condense
    from asuna.context_budget import carried_block
    monkeypatch.setenv(intake.ENV, str(TABLE))
    notes = [carried_block('〔摘要〕…')['note'], carried_block('')['note'], carried_block(None, 'thoughts')['note'],
             condense.CONDENSED_NOTE_INTAKE % ('两小时前', '按你的选择')]
    assert not [note for note in notes if re.search(r'[a-z]+_[a-z_]+|压缩器|summary', note)], notes
    assert '〔摘要〕' in notes[0] and '〔摘要〕' in notes[3]
    monkeypatch.delenv(intake.ENV)
    assert 'delivered_history' in carried_block('')['note'], "today's form, byte for byte, without the table"


def test_a_task_result_gives_the_place_of_its_line_only_with_the_intake(monkeypatch):
    from asuna.tasks import _placed
    assert _placed({'_id': 'in-ep-1', 'scene_seq': 340}) == {}, "today's form, byte for byte, without the table"
    monkeypatch.setenv(intake.ENV, str(TABLE))
    assert _placed({'_id': 'in-ep-1', 'scene_seq': 340}) == {'original_input_place': '〔340〕'}
    assert _placed({'_id': 'in-ep-1'}) == {} and _placed(None) == {} and _placed({'scene_seq': True}) == {}


def test_the_tables_words_for_codes_are_the_programs_own():
    table = json.loads(TABLE.read_text(encoding='utf-8'))
    assert {code: table['values']['wake_reason'][code] for code in attend.GATED} == attend.GATED
    assert {code: table['values']['role'][code] for code in ROLE_NOTES} == ROLE_NOTES


def test_a_place_she_cites_is_the_id_the_program_keeps(monkeypatch):
    monkeypatch.setenv(intake.ENV, str(TABLE))
    context = {'ref_index': ['in-ep-1'], 'event': {'event_id': 'channel-1'},
               'delivered_history': [{'_id': 'in-ep-2', 'scene_seq': 12}, {'_id': 'in-ep-9', 'scene_seq': 3, 'scene': '别的群'}],
               'group_continuity_from_program': {'related_messages': [{'_id': 'in-ep-3', 'scene_seq': 13}]},
               'memories': [{'_id': 'chunk-1', 'line_place': '造的群1〔812〕'}, {'_id': 'doc:ledger#a'}]}
    assert [cited(context, value) for value in ('这条', '〔12〕', '12', ' 〔13〕', '造的群1〔812〕', 'doc:ledger#a', '〔3〕')] \
        == ['in-ep-1', 'in-ep-2', 'in-ep-2', 'in-ep-3', 'chunk-1', 'doc:ledger#a', '〔3〕']
    assert {'in-ep-2', 'in-ep-3', 'chunk-1'} <= set(refs(context))


RENDER = Path(__file__).with_name('intake_render.mjs')


def drawn(context, scene_kind='group'):
    """The worker's context drawn by the plugin's own render (intake_render.mjs), as her first notice of a turn."""
    import shutil
    import subprocess
    import pytest
    node = shutil.which('node')
    if not node:
        pytest.skip('UNCHECKED, not passed: no node here to draw the intake with')
    out = subprocess.run([node, str(RENDER)], input=json.dumps({'context': context, 'scene_kind': scene_kind},
                         ensure_ascii=False, default=str), capture_output=True, text=True, encoding='utf-8',
                         timeout=60, cwd=ROOT)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_what_woke_her_names_the_intakes_keys_and_her_own_english_comes_through(monkeypatch):
    # The review: under the intake 是什么叫醒了你 said 「event 里是动手时写的」, a key her notice no longer has; and the
    # program's renaming of code names rewrote English words in her own task title.
    from asuna.wake_words import WAKE_WORDS, woken_by
    today = {kind: woken_by(None, None, {'episode_kind': kind}) for kind in ('task_feedback', 'consult', 'task_time')}
    assert today == {kind: WAKE_WORDS[kind] for kind in today}, "today's form, byte for byte, without the table"
    monkeypatch.setenv(intake.ENV, str(TABLE))
    for kind in today:
        words = woken_by(None, None, {'episode_kind': kind})
        assert 'event' not in words and '「叫醒你的事」' in words, words
    title = 'Move the scene loader here, short version'
    assert intake.prose(title) == title
    # A task's result turn, its text in the shape tasks.py writes it (TaskService.feedback).
    text = '「%s」这一趟做完了。你当时写下的经过和一步步的记录都在；记录才是做过的事。做完一趟，不等于这件事成了。想接着做，用 task。' % title
    notice = drawn({'scene': '家里·私聊', 'session_class': 'owner_private',
                    'woken_by_program': woken_by(None, None, {'episode_kind': 'task_feedback'}),
                    'event': {'event_id': 'task-1:result', 'text': text, 'trusted_context_events': []}}, 'dm')['notice']
    assert notice['叫醒你的事'] == text
    assert notice['是什么叫醒了你'].endswith('「叫醒你的事」和「交回来的结果」里是动手时写的')
    # The plugin's task-result test draws this turn with the same words (test/intake.test.js).
    plugin_test = (ROOT / 'packages' / 'cognition-core' / 'test' / 'intake.test.js').read_text(encoding='utf-8')
    assert woken_by(None, None, {'episode_kind': 'task_feedback'}) in plugin_test


def test_program_text_that_named_a_key_by_a_bare_word_has_its_twin_in_her_words(world, monkeypatch):
    # prose rewrites code identifiers only; the program's own sentences that named a key by a bare word say it in her
    # words themselves, as she read them before (the same characters).
    from asuna import context, places, render
    assert render.COMMON_PEOPLE in render.common_text(world.config), 'common.md changed: change its twin too'
    monkeypatch.setenv(intake.ENV, str(TABLE))
    bare = re.compile(r'(?<![A-Za-z_.])(relationship|familiarity|stance|short|here|request)(?![A-Za-z_])')
    common = render.common_intake(world.config)
    assert render.COMMON_PEOPLE_INTAKE in common and not bare.search(common), bare.findall(common)
    assert not bare.search(context.PEOPLE_NOTE_INTAKE) and not bare.search(places.errand_text(False))
    monkeypatch.delenv(intake.ENV)
    assert 'request' in places.errand_text(False), "today's form, byte for byte, without the table"


def test_the_member_list_states_every_members_role_in_the_words_of_the_people_entry(store, monkeypatch):
    # The review: under the intake the member list dropped every role (the table dropped `role` and worded a key no
    # code wrote). The list here is what group_members really keeps from what the adapter posts (`_member`).
    from asuna import group_members
    from test_people import SCENE
    from test_woken_by_program import setup
    scene = setup(store)
    from datetime import datetime, timezone
    account, at = re.compile(r'\d{5,12}'), int(datetime(2026, 11, 28, tzinfo=timezone.utc).timestamp())
    posted = [{'user_id': 20001, 'nickname': '甲', 'role': 'owner', 'last_sent_time': at},
              {'user_id': 20002, 'nickname': '乙', 'role': 'admin', 'last_sent_time': at + 100},
              {'user_id': 20003, 'nickname': '丙', 'role': 'member', 'last_sent_time': at + 200},
              {'user_id': 20004, 'nickname': '丁', 'last_sent_time': at + 300}]
    rows = [group_members._member(raw, account) for raw in posted]
    group_members.save(store, {'_id': SCENE, 'scene_id': SCENE, 'members': rows, 'count': len(rows),
                               'fetched_at': '2026-11-28T00:00:00+00:00', 'scope_key': scene['scope_key']})
    today = group_members.block(store, scene, 'demo')
    assert [item.get('role') for item in today['items']] == [None, None, '管理员', '群主'], "today's form, unchanged"
    monkeypatch.setenv(intake.ENV, str(TABLE))
    block = group_members.block(store, scene, 'demo')
    names = drawn({'scene': '群聊「造的群」', 'members_from_program': block})['notice']['这个群的人']['名单上的一些人']
    table = json.loads(TABLE.read_text(encoding='utf-8'))
    assert [entry['在这个群的身份'] for entry in names] == ['平台没说', table['values']['role']['member'],
                                                           table['values']['role']['admin'], table['values']['role']['owner']]


def test_a_note_worded_for_this_turn_stays_with_its_block_and_only_a_fixed_one_is_a_rule(monkeypatch):
    # The review (map G2): every note went to 程序的规矩, so a list that could not be read read 「没有」 while its note,
    # far below, said it was not 「没有」. The blocks as context.py builds them when a read fails.
    from asuna import credentials, group_members, outbound_media
    from asuna.context_budget import carried_block
    monkeypatch.setenv(intake.ENV, str(TABLE))
    notice = drawn({'scene': '家里·私聊', 'session_class': 'owner_private',
                    'image_artifacts_from_program': {'items': [], 'note': outbound_media.OFFER_UNREAD},
                    'your_pictures_from_program': {'items': [], 'note': outbound_media.OWN_UNREAD},
                    'credentials_from_program': {'items': [], 'note': credentials.LIST_UNREAD},
                    'carried_from_program': carried_block(''),
                    'members_from_program': {'count': '群里一共 3 人', 'items': [], 'note': group_members.BLOCK_NOTE}},
                   'dm')['notice']
    assert notice['你能发的图']['说明'] == outbound_media.OFFER_UNREAD
    assert notice['你画过的图']['说明'] == outbound_media.OWN_UNREAD
    assert notice['你能用的凭据']['说明'] == credentials.LIST_UNREAD
    assert notice['上一段对话的整理'] == {'说明': carried_block('')['note']}
    rules = {rule['属于']: rule['规矩'] for rule in notice['程序的规矩']}
    assert rules == {'这个群的人': group_members.BLOCK_NOTE}, 'only the fixed note is a rule'


def test_a_name_two_of_her_groups_share_is_refused_as_shared_never_as_no_such_place(store, monkeypatch):
    # The review: two groups called the same were 「没有这个地方」, and their place ids are not shown under the intake.
    from asuna import places
    from asuna.records import scenes as scene_records
    store.config['channels'] = {'qq': {'routes': {
        name: {'scene_id': 'qq:1:group:' + gid, 'target': {'type': 'group', 'id': gid}}
        for name, gid in (('a', '101'), ('b', '102'), ('c', '103'))}}}
    for gid, title in (('101', '同名群'), ('102', '同名群'), ('103', '别的群')):
        scene_records.save(store, {'_id': 'qq:1:group:' + gid, 'kind': 'group', 'name': title,
                                   'scope_key': 'scene:qq:1:group:' + gid, 'policy_epoch': 1, 'sequence': 0})
    assert places.find(store.config, '群聊「别的群」', store)[0] == 'qq:1:group:103'
    assert places.find(store.config, '群聊「同名群」', store) is None
    assert places.shared_name(store, None, '群聊「同名群」', 'place', '去不了') is None, "today's form, unchanged"
    monkeypatch.setenv(intake.ENV, str(TABLE))
    words = places.shared_name(store, None, '群聊「同名群」', 'place', '去不了')
    assert words == places.group_refusal(store, None, '群聊「同名群」', 'GROUP_AMBIGUOUS', 'place', '去不了')
    assert '不止一个' in words and '没有' not in words
    assert places.shared_name(store, None, '群聊「别的群」', 'place', '去不了') is None
    assert places.shared_name(store, None, '群聊「同名群」', 'place', '办不了这趟差', errand=True) is not None


def test_recall_gives_a_memory_in_the_words_her_notice_gives_it(monkeypatch):
    # The review (map §8): recall's memories kept the code names while her notice, and the memory-source rules of her
    # system text, use the table's words. The items in the shape context.py makes them (_memories, line_places).
    from asuna.role_tools import _intake_result
    items = [{'_id': 'chunk-1', 'body_markdown': '[阿饼 #3] 今晚打本', 'from': '别人说的', 'when': '11/28 12:21',
              'speaker': '[阿饼 #3]', 'source_event_ids': ['in-ep-1'], 'line_place': '〔346〕'},
             {'_id': 'sum-2', 'body_markdown': '这几天在聊打本', 'from': '整理出来的摘要', 'when': '盖到 11/27',
              'source_window': [300, 346], 'who': ['[阿饼 #3]'], 'about_current_speaker': '这段里有当前说话人自己说的话',
              'corrected_by': [], 'invented': False}]
    assert _intake_result('recall', {'memories': items})['memories'][1]['_id'] == 'sum-2', "today's form, unchanged"
    monkeypatch.setenv(intake.ENV, str(TABLE))
    result = _intake_result('recall', {'query': '打本', 'memories': [dict(item) for item in items]})
    notice = drawn({'scene': '群聊「造的群」', 'memories': [dict(item) for item in items]})['notice']
    assert result['memories'] == notice['你记得的、和这次有关的']
    assert '编号' in result['memories'][1] and '盖到的那一段' in result['memories'][1] and '出自那一行' in result['memories'][0]
    assert not {'body_markdown', 'source_window', 'about_current_speaker'} & set().union(*result['memories'])


def test_her_ideas_read_back_in_the_words_her_notice_lists_them(monkeypatch):
    # map §8: a tool's result that lists what a notice block lists uses the same names. The items in the shape
    # role_tools.ideas_block writes them.
    from asuna.role_tools import _intake_result
    items = [{'_id': 'idea-1', 'idea': '把群笔记分两节', 'why': '太长了', 'from': '你自己', 'where': '群聊「造的群」',
              'at': '11/28 12:00'}]
    page = {'items': items, 'page': '第 1 页，共 1 页（1 条）', 'note': '逐条用 ideas 的 review 写下处理结果；采纳的用 delegate 动手去做。'}
    assert _intake_result('ideas.read', dict(page)) == page, "today's form, unchanged"
    monkeypatch.setenv(intake.ENV, str(TABLE))
    result = _intake_result('ideas.read', dict(page))
    notice = drawn({'scene': '家里·私聊', 'session_class': 'owner_private', 'ideas_from_program': {'items': items}},
                   'dm')['notice']
    assert result['items'] == notice['你记下的想法']['各条'] and result['items'][0]['编号'] == 'idea-1'


def test_where_a_home_reading_comes_from_names_its_parts_by_the_words_the_block_shows(store, monkeypatch):
    # The review: the map's and the tools week's 出自 named their own keys by code (since_at, calls, turn_shape, …) while
    # the block shows those keys in words; a stored name (relationship:…|person, audit_events) names code and stays.
    from asuna import reflection_map, tools_week
    today = reflection_map.block(store, 'demo')['sources']
    assert 'since_at' in today, "today's form, byte for byte, without the table"
    monkeypatch.setenv(intake.ENV, str(TABLE))
    blocks = {'map_from_program': reflection_map.block(store, 'demo'), 'tools_week_from_program': tools_week.block(store, 'demo')}
    notice = drawn({'scene': '家里·私聊', 'session_class': 'owner_private', **blocks}, 'dm')['notice']
    shown = {'map_from_program': notice['你的地图'], 'tools_week_from_program': notice['你这周用工具的情况']}
    for key, block in blocks.items():
        own = {name for name in block if '_' in name or name in ('calls', 'refused', 'lengths', 'parameters', 'thoughts')}
        said = shown[key]['出自']
        assert not [name for name in own if re.search(r'(?<![A-Za-z_.])%s(?![A-Za-z_])' % re.escape(name), said)], said
    assert 'relationship:…|person' in shown['map_from_program']['出自'] and '「从什么时候起」' in shown['map_from_program']['出自']
    assert '「调用」到「每次怎么走」' in shown['tools_week_from_program']['出自']


def test_the_notes_only_the_key_guide_gave_name_each_key_by_the_words_its_block_shows():
    # The review's builder found two notes that only today's key guide gave (block_guide), so under the intake, which
    # has no guide to the keys, she never got them; they now go with their block. Each key the guide's note names by
    # code, its twin names by the block's own word.
    from asuna import memory_tiers
    table = json.loads(TABLE.read_text(encoding='utf-8'))
    for block, today, twin in (('things_from_program', memory_tiers.THINGS_NOTE, memory_tiers.THINGS_NOTE_INTAKE),
                               ('memory_week_from_program', memory_tiers.WEEK_NOTE, memory_tiers.WEEK_NOTE_INTAKE)):
        named = 0
        for key, spec in table['blocks'][block]['keys'].items():
            code = re.compile(r'(?<![A-Za-z_])%s(?![A-Za-z_])' % re.escape(key))
            if code.search(today):
                named += 1
                assert '「%s」' % (spec if isinstance(spec, str) else spec['as']) in twin and not code.search(twin), (block, key)
        assert named >= 3, (block, named)
        assert not re.search(r'[a-z]+_[a-z_]+', twin), twin
