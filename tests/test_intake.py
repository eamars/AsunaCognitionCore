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
# Model-facing text that keeps a block's code name on purpose, each beside its intake twin: today's form, byte for
# byte, when the intake is off (ADR-137 D1), and the compaction instruction's one changeover sentence (D3).
OLD_FORM = {('src/asuna/context_budget.py', 'delivered_history'), ('src/asuna/context.py', 'delivered_history'),
            ('src/asuna/affect.py', 'ref_index'), ('src/asuna/reflection_map.py', 'errands_from_program'),
            ('packages/cognition-core/src/compaction.js', 'people_from_program')}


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
        for line in path.read_text(encoding='utf-8').splitlines():
            if not line.strip().startswith(('//', '*', '/*')):
                yield from ((name, value) for value in JS_STRING.findall(line) if HAN.search(value))
    for prompt in ('turn_intake.md', 'turn_intake_thinking.md'):
        path = ROOT / 'src' / 'asuna' / 'resources' / 'prompts' / prompt
        yield path.relative_to(ROOT).as_posix(), path.read_text(encoding='utf-8')


def test_no_model_facing_text_names_a_block_by_its_code_name():
    # ADR-137 D1's census counted the keys the code writes and missed six strings that named a block in her notices
    # and tools (found 2026-11-29, `compaction-map.md` §7). This reads the strings themselves.
    table = json.loads(TABLE.read_text(encoding='utf-8'))
    names = sorted((name for name in table['blocks'] if '_' in name), key=len, reverse=True)
    code = re.compile(r'(?<![A-Za-z_.])(' + '|'.join(map(re.escape, names)) + r')(?![A-Za-z_])')
    found, read = set(), 0
    for name, value in model_facing_strings():
        read += 1
        found |= {(name, hit) for hit in code.findall(value)}
    assert read > 1000, read                     # it read the code, not an empty tree
    assert found - OLD_FORM == set(), sorted(found - OLD_FORM)
    assert OLD_FORM <= found, 'an old-form string went: drop it here too: %s' % sorted(OLD_FORM - found)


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
