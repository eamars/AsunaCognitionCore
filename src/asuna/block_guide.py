"""What her turns' blocks are for, said once in her role system prompt (ADR-056 rule 1).

A notice carries what changes; the turn instruction (`prompts/turn.md`), what each block is for and the rules for
reading memories are fixed text, so they sit in the system prompt, which is fixed per conversation. A block whose
`note` is the one written here arrives without it; a note worded for this turn (another text) stays with its block.
"""
from __future__ import annotations

from .config import prompt_path


# Blocks built only in home turns (context.py): an outside conversation's guide does not explain them (ADR-135 D4).
HOME_ONLY = ('switches_from_program', 'places_from_program', 'last_visits_from_program', 'errands_from_program',
             'elsewhere_from_program', 'credentials_from_program', 'restart_from_program', 'host_from_program',
             'self_review_from_program', 'dice_review_from_program', 'night_from_program', 'ideas_from_program',
             'recent_experience_from_program', 'peer_asides_from_program', 'lines_from_program',
             'memory_week_from_program', 'your_pictures_from_program')


def notes(faces=True, outside=False):
    """block key -> the explanations it may carry (a block worded per place has more than one). `outside`: an outside
    conversation's, which leaves out the blocks only home turns carry (HOME_ONLY).

    `faces`: this conversation can carry the platform's own faces (stickers.has_faces). The faces block
    cannot arrive where that does not hold, so its explanation is not said there either (the owner,
    2026-10-30: 367 characters of QQ-only text left the guide of every conversation that has no QQ).
    """
    from . import (affect, attend, context, credentials, dice, group_members, host_stops, lines, night, notes as _notes, notices,
                   outbound_files, outbound_media, places, questions, restarts, self_review, stickers, switches, waiting)
    found = {
        'recent_thoughts_from_program': (context.THOUGHTS_NOTE,),
        'understanding_update_from_program': (context.UNDERSTANDING_NOTE,),
        'people_from_program': (context.PEOPLE_NOTE,),
        'doc_refs_from_program': (context.DOC_REFS_NOTE,),
        'ideas_from_program': (context.IDEAS_NOTE,),
        'recent_experience_from_program': (context.EXPERIENCE_NOTE,),
        'notes_from_program': (_notes.RECEIVED_NOTE,),
        'notes_sent_from_program': (_notes.SENT_NOTE,),
        'notices_from_program': (notices.HELD_NOTE,),
        'passed_from_program': (attend.PASSED_NOTE,),
        'questions_from_program': (questions.BLOCK_NOTE,),
        'members_from_program': (group_members.BLOCK_NOTE,),
        'your_pictures_from_program': (outbound_media.OWN_PICTURES_NOTE,),
        'file_artifacts_from_program': (outbound_files.OFFER_NOTE,),
        'credentials_from_program': (credentials.CREDENTIALS_NOTE,),
        'places_from_program': (places.PLACES_NOTE,),
        'last_visits_from_program': (places.VISITS_NOTE,),
        'errands_from_program': (places.ERRANDS_NOTE,),
        'elsewhere_from_program': (places.ELSEWHERE_NOTE,),
        'lines_from_program': (lines.VIEW_NOTE,),
        'peer_asides_from_program': (lines.ASIDES_NOTE,),
        'stickers_from_program': (stickers.SEND_NOTE,),
        **({'faces_from_program': (stickers.FACES_NOTE,)} if faces else {}),
        'night_from_program': (night.NOTE,),
        'restart_from_program': (restarts.NOTE,),
        'host_from_program': (host_stops.NOTE,),
        'waiting_from_program': (waiting.NOTE,),
        'affect_from_program': (affect.PUBLIC_MOOD_NOTE,),
        'switches_from_program': (switches.NOTE,),
        'self_review_from_program': (self_review.NOTE,),
        'dice_review_from_program': (dice.REVIEW_NOTE,),
        **_tiered_notes(),
    }
    return {key: texts for key, texts in found.items() if not (outside and key in HOME_ONLY)}


def _tiered_notes():
    """The blocks tiered memory adds (ADR-062)."""
    from . import memory_tiers
    return {'things_from_program': (memory_tiers.THINGS_NOTE,), 'memory_week_from_program': (memory_tiers.WEEK_NOTE,)}


# How the delivery's own lines read (context-delivery.js writes them without their explanation).
DELIVERY = (
    ('unchanged_from_program', '这些块和本会话前面给出的一样，没有变化，仍以前面那份为准。'),
    ('repeated_from_program', '本会话里已经有的消息、记忆和你的心里话不再列：已经送达的话、群里接续的原话、'
                              '记忆和最近的心里话只给新的；一句话一次只给一次；任务的原话在眼前时'
                              '只给 original_input_id（那句的 _id）。'),
    ('restored_from_program', '对话刚压缩过，前面说没变、同前或不再重复的资料里，有的已经不在眼前了：这里列出的块在下面重新给出。'),
    ('same_as_before', '一个列表（一个块，或块里的一个列表）里，其余几条和本会话前面给出的一样，没再列出；后面写着它们的状态和编号，'
                       '要对哪条做事就照抄它的编号。'
                       '等你处理的那几条总会列出来。'),
)


def strip(context):
    """The context without the explanations the guide already gives. The whole list is asked for, whatever
    the conversation can carry: a block that arrived has its explanation in that conversation's guide.
    """
    known = notes()
    out = {}
    for key, value in context.items():
        if isinstance(value, dict) and value.get('note') in known.get(key, ()):
            value = {k: v for k, v in value.items() if k != 'note'}
        out[key] = value
    return out


# How her words leave, said once for the conversation (turn.md's {words} and {ending}), the same in every
# conversation: only speak speaks (ADR-129 D8, her words, agent line 0449).
WORDS = '你用工具做事；只有 `speak` 发得出去。写在正文里的话不发出去、也不进消息库——页面上它会显示出来，但那不是你说出去的话。'
ENDING = '结束：要说的话都用 `speak` 说；说完了、或者这次不想说，就调用 `end_turn`，也可以什么都不调用——这一次到此为止，不算漏了什么。'


def guide(config, faces=True, outside=False, intake=False):
    """The fixed text of her turns: how a turn goes, what each block is, how to read memories. `faces`: it can carry
    the platform's faces (stickers.has_faces), which is the only place its block's explanation is said. `intake`: the
    intake's (ADR-137 D1): every key of a notice says what it is, so there is no guide to the keys; how a turn goes and
    the memory-source rules stay, in the intake's words."""
    from .context import MEMORY_SOURCE_RULES, MEMORY_SOURCE_RULES_INTAKE
    from .role_tools import thinking_mode
    # ADR-099: where her thoughts come from the model's thinking, the steps do not ask for them.
    name = 'turn_intake' if intake else 'turn'
    turn = prompt_path(config, name + ('_thinking.md' if thinking_mode(config) else '.md')).read_text(encoding='utf-8').strip()
    turn = turn.replace('{words}', WORDS).replace('{ending}', ENDING)
    from . import memory_tiers
    if intake:
        lines = ['# 记忆的来源', MEMORY_SOURCE_RULES_INTAKE, '', '# 记忆放在哪', memory_tiers.told_text(config)]
        return turn + '\n\n' + '\n'.join(lines)
    lines = ['# 每次的资料', '带 _from_program 的块是程序事实；带 _at 的字段是你的钟面上的时刻，和程序给你的时钟是同一个钟。'
             '下面是各块的说明，块里不再重复；某块自己带的 note 是这一次特有的话，以它为准。']
    lines += ['- %s：%s' % pair for pair in DELIVERY]
    for key, texts in notes(faces, outside).items():
        lines.append('- %s：%s' % (key, '／'.join(texts)))
    lines += ['', '# 记忆的来源', MEMORY_SOURCE_RULES]
    lines += ['', '# 记忆放在哪', memory_tiers.told_text(config)]      # ADR-062 §4.3: once per conversation
    return turn + '\n\n' + '\n'.join(lines)
