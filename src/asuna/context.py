"""Builds what her turn shows her: `ContextBuilder.prepare` reads one event's scene, persona, relationship,
memories, history, tasks and other state, and returns the system text, the context blocks and a manifest of them.

The coordinator calls it for every turn. `order_context` puts the blocks in the persona's recall order (`BLOCKS`),
and long text is cut to the per-turn budget with a marker.
"""
from __future__ import annotations
import traceback
from types import SimpleNamespace
from . import clock
from .config import excerpt, redact_text
from . import errands as _errands, visibility
from . import intake as _intake
from . import handover as _handover
from .render import render_system, readable_sections, model_and_policy
from .documents import DocumentStore, render_markdown
from .persona_model import effective
from .evidence import canonical, sha
from .state import Store, Denied
from .people import People
from .familiarity import level as _familiarity_level, words as familiarity_words
from . import attend, caught_up, notices, own_mute
from .records import scenes as scene_records
from .records import messages as message_records
from .records import receipts as receipt_records
from .records import plans as plan_records
from .records import tasks as task_records
from .records import memories as memory_records
from .records import heads as head_records

from . import schedule_rules

# 跨场景只读联动（A2）：联动范围现算自配置
from . import scene_links

# 出站图片附件：本轮可引用清单 + 历史里的附件位
from . import outbound_media

# 主动机会给角色看的说明：只说清这是什么、她能选什么，不暗示她该说。
CHAIN_NOTE = ('群里在跟队形：好几个人接连发了同一样东西，没人叫你。要跟就发同样的东西：一句话就照抄；'
              '是表情包就先用 sticker 的 keep 收下那条的表情包 ref，再用 speak 发一个 kind=sticker 的 part（name 写你给它起的名字）。'
              '这一串程序只叫你这一次；跟不跟、怎么跟由你定，不跟就不发。')
PROACTIVE_NOTE = ('这是一段没有@你的群讨论。程序按这个场景的闸门（安静时段、群里现在的语速、'
                  '同一话题没被接话之前只试一次、不催问）判断现在可以问你一句；值不值得说、'
                  '说多少、还是继续旁听，都由你定。沉默不需要理由，也不因为"有机会"就该开口。'
                  'related_messages 里带 topic_id 的是这条话题线到目前为止的原话（含没@你的旁听行），'
                  '谁说的以行上的 speaker 为准。')
# The same in the intake's words (ADR-137 D1, map §10, her addition 「（里面有没@你的）」).
PROACTIVE_NOTE_INTAKE = ('这是一段没有@你的群讨论。程序按这个群的闸门（安静时段、群里现在的语速、同一话题没人接之前只试一次、'
                         '不催问）判断现在可以问你一句；值不值得说、说多少、还是继续旁听，都由你定。沉默不需要理由，'
                         '也不因为"有机会"就该开口。这条话题线到目前为止的原话在前面（里面有没@你的），是谁说的看每行的标签。')

# ADR-018 §5.7 (owner 2026-10-07): one sentence in public turns. No content from her other conversations.
# ADR-064 phase 2: where she speaks only through reply.
REPLY_SENT=('一次 speak 的 text 加起来平时 %d 行以内，硬线 %d 行：每一行都算，不管分成几条消息；'
            '空行不算，一个代码块算一行；表情包、图、戳、点表情不算。')
ONE_SELF = '你是一个人，同时在好几个对话里；在这里说的话，就是你说的。'
# ADR-079 §9.5: the one line of a turn where others spoke after the line that called her.
AMBIGUOUS = '叫你那条之后有 %d 条新话：%s。要引哪条就在 quote 写它的编号（只写数字），不写就不引用；一句话回好几条就不用引。'
AMBIGUOUS_MAX = 8


# Per-turn budget (ADR-009 revision): long text is cut with a marker; the full record stays readable.
HISTORY_ROW_CHARS = 1500
MEMORY_CHARS = 1200
EXPERIENCE_MESSAGE_CHARS = 160      # recent experience is headlines; recall reads the rest
EXPERIENCE_TASK_CHARS = 200
EXPERIENCE_MESSAGES = 20
EXPERIENCE_TASKS = 8
EXPERIENCE_PUBLICATIONS = 5
# What of a line her group continuity shows (the line it answers, its topic thread).
RELATED_FIELDS = ['text', 'author', 'direction', 'scene_seq', 'delivery_state', 'platform_reply_to', 'event.group_context',
                  'episode_id', 'occurred_at', 'receipt_at', 'received_at']
FINISHED_TASKS_SHOWN = 3              # task state: every open task, and only the last few finished
RECENT_THOUGHTS = 3          # ADR-011 §3.2: her last few thoughts in this scene carry into the next turn
# The parts a prepare or a recall times inside itself (tool_watch.part); `prepare.rest` is the rest of it.
FOUND_PARTS = ('prepare.search', 'prepare.deliver')

# ADR-009 §8.2: context blocks in the persona's recall order; keys never sorted.
BLOCKS = {
    'self_state': ('self_state_from_program', 'things_from_program', 'recent_thoughts_from_program',
                   'night_from_program'),
    'affect': ('affect_from_program', 'how_to_record_from_program'),
    'affect_proposals': ('affect_proposals_from_program',),
    'relationship': ('relationship', 'relationship_shared_from_program', 'people_from_program'),
    'ledgers': ('ledgers_from_program',),
    'rhythm': ('rhythm_from_program',),
    'memories': ('memories', 'memory_source_rules', 'coverage_from_program'),
    'history': ('delivered_history', 'undelivered_outbound_not_public', 'linked_scenes_from_program'),
    'tasks_plans': ('task_state_from_program', 'plans_from_program', 'clock_from_program',
                    'scheduled_plan_from_program', 'watching_from_program',
                    'credentials_from_program'),
    'recent_phrasing': ('recent_phrasing_from_program', 'speak_from_program'),
    'media': ('media_from_program', 'image_artifacts_from_program', 'file_artifacts_from_program',
              'your_pictures_from_program', 'sticker_candidates_from_program',
              'stickers_from_program', 'faces_from_program'),
    'group_continuity': ('group_continuity_from_program', 'watched_from_program', 'waiting_from_program',
                         'peer_asides_from_program'),
    'notes': ('note_from_program', 'notes_from_program', 'notes_sent_from_program', 'note_places_from_program'),
    'sender_identity': ('sender_identity',),
}
CONTEXT_HEAD = ('scene', 'speaker', 'woken_by_program', 'session_class')
SEGMENT_WORDS = {'face': '小黄脸', 'reply': '引用', 'at': '@', 'image': '图', 'record': '语音', 'mface': '表情包'}


def calling_line(source, event):
    """The number of the line that called her, in the form of a label line's, else None (ADR-108 D2, A3; ADR-137 D2):
    the notice names that line by it, a platform line and a line from the local chat alike. A turn the program opened
    has no calling line."""
    if source and source.get('scene_seq') and (event.get('episode_kind') or 'external')=='external':
        return '〔%d〕'%source['scene_seq']
    return None


def landing_lost(verification):
    """The parts of her delivered line the platform did not store, in words; None when it stored what was sent."""
    if not isinstance(verification, dict) or verification.get('result') != 'segment_mismatch':
        return None
    stored = list(verification.get('stored_segments') or [])
    lost = []
    for kind in verification.get('sent_segments') or []:
        if kind in stored:
            stored.remove(kind)
        elif kind != 'text':
            lost.append(SEGMENT_WORDS.get(kind, kind))
    return ('平台收下了这句，但%s没落成：对方看到的没有它' % '、'.join(dict.fromkeys(lost))) if lost else None


# A queued line has not left: recall takes it out (SPEAK_RECALL), so it reads as not sent, not as one on its way.
UNDELIVERED_WORDS = {'READY': '还没发', 'QUEUED_EXTERNAL': '排着队，还没发出去', 'SENDING': '在发', 'FAILED': '没发出去',
                     'UNKNOWN': '平台没给准话：多半已经发出去了，先看看那边有没有再决定，别直接重发'}
# What these blocks are for, said once in her system prompt (block_guide.py, ADR-056).
IDEAS_NOTE = ('这是你的「改进想法」本里还没处理完的想法（来自你自己，或你动手做事时）。逐条用 ideas 的 review 写下处理结果'
              '（采纳、暂缓或放弃，附理由）；采纳的用 delegate 动手去做，做的时候带开发工具，'
              '改动只经 development_publish 生效。灵感可以来自别人，写进代码、技能和文档的东西不能带别人的个人信息。')
EXPERIENCE_NOTE = ('真实历史片段与行动结果；每条保留来源场景。别人的原话只列你私人的对话；群和别人的私聊里只列你自己'
                   '说过的话，那边的情况心跳时看能去的地方。想把那边的东西带回来，用想法本或夜间沉淀，写成你自己的话。')
DOC_REFS_NOTE = ('你能引用的文档小节：写文档、记想法或记感受要指向某一节时，照抄这里的 doc:… 引用。')
THOUGHTS_NOTE = '这是你此前在这里的心里话（最近的在最后），是当时的看法，不是说出口的话。'
# Said once in her system prompt (block_guide), not in every turn (measured 2026-10-16: in 92% of turns).
PEOPLE_NOTE = ('叫你的人：开启这一次的人，和排在后面 @ 你、回你的人；熟悉程度、那一档的态度，和你写过的一句话（short 是人那层的，'
               'here 是这里那层的；那层还没写 short 时给的是全文 short_body、here_body）。本会话里给过、还在眼前的不再给；同一个人两份都在眼前时，以后给的为准。short 是给你自己的提示，'
               '不是要说出口的话。完整的理解用 recall 的 person 读；没写过的人只有熟悉程度。')
# The same in the intake (ADR-137 D1): the entry's keys by the words the entry shows them under.
PEOPLE_NOTE_INTAKE = ('叫你的人：开启这一次的人，和排在后面 @ 你、回你的人；熟悉程度、那一档的态度，和你写过的一句话'
                      '（「你写过的对这个人的理解（简短）」 是人那层的，「你在这里对这个人的理解（简短）」 是这里那层的；'
                      '那层还没写 「你写过的对这个人的理解（简短）」 时给的是全文 「你写过的对这个人的理解」、「你在这里对这个人的理解」）。'
                      '本会话里给过、还在眼前的不再给；同一个人两份都在眼前时，以后给的为准。'
                      '「你写过的对这个人的理解（简短）」 是给你自己的提示，不是要说出口的话。'
                      '完整的理解用 recall 的 person 读；没写过的人只有熟悉程度。')
UNDERSTANDING_NOTE = ('有值得留下的理解变化时，用 understand_person 写下那一层完整的新理解（两层各自一次最多写一次）；无需每轮更新。'
                      '本轮上下文里的 derived_summary 也会被程序一并登记成这次理解的来源（按本轮实际展示与当前场景/纪元复核，不用你填 ID）；'
                      '同一批原文已经进过这条关系时，程序记为未提交并给出原因，那不算你改过自己。群场景里只有 about_current_speaker '
                      '说有当前说话人自己的话的摘要，才会被登记成这条关系的来源，盖不到人的摘要会带着原因记为未登记（照样给你看，只是不算这个人的证据）。')
MEMORY_SOURCE_RULES = ('reported_speech 是那个人说过的话，不是核实过的事实；同一人的原话按 scene_seq 从旧到新排，'
                       '这个人自己的东西、喜好和更正，以这个人较新的明确说法为准。public_statement 只证明说过，答应不等于做到；'
                       'character_interpretation 是你当时的理解或猜测。旧说法再出现不推翻已有的更正；旧记录是历史，再想起它不是新经历。'
                       'derived_summary 是程序从一段原文整理的摘要：source_window 是它覆盖的 scene_seq 范围，'
                       'source_event_ids 能回读原文；它只证明那段里说过什么，和同一人较新的明确说法冲突时以说法为准，'
                       '要细节就回读。摘要的 who 是那段里说话的人，about_current_speaker 说明它算不算眼前这个人的话；'
                       'corrections 和 corrected_by 是程序按真实回复算出的更正，有就以更正后的为准。人按标签分，名字会重复、会改，标签不会。')
# The same rules in the intake's words (ADR-137 D1): each names what her notice shows.
MEMORY_SOURCE_RULES_INTAKE = ('算作「别人说的」是那个人说过的话，不是核实过的事实；同一个人的原话按那一行的编号从旧到新排，'
                              '这个人自己的东西、喜好和更正，以这个人较新的明确说法为准。「我说出口的」只证明说过，答应不等于做到；'
                              '「我自己的判断」是你当时的理解或猜测。旧说法再出现不推翻已有的更正；旧记录是历史，再想起它不是新经历。'
                              '「整理出来的摘要」是程序从一段原文整理的：「盖到的那一段」是它覆盖的那几行，原文能用 recall 回读；'
                              '它只证明那段里说过什么，和同一个人较新的明确说法冲突时以说法为准，要细节就回读。'
                              '摘要的「这段里说话的人」是那段里说话的人，「和眼前这个人」说它算不算眼前这个人的话；'
                              '「后来的更正」和「被哪条更正了」是程序按真实回复算出的更正，有就以更正后的为准。'
                              '人按标签分，名字会重复、会改，标签不会。')

def refs(context):
    """Every id she may cite in this turn: the turn's own event, ref_index, the document sections, and the memories and
    tasks shown in their own blocks; under the intake (ADR-137 D1) also the lines she may name by their place."""
    event_id=context['event'].get('event_id') if isinstance(context.get('event'),dict) else None
    return list(dict.fromkeys([*([event_id] if event_id else []),*(context.get('ref_index') or []),
                               *(context.get('doc_refs_from_program') or []),
                               *[m.get('_id') for m in context.get('memories') or [] if isinstance(m, dict) and m.get('_id')],
                               *[t.get('_id') for t in context.get('task_state_from_program') or []
                                 if isinstance(t, dict) and t.get('_id')],
                               *(places(context).values() if _intake.on() else ())]))


def line_places(facts):
    """A memory that is a person's line, by that line (ADR-137 D1, map G3): where it is when not here, then its number;
    after the labels, which say where. Only under the intake (the line's number is kept only then)."""
    for fact in facts or []:
        if isinstance(fact,dict) and isinstance(fact.get('line_seq'),int):
            fact['line_place']=(fact.get('scene') or '')+'〔%d〕'%fact.pop('line_seq')
    return facts


def places(context):
    """What she may name by its place in this turn (ADR-137 D1, map G3), place -> the id the program keeps: 这条 the
    line that called her, 〔n〕 a line of this conversation the turn shows, a memory that is a line by that line."""
    out={}
    if context.get('ref_index'):
        out['这条']=context['ref_index'][0]
    group=context.get('group_continuity_from_program') if isinstance(context.get('group_continuity_from_program'),dict) else {}
    for row in [*(context.get('delivered_history') or []),*(group.get('related_messages') or []),
                *(group.get('current_speaker_tail') or [])]:
        if isinstance(row,dict) and isinstance(row.get('scene_seq'),int) and row.get('_id') and not row.get('scene'):
            out.setdefault('〔%d〕'%row['scene_seq'],row['_id'])
    for fact in context.get('memories') or []:
        if isinstance(fact,dict) and fact.get('line_place') and fact.get('_id'):
            out.setdefault(fact['line_place'],fact['_id'])
    return out


def cited(context, value):
    """The id a place she wrote stands for (这条, 〔12〕 or 12, 某群〔12〕), else the value as she wrote it."""
    text=str(value).strip() if isinstance(value,str) else value
    if not isinstance(text,str):
        return value
    found=places(context)
    if text in found:
        return found[text]
    bare=text.strip('〔〕[]「」 ')
    return found.get('〔%s〕'%bare,value) if bare.isdigit() else value


def shown_refs(context):
    """What a refusal lists as usable under the intake: the places, then the ids still shown (memories that are not a
    line, tasks, document sections)."""
    named=places(context)
    ids=set(named.values())
    return [*named,*[ref for ref in refs(context) if ref not in ids and not str(ref).startswith(('in-','channel-'))
                     and ref!=(context.get('event') or {}).get('event_id')]]


CONTEXT_TAIL = ('understanding_update_from_program', 'action_capabilities_from_program', 'proactive_from_program',
                'recent_experience_from_program')
# Read right before the turn's trigger: where her words cannot go out (own_mute.py).
BESIDE_EVENT = ('muted_here_from_program',)


def catch_up(store, scene, rows, now_ts=None):
    """A group's history for her turn (newest first): the last 12 lines, plus every line since she last spoke
    there, reaching back at least 10 and at most 60 minutes (attend.py's window), at most 40 lines. A group she
    lets rest gives its lines of the last day instead."""
    from .config import character_id
    from . import focus
    now_ts = now_ts or clock.now().timestamp()
    if not focus.active(store, scene):
        # ADR-039: she has not been following a resting group; what was said there in the last day (at most the
        # MAX_LINES the query read) tells her what an @ is about.
        day = now_ts - focus.DAY.total_seconds()
        return [row for row in rows if (attend._seconds(caught_up.said_at(row)) or day) >= day]
    mine = message_records.spoken(store, scene['_id'], author=character_id(store.config)).first(
        newest_first=True, fields=['scene_seq'])
    since = (mine or {}).get('scene_seq') or 0
    floor, always = now_ts - attend.WINDOW_MAX_MINUTES * 60, now_ts - attend.WINDOW_MIN_MINUTES * 60
    kept = []
    for index, row in enumerate(rows):
        at = attend._seconds(caught_up.said_at(row))
        recent = at is not None and at >= floor and (row.get('scene_seq', 0) > since or at >= always)
        if index >= 12 and not recent:
            break
        kept.append(row)
    return kept


def order_context(context, order=None):
    """Fixed head, ordered blocks (persona order, then the core default for the rest), fixed tail."""
    blocks = [b for b in (order or []) if b in BLOCKS] + [b for b in BLOCKS if b not in (order or [])]
    keys = [*CONTEXT_HEAD, *[k for b in blocks for k in BLOCKS[b]]]
    rest = [k for k in context if k not in keys and k not in CONTEXT_TAIL and k not in ('ref_index', 'event')
            and k not in BESIDE_EVENT and not k.endswith('_from_host')]
    tail = [*CONTEXT_TAIL, *[k for k in context if k.endswith('_from_host')], 'ref_index', *BESIDE_EVENT, 'event']
    return {k: context[k] for k in [*keys, *rest, *tail] if k in context}


def _section_view(section):
    # The id she copies is shown as `section`, the name write_document and recall take it by (ADR-060).
    return {('section' if k == 'sid' else k): section[k]
            for k in ('sid', 'heading', 'body', 'visibility', 'entry_date', 'tags') if k in section}


def ledger_block(docs, cls, scene=None):
    """Every ledger she can read here, each within its per-turn limit (context_budget.note_view). A section that says
    someone said something shows the line it rests on (ADR-108 D2), as `scene` reads it. Only the ledgers are read
    (`DocumentStore.of_kind`), never the other documents or a running record."""
    from .carried import placed, sections as carried_sections
    from .context_budget import NOTE_CHARS, note_view
    from . import memory_tiers
    out = []
    for slug, revision, content in docs.of_kind('ledger'):
        sections = carried_sections(placed(docs.store, docs.persona, slug, content), cls)
        if sections:
            kept, about = note_view(sections, NOTE_CHARS['ledger'])
            sources = memory_tiers.sources(docs.store, docs.persona, slug, scene)
            out.append({'doc': slug, 'revision': revision, 'title': content.get('title'),
                        'sections': [{**_section_view(s), **({'source': sources[s['sid']]} if sources.get(s['sid']) else {})}
                                     for s in kept], **about})
    return out


INVENTED_MARK = '（自述编写，非共同经历）'




# Where a recalled record comes from, in the words her own items use (memory_tiers.FROM_NATURE).
MEMORY_FROM = {'reported_speech': '别人说的', 'public_statement': '我说出口的', 'derived_summary': '整理出来的摘要',
               'character_interpretation': '我自己的判断'}

def _errand_from_here(store, event):
    """Whether this home turn may send her on an errand (ADR-066; role_tools.ERRAND_FROM): someone speaking, her plan
    due, a note of hers from home, or a note from outside that carries the owner's own line."""
    kind = event.get('episode_kind') or 'external'
    if kind in ('external', 'scheduled'):
        return True
    if kind != 'note':
        return False
    from . import notes
    first = notes.opening_for(store, event) or {}
    return first.get('trust') == notes.TRUSTED or bool(first.get('owner_line'))


class ContextBuilder:
    def __init__(self, store: Store, retrieval=None):
        self.store,self.retrieval=store,retrieval
        self.pilot=None    # the item index the Host attaches (memory_pilot.py); tiered memory reads its items

    def _reply_context(self, rows, scene, *, keep_event=False):
        """Keep transport reply attribution when projecting scoped history."""
        for row in rows:
            event = row.get('event', {}) if keep_event else row.pop('event', {})
            group = event.get('group_context', {})
            if group:
                row['mentioned_account_ids'] = group.get('mentioned_account_ids', [])
            reply = row.pop('platform_reply_to', None) or group.get('reply_to') or (event.get('reply') or {}).get('reply_to')
            if not reply:
                continue
            row['reply_to'] = reply
            from .channels import reply_parent
            source = scene_records.get(self.store, row.get('scene_id', scene['_id']))
            parent = reply_parent(self.store, source or scene, reply,
                                  row.get('occurred_at') or row.get('receipt_at') or row.get('received_at'))
            # The quoted line in the one form every pointer has (ADR-079 §9.3); unknown to the program, said so.
            row['quotes'] = People(self.store).pointed(source or scene, parent) if parent else '一条更早的消息'
        return rows

    def _merge_linked_history(self, own, scene, read, projection):
        """把联动场景的最近几条按「有效时间」归并进这一轮的上下文窗口。

        排序不能再拿 scene_seq 比：那是每个场景自己的序号，跨场景不可比。时间口径与查询侧一致
        （平台回执 ＞ 本机送达回执 ＞ 入站发生时刻 ＞ 落库时刻），每条行上带 scene_id，
        她能看出这句话是在哪个入口说的。联动场景的行只是给她看的历史，不是这个场景的新输入。
        """
        rows = []
        for scene_id in read['linked_scenes']:
            rows.extend(message_records.said(self.store, scene_id, scene['policy_epoch']).rows(
                newest_first=True, limit=12, fields=list(projection)))
        if not rows:
            return own
        merged = list(own) + rows
        for row in merged:
            row['scene_id'] = row.get('scene_id') or scene['_id']
        times = scene_links.message_times(self.store, merged)
        merged.sort(key=lambda row: (times.get(row['_id'], ('', ''))[0],
                                     row.get('scene_id', ''), row.get('scene_seq') or 0),
                    reverse=True)
        return merged[:12]

    def _line_place(self, scene, memory_id):
        """Where the line a chunk memory was cut from is (ADR-137 D1, map G3): 〔n〕 here, or the conversation's name and
        its number there; None for a memory that is not one person's line."""
        unit = memory_records.get(self.store, memory_id, fields=['kind', 'scene_seq', 'scope_key', 'source_event_ids']) \
            if memory_id else None
        if not unit or unit.get('kind') != 'chat_chunk' or not isinstance(unit.get('scene_seq'), int):
            return None
        where = '' if unit.get('scope_key') == scene['scope_key'] else (People(self.store)._scope_title(unit.get('scope_key'), scene) or '')
        return '%s〔%d〕' % (where, unit['scene_seq'])

    def recent_thoughts(self, scope, zone):
        """Her last thoughts here, each with when she had it on her clock face: a stamp, not "how long ago", which would
        change the block every turn with nothing new in it."""
        from . import reasons
        rows=memory_records.of_kind(self.store,'monologue',scope=scope,status='active',by='formed_at').rows(
            newest_first=True,limit=RECENT_THOUGHTS,fields=['body_markdown','formed_at','episode_id','source'])
        out=[]
        for row in reversed(rows):
            when=schedule_rules.line_stamp(zone,row.get('formed_at'))
            # _id lets the Host leave out a thought her session still shows where she wrote it (context-delivery.js).
            then=reasons.then(self.store,row)
            out.append({'_id':row['_id'],'thought':reasons.shown(row,MEMORY_CHARS),      # ADR-099: a summary short
                        **({'when':when} if when else {}),**({'then':then} if then else {})})
        return out

    def own_thoughts_elsewhere(self, scene, query):
        """At home, what she herself thought in her groups about this (her monologue there, never their talk):
        each with the group's name and the time she thought it."""
        if not self.retrieval:
            return []
        from . import reasons
        groups={s['scope_key']:s for s in scene_records.of_kind(self.store, 'group', fields=['scope_key','policy_epoch','kind','channel_id'])}
        units=self.retrieval.own_thoughts([(key,s.get('policy_epoch',1)) for key,s in groups.items()],query)
        people=People(self.store)
        zone=schedule_rules.her_zone(self.store.config)
        moment=clock.now()
        out=[]
        for unit in units:
            item={'_id':unit['_id'],'where':people.scene_title(groups.get(unit['scope_key'])),
                  'thought':reasons.shown(unit,MEMORY_CHARS)}
            when=self.when(unit,zone,moment)
            if when:item['when']=when
            then=reasons.then(self.store,unit)
            if then:item['then']=then
            out.append(item)
        return out

    def said_at(self, unit):
        """When a memory's source was said: a thought when she had it; a chunk its line, a summary its last line."""
        if unit.get('kind')=='monologue':
            return unit.get('formed_at')
        seq=unit.get('scene_seq')
        if seq is None:
            seq=(unit.get('source_window') or [None])[-1]
        scope=unit.get('scope_key') or ''
        if seq is not None and scope.startswith('scene:'):
            row=message_records.at(self.store,scope[len('scene:'):],seq,
                                   fields=['received_at','receipt_at','occurred_at','event.raw','event.occurred_at'])
            said=row and caught_up.said_at(row)
            if said:
                return said
        return unit.get('occurred_at') or unit.get('formed_at') or unit.get('generated_at')

    def when(self, unit, zone, moment):
        """A recalled record's time as her history lines show it: '10/11 19:16'. A stamp, not "how long ago",
        which would change with every turn and read on the speaker's terms (ADR-056 rule 2, her ask 2026-10-14)."""
        return schedule_rules.line_stamp(zone,self.said_at(unit))

    def prepare(self, event: dict, persona='P1', recall=False, turn_kind=None):
        """`turn_kind`: a recall's own turn kind, for the shadow pilot's row only. A turn of a kind whose message is
        program text (memory_tiers.PROGRAM_TEXT_KINDS) counts nothing it brings up; a recall always counts."""
        from .tool_watch import part
        try:
            with part('prepare.rest', less=FOUND_PARTS):
                return self._prepare(event, persona, recall, turn_kind)
        finally:
            from .people import anchors_shown
            anchors_shown(event['scene_id'])        # her thought under a line of hers: once a turn

    def recall(self, event, persona='P1', turn_kind=None):
        """What her recall reads of a turn built for its query: `memories`, and `coverage_from_program` and
        `held_back_from_program` when there are any. They are `prepare(event, persona, recall=True)`'s, built by the
        same code (`_in_view`, `_memories`) without the turn's other blocks (role_tools.tool_recall)."""
        from .tool_watch import part
        try:
            with part('prepare.rest', less=FOUND_PARTS):
                scene=scene_records.authorize(self.store, event['scene_id'], event['person_id'])
                moment=schedule_rules.now_utc()
                session_class=visibility.session_class(self.store.config,self.store,scene,event['person_id'])
                read,_,_,tail_sources=self._in_view(scene,event)
                # A recall reaches her items of any age (no age bound) and shows no presence cue (no history lines).
                found=self._memories(event,persona,scene,session_class,read,tail_sources,moment,
                                     recall=True,turn_kind=turn_kind,age_bound={})
                out={'memories':found['facts']}
                if found['coverage']:
                    out['coverage_from_program']=found['coverage']
                if found['held_back']:
                    out['held_back_from_program']=found['held_back']
                People(self.store,persona).memories(out['memories'],scene,event['person_id'])
                line_places(out['memories'])
                return out
        finally:
            from .people import anchors_shown
            anchors_shown(event['scene_id'])        # as a prepare does

    def _in_view(self, scene, event):
        """What a turn sees of its conversation, the same for the turn and for her recall: the conversations it reads
        (`read`), the line that called her (`source`, None in a turn the program opened), the history rows newest first
        as stored (a group's catch-up, a linked conversation's lines merged in), and `tail_sources`, the ids of what
        she still sees there (those rows, her last thoughts here, the lines queued behind the calling one), which the
        memories leave out."""
        scope=scene['scope_key']
        read=scene_links.read_scope(self.store.config,scene)
        from .ingress import episode_id
        source = message_records.get(self.store, 'in-' + episode_id(event))
        # Newly accepted/future queued inputs must not enter an earlier turn.
        history_said = message_records.said(self.store, scene['_id'], scene['policy_epoch'],
                                             **({'heard_before': source['scene_seq']} if source else {}))
        history_projection={'text':1,'author':1,'direction':1,'delivery_state':1,'platform_event_id':1,
            'platform_reply_to':1,'event.group_context':1,'scene_seq':1,'episode_id':1,'received_at':1,'receipt_at':1,
            'attachment':1,'attachment_skipped':1,   # 附件位：只多带这两个小字段，字节仍在 BlobStore
            'delivery_basis':1,                      # a picture the local sink delivered counts as sent (ADR-129 D4)
            'occurred_at':1,'event.raw.'+caught_up.CATCHUP_KEY:1,   # a caught-up line shows when it was said
            'platform_receipt.response.verification':1,   # what of her line the platform really stored
            'event.raw.asuna_notice':1,                   # a platform notice is the program's line (notices.py)
            'recalled_at':1}                              # a line of hers she took back (role_tools._recall_part)
        if read['linked_scenes']:
            # 只在真联动时多带这几个字段：归并要有可比的时间，行上也要能看出是哪个入口说的。
            history_projection=dict(history_projection,scene_id=1,occurred_at=1,receipt_at=1,
                                    receipt=1,received_at=1)
        history=history_said.rows(newest_first=True,limit=attend.MAX_LINES if scene['kind']=='group' else 12,
                                   fields=list(history_projection))
        if scene['kind']=='group':
            history=catch_up(self.store,scene,history)
        if read['linked_scenes']:
            history=self._merge_linked_history(history,scene,read,history_projection)
        tail_sources={x for m in history for x in (m['_id'],m.get('platform_event_id')) if x}
        # Her last few thoughts here reach every turn (recent_thoughts, or still on screen): in view like these lines.
        tail_sources.update(m['_id'] for m in memory_records.of_kind(
            self.store,'monologue',scope=scope,status='active',by='formed_at').rows(
            newest_first=True,limit=RECENT_THOUGHTS,fields=['_id']))
        if source:
            for queued in message_records.inbound(self.store, scene['_id'], from_seq=source['scene_seq'],
                                                  by=None).rows(fields=['platform_event_id']):
                tail_sources.update((queued['_id'], queued.get('platform_event_id')))
        return read,source,history,tail_sources

    def _memories(self, event, persona, scene, session_class, read, tail_sources, moment, *, recall, turn_kind,
                  age_bound, history_lines=()):
        """What the turn's message, or her recall's query, brings up, the same for the turn and for her recall: the
        memories block before its labels (`facts`: the retrieval's entries as she reads them, then her own items),
        the retrieval's entries (`memories`) and manifest (`retrieval`), the items it brought up and the carried ones
        it would have (ADR-096), and the held-back and coverage lines (or None). `history_lines`: the lines the turn
        delivers, for the presence cue (a turn's, not a recall's)."""
        from . import memory_tiers
        from .tool_watch import part
        scope=scene['scope_key']
        # ADR-117 D1: a turn whose message is program text brings memories up but counts nothing (no use, no
        # memorable moment, no rehearsal, no program score, no came-back count); her own recall in it counts.
        counts=recall or (turn_kind or event.get('episode_kind') or 'external') not in memory_tiers.PROGRAM_TEXT_KINDS
        own=[]
        brought_up=[]                    # her own items this turn's retrieval brought up (ADR-096)
        would_surface=[]                 # carried items it would have brought up, had they not been carried
        if self.retrieval:
            try:
                from .persona_model import effective as _effective
                from .render import model_and_policy as _model_and_policy
                _m,_p=_model_and_policy(self.store,persona)
                with part('prepare.search'):
                    memories, retrieval_manifest=self.retrieval.search(scope,scene['policy_epoch'],event['text'],exclude_sources=tail_sources,
                                                                       coverage_floor=_effective(_m,'memory.coverage_floor',_p) or 0,
                                                                       forgetting={k:_effective(_m,'memory.forgetting.'+k,_p) for k in ('half_life_days','half_life_messages','step_back_below')},
                                                                       record_use=counts,automatic=not recall,
                                                                       linked_scopes=read['linked_scope_keys'],
                                                                       private_scope=visibility.owner_private_scope(persona)
                                                                           if session_class==visibility.OWNER_PRIVATE else None)
            except (Denied, PermissionError):
                raise
            except Exception:
                # Authorization, persona and direct scoped history already
                # succeeded. Optional RAG must not prevent diagnosis/chat.
                memories=[]
                retrieval_manifest={'path':'scoped_history_without_rag','vector_verified':False,
                                    'error':redact_text(traceback.format_exc(),self.store.config)}
            if self.pilot is not None and isinstance(event.get('text'),str):
                self.pilot.submit()    # wakes the item index off the reply path (memory_pilot.Pilot)
            if self.pilot is not None and isinstance(event.get('text'),str):
                # ADR-062: two of the six slots for her own items at hand (a recall reaches put-away ones too).
                try:
                    _private=visibility.owner_private_scope(persona) if session_class==visibility.OWNER_PRIVATE else None
                    with part('prepare.deliver'):
                        own,would_surface=memory_tiers.deliver(self.store,persona,self.pilot,self.retrieval,event['text'],
                                                 {'global-safe',scope,*([_private] if _private else [])},scene['_id'],
                                                 recall=recall,counts=counts,excerpt_chars=MEMORY_CHARS,**age_bound)
                except Exception:
                    own,would_surface=[],[]
                if own:
                    memories=memories[:memory_tiers.SLOTS-len(own)]
                brought_up=[item['_id'] for item in own] if counts else []
                if not recall:
                    # ADR-097: what came back is counted (D5; not in a program-text turn, ADR-117 D1, where the cue
                    # never fires either: it is for someone's line), and one line of presence for a word her other
                    # groups know may take a free own-item slot (D2).
                    try:
                        from . import crossing as _crossing
                        for item in own if counts else ():
                            word=item['why'][len(memory_tiers.BROUGHT_BY.split('%s')[0]):-1] if item.get('why') else None
                            _crossing.fired(self.store,persona,'note',scene,event,ref=item['_id'],word=word,
                                            by='word' if word else 'meaning')
                        _cue=_crossing.cue(self.store,persona,scene,event,history_lines,own,
                                           schedule_rules.her_zone(self.store.config),
                                           free=len(own)<memory_tiers.OWN_SLOTS)
                    except Exception:
                        _cue=None
                    if _cue:
                        own=[*own,_cue]
                        memories=memories[:memory_tiers.SLOTS-len(own)]
        else:
            readable=[('global-safe',1),(scope,scene['policy_epoch'])]
            if session_class==visibility.OWNER_PRIVATE:
                readable.append((visibility.owner_private_scope(persona),1))
            memories=memory_records.readable(self.store,readable,by='_id').rows(limit=6,fields=memory_records.UNVECTORED)
            retrieval_manifest={'path':'scoped_recent_development_fallback','vector_verified':False}
        # scope_key 一起给出：联动场景召回的记忆要说得清是从哪个场景来的，不然「他说过」会没头没尾。
        facts=[{k:m[k] for k in ('_id','body_markdown','epistemic_type','kind','source_event_ids','source_window','generated_at','status','historical_sources','speaker','scene_seq','occurred_at','scope_key','segment_index','segment_count','participants','source_by_speaker','attribution','corrected_by','entry_type','invented') if k in m} for m in memories]
        units={m['_id']:m for m in memories}
        memory_zone=schedule_rules.her_zone(self.store.config)
        for fact in facts:
            # The whole unit stays readable through recall/read; the turn carries a bounded excerpt.
            fact['body_markdown']=excerpt(fact.get('body_markdown'),MEMORY_CHARS)
            unit=units.get(fact['_id']) or {}
            # When it was said, on the same clock face as her history lines, so today and yesterday read apart.
            when=self.when(unit,memory_zone,moment)
            if when:fact['when']=('盖到 '+when) if fact.get('epistemic_type')=='derived_summary' else when
            if fact.get('kind')=='monologue':
                # One of her past thoughts: what she did then (reasons.py).
                from . import reasons
                if unit.get('source')=='thinking':
                    # ADR-099: another model's summary, marked; short in a turn, longer when she recalls it.
                    fact['body_markdown']=reasons.shown(unit,MEMORY_CHARS,recall=bool(recall))
                then=reasons.then(self.store,unit)
                if then:fact['then']=then
            if fact.get('invented'):
                # Fixed mark on every injection of persona-authored, not shared, history (MEMORY §5).
                fact['body_markdown']=INVENTED_MARK+fact['body_markdown']
        # derived_summary 显式与 public_statement 同层：它是程序按原文整理的转述，既不是
        # 角色的看法也不是人物亲口陈述。摘要没有 scene_seq/segment_index，同层内不抢位。
        facts.sort(key=lambda m:({'character_interpretation':0,'public_statement':1,'derived_summary':1,'reported_speech':2}.get(m.get('epistemic_type'),1),m.get('scene_seq',0),m.get('segment_index',0)))
        for fact in facts:
            # Only what she reads (ADR-060, her review 2026-10-14): where it comes from as a word, when it was said,
            # and the source ids she reads the original lines back by; storage state, ordering numbers and a second
            # copy of the time stay the program's.
            fact['from']=MEMORY_FROM.get(fact.pop('epistemic_type',None),'别处来的')
            if _intake.on() and fact.get('kind')=='chat_chunk' and isinstance(fact.get('scene_seq'),int) \
                    and len(fact.get('source_event_ids') or [])==1:
                # ADR-137 D1 (map G3): a memory that is a person's line is named by that line, and by which part of it
                # when the line is longer than one chunk; where it is said with the other names (_finish).
                fact['line_seq']=fact['scene_seq']
                if (fact.get('segment_count') or 1)>1:
                    fact['line_part']='第 %d 段，共 %d 段'%(int(fact.get('segment_index') or 0)+1,int(fact['segment_count']))
            for key in ('status','kind','scene_seq','segment_index','segment_count'):
                fact.pop(key,None)
            if not fact.get('historical_sources'):fact.pop('historical_sources',None)
            if fact.get('when'):
                fact.pop('occurred_at',None);fact.pop('generated_at',None)
        facts.extend(own)
        # Recall is said in words only when it falls short (AGENTS.md: interpreted state); the score stays in the manifest.
        # A recall she asked for says what it held back because she still sees it, and where that is.
        in_view=(retrieval_manifest.get('in_view') or []) if recall else []
        held_back=None
        if in_view:
            said=sorted(filter(None,(self.said_at(u) for u in memory_records.many(self.store,in_view).each(
                fields=['kind','scene_seq','source_window','scope_key','occurred_at','formed_at','generated_at']))))
            earliest=schedule_rules.line_stamp(memory_zone,said[0]) if said else ''
            held_back='另有 %d 条相关的没重复给：都在你眼前这段对话里%s。'%(len(in_view),'（最早是 %s 那条）'%earliest if earliest else '')
        coverage_block=None
        if retrieval_manifest.get('coverage')=='insufficient' and not (held_back and not memories):
            coverage_block=('关于眼前这件事，没有想起相关的记忆。' if not memories
                            else '想起来的这些和眼前的事关系不大。')
        return {'facts':facts,'memories':memories,'retrieval':retrieval_manifest,'brought_up':brought_up,
                'would_surface':would_surface,'held_back':held_back,'coverage':coverage_block}

    def _prepare(self, event, persona, recall, turn_kind):
        """Builds her turn: each step adds its blocks to the context in this order, which is the order of its keys
        (order_context keeps the unlisted ones as added); the locals the steps share travel in one frame."""
        f=SimpleNamespace(event=event,persona=persona,recall=recall,turn_kind=turn_kind)
        self._turn_frame(f)
        self._history_rows(f)
        self._task_and_plan_rows(f)
        self._scene_blocks(f)
        self._home_offers(f)
        self._notes_and_plan(f)
        self._group_continuity(f)
        self._tools(f)
        self._affect(f)
        self._turn_cues(f)
        return self._finish(f)

    def _turn_frame(self, f):
        """The turn's frame: the scene, its class and place, the rendered system text, the persona body, the relationship
        and person heads, her self state and what she carries here; the memory tiers' due lapses first (not in a
        recall)."""
        event,persona,recall=f.event,f.persona,f.recall
        scene=scene_records.authorize(self.store, event['scene_id'], event['person_id'])
        shown_stops=[]                  # the outages this turn shows (host_from_program, home turns only)
        from . import memory_tiers
        age_bound={}                    # what may come up by itself outside recall (memory_tiers.within_age)
        over_left=False                 # a place still over its identity ceiling, its choice for a home turn to show
        if not recall:
            # ADR-062: the lapses due, before anything is read for the turn (at most every TICK_SECONDS in this
            # process). Every item already has its row: a write makes it (ADR-117 B3), the process start syncs.
            from .persona_model import effective as _tier_effective
            from .render import model_and_policy as _tier_model
            _tm,_tp=_tier_model(self.store,persona)
            memory_tiers.tick_due(self.store,persona)
            # ADR-117 L3: a place over its identity ceiling, once the home turn that showed her the choice has ended.
            over_left=memory_tiers.lapse_due(self.store,persona)
            age_bound={'half_life_days':float(_tier_effective(_tm,'memory.forgetting.half_life_days',_tp) or 30),
                       'step_back_below':float(_tier_effective(_tm,'memory.forgetting.step_back_below',_tp) or 0.1)}
        scope=scene['scope_key']
        moment=schedule_rules.now_utc()          # 本轮只用一个时刻：算下一次钟点与给她看的钟面同源
        session_class=visibility.session_class(self.store.config,self.store,scene,event['person_id'])
        place=visibility.place(self.store.config,self.store,scene,event['person_id'])
        from . import stickers as _stickers
        # What the guide explains is only what this conversation can get (ADR-103): the faces note is said where
        # its platform declares its faces and stickers can leave -- the condition that adds faces_from_program.
        system,system_ref=render_system(self.store,persona,session_class,place,_stickers.has_faces(scene))
        docs=DocumentStore(self.store,persona)
        persona_doc=docs.read('persona')[1]
        body=render_markdown(readable_sections(persona_doc,visibility.OWNER_PRIVATE))
        content_lines=[line for line in body.splitlines() if line.strip() and not line.startswith('#')]
        if len(''.join(content_lines))<80:
            raise ValueError('REQUIRED_PERSONA_BODY_MISSING')
        target=scene_links.relationship_target(self.store.config,self.store,scene,event['person_id'])
        # 没配 canonical 映射时 target 就是原来那一份（relationship:<本人>｜本场景 scope）。
        relation=head_records.current(self.store,target['entity'],target['scope'])
        # The person layer (understanding.py): one record for this person, read wherever she meets them.
        from . import understanding as _understanding
        person_entity=_understanding.person_entity(self.store.config,self.store,event['person_id'])
        person_head=head_records.current(self.store,person_entity,_understanding.PERSON_SCOPE)
        from .self_state import SelfState
        self_state=SelfState(self.store).read(persona,scope)
        # ADR-096: what this turn carries of her identity, for its (place, class) pair: one function for every reader.
        from . import carried as _carried
        identity=_carried.contents(self.store,persona)
        carried_here=_carried.carried(self.store,persona,session_class,place,docs=identity)
        carried_here.update({slug:[s for sid in system_ref['carried'][slug]
                                   for s in (identity.get(slug) or {}).get('sections') or [] if s['sid']==sid]
                             for slug in system_ref['carried']})     # persona and voice exactly as the system rendered
        # ADR-062: once she has written herself as items, the carried ones are what she reads of herself.
        for name,slug in _carried.SELF_BLOCKS:
            if (identity.get(slug) or {}).get('sections'):
                self_state[name]=_carried.self_block(slug,carried_here[slug],memory_tiers.sources(self.store,persona,slug,scene))
        f.age_bound,f.body,f.carried_here,f.docs,f.moment=age_bound,body,carried_here,docs,moment
        f.over_left,f.person_entity,f.person_head,f.relation=over_left,person_entity,person_head,relation
        f.scene,f.scope,f.self_state,f.session_class,f.shown_stops=scene,scope,self_state,session_class,shown_stops
        f.system,f.system_ref,f.target=system,system_ref,target

    def _history_rows(self, f):
        """The conversation rows this turn shows (delivered history, her undelivered lines) and what its message brings
        up (`_memories`)."""
        age_bound,event,moment,persona,recall,scene=f.age_bound,f.event,f.moment,f.persona,f.recall,f.scene
        session_class,turn_kind=f.session_class,f.turn_kind
        read,source,history,tail_sources=self._in_view(scene,event)
        self._reply_context(history, scene, keep_event=True)
        zone=schedule_rules.her_zone(self.store.config)
        for row in history:                      # no raw times: when it was said, on her clock face
            said=caught_up.said_at(row); late=caught_up.is_caught_up(row)
            got=row.get('receipt_at') or row.get('received_at')
            for key in ('received_at','receipt_at','occurred_at'):row.pop(key,None)
            stamp=schedule_rules.line_stamp(zone,said)
            if stamp:row['at']=stamp+('（%s）'%caught_up.CAUGHT_UP_WORD if late else '')
            # When it reached the other side, only when that is another minute: the gap is the delay (her ask).
            arrived=schedule_rules.line_stamp(zone,got)
            if stamp and arrived and arrived!=stamp:row['arrived']=arrived
        for row in history:
            if ((row.pop('event', None) or {}).get('raw') or {}).get('asuna_notice'):
                row['notice']=notices.HISTORY_WORD
            if row.pop('recalled_at',None):
                row['recalled']='你撤回了这句'
            # The platform took the line but stored less of it (a face, a quote): she reads which part did not land.
            lost=landing_lost((row.pop('platform_receipt',None) or {}).get('response',{}).get('verification'))
            if lost:row['not_landed']=lost
        undelivered=message_records.outgoing(self.store,scene['_id'],['READY','QUEUED_EXTERNAL','SENDING','FAILED','UNKNOWN']).rows(
            newest_first=True,limit=4,fields=['text','delivery_state','author','platform_receipt.response.reason',
            'platform_receipt.response.retcode','action.kind','file.name','failure','failure_detail',
            'platform_receipt.response.platform',*(['scene_seq'] if _intake.on() else [])])     # its place (ADR-137 D1)
        for row in undelivered:
            row['text']=excerpt(row.get('text'),HISTORY_ROW_CHARS)
            response=((row.get('platform_receipt') or {}).get('response') or {})
            if row.pop('file',None) is not None and row.get('delivery_state')=='FAILED':
                # A file that did not go says why, the program's reason or the platform's (ADR-092 D7).
                from . import outbound_files
                row['delivery_state']=outbound_files.failure_words(row)
                for key in ('platform_receipt','failure','failure_detail'):row.pop(key,None)
                continue
            row.pop('failure',None);row.pop('failure_detail',None)
            if (row.pop('action',None) or {}).get('kind')=='recall' and row.get('delivery_state') in ('FAILED','UNKNOWN'):
                # Her taking back a line of hers that did not go through, said as such (her ask): never left as "handed over".
                row.pop('platform_receipt',None)
                row['delivery_state']=('撤回没成：平台没执行' if row['delivery_state']=='FAILED' else '撤回不知道成没成：平台没回话') \
                    +('（%s）'%(response.get('reason') or 'retcode %s'%response.get('retcode')) if response.get('reason') or response.get('retcode') is not None else '')
                continue
            reason=((row.pop('platform_receipt',None) or {}).get('response') or {}).get('reason')
            # In words (AGENTS.md): an unknown send has most likely arrived, so she does not send it twice.
            row['delivery_state']=(own_mute.FAILED_WORDS if row.get('delivery_state')=='FAILED' and reason==own_mute.REASON
                                   else UNDELIVERED_WORDS.get(row.get('delivery_state'),row.get('delivery_state')))
        # The lines this turn delivers, for the presence cue (ADR-097 D2), before their numbers are dropped.
        history_lines=[(row.get('scene_seq'),row.get('text') or '',row.get('direction')) for row in history]
        for row in history:
            # A native role session leaves out rows (and its own replies) it still shows; it needs the ids. Under the
            # intake (ADR-137 D1) a row keeps its number: it arrives as a line under its head.
            if not _intake.on():
                row.pop('scene_seq',None)
            row['text']=excerpt(row.get('text'),HISTORY_ROW_CHARS)
            if row.get('direction')!='outbound':
                row.pop('episode_id',None)
            # 已送达的图在她历史里显示成「我发过这张图」；没跟着出去的、回执对不上的都另说，不含混。
            slot=outbound_media.history_slot(row,self.store)
            if slot:row['attachment']=slot
            else:row.pop('attachment',None)
            row.pop('delivery_basis',None)
        found=self._memories(event,persona,scene,session_class,read,tail_sources,moment,recall=recall,
                             turn_kind=turn_kind,age_bound=age_bound,history_lines=history_lines)
        facts,memories,retrieval_manifest=found['facts'],found['memories'],found['retrieval']
        brought_up,would_surface=found['brought_up'],found['would_surface']
        f.brought_up,f.facts,f.found,f.history,f.memories,f.read=brought_up,facts,found,history,memories,read
        f.retrieval_manifest,f.source,f.undelivered=retrieval_manifest,source,undelivered
        f.would_surface=would_surface

    def _task_and_plan_rows(self, f):
        """Her tasks here (every open one, the last few finished) and her plans, on her clock."""
        event,moment,scene,scope=f.event,f.moment,f.scene,f.scope
        # A storage revision counts writes/tool calls, not conversational time.
        # Use each task's durable input timestamp, including legacy tasks, so
        # recently returned work is not hidden behind old high-write tasks.
        task_states=task_records.recent_with_inputs(self.store,scene['_id'],scope,scene['policy_epoch'])
        # Every open task (and every finished one whose result has not reached her), and only the last few others
        # (their results came back as their own turns).
        open_tasks=[task for task in task_states if task['_active'] or _handover.waiting(task)]
        task_states=open_tasks+[task for task in task_states if task not in open_tasks][:FINISHED_TASKS_SHOWN]
        carried_on=_handover.continuations(self.store,[task['_id'] for task in task_states])
        from .tasks import FIRST_PAGE_CHARS
        for task in task_states:
            task.pop('_active',None)
            # A report longer than its first page reached her as that page; the rest she reads with task op page. Its
            # length and pages are the task row's (tasks.sized), not the report and its records read again.
            chars,pages=task.pop('_report_chars',0),task.pop('_report_pages',0)
            if chars>FIRST_PAGE_CHARS and pages>1:
                task['report']='报告 %d 页（原文 %d 字），交回来时只给了第一页；其余用 task 的 page 翻读'%(pages,chars)
            # A task's title is what she called it; the old goal text only when there is no title.
            if task.get('title'):
                task.pop('goal',None)
            elif task.get('goal'):
                task['goal']=excerpt(task['goal'],EXPERIENCE_TASK_CHARS)
            # Where it stands, in words (ADR-030 D7), instead of the raw fields.
            task['status']=_handover.status_words(task,carried_on.get(task['_id']))
            # The tier she chose and the one that ran it, in capability words (ADR-075); only where there are two.
            from . import action_tiers
            tier=task.pop('tier',None)
            if tier and action_tiers.offered():
                task['tier']=action_tiers.words(tier)
            running=task['state'] in ('READY','RUNNING')
            for key in ('state','feedback_state','cancel_reason','settled'):
                task.pop(key,None)
            if not running:
                continue
            # What the action brain reported on its own while working (report_progress), newest last.
            notes=task_records.thread(self.store,task['_id'],sender='action').rows(newest_first=True,limit=2,
                fields=['text'])
            if notes:
                task['progress_from_action']=[excerpt(row['text'],HISTORY_ROW_CHARS) for row in reversed(notes)]
        plan_rows=plan_records.of_conversation(self.store,scene['_id'],scope=scope,person=event['person_id'],
            epoch=scene['policy_epoch'],statuses=['CREATING','ACTIVE','SUSPENDED'],
            # Her rhythms belong to the program (ADR-012 §4.3); she tunes them with set_policy, never cancels them.
            not_kinds=['self_development','presence','settlement','condense']).rows(newest_first=True,limit=8,
            fields=['_id','intent','rule','scheduled_at','status','plan_version','timezone',
                    'next_fire_at','created_at','updated_at','last_outcome'])
        # P3：计划行按她的钟面翻成人话再给她看——不让她自己拿 UTC 心算「明天九点」。
        # 已暂停（SUSPENDED）也列出来：不列就等于她不知道自己有一条挂着的安排没生效。
        schedule_zone=schedule_rules.her_zone(self.store.config)
        plans=[schedule_rules.project(row,schedule_zone,moment) for row in plan_rows]
        f.plans,f.schedule_zone,f.task_states=plans,schedule_zone,task_states

    def _capabilities(self, context, scene, event, session_class):
        """action_capabilities_from_program, at home: what her hands can do here, in words."""
        from .grants import workspace_grant
        grant = workspace_grant(self.store.config, scene['_id'], event['person_id'], required=False)
        from .role_tools import switched_off
        context['action_capabilities_from_program']={
            # not where the task tools are switched off here: they are not in the list (ADR-135 D2)
            'available':bool(grant) and 'delegate' not in switched_off(self.store,{'scene_id':scene['_id']}),'route':'用 delegate 动手做事；补话、接着做或叫停用 task（message、stop）。文件、网页、沙箱、原话检索和看图都在动手时做。',
            'cancellation_available':True,
            'network':'动手时可以按需搜索公共网页并读取页面。',
            'delivery':'程序自动执行委托，结果作为独立事件返回当前场景（外面托的写 for，结果回家里）；等待时仍可聊天。'}
        from .grants import for_whose
        from . import whose as _whose_of
        # ADR-111 §2.4: the development tools only where this turn's whose earns them.
        if for_whose(self.store, _whose_of.of_turn(self.store, None, event)):
            context['action_capabilities_from_program']['development'] = {
                'candidate':'持久的有效项目候选（代码、技能、提示、种子）；动手时可以检查、修改和自行发布。',
                'guide':'先读核心技能 asuna-self-improvement：改什么走哪层、怎么自检、怎么发布、什么会触发重启。'}
        from . import sandbox_backend
        if not sandbox_backend.available(self.store.config):
            # What she cannot hand over, said as such (ADR-010 D5); never how the machine is set up.
            context['action_capabilities_from_program']['not_available']=(
                '跑代码、改自己的能力、接管集成这几件事现在交不出去：没有可用的隔离环境。别答应要做这些。')
        # ADR-098: the placeholders by name and meaning (never their values), and which this place hands over.
        from . import local_roots as _local_roots
        context['action_capabilities_from_program']['paths']=_local_roots.context_line(
            session_class==visibility.OWNER_PRIVATE)
        context['action_capabilities_from_program']['history_query']=(
            '动手时可以查当前授权场景保存的完整原话：字面检索覆盖全部消息并按 cursor 续页，返回原文、作者、时间及其来源；'
            '语义候选不等于全部原话，送达回执时间会标明是回执。需要引用原话时以查询结果为准，不凭印象复述。')
        from .vision import vision_capability
        if vision_capability(self.store.config)['supported']:
            context['action_capabilities_from_program']['read_image']=(
                '图片按 Pull 模式接：入站只带元数据与占位符，read_image(ref) 才把字节拉成这一次真实的视觉输入；'
                '动手时也有同一个工具，交代要按图做的事时把 ref 写进 brief。没调用就是没看过，占位符只证明那里有过一张图。')
        context['action_capabilities_from_program']['group_discussion']=(
            '可按需整理当前授权群指定时间／主题的讨论：参与者、后续更正、个人意见、未决事项与实际覆盖范围分开返回，'
            '每条带 message_id 供原文回读；分类是按字面线索的机械标注不是结论，more=true 表示只覆盖了部分'
            '（还有未读原文，或同一 reply 链的讨论流没走完），续页之后才能说整理完整；按 person '
            '整理时链上带进来的上下文发言可能不是那个人说的（标 thread_context）。措辞与取舍仍由你'
            '判断，不自动总结、不自动发言。')
        from .image_generation import available as image_available
        if image_available(self.store.config):
            context['action_capabilities_from_program']['image_generation']=(
                '动手时能用本机的生图服务画图；画好的图登记成你自己的，之后可以随消息发出去（群里只发全年龄的图）。'
                '外部公开的生图服务也能用，但那样只能给链接。')
        from .integration import event_profile
        integration_profile = event_profile(self.store.config, event, self.store)
        if integration_profile == 'agent_home':
            context['action_capabilities_from_program']['integration'] = {
                'grant': '这条线在家里带窄集成授权：只有 integration_start（只启用已发布的适配器版本）和 '
                         'integration_status（只读）。没有试运行，也没有停止；RUNNING 不等于平台连上或发送成功。'}
        elif integration_profile:
            context['action_capabilities_from_program']['integration'] = {
                'grant': '本机 owner 工作域允许适配器试运行和启停。试运行用开发候选的冻结副本，启用只用已发布的版本；改适配器代码要有开发授权。仅配置端点可达；进程启动不证明平台发送。'}

    def _scene_blocks(self, f):
        """The context itself and the blocks of the scene: the event, recent thoughts, linked scenes, the heartbeat and
        self-development blocks, peer lines, who is speaking, media and what she can send."""
        from . import understanding as _understanding
        event,facts,found,history,moment,person_head=f.event,f.facts,f.found,f.history,f.moment,f.person_head
        persona,plans,read,relation,scene,schedule_zone=f.persona,f.plans,f.read,f.relation,f.scene,f.schedule_zone
        scope,self_state,session_class,source,target=f.scope,f.self_state,f.session_class,f.source,f.target
        task_states,undelivered=f.task_states,f.undelivered
        held_back,coverage_block=found['held_back'],found['coverage']
        context={'scene_id':scene['_id'],'scope_key':scope,'policy_epoch':scene['policy_epoch'],'person_id':event['person_id'],
                 # How well she knows them (familiarity.py) and what she has written about them, in words; nothing for
                 # someone she has not written about (ADR-135 D1), the owner aside.
                 'relationship':{**familiarity_words(self.store,event['person_id'],persona),
                                 **({'person':_understanding.person_view(self.store,event['person_id'],scope,person_head,moment),
                                     'here':((relation[1]['content'] or {}).get('body') if relation else None)
                                            or _understanding.NO_HERE}
                                    if person_head or relation or _familiarity_level(self.store,event['person_id'])=='owner'
                                    else {})},
                 'self_state_from_program':self_state,
                 'memories':facts,'delivered_history':list(reversed(history)),'undelivered_outbound_not_public':list(reversed(undelivered)),
                 'task_state_from_program':task_states,
                 'plans_from_program':plans,
                 # The clock changes every turn; how to write a plan does not, so it is its own block and a
                 # session that already holds it is not sent it again (context-delivery.js).
                 'clock_from_program':schedule_rules.local_clock(schedule_zone,moment),
                 'event':{'event_id':event['event_id'],'text':event['text'],'trusted_context_events':event.get('trusted_context_events',[])}}
        line=calling_line(source,event)
        if line:
            context['event']['line']=line
        # ADR-111 §3.6: a result says whose work it is, here in her context and never in the stored event, which the
        # hand-back rebuilds and ingress compares byte for byte.
        from . import whose as _whose
        items=[]
        for item in context['event']['trusted_context_events']:
            task=task_records.get(self.store, item.get('task')) if item.get('kind')=='task_result' else None
            said=_whose.result_words(self.store,persona,task) if task else None
            items.append({**item,'for':said} if said else item)
        context['event']['trusted_context_events']=items
        if coverage_block:
            context['coverage_from_program']=coverage_block
        if held_back:
            context['held_back_from_program']=held_back
        thoughts=self.recent_thoughts(scope,schedule_rules.her_zone(self.store.config))
        if thoughts:
            context['recent_thoughts_from_program']={'items':thoughts,
                'note':THOUGHTS_NOTE}
        if read['linked_scenes']:
            context['linked_scenes_from_program']={
                'readable':read['linked_scenes'],'canonical_person':target['canonical'],
                'note':('对话里的行和「你记得的、和这次有关的」里写着在哪的，' if _intake.on() else
                        'delivered_history 与 memories 里带 scene 的行')+'来自这些联动场景'
                       '（配置认定是同一个人的另一个入口，只读）：它们不是这个场景里的新输入，不用当成'
                       '刚说的话再回应一次；要引用就说清那是在哪个入口说的。'}
        if target['shared']:
            context['relationship_shared_from_program']={
                'scope':target['scope'],
                'note':'这个人在配置里与另一个入口是同一个人，关系与偏好只维护那一份；这一次的理解更新'
                       '会写进 scope 那个场景的那一份，来源仍只取本轮场景里真实给过你的证据。'}
        if event.get('episode_kind') == 'self_development' and isinstance(event.get('night_stage'), dict):
            from .rhythm import night_stage_block
            context['night_stage_from_program']=night_stage_block(event['night_stage'])
        if event.get('episode_kind') == 'self_development':
            # ADR-011 §6.2: ideas from anywhere are read and decided only here.
            from .role_tools import ideas_block, ideas_left
            ideas=ideas_block(self.store,persona,moment)
            if ideas:
                more=ideas_left(self.store,persona,len(ideas))
                context['ideas_from_program']={'items':ideas,**({'more':more} if more else {}),
                    'note':IDEAS_NOTE}
        if event.get('episode_kind') in ('self_development', 'presence'):
            if event.get('task_id'):
                context['ongoing_development_task_id_from_program']=event['task_id']
            # Local owner opportunity may read the real scenes already bound to
            # this host. Keep source scene/author on each excerpt.
            allowed = {scene['_id']}
            for channel in self.store.config.get('channels', {}).values():
                allowed.update(route['scene_id'] for route in channel.get('routes', {}).values())
            # Owner 2026-10-06 (ADR-017): what other people say in public reaches home only through her own review
            # (ideas notebook, nightly settlement), never live. Here: everything from her private conversations,
            # and from the others only her own delivered lines; how the groups are going is in places_from_program.
            private = (visibility.owner_private_scenes(self.store.config) | {scene['_id']}) & allowed
            recent = message_records.said_across(self.store, private, allowed).rows(
                newest_first=True, limit=EXPERIENCE_MESSAGES,
                fields=['scene_id','author','direction','text','received_at','delivery_state'])
            for row in recent:
                row['text']=excerpt(row.get('text'),EXPERIENCE_MESSAGE_CHARS)
            # Headlines (owner, 2026-10-05): titles, states and the start of each report; recall reads more.
            tasks = task_records.of_conversations(self.store, list(allowed), by='finished_at').rows(
                newest_first=True, limit=EXPERIENCE_TASKS, fields=['scene_id','state','title','goal','failure_type',
                                                                    'result','feedback_state','finished_at'])
            for item in tasks:
                if item.get('title'):
                    item.pop('goal',None)
                elif item.get('goal'):
                    item['goal']=excerpt(item['goal'],EXPERIENCE_TASK_CHARS)
                result=item.pop('result',None)
                # A report of work from a public conversation may quote people there: home sees its headline only.
                if isinstance(result,dict) and result.get('text') and item.get('scene_id') in private:
                    item['report_start']=excerpt(result['text'],EXPERIENCE_TASK_CHARS)
                if _intake.on() and item.get('scene_id'):
                    # ADR-137 D1 (map §7): where it is, by the conversation's name.
                    item['scene']=People(self.store,persona).scene_title(scene_records.get(self.store,item['scene_id']))
            lineage=receipt_records.sink_of_kind(self.store,'self_development_publish',by='published_at').rows(
                newest_first=True,limit=EXPERIENCE_PUBLICATIONS,fields=['project','state','changed_files',
                'deleted_files','published_at','activated_at','task_id'])
            for row in lineage:
                # How much each publication changed, not every path (the receipt keeps the list).
                row['changed_files']=len(row.get('changed_files') or [])
                row['deleted_files']=len(row.get('deleted_files') or [])
            context['recent_experience_from_program'] = {
                'messages': list(reversed(recent)), 'tasks': tasks, 'publish_lineage':lineage,
                'note': EXPERIENCE_NOTE}
        if event.get('episode_kind') == 'presence' or (event.get('episode_kind') == 'scheduled'
                                                        and session_class == visibility.OWNER_PRIVATE):
            # ADR-012 §4.4: her groups in words, and what her recent visits came to. A plan of her own that
            # comes due at home may send her out too (2026-10-06): the same places, the same limits.
            from . import places
            from .render import model_and_policy as _places_model
            plan=plan_records.get(self.store, 'plan-asuna-presence') or {}
            _pm,_pp=_places_model(self.store,persona)
            date=places.local_date(self.store.config,moment)
            places_view=places.places_block(self.store,persona,_pm,_pp,plan,moment,date)
            if places_view:
                context['places_from_program']=places_view
            visits=places.last_visits_block(self.store,persona,plan,moment)
            if visits:
                context['last_visits_from_program']=visits
            if event.get('episode_kind')=='presence':
                # what her night turns changed since the last heartbeat (night.py)
                from . import night as _night
                from .ingress import episode_id as _night_episode
                changed=_night.block(self.store,persona,schedule_zone,moment,_night_episode(event))
                if changed:
                    context['night_from_program']=changed
            # who she still waits for in her groups (waiting.py): at home is where she thinks about it
            from . import waiting as _waiting
            still=_waiting.block(self.store,[sid for sid,_,_ in places.groups(self.store.config)],moment,persona,home=True)
            if still:
                context['waiting_from_program']=still
            # what her peer lines said that was not addressed to her, until she speaks there (ADR-045)
            from . import lines as _asides_lines
            asides=_asides_lines.asides(self.store,schedule_zone)
            if asides:
                context['peer_asides_from_program']=asides
        # ADR-013 §6: her peer lines and whether she has them open, at home and in the line's own conversation.
        from . import lines as _lines
        peer_lines=_lines.peer_lines(self.store)
        if peer_lines and (session_class==visibility.OWNER_PRIVATE
                           or event['scene_id'] in {line['scene_id'] for line in peer_lines}):
            context['lines_from_program']=_lines.view(self.store,peer_lines,schedule_zone['name'],moment)
            # What she has planned to do in each line from home (plan with line=…): her own words and the timing.
            for _item,_line in zip(context['lines_from_program']['items'],peer_lines):
                if _line['scene_id']==event['scene_id']:
                    continue
                _rows=plan_records.of_conversation(self.store,_line['scene_id'],statuses=['CREATING','ACTIVE'],
                    not_kinds=['self_development','presence','settlement','condense']).rows(newest_first=True,limit=3)
                if _rows:
                    _item['your_plans_there']=[schedule_rules.plan_brief(r,schedule_zone,moment) for r in _rows]
        people=People(self.store,persona)
        if source and (source.get('event') or {}).get('channel'):
            # Who is speaking, by account (people.py): label, notes, names in quotes; never a QQ number.
            line=people.identity_line(scene,source)
            if line:context['sender_identity']=line
        if _intake.on() and (event.get('episode_kind') or 'external')=='external':
            # ADR-137 D1 (rules 2, 3): who spoke, as fields of their own: what the program checked (owner, the group
            # role as the platform reported it) apart from what the person chose (names).
            facts=people.facts(scene,source,event['person_id'])
            if facts:context['speaker_facts']=facts
        if source:
            # 这条消息里出现过什么非文本段：只给有界事实与「能不能按需拉」，不替她决定要不要看图。
            from .vision import media_note
            media=media_note(source,self.store.config)
            if media and _intake.on() and source.get('scene_seq'):
                # ADR-137 D1 (map G3): each thing by the line it came with and its place on it.
                seen={}
                for item in media.get('items') or []:
                    kind=item.get('type') or 'image'
                    seen[kind]=seen.get(kind,0)+1
                    item['line']='〔%d〕'%source['scene_seq']
                    item['place']='第 %d %s%s'%(seen[kind],'张' if kind in ('image','sticker','mface') else '个',
                                                {'image':'图','video':'视频','file':'文件','record':'语音','audio':'语音',
                                                 'sticker':'表情包','mface':'表情包'}.get(kind,kind))
            if media:context['media_from_program']=media
        # 本轮可随这条消息发出去的图片：程序给出的 artifact，不是文件路径；方向不对或没图就不出现。
        # A read that fails says so in the block (ADR-119 F1): never the absence of a block, which reads as no picture.
        # What this turn lists is the access table's (ADR-120): a conversation outside home lists its own files, and so
        # does a home turn whose origin may not list other conversations' (its own: where a note from outside came from).
        from . import access as _access, own_files as _own_files, outbound_files
        origin=_access.origin_of_input(self.store,event,session_class)
        own=_own_files.scopes(self.store.config,self._own_place(event,scene,session_class))
        # First on both lists, whatever their age: what a going-out carried here, and what the task this turn is about
        # offered (ADR-120 D3: offer_file by a stored id, checked then for this conversation).
        picked=[item for item in ((event.get('visit') or {}).get('artifact_id'),
                                  *outbound_files.offered_by(self.store,event.get('task_id'))) if item]
        try:
            offer=outbound_media.offer(self.store,self.store.config,scene,session_class,event['person_id'],
                                     picked=picked,origin=origin,own=own)
        except Exception as exc:
            self.store.audit('scene:'+scene['_id'],'outbound.offer_unread',{'error':type(exc).__name__},scene['scope_key'])
            offer={'items':[],'note':outbound_media.OFFER_UNREAD}
        if offer and _intake.on():
            # ADR-137 D1 (map §9): a linked conversation's picture says where it is by name, not by its id.
            for item in offer.get('items') or []:
                if isinstance(item,dict) and item.get('scene_id'):
                    item['scene']=people.scene_title(scene_records.get(self.store,item['scene_id']))
        if offer:context['image_artifacts_from_program']=offer
        elif (session_class==visibility.OWNER_PRIVATE and _access.allowed(self.store.config,origin,'list_files')
              and _own_files.reach(self.store.config,origin)=='all'):
            # Looking does not wait on sending: where none of her pictures can go out (her local chat), she
            # still sees her own newest ones listed, and read_image comes with them (role_tools.her_pictures).
            from .vision import vision_capability as _vision
            try:
                mine=outbound_media.own_pictures(self.store,moment) if _vision(self.store.config,'character')['supported'] else []
                if mine:context['your_pictures_from_program']={'items':mine,'note':outbound_media.OWN_PICTURES_NOTE}
            except Exception as exc:
                self.store.audit('scene:'+scene['_id'],'outbound.offer_unread',{'error':type(exc).__name__,'block':'your_pictures'},scene['scope_key'])
                context['your_pictures_from_program']={'items':[],'note':outbound_media.OWN_UNREAD}
        # ADR-092: the files her tasks registered that this conversation may send (a group whose adapter takes files).
        files=outbound_files.offer(self.store,scene,origin=origin,own=own,picked=picked)
        if files:context['file_artifacts_from_program']=files
        f.context,f.people=context,people

    def _own_place(self, event, scene, session_class):
        """The conversation whose files are this turn's own: where it is, or, for a home turn a note from outside
        opened, the conversation the note came from (RoleTools._as_place), with no files when that one is gone."""
        if session_class!=visibility.OWNER_PRIVATE or not self._opened_from_outside(event,session_class):
            return scene
        from . import notes
        note=notes.opening_for(self.store,event) or {}
        return scene_records.get(self.store,note.get('from_scene')) if note.get('from_scene') else None

    def _opened_from_outside(self, event, session_class):
        """Whether this home turn was opened by a note from outside: the guard's own test (guard.from_outside), with the
        note its event carries. Such a turn is told nothing that only home is told (ADR-135 D4)."""
        from . import guard, notes
        probe={'episode_kind':event.get('episode_kind','external'),'manifest':{'session_class':session_class}}
        return guard.from_outside(self.store,probe,notes.opening_for(self.store,event)) is not None

    def _home_offers(self, f):
        """Her doings elsewhere, errands, stickers, credentials, watches, the weekly review and the dice, her switches,
        who she waits for in a group."""
        from . import memory_tiers
        context,event,moment,persona,scene,schedule_zone=f.context,f.event,f.moment,f.persona,f.scene,f.schedule_zone
        session_class=f.session_class
        # ADR-017: whoever talks to her at home may send her on an errand; where it can go, and what came of the last ones
        # (program words only: nobody's reply comes home this way).
        from_outside=session_class==visibility.OWNER_PRIVATE and self._opened_from_outside(event,session_class)
        if (session_class==visibility.OWNER_PRIVATE and event.get('episode_kind') not in ('self_development','presence')
                and not from_outside):
            # Owner 2026-10-06: her own doings elsewhere, as words (heartbeats have recent_experience instead).
            from . import places as _places
            done_elsewhere=_places.elsewhere(self.store,persona,moment,{scene['_id']},visibility.owner_private_scenes(self.store.config))
            if done_elsewhere:
                context['elsewhere_from_program']=done_elsewhere
        if session_class==visibility.OWNER_PRIVATE and _errand_from_here(self.store,event):
            from . import places as _places
            targets=_places.errand_places(self.store,persona)
            if targets:
                context['errand_places_from_program']=targets
            errands=_places.errands_block(self.store,persona,moment)
            if errands:
                context['errands_from_program']=errands
        # ADR-016: her sticker shelf where stickers can go out, the platform's faces. In a local conversation stickers
        # go by speak too (ADR-129 D9): the shelf's names, the whole shelf in the turns that tidy it.
        from . import stickers as _stickers
        if _stickers.sends(scene):
            context['stickers_from_program']=_stickers.send_block(self.store,persona)
            if scene.get('kind')=='group':
                # Stickers people posted here lately, saved in her candidate pool (owner 2026-10-06).
                here=_stickers.candidates_block(self.store,moment,scene['_id'])
                if here:context['sticker_candidates_from_program']=here
            faces=_stickers.faces_block(self.store,scene)
            if faces:context['faces_from_program']=faces
        elif session_class==visibility.OWNER_PRIVATE and not event.get('episode_kind') in ('settlement',):
            # At home the whole shelf comes in the turns that tidy it, its names otherwise (measured 2026-10-16: 5,700
            # characters in every home turn, 7.8% of all she was sent; her answer: keep the names, which are hers and
            # what she remembers them by).
            tidying=event.get('episode_kind')=='self_development' or event.get('dice') in ('self_evaluation','review_dice')
            shelf=(_stickers.block(self.store,persona,scene,at_home=True) if tidying
                   else _stickers.names_block(self.store,persona))
            if shelf:context['stickers_from_program']=shelf
        # Owner 2026-10-07: her credential vault at home, names and notes only (credentials.py).
        if session_class==visibility.OWNER_PRIVATE and (event.get('episode_kind') or 'external') in ('external','task_feedback','self_development'):
            from . import credentials as _credentials
            try:
                vault=_credentials.listing()
                if vault:context['credentials_from_program']={'items':vault,'note':_credentials.CREDENTIALS_NOTE}
            except Exception as exc:                  # ADR-119 F1: unreadable is said, never an empty vault
                self.store.audit('credentials','credentials.unread',{'error':type(exc).__name__},scene['scope_key'])
                context['credentials_from_program']={'items':[],'note':_credentials.LIST_UNREAD}
        # Owner 2026-10-06: her watchlist, and this line's speaker being on it.
        from . import watches as _watches
        watching=_watches.watching_block(self.store,persona,session_class,moment)
        if watching:context['watching_from_program']=watching
        watched=_watches.watched_block(self.store,event,session_class)
        if watched:context['watched_from_program']=watched
        # ADR-058: a heartbeat that rolled self evaluation brings her day in raw readings (home only).
        # ADR-070/071: once a week her tools and her own sections in full, with a floor: nine days without them and
        # any home heartbeat that reaches her carries the review, whatever it rolled.
        from . import tools_week as _tools_week
        reviewing=(event.get('episode_kind')=='presence' and session_class==visibility.OWNER_PRIVATE
                   and (event.get('dice')=='self_evaluation' or _tools_week.due(self.store,persona,moment)=='floor'))
        if reviewing:
            from . import self_review
            from .persona_model import effective as _review_effective
            from .render import model_and_policy as _review_model
            _model,_policy=_review_model(self.store,persona)
            _zone=schedule_zone['name']
            _tag=_review_effective(_model,'self_review.tag',_policy)
            review=self_review.block(self.store,persona,_zone,moment)
            review['exchanges']=self_review.exchanges(self.store,persona,_zone,moment)
            weekly_tools=_tools_week.block(self.store,persona,moment)
            if weekly_tools:
                context['tools_week_from_program']=weekly_tools
                whole=self_review.cared(self.store,persona,_tag,whole=True)
                if whole:context['cared_from_program']={'items':whole}
                # Her tag matches exactly: the week says what it found, so a tag off by a character is seen (her ask).
                weekly_tools['sources']+=('；self_review.tag「%s」在 self、core 里找到 %d 节'%(_tag,len(whole or []))
                                          if _tag else '；人格模型里没有 self_review.tag')
            else:
                line=self_review.cared(self.store,persona,_tag)
                if line:review['cared']=line
            context['self_review_from_program']=review
            # ADR-073: a map of what she has, what she changed and why, and her attention as counts.
            from . import reflection_map as _map
            context['map_from_program']=_map.block(self.store,persona,moment,tag=_tag)
            # ADR-062 (her answer): once a week, her memory in three readings, no scores and no counts.
            weekly=memory_tiers.week(self.store,persona,schedule_rules.her_zone(self.store.config),moment)
            if weekly:
                # Under the intake (ADR-137 D1) a note that only today's key guide gave goes with its block.
                context['memory_week_from_program']={**weekly,'note':memory_tiers.WEEK_NOTE_INTAKE} if _intake.on() else weekly
        # ADR-058: a heartbeat that rolled review brings every roll since her last review (home only).
        if (event.get('dice')=='review_dice' and event.get('episode_kind')=='presence'
                and session_class==visibility.OWNER_PRIVATE):
            from . import dice as _dice
            occurrence=str(event.get('event_id') or '').split(':',1)[-1]
            context['dice_review_from_program']=_dice.review(self.store,persona,occurrence,moment)
        # Her switches, at home only: all of them, and those that ended lately (ADR-052, ADR-135 D2).
        if session_class==visibility.OWNER_PRIVATE and not from_outside:
            from . import switches as _switches
            switched=_switches.home_block(self.store,persona,moment)
            if switched:context['switches_from_program']=switched
        if scene.get('kind')=='group':
            from . import waiting as _waiting
            still=_waiting.block(self.store,[scene['_id']],moment,persona)
            if still:context['waiting_from_program']=still

    def _notes_and_plan(self, f):
        """Notes between her conversations, her questions, the host's outages and restarts at home, and the plan that
        came due."""
        context,event,moment,persona,scene,schedule_zone=f.context,f.event,f.moment,f.persona,f.scene,f.schedule_zone
        scope,session_class,shown_stops=f.scope,f.session_class,f.shown_stops
        # ADR-018: notes between her conversations -- the one that opened this turn, the others written to here,
        # what came of the ones she wrote here, and where a note from here can go.
        from . import notes as _notes
        from .ingress import episode_id as _note_episode
        note_kind=event.get('episode_kind') or 'external'
        first_note=_notes.opening_for(self.store,event) if note_kind in ('note','visit') else None
        this_turn=_note_episode(event)
        if first_note:
            context['note_from_program']=_notes.opening_block(self.store,persona,first_note,session_class,this_turn,moment)
        got=_notes.received_block(self.store,persona,scene['_id'],session_class,note_kind,this_turn,moment,skip=first_note)
        if got:context['notes_from_program']=got
        sent=_notes.sent_block(self.store,persona,scene['_id'],moment)
        if sent:context['notes_sent_from_program']=sent
        if scene.get('kind')=='group':
            # ADR-061 step 2: her questions in this group, by id, with who answered (labels and times).
            from . import questions as _group_questions
            here=_group_questions.group_block(self.store,persona,scene,moment)
            if here:context['questions_from_program']=here
        if session_class==visibility.OWNER_PRIVATE:
            # ADR-061: her questions still open, and once each one the program closed; a question whose note opened
            # this turn is named by its id only (the note carries its text).
            from . import questions as _questions
            _questions.migrate(self.store,persona)
            asked=_questions.block(self.store,persona,scene['_id'],moment,(first_note or {}).get('question'))
            if asked:context['questions_from_program']=asked
            from . import host_stops as _host_stops
            stops=_host_stops.listed(self.store,moment)
            away=_host_stops.block(self.store,schedule_zone,moment,persona,rows=stops)
            shown_stops=[row['_id'] for row in stops]      # stamped shown_at when this turn commits (ADR-101)
            # ADR-113: her worker restarts, in her Web chat and her home lines only: never by place 'home', which the
            # owner's direct messages on a channel are too.
            if _host_stops.told_restarts_here(self.store.config,scene['_id']):
                worker_restarts,restart_ids=_host_stops.restarts_block(self.store,schedule_zone,moment)
                if worker_restarts:away={**(away or {}),'restarts':worker_restarts}
                shown_stops+=restart_ids
            if away:context['host_from_program']=away
            from . import restarts as _restarts
            restarted=_restarts.block(self.store,schedule_zone,moment)
            if restarted:context['restart_from_program']=restarted
        if note_kind not in ('consult','task_time'):
            note_places=_notes.places_view(self.store,persona,scene['_id'],session_class,first_note)
            if note_places:context['note_places_from_program']=note_places
        if event.get('episode_kind')=='scheduled':
            plan=plan_records.get(self.store, event.get('scheduled_plan_id'),
                ['_id','intent','rule','timezone','status','scheduled_at','next_fire_at','last_occurrence_id',
                 'last_outcome','source_episode_id','whose','scene_id','person_id'],
                scene=scene['_id'],scope=scope,person=event['person_id'],epoch=scene['policy_epoch'])
            if not plan:raise Denied('SCHEDULE_PLAN_CONTEXT_MISSING')
            # Why she set it: her thought when she made the plan, as she wrote it (reasons.py, ADR-043).
            from . import reasons as _reasons
            source_episode=plan.pop('source_episode_id',None)
            then=_reasons.for_call(self.store,source_episode,'plan_id',plan['_id'])
            # The plan in words on her clock, as in her plans block; its stored rule stays the program's (a wall time
            # in it is not hers to convert).
            brief={key:value for key,value in schedule_rules.plan_brief(plan,schedule_zone,moment).items()
                   if key!='next_fire_at'}
            stored=plan
            plan={key:plan[key] for key in ('_id','last_occurrence_id','last_outcome') if key in plan}
            if then:plan['your_thought_then']=then
            late=event.get('handed_late')
            if late:                      # ADR-119 F10: handed on by the rhythm watch, not by the firing itself
                from . import faults
                plan['handed_late']=faults.late_line(schedule_zone,late.get('due'),late.get('handed'),
                                                     late.get('why') or faults.NO_CAUSE)
            # ADR-111 §3.6: whose work the plan is for, and where that person stands now.
            from . import whose as _whose
            said=_whose.words(self.store,persona,_whose.of_plan(self.store,{**stored,'source_episode_id':source_episode}),
                              _whose.PLAN)
            if said:plan['for']=said
            context['scheduled_plan_from_program']={**plan,**brief}
        f.first_note,f.note_kind,f.shown_stops=first_note,note_kind,shown_stops

    def _group_continuity(self, f):
        """The host diagnostics, and a group turn's continuity: the line it answers, its topic, the speaker's last lines,
        why she was woken."""
        context,event,retrieval_manifest,scene,source=f.context,f.event,f.retrieval_manifest,f.scene,f.source
        if retrieval_manifest.get('error'):
            context['retrieval_diagnostic_from_host']=retrieval_manifest
        if source and source.get('failure'):
            # Under the intake (ADR-137 D1, map §7) what failed in words, never a traceback; the record keeps the whole.
            context['prior_input_failure_from_host']=_intake.cause(source['failure']) if _intake.on() else source['failure']
        if event.get('group_context'):
            group = event['group_context']
            refs = [group.get('reply_message_id')]
            if group.get('topic_id'):
                anchor = message_records.of_event(self.store, scene['_id'], scene['policy_epoch'], group['topic_id'],
                                                  fields=['_id'])
                if anchor: refs.append(anchor['_id'])
            related = message_records.many(self.store, [r for r in refs if r], scene=scene['_id'],
                                           epoch=scene['policy_epoch']).rows(fields=RELATED_FIELDS)
            # P5：整条话题线（含没@她的旁听行）一并给出——接不上话题就谈不上要不要接话。
            seen = {row['_id'] for row in related}
            if group.get('topic_id'):
                for row in message_records.said(self.store, scene['_id'], scene['policy_epoch'],
                                                topic=group['topic_id']).rows(newest_first=True, limit=12,
                                                                              fields=RELATED_FIELDS):
                    if row['_id'] not in seen:
                        seen.add(row['_id'])
                        related.append(row)
                related.sort(key=lambda row: row.get('scene_seq') or 0)
            self._reply_context(related, scene)
            speaker_tail = message_records.inbound(self.store, scene['_id'], scene['policy_epoch'],
                author=event['person_id'], before=source['scene_seq']).rows(
                newest_first=True, limit=3,
                fields=['text','author','scene_seq','event.group_context','occurred_at','received_at']) \
                if source and event.get('episode_kind')!='visit' else []
            self._reply_context(speaker_tail, scene)
            for row in [*related, *speaker_tail]:
                if _intake.on():
                    # ADR-137 D1: a thread's line arrives as a line, under its head with when it was said.
                    stamp = schedule_rules.line_stamp(schedule_rules.her_zone(self.store.config), caught_up.said_at(row))
                    if stamp: row['at'] = stamp
                for key in ('occurred_at', 'receipt_at', 'received_at'):
                    row.pop(key, None)
                # Her own line keeps its turn's id: the Host leaves it out while that turn is still visible.
                if row.get('direction')!='outbound':
                    row.pop('episode_id', None)
                row['text']=excerpt(row.get('text'),HISTORY_ROW_CHARS)
            continuity = {**group, 'related_messages': related,
                          'current_speaker_tail': list(reversed(speaker_tail))}
            if _intake.on() and group.get('reply_message_id'):
                # ADR-137 D1: the line it answers, by its number.
                parent = next((row for row in related if row.get('_id') == group['reply_message_id']), None) \
                    or message_records.get(self.store, group['reply_message_id'], scene=scene['_id'], fields=['scene_seq'])
                if (parent or {}).get('scene_seq'):
                    continuity['reply_line'] = '〔%d〕' % parent['scene_seq']
            if str(group.get('wake_reason') or '').startswith('proactive'):
                continuity['proactive_from_program'] = PROACTIVE_NOTE_INTAKE if _intake.on() else PROACTIVE_NOTE
            elif group.get('wake_reason') == 'chain' and isinstance(group.get('chain'), dict):
                # Owner 2026-10-06: a chain forming is when joining fits; she decides, once per chain.
                chain = group['chain']
                continuity['chain_from_program'] = {
                    'what': '同一张表情包或图' if chain.get('media') else excerpt(chain.get('what'), 60),
                    'people': '%d 个人接连发了这个' % int(chain.get('people') or 0),
                    'note': CHAIN_NOTE}
            elif group.get('wake_reason') == 'catchup_mention':
                continuity['caught_up_from_program'] = ('这句是断线时漏收、恢复后补读进来的旧话，当时 @ 了你或回了你；'
                    '它是什么时候说的看行上的时间。答之前先看群里后来怎么样了，现在还用不用答。')
            elif group.get('wake_reason') == 'awaited_answer':
                # Her last line here @-ed this person or answered them (channels.awaited_answer); her words, 0495.
                continuity['awaited_from_program'] = {
                    'note': '你上一句 @ 了这个人，或是在回这个人；这句没 @ 你也没引用你，是不是在回你由你判断。'}
            context['group_continuity_from_program'] = continuity

    def _tools(self, f):
        """Her documents and things, the group place and members, what she may cite, the manifest, the people or the
        understanding update, what the action brain can do, and a visit's, a note's and a group's own blocks."""
        from . import understanding as _understanding
        from . import memory_tiers
        body,carried_here,context,docs,event,first_note=f.body,f.carried_here,f.context,f.docs,f.event,f.first_note
        history,memories,moment,note_kind,over_left=f.history,f.memories,f.moment,f.note_kind,f.over_left
        people,person_entity,person_head,persona,read=f.people,f.person_entity,f.person_head,f.persona,f.read
        recall,relation,retrieval_manifest,scene=f.recall,f.relation,f.retrieval_manifest,f.scene
        schedule_zone,scope,session_class,shown_stops=f.schedule_zone,f.scope,f.session_class,f.shown_stops
        source,system_ref,target=f.source,f.system_ref,f.target
        model,policy=model_and_policy(self.store,persona)
        documents={'persona':system_ref['persona_doc_revision'],'voice':system_ref['voice_doc_revision']}
        ledgers=ledger_block(docs,session_class,scene)
        if not recall:
            # ADR-062: where her things are, in words, and what the program moved since this conversation was told.
            from .group_admin import notes_slug as _notes_slug
            # ADR-117 L3: a home turn that can write shows each place over its identity ceiling, for her to choose first.
            from .role_tools import writes_at_home
            from .ingress import episode_id as _turn_episode
            _turn={'episode_kind':note_kind,'scene_id':scene['_id'],'manifest':{'session_class':session_class}}
            things=memory_tiers.Tiers(self.store,persona).things(
                session_class,scene,schedule_rules.her_zone(self.store.config),moment,
                home=session_class==visibility.OWNER_PRIVATE,
                readable_docs={_notes_slug(scene['_id'])} if scene['kind']=='group' else set(),
                choose=_turn_episode(event) if over_left and writes_at_home(self.store,_turn,first_note) else None)
            # Under the intake (ADR-137 D1) a note that only today's key guide gave goes with its block.
            context['things_from_program']={**things,'note':memory_tiers.THINGS_NOTE_INTAKE} if things and _intake.on() else things
        if ledgers:
            context['ledgers_from_program']=ledgers
            documents.update({item['doc']:item['revision'] for item in ledgers})
        from . import group_admin
        place=group_admin.place(people,scene)
        if place:
            # Her own role in this group, what she may do there as an admin, and her notes about it (group_admin.py).
            context['your_place_from_program']=place
            notes_revision,context['group_notes_from_program']=group_admin.notes_block(docs,scene)
            if notes_revision:
                documents[group_admin.notes_slug(scene['_id'])]=notes_revision
        if scene['kind']=='group':
            from . import group_members
            members=group_members.block(self.store,scene,persona)
            if members:context['members_from_program']=members
        from .ingress import episode_id as _episode_id
        # What she may cite that is not shown elsewhere: this turn's input id (its event id is in the event block), and
        # the document sections in a block of their own (her ask: she copies the doc refs), which stays the same from
        # turn to turn and so folds; the event's, a memory's or a task's id is in its own block and counts as well
        # (refs, ADR-056).
        context['ref_index']=['in-'+_episode_id(event)]
        doc_refs=list(dict.fromkeys([
            *['doc:%s#%s'%(item['doc'],section['section']) for item in ledgers for section in item['sections']],
            *['doc:persona#'+section['sid'] for section in carried_here['persona']]]))
        if doc_refs:context['doc_refs_from_program']=doc_refs
        manifest={'session_class':session_class,'documents':documents,'persona_revision':system_ref['persona_doc_revision'],'persona_sha256':sha(body.encode()),'relationship_revision':relation[0]['revision_id'] if relation else None,'relationship_entity_key':relation[0]['_id'] if relation else target['entity']+'|'+target['scope'],'person_revision':person_head[0]['revision_id'] if person_head else None,'person_entity_key':person_entity+'|'+_understanding.PERSON_SCOPE,'linked_scenes':read['linked_scenes'],'scope_key':scope,'policy_epoch':scene['policy_epoch'],'selected':[key for m in memories for key in m.get('joined_ids') or [m['_id']]],'retrieval':retrieval_manifest,'context_sha256':sha(canonical(context))}
        if shown_stops:manifest.setdefault('told',{})['host_stops']=shown_stops
        target_note=('只更新对当前说话人的理解：layer=person 写人那层（你在哪儿遇到这个人都看得到），layer=here 写这里那层'
                     + ('（只在这个对话里看得到）' if not target['shared'] else
                        '（配置认定这个人与另一个入口是同一个人，这里那层共用 %s 那一份）' % target['scope'])
                     + '；不修改全局人格或权限。' + _understanding.ASK)
        if scene['kind']=='group':
            # ADR-082: a group is read by people. The person who starts the turn (and whoever's @ or reply to her waits
            # behind it) comes as an entry: familiarity, stance, her shorts; the full layers come with recall's person.
            for key in ('relationship','relationship_shared_from_program'):
                context.pop(key,None)
            # Whose own lines this turn shows (ids, before the rows read as labels): whom recall and understand_person
            # may name here; the program's lines are nobody's.
            # A visit's event person only authorizes the visit; it is not someone in the room.
            from .ingress import PROGRAM_AUTHOR
            manifest['present']=list(dict.fromkeys([*([] if event.get('episode_kind')=='visit' else [event['person_id']]),
                                                    *(row.get('author') for row in history
                                                                          if row.get('direction')!='outbound' and row.get('author')
                                                                          and row.get('author')!=PROGRAM_AUTHOR)]))
            if event.get('episode_kind','external')=='external':
                items,shown=_understanding.group_people(self.store,scene,event,persona,source)
                if items:
                    context['people_from_program']={'items':items,'note':PEOPLE_NOTE_INTAKE if _intake.on() else PEOPLE_NOTE}
                manifest['people_shown']=shown
        else:
            # Available with or without a record: her first understanding of someone creates it.
            context['understanding_update_from_program']={
                'available':True,'target':target_note,
                'note':UNDERSTANDING_NOTE}
        # What her hands can do is said at home only, never in a home turn a note from outside opened: outside the
        # list is the statement (ADR-135 D4). The guard's own test of such a turn decides it.
        if session_class==visibility.OWNER_PRIVATE and not self._opened_from_outside(event,session_class):
            self._capabilities(context,scene,event,session_class)
        if event.get('episode_kind')=='visit':
            # ADR-012 §4.2: nobody called her; the room as it is now, and what she came for. The person on the
            # event only authorizes the turn, so no block speaks of a current speaker.
            from . import places
            context['visit_from_program']=places.visit_block(self.store,scene,event.get('visit') or {},moment)
            # ADR-049: how long this conversation is, and on a write_notes visit the phrases to work out.
            from . import condense
            upkeep={}
            if condense.size_words(scene):
                upkeep['conversation']=condense.size_words(scene)
            if (event.get('visit') or {}).get('intent') in ('write_notes','condense'):
                found=condense.phrases(self.store,scene,persona,condense.last_look(self.store,scene['_id'],
                                                                                   event.get('event_id')),moment)
                if found:
                    upkeep['phrases']=found
            if upkeep:
                context['visit_from_program']['upkeep']=upkeep
            for key in ('relationship','sender_identity','understanding_update_from_program'):
                context.pop(key,None)
        if not recall and scene.get('channel_id') and not _errands.is_errand_visit(event):
            # ADR-066: once, that home sent her here and what she said (the request stays home).
            told=_errands.told_block(self.store,scene['_id'])
            if told:context['errand_from_program']=told
        if event.get('episode_kind')=='note':
            # ADR-018 §5.1: a note's own turn at home. Nobody here sent it; the person on the event only authorizes it.
            for key in ('relationship','relationship_shared_from_program','sender_identity','understanding_update_from_program'):
                context.pop(key,None)
        if scene.get('kind')=='group':
            # How old the talk is and how much was said since (owner 2026-10-06): an old line must read as old.
            from . import places
            context['pace_from_program']=places.pace(self.store,scene,schedule_zone)
            # Platform notices held for this group since its last turn, once (notices.py).
            held=notices.take(self.store,scene,persona)
            if held:
                context['notices_from_program']=held
            # The lines she let pass at the gate since her last turn here, once (attend.py).
            passed=attend.take_passed(self.store,scene,persona)
            if passed:
                context['passed_from_program']=passed
            # Muted there: every turn in that group says so before she speaks (own_mute.py).
            muted=own_mute.line(self.store,scene,schedule_zone,moment)
            if muted:
                context['muted_here_from_program']=muted
            from . import condense
            condensed=condense.condensed_block(self.store,scene,event.get('event_id'),moment)
            if condensed:
                context['condensed_from_program']=condensed
        manifest['context_sha256']=sha(canonical(context))
        f.manifest,f.model,f.policy=manifest,model,policy

    def _affect(self, f):
        """Her mood, how to record one, her feelings toward the person she is with, the proposals."""
        context,event,model,people,persona,policy,scene=f.context,f.event,f.model,f.people,f.persona,f.policy,f.scene
        scope,session_class=f.scope,f.session_class
        from .affect import AffectLedger
        ledger=AffectLedger(self.store,persona,model,policy)
        if ledger.enabled:
            # One heart per persona: the state is global; reasons, who and numbers stay owner-private (§6.5).
            m=ledger.model
            # Words only (AGENTS.md: interpreted state): her mood, its hints and reasons, and how to record one.
            from .affect import events_of, interpret, recording_guide
            where,mood=None,ledger.projection()
            if session_class==visibility.OWNER_PRIVATE:
                # ADR-018 §6: reasons she wrote outside say where she wrote them.
                titles,where={},{}
                for row in events_of(self.store,persona,
                        ids=[item['event_id'] for item in mood.get('contributions') or ()],
                        scopes_besides=[visibility.owner_private_scope(persona),'global-safe']).each(fields=['source_scope']):
                    scope_key=row.get('source_scope')
                    if scope_key not in titles:
                        titles[scope_key]=people.scene_title(scene_records.by_scope(self.store, scope_key))
                    where[row['_id']]='在%s记的'%titles[scope_key]
            read=interpret(m,mood,session_class,where,scope=scope)
            if read:                                    # ADR-086 D4: nothing at a quiet band outside home
                context['affect_from_program']=read
            context['how_to_record_from_program']=recording_guide(m)
            if scene.get('kind')!='group' and isinstance(context.get('relationship'),dict) and event.get('person_id'):
                # ADR-086 D1: her live feelings toward the person she is with, beside the relationship.
                felt=ledger.person_feelings(event['person_id'],session_class)
                if felt:
                    context['relationship']['feelings_toward']=felt
            proposals=ledger.proposals(scope,session_class)
            if proposals:
                context['affect_proposals_from_program']={'items':proposals,
                    'note':'情感评估路由给出的提案，只是建议：用 feel 逐条 accept、decline 或 edit（proposal_id 照抄）；过期的已明示，不再能采纳。'}
        f.ledger=ledger

    def _turn_cues(self, f):
        """What this turn is for: called, rhythm, phrasing, faults, how her words leave here, settlement."""
        from . import memory_tiers
        context,docs,event,ledger,manifest,model,moment=f.context,f.docs,f.event,f.ledger,f.manifest,f.model,f.moment
        persona,policy,recall,scene,session_class,source=f.persona,f.policy,f.recall,f.scene,f.session_class,f.source
        from .role_tools import called, CALLED_NOTE
        if not recall and called({'episode_kind':event.get('episode_kind','external'),'person_id':event.get('person_id'),
                                  'context':{'event':event}}):
            # ADR-086 E2: someone called her; what she can choose, in her wording. The same text every time, so the
            # delivery sends it once per session.
            context['called_from_program']=CALLED_NOTE
        from .rhythm import rhythm_block, recent_phrasing
        owner=(self.store.config.get('chat') or {}).get('person_id')
        last=message_records.inbound(self.store,author=owner,by='received_at').first(
            newest_first=True,fields=['received_at']) if owner else None
        rhythm=rhythm_block(self.store,model,policy,session_class,moment=moment,owner_last_at=(last or {}).get('received_at'))
        if rhythm and rhythm.get('local_time')==(context.get('clock_from_program') or {}).get('now_local'):
            # The same moment on the same clock is already in clock_from_program.
            rhythm={key:value for key,value in rhythm.items() if key!='local_time'}
        if rhythm:
            context['rhythm_from_program']=rhythm
        own=[row.get('text','') for row in message_records.spoken(self.store,scene['_id']).rows(
             newest_first=True,limit=int(effective(model,'phrasing.window',policy) or 20),fields=['text'])]
        phrasing=recent_phrasing(own)
        if phrasing:
            context['recent_phrasing_from_program']={'repeated_4grams':phrasing,
                'note':'你最近常用这些说法；只是提示，不禁止，换不换由你。'}
        # A turn of hers here failed in the program since her last turn here (ADR-076 R4): said once.
        from . import faults
        fault=faults.her_line(self.store,scene,schedule_rules.her_zone(self.store.config))
        if fault:
            context['fault_from_program']=fault
            manifest.setdefault('told',{})['fault']=scene['fault'].get('at')
        missed=faults.plan_line(self.store,scene,schedule_rules.her_zone(self.store.config))
        if missed:
            context['plan_fault_from_program']=missed
            manifest.setdefault('told',{})['plan_fault']={key:scene['plan_fault'].get(key)
                                                          for key in ('at','count','plans')}
        if scene.get('channel_id'):
            # How her words leave on a platform, and which lines are hers to answer now (coordinator._absorb).
            from . import channel_kinds
            from .role_tools import SPEAK_HARD_LINES
            replying=bool(channel_kinds.reply_parts(scene['_id']))
            most=int(effective(model,'speak.max_messages',policy) or 1)
            # How her words leave is said once, in her turn guide (block_guide.WORDS); here only what is this turn's,
            # and QQ's line count where QQ's rules apply.
            speak={**({'sent':REPLY_SENT%(most,SPEAK_HARD_LINES)} if replying else {}),
                   'new_lines':'这段对话里新来的话——包括你这次中途才到的——你看见了就算你接住了：'
                               '要回就在这次一起回，它们不会再单独叫你一次。'}
            # Her channel lost or regained a function she uses: said once here, at this turn (ADR-079 §9.7).
            from .capabilities import change_line
            leg=change_line(self.store,scene)
            if leg:
                speak['leg']=leg
            if session_class!=visibility.OWNER_PRIVATE:
                speak['one_self']=ONE_SELF          # ADR-018 §5.7: words only, nothing from elsewhere
            if replying and source and source.get('direction')=='inbound' and source.get('scene_seq') is not None:
                # ADR-079 §9.5: only in a turn where others spoke after the line that called her, their numbers to copy.
                from .capabilities import can_quote
                later=[row['scene_seq'] for row in message_records.inbound(self.store,scene['_id'],
                       after=source['scene_seq'],no_notice=True).rows(fields=['scene_seq'])] \
                    if can_quote(self.store,scene) else []
                if later:
                    shown='、'.join('〔%d〕'%n for n in later[:AMBIGUOUS_MAX])+('等' if len(later)>AMBIGUOUS_MAX else '')
                    speak['quote']=AMBIGUOUS%(len(later),shown)
            context['speak_from_program']=speak
        unsent=scene.get('unsent') or {}
        if unsent.get('text'):
            # ADR-064 phase 2, ADR-129 D8: words she wrote in the body of her last turn here never left; said once, in
            # every conversation.
            context['unsent_from_program']='没发出去：「%s」'%unsent['text']
            manifest.setdefault('told',{})['unsent']=unsent.get('episode_id')
        if event.get('episode_kind')=='settlement':
            from .affect import kind_label
            from .affect import SHORT_ID, amendments_of
            open_events=[{'event_id':e['_id'][:SHORT_ID],'feeling':kind_label(ledger.model,e.get('kind')),'why':e.get('why'),'ts':e.get('ts')}
                         for e in ledger.events() if e.get('open')
                         and not amendments_of(self.store,target=e['_id'],ops=['close','void']).first(fields=['_id'])] if ledger.enabled else []
            candidates=memory_tiers.candidates(self.store,effective(model,'memory.promotion.window_days',policy) or 7)
            if _intake.on():
                # ADR-137 D1: `ts` on her clock (G6); a candidate that is a person's line named by that line (G3),
                # and how many turns it came back in rather than their ids.
                for item in open_events:
                    item['ts']=schedule_rules.line_stamp(schedule_rules.her_zone(self.store.config),item.get('ts'))
                for item in candidates:
                    item['line_place']=self._line_place(scene,item.get('memory_id'))
                    if item['line_place'] is None:item.pop('line_place')
                    item['episode_count']=len(item.pop('episodes',None) or [])
            context['settlement_from_program']={'open_affect_events':open_events,
                'promotion_candidates':candidates,
                'promotion_quota':effective(model,'memory.promotion.daily_quota',policy) or 0,
                'note':'夜间沉淀：挂着的事可以 close / void（写理由）或保留；值得长期记住的可以 promote（fact/appraisal/signal + source_ids），配额与来源要求由程序检查。'}
            # ADR-096: each group's notes refold at settlement (and on her writes), not every turn.
            _folds=memory_tiers.Tiers(self.store,persona)
            for _slug in docs.slugs('group:'):
                _folds.refold(_slug,docs.read(_slug)[1],moment)
            # ADR-097: the word index of her groups' lines (a new generation, its learned words), its fire rows
            # past their keeping, then each place's common words counted again with the same cuts.
            from . import crossing as _crossing
            _crossing.build(self.store,moment)
            _crossing.prune(self.store,moment)
            _folds.rerate_all(moment)
            # ADR-016: once a week, the stickers she kept and has not been sending; dropping is hers.
            from .stickers import review_block as _sticker_review
            shelf_review=_sticker_review(self.store,persona,moment)
            if shelf_review:
                context['stickers_review_from_program']=shelf_review
            # The candidate pool: what people posted in her groups, for her to look at and keep or let go.
            from .stickers import candidates_block as _candidates
            pool=_candidates(self.store,moment)
            if pool:
                context['sticker_candidates_from_program']=pool

    def _finish(self, f):
        """The session class, the size, what woke her, the labels, the order, the final sha and what she carried; the
        turn's (system, context, manifest)."""
        from . import carried as _carried
        from . import group_admin
        brought_up,carried_here,context,event,manifest=f.brought_up,f.carried_here,f.context,f.event,f.manifest
        model,moment,people,persona,policy,scene=f.model,f.moment,f.people,f.persona,f.policy,f.scene
        session_class,system,system_ref,would_surface=f.session_class,f.system,f.system_ref,f.would_surface
        # Which writes and reads this turn allows is a program fact, stated plainly at home (ADR-135 D4: not outside).
        if session_class==visibility.OWNER_PRIVATE:
            context['session_class']=session_class
        # The ceiling applies to what a turn sends, not to what is prepared (coordinator._deliver, context_budget.py).
        from .context_budget import size as _size
        manifest['context_chars']=_size(context)
        # ADR-108 D5: a turn the program opened says what woke her; the person on its event only authorized it.
        from .wake_words import woken_by
        woken=woken_by(self.store,persona,event)
        people.relabel(context,scene,event['person_id'],speaking=woken is None)
        line_places(context.get('memories'))
        if woken:
            context['woken_by_program']=woken
        context=order_context(context,effective(model,'recall_protocol.order',policy))
        manifest['context_sha256']=sha(canonical(context))
        manifest['system_ref']=system_ref
        # ADR-096: what this turn carried, counted nightly (carried_counts): its pair's sections, the group-notes
        # sections shown, and what its own retrieval brought up.
        manifest['carried']=_carried.manifest(carried_here,system_ref['place'],session_class,moment,
            notes=['doc:%s#%s'%(group_admin.notes_slug(scene['_id']),s['sid'])
                   for s in (context.get('group_notes_from_program') or {}).get('sections') or []],
            brought_up=brought_up,would_surface=would_surface)
        return system,context,manifest
