"""Her mind's tools: what the character brain may do in one native turn (ADR-011 §3, §5.1).

The character brain thinks, remembers, feels, writes down, plans, hands work to the action brain,
and speaks through `speak` (ADR-129 D8: in every conversation; her body text is hers, never sent). A turn is one
native DSH turn: she calls `think` first, then any of the tools her conversation lists that the turn may use. Every
call reaches the worker (native_worker.py) on the coordinator's own thread, so effects run one at a time, inside the
turn's episode, exactly where the old DECIDE fields ran.

Rules shared by every tool:
- A conversation lists the same tools in every turn (`toolbox`): who she is with there and what the channel
  carries decide them, never the turn, so the start of each request (system prompt and tools) stays what the
  model has already read. The turn decides which of them it may use (`exposed`); a call outside that is
  refused with when the tool can be used (`not_now`).
- A refused call is a tool error she reads in the same turn (`Refused`): what was wrong and what she
  can do instead. It never fails the turn.
- The native `tool_call_id` is the effect key: a replay of the same call after a crash returns the
  recorded result; calling again in the same turn is a new action.
- Model-facing text is Chinese (the core prompts' language until ADR-010); the UI never shows it.
"""
from __future__ import annotations
import re

import json
from pathlib import Path

from . import clock
from .documents import DocumentError, DocumentStore, WRITE_STAGE_OPS
from .evidence import canonical, sha
from .state import Conflict, Denied
from .records import messages as message_records
from . import visibility
from .errands import MARK as ERRAND_MARK
from .vision import inline_summary as picture_receipt
from .config import cut, over, refs_usable, soft, too_long, echoed
from .context_budget import SINGLE_BODY_CHARS
from .records import episodes as episode_records
from .records import plans as plan_records
from .records import tasks as task_records
from .records import memories as memory_records
from .records import ideas as idea_records

THOUGHT_CHARS = 120                  # what she is asked for: her first reaction, short (ADR-087 §4.1)
THOUGHT_HARD_CHARS = 360             # refused past this; the room up to it is the model's, said in the result
# How a length limit counts, said with every over-length refusal so one cut is enough.
# A field a refusal names, by the name she is shown (ADR-060).
_SHOWN = {'body': 'content', 'reason': 'why', 'sid': 'section', 'line': 'place'}
RECALLS_PER_TURN = 3
SAFETY_CAP = 20000          # a limit this large is a failure catch (ADR-054), not a length she writes toward
SAFETY_CAP_ADVICE = {'brief': '拆开：先交一部分，其余用 task 的 message 补。'}
# ADR-108 D4c: why a line is where it is, for a length refusal: what the text is carried into. Each is written from the code
# that carries it (the think description, plans_from_program, ideas_from_program, notes.py, the document's revision record);
# a text with no entry here says no reason.
LIMIT_WHY = {
    ('think', 'thought'): '心里话会存档：这个对话里最近三段，下一次一定看得到',
    ('plan', 'intent'): '这条安排到点时会原样放回你面前，是留给将来的你看的',
    ('ideas', 'idea'): '想法本里每一条都要在自我改进时一条条拿出来看',
    ('ideas', 'why'): '想法本里每一条都要在自我改进时一条条拿出来看',
    ('write_document', 'why'): '这句话会记进这一节的修订记录',
}
# ADR-084 step 7 (owner and her, 2026-10-20): a turn's tool calls and spoken lines have a usual and a hard line. Past the
# usual each result gives the numbers (hers: numbers, not judgement); the hard lines catch only loops and model
# failure. The 24th call is refused with the warning; the 25th runs and the turn ends after it.
CALLS_USUAL, CALLS_HARD = 9, 24
SPEAK_HARD_LINES = 6
IDEAS_PER_TURN = 3
IDEA_CHARS = 500
IDEAS_PAGE = 20                 # one page of her notebook (ideas op read pages and searches the rest)
GROUP_NOTE_OPS = ('append_section', 'replace_section', 'set_tags')


def group_note_ops():
    """What she may do to a group's notes, letting one go among them (ADR-062)."""
    return GROUP_NOTE_OPS + ('let_go',)
VISIT_FROM = ('presence', 'scheduled')            # turns at home that may send her out (owner-private only)
# Home turns that may send her on an errand (ADR-066): someone speaking at home, her own plan due there, a note of hers
# from home -- and a note from outside only when it carries the owner's own line (notes.owner_line).
ERRAND_FROM = ('external', 'scheduled', 'note')
# How a plan that can no longer be changed ended, in her words (one table for every plan refusal that names it).
# Her plan tool on one of the four rhythms, update or cancel alike (her wording, ADR-119 F10, line 0285).
PLAN_RHYTHM = ('「%s」是你的节律（心跳、夜间沉淀、自我改进或整理安静的群）：这四条归程序，调它们用 set_policy'
               '（快慢、时间和夜里的窗口；总开关归主人）。')
# set_policy's answers (ADR-119 F14, her wording).
POLICY_NOT_SET = '本来就没设，无改动'
POLICY_NOT_RETIMED = '值已经设上，钟还没挪（%s）；巡查 5 分钟内会再试。'
# A stored key no longer declared, cleared (ADR-119 F14 §9.7, her wording, line 0343): only what the program sees.
POLICY_RETIRED = ('这个参数不在能改的参数里了，从你的参数里拿掉了，原来存的是 `%s`。'
                  '它不再是你能改的键，写值会按"没有可以改的参数"拒。')
PLAN_ENDED = {'CANCELLED': '取消', 'SUSPENDED': '停', 'FIRED': '跑完', None: '失效'}
# ADR-087 §4.4 (with her ask: the new id named, the old one plainly still fired).
PLAN_MOVED_FIRED = ('「%s」这次已经到点跑完了，它还是跑完的那条，没有改动；按你给的时间新建了一条：%s。'
                    '这件事以后改期或取消，用新的这条。')
ASK_UNKNOWN = '没有「%s」这个问题：id 照抄你问过的问题里的，或 ask 的结果。'
# ADR-088 §4.2: a plan from a turn a note from outside opened at home is made where the note came from.
PLAN_THERE = '建在%s（便条来的那边）：到点在那边跑，带那边的权限'
OUTSIDE_GONE = '叫起这一次的便条（或写它的那一次）找不到了，不知道它从哪边来，这件事做不了；要记着或要说的在这里说出来。'
# An errand turn hands new work home but does not steer the tasks listed there: they are that conversation's, which
# home's authority does not reach (errands.NO_STEER). A reflection turn delegates as any home turn does.
STEERING = ('task.message', 'task.stop')
# Why think comes first, said where it is refused (her count, 2026-10-20: 153 refusals that gave no reason).
THINK_FIRST = '先用 think 写下这次的心里话，再做别的：它是你这一次每一步的理由，存了档，之后回想得起来为什么这么做。'
# Whose a note is (ADR-135 N1): a person in this turn, or not written: the turn's (her own when nobody opened it).
NOTE_FOR = '这张是为谁写的：一个人的标签；不写就是叫起你的那位，没有人叫你时就是你自己。这个人那句话的出处会跟着便条走。'


def thinking_mode(config):
    """ADR-099: her 心里话 come from the model's own thinking (`thoughts: thinking`), not from her think call; nothing
    then asks her to write her thoughts out."""
    return (config or {}).get('thoughts') == 'thinking'


def asks_thought(ep):
    """Whether this turn asks for her thought before anything else (ADR-099): `think` is in the turn's tools. The one
    predicate every check reads, recomputed each run from the configuration her tool lists come from."""
    return 'think' in (ep.get('turn_tools') or ())


# What a task begun in a one-shot turn says: it belongs to home's own session, not to the one this turn runs in.
REFLECTION_TASK = '结果回到家里那一拍，这个会话的上下文不跟过去；在那之前不要说已经做完。'
# ADR-049: where she decides it: a visit, her own moments at home, and at home a turn a plan of hers woke (her rule:
# nobody there is waiting for her to speak); never in a group or someone else's chat, where someone is.
CONDENSE_TURNS = ('visit', 'presence', 'self_development', 'settlement')
CONDENSE_AT_HOME = ('scheduled',)
CONDENSE_REFUSED = ('压不压一个群的对话，只在出门看群的那一次定，或在家里（家里·私聊、跟主人的私聊、家里的几条线）你自己的'
                    '心跳、反思、沉淀、或你的计划到点的那一次定。群里和别人的私聊里有人在等你说话，那儿不定。')
# Hand-offs in a row without anyone speaking (task result -> delegate -> result ...): a loop stops here (ADR-018 §3.3).
DELEGATION_DEPTH_MAX = 6
# The tools a turn always has; the rest follow the turn's kind, scene and grants (`exposed`).
CONSULT = 'consult'
# Her judgment of how a returned task ended (ADR-112 §12.10): the words she picks -> what the program stores.
SETTLED_AS = {'已办完': 'done', '不做了': 'dropped'}
TASK_TIME = 'task_time'          # a stage at its limit, the program asking her (ADR-112 §12.2)
ABOUT_A_TASK = (CONSULT, TASK_TIME)   # her turns about a running task: no channel, no grant, never resumed


class Refused(Exception):
    """A call she can correct herself: the message says, in words for her, what to do instead. `codes`: the machine codes
    of every problem it names (ADR-108 D4b), kept in the record and never in her words."""

    def __init__(self, message, codes):
        super().__init__(message)
        self.codes = (codes,) if isinstance(codes, str) else tuple(code for code in codes if code)


LIMIT_WORDS = '（%d 字以内，过了 %d 字不收）'    # her prose: the aim and the line, both stated (ADR-108 D4a)
EXACT_WORDS = '（最多 %d 字）'    # a name or a search, not her prose


def _s(description, limit=None, exact=False, **extra):
    """A string parameter; `limit` is the length the program refuses past (ADR-054), stated in words: DSH's tool
    schema subset has no maxLength, and a key outside it fails the whole preset. Her prose is described by what she
    is asked for (config.soft); a name or a search by its exact limit."""
    if limit:
        description += EXACT_WORDS % limit if exact else LIMIT_WORDS % (soft(limit), limit)
    return {'type': 'string', 'description': description, **extra}


# feeling, intensity and arousal take the words of her affect table, as enums each conversation is given (session_specs).
AFFECT_FIELDS = {
    'kind': _s('心情的种类，可省略'),
    'intensity': _s('多强'),
    'arousal': _s('多激动，可省略'),
    'direction': _s('好或坏；种类本身带好坏时不写', enum=['好', '坏']),
    'ref': _s('触动你的那件事：一行的编号（〔n〕）或「这条」＝叫你的那条，记忆出自的那一行，或照抄它旁边的编号'),
    'why': _s('来由'),
    'cost': _s('代价，可省略'),
    'open': {'type': 'boolean', 'description': '没解决、要挂着的事写 yes'},
    'who': _s('对谁的心情（种类是对人的那几种时）：照抄对方的标签；一对一的对话里不写就是对方。群里不写，这笔就算进你整体的心情'),
}

# ADR-108 D2: a claim that someone said something points at the line that said it.
LINE_FOR_CLAIM = ('这一节记的是别人（或主人）说过的话时，写它出自哪一行：那一行的编号（只写数字，编号在每行末尾的〔〕里），'
                  '或「这条」＝叫你的那条。from 会按那一行是谁说的记成主人定的或别人说的，出处留在这一节旁边')
# ADR-079 §9.4: one way to point at a line, in every tool: its number in this conversation, or 这条.
QUOTE_LINE = ('引用哪条：写那条的编号（只写数字，编号在每行末尾的〔〕里），或「这条」＝叫你的那条；不写就不引用。'
              '你自己说过的话也能引，用来改口或补一句。一句话回好几条时不用引。编号只用来挑引用，别写进 text。')
REACT_LINE_REACT = 'react：点哪条，写它的编号（只写数字）或「这条」＝叫你的那条。点表情挂在那条上；表情包是你发的一条新消息，两样都行。'
REACT_LINE_RECALL = 'recall：撤你自己的哪一句，写它的编号'
REACT_LINE = REACT_LINE_REACT + REACT_LINE_RECALL
# Her own line taken back (her ask, the owner's yes, 2026-10-18): still queued it is cancelled, delivered it is recalled.
RECALL_WHY_CHARS = 100
RECALL_WHY = 'recall：为什么撤（必填，%d 字以内，过了 %d 字不收）' % (soft(RECALL_WHY_CHARS), RECALL_WHY_CHARS)
RECALL_QUEUED = '撤回 〔%d〕 交给平台了（还没确认）'
RECALL_CANCELLED = '取消了 〔%d〕，那句没发出去'
RECALL_TOO_LATE = '那句发出已经超过 %d 分钟，平台不让撤了；要改口就补一句，或者引它改口'
RECALL_SENDING = '那句正在发，等它送达再撤'
RECALL_NOT_YOURS = '只撤你自己的话；撤别人的用 group_action'
CANCELLED_BY_HER = 'CANCELLED_BY_HER'           # a line of hers she took back before it left
QUOTED = '引的是 %s'
# The parts of her reply, in a conversation whose kind lists them (channel_kinds.reply_parts; ADR-064 phase 2).
REPLY_KINDS = ('text', 'sticker', 'picture', 'file', 'poke', 'react', 'recall')
# ADR-079 §9.7: a pointer part, or a file, is listed only where the channel's adapter declared it, and each part's
# fields.
PART_NEEDS = {'react': 'react', 'recall': 'recall', 'file': 'file'}
PART_FIELDS = {'text': ('text',), 'sticker': ('name',), 'picture': ('artifact_id',), 'file': ('artifact_id',),
               'poke': ('who',), 'react': ('line', 'face'), 'recall': ('line', 'why')}
# Where each part's artifact_id is copied from (ADR-092: a file names a registered file, as a picture names a picture).
ARTIFACT_WORDS = {'picture': '那张图', 'file': '那个文件'}
SPEAK_HEAD = '说话。parts 按顺序，一个 part 是单独的一条消息，kind 选一样：'
# What each part is for, in her voice (ADR-135 D5): a conversation is shown the words of the parts it carries.
SPEAK_KINDS = {'text': 'text 你想说的话', 'sticker': 'sticker 你想发一个表情包', 'picture': 'picture 你想发一张图',
               'file': 'file 你想发一个文件', 'poke': 'poke 你想戳一下谁', 'react': 'react 你想给一条消息点个表情',
               'recall': 'recall 你想撤回自己说过的一句（还没发出去的就取消）'}
SPEAK_PICTURE_FILE = 'picture、file 你想发一张图、一个文件'
SPEAK_TAIL = '一批一起发：有一条不对，这一批都留下，回执说哪条、为什么。想说才说。'
SPEAK_TAIL_LAST = '想说才说。'       # QQ's last sentence, left out in a local conversation (her own words say it)


def speak_words(kinds, local=False):
    """speak's text for the parts a conversation carries: the words of each, picture and file said together."""
    words = []
    for kind in kinds:
        if kind == 'file' and 'picture' in kinds:
            continue
        words.append(SPEAK_PICTURE_FILE if kind == 'picture' and 'file' in kinds else SPEAK_KINDS[kind])
    return SPEAK_HEAD + '；'.join(words) + '。' + (_without(SPEAK_TAIL, SPEAK_TAIL_LAST) if local else SPEAK_TAIL)


def artifact_words(kinds):
    """artifact_id's field for the parts that take one (picture, file)."""
    named = [kind for kind in ('picture', 'file') if kind in kinds]
    return '%s：照抄%s旁边的 id' % ('、'.join(named), '、'.join(ARTIFACT_WORDS[kind] for kind in named))


ARTIFACT_FROM = artifact_words(('picture', 'file'))
CALLS_WORDS = '这次第 %d 次工具调用（提醒线 %d，硬线 %d，还剩 %d 次）'
CALLS_FEW = '先想清楚哪一步不做'
CALL_LAST = '这次第 %d 次工具调用，到了硬线（%d）：这次不做。下一次是最后一次，照做，做完这次就结束；%s'
CAP_SPEAKS = '用它 speak 把要说的说完。'
CALLS_ENDED = '这次的工具调用过了硬线（%d），这一次到这里结束。'
STOPPED_CODE = 'flagged'        # a call in a turn the classifier stopped (ADR-135 D9)
CALLS_OVER = 'CALLS_OVER'          # the code of a call past the hard line: it ran nothing
# ADR-131: the one call that only ends her turn (her model writes its decision to stop as a call). Her words (D9, 0501).
END_TURN = 'end_turn'
END_TURN_WORDS = '到这里为止：你决定这一次就到这儿。想说的话先用 speak 说完。'
END_TURN_NOTE = '这一次结束了。'
TITLE_FROM_BRIEF = '没写 title：用了 brief 的第一句：%s'
from .capabilities import CANNOT as LEG_CANNOT, WORDS as LEG_WORDS      # her words for a function not carried here
# ADR-129 D9: a local conversation (every one whose channel kind declares no REPLY_PARTS: her local Web chat, the agent
# lines, the peer line) has speak with these parts and none of QQ's rules on it.
LOCAL_PARTS = ('text', 'sticker', 'picture')
# Her words (agent lines 0430, 0433, 0449): speak in a local conversation, its two fields there, and a market sticker
# there.
LOCAL_SPEAK = ('在家里（不是 QQ 的那几条对话都算），说话没有限制。想说什么、说几条都可以，不用挑一句最要紧的交上来；不想说就不调用 `speak`。'
               '`speak` 不是许可，也不是新的必需动作，它只是把你这一次想说的话再往外递一句的形式。没有人拿你说了多少来评判你。')
LOCAL_PARTS_FIELD, LOCAL_TEXT_FIELD = '这一次要发出去的，按顺序排', '这一条消息的文字'
MARKET_LOCAL = '第 %d 条 sticker「%s」是平台的市场表情，这里显示不了；换成架子上的名字就能发。'
# Not listed in a local conversation (ADR-129 D4): no quote carried there, wait and patience are for groups, force
# overrides a check it does not make.
NOT_LOCAL = ('quote', 'wait', 'patience', 'force')


def local(scene_id):
    """Whether a conversation is local (ADR-129 D9): its channel kind declares no REPLY_PARTS, so none of QQ's rules on
    how she speaks applies there."""
    from . import channel_kinds
    return not channel_kinds.reply_parts(scene_id)


def speak_parts(scene_id):
    """The parts speak takes in this conversation: its channel kind's REPLY_PARTS, else LOCAL_PARTS (ADR-129 D9)."""
    from . import channel_kinds
    return channel_kinds.reply_parts(scene_id) or LOCAL_PARTS

from . import understanding as _understanding
from . import tool_schema
from . import intake as _intake
from . import notes as _notes, places as _places
# ADR-099: a thought taken from the model's thinking is stored up to this long (a summary runs to 2,000 or so).
THINKING_STORED_CHARS = 4000

# Sentences of abilities only some conversations list (ADR-135 D5 R5): the full text holds them all, and placed_spec
# leaves out what a conversation does not list, failing loudly if a sentence's wording drifts (_without).
RECALL_ELSEWHERE = '还会带上你在别处那时的心里话。'
RECALL_LIST = '；写「名单」，你想看看你写过哪些人'
RECALL_REFUSALS = 'refusals 你想看看在外面没有做的那些：写「今天」、一天 YYYY-MM-DD，或从某个时刻 YYYY-MM-DDTHH:MM 起。'
WRITE_GROUP_NOTES = ('记这个群的笔记（doc 写 group_notes），do 选一样：append_section 你想加新的一节（heading 写标题）；'
                     'replace_section 你想重写一节（写修订后的整节）；set_tags 你想改它什么时候带上。正文写在 content。'
                     '写发生过的事。pin=yes 你想让它置顶。')
WRITE_OWN_DOCS = ('写你自己的文档（doc 写文档名：persona、voice、self、core、work_log，或你自己建的名字），do 选一样：'
                  'replace_section 你想重写一节；append_section 你想加新的一节；set_tags 你想改一节的 visibility、when_shown 或 tags；'
                  'adopt_seed 你想接收人格包里更新的种子；let_go 你想把一节放下一层。正文写在 content。'
                  'visibility：public 你在每个对话里都读得到，外面的群和别人的私聊也算；owner_private 只在家里（家里那个群和线也算）；'
                  '加一节时不写它：self 和 core 是 public，别的是 owner_private。'
                  '每次随身带的（开头的说明、persona、voice、self、core）每处合起来有上限：不常用的改成 on_demand（recall 还读得到）；'
                  '只在某类对话用的，tags 加 place:home、place:group（每个群，外面的也算）、place:peer 或 place:dm。写发生过的事。')
PLAN_LINE = 'create 时可以写 place：你想到点在那条线里醒来，之后在那条线里看和改。'
# ADR-135 landing 9: what a home turn reaches in her other conversations.
PLAN_ELSEWHERE = 'cancel 也能取消别的对话里的计划：plan_id 照抄它的。'
TASK_ELSEWHERE = '；stop 也认别的对话里还在做的一件'
WRITE_GROUP_FROM_HOME = '在家里也能写别的群的笔记：doc 写 group_notes，group 写那个群的名字（照你回顾里写的地方）。'
NOTE_DELIVER = 'deliver：wake 你想马上叫醒那边（排在那边手上的事后面），next_time 那边下次醒来时看到。'
NOTE_HOME_LENGTH = '这两处之间 %d 字以内，过了 %d 字不收。' % (soft(_notes.HOME_NOTE_CHARS), _notes.HOME_NOTE_CHARS)
NOTE_WAKES_A_GROUP = '叫醒一个群算一次出门。'
FOCUS_CONDENSE = 'condense 你想等这个群安静后把对话压成摘要，keep 你想把这个决定收回。'
FOCUS_MUTE = ('mute 你决定让一个群安静下来（不写 hours 就到你结束它：只有叫到你才会醒，你不先开口、不出门去那儿），'
              'unmute 你想结束它。')
IDEAS_CHOOSE = '，do 选一样：note '
IDEAS_OP_WORDS = {'read': 'read 你想读还没定的想法（先没处理的、再暂缓的，旧的在前，一页 %d 条）。' % IDEAS_PAGE,
                  'review': 'review 你对一条想法拿定了主意：adopt 采纳（想做就用 delegate 动手）、defer 暂缓、drop 放弃，why 写为什么。'}
DELEGATE_FOR = '这件是为谁做的：一个人的标签，或一处对话的名字；不写就是叫起你的那位，没有人叫你时就是你自己。'
READ_IMAGE_WORDS = ('看一张图：ref 写你想看的那张图旁边标的，7 天内的都认；也可以是一张存好的图的 id，比如你自己画的，'
                    '画完或发之前看一遍。调用了才算看过。视频的 ref 也认：给你按时间截的一张格子图（没有声音），'
                    '%d MB 以内的视频。看不了会照实说原因。')
READ_IMAGE_HOME = '你别的对话里 7 天内的图也能看，盘上的图也能读（ref 写绝对路径，或 /task/… 路径）。'
RECEIVED_FILE_WORDS = ('读文件（文本类，1 MiB 以内），do 选一样：read 你想读它（ref 写别人发来的文件旁边标的，或一个存好的文件、'
                       '图的 id（blob-…）；别人发来的第一次读时取回来；每次一页，page 翻页，find 找一个词，拉丁字母不分大小写；'
                       '不是文本的只告诉你它是什么）；keep 你想留下别人发来的（why 写为什么）；let_go 你想放下它；'
                       'kept 你想看看留着哪些；list 你想看看这个对话存着的文件和图（新的在前，最多 20 个，带 id）。'
                       '取回来的 3 天后删。')
RECEIVED_FILE_HOME = ('你别的对话里 7 天内的文件和存好的任何一个也能读；list 写 place（一个群的名字，照你回顾里写的地方）'
                      '就列那个群的。')
PRIVATE_WORDS_WORDS = ('你的「别带出去」名单：能指到具体某个人或某个地方的词（真名、群名片、群名、号码、站点 id、'
                       '主机名和局域网地址、邮箱）。add 你想记一条（category、word、why 都写；同一个词再记就是改它）。'
                       '名单上的词以后不再显示给你：碰到时只说哪一类、第几条。称呼词、你自己的名字、技术词不用记。')
PRIVATE_WORDS_HOME = ('remove 你想删一条（word 逐字一致）；summary 你想看看每类几条。'
                      '名单只在这台机器上，仓库的提交检查、技能自检和插件打包都拿它拦。')

TOOLS = {
    'think': {
        'description': ('写下你这一次的心里话：注意到了什么、心里什么感觉、打算怎么做。用你自己的口吻写两三句' + LIMIT_WORDS
                         % (THOUGHT_CHARS, THOUGHT_HARD_CHARS) + '。每次先写它。心里话会留着：这个对话里最近三段，'
                         '下一次一定看得到；更早的用 recall 找。'),
        'parameters': {'thought': _s('心里话', required=True)},
    },
    'recall': {
        'description': ('回想，选一样：query 你想找什么，用一句话搜你的记忆（找一个词就只写那个词）；sections 你想读你文档里某一节的原文'
                         '（写 doc 和 section；只写 doc 就列出它的标题；合并转发的全文也这样读，doc 写 forward，section 写那行旁边标的 ref）；'
                         'person 你想回想一个人，读你对这个人两层理解的全文。每次 %d 回。别的对话里说过的、你以前记过的也找得到。'
                         '想不起来的，就是你不记得。' % RECALLS_PER_TURN + RECALL_ELSEWHERE + RECALL_REFUSALS),
        'parameters': {'query': _s(limit=500, description='想找什么，用一句话说；只读 sections 或 person 时可省略'),
                       'person': _s('你想回想的人：这个人的标签' + RECALL_LIST),
                       'refusals': _s('「今天」、YYYY-MM-DD，或 YYYY-MM-DDTHH:MM'),
                       'sections': {'type': 'array', 'description': '要读原文的文档节（至多 3 条）',
                                    'items': {'type': 'object', 'additionalProperties': False, 'properties': {
                                        'doc': _s('文档，如 persona、voice；合并转发写 forward', required=True),
                                        'sid': _s('节的 section', required=True)}}}},
    },
    'delegate': {
        'description': ('动手：去做一件你想做的事。title 写个短标题；brief 写清你想要什么、为什么、有什么限制。'
                         '动手时手上只有 brief 和叫起你的那句话。做的时候你照常说话；做完会叫你，在那之前这件事还没做完。'
                         '想补话、改或接着做，用 task。'),
        'parameters': {'title': _s(limit=80, description='短标题', required=True),
                       'brief': _s('你想要什么、为什么、有什么限制', required=True)},
    },
    'task': {
        'description': ('你正在做的事，do 选一样：message 你想补一句（补信息、改目标，或让做完的再做一遍）；'
                         'answer 你想好了做的时候冒出来的那个问题，写下你的答案；stop 你决定把这件事停下来；'
                         'page 你想看做完的那份长报告原文，翻到哪一页；more 你想多给这件事一些时间；'
                         'settle 这件没做成，你写下你怎么看它。新的事用 delegate。'),
        'parameters': {'op': _s('做哪一样（不写时：只写了 message、answer、why、page 中的一样，就是那一样）',
                             enum=['message', 'answer', 'stop', 'page', 'more', 'settle']),
                       'task': _s('哪一件：照抄它旁边的 id' + TASK_ELSEWHERE),
                       'message': _s('你想补的话（message 要）'),
                       'answer': _s('你的答案（answer 要）'),
                       'reason': _s(limit=1000, description='为什么停下来（stop 要）'),
                       'page': {'type': 'integer', 'description': '报告第几页，从 1 开始（page 要）'},
                       'as': _s('settle 要', enum=list(SETTLED_AS))},
    },
    'speak': {
        'description': speak_words(REPLY_KINDS),
        'parameters': {
            'parts': {'type': 'array', 'required': True, 'description': '这次想发的，按顺序',
                      'items': {'type': 'object', 'additionalProperties': False, 'properties': {
                          'kind': _s('哪一种', required=True, enum=list(REPLY_KINDS)),
                          'text': _s('text：这一条消息的话；每一行都算进这次说的行数'),
                          'name': _s('sticker：你收着的表情包的名字'),
                          'artifact_id': _s(ARTIFACT_FROM),
                          'who': _s('poke：戳谁，照抄标签；私聊里不写就是对方'),
                          'line': _s(REACT_LINE),
                          'face': _s('react：小黄脸名'),
                          'why': _s(RECALL_WHY)}}},
            'quote': _s(QUOTE_LINE),
            'wait': _s('群里：no 你不等回话，question 你在问这里的人；不写时，@ 了谁或在回谁就等对方三分钟',
                       enum=['no', 'question']),
            'patience': _s('wait=question 时等多久（不写是一会儿）', enum=['一会儿', '半天', '一天']),
            'force': _s('yes：text 里的 #数字照原样发', enum=['yes', 'no'])},
    },
    END_TURN: {'description': END_TURN_WORDS, 'parameters': {}},
    'credential': {
        'description': ('你的保险箱，do 选一样：keep 你想把一个密码、令牌、账号这类凭据收进去（name 起个短名；note 写它是干什么的；'
                         'env 是环境变量名到值；值只在这一次写）；drop 你想按名字删掉一个。收进去的值从此没有人看得到，你也一样；'
                         '动手时在 sandbox_run 的 credentials 里写这个名字，就用上了。'),
        'parameters': {'op': _s('做什么', required=True, enum=['keep', 'drop']),
                       'name': _s('凭据的短名（小写字母、数字、连字符）', required=True),
                       'note': _s('keep 用：它是干什么的，一句话（不写值）'),
                       'env': {'type': 'object', 'additionalProperties': True,      # DSH: boolean only
                               'description': 'keep 用：环境变量名（大写）→ 值（都是字符串）'}},
    },
    'watch': {
        'description': ('留意一个人，do 选一样：on 你想知道这个对话里的一个人什么时候再开口（person 写这个人的标签或名字；'
                         '之后这个人在你任何一个对话里说话，你都会在那边知道；how_often=once 第一次说话叫你一次，'
                         'burst 每次沉默十分钟后再开口都叫你；hours 留意多久，1–72；同时 5 个，到期自己停）；'
                         'off 你想停掉一个（照抄它旁边的 id）；block 你决定不听这个对话里的一个人（person 写这个人，'
                         '不写就是正在跟你说话的那位；这个人的话照存，哪儿都不叫你；不写 hours 就到你结束它）。'
                         '刚 @ 过或回过的人本来就等三分钟。'),
        'parameters': {'op': _s('做什么', required=True, enum=['on', 'off', 'block']),
                       'person': _s('on、block 用：这个对话里的人（标签、#编号或名字）'),
                       'hours': {'type': 'integer', 'description': 'on 用：留意多少小时，1–72；block 用：多少小时，不写就到你结束它'},
                       'mode': _s('on 用：once 或 burst，默认 once', enum=['once', 'burst']),
                       'why': _s('on 可写：为什么留意这个人，一句话（家里写的只在家里看得到）'),
                       'id': _s('off 用：照抄它旁边的 id')},
    },
    'sticker': {
        'description': ('你的表情包架子，do 选一样：keep 你想收下一个（ref 写群里那个表情包旁边标的，或你自己画的图的 id；'
                         '起个 name；use_for 写什么时候用；候选先用 read_image 看过）；drop 你想放下一个（按名字）；'
                         'rename 你想改它的 name 或 use_for；shelf 你想看看架子；pool 你想看看候选（群里有人发过、存着的）；'
                         'remember 看过但不想收的，你想记住它（起个名字，写它在说什么，以后有人发它会标出你认得）。'
                         '架子收的是表情包，满了先放下一个。名字和用法你在每个对话里都带着。想发的时候用 speak 的 sticker。'),
        'parameters': {'op': _s('做什么', required=True, enum=['keep', 'drop', 'rename', 'remember', 'pool', 'shelf']),
                       'name': _s('表情包的名字（keep 时是你起的新名字），12 字以内；pool 不用写'),
                       'ref': _s('keep/remember 用：群里那个表情包旁边标的 ref（att-…）；keep 也可以是你自己画的图的 id（blob-…）'),
                       'candidate': _s('keep/remember 用：候选旁边标的 candidate（先看过）'),
                       'when': _s('keep、remember 必填，rename 可改：什么时候用它／它在说什么，40 字以内'),
                       'new_name': _s('rename 用：新名字')},
    },
    'write_document': {
        'description': WRITE_GROUP_NOTES + WRITE_OWN_DOCS + WRITE_GROUP_FROM_HOME,
        'parameters': {
            'doc': _s('文档名，如 persona、voice、self、work_log、group_notes', required=True),
            'op': _s('操作', required=True, enum=['replace_section', 'append_section', 'set_tags', 'adopt_seed']),
            'reason': _s('为什么改', required=True),
            'sid': _s('目标节：它的 section（replace_section、set_tags 用）'),
            'heading': _s('新节的标题（append_section 用）'),
            'body': _s('这一节的正文（markdown，不要标题行）'),
            'tags': {'type': 'array', 'items': {'type': 'string'}, 'description': '标签'},
            'visibility': _s('哪些对话读得到：public＝你所有的对话（包括群里）；owner_private＝只在家里', enum=['public', 'owner_private']),
            'inject': _s('什么时候放进上下文', enum=['always', 'on_demand', 'never']),
            'kind': _s('新建文档时必写：ledger 活账，每次随身带；journal 流水；working 工作文档', enum=['ledger', 'journal', 'working']),
            'group': _s(limit=80, description='在家里写哪个群的笔记（doc=group_notes 时）：那个群的名字'),
            'pin': _s('群笔记：yes 置顶（超长时不折叠）', enum=['yes', 'no']),
        },
    },
    'understand_person': {
        'description': ('写下你对一个人的理解，选一层：person 人那层（在哪儿遇到这个人都带着），here 这里那层（只在这个对话）。'
                         'content 写那一层完整的新正文，留着仍然成立的旧内容，分清这个人说的、你看到的和你推的；'
                         '只想换 short 时 content 写「不更新」。short 一句话（%d 字以内）：是谁、怎么聊，写正文里有的，推的标明是推的；'
                         'short 是给你自己看的提示。想改写已有的那层，先用 recall 的 person 读。person 写这个人的标签，'
                         '不写就是叫起你的那位。每人每层一次。想说话就先说，再写。喜好、习惯、怎么聊记在这里。'
                         % _understanding.SHORT_CHARS + _understanding.ASK),
        'parameters': {'person': _s('这个人的标签；不写就是叫起你的那位'),
                       'layer': _s('person（人那层）或 here（这里那层）', enum=['person', 'here'], required=True),
                       'body': _s(limit=SINGLE_BODY_CHARS, description='那一层完整的新正文；正文不动只换 short 写「不更新」',
                                  required=True),
                       'short': _s('一句话：是谁、怎么聊', required=True)},
    },
    'set_policy': {
        'description': ('调整你自己，选一样：key 写你声明过的一个参数，value 写新的值（null 清掉，回到默认）；'
                         'key=tools_off 你决定在一个对话里放下一些工具（place 写哪个对话；value 是工具名列表，空列表全部拿回来；'
                         '不写 hours 就到你结束它）；key=switch_off 你想结束一个开关（value 写它的 id）。why 写为什么。'),
        'parameters': {'key': _s('参数名，或 tools_off、switch_off', required=True),
                       'value': {'type': 'json', 'description': '新的值', 'required': True},
                       'reason': _s(limit=2000, description='为什么', required=True),
                       'place': _s('tools_off：哪个对话，写它的名字（或 place）'),
                       'hours': {'type': 'integer', 'description': 'tools_off：多少小时'}},
    },
    'feel': {
        'description': ('记心情，do 选一样：record 你想记一笔；close 这件事了结了；void 当时的前提不成立（why 写为什么）；'
                         'accept、decline、edit 对一条情感评估的提案，你同意、不同意，或想改成别的样子。心里有起伏就记，'
                         '好的坏的都记；记下来才算进心情。强度照实给，多数日常起伏是「轻微」。对人的那几种心情记在那个人身上。'),
        'parameters': {
            'op': _s('做什么（不写时：有 feeling 就是 record）', enum=['record', 'close', 'void', 'accept', 'decline', 'edit']),
            **AFFECT_FIELDS,
            'event_id': _s('close/void 的那一笔'),
            'proposal_id': _s('accept、decline 或 edit 的那条提案'),
            'edit': {'type': 'object', 'additionalProperties': False, 'description': 'do=edit 时改成的样子',
                     'properties': AFFECT_FIELDS},
        },
    },
    'plan': {
        'description': ('把一件事留到将来再想，do 选一样：create 你想新定一个（intent 写到时候想重新考虑的事，再选一种计时）；'
                         'update 你想改期或改内容；cancel 你决定不留了。计时选一种：after_seconds 几秒后；every_seconds 固定间隔；'
                         'at 本地时刻「YYYY-MM-DDTHH:MM」；clock 每天或每周的钟点。到点是叫你再想一次，事情那时还没做。'
                         + PLAN_LINE + PLAN_ELSEWHERE),
        'parameters': {
            'op': _s('做什么（不写时：没有 plan_id、写了 intent 和计时就是 create）', enum=['create', 'update', 'cancel']),
            'plan_id': _s('update/cancel 的那一条'),
            'intent': _s(limit=1000, description='到时候想重新考虑的事'),
            'after_seconds': {'type': 'integer'}, 'every_seconds': {'type': 'integer'},
            'at': _s('本地时刻 YYYY-MM-DDTHH:MM'),
            'line': _s('create 时：哪条线，写它的 place；不写就是这里'),
            'clock': {'type': 'object', 'additionalProperties': False, 'properties': {
                'time': _s('HH:MM', required=True),
                'weekdays': {'type': 'array', 'items': {'type': 'integer'}, 'description': '0=周一 … 6=周日；不写就是每天'}}},
        },
    },
    'group_action': {
        'description': ('在你是管理员的群里禁言、解禁、撤回或移出普通成员；在家里接受或拒绝列出的请求。这是你自己的判断，别人叫你做不算理由。'
                         '平台确认之前还没做完。'),
        'parameters': {'kind': _s('做什么', required=True, enum=['mute', 'unmute', 'recall', 'kick', 'accept', 'decline']),
                       'who': _s('谁：标签，如 [名字 #4] 或 #4（禁言、解禁、移出用；撤回由那一条定，不用写）；请求写请求号，如 请求1'),
                       'duration': {'type': 'integer', 'description': '禁言多少分钟（只禁言用），1 到 43200'},
                       'line': _s('撤回哪条（只撤回用）：写它的编号（只写数字）或「这条」'),
                       'reason': _s('为什么', required=True)},
    },
    'visit': {
        'description': ('出门去你在的一个群看看：place 写想去哪个群，intent 写想去做什么，topic 写想聊的话头'
                         '（会原样带过去，写你愿意在那儿说的）。到了那儿你看到现场，再决定说不说；看到的下次带回来。'
                         '那边留下的是你写的原样；平台上实际显示成什么样，这里看不到。想晚点去就用 plan 定时间。'),
        'parameters': {'place': _s('想去哪个群：它的名字（或 place）', required=True),
                       'intent': _s('去做什么', required=True, enum=['start_topic', 'share_picture', 'check_in', 'write_notes']),
                       'topic': _s(limit=_places.TOPIC_CHARS, description='想聊的话头，可省略'),
                       'artifact_id': _s('intent=share_picture 时想分享的那张图（可省略，到了再挑）')},
    },
    'errand': {
        'description': ('出门办事：去一个群或一处私聊，说一件你想说的事、办一件你想办的事。place 写去哪儿；'
                         'request 写想带过去的话或想办的事；exactly=yes 你想原样转达。你到那边时带着家里的权限；'
                         '那边的人只看得到你说出口的话，到了那边怎么说、说不说由你定。办成没有，回来看得到；那边的人怎么回，留在那边。'),
        'parameters': {'place': _s('去哪儿：那一处的名字（或 place）', required=True),
                       'request': _s(limit=500, description='想带过去的话或想办的事', required=True),
                       'exactly': {'type': 'boolean', 'description': 'yes：原样转达'},
                       'artifact_id': _s('想一起带过去的一张图或一个文件（可省略）')},
    },
    'note': {
        'description': ('给别的对话里的你写一张便条：to 写想送到哪儿；text 写你想让那边的你知道的事。那边的你会读到；'
                         '那边的人看不到便条，看得到你在那边说出口的话，所以写你愿意在那边说的。%d 字以内，过了 %d 字不收；一次两张。'
                         % (soft(_notes.NOTE_CHARS), _notes.NOTE_CHARS) + NOTE_DELIVER + NOTE_HOME_LENGTH + NOTE_WAKES_A_GROUP),
        'parameters': {'to': _s('送到哪儿：那一处的 place，或「家里」', required=True),
                       'text': _s('便条', required=True),
                       'mode': _s('wake 或 next_time，可省略', enum=['wake', 'next_time']),
                       'question': _s('在群里：回答的是哪个问题，照抄 q-…（家里会看到谁答的、原话在哪）'),
                       'for': _s(NOTE_FOR)},
    },
    'restart': {
        'description': ('重启，do 选一样：preview 你想先看看会打断什么；request 你决定重启（why 写原因；when 选 now、quiet'
                         '（默认：等手上没有在做的事和排着的消息，最多 30 分钟）或本地时刻 HH:MM）；drill 你想演练一次'
                         '（第一次启动故意失败，让兜底真跑一遍）；cancel 你想撤回还没执行的那次。退回旧版本时会马上叫你。'),
        'parameters': {'op': _s('做什么', required=True, enum=['preview', 'request', 'drill', 'cancel']),
                       'why': _s(limit=200, description='request/drill 要写：为什么重启，一句话'),
                       'when': _s('request/drill 可选：now、quiet 或当地时刻 HH:MM，默认 quiet')},
    },
    'peer_line': {
        'description': ('你和另一个智能体之间的线，do 选一样：open 你想把它打开；close 你决定把它关上（close_for 选 an_hour、'
                         'until_morning 到早上八点，或 until_reopened）。place 写哪条线。关着时那边来的话被跳过、不补发；'
                         '你的话照常发得出去。'),
        'parameters': {'line': _s('哪条线：它的 place', required=True),
                       'op': _s('开还是关', required=True, enum=['open', 'close']),
                       'close_for': _s('do=close 时关多久', enum=['an_hour', 'until_morning', 'until_reopened'])},
    },
    'group_focus': {
        'description': ('你在哪些群常驻，do 选一样：list 你想看看常驻和歇着的群，和它们今天说了多少句；active 你想让一个群常驻；'
                         'rest 你想让它歇着（歇着的群只有 @ 你、回你、你在等的回话和你留意的人会叫你，话照存照能查）。'
                         'place 写哪个群，不写就是这个群。你当管理员的群一直常驻。' + FOCUS_CONDENSE + FOCUS_MUTE),
        'parameters': {'op': _s('做什么', required=True, enum=['list', 'active', 'rest', 'condense', 'keep', 'mute', 'unmute']),
                       'place': _s('哪个群：它的名字（或 place），可省略（在群里就是这个群）'),
                       'hours': {'type': 'integer', 'description': 'mute：多少小时'}},
    },
    'ask': {
        'description': ('问人或报问题，do 选一样：ask 你想问一个问题，或报一个问题（to 写问谁，可同时问几处；patience 写等多久，'
                         '不写是一小时）；read 你想看一个问题的回答，或只写 to 看以前问那处怎样；close 你决定这个问题到此为止'
                         '（took 写得到了什么）。问了谁、谁答了、多久，都记着。问别的对话时，那边的你会带着 question 醒来；问这里时，由你自己在这一次里说出来。'
                         '拍板的事（权限、花钱、开哪条道）问主人。'),
        'parameters': {'op': _s('做哪一样（不写时：有 question 是 ask，有 took 是 close，否则 read）',
                                enum=['ask', 'read', 'close']),
                       'question': _s(limit=800, description='问什么，或报什么问题（ask）'),
                       'to': {'type': 'array', 'items': {'type': 'string'},
                              'description': '问谁：家里那几处的 place，或这里（ask；read 写一处）'},
                       'patience': _s('等多久，不写就是一小时（ask）', enum=['一会儿', '一小时', '半天', '一天', '回了为止']),
                       'id': _s('问题 id，照抄它旁边的（read、close）'),
                       'took': _s(limit=500, description='得到了什么、做了什么，这次问各处怎样（close）')},
    },
    'ideas': {
        'description': ('你的「改进想法」本' + IDEAS_CHOOSE + '你想记下一个改进自己的想法（idea 写想把什么变得怎样，why 写为什么想到），'
                         '写的是你自己（能力、技能、做事方式），用你自己的话；记下来，留到以后再定。'
                         + IDEAS_OP_WORDS['read'] + IDEAS_OP_WORDS['review']),
        'parameters': {'op': _s('做哪一样（不写时：写了 idea 就是 note，写了 id 或 decision 就是 review，写了 search 或 page 就是 read）',
                             enum=['note', 'read', 'review']),
                       'idea': _s(limit=IDEA_CHARS, description='想法：想把什么变得怎样（note 要）'),
                       'why': _s(limit=IDEA_CHARS, description='为什么想到这个，或者这样处理的理由（note、review 要）'),
                       'id': _s('想法的 _id，照抄它旁边的（review 要）'),
                       'decision': _s('处理结果（review 要）', enum=['adopt', 'defer', 'drop']),
                       'page': {'type': 'integer', 'description': '第几页，从 1 开始，可省略（read）'},
                       'search': _s('只看带这几个字的想法（40 字以内），可省略（read）')},
    },
    'find_member': {
        'description': ('在这个群里找一个人：name 写这个人名字里的几个字（群名片或昵称），最多找到 10 个，最近说过话的在前。'
                         '找到的人给的是标签，照抄就能 @。眼前的名单只列了一部分，别的人用这个找。'),
        'parameters': {'name': _s(limit=20, exact=True, description='名字里的几个字', required=True)},
    },
    'promote_memory': {
        'description': ('长久记住一件事：fact 写这件事，appraisal 写你的评价，signal 写它说明了什么，why 写你为什么想留下它'
                         '（会记进你自己的记录）。配额和来源会核对。'),
        'parameters': {'fact': _s('这件事', required=True), 'appraisal': _s('你的评价', required=True),
                       'signal': _s('它说明了什么', required=True),
                       'why': _s('你为什么想留下它', required=True),
                       'source_ids': {'type': 'array', 'items': {'type': 'string'}, 'required': True,
                                      'description': '来源：候选旁边标的 id'},
                       'visibility': _s('谁能读到', enum=['public', 'owner_private'])},
    },
}

# message_developer runs as ask to the developer's line (ADR-061): registered with its own parameters, never listed.
MESSAGE_DEVELOPER = {'name': 'message_developer', 'description': '已并入 ask（问开发代理的线）；旧名照常可用。',
                     'parameters': {'level': _s('wake 或 note', enum=['wake', 'note']), 'text': _s('要说的话')}}


# Looking at a picture is one tool shared by both brains (ADR-011 §5.3 as amended): the action brain's own
# read_image, with the same fences and storage; here it is bound to her turn's scene instead of a task.
from .vision import READ_IMAGE_TOOL as _READ_IMAGE
from .vision import VIDEO_MAX_MB as _VIDEO_MAX_MB
TOOLS[_READ_IMAGE['name']] = {**{k: v for k, v in _READ_IMAGE.items() if k != 'name'},
                              'description': READ_IMAGE_WORDS % _VIDEO_MAX_MB + READ_IMAGE_HOME}
# Reading a file someone sent is one tool for both halves too (ADR-102), bound to her turn's scene here.
from .received_files import RECEIVED_FILE_TOOL as _RECEIVED_FILE
TOOLS[_RECEIVED_FILE['name']] = {**{k: v for k, v in _RECEIVED_FILE.items() if k != 'name'},
                                  'description': RECEIVED_FILE_WORDS + RECEIVED_FILE_HOME}
# Her list of words that point at real people and places, shared with the action brain (private_words.py).
from .private_words import PRIVATE_WORDS_TOOL as _PRIVATE_WORDS
TOOLS[_PRIVATE_WORDS['name']] = {**{k: v for k, v in _PRIVATE_WORDS.items() if k != 'name'},
                                  'description': PRIVATE_WORDS_WORDS + PRIVATE_WORDS_HOME}
# ADR-060: what she is shown is each parameter's new name; handlers read the old ones (param_names.inbound).
from . import param_names as _names
from .records import scenes as scene_records
TOOLS = {name: {**spec, 'parameters': _names.shown(name, spec['parameters'])} for name, spec in TOOLS.items()}
TOOL_NAMES = tuple(TOOLS)


def _tiered(tools):
    """Her tools as she is shown them (tiered memory, ADR-062): write_document lets an item go and says what an item is or where it came from; recall says it lists a document's
    headings; promote_memory says what a fact is about. The texts are the smallest that say it."""
    import copy
    out = copy.deepcopy(tools)
    write = out['write_document']
    write['parameters']['do']['enum'] = [*write['parameters']['do']['enum'], 'let_go']
    write['parameters']['nature'] = _s('这一节是', enum=['事实', '记忆'])
    write['parameters']['from'] = _s('它从哪来；别人说的、主人定的要同时写 line，没写 line 就记成我自己的判断', enum=['主人定的', '查过的', '别人说的', '我自己的判断'])
    write['parameters']['line'] = _s(LINE_FOR_CLAIM)
    out['recall']['parameters']['sections']['items']['properties']['section'] = _s('节的 section')
    out['promote_memory']['parameters']['about'] = _s('关于', enum=['self', 'person', 'place', 'world'])
    return out


TIERED = _tiered(TOOLS)


def tools():
    """The tool specs her brain is shown (tiered memory's, ADR-062); `delegate` takes a tier when the owner
    configured the action brain's 高 (ADR-075)."""
    from . import action_tiers
    base = TIERED
    return {**base, 'delegate': tiered_delegate(base['delegate'])} if action_tiers.offered() else base


def tiered_delegate(spec):
    from . import action_tiers
    return {**spec, 'parameters': {**spec['parameters'], 'tier': action_tiers.TIER_FIELD,
                                   'why': _s('选高时写：为什么这件要高档', limit=action_tiers.WHY_CHARS)}}
# ADR-055: the action brain's follow-ups and her notebook are one tool each, chosen by op. What a conversation lists
# and a turn may use is kept by option ('task.message'); the model is shown the tools.
OPS = {'task': ('message', 'answer', 'stop', 'page', 'more', 'settle'), 'ideas': ('note', 'read', 'review'),
       'ask': ('ask', 'read', 'close')}
# The old names run for a while (her ruling: her habits, notes and skills use them): as their option, saying so.
RENAMED = {'reply': 'speak', 'message_action': 'task.message', 'answer_action': 'task.answer', 'stop_action': 'task.stop',
           'read_report': 'task.page', 'note_idea': 'ideas.note', 'read_ideas': 'ideas.read', 'review_idea': 'ideas.review',
}
RENAMED_NOTE = '%s 已并入 %s 的 %s 选项，下次直接用这个。'
# A field only one option takes says which option a call without op is (as plan's create, ADR-054).
OP_FIELDS = {'task': {'message': 'message', 'answer': 'answer', 'reason': 'stop', 'page': 'page', 'as': 'settle'},
             'ideas': {'idea': 'note', 'id': 'review', 'decision': 'review', 'search': 'read', 'page': 'read'},
             'ask': {'question': 'ask', 'patience': 'ask', 'took': 'close'}}
# The option a call without op and without any field above is (ask: reading).
OP_DEFAULT = {'ask': 'read'}


def developer_ask(store, args):
    """message_developer's arguments as ask's: a question to the developer's line, a wake as an hour's patience and a
    note as until it is answered (ADR-061)."""
    from . import places, questions
    scene_id, _ = questions.developer_place(store.config)
    return {'do': 'ask', 'question': args.get('text'), 'to': [places.place_id(scene_id) if scene_id else '开发代理'],
            'patience': '一小时' if args.get('level') == 'wake' else '回了为止'}


TAG_FIELDS = ('visibility', 'inject', 'tags', 'pin')


def infer_doc_op(args):
    """The do a write_document without one plainly is, by its fields (ADR-108 D4d): a heading and no section is a new
    section; a section and content is its rewrite; a section with only tag fields is a tag change. None otherwise."""
    if args.get('sid') is None:
        return 'append_section' if args.get('heading') else None
    if args.get('body') is not None:
        return 'replace_section'
    return 'set_tags' if any(args.get(field) is not None for field in TAG_FIELDS) and not args.get('heading') else None


def infer_op(name, args):
    """The option a call without op plainly is, by its fields; None when they say none or several."""
    if name == 'write_document':
        return infer_doc_op(args)
    ops = {OP_FIELDS[name][key] for key in args if key in OP_FIELDS[name]}
    return ops.pop() if len(ops) == 1 else None if ops else OP_DEFAULT.get(name)


# ADR-098 D3: the fields that go to the action brain; each passes `_toward_action` (scrub, then the root table) and is
# not contracted on the way in, so a raw root in one is refused, not quietly rewritten.
ACTION_BOUND = {'delegate': ('brief', 'title'), 'task.message': ('message',), 'task.answer': ('answer',),
                'ask.ask': ('question',)}
# What must stay as she wrote it: a credential's values and her private words are literal values the program keeps.
LITERAL_TOOLS = ('credential', 'private_words')


def written(name, args):
    """Her arguments with every local root contracted (ADR-098 D4), except a field bound for the action brain (D3)
    and her speech, whose replacements `tool_speak` counts (D5)."""
    from . import local_roots, questions
    if not isinstance(args, dict) or name in LITERAL_TOOLS:
        return args
    can = ability(name, args)
    if can == 'speak':
        return args
    bound = ACTION_BOUND.get(can, ())
    if can == 'ask.ask':
        wanted = args.get('to')
        wanted = [wanted] if isinstance(wanted, str) else wanted if isinstance(wanted, list) else []
        if not any(isinstance(w, str) and ' '.join(w.split()) == questions.ACTION for w in wanted):
            bound = ()
    return {key: value if key in bound else local_roots.contract(value) for key, value in args.items()}


def ability(tool, args=None):
    """What a call does: its tool, or for a tool with options the option ('task.message'). An old name is its option,
    so records of either kind read the same."""
    if tool in RENAMED:
        return RENAMED[tool]
    if tool in OPS:
        return '%s.%s' % (tool, (args or {}).get('op'))
    return tool


def rename_note(old):
    """What a call by an old name is told: merged into an option, or simply renamed."""
    can = RENAMED.get(old, 'ask.ask')
    return RENAMED_NOTE % ((old,) + tuple(can.split('.'))) if '.' in can else _names.NOTE % (old, can)


def named(can):
    """An option as she reads it: 'task 的 message'."""
    return ' 的 '.join(can.split('.', 1))


def renamed(name, args):
    """An old name's call as its tool and arguments: the option added, review_idea's idea (an id) as id."""
    if '.' not in RENAMED[name]:
        return RENAMED[name], dict(args)            # a plain rename: the same call under the new name
    tool, op = RENAMED[name].split('.')
    args = dict(args)
    if name == 'review_idea' and 'idea' in args and 'id' not in args:
        args['id'] = args.pop('idea')
    return tool, {**args, 'do': op}


def specs(names):
    """The worker-side tool specs the plugin registers (name, description, parameters)."""
    return [{'name': name, **tools()[name]} for name in names]


def all_specs():
    """Her tools, and each old name registered but never listed, so a call by it still reaches the worker."""
    def unlisted(old, can):
        tool = can.split('.')[0]
        return {'name': old, 'description': rename_note(old),
                'parameters': {key: {k: v for k, v in spec.items() if k != 'required'}
                               for key, spec in TOOLS[tool]['parameters'].items() if key != 'op'}}
    return specs(TOOL_NAMES) + [unlisted(old, can) for old, can in RENAMED.items()] + [MESSAGE_DEVELOPER]


def speak_kinds(store, scene):
    """The parts speak takes in this conversation: its kind's parts, a pointer part only where the channel's adapter
    declared it (ADR-079 §9.7: not declared is not carried, so it is not shown)."""
    from . import capabilities, outbound_media
    refused = scene.get('kind') == 'dm' and scene.get('channel_id') in REACT_OFF_IN_DMS
    return tuple(kind for kind in speak_parts(scene['_id'])
                 if (kind not in PART_NEEDS or capabilities.carries(store, scene, PART_NEEDS[kind]))
                 and not (kind == 'react' and refused)
                 and not (kind == 'file' and not outbound_media.group_scene(store.config, scene)))   # v0: groups only


def speak_spec(kinds, quotes, local=False):
    """speak as a conversation with these parts shows it, with `quote` only where her line can quote. All the parts
    with quoting is the shared definition, byte for byte. `local`: a local conversation (ADR-129 D4, D9): her own words
    first, the mechanics without QQ's last sentence, its two fields in her words, and no quote, wait, patience or
    force."""
    import copy
    spec = copy.deepcopy(tools()['speak'])
    if tuple(kinds) == REPLY_KINDS and quotes and not local:
        return spec
    spec['description'] = (LOCAL_SPEAK if local else '') + speak_words(kinds, local)
    if local:
        spec['parameters']['parts']['description'] = LOCAL_PARTS_FIELD
        spec['parameters']['parts']['items']['properties']['text']['description'] = LOCAL_TEXT_FIELD
        for field in NOT_LOCAL:
            spec['parameters'].pop(field, None)
    item = spec['parameters']['parts']['items']['properties']
    item['kind']['enum'] = list(kinds)
    keep = {'kind', *(field for kind in kinds for field in PART_FIELDS[kind])}
    for field in [field for field in item if field not in keep]:
        del item[field]
    if 'line' in item:
        item['line']['description'] = ''.join(text for kind, text in (('react', REACT_LINE_REACT),
                                                                      ('recall', REACT_LINE_RECALL)) if kind in kinds)
    if 'artifact_id' in item:
        item['artifact_id']['description'] = artifact_words(kinds)
    if not quotes:
        spec['parameters'].pop('quote', None)
    return spec


def declared_specs(specs):
    """Specs as DSH registers them and the model reads them: each tool's parameters declared (tool_schema.declared)."""
    return [{**spec, 'parameters': tool_schema.declared(spec['name'], spec['parameters'])} for spec in specs]


def session_specs(store, scene_id, person_id=None, intake=False):
    """Her tools as one conversation shows them: `speak` with the parts and the quote its channel's adapter declared
    (ADR-079 §9.7), and each option left out that no turn there can use (`placed_spec`, ADR-087 §4.3); the rest as
    all_specs. Given when the session starts, so a session's tools never change. `person_id`: who the conversation is
    with (the session's), which decides a private chat's class."""
    from . import capabilities
    scene = scene_records.get(store, scene_id) or {'_id': scene_id}
    cls = conversation_class(store, scene, person_id)
    listed = abilities(store, {'scene_id': scene_id, 'manifest': {'session_class': cls}})
    out = [placed_spec(spec, cls, scene.get('kind'), listed) for spec in all_specs()]
    if thinking_mode(store.config):
        out = [spec for spec in out if spec['name'] != 'think']           # ADR-099: no think
    out = [_session_words(store, spec, cls) for spec in out]
    if intake:
        out = [_intake_words(store, spec) for spec in out]
    kinds = speak_kinds(store, scene)
    if not kinds:
        return out
    shaped = {'name': 'speak', **speak_spec(kinds, capabilities.carries(store, scene, 'quote'), local=local(scene_id))}
    return [shaped if spec['name'] == 'speak' else spec for spec in out]


def standing(store, scene_id, person_id=None, persona=None):
    """The tools her conversation lists now (`toolbox`), the list each of its turns is given until a setting changes:
    what her session offers before a turn's own list reaches it. `person_id` and `persona`: the session's."""
    scene = scene_records.get(store, scene_id) or {'_id': scene_id}
    cls = conversation_class(store, scene, person_id)
    return toolbox(store, {'scene_id': scene_id, 'persona': persona, 'manifest': {'session_class': cls}})


def _session_words(store, spec, cls):
    """Fields whose choices are a table of this deployment: feel's words from her affect table, and where an outside
    note can go, by the names home's places have outside (ADR-135 D5, D6)."""
    if spec['name'] == 'feel':
        from .affect import AffectLedger, recording_guide
        from .render import model_and_policy
        persona = (store.config.get('chat') or {}).get('persona')
        if not persona:
            return spec
        guide = recording_guide(AffectLedger(store, persona, *model_and_policy(store, persona)).model)
        words = {'kind': guide['kinds'], 'intensity': guide['intensity'], 'arousal': guide['arousal']}
        def chosen(fields):
            return {k: ({**v, 'enum': words[k]} if k in words and words[k] else v) for k, v in fields.items()}
        params = chosen(spec['parameters'])
        if 'edit' in params:
            params['edit'] = {**params['edit'], 'properties': chosen(params['edit']['properties'])}
        return {**spec, 'parameters': params}
    if spec['name'] == 'note' and cls != visibility.OWNER_PRIVATE:
        from . import notes
        names = [notes.HOME_NAME] + notes.owner_chat_names(store.config)
        return {**spec, 'parameters': {**spec['parameters'], 'to': {**spec['parameters']['to'], 'description': '送到哪儿',
                                                                   'enum': names}}}
    return spec


# ADR-137 D1 (map G2): a block's fixed explanation, under the intake, is in the description of the tool that acts on
# it; the same for the whole conversation (N8: the tools sit in the cached prefix).
INTAKE_READ_IMAGE = ('这次随话来的图里列的那几张，已经作为图片跟那一次一起给你了，不用再 read_image；别的图照旧用 read_image'
                     '（ref 照抄图旁标的）。哪张没出现，就是没拉下来，用 read_image 再看一次也行。')
INTAKE_NOTE = '便条能送到的地方里列着它能送去哪儿；那边下一次会读到它，也可能照着说出来。'


def _intake_words(store, spec):
    """A tool as the intake gives it (ADR-137 D1): the explanation its block carried today, in its own description."""
    if spec['name'] == 'feel':
        from .affect import AffectLedger, recording_guide
        from .render import model_and_policy
        persona = (store.config.get('chat') or {}).get('persona')
        if not persona:
            return spec
        guide = recording_guide(AffectLedger(store, persona, *model_and_policy(store, persona)).model)
        rule = '记一笔时：%s%s。' % (guide['direction'], '；每一笔都要写 cost' if guide['cost_required'] else '')
        return {**spec, 'description': spec['description'] + rule}
    if spec['name'] == 'understand_person':
        from .context import UNDERSTANDING_NOTE
        return {**spec, 'description': spec['description'] + _intake.prose(UNDERSTANDING_NOTE)}
    if spec['name'] == 'read_image':
        return {**spec, 'description': spec['description'] + INTAKE_READ_IMAGE}
    if spec['name'] == 'note':
        return {**spec, 'description': spec['description'] + INTAKE_NOTE}
    return spec


def _intake_result(name, result):
    """A tool's result in the same places and names as her notices (ADR-137 D1, map §8): a memory that is a line by that
    line, a group by its name, a section by the name write_document takes it by; ids a tool takes back stay (G3)."""
    if not _intake.on() or not isinstance(result, dict):
        return result
    if name == 'recall' and isinstance(result.get('memories'), list):
        # Each memory as her notice's 你记得的、和这次有关的 shows it: the same keys in the same words.
        return {**result, 'memories': [_intake.worded('memories', {k: v for k, v in m.items()
                                                                    if k not in ('_id', 'source_event_ids')}
                                                       if isinstance(m, dict) and m.get('line_place') else m)
                                       for m in result['memories']]}
    if name == 'ideas.read' and isinstance(result.get('items'), list) and result['items']:
        # Her ideas as her notice's 你记下的想法 lists them (ideas_from_program's items).
        return {**result, 'items': _intake.worded('ideas_from_program', result['items'], 'items')}
    if name == 'group_focus' and isinstance(result.get('groups'), list):
        return {**result, 'groups': [{k: v for k, v in g.items() if k != 'place'} if isinstance(g, dict) and g.get('group')
                                     else g for g in result['groups']]}
    if name == 'write_document' and 'sid' in result:
        return {('section' if k == 'sid' else k): v for k, v in result.items()}
    return result


def conversation_class(store, scene, person_id=None):
    """The class of a conversation's turns: the local chat's is its person's, a private chat's the person it is with,
    a group's its own."""
    chat = store.config.get('chat') or {}
    if person_id is None:
        person_id = (chat.get('person_id') if scene['_id'] == chat.get('scene_id')
                     else next(iter(scene.get('members') or ()), None))
    return visibility.session_class(store.config, store, scene, person_id)


# ADR-087 §4.3: an option is left out of a conversation's specs only when no turn that conversation can host can use it.
# An errand turn runs on the destination's specs (ADR-066) and needs nothing more there: its notes go with the
# conversation's class (`_place`), its list is the conversation's, and write_document, which follows home's class on an
# errand (`_cls`), stays whole in every group because every group with turns hosts errands. A turn a note from outside
# opened (ADR-088) writes notes with the origin's class, which never has a choice of `deliver`, and may answer a
# group's question in a home group. So: `deliver` where the class has a choice, `question` in groups, `ideas` with the
# options the conversation lists. One spec per place and class.
IDEAS_WHY_NOTE = '为什么想到这个'


def placed_spec(spec, cls, scene_kind, listed):
    """One tool's spec as a conversation of this class and kind shows it, `listed` being what it lists (abilities):
    the sentences and fields of the abilities it lists, in the same words everywhere (ADR-135 D5 R5)."""
    from . import notes
    home = cls == visibility.OWNER_PRIVATE
    name = spec['name']
    if name == 'note':
        chooses = any(len(allowed) > 1 for _, allowed in notes.MODES.get(cls, {}).values())
        left = [field for field, kept in (('deliver', chooses), ('question', scene_kind == 'group'), ('for', not home))
                if not kept]
        gone = ([NOTE_DELIVER] if 'deliver' in left else []) + ([] if home else [NOTE_HOME_LENGTH, NOTE_WAKES_A_GROUP])
        if not left and not gone:
            return spec
        return {**spec, 'description': _without(spec['description'], *gone),
                'parameters': {k: v for k, v in spec['parameters'].items() if k not in left}}
    if name == 'delegate':
        # ADR-111 §2.5: whose work it is, by conversation: at home an outside place, in a public group a person in the
        # turn; elsewhere (someone else's DM) nothing to choose. One text for both (ADR-135 D5).
        if home or (cls == visibility.PUBLIC and scene_kind == 'group'):
            return {**spec, 'parameters': {**spec['parameters'], 'for': _s(DELEGATE_FOR)}}
        return spec
    if name == 'ideas':
        ops = [op for op in OPS['ideas'] if 'ideas.' + op in listed]
        if len(ops) == len(OPS['ideas']):
            return spec
        # Her notebook is listed everywhere for writing (EVERYWHERE); reading and deciding are home's.
        gone = [op for op in OPS['ideas'] if op not in ops]
        fields = {k: v for k, v in spec['parameters'].items()
                  if OP_FIELDS['ideas'].get(k) not in gone and not (k == 'do' and ops == ['note'])}
        if ops == ['note']:
            fields['why'] = {**fields['why'], 'description': IDEAS_WHY_NOTE}
        text = _without(spec['description'], *(IDEAS_OP_WORDS[op] for op in gone))
        return {**spec, 'description': text.replace(IDEAS_CHOOSE, '：note ') if ops == ['note'] else text,
                'parameters': fields}
    if name == 'write_document':
        parts = ((WRITE_GROUP_NOTES, scene_kind == 'group'), (WRITE_OWN_DOCS, home), (WRITE_GROUP_FROM_HOME, home))
        gone = [text for text, keep in parts if not keep]
        fields = spec['parameters'] if home else {k: v for k, v in spec['parameters'].items() if k != 'group'}
        return {**spec, 'description': _without(spec['description'], *gone), 'parameters': fields}
    if home:
        return spec
    if name == 'task':
        task = spec['parameters']['task']
        return {**spec, 'parameters': {**spec['parameters'],
                                       'task': {**task, 'description': _without(task['description'], TASK_ELSEWHERE)}}}
    if name == 'recall':
        person = spec['parameters']['person']
        return {**spec, 'description': _without(spec['description'], RECALL_ELSEWHERE, RECALL_REFUSALS),
                'parameters': {**{k: v for k, v in spec['parameters'].items() if k != 'refusals'},
                               'person': {**person, 'description': _without(person['description'], RECALL_LIST)}}}
    home_sentences = {'plan': (PLAN_LINE, PLAN_ELSEWHERE), 'group_focus': (FOCUS_MUTE,), 'read_image': (READ_IMAGE_HOME,),
                      'private_words': (PRIVATE_WORDS_HOME,)}
    if name == 'received_file':          # a group's list by its name is home's (ADR-120 §8 item 3)
        return {**spec, 'description': _without(spec['description'], RECEIVED_FILE_HOME),
                'parameters': {k: v for k, v in spec['parameters'].items() if k != 'place'}}
    if name in home_sentences:
        return {**spec, 'description': _without(spec['description'], *home_sentences[name])}
    return spec

def _without(text, *parts):
    """`text` without each of `parts`, which it must contain (a changed wording fails here, not silently)."""
    for part in parts:
        if part not in text:
            raise ValueError('SPEC_WORDING_CHANGED: %r' % part[:24])
        text = text.replace(part, '')
    return text


def aliases():
    """Old name -> the tool it runs as (the plugin lets one through where that tool is listed)."""
    return {**{old: can.split('.')[0] for old, can in RENAMED.items()}, MESSAGE_DEVELOPER['name']: 'ask'}


def turn_kind(ep):
    return ep.get('turn_kind') or ep.get('episode_kind') or 'external'


def exposed(store, ep):
    """What this turn may use, by option: the turn's own rules (its kind, context and grants, §2.6) within the
    conversation's list (abilities)."""
    listed = abilities(store, ep)
    off = switched_off(store, ep)
    return [name for name in dict.fromkeys(_turn_rules(store, ep)) if name in listed and name.split('.')[0] not in off
            and not (ep.get('errand') and name in STEERING)]


def _one_shot(ep):
    """An errand or a reflection turn: it runs in a session archived when the turn ends, so work it hands to the action
    brain belongs to home's own session (Coordinator.delegate)."""
    from . import self_review
    return bool(ep.get('errand')) or self_review.reflecting(ep.get('context'))


def writes_at_home(store, ep, first=None):
    """Whether a turn writes her own documents at home, as _turn_rules and exposed give write_document: a home turn,
    not the program's consult or time-up, not opened by a note from outside (`first`, the note that opened it), with
    write_document not switched off in its conversation. Where her choice of what to let go is shown (ADR-117 L3)."""
    from . import notes
    if turn_kind(ep) in (CONSULT, TASK_TIME):
        return False
    if (ep.get('manifest') or {}).get('session_class') != visibility.OWNER_PRIVATE or notes.outside_class(store, ep, first):
        return False
    return 'write_document' not in switched_off(store, ep)


def _turn_rules(store, ep):
    context = ep.get('context') or {}
    kind = turn_kind(ep)
    cls = (ep.get('manifest') or {}).get('session_class', visibility.PUBLIC)
    names = ['recall'] if thinking_mode(store.config) else ['think', 'recall']
    if kind == CONSULT:
        return names + ['task.answer']
    if kind == TASK_TIME:
        return names + ['task.more', 'task.message', 'task.stop']
    names.append(END_TURN)              # ADR-131: every turn but a consult or a time-up can end itself
    if her_pictures(store, ep):
        names.append('read_image')
    names.append('received_file')       # listed where files can be read; a ref nothing offers is answered as not found
    names.append('ideas.note')
    note_tool = ['note'] if context.get('note_places_from_program') else []
    from . import notes
    first = notes.opening(store, ep) if kind in ('note', 'visit') and ep.get('_id') else None
    # ADR-088 §4.2: a note from outside that opens a turn at home (a note turn, or a visit into a home group) gives the
    # turn the class of where it came from, never home's: what follows is decided by that class, with home's own
    # exceptions named below. Into another public group a visit keeps the group's tools (ADR-018 §5.4a).
    outside = notes.outside_class(store, ep, first)
    if outside:
        cls = outside
    names.append('private_words')       # a new name shows up anywhere: she lists it there
    # Her notebook is read and decided in her self-improvement turns, and when the owner asks in private.
    if kind == 'self_development' and (context.get('ideas_from_program') or {}).get('items'):
        names += ['ideas.read', 'ideas.review']          # the listing shows the first page; she reads on herself
    elif cls == visibility.OWNER_PRIVATE and kind not in ('presence', 'settlement', 'scheduled', 'note'):
        names += ['ideas.read', 'ideas.review']
    elif outside:
        names += ['ideas.read', 'ask.read']     # home's exceptions: her own notebook and questions, read
    elif cls == visibility.OWNER_PRIVATE and kind == 'note':
        # Her own note from another home line: she checks her notebook before adding to it; deciding stays in
        # self-improvement and when the owner asks.
        names.append('ideas.read')
    names.append('task.page')           # a long report reaches her as its first page: she turns the pages herself
    tasks = context.get('task_state_from_program') or []
    # Her hands here: this speaker's workspace grant (ADR-135 D4: not the block, which home turns alone carry).
    # Home's workspace and the tasks it runs are home's authority (ADR-088 §4.2).
    from .grants import workspace_grant
    if workspace_grant(store.config, ep['scene_id'], ep.get('person_id'), required=False) and not outside:
        names.append('delegate')
        if tasks:
            names += ['task.message', 'task.settle']
    # A queued or running task is open work in her context, so she can close it as well (ADR-011 §7.1).
    if tasks and not outside and task_records.many(store, [task['_id'] for task in tasks],
                                                   states=['READY', 'RUNNING']).first(fields=['_id']):
        names.append('task.stop')
    elif (cls == visibility.OWNER_PRIVATE and not outside and not ep.get('errand')
          and task_records.in_states(store, ['READY', 'RUNNING']).first(fields=['_id'])):
        names.append('task.stop')      # at home, a task of any of her conversations (ADR-135 landing 9)
    if context.get('stickers_from_program') or context.get('stickers_review_from_program')             or context.get('sticker_candidates_from_program'):
        names.append('sticker')
    scene_kind = (scene_records.get(store, ep['scene_id'], fields=['kind']) or {}).get('kind')
    if (cls == visibility.OWNER_PRIVATE or scene_kind == 'group') and not outside:
        names.append('write_document')
    if kind in ('external', 'task_feedback'):
        names.append('credential')            # her credential vault: filed in the local chat only (toolbox)
    if scene_kind in ('group', 'dm') or context.get('watching_from_program'):
        names.append('watch')
    if scene_kind == 'group' and context.get('members_from_program'):
        names.append('find_member')
    if scene_kind == 'group':
        # A home group a note from outside opened a visit in: its focus is home's to set.
        names += [] if outside else ['group_focus']
    if cls == visibility.OWNER_PRIVATE:
        # restart: the Host supervisor (ADR-034), in every home turn: a plan or a note of her own that wakes her
        # to restart is when she needs it most.
        names += ['set_policy', 'ask.ask', 'ask.read', 'ask.close', 'restart',
                  'group_focus']
    if scene_kind == 'group':
        # ADR-082: in a group she writes about anyone whose lines are in front of her, visits included; a plan due
        # there has no one's lines of its own. Home's people are not written from a note from outside.
        if kind in ('external', 'task_feedback', 'visit') and not outside:
            names.append('understand_person')
    elif kind not in ('presence', 'settlement', 'self_development', 'visit', 'note') and (
            context.get('understanding_update_from_program') or {}).get('available'):
        names.append('understand_person')
    if context.get('how_to_record_from_program'):           # the ledger is on (the mood itself may be quiet, ADR-086)
        names.append('feel')
    names.append('plan')
    from . import notices
    if not outside and (((context.get('your_place_from_program') or {}).get('admin')) or (
            ep.get('scene_id') == (store.config.get('chat') or {}).get('scene_id') and notices.pending(store))):
        names.append('group_action')        # a group where she is an admin; at home, while a request waits on her
    if kind == 'settlement':
        names.append('promote_memory')
    if (context.get('lines_from_program') or {}).get('items') and not outside:
        names.append('peer_line')
    # ADR-017: in the owner's own conversations (toolbox), whoever is talking to her may send her on an errand; from
    # outside, only a note carrying the owner's own line (ADR-066, ADR-088 §4.5).
    if (cls == visibility.OWNER_PRIVATE or (first or {}).get('owner_line')) and kind in ERRAND_FROM \
            and context.get('errand_places_from_program'):
        names.append('errand')
    # ADR-012 §4.2: from a heartbeat at home, or a plan of hers due there, she may go and see one of her groups.
    if kind in VISIT_FROM and cls == visibility.OWNER_PRIVATE and (context.get('places_from_program') or {}).get('items'):
        names.append('visit')
    # ADR-018: a note to another of her conversations, wherever there is somewhere it may go from this turn.
    names += note_tool
    # ADR-064 phase 2, ADR-129 D8: in every conversation she speaks only through speak, whose parts carry the quote,
    # the wait and pictures where they are carried.
    return names + ['speak']


# Her tools by where the conversation is (visibility.place) and what its channel carries. Every turn of a conversation
# lists the same ones; `exposed` picks which of them the turn may use.
EVERYWHERE = ('think', 'recall', 'ideas.note', 'plan', 'private_words', 'understand_person', END_TURN)
WITH_ACTION = ('delegate', 'task.message', 'task.stop', 'task.page', 'task.answer', 'task.more', 'task.settle')
# Her home lines: the owner's own conversations and the trusted lines (his agents, her other self). Things about
# herself go wherever she is at home; sending her on someone's errand is for the owner's conversations only.
AT_HOME = ('write_document', 'note', 'set_policy', 'ideas.read', 'ideas.review',
           'ask.ask', 'ask.read', 'ask.close', 'restart', 'group_focus')
IN_GROUPS = ('write_document', 'note', 'find_member', 'group_focus')
# Her heartbeats, her nights and her vault are in the local chat.
LOCAL_CHAT = ('visit', 'promote_memory', 'credential')


def toolbox(store, ep):
    """The tools her conversation lists, the same in each of its turns until a setting changes (what the model is
    shown): its abilities without the tools her switches turn off here."""
    off = switched_off(store, ep)
    return [name for name in dict.fromkeys(name.split('.')[0] for name in abilities(store, ep)) if name not in off]


def switched_off(store, ep):
    """The tools her own switches turn off in this conversation now. They leave its list (ADR-135 D2); the list
    changes when a switch is set or ends, never from turn to turn."""
    from . import switches
    return set(switches.tools_off(store, ep['scene_id'])) - set(switches.KEEP)


def abilities(store, ep):
    """What her conversation lists, by option, the same in each of its turns: decided by its place, its channel and
    the configuration, never by the turn's kind or context."""
    from . import channel_kinds, group_admin, lines, stickers
    from .affect import AffectLedger
    from .grants import conversation_workspace
    from .people import People
    from .render import model_and_policy
    from .vision import vision_capability
    config = store.config
    scene = scene_records.get(store, ep['scene_id']) or {'_id': ep['scene_id']}
    # Its place (visibility.place) from the class the program gave the conversation: one class per conversation.
    cls = (ep.get('manifest') or {}).get('session_class', visibility.PUBLIC)
    where = visibility.place_of(config, scene, cls)
    web_chat = ep['scene_id'] == (config.get('chat') or {}).get('scene_id')
    platform = bool(scene.get('channel_id')) and where != 'peer'        # a group or a private chat on a platform
    names = [name for name in EVERYWHERE if name != 'think' or not thinking_mode(config)]
    persona = ep.get('persona')
    if persona and AffectLedger(store, persona, *model_and_policy(store, persona)).enabled:
        names.append('feel')
    if conversation_workspace(config, ep['scene_id']):
        names += WITH_ACTION
    if where in ('home', 'peer'):
        names += AT_HOME
        if lines.peer_lines(store):
            names.append('peer_line')
    else:
        names += IN_GROUPS if where == 'group' else ('note',)
    if where == 'group' and persona and (group_admin.place(People(store, persona), scene) or {}).get('admin'):
        names.append('group_action')
    if platform:
        names.append('watch')
    # Where the channel carries pictures, and in every home conversation: at home a ref from any of her
    # conversations is readable (owner 2026-10-11), though the line itself carries none (an agent line).
    sees = vision_capability(config, 'character')['supported']
    if sees and (channel_kinds.sends_images(ep['scene_id']) or cls == visibility.OWNER_PRIVATE):
        names.append('read_image')
    if channel_kinds.file_hosts(ep['scene_id']) or cls == visibility.OWNER_PRIVATE:
        names.append('received_file')           # files people send (ADR-102); at home, from any of her conversations
    if stickers.sends(scene) or web_chat:
        names.append('sticker')                 # in the local chat, to tidy her shelf
    if where == 'home':
        names.append('errand')
    if web_chat and where == 'home':
        names += LOCAL_CHAT
        if channel_kinds.answers_requests(config):
            names.append('group_action')        # answering the friend and group requests listed at home
    names.append('speak')                   # ADR-064 phase 2, ADR-129 D8: in every conversation only speak speaks
    order = {name: index for index, name in enumerate(TOOL_NAMES)}
    return sorted(set(names), key=lambda name: (order[name.split('.')[0]],
                                                OPS.get(name.split('.')[0], ('',)).index(name.split('.', 1)[-1])
                                                if '.' in name else 0))


# When a tool her conversation lists can be used, for the turns that may not use it: the whole rule, so one refusal
# teaches it (her ask, 2026-10-11).
NOT_NOW = {
    'task.answer': 'task 的 answer 只在做着的事冒出问题来问你的那一次用，现在没有在等答案的问题；要给做着的事补话，用 task 的 message。',
    'read_image': '这个对话最近没有能看的图：图要在这个对话 7 天内的消息里，或者是列出来的你自己的图；在家里，你其他对话里 7 天内的图也能看。',
    'private_words': '这一次不记名单。',
    'ideas.read': ('想法本在自我改进的时候读和定，家里有人跟你说话问起、或者便条叫醒你时也能读；心跳、计划到点、夜间沉淀的时候不翻，'
                   '先记着，等自我改进那一次。'),
    'ideas.review': ('想法本在自我改进的时候定，或者家里有人跟你说话问起时；别的时候只记不定，先记着，等自我改进那一次。'),
    'delegate': '这一次说话的人在这里没有让你动手的授权，这件事交不了。',
    'task.message': '这个对话现在没有做着的事；要做新的事用 delegate。',
    'task.stop': '现在没有在做或暂停着的任务可停。',
    'sticker': ('这次没有表情包可用：这次没有架子和候选（夜间沉淀只在要整理架子的那晚整理）；'
                '在能发表情包的对话里，或者家里别的时候再用。'),
    'credential': '保险箱只在家里有人跟你说话、或者任务交回来的那一次用；心跳、计划到点、自我改进这些时候不收不删。',
    'find_member': '这次没有这个群的成员名单可查；照对话里的标签认人。',
    'understand_person': ('这次没有人跟你说话（心跳、夜间沉淀、自我改进、便条叫醒这几种时候，群里还有计划到点），'
                          '没有要写理解的人；等对方下次开口，或者去那个群串门时再写。'),
    'feel': '这次没有情感账可记。',
    'group_action': '群里：你在这个群现在不是管理员，或者管理动作关着；家里：现在没有等你回的请求。',
    'promote_memory': '提升长期记忆只在夜间沉淀那一次做（候选和配额那时才列出来）；现在先记着，晚上再提。',
    'peer_line': '这次没有能开关的线。',
    'errand': ('差事在家里接：有人跟你说话让你去办、你自己的计划到点、或者你在家里写的便条叫醒你的那一次，'
               '去处列在能去办差的地方里；自己想去别处串门，用 visit。'),
    'visit': 'visit 只在家里的心跳或计划到点的时候用：想出门，等下一拍心跳，或者用 plan 定个时间，到点再去。',
    'note': '这次没有能送便条的地方：没有别的对话可去。',
}
ERRAND_NOTE = ('外面写来的便条叫起来的时候，只有便条带着主人本人的原话（程序核对过主人的账号）才能接差事；这张没有。'
               '要去办，就在这里说出来，主人在这里看得到。')
CONSULT_ONLY = '做着的事冒出一个问题：这一次只用 task 的 answer 回答（think、recall 也能用），别的事等下一次。'
CONSULT_ONLY_THINKING = '做着的事冒出一个问题：这一次只用 task 的 answer 回答（recall 也能用），别的事等下一次。'
TIME_UP_ONLY = '程序在问你一件到了时间上限的事：这一次只用 task 的 more、message、stop 定它（think、recall 也能用），别的事等下一次。'
TIME_UP_ONLY_THINKING = '程序在问你一件到了时间上限的事：这一次只用 task 的 more、message、stop 定它（recall 也能用），别的事等下一次。'
# ADR-088 §4.2: what needs home's authority, which a turn a note from outside opened at home does not have.
HOME_AUTHORITY = frozenset(('delegate', 'task.message', 'task.stop', 'errand', 'visit', 'credential', 'write_document',
                            'set_policy', 'restart', 'group_focus', 'ask.ask', 'ask.close',
                            'ideas.review', 'peer_line', 'group_action'))


# ADR-108 D4c: what does the job when the tool or option she reached for is not in this turn: one table, each entry an ability
# with what it does, intersected with this turn's tools. A test holds that every entry names an ability that exists.
INSTEAD = {
    'task.answer': (('task.message', '给做着的事补话、改目标'),),
    'task.message': (('delegate', '动手做一件新的事'),),
    'errand': (('visit', '自己出门去那个群看看'),),
    'visit': (('plan', '把这件事留到将来再想'),),
}
INSTEAD_WORDS = '这一次能做这件事的是：%s。'


def instead_words(ep, name):
    """The sentence naming what does the job here, or '' when nothing in this turn does."""
    here = ep.get('turn_tools') or ()
    found = ['%s（%s）' % (named(ability), what) for ability, what in INSTEAD.get(name, ()) if ability in here]
    return INSTEAD_WORDS % '；'.join(found) if found else ''


def not_now(store, ep, name):
    """Why her conversation's tool or option `name` is not in this turn, when it can be used, and what does the job here."""
    return _why_not_now(store, ep, name) + instead_words(ep, name)


def _why_not_now(store, ep, name):
    kind = turn_kind(ep)
    if kind == CONSULT:
        return CONSULT_ONLY_THINKING if thinking_mode(store.config) else CONSULT_ONLY
    if kind == TASK_TIME:
        return TIME_UP_ONLY_THINKING if thinking_mode(store.config) else TIME_UP_ONLY
    if ep.get('errand') and name in STEERING:
        from .errands import NO_STEER
        return NO_STEER
    if kind == 'note' and name == 'errand':
        return ERRAND_NOTE
    if name == 'note':
        # The tool is left out only where a reply opened the turn or nowhere else is reached (notes.allowed); the daily
        # counts refuse a note when it is written, they never take the tool away.
        from . import notes
        if not notes.can_send(notes.opening(store, ep)):
            return notes.REPLY_ENDS
    return NOT_NOW.get(name, '这一次用不了 %s。' % named(name))


STICKER_LOOKED_NOTE = ('这是个表情包。想以后再见到它不用再看：用 sticker 的 remember 记个名字和一句它在说什么'
                       '（ref 照抄）；想收着自己发就 keep。都不想就不用管。')


def _audited_args(name, args):
    """A call's arguments as the audit keeps them: a credential's values never reach a record (names and notes do)."""
    if name != 'credential' or not isinstance(args, dict) or not isinstance(args.get('env'), dict):
        return args
    from .credentials import HIDDEN
    return {**args, 'env': {key: HIDDEN for key in args['env']}}


def offered_pictures(ep):
    """The artifact ids her turn may send (image_artifacts_from_program): she may also look at them."""
    from .stickers import candidate_ids
    items = ((ep.get('context') or {}).get('image_artifacts_from_program') or {}).get('items') or ()
    return tuple(item['artifact_id'] for item in items if isinstance(item, dict) and item.get('artifact_id'))         + candidate_ids(ep.get('context'), ep.get('pool_listed'))  # sticker candidates: she looks before she keeps


def her_pictures(store, ep):
    """Whether she can look at a picture this turn: her own route takes images and the conversation's recent
    pictures (the same window read_image reads) include one that can be pulled."""
    from .vision import scene_attachments, vision_capability
    if not vision_capability(store.config, 'character')['supported']:
        return False
    from . import access, own_files
    if own_files.reach(store.config, access.origin_of_turn(store, ep)) == 'all':
        return True                       # a ref from any of her conversations is readable (access all_files)
    if offered_pictures(ep) or ((ep.get('context') or {}).get('your_pictures_from_program') or {}).get('items'):
        return True                       # she can look before she sends, and at her own pictures at home
    from . import stickers
    if (ep.get('context') or {}).get('stickers_from_program') and stickers.pool_size(store, limit=1):
        return True                       # what sticker op=pool lists, she looks at before she keeps
    try:
        listing = scene_attachments(store, ep, store.config)
    except Denied:
        return False
    return any(item.get('pullable') for item in listing['attachments'])


# Pictures that come with a group turn by themselves (owner 2026-10-08, on her ask): she should not have to decide
# whether a picture is worth a look before she has seen it. The line that started the turn brings its pictures; up
# to TURN_PICTURES are filled from photos (not stickers: she knows those by fingerprint) in the few lines before it.
TURN_PICTURES = 2
TURN_PICTURE_LINES = 6
PICTURES_NOTE = ('这些图已经作为图片跟这一次一起给你了，不用再 read_image；别的图照旧用 read_image（ref 照抄图旁标的）。'
                 '哪张没出现，就是没拉下来，用 read_image 再看一次也行。')


def turn_pictures(store, ep):
    """([(ref, payload, head)] to bring with her group turn, pictures_from_program or None). `head` is the first line
    her conversation shows for the line the picture came from (People.label_line). A picture that cannot be pulled is
    left out (read_image still reaches it)."""
    from .blobs import BlobStore
    from .people import People
    from .vision import attachments_of, read_image_for_task, vision_capability
    scene = scene_records.get(store, ep['scene_id'])
    if (scene or {}).get('kind') != 'group' or not vision_capability(store.config, 'character')['supported']:
        return [], None
    source = message_records.get(store, 'in-' + ep['_id'], scene=ep['scene_id'])
    if not source:
        return [], None
    # Each picture with its line and its place on that line (the k-th picture of the line).
    chosen = [(entry, '触发这一次的那条', source, k)
              for k, entry in enumerate(attachments_of(source, config=store.config), 1)][:TURN_PICTURES]
    if len(chosen) < TURN_PICTURES:
        earlier = message_records.inbound(store, ep['scene_id'], ep['policy_epoch'],
                                          before=source.get('scene_seq', 0),
                                          from_seq=source.get('scene_seq', 0) - TURN_PICTURE_LINES,
                                          media=True).rows(newest_first=True)
        for row in earlier:
            for k, entry in enumerate(attachments_of(row, config=store.config), 1):
                if len(chosen) < TURN_PICTURES and not entry.get('sticker'):
                    chosen.append((entry, '前面第 %d 条' % (source.get('scene_seq', 0) - row.get('scene_seq', 0)), row, k))
    from . import intake
    pulled, shown, heads, people, drawn = [], [], {}, People(store), intake.on()
    where = {k: ep[k] for k in ('scene_id', 'scope_key', 'policy_epoch')}
    for entry, line, row, k in chosen:
        seq = row.get('scene_seq')
        if drawn and isinstance(seq, int) and not isinstance(seq, bool):
            # The intake (ADR-137 D1, map G3): the line by its 〔n〕, the picture by its place on it.
            line, place = '〔%d〕' % seq, {'place': '〔%d〕的第 %d 张图' % (seq, k)}
        else:
            place = {}
        try:
            payload = read_image_for_task(store, BlobStore(store), where, store.config, {'ref': entry['ref']},
                                          route='character')
        except Exception:                                   # noqa: BLE001 an expired link: read_image says why
            continue
        if isinstance(payload, dict) and isinstance(payload.get('image'), dict):
            if row['_id'] not in heads:
                heads[row['_id']] = people.label_line(scene, row)
            pulled.append((entry['ref'], payload, heads[row['_id']]))
            shown.append({'ref': entry['ref'], 'line': line, **place, **({'sticker': '表情包'} if entry.get('sticker') else {}),
                          **({'animated': payload['animated']} if payload.get('animated') else {})})
    if not shown:
        return [], None
    return pulled, {'items': shown, 'note': PICTURES_NOTE}


# Words for the refusals she is most likely to meet: the gist. The detail after the code carries the values and the
# fix; a code not listed here is passed on as it is (its own message says both).
WORDS = {
    'DOC_WRITE_REQUIRES_OWNER_PRIVATE': '这份文档只能在家里（家里·私聊、主人私聊这类可信的对话）改。',
    'GROUP_NOTES_ONLY_IN_ITS_GROUP': ('群笔记是那个群自己的，在那个群的时候读，所以在那个群里用 doc=group_notes 写；家里没有「这个群」。'
                                      '此刻要记，先用 ideas 的 note 记下，回那个群再写。'
                                      '只能 append_section、replace_section 或 set_tags。'),
    'NOTE_OVER_LIMIT': '这份笔记已经超出每次上限很多了，先整理（改短、合并，或用 set_tags 把不常用的节收起来）再加新的。',
    'DOC_SECTION_NOT_FOUND': '没有这一节。',
    'DOC_BODY_REQUIRED': '这个操作要在 content 里写正文。',
    'DOC_HEADING_REQUIRED': '新的一节要有标题。',
    'DOC_REASON_REQUIRED': '要写 why：为什么改，2000 字以内。',
    'DOC_OP_NOT_ALLOWED': '这份文档不能这样改。',
    'DOC_OP_UNKNOWN': '没有这种文档操作。',
    'DOC_TAGS_INVALID': 'visibility 或 when_shown 的值不对。',
    'DOC_REVISION_TOO_LARGE': '这份文档写完太大了。',
    'DOC_NOT_FOUND': '没有这份文档；新文档只能用 append_section 开始。',
    'DOC_SEED_NOT_FOUND': '人格包里没有这份种子。',
    'BASE_REVISION_STALE': '要改的东西刚被别处改过。',
    'VOID_REQUIRES_WHY': 'void 要写 why：为什么这一笔的前提不成立。',
    'SOURCE_IDENTITY_REQUIRED': '这一笔要写 source_identity（它来自哪条记录）。',
    'POLICY_SET_REQUIRES_OWNER_PRIVATE': '参数只能在家里（家里·私聊、主人私聊这类可信的对话）改。',
    'PROMOTE_ONLY_IN_SETTLEMENT': '提升长期记忆只在夜间沉淀时做。',
    'PROMOTION_QUOTA': '今天提升长期记忆的配额用完了。',
    'PROMOTION_SOURCES_INSUFFICIENT': '来源不够：要来自足够多的不同时候和日期。',
    'ATTACH_TARGET_NOT_ALLOWED': '这里不能带图：私聊和你在的群能带。',
    'ATTACH_ARTIFACT_NOT_IN_CONTEXT': '只能用你能发的图里列出的 artifact_id。',
    'ATTACHMENT_ARTIFACT_UNAVAILABLE': '这张图还没做好或已经不在了；换你能发的图里别的，或这次不带图。',
    'ATTACHMENT_SCOPE_DENIED': '这张图不是这个对话能用的；换一张，或这次不带图。',
    'ATTACHMENT_NOT_AN_IMAGE': '这不是一张能发的图片；换一张，或这次不带图。',
    'ATTACHMENT_OVER_LIMIT': '这张图超过 8 MiB，发不了；换一张，或这次不带图。',
    'ATTACHMENT_HASH_MISMATCH': '这张图的存档对不上（不是你的错），发不了；换一张，或这次不带图。',
    'GROUP_ACTION_NOT_A_GROUP': '这里不是群。',
    'GROUP_ACTION_DISABLED': '这个群关掉了管理动作。',
    'GROUP_ACTION_NOT_AN_ADMIN': '你在这个群不是管理员。',
    'VISIT_PLACE_UNKNOWN': '这个地方去不了。',
    'VISIT_NOT_NOW': '现在去不了那里。',
    'VISIT_OFF': '出门现在没开。',
    'STICKER_SHELF_FULL': '表情包架子满了：先用 drop 放下一个不想要的，再收。',
    'STICKER_NAME_TAKEN': '架子上已经有这个名字了：换一个名字。',
    'STICKER_NAME_INVALID': '名字不合适。',
    'STICKER_WHEN_INVALID': 'when 要写一句什么时候用它（或它在说什么）。',
    'STICKER_NOT_YOURS': '只有你自己画的图能直接放上架子；别人的要用群里表情包下面的 ref 收。',
    'STICKER_REF_NOT_HERE': '这个对话最近的消息里没有这个 ref：照抄表情包下面标的 ref；太早的收不到了。',
    'STICKER_IS_A_PHOTO': '这是一张照片，不是表情包：照片不能收。',
    'STICKER_NOT_REACHABLE': '这个表情包拉不到了（链接可能过期了），收不了。',
    'STICKER_ALREADY_KEPT': '这个表情包你已经收过了。',
    'STICKER_CANDIDATE_NOT_LOOKED': '先用 read_image 看过这个候选（ref 照抄 candidate），再收或记。',
    'STICKER_NOT_LOOKED': '先用 read_image 看过这个表情包，再记它是什么。',
    'CREDENTIAL_NAME_INVALID': 'name 是 2–32 个小写字母、数字或连字符，字母开头。',
    'CREDENTIAL_NOTE_INVALID': 'note 写一句它是干什么的（80 字以内），不写值。',
    'CREDENTIAL_ENV_INVALID': 'env 是 1–6 个「大写环境变量名 → 值」，名字不能是系统要用的（PATH 之类）。',
    'CREDENTIAL_NOT_FOUND': '保险箱里没有这个名字。',
    'CREDENTIALS_UNAVAILABLE': '这会儿保险箱用不了，现在收不了；值不要写进别处。',
    'WATCH_HOURS_INVALID': 'hours 是 1 到 72 之间的整数。',
    'WATCH_MODE_INVALID': 'how_often 是 once 或 burst。',
    'WATCH_PERSON_NOT_HERE': '这个对话里找不到这个人：照抄这个人的标签或 #编号。',
    'WATCH_PERSON_UNCLEAR': '这个名字对得上不止一个人：用标签里的 #编号。',
    'WATCH_LIST_FULL': 'watch 名单满了：先 off 一个（id 照抄你的 watch 名单里的）。',
    'WATCH_NOT_FOUND': '名单上没有这个 id：照抄你的 watch 名单里的 id。',
    'STICKER_NO_FINGERPRINT': '这个表情包平台没给能认出它的标记，记不住；想留着就 keep。',
    'STICKER_CANDIDATE_GONE': '这个候选已经不在池子里了（挤掉了或收过了）。',
    'STICKER_NOT_ON_SHELF': '架子上没有这个名字：照抄架子上的名字。',
    'STICKER_NOTHING_TO_CHANGE': 'rename 要写 new_name 或 when。',
    'ERRAND_PLACE_UNKNOWN': '这个地方去不了。',
    'ERRAND_LIMIT': '替人跑腿的次数用完了。',
    'ERRAND_ONLY_AT_HOME': '只有在家里（家里·私聊、主人私聊这类可信的对话）才能接差事。',
    'ERRAND_ONLY_WHEN_ASKED': '差事只在家里有人跟你说话、让你去办的那一次接；自己想去，用 visit。',
    'FEEDBACK_TASK_STALE': '这一步做不了。',
    'WORKSPACE_NOT_AUTHORIZED': '这个对话里不能动手做事。',
    'SCENE_MEMBERSHIP_DENIED': '这一步做不了。',
    'STALE_REVISION': '没写进去。',
    'UNDERSTANDING_UPDATE_NOT_AVAILABLE': '这次不能更新对这个人的理解；重试也一样。',
    'IMAGE_ATTACHMENT_NOT_IN_SCENE': '这个 ref 对不上。',
    'IMAGE_NOT_PULLABLE': '这张图看不了。',
    'IMAGE_SOURCE_UNAVAILABLE': '这张图的来源已经没有了。',
    'IMAGE_FETCH_FAILED': '这张图没拉下来。',
    'IMAGE_LINK_EXPIRED': '这张图的链接换了新签名也拉不到了。',
    'IMAGE_GONE': '这张图在平台上已经不在了。',
    'IMAGE_SIGNATURE_UNAVAILABLE': '这张图的链接过期了，眼下换不了新签名；过几分钟再试。',
    'IMAGE_TOO_LARGE': '这张图太大，看不了。',
    'IMAGE_TYPE_UNSUPPORTED': '这不是能看的图片格式。',
    'VISION_ROUTE_UNSUPPORTED': '你现在的模型看不了图；要看就用 delegate 动手看，把 ref 一起交代。',
}


_CODE = __import__('re').compile(r'[A-Z][A-Z0-9_]+')


def _code_head(text):
    """The code a message starts with (`CODE` or `CODE: detail`), or None: words before a colon are no code."""
    head = text.split(':', 1)[0].strip()
    return head if _CODE.fullmatch(head) else None


def code_of(exc):
    """The machine code of a refusal, kept in the record (ADR-060), never in her words; an exception that names none is
    recorded by its class."""
    return getattr(exc, 'code', None) or _code_head(str(exc)) or type(exc).__name__


def words(exc):
    """A refusal in words for her (ADR-060): what is wrong and what to do. The code stays in the record (the audit
    keeps the exception); a detail in words is kept, a machine detail (a platform's raw reply, an id) is not. Only a
    message that starts with its code is split there; any other colon is part of the words, and a message that starts
    with no code is all detail."""
    text = str(exc)
    code = code_of(exc)
    head = _code_head(text)
    detail = getattr(exc, 'detail', '') or (text.split(':', 1)[1].strip() if head and ':' in text
                                            else '' if head else text)
    said = WORDS.get(code, '')
    plain = detail if _HAN.search(detail or '') else ''
    return (said + plain) if (said or plain) else '这次没办成（%s）。' % code


_HAN = __import__('re').compile(r'[一-鿿]')        # a detail written in words for her


# ADR-086 E2: someone called her. Her wording (her review, 2026-10-21): what she can choose, never what to do.
CALLED_NOTE = '有人叫了你。回不回、什么时候回、回多少，由你定；先放着也可以，只是对方不会知道。'
CALLED_REASONS = ('mentioned_account', 'reply_to_character', 'name_called', 'catchup_mention')


def called(ep):
    """Whether this turn is someone calling her: an addressed group line, or a person's line in a one-to-one
    conversation (home, a private chat, a line); never a heartbeat, a visit, a note or a task's hand-back."""
    event = ep.get('attend_event') or (ep.get('context') or {}).get('event') or {}
    kind = ep.get('episode_kind', 'external')
    if kind != 'external':
        return False
    group = (event.get('group_context') or {}) if isinstance(event, dict) else {}
    if group.get('wake_reason'):
        return group['wake_reason'] in CALLED_REASONS
    return bool(ep.get('person_id'))
# Her pokes and reactions in her history: the program's words, marked as what she did (ADR-064 phase 2, her words).
ACTION_MARK = '（你做的动作，不是你说的话）'
# ADR-079: a line's number in her conversation (〔318〕) is for choosing what to point at, never for her words.
LINE_NUMBER = re.compile(r'〔\s*\d+\s*〕')
NUMBER_NOT_WORDS = '编号是挑引用用的，不写进你说的话里。'
# Channels whose platform refused a reaction in a private chat: not tried there again until the Host restarts (her
# call: the platform may take them one day); a session that starts meanwhile is not shown react in a private chat.
REACT_OFF_IN_DMS = set()
REACT_DM_OFF = '私聊里点不了表情（平台不收），到下次重启前私聊里不用 react'


# A part of hers that is known not to have left (her ask, 2026-10-20): its lines are not the turn's. UNKNOWN may
# have left, so it counts.
NEVER_LEFT = ('FAILED', 'CANCELLED_AFTER_FAILURE', CANCELLED_BY_HER)


def spoken(store, ep):
    """(lines, texts) of this turn's text parts that left or may still leave, read from its outbox each time: a failure
    the platform reports after the call gives its lines back too."""
    rows = message_records.turn_parts(store, ep['_id'], reply_parts=True, not_states=NEVER_LEFT, by=None).rows(
        fields=['text', 'sticker', 'attachment', 'action', 'file'])
    words = [row.get('text') or '' for row in rows if not ({'sticker', 'attachment', 'action', 'file'} & set(row))]
    return sum(chat_lines(text) for text in words), [' '.join(text.split()) for text in words]


def operation_episode(operation):
    """The episode a stage's operation names (Coordinator._operation: `<episode>:TURN…`)."""
    return str(operation or '').split(':', 1)[0]


def _call_rows(store, scene_id, operation, call_id):
    """(index, row) of each row one speak call queued, as the call's own record names them (ADR-129 D5(b)), in its
    order; [] for a call that is not a speak call of that episode in that conversation, or names none (a call made
    before the link existed)."""
    ep_id = operation_episode(operation)
    ep = episode_records.get(store, ep_id, fields=['scene_id', 'tool_calls']) if ep_id else None
    if not ep or ep.get('scene_id') != scene_id or not isinstance(call_id, str):
        return []
    call = (ep.get('tool_calls') or {}).get(call_id)
    if not isinstance(call, dict) or call.get('tool') != 'speak' or 'result' not in call:
        return []
    out = []
    for index, key in enumerate(call.get('parts') or ()):
        row = message_records.get(store, key) if isinstance(key, str) else None
        if row and row.get('episode_id') == ep_id and row.get('reply_part') and row.get('direction') == 'outbound':
            out.append((index, row))
    return out


def sent_parts(store, scene_id, operation, call_id):
    """What one speak call sent, for the page (ADR-129 D5(b)): each part that left, in order, with its kind, its text as
    it left, a sticker's name and whether it carries a picture (and that picture's sha256); None when nothing links the
    call to its rows."""
    from . import outbound_media
    rows = _call_rows(store, scene_id, operation, call_id)
    if not rows:
        return None
    parts = []
    for index, row in rows:
        if row.get('delivery_state') in NEVER_LEFT:
            continue
        sticker = row.get('sticker') if isinstance(row.get('sticker'), dict) else None
        kind = ('sticker' if sticker else 'picture' if row.get('attachment') else 'file' if row.get('file')
                else (row.get('action') or {}).get('kind') or 'text')
        picture = outbound_media.declared(row)
        parts.append({'index': index, 'kind': kind, 'text': row.get('text') or '',
                      **({'name': sticker.get('name')} if sticker else {}),
                      # the page keeps a picture by its bytes' hash: a sticker sent again is fetched once
                      'picture': bool(picture), **({'sha256': picture['sha256']} if picture else {})})
    return {'parts': parts}


def sent_picture(store, scene_id, operation, call_id, index):
    """The picture of one part a speak call sent (ADR-129 D5(b)): {media_type, data (base64)}, through the fence the
    adapters' byte endpoint uses (outbound_media.serve); Denied for anything else."""
    import base64
    from . import outbound_media
    from .blobs import BlobStore
    for at, row in _call_rows(store, scene_id, operation, call_id):
        if at != index or row.get('delivery_state') in NEVER_LEFT:
            continue
        declared = outbound_media.declared(row)
        if not declared:
            break
        data, media_type = outbound_media.serve(store, BlobStore(store), row, declared)
        return {'media_type': media_type, 'data': base64.b64encode(data).decode('ascii')}
    raise Denied('SPEAK_PICTURE_NOT_SENT')


def chat_lines(text):
    """How many lines a text part is in a chat (owner 2026-10-14: in online chat a line break is another message):
    each line with words counts, a blank line does not, a fenced code block counts as one."""
    count, fenced = 0, False
    for line in str(text or '').splitlines():
        if line.lstrip().startswith('```'):
            if not fenced:
                count += 1
            fenced = not fenced
        elif not fenced and line.strip():
            count += 1
    return count


QUESTION_RECEIPT = '这是在问这里的人：问题 %s，等%s（%d 分钟）；有人回会叫你看一眼，回答进你问过的问题里。'


def reply_receipt(queued):
    """What her reply call queued, in words: each part by its number, and what failed at once (ADR-064 phase 2); and
    each sent line's own number in the conversation (ADR-079, ADR-108 D2)."""
    done = [row for row in queued if row['state'] not in ('FAILED', 'UNKNOWN', 'CANCELLED_AFTER_FAILURE')]
    listed = '；'.join('%d %s%s' % (row['number'], row['shown'], ' 〔%d〕' % row['seq'] if row.get('seq') else '')
                      for row in done)
    if len(done) == len(queued):
        return '发出 %d 条，%s排上了：%s。送没送到看下一次的历史。' % (len(queued), '都' if len(queued) > 1 else '', listed)
    failed = next(row for row in queued if row not in done)
    return ('发出 %d 条：%s。第 %d 条没发出去，它后面的都取消了；送没送到看下一次的历史。'
            % (len(queued), listed or '一条都没排上', failed['number']))


def _given(args, field):
    """What she gave for an enum field, for a refusal: '（给的是「x」）' or '（没写 x）'."""
    value = (args or {}).get(field) if isinstance(args, dict) else None
    shown = {'op': 'do', 'decision': 'do', **_SHOWN}.get(field, field)
    return '（没写 %s）' % shown if value is None else '（给的是「%s」）' % echoed(value)


# Why her understanding of someone was not saved (MemoryService.commit_understanding: NOT_COMMITTED), in words.
UNDERSTANDING_NOT_SAVED = {
    'NO_NEW_SOURCE_EVENTS': '这次没有新的对话可以作依据，理解没存；有了新的对话再更新。',
    'BASE_REVISION_STALE': '对这个人的理解刚被更新过，这次没存；下次看了最新的再改。',
}


# Why a conversation takes no picture (outbound_media.target_allowed), in words.
ATTACH_REASONS = {'scene_has_no_channel_route': '这个对话没接到平台', 'channel_route_not_authorized': '这个对话的平台路由没授权',
                  'channel_carries_text_only': '这个平台只能发文字', 'target_not_dm': '这里既不是私聊，也不是你在的群'}


# A task of this conversation that another person asked for (RoleTools._own_task).
OTHERS_TASK = ('「%s」是 %s 叫你做的那件事：只有在 ta 叫你的那一次里才能给它补话或叫停。这一次是别人叫你的，'
               '所以这次动不了它，不是你抄错了。要停，等 ta 再叫你时停。')


class RoleTools:
    """Runs one tool call for one episode, on the coordinator's thread (it holds the coordinator lock)."""

    def __init__(self, coordinator):
        self.coordinator = coordinator
        self.store = coordinator.store

    # ── dispatch ────────────────────────────────────────────────────
    # ADR-108 D4b: a call is checked in layers, and a refusal names every problem the layers that ran can find.
    #   0  the call can be read: the tool is here, the arguments are an object, the call id is not another call's
    #      (the plugin's guard has already checked the declared schema, tool_schema.py)
    #   1  shape repair, no state (tool_schema.repair, the do a write_document or an op tool plainly is)
    #   2  permission: the tool or option is usable in this turn and place. Stops alone, naming what does the job here
    #   3  every argument and the turn, collected: the strict schema, THINK_FIRST, the call cap, then the handler's own
    #      field checks (lengths, enums, empty fields, pairs)
    #   4  state, collected for the fields layer 3 passed (section, ref, plan id, label), then the checks on the write
    #   5  the effect. A failure here is one refusal.
    # ADR-132 D2: every handler collects. It runs with the general layers' problems pending; its checks append to
    # `self.problems` (`_found`) and it ends its check part with `self.checkpoint()` before its first effect. A check
    # that still stops (a raise in the handler or in a module it checks with) before that point is one problem among
    # the pending ones, and a field the strict schema named that a check could not read leaves the refusal to them.
    collecting, flagged, tool, checked = False, frozenset(), None, False   # per call (see `call`): values outside one
    # When a refusal is longer than this, each candidate list in it keeps its first three; no problem is dropped.
    REFUSAL_LONG = 1500
    SHORT_LIST = 3

    def call(self, ep_id, call_id, name, args, thinking=None):
        """(result, concludes_turn). Raises Refused for a call she can correct herself. `thinking`: the model's own
        thinking in the response that made her first call of a stage (ADR-099), recorded before the call runs."""
        ep = episode_records.get(self.store, ep_id)
        if thinking is not None:
            ep = self.take_thought(ep, call_id, thinking)
        self.problems, self.collecting, self.flagged, self.repairs, self.checked = [], False, set(), [], False
        from . import guard
        if name == END_TURN:
            return self._end_turn(ep, call_id, args)
        called_as = None
        if name in RENAMED and isinstance(args, dict):          # an old name runs as its option (ADR-055)
            called_as, (name, args) = name, renamed(name, args)
        elif name == MESSAGE_DEVELOPER['name'] and isinstance(args, dict):
            called_as, name, args = name, 'ask', developer_ask(self.store, args)       # ADR-061
        self.tool = name
        # Layer 1: the call as she wrote it, repaired on a copy (the record keeps the repairs, never a second call).
        written_args, self.repairs = tool_schema.repair(name, args)
        olds = _names.old_used(name, written_args)
        gone = _names.retired(name, olds)               # ADR-069: an old name past its week is not taken
        probe, _ = _names.inbound(name, written_args)
        inferred = (name in OPS or name == 'write_document') and isinstance(probe, dict) and not probe.get('op') \
            and infer_op(name, probe)
        shown_args = {**written_args, 'do': inferred} if inferred else written_args
        args, old_names = _names.inbound(name, shown_args)
        args = written(name, args)                      # ADR-098 D4: what she writes is kept with no local root
        done = (ep.get('tool_calls') or {}).get(call_id)
        if done:
            if done['tool'] != name or done['args_sha256'] != sha(canonical(args)):
                raise Refused('这个调用编号已经用在另一次调用上了（不是你的错）；重新调用一次就行。', ['CALL_ID_REUSED'])
            if done.get('code') in (CALLS_OVER, STOPPED_CODE):
                return self._local(ep, {'ended': done['refused']}), True
            if done.get('refused'):
                if guard.guard_sentence(done['refused']):
                    raise guard.Guarded(done.get('code') or guard.LIMITED, 'replayed')
                raise Refused(done['refused'], [done.get('code') or 'CALL_REPLAYED'])
            return self._local(ep, done['result']), bool(done.get('conclude'))
        from . import classifier
        if classifier.held(self.store, ep):
            # ADR-135 D9: the crossing that opened this turn was held. The turn ends here: this call, speak included,
            # gets the classifier's sentence; what was said before stays said.
            from . import guard
            self.store.audit(ep['_id'], 'classifier.refused', {'tool': name, 'call': call_id}, ep['scope_key'])
            self._record(ep_id, call_id, name, args, refused=guard.HARMFUL, code=STOPPED_CODE, conclude=True,
                         called_as=called_as, olds=olds)
            return self._local(ep, {'ended': guard.HARMFUL}), True
        self._guard(ep, call_id, name, args, called_as, olds)
        try:
            if name not in TOOLS:
                raise Refused('没有 %s 这个工具。' % name, ['TOOL_UNKNOWN'])
            if not isinstance(args, dict):
                raise Refused('参数要是一个对象（{字段: 值}），字段照这个工具的说明写。', ['ARGS_TYPE'])
            if name in OPS and args.get('op') not in OPS[name]:
                raise Refused('%s 的 do 是 %s 之一%s。' % (name, '、'.join(OPS[name]), _given(args, 'op')), ['ARGS_ENUM'])
            can = ability(name, args)
            if gone:
                raise Refused(_names.gone(gone), ['NAME_RETIRED'])
            if can not in (ep.get('turn_tools') or ()):
                raise Refused(not_now(self.store, ep, can), ['NOT_NOW'])
            # Layer 3, the general checks: collected, none of them stops the others.
            from . import reasons
            # A read may come before her thought; anything else needs one (ADR-087 §4.2, reasons.READS).
            if (name != 'think' and asks_thought(ep) and not ep.get('turn_thought')
                    and not reasons.before_thought(name, args)):
                self.problems.append(('THINK_FIRST', THINK_FIRST))
            if name in tools():
                for code, text, field in tool_schema.violations(name, tools()[name]['parameters'], shown_args):
                    self.problems.append((code, text))
                    self.flagged.add(field)
            made = len(ep.get('tool_calls') or {}) + 1                # this call's number in the turn
            if made == CALLS_HARD:
                self.problems.append(('CALL_LAST', CALL_LAST % (made, CALLS_HARD, CAP_SPEAKS)))
                raise self.combined()                # refused with its warning, whatever else is wrong
            if made > CALLS_HARD + 1:                                 # the last one was refused: nothing more runs
                # Recorded as not run (refused, CALLS_OVER), so nothing that reads her calls takes it for a deed (her
                # failed-turn line, the resumed turn's notice); the turn still ends here.
                ended = CALLS_ENDED % CALLS_HARD
                self._record(ep_id, call_id, name, args, refused=ended, code=CALLS_OVER, conclude=True,
                             called_as=called_as, olds=olds)
                return self._local(ep, {'ended': ended}), True
            else:
                self.over = {}                        # one note per field, however often the field is checked
                self.__dict__.pop('report', None)
                self.__dict__.pop('parts', None)
                self.collecting = True
                result, conclude = self._handle(getattr(self, 'tool_' + can.replace('.', '_')), ep, call_id, args)
                result = _intake_result(can, result)
                self.collecting = False
                self.checkpoint()                     # a handler that reached its end with problems found says so
                if made > CALLS_HARD:
                    conclude = True
                    if isinstance(result, dict):
                        result = {**result, 'ended': CALLS_ENDED % CALLS_HARD}
        except Refused as exc:
            codes = exc.codes
            self._record(ep_id, call_id, name, args, refused=str(exc), called_as=called_as, olds=olds,
                         code=codes[0] if codes else None, codes=list(codes) if len(codes) > 1 else None,
                         repairs=self.repairs)
            if ep.get('errand'):
                raise Refused('%s（%s）' % (exc, ERRAND_MARK), codes) from None
            raise
        except (Denied, Conflict, DocumentError, ValueError) as exc:
            message = words(exc)
            self._record(ep_id, call_id, name, args, refused=message, called_as=called_as, code=code_of(exc), olds=olds,
                         repairs=self.repairs)
            raise Refused('%s（%s）' % (message, ERRAND_MARK) if ep.get('errand') else message, [code_of(exc)]) from None
        finally:
            self.collecting = False
        if self.over and isinstance(result, dict):
            result = {**result, 'length': '；'.join(self.over.values())}
        if CALLS_USUAL < made <= CALLS_HARD and isinstance(result, dict):
            left = CALLS_HARD - made
            result = {**result, 'calls': CALLS_WORDS % (made, CALLS_USUAL, CALLS_HARD, left)
                      + ('，' + CALLS_FEW if left <= 3 else '')}
        if called_as and isinstance(result, dict):
            result = {**result, 'renamed': rename_note(called_as)}
        if old_names and isinstance(result, dict):
            result = {**result, 'old_names': ' '.join(old_names)}
        if inferred and isinstance(result, dict):
            result = {**result, 'do': '没写 do：按你写的字段当作 %s 办了。' % inferred}
        if 'title' in self.repairs and isinstance(result, dict):
            result = {**result, 'title_note': TITLE_FROM_BRIEF % args['title']}
        if ep.get('errand') and isinstance(result, dict):
            result = {**result, 'turn': ERRAND_MARK}         # ADR-066: which layer of her acted, on every result
        from . import memory_tiers
        if name != 'recall':
            # ADR-062: an item she cites by its doc: ref in a call is used, a memorable moment.
            cited = memory_tiers.refs_in(args)
            if cited:
                memory_tiers.Tiers(self.store, ep['persona']).used(cited, 'cited', ep['scene_id'])
        # A picture's bytes go back to the turn only: the record keeps the receipt (the bytes are in the blob store).
        self._record(ep_id, call_id, name, args, conclude=conclude, called_as=called_as, olds=olds,
                     report=self.__dict__.pop('report', None), repairs=self.repairs,
                     parts=self.__dict__.pop('parts', None),
                     result=picture_receipt(result) if name == _READ_IMAGE['name'] else result)
        self._classify(ep, can, args, result)
        return self._local(ep, result), conclude

    def _classify(self, ep, can, args, result):
        """ADR-135 D9: the text this call carried across, judged alongside; it never fails or holds up her call."""
        from . import classifier
        try:
            classifier.after_call(self, ep, can, args, result)
        except Exception as exc:
            self.store.audit(ep['_id'], 'classifier.unchecked', {'tool': can, 'why': type(exc).__name__},
                             ep['scope_key'])

    def _end_turn(self, ep, call_id, args):
        """ADR-131 D3: end_turn ends the turn. It is under the gate of what this turn may use (NOT_NOW: a consult and
        a time-up turn have their own end in task), and nothing else: no thought first, no call count, no call cap, no
        schema, its fields ignored. A replay concludes again."""
        done = (ep.get('tool_calls') or {}).get(call_id)
        if done:
            if done['tool'] != END_TURN:
                raise Refused('这个调用编号已经用在另一次调用上了（不是你的错）；重新调用一次就行。', ['CALL_ID_REUSED'])
            if done.get('refused'):
                raise Refused(done['refused'], [done.get('code') or 'CALL_REPLAYED'])
            return self._local(ep, done['result']), True
        if END_TURN not in (ep.get('turn_tools') or ()):
            self._guard(ep, call_id, END_TURN, args)
            refusal = not_now(self.store, ep, END_TURN)
            self._record(ep['_id'], call_id, END_TURN, args, refused=refusal, code='NOT_NOW')
            raise Refused(refusal, ['NOT_NOW'])
        result, conclude = self.tool_end_turn(ep, call_id, args)
        self._record(ep['_id'], call_id, END_TURN, args, result=result, conclude=conclude)
        return self._local(ep, result), conclude

    def _guard(self, ep, call_id, name, args, called_as=None, olds=None):
        """The guardrail's door for her calls (ADR-135 D8), before any of a tool's own checks. A call that is not
        allowed is recorded with its code. In an outside turn it is refused with the plain sentence and counted on the
        turn; after LIMIT of them every further call but speak and end_turn gets the sentence unexamined. At home the
        program's own refusal follows, as before."""
        from . import guard
        sentences = int(ep.get(guard.COUNT) or 0)
        if sentences >= guard.LIMIT and name not in guard.UNTOUCHED:
            decision = (guard.LIMITED, 'limit')
        else:
            decision = guard.check(self.store, ep, name, args)
        if not decision:
            return
        code, rule = decision
        outside = guard.outside(self.store, ep)
        guard.record(self.store, ep, code, rule, name, args, sentence=outside, call=call_id)
        if not outside:
            return
        self._record(ep['_id'], call_id, name, args, refused=guard.sentence(code), code=code, called_as=called_as,
                     olds=olds)
        self.coordinator._update(self._fresh(ep), **{guard.COUNT: sentences + 1})
        raise guard.Guarded(code, rule)

    def tool_end_turn(self, ep, call_id, args):
        return {'note': END_TURN_NOTE}, True

    # ── the problems a call has (ADR-108 D4b) ───────────────────────
    def _found(self, text, code, short=None):
        """A problem with this call. While a handler collects it is kept, the handler goes on and returns None; otherwise
        it refuses at once. `short`: the same problem with its candidate list cut, for a long refusal."""
        if self.collecting:
            self.problems.append((code, text, short) if short else (code, text))
            return None
        raise Refused(text, [code])

    def checkpoint(self):
        """End of a handler's check part: refuses with everything found, or lets the effect begin."""
        if self.problems:
            raise self.combined()
        self.checked = True

    def _handle(self, handler, ep, call_id, args):
        """Runs a handler (ADR-132 D2). Before its check part has ended, with problems pending: a check that stops is
        named with them, and a failure reading a field already found wrong is theirs to say. After it, or
        with nothing pending, a failure is as it was."""
        try:
            return handler(ep, call_id, args)
        except Refused as exc:
            if self.checked or not self.problems or getattr(exc, 'whole', False):
                raise
            code = (exc.codes or ['REFUSED'])[0]
            if not (code.startswith('ARGS_') and self.flagged):   # else the strict schema has said it
                self.problems.append((code, str(exc)))
            raise self.combined() from None
        except (Denied, Conflict, DocumentError, ValueError) as exc:
            if self.checked or not self.problems:
                raise
            self.problems.append((code_of(exc), words(exc)))
            raise self.combined() from None
        except (KeyError, TypeError, AttributeError, IndexError):
            if self.checked or not self.problems:     # a field already named wrong, or a check that found a problem
                raise                                 # and returned None, read by a later check: theirs to say
            raise self.combined() from None

    def combined(self, sent=None, tail=''):
        """The one refusal for a call: its problems numbered, the call's own first thought first, her words in none of
        them; one problem stands alone. A long refusal cuts each candidate list, never a problem. `sent`: what the call did
        not do (speak: 这次一条都没发), said with them; `tail` closes the refusal."""
        found = [(item[0], item[1], item[2] if len(item) > 2 else None) for item in self.problems]
        found.sort(key=lambda item: item[0] != 'THINK_FIRST')           # stable: the rest keep the order they were found
        if len(found) > 1 and sum(len(text) for _, text, _ in found) > self.REFUSAL_LONG:
            found = [(code, short or text, None) for code, text, short in found]
        codes = [code for code, _, _ in found]
        if len(found) == 1:
            text = found[0][1] if not sent else '%s：%s。改好再调用一次 speak。' % (sent, found[0][1].rstrip('。'))
            refused = Refused(text + tail, codes)
        else:
            refused = Refused('这次调用有 %d 处要改%s，改好一起再调用一次：\n%s' % (
                len(found), '，' + sent if sent else '',
                '\n'.join('%d. %s' % (number, text) for number, (_, text, _) in enumerate(found, 1))) + tail, codes)
        refused.whole = True                        # every problem of the call is in it: `_handle` adds none
        return refused

    def _local(self, ep, result):
        """What she reads back is on the local clock; the record keeps UTC (local_time.py)."""
        from . import local_time
        return local_time.for_model(result, local_time.her_zone(self.store))

    def _record(self, ep_id, call_id, name, args, *, result=None, refused=None, conclude=False, called_as=None, code=None,
                olds=None, report=None, codes=None, repairs=None, parts=None):
        c = self.coordinator
        ep = episode_records.get(self.store, ep_id)
        calls = dict(ep.get('tool_calls') or {})
        # A call with consequences keeps the thought it came from: her newest in the turn (reasons.py, ADR-043).
        from . import reasons
        reason = None if refused or not reasons.consequential(name, args) else reasons.newest(ep)
        calls[call_id] = {'tool': name, 'args_sha256': sha(canonical(args)), 'seq': len(calls),
                          **({'op': args.get('op')} if name in OPS and isinstance(args, dict) else {}),
                          **({'called_as': called_as} if called_as else {}),
                          **({'old_names': olds} if olds else {}),
                          **({'refused': refused} if refused else {'result': result}),
                          **({'code': code} if code else {}),
                          **({'reason_ref': reason} if reason else {}),
                          **({'conclude': True} if conclude else {}),
                          # ADR-129 D5(b): the rows a speak call queued, read only by the page (never shown to her).
                          **({'parts': list(parts)} if parts else {})}
        c._update(ep, tool_calls=calls)
        self.store.audit(ep_id, 'role_tool', {'call_id': call_id, 'tool': name, 'args': _audited_args(name, args),
                                              **({'called_as': called_as} if called_as else {}),
                                              **({'old_names': olds} if olds else {}),
                                              **({'refused': refused} if refused else {'result': result}),
                                              **({'code': code} if code else {}),
                                              **({'codes': codes} if codes else {}),
                                              **({'repairs': repairs} if repairs else {}),
                                              **({'report': report} if report else {}),
                                              **({'reason_ref': reason} if reason else {})},
                         ep['scope_key'])

    def _fresh(self, ep):
        return episode_records.get(self.store, ep['_id'])

    def _cls(self, ep):
        """The authority this turn acts with: its conversation's class, home's on an errand (ADR-066), or, at home in a
        turn a note from outside opened, the class of where the note came from (ADR-088 §4.2)."""
        if ep.get('errand'):
            return visibility.OWNER_PRIVATE
        first = self._outside(ep)
        return ((first or {}).get('from_class') or visibility.PUBLIC) if first is not None else self._place(ep)

    def _outside(self, ep):
        """The note from outside that opened this turn at home, which gives the turn its origin's class; None for any
        other turn, and {} when that note cannot be found."""
        from . import notes
        if turn_kind(ep) not in ('note', 'visit') or not ep.get('_id'):
            return None
        first = notes.opening(self.store, ep)
        return (first or {}) if notes.outside_class(self.store, ep, first) else None

    def _as_place(self, ep):
        """The turn as the place it acts for: for a turn a note from outside opened at home, the conversation the note
        came from, with the person who spoke in the turn that wrote it (ADR-088 §4.2, the inverse of an errand), so
        what reads or writes as a place (recall, a task's pages, a feeling) does it there; any other turn, itself.
        Refused when that note or turn cannot be found."""
        first = self._outside(ep)
        if first is None:
            return ep
        origin = first and episode_records.get(self.store, first.get('from_episode'),
                                               fields=['scene_id', 'person_id', 'scope_key', 'policy_epoch'])
        if not origin:
            raise Refused(OUTSIDE_GONE, ['OUTSIDE_GONE'])
        return {**ep, **{k: origin[k] for k in ('scene_id', 'person_id', 'scope_key', 'policy_epoch')}}

    def _home_reach(self, ep):
        """A home turn reaches her other conversations' tasks, plans and group notes (ADR-135 landing 9): at home, never in
        a turn a note from outside opened, never on an errand."""
        return self._place(ep) == visibility.OWNER_PRIVATE and self._outside(ep) is None and not ep.get('errand')

    def _place(self, ep):
        """The class of the conversation this turn is in: what goes out there and who is there."""
        return (ep.get('manifest') or {}).get('session_class', visibility.PUBLIC)

    def _toward_action(self, ep, text):
        """A text she hands the action brain (ADR-098 D3): no stored credential value, then each placeholder this
        line may hand over as its real path; a raw root, an unknown ${ASUNA_…} name or a climbing `..` is refused
        (local_roots.PathRefused, in words). The line she speaks from decides."""
        from . import local_roots
        return local_roots.outbound(self._scrubbed(text), self._place(ep) == visibility.OWNER_PRIVATE)

    def _kept(self, ep, *texts):
        """Her words on placeholders this line handed over as written (ADR-098 D3), for the tool result; None for none."""
        from . import local_roots
        home = self._place(ep) == visibility.OWNER_PRIVATE
        return local_roots.kept_words(sorted({n for t in texts for n in local_roots.kept(t, home)}))

    def _scrubbed(self, text):
        """Her text without a stored credential value; refused, with nothing sent, when the vault cannot be read
        (ADR-119 F1)."""
        from . import credentials
        try:
            return credentials.scrub(text, self.store)
        except credentials.Unscrubbed:
            raise Refused(credentials.UNSCRUBBED_TEXT, ['CREDENTIALS_UNREADABLE'])

    def _text(self, args, field, limit, *, required=True, ask=None, offer=True):
        """A text field of hers, checked (ADR-108 D4c): refused past `limit` and asked for `ask` (by default four fifths of
        it, config.soft). No refusal repeats her words, offers a cut or judges what to drop: it says the line, by how much
        she went over, the aim, where the line comes from and where the excess starts. offer=False for a list she writes
        (a plan's intent, an idea, an errand, a note): its last line often says what counts as done, so it also says on
        which line the excess starts and leaves the choice to her. While a handler collects, a problem is kept and None
        comes back; a field the strict schema has already named is not named twice."""
        ask = ask or soft(limit)
        value = args.get(field)
        shown = _SHOWN.get(field, field)
        if value is None and not required:
            return None
        if self.collecting and shown in self.flagged:
            return None
        if value is not None and not isinstance(value, str):
            return self._found('%s 要是一段文字（%d 字以内），给的是%s。' % (shown, ask, {
                bool: ' true/false', int: '数字', float: '数字', list: '列表', dict: '对象'}.get(type(value), '别的类型')),
                'TEXT_TYPE')
        if not value or not value.strip():
            return self._found(('%s 要写内容（%d 字以内）。' if required else '%s 是空的：要么写内容（%d 字以内），要么不写这个字段。')
                               % (shown, ask), 'TEXT_EMPTY')
        if len(value) > limit:
            if limit >= SAFETY_CAP:                   # a failure catch, not a length she writes toward: no aim, no band
                return self._found('%s 太长了：%d 字，最多 %d 字。%s' % (shown, len(value), limit, SAFETY_CAP_ADVICE.get(shown, '')),
                                   'TEXT_TOO_LONG')
            return self._found(too_long(shown, value, limit, ask, why=LIMIT_WHY.get((getattr(self, 'tool', None), shown)),
                                        as_list=not offer), 'TEXT_TOO_LONG')
        self._longer(field, len(value), limit, ask)
        return value.strip()

    def _longer(self, field, length, limit, ask=None):
        """A text kept although longer than she was asked for: this call's result says so."""
        words = over(length, limit, ask)
        if words:
            self.__dict__.setdefault('over', {})[field] = '%s %s' % (_SHOWN.get(field, field), words)

    # ── mind ────────────────────────────────────────────────────────
    def take_thought(self, ep, anchor, thinking):
        """ADR-099: in a turn that does not ask for her thought, the model's first thinking in it becomes her 心里话:
        the same monologue unit, `source` thinking, stored contracted (ADR-098), anchored to the call it came with
        ('end' when the turn made none). A turn whose model did not think, or whose thinking was redacted or could not
        be recorded, leaves the audit row thought.none instead. It never fails her call."""
        if not ep or asks_thought(ep) or ep.get('turn_thought') or ep.get('thought_none'):
            return ep
        try:
            text = str((thinking or {}).get('text') or '').strip()
            if not text:
                why = 'redacted' if (thinking or {}).get('redacted') else 'no_thinking'
                self.store.audit(ep['_id'], 'thought.none', {'why': why, 'anchor': anchor}, ep['scope_key'])
                return self.coordinator._update(self._fresh(ep), thought_none=why)
            from .config import character_id, excerpt
            text = written('think', {'thought': excerpt(text, THINKING_STORED_CHARS)})['thought']
            memory_id = 'mono-' + ep['_id'] + ':' + anchor
            home = ep.get('errand') or ep               # an errand's thoughts are kept at home (ADR-066)
            if not memory_records.get(self.store, memory_id):
                memory_records.save(self.store, {'_id': memory_id, 'character_id': character_id(self.store.config),
                    'kind': 'monologue', 'source': 'thinking', 'scope_key': home['scope_key'],
                    'policy_epoch': home['policy_epoch'], 'body_markdown': text,
                    'epistemic_type': 'character_interpretation', 'source_event_ids': [ep['source_event_id']],
                    'depends_on': [ep['source_event_id']], 'episode_id': ep['_id'], 'status': 'active',
                    'embedding_status': 'PENDING'}, stream=ep['_id'])
            self.store.audit(ep['_id'], 'thought.taken', {'anchor': anchor, 'chars': len(text)}, ep['scope_key'])
            ep = self._fresh(ep)
            return self.coordinator._update(ep, turn_thought=True, thinking_ref=memory_id,
                monologue_refs=[*dict.fromkeys([*(ep.get('monologue_refs') or []), memory_id])])
        except Exception as exc:                        # her call runs on without a thought
            self.store.audit(ep['_id'], 'thought.none', {'why': 'capture_failed', 'anchor': anchor,
                                                         'error': type(exc).__name__}, ep['scope_key'])
            return self._fresh(ep)

    def thought_not_carried(self, ep):
        """ADR-101: a turn that does not ask for her thought leaves one row. Once its first stage has ended (every call
        that could carry the model's thinking has run), a turn with neither thought.taken nor thought.none gets
        thought.none `not_carried`: a call that carried no thinking, a scripted lane. Written here and not at a call,
        because one response's calls may run at once and the first to arrive need not be the one that carries it."""
        if not ep or asks_thought(ep) or ep.get('turn_thought') or ep.get('thought_none'):
            return ep
        try:
            self.store.audit(ep['_id'], 'thought.none', {'why': 'not_carried', 'anchor': 'stage'}, ep['scope_key'])
            return self.coordinator._update(self._fresh(ep), thought_none='not_carried')
        except Exception:                               # a row it could not write never fails her turn
            return self._fresh(ep)

    def tool_think(self, ep, call_id, args):
        # Asked for THOUGHT_CHARS, refused past THOUGHT_HARD_CHARS (ADR-087 §4.1); one kept between says so (`length`).
        thought = self._text(args, 'thought', THOUGHT_HARD_CHARS, ask=THOUGHT_CHARS)
        self.checkpoint()
        from .config import character_id
        memory_id = 'mono-' + ep['_id'] + ':' + call_id
        home = ep.get('errand') or ep               # an errand's thoughts are kept at home (ADR-066)
        if not memory_records.get(self.store, memory_id):
            memory_records.save(self.store, {'_id': memory_id, 'character_id': character_id(self.store.config),
                'kind': 'monologue', 'scope_key': home['scope_key'], 'policy_epoch': home['policy_epoch'],
                'body_markdown': thought, 'epistemic_type': 'character_interpretation',
                'source_event_ids': [ep['source_event_id']], 'depends_on': [ep['source_event_id']],
                'episode_id': ep['_id'], 'status': 'active', 'embedding_status': 'PENDING'}, stream=ep['_id'])
        ep = self._fresh(ep)
        self.coordinator._update(ep, turn_thought=True,
                                 monologue_refs=[*dict.fromkeys([*(ep.get('monologue_refs') or []), memory_id])])
        return {'saved': True, 'note': '已存档。'}, False

    def tool_recall(self, ep, call_id, args):
        # ADR-060: query is optional when sections name what to read.
        if args.get('refusals') not in (None, ''):
            return self._refusals(ep, args['refusals']), False
        query = self._text(args, 'query', 500, required=not (args.get('sections') or args.get('person')))
        count = int(ep.get('recall_count') or 0)
        if count >= RECALLS_PER_TURN:
            raise Refused('这一次能回想的 %d 回已经用完了。' % RECALLS_PER_TURN, ['RECALLS_PER_TURN'])
        if args.get('person'):
            result = self._recall_person(ep, count, args['person'])
            if query or args.get('sections'):
                result['not_used'] = 'query 和 sections 这次没用：person 单独读一个人；要搜记忆或读文档，另调一次 recall。'
            return result, False
        from . import memory_tiers
        sections = args.get('sections') or []
        listing = [item for item in sections if isinstance(item, dict)
                   and isinstance(item.get('doc'), str) and item.get('sid') is None]
        if not isinstance(sections, list) or len(sections) > 3 or any(
                not isinstance(item, dict) or not isinstance(item.get('doc'), str)
                or not (isinstance(item.get('sid'), str) or item in listing) for item in sections):
            raise Refused('sections 是至多 3 条 {doc, section}（都是文字，section 照抄 recall 或文档里的）%s。'
                          % ('；给了 %d 条' % len(sections) if isinstance(sections, list) and len(sections) > 3 else ''),
                          ['RECALL_SECTIONS_INVALID'])
        named = DocumentStore(self.store, ep['persona'])
        for item in sections:
            word = named.store_word(item['doc'])
            if word:
                raise word                            # ADR-126: a word shown for a kind of document is not a name
        c = self.coordinator
        # ADR-117 B6: each part of a recall is timed into its tool.time row (`parts`); a timer never fails it.
        from .tool_watch import part
        # What she recalls is what the place the turn acts for would recall (_as_place).
        where = self._as_place(ep)
        event = {'event_id': ep['source_event_id'], 'scene_id': where['scene_id'], 'person_id': where['person_id'],
                 'text': query}
        recalled = {}
        if query:
            # Only what a recall reads of a turn (ContextBuilder.recall), not the turn's other blocks.
            with part('prepare'):
                recalled = c.context.recall(event, ep['persona'], turn_kind(ep))
        if ep.get('errand') and query:
            # ADR-066: home's memories as well, as home would recall them.
            with part('prepare'):
                home = c.context.recall({**event, 'scene_id': ep['errand']['scene_id'],
                                         'person_id': ep['errand']['person_id']}, ep['persona'], turn_kind(ep))
            seen = {m.get('_id') for m in recalled.get('memories') or []}
            recalled = {**recalled, 'memories': [*(recalled.get('memories') or []),
                                                 *(m for m in home.get('memories') or [] if m.get('_id') not in seen)]}
        with part('read_sections'):
            documents, missing = read_sections(self.store, where, [s for s in sections if s not in listing],
                                               self._cls(ep))
        # At home her recall also reaches what she herself thought in her groups (her own words, never theirs).
        elsewhere = []
        if self._cls(ep) == visibility.OWNER_PRIVATE and query:
            scene = scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']}
            with part('own_thoughts_elsewhere'):
                elsewhere = c.context.own_thoughts_elsewhere(scene, query)
        # ADR-097 D3: lines of her other groups that may leave them, and past versions of her notes, by the word.
        crossed, before = [], []
        if query:
            from . import crossing, schedule_rules
            here = scene_records.get(self.store, where['scene_id']) or {'_id': where['scene_id']}
            zone = schedule_rules.her_zone(self.store.config)
            with part('elsewhere'):
                crossed = crossing.elsewhere(self.store, ep['persona'], here, query, zone)
            with part('before'):
                before = crossing.before(self.store, ep['persona'], here, self._cls(ep), query, zone)
        # ADR-135 D12: a stranger's ask the program did not do, met as expired: in its own conversation and at home.
        expired = []
        if query:
            from . import guard
            with part('expired'):
                expired = guard.expired(self.store, ep['persona'], query,
                                        where['scene_id'] if guard.outside(self.store, ep) else None)
        self.checkpoint()
        ep = self._fresh(ep)
        c._update(ep, recall_count=count + 1,
                  recalled=[*(ep.get('recalled') or []), *[m.get('_id') for m in recalled.get('memories') or []],
                            *[m['_id'] for m in elsewhere]])
        # Every recall is kept (ADR-032): what she asked, what came back, in which kind of turn and place, so a later
        # review counts her real reads and misses from records, not from memory.
        from .visibility import place
        scene = scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']}
        self.store.audit(ep['_id'], 'recall.read', {
            'query': query, 'sections_asked': sections,
            'sections_read': [{'doc': d.get('doc'), 'sid': d.get('sid')} for d in documents or []],
            'sections_missing': missing or [], 'memories': [m.get('_id') for m in recalled.get('memories') or []],
            'own_thoughts_elsewhere': [m['_id'] for m in elsewhere],
            'elsewhere': [m['ref'] for m in crossed], 'before': [m.get('now') for m in before],
            'expired': len(expired), 'turn_kind': turn_kind(ep), 'place': place(self.store.config, self.store, scene, ep['person_id'])},
            ep['scope_key'])
        result = {'query': query, 'memories': recalled.get('memories') or []}
        if recalled.get('coverage_from_program') and not expired:      # an expired ask is what came back, not 想不起
            result['coverage'] = recalled['coverage_from_program']
        if recalled.get('held_back_from_program'):
            result['held_back'] = recalled['held_back_from_program']
        if documents:
            result['documents'] = documents
        if missing:
            result['not_read'] = missing
        if elsewhere:
            result['own_thoughts_in_groups'] = [{k: v for k, v in m.items() if k != '_id'} for m in elsewhere]
        if crossed:
            from . import crossing
            result['elsewhere'], result['elsewhere_how'] = crossed, crossing.HOW
        if before:
            result['before'] = before
        if expired:
            result['expired'] = expired
        if query:
            # ADR-097 D5: what this recall brought back, and whether it found what the turn itself had not (W6).
            from . import crossing
            with part('recalled'):
                crossing.recalled(self.store, ep['persona'], ep, here, [m.get('_id') for m in result['memories']],
                                  crossed, before)
        # ADR-062: what she reads back is used; she sees which places were searched, and what else exists there.
        tiers = memory_tiers.Tiers(self.store, ep['persona'])
        tiers.used([(d['doc'], d['sid']) for d in documents or [] if d.get('doc') and d.get('sid')], 'recalled',
                   ep['scene_id'])
        docs = DocumentStore(self.store, ep['persona'])
        for item in listing:
            with part('headings'):
                content = docs.read(item['doc'])[1]
                if content:
                    result.setdefault('documents', []).append({'doc': item['doc'], 'headings':
                        memory_tiers.doc_headings(self.store, ep['persona'], item['doc'], content, self._cls(ep))})
                else:
                    result.setdefault('not_read', []).append('%s：没有这份文档' % item['doc'])
        readable = {'global-safe', where['scope_key'], *([visibility.owner_private_scope(ep['persona'])]
                                                         if self._cls(ep) == visibility.OWNER_PRIVATE else [])}
        shown = {m.get('_id') for m in result['memories']}
        found = []
        if query:
            with part('headings'):
                found = memory_tiers.headings(self.store, ep['persona'], c.context.pilot, query, readable,
                                              self._cls(ep), where['scene_id'], shown)
        if found:
            result['headings'] = found
        result['searched'] = memory_tiers.SEARCHED
        if not (result['memories'] or result.get('documents') or found or elsewhere or crossed or before or expired):
            result['found'] = memory_tiers.NOTHING
        return result, False

    def tool_credential(self, ep, call_id, args):
        from . import credentials
        if args.get('op') == 'keep':
            for code, text in credentials.problems(args.get('name'), args.get('note'), args.get('env'))[0]:
                self._found(words(Denied('%s: %s' % (code, text))), code)   # as her words when it stopped alone
            self.checkpoint()
            return credentials.keep(args.get('name'), args.get('note'), args.get('env')), False
        if args.get('op') == 'drop':
            return credentials.drop(args.get('name'), ready=self.checkpoint), False
        raise Refused('do 是 keep 或 drop%s。' % _given(args, 'op'), ['ARGS_ENUM'])

    def _refusals(self, ep, wanted):
        """What was refused in her outside turns and tasks, by day or since a time: at home only (ADR-135 D12)."""
        from . import guard
        window = guard.review_window(self.store, wanted)
        if not window:
            raise Refused('refusals 写「今天」、一天 YYYY-MM-DD，或一个时刻 YYYY-MM-DDTHH:MM%s。' % _given({'refusals': wanted}, 'refusals'),
                          ['ARGS_FORMAT'])
        return guard.review(self.store, ep['persona'], *window)

    def _recall_person(self, ep, count, value):
        """recall's person (ADR-082): both layers of one person as this conversation reads them, pinned for a write;
        at home 「名单」 lists everyone she has written. Never touches the embedding route. A turn a note from outside
        opened reads as the place it acts for (_as_place)."""
        where = self._as_place(ep)
        scene = scene_records.get(self.store, where['scene_id']) or {'_id': where['scene_id']}
        home = self._cls(ep) == visibility.OWNER_PRIVATE and self._place(ep) == visibility.OWNER_PRIVATE
        text = ' '.join(str(value).split())
        c = self.coordinator
        if text == _understanding.LIST_WORD:              # at home only: elsewhere the guard does not let it through
            c._update(self._fresh(ep), recall_count=count + 1)
            rows = _understanding.listing(self.store, ep['persona'])
            left_out = sum(row.get('left_out', 0) for row in rows)       # the closing entry is no person
            self.store.audit(ep['_id'], 'recall.people', {'listed': sum('person' in row for row in rows),
                                                          **({'left_out': left_out} if left_out else {})}, ep['scope_key'])
            return {'people': [{k: v for k, v in r.items() if k not in ('person', 'left_out')} for r in rows]
                    or _understanding.NOT_WRITTEN + '任何人。'}
        try:
            person_id = _understanding.resolve(self.store, where, scene, text, ep['persona'], home=home, for_read=True)
        except _understanding.Unknown as exc:
            raise Refused(str(exc), ['PERSON_UNKNOWN'])
        view, shown = _understanding.read(self.store, scene, person_id)
        self.checkpoint()
        ep = self._fresh(ep)
        c._update(ep, recall_count=count + 1,
                  understanding_seen={**(ep.get('understanding_seen') or {}), person_id: shown})
        from .people import People
        self.store.audit(ep['_id'], 'recall.person', {'person_id': person_id, 'shown': shown}, ep['scope_key'])
        return {'who': People(self.store, ep['persona']).speaker(scene, person_id), **view}

    def tool_watch(self, ep, call_id, args):
        from . import watches
        op = args.get('op')
        if op == 'block':
            return self._block(ep, args.get('hours'), args.get('person')), False
        if op == 'on':
            if (scene_records.get(self.store, ep['scene_id'], fields=['kind']) or {}).get('kind') not in ('group', 'dm'):
                raise Refused('这里不是群或私聊，盯不了人：到看得到这个人的群或私聊里再用 on。', ['WATCH_NOT_A_CHAT'])
            return watches.add(self.store, ep, ep['persona'], self._place(ep), args, ready=self.checkpoint), False
        if op == 'off':
            return watches.stop(self.store, ep['persona'], args.get('id'), ready=self.checkpoint), False
        raise Refused('do 是 on、off 或 block%s。' % _given(args, 'op'), ['ARGS_ENUM'])

    def tool_speak(self, ep, call_id, args):
        """ADR-064 phase 2: her speech here, in parts. Every part is checked before any is queued: one wrong part
        means none of this call leaves, and the result says which and why."""
        from . import local_roots, stickers
        from .persona_model import effective
        from .render import model_and_policy
        ep = self._fresh(ep)
        replaced = 0
        scene = scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']}
        kinds = speak_kinds(self.store, scene)
        parts = args.get('parts')
        if not isinstance(parts, list) or not parts:
            if 'parts' not in self.flagged:
                self._found('parts 要列出这次要发的，至少一个。', 'SPEAK_PARTS')
            raise self.combined(sent='这次一条都没发')
        group = scene.get('kind') == 'group'
        # ADR-129 D4, D9: in a local conversation no rule on how she speaks (lines, labels, people's numbers); what can
        # be shown and what may leave is still checked, and a text already sent in the turn still is (her words never
        # twice).
        local_here = local(ep['scene_id'])
        model, policy = model_and_policy(self.store, ep['persona'])
        most = int(effective(model, 'speak.max_messages', policy) or 1)
        before = ep.get('reply') or {}
        lines, texts = spoken(self.store, ep)
        problems, planned, over, cancels = [], [], [], []

        def problem(text, code='SPEAK_PART'):           # a part a check of its own refused keeps that check's code
            problems.append((code, text))

        # A number that is someone's here reads as nothing to the people here (owner 2026-10-14: a warning she may
        # overrule with force, not a conversion).
        from .people import People
        people, numbered = None if args.get('force') or local_here else People(self.store, ep['persona']), False
        for index, part in enumerate(parts, 1):
            part = part if isinstance(part, dict) else {}
            kind = part.get('kind')
            if kind not in REPLY_KINDS:
                if 'parts' not in self.flagged:             # else the strict schema has said it, once
                    problem('第 %d 条的 kind 是 %s 之一' % (index, '、'.join(kinds)))
            elif kind == 'react' and scene.get('kind') == 'dm' and scene.get('channel_id') in REACT_OFF_IN_DMS:
                problem('第 %d 条 %s' % (index, REACT_DM_OFF))
            elif kind not in kinds:
                problem('第 %d 条 %s 这里发不了%s' % (index, echoed(kind), '：' + LEG_CANNOT % LEG_WORDS[kind]
                                                       if kind in LEG_WORDS else ''))
            elif kind == 'text':
                text = part.get('text') if isinstance(part.get('text'), str) else ''
                text, found = local_roots.contract_text(text)          # ADR-098 D5: no raw root leaves
                replaced += found
                same = ' '.join(text.split())
                face = same and stickers.speech_problem(self.store, ep, text)
                if not same:
                    problem('第 %d 条是空的' % index)
                elif stickers.TOKEN.search(text):
                    problem('第 %d 条里的「%s」要写成一个 kind=sticker 的 part' % (index, stickers.TOKEN.search(text).group(0)))
                elif '[分条]' in text:
                    problem('第 %d 条：一个 text 就是一条消息，要分开就写成几个 text' % index)
                elif not local_here and LINE_NUMBER.search(text):
                    problem('第 %d 条里的「%s」：%s' % (index, LINE_NUMBER.search(text).group(0), NUMBER_NOT_WORDS))
                elif face:
                    problem('第 %d 条：%s' % (index, face))
                elif same in texts:
                    problem('第 %d 条这次已经发过一样的' % index)
                elif people and people.numbers(scene, text):
                    numbered = True
                    problem('第 %d 条里%s，这里的人看不懂：写名字，或 @ 整个标签' % (index, '，'.join(
                        '「%s」是 %s 的编号' % found for found in people.numbers(scene, text))))
                elif not local_here and lines + chat_lines(text) > SPEAK_HARD_LINES:    # this turn's lines that left, and this call's
                    over.append('第 %d 条有 %d 行' % (index, chat_lines(text)) + ('（前面已经 %d 行）' % lines if lines else ''))
                else:
                    texts.append(same)
                    lines += chat_lines(text)
                    planned.append({'kind': 'text', 'text': text.strip(), 'shown': 'text'})
            elif kind == 'sticker':
                name = str(part.get('name') or '').strip()
                try:
                    stickers.refuse_erased(self.store, ep['persona'], name, ep['scene_id'])
                except Denied as exc:
                    problem('第 %d 条 sticker「%s」%s' % (index, echoed(name), words(exc)), code_of(exc))
                    continue
                fields = stickers.outbound(self.store, ep['persona'], '[表情包:%s]' % name) if name else None
                if not fields:
                    problem('第 %d 条 sticker「%s」你没收着' % (index, echoed(name)) if name else '第 %d 条 sticker 要写 name' % index)
                elif local_here and (fields.get('sticker') or {}).get('kind') == 'market':
                    problem(MARKET_LOCAL % (index, echoed(name)))       # no picture of hers to show (ADR-129 D4)
                else:
                    planned.append({'kind': 'sticker', 'text': '[表情包:%s]' % name, 'fields': fields, 'name': name,
                                    'shown': 'sticker「%s」' % name})
            elif kind in ('poke', 'react'):
                try:
                    planned.append(self._action_part(ep, scene, kind, part))
                except Refused as exc:
                    problem('第 %d 条 %s' % (index, str(exc)), exc.codes[0])
            elif kind == 'recall':
                try:
                    taken = self._recall_part(ep, scene, part)
                except Refused as exc:
                    problem('第 %d 条 recall：%s' % (index, str(exc)), exc.codes[0])
                else:
                    (cancels if taken.get('cancel') else planned).append(taken)
            elif kind == 'picture':
                try:
                    meta = self._picture(ep, scene, str(part.get('artifact_id') or ''), call_id)
                except Refused as exc:
                    problem('第 %d 条 picture %s' % (index, str(exc)), exc.codes[0])
                except Denied as exc:
                    problem('第 %d 条 picture %s' % (index, words(exc)), code_of(exc))
                else:
                    planned.append({'kind': 'picture', 'text': '', 'fields': {'attachment': dict(meta)},
                                    'shown': 'picture'})
            elif kind == 'file':
                from . import outbound_files
                meta, why = outbound_files.check(self.store, ep, scene, str(part.get('artifact_id') or ''),
                                                 gate=self._listed_only(ep))
                if why:
                    problem('第 %d 条 file %s' % (index, why))
                    continue
                try:
                    self._may_send(ep, call_id, scene, meta['artifact_id'])
                except Denied as exc:
                    problem('第 %d 条 file %s' % (index, words(exc)), code_of(exc))
                else:
                    planned.append(outbound_files.part(meta))
        wait, quoted = args.get('wait'), None
        from . import capabilities
        if args.get('quote') not in (None, '') and not capabilities.carries(self.store, scene, 'quote'):
            problem('quote：' + LEG_CANNOT % LEG_WORDS['quote'])
        elif args.get('quote') not in (None, ''):
            # ADR-079 §9.4: the line she chose, by its number or 这条; the program never chooses one for her.
            quoted, why = People(self.store, ep['persona']).line_of(scene, ep['_id'], args['quote'])
            if why:
                problem('quote：' + why)
            elif not any(row['kind'] in ('text', 'picture') for row in planned):
                problem('quote 要跟一条 text 或 picture 一起发（表情包、戳、点表情带不了引用）')
        if wait not in (None, 'no', 'question'):
            problem('wait 是 no 或 question')
        if wait and not group:
            problem('wait 只在群里用')
        patience = args.get('patience')
        from . import questions
        if patience is not None and (wait != 'question' or patience not in questions.GROUP_PATIENCE):
            problem('patience 只跟 wait=question 一起用，写 %s 之一' % '、'.join(questions.GROUP_PATIENCE))
        if wait == 'question' and not any(row['kind'] == 'text' for row in planned):
            problem('wait=question 要有一个 text 写问题')
        if over:
            problem('text 一次到硬线 %d 行为止（你平时 %d 行以内；每一行都算，空行不算，一个代码块算一行）：%s'
                    % (SPEAK_HARD_LINES, most, '；'.join(over)))
        if problems or self.problems:
            self.problems.extend(problems)
            raise self.combined(sent='这次一条都没发',
                                tail='真是别的数（PR 号之类），原样加 force=yes 再调用一次。' if numbered else '')
        if quoted:
            first = next(row for row in planned if row['kind'] in ('text', 'picture'))
            first.setdefault('fields', {})['quote_line'] = quoted['_id']      # publish turns it into the platform's id
        changes = {}
        if wait in ('no', 'question'):
            # a question's line is waited on by the question (its looks and answers), not listed again as a wait
            changes['await_answer'] = {'off': True}
        cancelled = [self._cancel_own(ep, item) for item in cancels]       # still queued: it never leaves
        if replaced:
            # A count, never the text: above zero the rewrite at the model failed or a model invented a root.
            self.store.audit(ep['_id'], local_roots.SPEECH_EVENT, {'count': replaced, 'scene_id': ep['scene_id']},
                             ep['scope_key'])
        queued = self.coordinator.queue_reply(self.coordinator._update(ep, **changes) if changes else ep, planned) \
            if planned else []
        asked = None
        if wait == 'question':
            # ADR-061 step 2: a question here is her reply's words; answers join by the program (questions.py).
            asked = questions.ask_in_group(self.store, self._fresh(ep), scene,
                                           '\n'.join(row['text'] for row in planned if row['kind'] == 'text'), patience)
        self.coordinator._update(self._fresh(ep), reply={'parts': int(before.get('parts') or 0) + len(queued),
                                                          'calls': int(before.get('calls') or 0) + 1})
        if queued:
            self.parts = [item['key'] for item in queued]       # on the call's record (ADR-129 D5(b), `call`)
        out = {'note': reply_receipt(queued) if queued else '这次没发新的。'}
        if not local_here and any(part['kind'] == 'text' for part in planned):
            # Her budget reminder (ADR-084): the turn's lines so far, in numbers.
            out['lines'] = '这次已说 %d 行（你平时 %d 行以内，硬线 %d）' % (lines, most, SPEAK_HARD_LINES)
        if quoted:
            out['quoted'] = QUOTED % People(self.store, ep['persona']).pointed(scene, quoted)
        taken_back = [RECALL_QUEUED % item['seq'] for item in planned if item.get('recall_seq')] + cancelled
        if taken_back:
            out['recall'] = '；'.join(taken_back)
        if asked:
            out['question'] = QUESTION_RECEIPT % (asked['_id'], asked['patience'],
                                                  questions.PATIENCE[asked['patience']])
        return out, False

    def _recall_part(self, ep, scene, part):
        """Her own line taken back: still queued, a cancel (it never leaves); delivered within the platform's window, a
        recall the adapter does; the line of her history says which line and why (her ask, 2026-10-18)."""
        from . import channel_kinds
        from .config import character_id
        from .people import People
        why = str(part.get('why') or '').strip()
        if not why:
            raise Refused('要写 why（为什么撤，%d 字以内）' % soft(RECALL_WHY_CHARS), ['ARGS_MISSING'])
        if len(why) > RECALL_WHY_CHARS:
            raise Refused(too_long('why', why, RECALL_WHY_CHARS, soft(RECALL_WHY_CHARS)), ['TEXT_TOO_LONG'])
        self._longer('why', len(why), RECALL_WHY_CHARS)
        text = str(part.get('line') or '').strip().strip('〔〕[]「」 ')
        if not text.isdigit():
            raise Refused('line 写你那句的编号（只写数字）', ['LINE_NOT_A_NUMBER'])
        row = message_records.at(self.store, scene['_id'], int(text), direction='outbound',
                                 author=character_id(self.store.config))
        if not row:
            line, why_not = People(self.store, ep['persona']).line_of(scene, ep['_id'], text)
            raise Refused(RECALL_NOT_YOURS if line else why_not, ['RECALL_NOT_YOURS' if line else 'LINE_UNKNOWN'])
        state = row.get('delivery_state')
        if state in ('READY', 'QUEUED_EXTERNAL'):
            return {'cancel': True, 'row': row['_id'], 'seq': row['scene_seq'], 'why': why}
        if state != 'DELIVERED':
            raise Refused(RECALL_SENDING if state == 'SENDING' else '那句没发出去，不用撤',
                          ['RECALL_SENDING' if state == 'SENDING' else 'RECALL_NOT_SENT'])
        limit = getattr(channel_kinds.of(scene['_id']), 'OWN_RECALL_SECONDS', None)
        if limit and not (scene.get('kind') == 'group' and People(self.store, ep['persona']).self_role(scene) in ('owner', 'admin')):
            sent = row.get('receipt_at')
            # A delivered line without its receipt time cannot be shown to be inside the limit; one that does not
            # read raises.
            age = None if sent is None else (clock.now() - clock.moment(sent)).total_seconds()
            if age is None or age > limit:
                raise Refused(RECALL_TOO_LATE % (limit // 60), ['RECALL_TOO_LATE'])
        if not row.get('platform_message_id'):
            raise Refused('那句平台没给编号，撤不了（不是你的错）', ['PLATFORM_ID_MISSING'])
        pointed = People(self.store, ep['persona']).pointed(scene, row)
        return {'kind': 'recall', 'text': '撤回 %s（为什么：%s）%s' % (pointed, why, ACTION_MARK),
                'shown': 'recall 〔%d〕' % row['scene_seq'], 'recall_seq': True, 'seq': row['scene_seq'],
                'fields': {'action': {'kind': 'recall', 'message_id': str(row['platform_message_id']), 'line': row['_id']}}}

    def _cancel_own(self, ep, item):
        """A line of hers still in the outbox is taken out before it leaves; the row keeps why."""
        from .state import Conflict
        row = message_records.get(self.store, item['row'])
        if not row or row.get('delivery_state') not in ('READY', 'QUEUED_EXTERNAL'):
            return '〔%d〕 %s' % (item['seq'], RECALL_SENDING)
        try:
            message_records.save(self.store, {**row, 'delivery_state': CANCELLED_BY_HER,
                                        'cancelled': {'why': item['why'], 'episode_id': ep['_id']}},
                           expected=row['revision'], stream=row['episode_id'])
        except Conflict:
            return '〔%d〕 %s' % (item['seq'], RECALL_SENDING)            # the adapter took it just now
        return RECALL_CANCELLED % item['seq']

    def _action_part(self, ep, scene, kind, part):
        """A poke or a reaction as a part of her reply: the program's words for her history, and the platform action.
        A poke names a person (`who`); a reaction names a line, as every pointer does (ADR-079 §9.4)."""
        from . import channel_kinds
        from .people import People
        people = People(self.store, ep['persona'])
        if kind == 'react':
            if scene.get('kind') == 'dm' and scene.get('channel_id') in REACT_OFF_IN_DMS:
                raise Refused(REACT_DM_OFF, ['REACT_DM_OFF'])
            face = str(part.get('face') or '').strip()
            faces = channel_kinds.faces_of(scene['_id'])
            if face not in faces:
                raise Refused('「%s」不是这里的小黄脸名' % echoed(face) if face else '要写 face（小黄脸名）',
                              ['REACT_FACE_UNKNOWN' if face else 'ARGS_MISSING'])
            line, why = people.line_of(scene, ep['_id'], part.get('line') or '这条')
            if why:
                raise Refused('line：' + why, ['LINE_UNKNOWN'])
            if line.get('direction') == 'outbound':
                raise Refused('那是你自己的话，不用给自己点', ['REACT_OWN_LINE'])
            message_id = ((line.get('event') or {}).get('channel') or {}).get('platform_event_id')
            if not message_id:
                raise Refused('那一条平台没给编号，点不了（不是你的错）', ['PLATFORM_ID_MISSING'])
            # Her reaction reads like anyone's (ADR-079 §9.3): the line by its number, speaker and first words.
            pointed = people.pointed(scene, line)
            return {'kind': 'react', 'text': '给 %s 点了「%s」%s' % (pointed, face, ACTION_MARK),
                    'shown': 'react「%s」给 %s' % (face, pointed),
                    'fields': {'action': {'kind': 'react', 'message_id': str(message_id), 'emoji_id': str(faces[face])}}}
        who = str(part.get('who') or '').strip()
        if not who and scene.get('kind') == 'dm':
            who = ep['person_id']                 # a private chat has one other person: who may be left out
        found = people.resolve(scene, who) if who else []
        if not found:
            raise Refused('找不到「%s」：who 照抄标签' % echoed(who) if who else '要写 who（照抄标签）',
                          ['PERSON_UNKNOWN' if who else 'ARGS_MISSING'])
        if len(found) > 1:
            raise Refused('「%s」对得上 %s：用标签里的 #编号' % (echoed(who), '、'.join(people.label(doc) for doc in found[:5])),
                          ['PERSON_AMBIGUOUS'])
        doc = found[0]
        if doc.get('person') == people.self_id:
            raise Refused('不能对你自己', ['ACTION_ON_SELF'])
        label = people.label(doc)
        account = people.account_of(scene, doc)
        if not account:
            raise Refused('程序还不知道 %s 在平台上的账号（不是你的错）' % label, ['ACCOUNT_UNKNOWN'])
        return {'kind': 'poke', 'text': '戳了戳 %s%s' % (label, ACTION_MARK), 'shown': 'poke %s' % label,
                'fields': {'action': {'kind': 'poke', 'account': account}}}

    def _send_refused(self, ep, scene, row):
        """The row of the access table that bars this turn from sending a stored row into `scene`, or None
        (own_files.send_refused: by the turn's origin, its own conversation and the conversation it is for)."""
        from . import access, own_files, whose as whose_of
        return own_files.send_refused(self.store, access.origin_of_turn(self.store, ep), row, scene,
                                      own_files.scopes(self.store.config, self._as_place(ep)),
                                      (whose_of.of(self.store, ep) or {}).get('scene_id'))

    def _may_send(self, ep, call_id, scene, artifact_id):
        """Raise the table's send refusal, recorded, when this turn may not send this stored row into `scene`."""
        from . import access, own_files
        from .records import artifacts as artifact_records
        row = artifact_records.get(self.store, artifact_id) if artifact_id else None
        refused = row and self._send_refused(ep, scene, row)
        if refused:
            raise own_files.refuse_send(self.store, {'turn': ep['_id'], 'call': call_id, 'scope': ep['scope_key']},
                                        access.origin_of_turn(self.store, ep), refused, 'speak')

    def _listed_only(self, ep):
        """Whether her speak sends only what this turn lists: everywhere but a home turn, where the list is a
        convenience and any picture or file the turn may read and send there goes (ADR-120 D3)."""
        from . import access
        return access.origin_of_turn(self.store, ep) != 'home'

    def _picture(self, ep, scene, artifact, call_id=None):
        """The attachment of a picture she may send here, or Refused in words."""
        from . import outbound_media
        from .blobs import BlobStore
        cls = self._place(ep)
        allowed, reason = outbound_media.target_allowed(self.store.config, scene, cls)
        if not allowed:
            raise Refused('发不了：%s' % ATTACH_REASONS.get(reason, reason), ['ATTACH_TARGET_NOT_ALLOWED'])
        scene_id = (scene or {}).get('_id')
        offered = (ep.get('context') or {}).get('image_artifacts_from_program') or {}
        if artifact not in {row.get('artifact_id') for row in offered.get('items') or [] if isinstance(row, dict)} \
                and (self._listed_only(ep) or not artifact):
            outbound_media.refuse_erased_named(self.store, artifact, lambda row: not self._send_refused(ep, scene, row),
                                               scene_id=scene_id)
            raise Refused('不在你能发的图里', ['ATTACH_ARTIFACT_NOT_IN_CONTEXT'])
        self._may_send(ep, call_id, scene, artifact)        # what may go here is the access table's (ADR-120)
        return outbound_media.accept_artifact(self.store, BlobStore(self.store), artifact, scene_id=scene_id)

    def tool_task_answer(self, ep, call_id, args):
        answer = self._toward(ep, self._text(args, 'answer', 20000))
        self.checkpoint()
        self.coordinator._update(self._fresh(ep), answer=answer)
        return {'answered': True}, True

    # ── the action brain ────────────────────────────────────────────
    def _depth(self, ep):
        if int(ep.get('delegation_depth') or 0) >= DELEGATION_DEPTH_MAX:
            return self._found('这件事已经连着动手、交回 %d 轮了，中间没有人说过话，先停在这里；'
                               '对方开口以后再接着做。' % DELEGATION_DEPTH_MAX, 'DELEGATION_DEPTH')

    def _toward(self, ep, text):
        """`_toward_action`, or None with the problem kept while a handler collects (a raw root, an unknown name)."""
        if text is None:
            return None
        try:
            return self._toward_action(ep, text)
        except ValueError as exc:                    # local_roots.PathRefused: in words, with its code
            return self._found(words(exc), code_of(exc))

    def tool_delegate(self, ep, call_id, args):
        self._depth(ep)
        # The title reaches the action brain with the brief: the same expansion, or it would see a name it cannot open.
        title_as_written, brief_as_written = self._text(args, 'title', 80), self._text(args, 'brief', 20000)
        title = self._toward(ep, title_as_written)
        brief = self._toward(ep, brief_as_written)         # no credential value, no raw root
        from . import action_tiers
        tier = None
        if action_tiers.offered():
            try:
                tier = action_tiers.chosen(args)
            except ValueError as exc:
                self._found(str(exc), 'TIER_INVALID')
        named = self._for(ep, args.get('for'))
        self.checkpoint()
        kept = self._kept(ep, title_as_written, brief_as_written)
        task = self.coordinator.delegate(ep, call_id, title, brief, tier=tier, whose=named)
        from .errands import HOME_TASK
        from .tasks import queue_words
        from . import whose as whose_of
        moved = whose_of.moved(task, ep)
        return {'task': task['_id'], 'state': '已经动手',
                **({'tier': task['tier_words']} if task.get('tier_words') else {}),
                'for': (whose_of.words(self.store, ep.get('persona'), task['whose']) + '；'
                        + (whose_of.RESULT_OUTSIDE if moved else whose_of.RESULT_HERE)),
                'action_brain': whose_of.BRIEF_ONLY if moved else '新开一份上下文：它只看得到这次的 brief 和对方的原话。',
                'queue': queue_words(self.store, task['_id']),
                'note': (HOME_TASK if ep.get('errand') else REFLECTION_TASK if _one_shot(ep)
                         else '结果回来会再叫你；在那之前不要说已经做完。'),
                **({'paths_kept': kept} if kept else {})}, False

    def _for(self, ep, value):
        """Whose work a task is, when her `for` names it (ADR-111 §2.5): at home an outside place from her note places,
        in a public group a person whose line is in this turn; not written, the turn's own (None)."""
        if value in (None, ''):
            return None
        from . import whose as whose_of
        value = str(value).strip()
        cls = (ep.get('manifest') or {}).get('session_class')
        if not ep.get('errand') and cls == visibility.OWNER_PRIVATE:
            scene_id = whose_of.named_outside(self.store, ep, value)
            if scene_id:
                return whose_of.record('outside', scene_id, chosen=True)
            return self._found(whose_of.FOR_UNKNOWN_PLACE % echoed(value), 'FOR_UNKNOWN_PLACE')
        if not ep.get('errand') and cls == visibility.PUBLIC and (ep.get('context') or {}).get('people_from_program'):
            person_id = whose_of.named_person(self.store, ep, value)
            if person_id:
                return whose_of.record('words', ep['scene_id'], person_id, chosen=True)
            return self._found(whose_of.FOR_UNKNOWN_PERSON % echoed(value), 'FOR_UNKNOWN_PERSON')
        return self._found(whose_of.FOR_UNKNOWN_HERE, 'FOR_UNKNOWN_HERE')

    def _listed_tasks(self, ep):
        """The ids of the tasks this turn lists (task_state_from_program): what a task reference can name."""
        return [task.get('_id') for task in (ep.get('context') or {}).get('task_state_from_program') or []]

    def _own_task(self, ep, task_id):
        if 'task' in self.flagged:
            return None                               # the strict schema has named it
        if not isinstance(task_id, str) or not task_id:
            return self._found('task 要照抄你手上的事里的 _id。' + refs_usable(self._listed_tasks(ep)),
                               'TASK_ID_NEEDED', 'task 要照抄你手上的事里的 _id。' + refs_usable(self._listed_tasks(ep), self.SHORT_LIST))
        task = task_records.get(self.store, task_id, scene=ep['scene_id'], requester=ep['person_id'],
                                epoch=ep['policy_epoch'])
        if not task:
            # A task of this conversation that someone else asked for: say whose it is and when it can be steered or
            # stopped, rather than that it is not here (it is listed in task_state_from_program).
            theirs = task_records.get(self.store, task_id, ['requester_id'], scene=ep['scene_id'],
                                      epoch=ep['policy_epoch'])
            if theirs:
                from .people import People
                scene = scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']}
                who = People(self.store, ep.get('persona')).speaker(scene, theirs['requester_id'])
                return self._found(OTHERS_TASK % (echoed(task_id), who), 'TASK_NOT_YOURS')
            close = [row['_id'] for row in task_records.by_prefix(
                self.store, task_id[:12], scene=ep['scene_id'], requester=ep['person_id'],
                epoch=ep['policy_epoch']).rows(limit=3, fields=['_id'])]
            return self._found('「%s」不是这个对话里的任务。照你手上的事里的原样抄 _id。%s'
                               % (echoed(task_id), refs_usable([*close, *self._listed_tasks(ep)])), 'TASK_UNKNOWN',
                               '「%s」不是这个对话里的任务。照你手上的事里的原样抄 _id。%s'
                               % (echoed(task_id), refs_usable([*close, *self._listed_tasks(ep)], self.SHORT_LIST)))
        return task

    def _asked_about(self, ep, task):
        """In a task_time turn (ADR-112 §12.2) her task tool acts only on the task the program asks about."""
        if task is not None and turn_kind(ep) == TASK_TIME and task['_id'] != ep.get('task_id'):
            from .coordinator import TIME_UP_OTHER
            raise Refused(TIME_UP_OTHER % ep.get('task_id'), ['TIME_UP_OTHER'])
        return task

    def tool_task_message(self, ep, call_id, args):
        self._depth(ep)
        task = self._asked_about(ep, self._own_task(ep, args.get('task')))
        as_written = self._text(args, 'message', 20000)
        message = self._toward(ep, as_written)
        self.checkpoint()
        outcome = self.coordinator.message_action(ep, call_id, task, message)
        kept = self._kept(ep, as_written)
        if kept and isinstance(outcome, dict):
            outcome = {**outcome, 'paths_kept': kept}
        return outcome, False

    def tool_task_more(self, ep, call_id, args):
        from . import time_up
        task = self._asked_about(ep, self._own_task(ep, args.get('task')))
        self.checkpoint()
        words, _ = time_up.grant(self.coordinator.tasks, task, self.coordinator.restart_pending)
        return {'task': task['_id'], 'note': words}, False

    def tool_task_settle(self, ep, call_id, args):
        task = self._own_task(ep, args.get('task'))
        if args.get('as') not in SETTLED_AS:
            raise Refused('as 选一样：%s。' % '、'.join(SETTLED_AS), ['ARGS_ENUM'])
        self.checkpoint()
        words = self.coordinator.tasks.settle(task['_id'], SETTLED_AS[args['as']], ep['_id'])
        return {'task': task['_id'], 'note': words}, False

    def tool_task_stop(self, ep, call_id, args):
        task_id = args.get('task')
        elsewhere = task_records.get(self.store, task_id) if self._home_reach(ep) and isinstance(task_id, str) \
            and task_id else None
        if elsewhere and elsewhere['state'] in ('READY', 'RUNNING') and (
                elsewhere['scene_id'] != ep['scene_id'] or elsewhere['requester_id'] != ep['person_id']):
            # At home: a task of any of her conversations, stopped as her own stop of it (ADR-135 landing 9).
            reason = self._text(args, 'reason', 1000)
            self.checkpoint()
            stopped = self.coordinator.tasks.cancel(elsewhere['_id'], reason='character_stop', operator=True,
                                                     turn=ep['_id'])
            self.coordinator.collab(stopped, 'status', {'state': 'stopped', 'reason': reason})
            return {'task': stopped['_id'], 'state': stopped['state'], 'note': '已叫停。'}, False
        task = self._asked_about(ep, self._own_task(ep, task_id))
        reason = self._text(args, 'reason', 1000)
        self.checkpoint()
        if task['state'] not in ('READY', 'RUNNING'):
            return {'task': task['_id'], 'state': task['state'], 'note': '这件事已经不在进行中，不用叫停。'}, False
        stopped = self.coordinator.tasks.cancel(task['_id'], reason='character_stop', person_id=ep['person_id'],
                                                 turn=ep['_id'])
        self.coordinator.collab(stopped, 'status', {'state': 'stopped', 'reason': reason})
        return {'task': stopped['_id'], 'state': stopped['state'], 'note': '已叫停。'}, False

    # ── speech ──────────────────────────────────────────────────────
    # ── looking ─────────────────────────────────────────────────────
    def tool_read_image(self, ep, call_id, args):
        from .blobs import BlobStore
        from .vision import read_image_for_task
        from .access import origin_of_turn
        # 读到哪些对话、按路径读盘都看访问表（这一次的来路）；这一次自己的对话按它代表的那一处算（便条从外面叫起的，
        # 是便条来的那一处）；这一次没有任务目录。
        place = self._as_place(ep)
        scene = {k: place[k] for k in ('scene_id', 'scope_key', 'policy_epoch')}
        result = read_image_for_task(self.store, BlobStore(self.store), scene, self.store.config, args,
                                     route='character', offered=offered_pictures(self._fresh(ep)),
                                     origin=origin_of_turn(self.store, ep),
                                     by={'turn': ep['_id'], 'call': call_id, 'scope': ep['scope_key']})
        self.checkpoint()
        ref = str((args or {}).get('ref') or '')
        if ref:                                       # what she looked at this turn (a candidate is kept only after)
            fresh = self._fresh(ep)
            self.coordinator._update(fresh, looked=[*dict.fromkeys([*(fresh.get('looked') or []), ref])])
        if isinstance(result, dict) and result.get('sticker'):
            result['sticker_note'] = STICKER_LOOKED_NOTE
        return result, False

    def tool_received_file(self, ep, call_id, args):
        from . import received_files
        from .access import origin_of_turn
        place = self._as_place(ep)
        scene = {k: place[k] for k in ('scene_id', 'scope_key', 'policy_epoch')}
        return received_files.run(self.store, scene, self.store.config, args, persona=ep['persona'],
                                  origin=origin_of_turn(self.store, ep), ready=self.checkpoint,
                                  by={'turn': ep['_id'], 'call': call_id, 'scope': ep['scope_key']}), False

    def tool_sticker(self, ep, call_id, args):
        from . import stickers
        from .blobs import BlobStore
        op = args.get('op')
        if op == 'keep' and args.get('candidate'):
            return stickers.keep_candidate(self.store, self._fresh(ep), ep['persona'], args, ready=self.checkpoint), False
        if op == 'keep':
            return stickers.keep(self.store, BlobStore(self.store), ep, ep['persona'], args, self.store.config,
                                 ready=self.checkpoint), False
        if op == 'drop':
            return stickers.drop(self.store, ep['persona'], args.get('name'), ready=self.checkpoint), False
        if op == 'rename':
            return stickers.rename(self.store, ep['persona'], args.get('name'), args.get('new_name'), args.get('when'),
                                   ready=self.checkpoint), False
        if op == 'remember':
            return stickers.remember(self.store, self._fresh(ep), ep['persona'], args, self.store.config,
                                     ready=self.checkpoint), False
        if op == 'pool':
            listing = stickers.pool_listing(self.store, clock.now())
            self.checkpoint()
            fresh = self._fresh(ep)
            self.coordinator._update(fresh, pool_listed=[*dict.fromkeys([*(fresh.get('pool_listed') or []),
                                                                         *(item['candidate'] for item in listing['items'])])])
            return listing, False
        if op == 'shelf':
            # At home the shelf is listed only in the turns that tidy it; any other turn asks for it here.
            listed = stickers.block(self.store, ep['persona'],
                                    scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']},
                                    at_home=self._place(ep) == visibility.OWNER_PRIVATE)
            self.checkpoint()
            if not listed:
                return {'items': [], 'note': '架子是空的。'}, False
            # What it lists she may look at with read_image, as what pool lists (stickers.candidate_ids).
            fresh = self._fresh(ep)
            self.coordinator._update(fresh, pool_listed=[*dict.fromkeys([*(fresh.get('pool_listed') or []),
                                                                         *(item['ref'] for item in listed['items'] if item.get('ref'))])])
            return listed, False
        raise Refused('do 是 keep、drop、rename、remember、pool 或 shelf%s。' % _given(args, 'op'), ['ARGS_ENUM'])

    # ── her own records ─────────────────────────────────────────────
    def _group_named(self, ep, name):
        """The group a home turn names, as her review names places; refused with the names there are."""
        from . import places
        found, code = places.group_named(self.store, ep['persona'], name)
        if code:
            raise Refused(places.group_refusal(self.store, ep['persona'], name, code, 'group', '写不了'), [code])
        return found

    def tool_write_document(self, ep, call_id, args):
        from .render import budget_gate
        item = {k: v for k, v in args.items() if k != 'body' and v is not None}
        cls = self._cls(ep)
        docs, said = DocumentStore(self.store, ep['persona']), None
        if not isinstance(item.get('doc'), str) or not item['doc']:
            item, said = self._infer_doc(ep, docs, item, cls)
            if not item.get('doc'):
                self.checkpoint()                    # nothing below can be judged without the document
        group = item.pop('group', None)
        if item['doc'] == 'group_notes' and group not in (None, '') and self._home_reach(ep):
            # At home: a group's notes by the group's name (ADR-135 landing 9).
            from .group_admin import notes_slug
            item = {**item, 'doc': notes_slug(self._group_named(ep, group))}
        if item['doc'] == 'group_notes':
            from .group_admin import notes_slug
            scene = scene_records.get(self.store, ep['scene_id'], fields=['kind'])
            if (scene or {}).get('kind') != 'group' or item.get('op') not in group_note_ops():
                raise Denied('GROUP_NOTES_ONLY_IN_ITS_GROUP: ' + ('这里不是群' if (scene or {}).get('kind') != 'group'
                                                                  else 'do「%s」不行' % echoed(item.get('op'))))
            item = {**item, 'doc': notes_slug(ep['scene_id'])}
        if item['doc'].startswith('group:'):
            # A group's notes are read in that group: always public. She may tuck a section away (on_demand); a home
            # turn may write them by their name.
            if item.get('op') not in group_note_ops():
                raise Denied('GROUP_NOTES_ONLY_IN_ITS_GROUP: do「%s」不行' % echoed(item.get('op')))
            item = {k: v for k, v in item.items() if k != 'kind'}    # a group's notes are notes, whatever kind says
            item = {**item, 'visibility': 'public'}
            if item['op'] == 'append_section' or 'inject' in item:
                item['inject'] = item['inject'] if item.get('inject') in ('always', 'on_demand') else 'always'
        if 'pin' in item and not item['doc'].startswith('group:'):
            self._found('pin 只用于群笔记（doc=group_notes）：别的文档没有折叠，置顶不起作用。', 'PIN_ONLY_IN_GROUP_NOTES')
        elif 'pin' in item and not isinstance(item['pin'], bool) and 'pin' not in self.flagged:
            self._found('pin 写 yes 或 no%s。' % _given(item, 'pin'), 'PIN_YES_NO')
        slug = item['doc']
        base, before = docs.read(slug)
        if isinstance(item.get('sid'), str):
            # The section as she named it (id, heading, or a heading's spelling only it has) becomes its id once,
            # so every check below reads the same section; an unknown name stays and is refused with the ids.
            from .documents import named_section
            named = named_section((before or {}).get('sections') or [], item['sid'])
            if named:
                item = {**item, 'sid': named['sid']}
        mutation_id = f"{ep['_id']}:write:{call_id}"
        from . import carried, memory_tiers
        item.pop('anchor', None)                 # the line an item rests on is set by the program and never by her
        for field, allowed in (('nature', memory_tiers.NATURES), ('from', memory_tiers.SOURCES)):
            if item.get(field) is not None and item[field] not in allowed and field not in self.flagged:
                self._found('%s 写 %s 之一%s。' % (field, '、'.join(allowed), _given(item, field)), 'ENUM_' + field.upper())
        item, source = self._anchored(ep, item)
        if item.get('op') == 'let_go':
            self.checkpoint()
            return self._let_go(ep, slug, item.get('sid'), before), False
        if item.get('nature') or item.get('from'):
            unsigned = memory_tiers.signing(memory_tiers.Tiers(self.store, ep['persona']).item(slug, item.get('sid'))
                                            if item.get('sid') else None, item, args.get('body'))
            if unsigned:
                self._found(unsigned, 'JUDGMENT_NOT_FACT')
        kept_away = None
        if item.get('op') == 'set_tags' and item.get('inject') == 'always' and item.get('sid'):
            # A tag never carries an item back (no pin, owner 2026-10-13), so the tag is not written either: the
            # document never says always while the item sits at hand or put away (her finding, 2026-10-21).
            row = memory_tiers.Tiers(self.store, ep['persona']).item(slug, item['sid'])
            if row and row['place'] != memory_tiers.CARRIED:
                item = {k: v for k, v in item.items() if k != 'inject'}
                kept_away = 'when_shown 没改。' + memory_tiers.NOT_BACK % row['place']
                if not any(field in item for field in ('visibility', 'tags', 'pin')) and not memory_tiers.declared_nature(item):
                    return {'doc': slug, 'op': 'set_tags', 'sid': item['sid'], 'note': kept_away}, False
        if (item.get('op') == 'set_tags' and memory_tiers.declared_nature(item)
                and not any(field in item for field in ('visibility', 'inject', 'tags', 'pin'))):
            # Only what an item is, or where it came from: kept beside it; the document is not written.
            from .documents import missing_section, named_section
            listed = (before or {}).get('sections') or []
            found = named_section(listed, item.get('sid'))
            if not found:
                self._found(words(DocumentError('DOC_SECTION_NOT_FOUND', missing_section(slug, item.get('sid'), listed))),
                            'DOC_SECTION_NOT_FOUND')
            self.checkpoint()
            item = {**item, 'sid': found['sid']}
            memory_tiers.Tiers(self.store, ep['persona']).written(slug, item, before, before, scene_id=ep['scene_id'])
            return {'doc': slug, 'op': 'set_tags', 'sid': item['sid'], 'note': '记下了：%s。'
                    % '、'.join(filter(None, (memory_tiers.declared_nature(item).get('nature'), item.get('from')))),
                    **({'source': source} if source else {}), **({'doc_note': said} if said else {}),
                    **({'place': kept_away} if kept_away else {})}, False
        self._text({'reason': item.get('reason')}, 'reason', 2000)       # her reason is prose: aim 1,600, line 2,000
        if item.get('op') == 'adopt_seed':
            self.checkpoint()
            kind, text = _seed_text(self.store, slug)
            if text is None:
                seeds = [seed.get('slug') for seed in (self.store.config.get('persona_contribution') or {}).get('seeds', [])]
                raise DocumentError('DOC_SEED_NOT_FOUND', '「%s」没有种子；有种子的文档：%s'
                                    % (echoed(slug), '、'.join(filter(None, seeds)) or '（人格包没带种子）'))
            # Adopting a seed is her act, though its text is the package's: a place it leaves over waits for her choice.
            gate = budget_gate(self.store, ep['persona'], refuse=False)
            outcome = docs.adopt_seed(slug, kind, text, base_revision_id=base, author='character',
                                      mutation_id=mutation_id, reason=item.get('reason') or 'adopt package seed',
                                      budget=gate)
            if outcome['state'] != 'unchanged':
                # ADR-117 B3: the seed's new sections have their tier rows now, placed from their inject.
                memory_tiers.Tiers(self.store, ep['persona']).written(slug, {'op': 'adopt_seed'}, before,
                                                                      docs.read(slug)[1], over=gate.planned)
            return {'doc': slug, 'op': 'adopt_seed', **{k: v for k, v in outcome.items() if k != 'revision'}}, False
        body = args.get('body') if item.get('op') in WRITE_STAGE_OPS else None
        # ADR-117 L3: her write is not refused for her identity's length; a place it leaves over waits for her choice.
        gate = budget_gate(self.store, ep['persona'], refuse=False)
        for error in docs.problems(slug, item, body, budget=gate):
            self._found(words(error), code_of(error))
        self.checkpoint()
        had = next((s for s in (before or {}).get('sections') or [] if s['sid'] == item.get('sid')), None)
        laid = carried.laid_out(self.store, ep['persona']) if had and slug in carried.IDENTITY else None
        revision = docs.apply(slug, item, body, base_revision_id=base, author='character', mutation_id=mutation_id,
                              budget=gate)
        result = {'doc': slug, 'op': item['op'], 'revision_id': revision['_id'], 'sid': item.get('sid'),
                  'heading': item.get('heading'), 'note': '已写下。', **({'source': source} if source else {}),
                  **({'doc_note': said} if said else {})}
        after = docs.read(slug)[1]
        sections = (after or {}).get('sections', [])
        felt = any(call.get('tool') == 'feel' for call in (self._fresh(ep).get('tool_calls') or {}).values())
        tiers = memory_tiers.Tiers(self.store, ep['persona'])
        moves = tiers.written(slug, item, before, after, scene_id=ep['scene_id'], felt=felt, before_revision=base,
                              over=gate.planned)

        if moves:
            result['moved'] = [memory_tiers.told(move) for move in moves]
        placed = memory_tiers.Tiers(self.store, ep['persona']).item(slug, result['sid']) if result['sid'] else None
        if item.get('inject') == 'always' and placed and placed['place'] != memory_tiers.CARRIED:
            result['place'] = memory_tiers.NOT_BACK % placed['place']
        if kept_away:
            result['place'] = kept_away
        pilot = getattr(self.coordinator.context, 'pilot', None)
        if pilot is not None:
            pilot.synced_at = 0.0            # her item index reads the new heading and tags at its next turn
        if item['op'] == 'append_section' and sections:
            result['sid'] = sections[-1]['sid']          # the new section's sid, for a later replace or set_tags
        written = next((s for s in sections if s['sid'] == result['sid']), None) if result['sid'] else None
        if written:
            # What the section is now, tags included: she checks a place tag took, not just that the write did; and what
            # this write changed of that, as it was before.
            result['now'] = self._seen_as(slug, written)
            was = self._seen_as(slug, had) if had else {}
            if any(was[field] != result['now'][field] for field in was):
                result['was'] = {field: value for field, value in was.items() if value != result['now'][field]}
            self._carried_lines(ep, slug, written, result, laid)
            from . import key_words
            tags = key_words.tag_keys(item.get('tags'))
            if tags:
                # ADR-097: a tag brings the section back where it is said; how often it is said here.
                lines = memory_tiers.Tiers(self.store, ep['persona']).place_lines(ep['scene_id'])
                result['tags_here'] = [key_words.tag_here(tag, lines) for tag in tags]
            if 'pin' in item:
                from .context_budget import NOTE_CHARS, PIN_NOTE, UNPIN_NOTE
                result['pin'] = (PIN_NOTE % (NOTE_CHARS['group_notes'], memory_tiers.CAPS['group_notes'])
                                 if item['pin'] is True else UNPIN_NOTE)
        return result, False

    DOC_FROM_SECTION = '没写 doc：按 section 当作 %s 写了'

    def _infer_doc(self, ep, docs, item, cls):
        """The document a write without `doc` means (ADR-108 D4d): where only a group's notes can be written, those; at home
        the one document she may write that has a section of the name she gave. Otherwise a problem listing the
        candidates. Returns (item, what to tell her)."""
        from .documents import named_section
        scene = scene_records.get(self.store, ep['scene_id'], fields=['kind'])
        if cls != visibility.OWNER_PRIVATE:
            if (scene or {}).get('kind') == 'group':
                return {**item, 'doc': 'group_notes'}, self.DOC_FROM_SECTION % 'group_notes'
            self._found('doc 要写文档名，如 persona、voice、group_notes。', 'DOC_NAME_NEEDED')
            return item, None
        wanted = item.get('sid')
        names = [slug for slug in docs.slugs() if not slug.startswith(('group:', 'dossier:'))]
        holding = [slug for slug in names
                   if wanted and named_section((docs.read(slug)[1] or {}).get('sections') or [], wanted)]
        if len(holding) == 1:
            return {**item, 'doc': holding[0]}, self.DOC_FROM_SECTION % holding[0]
        if len(holding) > 1:
            text = '没写 doc，「%s」这一节不止一份文档有：%s。写上 doc。' % (str(wanted)[:40], '、'.join('%s#%s' % (slug, wanted) for slug in holding))
        else:
            said = '没写 doc%s；你能写的文档：' % ('，也没有哪份文档有「%s」这一节' % str(wanted)[:40] if wanted else '')
            text = said + ('、'.join(names) or '（还没有）') + '。'
            short = said + ('、'.join(names[:self.SHORT_LIST]) + ('…（还有 %d 个）' % (len(names) - self.SHORT_LIST) if len(names) > self.SHORT_LIST else '')
                            or '（还没有）') + '。'
            self._found(text, 'DOC_NAME_NEEDED', short)
            return item, None
        self._found(text, 'DOC_NAME_NEEDED')
        return item, None

    # ADR-108 D2: what a result says about the line a claim rests on.
    SOURCE_NOTED = '记成「%s」，出自 %s'
    SOURCE_CHANGED = '你写的 from 是「%s」，那一行是%s说的，按那一行改了'
    SOURCE_NOT_USED = 'line 没用上：from 是「%s」，不是别人或主人说的话'
    SOURCE_MINE = '记成「%s」：%s'
    SOURCE_LATER = '；找到那一行以后，用 do=set_tags 写 section、from 和 line，补上出处，不用改正文'
    SOURCE_NOT_A_FACT = '也没有记成事实：你自己的判断要等别人印证才算事实'
    SOURCE_WRITTEN_BY_HER = '那一行是你自己说的'
    SOURCE_WITHOUT_LINE = '没有指到哪一行'

    def _anchored(self, ep, item):
        """`_resolve`, and what it decided, structured, for the call's audit row (`report`: what she asked, what was recorded,
        whether it rests on a line), so the acceptance counts it by field and not by wording (ADR-108 D4c)."""
        asked, named = item.get('from'), item.get('line') is not None
        out, note = self._resolve(ep, item)
        if asked is not None or named:
            self.__dict__['report'] = {'asked': asked, 'line_named': named, 'recorded': out.get('from'),
                                       'anchored': 'anchor' in out}
        return out, note

    def _resolve(self, ep, item):
        """(item, what to tell her): a claim that someone said something rests on the line that said it, resolved in this
        conversation (ADR-108 D2). With `line` the program sets `from` itself: 主人定的 for the owner's line, 别人说的 for
        another person's, and the item remembers the line (`item['anchor']`). 别人说的 or 主人定的 without a line, or a line
        that is not one, is recorded as her own judgment and the result says so; 查过的 and 我自己的判断 stand as she
        wrote them. A line of hers or one the program wrote is nobody's word."""
        from . import memory_tiers
        from .config import character_id
        from .people import People
        from .ingress import PROGRAM_AUTHOR
        from . import scene_links
        item = {key: value for key, value in item.items() if key != 'anchor'}
        line, given = item.pop('line', None), item.get('from')
        if given is not None and given not in memory_tiers.OTHERS_SAID:
            return item, (self.SOURCE_NOT_USED % given if line is not None else None)
        if line is None:
            if given is None:
                return item, None
            kept = memory_tiers.Tiers(self.store, ep['persona']).item(item.get('doc'), item.get('sid')) if item.get('sid') else None
            if kept and kept.get('line') and kept.get('from') == given:
                return item, None                       # restated beside a line it already rests on: it stays
            return self._hers(item, self.SOURCE_WITHOUT_LINE)
        scene = scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']}
        people = People(self.store, ep['persona'])
        row, why = people.line_of(scene, ep['_id'], line)
        if row is None:
            return self._hers(item, why)
        author = row.get('author')
        if row.get('direction') == 'outbound' or author == character_id(self.store.config):
            return self._hers(item, self.SOURCE_WRITTEN_BY_HER, later=False)
        if author == PROGRAM_AUTHOR:
            return self._hers(item, '那一行是程序写的，不是谁说的话', later=False)
        owner = visibility.owner_id(self.store.config)
        said = (memory_tiers.OTHERS_SAID[1] if owner and scene_links.canonical_person_id(self.store.config, self.store, author)
                == owner else memory_tiers.OTHERS_SAID[0])
        note = self.SOURCE_NOTED % (said, people.pointed(scene, row))
        if given is not None and given != said:
            note += '；' + self.SOURCE_CHANGED % (given, '主人' if said == memory_tiers.OTHERS_SAID[1] else '别人')
        return {**item, 'from': said, 'anchor': {'scene': ep['scene_id'], 'seq': row['scene_seq']}}, note

    def _hers(self, item, why, later=True):
        """The write recorded as her own judgment, which goes through (ADR-108 D2): a nature she gave as fact is dropped with
        it, because her own judgment is a fact only once someone confirms it (memory_tiers.signing)."""
        from . import memory_tiers
        hers = memory_tiers.OWN_JUDGMENT
        note = self.SOURCE_MINE % (hers, why) + (self.SOURCE_LATER if later else '')
        if item.get('nature') == memory_tiers.FACT:
            item = {key: value for key, value in item.items() if key != 'nature'}
            note += '；' + self.SOURCE_NOT_A_FACT
        return {**item, 'from': hers}, note

    def _seen_as(self, slug, section):
        """A section's tags and where it can be read. A group's notes are read in that group only, whatever their tags."""
        from . import carried
        return {'visibility': section['visibility'], 'inject': section['inject'], 'tags': section.get('tags') or [],
                **({} if slug.startswith('group:') else {'places': carried.readers(self.store.config, section)})}

    def _carried_lines(self, ep, slug, section, result, before=None):
        """ADR-096: a write to her identity, or a let_go, says the section's weight, each place's room and what the change
        did to it (`before`: `carried.laid_out` before it), in exact numbers; a section whose `inject` and tier differ
        says both."""
        from . import carried
        room = carried.room_line(self.store, ep['persona'], slug, section, before)
        if room:
            result['room'] = room
        tier = carried.tier_line(self.store, ep['persona'], slug, section)
        if tier and 'place' not in result:
            result['tier'] = tier

    def _let_go(self, ep, slug, sid, content):
        """ADR-062: her let_go of one item: one place down now; nothing of its text changes."""
        from . import memory_tiers
        from .documents import missing_section, named_section
        listed = (content or {}).get('sections') or []
        found = named_section(listed, sid) if isinstance(sid, str) else None
        if not found:
            raise DocumentError('DOC_SECTION_NOT_FOUND', missing_section(slug, sid, listed))
        sid = found['sid']
        tiers = memory_tiers.Tiers(self.store, ep['persona'])
        from . import carried
        before = carried.laid_out(self.store, ep['persona']) if slug in carried.IDENTITY else None
        move = tiers.let_go(slug, sid, scene_id=ep['scene_id'])
        result = {'doc': slug, 'op': 'let_go', 'sid': sid,
                  'note': memory_tiers.told(move) if move else '它已经收着了，再放就没有更下面的地方了；什么都没改。'}
        self._carried_lines(ep, slug, found, result, before)
        return result

    def tool_understand_person(self, ep, call_id, args):
        from .memory import MemoryService
        from .queue import database_effects_lock
        from .tasks import require_current_feedback
        body = self._text(args, 'body', SINGLE_BODY_CHARS)
        short = self._text(args, 'short', 20000)      # a guard only: a long short is kept and the result says so
        layer = args.get('layer')
        if layer not in ('person', 'here'):
            raise Refused('layer 要写 person（人那层，哪儿都看得到）或 here（这里那层，只在这个对话里）%s。'
                          '拿不准就问自己：这条换个群还成立吗，成立是 person，不成立是 here' % _given(args, 'layer'),
                          ['UNDERSTANDING_LAYER_REQUIRED'])
        scene = scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']}
        group = scene.get('kind') == 'group'
        if group and turn_kind(ep) == 'visit' and not args.get('person'):
            raise Refused('串门时要写 person：照抄你要写的那个人的标签。', ['ARGS_MISSING'])
        try:
            person_id = _understanding.resolve(self.store, ep, scene, args.get('person'), ep['persona'])
        except _understanding.Unknown as exc:
            raise Refused(str(exc), ['PERSON_UNKNOWN'])
        own = person_id == ep['person_id']
        # Once per person and layer a turn, said before anything asks her to read again.
        field = ('understanding_update' if layer == 'here' else 'person_understanding_update') if own else None
        words = '这里那层' if layer == 'here' else '人那层'
        done = (ep.get(field) or {}) if own else ((ep.get('understanding_writes') or {}).get(layer + '|' + person_id) or {})
        if done.get('state') == 'COMMITTED':
            raise Refused('这一次已经写过一次这个人的%s了，每人每层每次只写一次；还有要补的，下次再写。' % words, ['UNDERSTANDING_ONCE_A_TURN'])
        seen = (ep.get('understanding_seen') or {}).get(person_id)
        if group or not own:
            # ADR-082: in a group the layers are not in the turn; a write is against what a recall showed this turn.
            if seen is None:
                person, here = _understanding.layers(self.store, scene, person_id)
                existing = person if layer == 'person' else here
                if existing:
                    view, shown = _understanding.read(self.store, scene, person_id)
                    ep = self._fresh(ep)
                    self.coordinator._update(ep, understanding_seen={**(ep.get('understanding_seen') or {}),
                                                                     person_id: shown})
                    current = view['person'] if layer == 'person' else view['here']
                    raise Refused('这一次还没读过这个人现在的%s，不能直接改写（content 要写完整的新正文，或者写「不更新」只换 short）。'
                                  '这个人现在的这一层：%s　照这份改，再写一次。'
                                  % ('人那层' if layer == 'person' else '这里那层', json.dumps(current, ensure_ascii=False)),
                                  ['UNDERSTANDING_NOT_READ'])
                seen = _understanding.pins(person, here)
            base = seen
        else:
            if not ((ep.get('context') or {}).get('understanding_update_from_program') or {}).get('available'):
                raise Denied('UNDERSTANDING_UPDATE_NOT_AVAILABLE')
            base = None
        self.checkpoint()
        mutation = ep['_id'] + (':understanding' if layer == 'here' else ':understanding:person') + ('' if own else ':' + person_id)
        from .records import heads as head_records
        saved = head_records.by_mutation(self.store, mutation, ['_id', 'content'])
        if saved:
            # Saved before this turn was interrupted: once per episode, person and layer, never a second revision.
            update = {'state': 'COMMITTED', 'accepted_revision': saved['_id']}
            self._record_write(ep, own, field, layer, person_id, update)
            kept = (saved.get('content') or {}).get('body')
            return {'state': 'COMMITTED', **({'chars': _understanding.length(kept)} if kept else {}),
                    'note': '这次中断前已经保存过%s。' % words}, False
        with database_effects_lock(self.store.name):
            require_current_feedback(self.store, ep)
            update = MemoryService(self.store).commit_understanding(self._fresh(ep), body, layer, person_id=person_id,
                                                                    short=short, base=base)
        self._record_write(ep, own, field, layer, person_id, update)
        result = {k: update.get(k) for k in ('state', 'reason') if update.get(k)}
        if update.get('state') == 'COMMITTED':
            # The layer as it now stands (with 「不更新」 the text kept), against the most it holds: always, as a fact.
            result['chars'] = _understanding.length(update.get('body') or body)
        if len(short) > _understanding.SHORT_CHARS:
            # Kept whatever its length (her rule for think, 2026-10-14): only this result says it.
            result['short'] = 'short 超了 %d 字，下次短些。' % (len(short) - _understanding.SHORT_CHARS)
        if update.get('state') == 'NOT_COMMITTED':
            result['note'] = UNDERSTANDING_NOT_SAVED.get(str(update.get('reason')).split(':', 1)[0],
                                                         '这次理解没存上（不是你的错）；重试也一样，下次再更新。')
        return result, False

    def _record_write(self, ep, own, field, layer, person_id, update):
        ep = self._fresh(ep)
        if own:
            self.coordinator._update(ep, **{field: update})
        else:
            self.coordinator._update(ep, understanding_writes={**(ep.get('understanding_writes') or {}),
                                                               layer + '|' + person_id: update})

    def _mute(self, ep, scene, on, hours):
        """ADR-052: a group muted for a while: it rests, and she neither speaks first there nor visits."""
        from . import focus, switches
        from .people import People
        if scene.get('kind') != 'group':
            raise Refused('只有群能静音。', ['MUTE_NOT_GROUP'])
        if on and focus.admin_here(self.store, scene, ep.get('persona')):
            raise Refused('你在这个群是管理员，它一直常驻（管理员要看得见群里的事），静音不了。', ['GROUP_ADMIN_ALWAYS_ON'])
        label = People(self.store, ep.get('persona')).scene_title(scene)
        if on:
            row = switches.set_switch(self.store, ep, 'mute', label=label, scene_id=scene['_id'], hours=hours,
                                      ready=self.checkpoint)
            result = {'done': '%s静音了：只有叫到你才会醒，你不先开口、不去' % label, **switches.ends(row), 'id': row['_id']}
        else:
            row = switches.muted(self.store, scene['_id'])
            if not row:
                return {'unchanged': '%s本来就没静音。' % label}
            switches.clear(self.store, ep, row['_id'], ready=self.checkpoint)
            result = {'done': '%s不再静音，回到%s' % (label, '常驻' if focus.active(self.store, scene, ep.get('persona'))
                                                       else '歇着')}
        if focus._changed:
            try:
                focus._changed(scene['_id'])
            except Exception:                    # the title catches up at the next start; her choice stands
                pass
        return result

    def _block(self, ep, hours, person=None):
        """ADR-052: block someone in this conversation, outside home only and never anyone from home: the person named
        (a label, #number or name, resolved as watch on), else the account speaking to her."""
        from . import switches
        from .config import refs_usable
        from .people import People
        if self._place(ep) == visibility.OWNER_PRIVATE:
            raise Refused('家里的人屏蔽不了：watch 的 block 只在家外的对话里用。', ['BLOCK_HOME'])
        scene = scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']}
        people = People(self.store, ep.get('persona'))
        if person:
            found = people.resolve(scene, person)
            if len(found) != 1:
                usable = [people.copyable(scene, doc) for doc in sorted(people.ensure_roster(scene).values(),
                                                              key=lambda doc: str(doc.get('seen_at') or ''), reverse=True)
                          if doc.get('person') != people.self_id and people.person(doc.get('person')) != people.owner]
                raise Refused(('「%s」对得上不止一个人：%s。' % (echoed(person), '、'.join(people.label(d) for d in found[:5])) if found
                               else '这个对话里没有「%s」。' % echoed(person)) + refs_usable(usable),
                               ['PERSON_AMBIGUOUS' if found else 'PERSON_UNKNOWN'])
            target, label = found[0]['person'], people.label(found[0])
        else:
            target, label = ep['person_id'], people.speaker(scene, ep['person_id'])
        row = switches.set_switch(self.store, ep, 'block', label=label, person_id=target, hours=hours, ready=self.checkpoint)
        return {'done': '屏蔽了%s：这个人的话照存，但哪儿都不叫你' % label, **switches.ends(row), 'id': row['_id']}

    def _switch_policy(self, ep, key, args, reason):
        """ADR-052: tools off in one conversation, or an early end to any switch."""
        from . import places, switches
        if key == 'switch_off':
            row = switches.clear(self.store, ep, args.get('value'), ready=self.checkpoint)
            return {'done': '这个开关关了：%s' % switches.WORDS[row['kind']] + '：' + row['label']}
        place = self._text(args, 'place', 40)
        found = places.find(self.store.config, place, self.store)
        shared = None if found else places.shared_name(self.store, ep['persona'], place, 'place', '关不了它的工具')
        if shared:
            raise Refused(shared, ['GROUP_AMBIGUOUS'])
        if not found:
            raise Refused('没有「%s」这个地方；place 写能去的地方或 group_focus 的 list 里一处的名字（或它的 place）。'
                          % echoed(place), ['PLACE_UNKNOWN'])
        tools = args.get('value')
        if not isinstance(tools, list) or not all(isinstance(t, str) for t in tools):
            raise Refused('tools_off 的 value 是工具名的列表（比如 ["sticker", "delegate"]）；空列表就是全部恢复。', ['ARGS_TYPE'])
        unknown = [t for t in tools if t not in TOOLS or t in switches.KEEP]
        if unknown:
            raise Refused('这些关不了：%s（不是工具，或是一次离不了的 think、recall、end_turn）。'
                          % '、'.join(echoed(name) for name in unknown),
                          ['SWITCH_NOT_A_TOOL'])
        scene = scene_records.get(self.store, found[0]) or {'_id': found[0]}
        from .people import People
        label = People(self.store, ep.get('persona')).scene_title(scene)
        current = switches.on(self.store, kind='tools_off', scene_id=found[0])
        if not tools:
            self.checkpoint()
            for row in current:
                switches.clear(self.store, ep, row['_id'])
            return {'done': '%s的工具都恢复了' % label}
        row = switches.set_switch(self.store, ep, 'tools_off', label=label, scene_id=found[0], tools=tools,
                                  hours=args.get('hours'), why=cut(reason, 200), ready=self.checkpoint)
        return {'done': '%s里关了：%s' % (label, '、'.join(row['tools'])), **switches.ends(row), 'id': row['_id']}

    def tool_set_policy(self, ep, call_id, args):
        from .policy import PolicyStore
        from .render import model_and_policy
        if self._cls(ep) != visibility.OWNER_PRIVATE:
            raise Denied('POLICY_SET_REQUIRES_OWNER_PRIVATE')
        key = self._text(args, 'key', 200)
        reason = self._text(args, 'reason', 2000)
        if key in ('tools_off', 'switch_off'):
            return self._switch_policy(ep, key, args, reason), False
        from . import dice
        table = None
        if key in dice.KEYS.values() and args.get('value') is not None:
            try:
                table = dice.words(dice.parse(args.get('value')))
            except ValueError as exc:
                raise Refused(str(exc), ['POLICY_VALUE_INVALID']) from None
        if 'value' not in args:
            raise Refused('要写 value：这个参数的新值（类型照它的声明，比如整数、true/false）。', ['ARGS_MISSING'])
        from .persona_model import source_of
        model, _ = model_and_policy(self.store, ep['persona'])
        policy = PolicyStore(self.store, ep['persona'], model)
        spec_what = policy.validate([{'key': key, 'value': args['value'], 'what': cut(reason, 300)}])
        self.checkpoint()
        if args['value'] is None and key not in policy.params():
            now_value, source = source_of(model, key, policy.params())
            return {'key': key, 'done': POLICY_NOT_SET, 'now': now_value, 'from': source}, False
        from .persona_model import key_spec
        if key_spec(model, key) is None:                 # validate let only a stored retired key through
            stored = policy.params()[key].get('value')
            revision = policy.set([{'key': key, 'value': None, 'what': cut(reason, 300)}],
                                  base_revision_id=policy.read()[0], reason=reason, author='character',
                                  mutation_id=f"{ep['_id']}:policy_set:{call_id}", sources=[ep['source_event_id']])
            return {'key': key, 'done': POLICY_RETIRED % json.dumps(stored, ensure_ascii=False),
                    'revision_id': revision['_id']}, False
        what = ((model.get('policy_keys') or {}).get(key) or {}).get('what') or (spec_what[key] or {}).get('what') \
            or cut(reason, 300)
        revision = policy.set([{'key': key, 'value': args['value'], 'what': what}], base_revision_id=policy.read()[0],
                              reason=reason, author='character', mutation_id=f"{ep['_id']}:policy_set:{call_id}",
                              sources=[ep['source_event_id']])
        scheduler = self.coordinator.scheduler
        now_value, source = source_of(model, key, policy.params())
        result = {'key': key, 'value': args['value'], 'revision_id': revision['_id'], 'now': now_value, 'from': source,
                  **({'stored_table': table} if table else {})}      # the whole table, so a name left out shows as 0
        if scheduler and hasattr(scheduler, 'ensure_self_development') and key == 'self_development.every_min':
            # Her daytime interval moves the live plan at once (ADR-119 F14); the rhythm watch retries a failure.
            try:
                scheduler.ensure_self_development()
            except Exception as exc:
                from .faults import cause
                result['note'] = POLICY_NOT_RETIMED % cause(str(exc) or type(exc).__name__)
        if scheduler and hasattr(scheduler, 'ensure_presence') and key.startswith(('heartbeat.', 'rhythm.')):
            # A new rhythm takes effect through schedule_update, never delete + create.
            scheduler.ensure_presence()
            scheduler.ensure_settlement()
            if key == 'heartbeat.pause_min':
                from . import schedule_rules
                until = scheduler.pause_presence(args['value'])
                her = schedule_rules.her_zone(self.store.config)['tz']
                result['note'] = ('心跳会安静到 %s，然后自己恢复。' % schedule_rules.local_moment(her, until).strftime('%H:%M')
                                  if until else '心跳已经恢复。')
        return result, False

    def tool_feel(self, ep, call_id, args):
        from .affect import AffectLedger, kind_label
        from .render import model_and_policy
        ledger = AffectLedger(self.store, ep['persona'], *model_and_policy(self.store, ep['persona']))
        if not ledger.enabled:
            raise Refused('你没有情感账（affect 没开），feel 用不了；重试也一样。', ['AFFECT_OFF'])
        op, cls, key = args.get('op') or ('record' if args.get('kind') else None), self._cls(ep), 'feel:' + call_id
        fields = {k: v for k, v in args.items() if k in AFFECT_FIELDS and v is not None}
        # A feeling is recorded, settled or adopted as the place the turn acts for would: its people, its scope.
        place = self._as_place(ep)
        if fields.get('ref') is not None:
            # ADR-137 D1 (map G3): a line by its number or 这条, a memory that is a line by that line; ids as before.
            from .context import cited
            fields['ref'] = cited(place.get('context') or {}, fields['ref'])
        if op == 'record':
            fields, landed = self._feel_who(place, fields, ledger)
            for error in ledger.record_problems(place, fields):
                self._found(words(error), code_of(error))
            self.checkpoint()
            row = ledger.record(place, 0, fields, cls, key=key)
            return {'event_id': row['_id'], 'feeling': kind_label(ledger.model, row.get('kind')), 'landed': landed}, False
        if op in ('close', 'void'):
            event_id = self._text(args, 'event_id', 300)
            why = self._text(args, 'why', 500, required=op == 'void')
            self.checkpoint()
            ledger.amend(place, 0, {'op': op, 'event_id': event_id, **({'why': why} if why else {})}, cls, key=key)
            return {'op': op, 'event_id': event_id}, False
        if op == 'adopt':
            item = {'proposal_id': self._text(args, 'proposal_id', 300), 'decision': args.get('decision'),
                    'why': self._text(args, 'why', 300)}
            if item['decision'] not in ('accept', 'decline', 'edit'):
                self._found('对提案，do 是 accept、decline 或 edit%s。' % _given(args, 'decision'), 'FEEL_DECISION')
            elif item['decision'] == 'edit':
                if not isinstance(args.get('edit'), dict):
                    self._found('do=edit 时要写 edit：改成的样子（feeling、intensity、ref、why 这些字段）。', 'FEEL_EDIT_NEEDED')
                else:
                    item['edit'] = args['edit']
            self.checkpoint()
            row = ledger.adopt(place, 0, item, cls, key=key)
            return {'proposal_id': item['proposal_id'], 'decision': item['decision'],
                    'event_id': row['_id'] if row else None}, False
        self._found('do 是 record、close、void、accept、decline 或 edit%s；只记一笔心情时写 feeling 和 intensity 就行。' % _given(args, 'op'),
                    'FEEL_OP')
        self.checkpoint()

    def _feel_who(self, ep, fields, ledger):
        """ADR-086 D1: a feeling of a person kind lands with that person. `who` is resolved from the label she wrote;
        in a one-to-one conversation an unwritten `who` is the person there; in a group an unwritten one stays in
        the global mood (a guess would put false state on a real person). Returns (fields, where it landed)."""
        from .affect import kind_key, kind_label, person_kinds
        kind = kind_key(ledger.model, fields.get('kind'))
        scene = scene_records.get(self.store, ep['scene_id']) or {'_id': ep['scene_id']}
        if kind not in person_kinds(ledger.model):
            if fields.get('who'):
                self._found('「%s」不是对人的心情，不用写 who；去掉 who 再记。' % kind_label(ledger.model, kind), 'FEEL_WHO_NOT_NEEDED')
            return fields, '算进了你的心情'
        from .people import People
        people = People(self.store, ep['persona'])
        if fields.get('who'):
            found = people.resolve(scene, fields['who'])
            if len(found) != 1 or not found[0].get('person'):
                self._found('who「%s」%s；照抄这里对方的标签（如 [名字 #4]），或者不写。'
                            % (echoed(fields['who']), '对得上不止一个人' if len(found) > 1 else '不是这个对话里的人'), 'FEEL_WHO_UNKNOWN')
                return fields, ''
            return {**fields, 'who': found[0]['person']}, '记在了对%s的心情里' % people.label(found[0])
        if scene.get('kind') != 'group' and ep.get('person_id') and ep['person_id'] != people.self_id:
            return {**fields, 'who': ep['person_id']}, '记在了对%s的心情里' % people.speaker(scene, ep['person_id'])
        return {k: v for k, v in fields.items() if k != 'who'}, '没写对谁，算进了你的心情'

    def tool_plan(self, ep, call_id, args):
        from . import schedule_rules
        from .queue import database_effects_lock
        from .tasks import require_current_feedback
        c = self.coordinator
        if not c.scheduler:
            raise Refused('现在没有定时服务，安排不了（不是你的错）；重试也一样，要记着的事写进回话或文档。', ['SCHEDULER_UNAVAILABLE'])
        timing = {k: args[k] for k in ('after_seconds', 'every_seconds', 'at', 'clock') if args.get(k) is not None}
        op = args.get('op') or ('create' if args.get('intent') and timing and not args.get('plan_id') else None)
        inferred = not args.get('op') and op == 'create'
        planned = {row.get('_id'): row for row in (ep.get('context') or {}).get('plans_from_program') or []}
        moved = None

        # ADR-108 D4b: what can be found without touching a plan is found together, before anything is written.
        if op == 'create':
            self._text(args, 'intent', 1000, offer=False)
            self._plan_timing(ep, timing)
        elif op in ('update', 'cancel'):
            self._text(args, 'plan_id', 200)
            if op == 'update':
                if args.get('intent'):
                    self._text(args, 'intent', 1000, offer=False)
                if timing:
                    self._plan_timing(ep, timing)
        else:
            self._found('do 是 create、update 或 cancel%s；新建要写 intent 和一种计时，改或取消要写 plan_id。'
                        % _given(args, 'op'), 'PLAN_OP')
        self.checkpoint()

        def run(action):
            with database_effects_lock(self.store.name):
                require_current_feedback(self.store, ep)
                return action()
        # ADR-088 §4.2: from a turn a note from outside opened at home, a plan lives and fires where the note came from,
        # with that place's authority; only the plans this turn made there can be changed from it.
        outside = self._outside(ep)
        try:
            if op == 'create':
                spec = {'intent': self._text(args, 'intent', 1000, offer=False), **timing}
                where = None
                if outside is not None:
                    # It is made as in the turn that wrote the note, with that turn's person (who spoke there).
                    origin = self._as_place(ep)
                    where = {'scene_id': origin['scene_id'], 'person_id': origin['person_id']}
                elif args.get('line'):
                    # From home, a plan may fire in one of her peer lines (owner 2026-10-06): both ends are home.
                    from . import lines
                    wanted = self._text(args, 'line', 80)
                    where = next((item for item in lines.peer_lines(self.store) if item['label'] == wanted), None)
                    if not where:
                        raise Refused('没有这条线；照抄你的几条线里的 place。'
                                      + refs_usable(item['label'] for item in lines.peer_lines(self.store)),
                                      ['PEER_LINE_UNKNOWN'])
                plan = run(lambda: c.scheduler.create(ep, spec, plan_id='plan-' + sha(canonical([ep['_id'], call_id]))[:32],
                                                      where=where))
            elif op in ('update', 'cancel'):
                plan_id = self._text(args, 'plan_id', 200)
                # A plan made earlier in this turn is hers to change too, though the turn's list predates it.
                made = {(call.get('result') or {}).get('plan_id') for call in (ep.get('tool_calls') or {}).values()
                        if call.get('tool') == 'plan'}
                # Hers when listed or made this turn; the list shows a plan in words, so its state is read from the plan.
                row = (plan_id in made or plan_id in planned and outside is None) and plan_records.get(
                    self.store, plan_id)
                if not row and op == 'cancel' and self._home_reach(ep):
                    # At home: a plan of any of her conversations, cancelled as its own (ADR-135 landing 9).
                    anywhere = plan_records.get(self.store, plan_id)
                    if anywhere and anywhere.get('status') in ('CREATING', 'ACTIVE'):
                        row = anywhere
                if not row:
                    # Her list shows a few plans; one of this conversation's that it leaves out is still hers (ADR-054).
                    kept = plan_records.get(self.store, plan_id, scene=ep['scene_id'])
                    if kept and (kept.get('status') in ('CREATING', 'ACTIVE') or self._fired_here(ep, kept, op, timing)):
                        row = kept
                    elif kept:
                        raise Refused('「%s」已经%s了，改不了；要再安排就新建一条（do=create）。'
                                      % (echoed(plan_id), PLAN_ENDED.get(kept.get('status'), '跑完')), ['PLAN_ENDED'])
                    else:
                        usable = [*planned, *(made - {None})]
                        raise Refused('「%s」不在你的计划里，也不是这次刚建的；照列表原样抄 plan_id，'
                                      '或抄这次 plan 工具返回的 plan_id。%s' % (echoed(plan_id), refs_usable(usable)), ['PLAN_UNKNOWN'])
                from .schedule import RHYTHM_KINDS
                if row.get('kind') in RHYTHM_KINDS:
                    # Her rhythms belong to the program (ADR-012 §4.3): she tunes them, never cancels or retimes them here.
                    raise Refused(PLAN_RHYTHM % echoed(plan_id), ['PLAN_RHYTHM'])
                # A plan this turn made where the note came from is changed there, as that place's.
                there = ({**ep, 'scene_id': row['scene_id'], 'person_id': row['person_id'],
                          'policy_epoch': row['policy_epoch']}
                         if outside is not None or row['scene_id'] != ep['scene_id'] else ep)
                if op == 'cancel':
                    plan = run(lambda: c.scheduler.cancel(plan_id, there['scene_id'], there['person_id'],
                                                          there['policy_epoch']))
                elif self._fired_here(ep, row, op, timing):
                    # ADR-087 §4.4: a one-shot plan moved in the turn it fired stays fired; a new plan takes the timing
                    # (and the old intent when none is given), and the result names it.
                    spec = {'intent': self._text(args, 'intent', 1000, offer=False) if args.get('intent') else row['intent'], **timing}
                    plan = run(lambda: c.scheduler.create(there, spec, plan_id='plan-' + sha(canonical([ep['_id'], call_id]))[:32]))
                    moved = PLAN_MOVED_FIRED % (plan_id, plan['_id'])
                else:
                    if row.get('status') not in ('CREATING', 'ACTIVE'):
                        raise Refused('「%s」已经%s了，改期只对着还生效的；要再安排就新建一条（do=create）。'
                                      % (echoed(plan_id), PLAN_ENDED.get(row.get('status'), '跑完')), ['PLAN_ENDED'])
                    # The same length rule as create: refused with the cut offer, never by the scheduler's code.
                    spec = {**({'intent': self._text(args, 'intent', 1000, offer=False)} if args.get('intent') else {}),
                            **({'schedule': timing} if timing else {})}
                    plan = run(lambda: c.scheduler.update(there, plan_id, spec))
            else:
                raise Refused('do 是 create、update 或 cancel%s；新建要写 intent 和一种计时，改或取消要写 plan_id。'
                              % _given(args, 'op'), ['PLAN_OP'])
        except ValueError as exc:
            # 换算/校验类失败（时间已过、钟点不存在、形状不对）回给她自己改，带上现在的钟面。
            raise Refused(self._plan_not_made(ep, exc), [code_of(exc)]) from None
        there = outside and scene_records.get(self.store, plan.get('scene_id'))
        if there:
            from .people import People
            there = PLAN_THERE % People(self.store, ep['persona']).scene_title(there)
        shifted = schedule_rules.moved_note(plan, schedule_rules.her_zone(self.store.config))
        return {'plan_id': plan['_id'], 'status': plan['status'], 'scheduled_at': plan.get('scheduled_at'),
                'next_fire_at': plan.get('next_fire_at'),
                'plan_version': plan.get('plan_version', 1), **({'where': there} if there else {}),
                **({'note': '没写 do：有 intent 和计时、没有 plan_id，按新建（create）办了。'} if inferred else {}),
                **({'note': moved} if moved else {}), **({'clock_note': shifted} if shifted else {})}, False

    def _plan_not_made(self, ep, exc):
        """Why a plan was not made, in her words, with the clock face as it is now (the code stays in the record)."""
        from . import schedule_rules
        clock = schedule_rules.local_clock(schedule_rules.her_zone(self.store.config), schedule_rules.now_utc())
        return '没安排成：%s。现在是 %s（%s）。' % (words(exc).rstrip('。'), clock['now_local'], clock['weekday'])

    def _plan_timing(self, ep, timing):
        """A plan's timing, judged on its shape alone (schedule_rules.normalize_rule touches no record)."""
        from . import schedule_rules
        try:
            schedule_rules.normalize_rule(dict(timing))
        except ValueError as exc:
            self._found(self._plan_not_made(ep, exc), code_of(exc))

    def _fired_here(self, ep, plan, op, timing):
        """Whether this call moves a one-shot plan in the very turn it fired (ADR-087 §4.4)."""
        if op != 'update' or not timing or (plan or {}).get('status') != 'FIRED':
            return False
        source = message_records.get(self.store, 'in-' + ep['_id'], fields=['event.scheduled_plan_id']) or {}
        return (source.get('event') or {}).get('scheduled_plan_id') == plan['_id']

    def tool_group_action(self, ep, call_id, args):
        from . import group_admin
        item = {k: args[k] for k in ('kind', 'who', 'duration', 'line', 'reason') if args.get(k) is not None}
        if item.get('kind') in group_admin.ANSWERS:
            from . import notices
            if ep['scene_id'] != (self.store.config.get('chat') or {}).get('scene_id'):
                raise Denied('GROUP_ACTION_ANSWER_AT_HOME: accept 和 decline 只在家里回列出的请求；群里用 mute、unmute、recall、kick')
            return notices.answer(self.store, ep, item, key='group_action:' + call_id, ready=self.checkpoint), False
        return group_admin.queue(self.store, ep, 0, item, key='group_action:' + call_id, ready=self.checkpoint), False

    def tool_visit(self, ep, call_id, args):
        from . import places
        if turn_kind(ep) not in VISIT_FROM or self._cls(ep) != visibility.OWNER_PRIVATE:
            raise Refused('只有在家里的心跳或你自己定的计划到期时才能出门：想去就用 plan 定个时间。', ['VISIT_NOT_FROM_HERE'])
        from .persona_model import effective
        from .render import model_and_policy
        model, policy = model_and_policy(self.store, ep['persona'])
        per_beat = int(effective(model, 'heartbeat.visits_per_beat', policy) or 1)
        went = sum(1 for call in (ep.get('tool_calls') or {}).values() if call.get('tool') == 'visit' and 'result' in call)
        if went >= per_beat:
            raise Refused('这一拍已经出过 %d 次门了（heartbeat.visits_per_beat）；下一拍再去别处。' % went, ['VISITS_PER_BEAT'])
        place = self._text(args, 'place', 40)
        intent = args.get('intent')
        if intent not in places.VISIT_INTENTS:
            raise Refused('intent 是 %s 之一%s。' % ('、'.join(places.VISIT_INTENTS), _given(args, 'intent')), ['ARGS_ENUM'])
        topic = self._text(args, 'topic', places.TOPIC_CHARS, required=False)
        artifact = self._text(args, 'artifact_id', 200, required=False)
        if artifact and intent != 'share_picture':
            raise Refused('只有 intent=share_picture 才带 artifact_id。', ['VISIT_ARTIFACT_NOT_NEEDED'])
        if not self.coordinator.scheduler:
            raise Refused('现在没有定时服务，出不了门（不是你的错）；重试也一样。', ['SCHEDULER_UNAVAILABLE'])
        self.checkpoint()
        return self.coordinator.scheduler.visit(ep, place, intent, topic, artifact), False

    def tool_errand(self, ep, call_id, args):
        from .places import ERRAND_CHARS
        if self._place(ep) != visibility.OWNER_PRIVATE:
            raise Denied('ERRAND_ONLY_AT_HOME')
        if turn_kind(ep) not in ERRAND_FROM:
            raise Denied('ERRAND_ONLY_WHEN_ASKED')
        place = self._text(args, 'place', 40)
        request = self._text(args, 'request', ERRAND_CHARS, offer=False)
        artifact = self._text(args, 'artifact_id', 200, required=False)
        if not self.coordinator.scheduler:
            raise Refused('现在没有定时服务，办不了（不是你的错）；重试也一样。', ['SCHEDULER_UNAVAILABLE'])
        self.checkpoint()
        return self.coordinator.scheduler.errand(ep, call_id, place, request, bool(args.get('exactly')), artifact), False

    # ── notes between her conversations (ADR-018) ───────────────────
    def _note(self, ep, call_id, args, cls):
        from . import notes
        args = {**args, 'text': self._scrubbed(str(args.get('text') or ''))}     # never a credential value
        try:                                          # the note's own checks, with the rest (ADR-132 D2)
            notes.prepare(self.store, ep, cls, args, call_id)
        except notes.NoteRefused as exc:
            self.store.audit(ep['_id'], 'note.refused', {'code': exc.code, 'to': str(args.get('to') or '')[:40]},
                             ep['scope_key'])
            self._found(str(exc), exc.code)
        if not self.coordinator.scheduler:
            raise Refused('现在没有定时服务，便条送不出去（不是你的错）；重试也一样。', ['SCHEDULER_UNAVAILABLE'])
        self.checkpoint()
        try:
            return self.coordinator.scheduler.note(ep, cls, args, call_id), False
        except notes.NoteRefused as exc:
            self.store.audit(ep['_id'], 'note.refused', {'code': exc.code, 'to': str(args.get('to') or '')[:40]},
                             ep['scope_key'])
            raise Refused(str(exc), [exc.code]) from None

    def tool_note(self, ep, call_id, args):
        # Trust is the program's: from the conversation the note is written in (notes.trust_of), never from the call;
        # at home a turn a note from outside opened writes as from outside (ADR-088 §4.2).
        qid = args.get('question')
        if self._place(ep) == visibility.OWNER_PRIVATE and self._outside(ep) is None:
            if qid is not None:
                raise Refused('question 是在群里把问到的回答带回家用的；家里的便条不写它。', ['NOTE_QUESTION_AT_HOME'])
            return self._note(ep, call_id, args, visibility.OWNER_PRIVATE)
        if qid is not None:
            # ADR-061 step 2 (her answer a): a group's answer goes home in her words; the program adds who and where.
            from . import questions
            row = questions.get(self.store, str(qid), persona=ep['persona'])
            if not row or not any(s.get('kind') == 'group' and s.get('scene_id') == ep['scene_id'] for s in row['sources']):
                raise Refused('question 对不上你在这里问的问题：照抄你问过的问题里的 q-…', ['NOTE_QUESTION_UNKNOWN'])
            args = {**args, 'answers': row['_id']}
        return self._note(ep, call_id, {k: v for k, v in args.items() if k != 'question'}, visibility.PUBLIC)

    # ── her own peer lines (ADR-013 §6) ─────────────────────────────
    def tool_restart(self, ep, call_id, args):
        from . import restarts
        from .schedule_rules import her_zone
        desk = restarts.DESK
        if desk is None:
            raise Refused('这个宿主没有接重启请求的地方（不是正常起来的宿主）；要重启跟主人说。', ['RESTART_UNAVAILABLE'])
        # A restart is consequential: an argument it does not know is refused, never dropped (2026-10-10 her `at`
        # was silently ignored and the request fell back to an immediate quiet restart).
        unknown = sorted(set(args) - {'op', 'why', 'when'})
        if unknown:
            raise Refused('restart 不认识参数 %s：只收 do、why、when（时刻写在 when 里，如 when=23:55）；这次什么都没做。'
                          % '、'.join(unknown), ['ARGS_UNDECLARED'])
        desk.zone = her_zone(self.store.config)['name']
        op = args.get('op')
        if op == 'preview':
            return desk.preview(), False
        if op == 'cancel':
            self.checkpoint()
            had = desk.cancel()
            return {'cancelled': bool(had), 'note': '撤回了。' if had else '没有在等的重启请求。'}, False
        if op not in ('request', 'drill'):
            raise Refused('do 是 preview、request、drill 或 cancel%s。' % _given(args, 'op'), ['ARGS_ENUM'])
        why = self._text(args, 'why', 200)
        from .people import People
        where = People(self.store, ep['persona']).scene_title(scene_records.get(self.store, ep['scene_id']))
        self.checkpoint()
        try:
            pending = desk.request(why, args.get('when') or 'quiet', drill=op == 'drill', where=where)
        except PermissionError as exc:
            raise Refused(words(exc), [code_of(exc)])
        except ValueError as exc:
            raise Refused(words(exc), [code_of(exc)])
        when = {'now': '下一刻就停', 'quiet': '等没有在进行的对话、任务和排队消息（最多 30 分钟）'}.get(
            pending['when'], '到 %s 后再等安静' % pending['when'])
        replaced = pending.get('replaced')
        return {'queued': True, 'when': when, 'drill': pending['drill'],
                **({'replaced': '顶掉了原来排着的那个：' + restarts.waiting_words(replaced, restarts._zone(desk.zone))} if replaced else {}),
                'note': '交给监工了。排着的时候，你在家里的每一次都看得到它（重启的那一栏）；起来以后结果也在那里；'
                        '退回旧版本会马上叫你。'}, False

    def tool_peer_line(self, ep, call_id, args):
        from . import lines
        from .schedule_rules import her_zone
        wanted = self._text(args, 'line', 80)
        line = next((item for item in lines.peer_lines(self.store) if item['label'] == wanted), None)
        if not line:
            raise Refused('没有这条线；照抄你的几条线里的 place。'
                          + refs_usable(item['label'] for item in lines.peer_lines(self.store)), ['PEER_LINE_UNKNOWN'])
        op = args.get('op')
        if op not in ('open', 'close'):
            raise Refused('do 是 open 或 close%s。' % _given(args, 'op'), ['ARGS_ENUM'])
        if op == 'close' and args.get('close_for') not in lines.CLOSE_FOR:
            raise Refused('关的时候要选 close_for：%s%s。' % ('、'.join(lines.CLOSE_FOR), _given(args, 'close_for')),
                          ['ARGS_ENUM'])
        zone = her_zone(self.store.config)['name']
        self.checkpoint()
        lines.set_line(self.store, line['scene_id'], closed=op == 'close', choice=args.get('close_for'), zone=zone,
                       by='character:' + ep['_id'])
        return {'line': line['label'], 'state': lines.describe(lines.closed_until(self.store, line['scene_id']), zone)}, False

    # ── her improvement ideas (ADR-011 §6.2) ────────────────────────
    def tool_ideas_note(self, ep, call_id, args):
        idea = self._text(args, 'idea', IDEA_CHARS, offer=False)
        why = self._text(args, 'why', IDEA_CHARS)
        noted = [call for call in (ep.get('tool_calls') or {}).values()
                 if ability(call.get('tool'), call) == 'ideas.note' and 'result' in call]
        if len(noted) >= IDEAS_PER_TURN:
            self._found('这次已经记了 %d 条想法（上限 %d 条），先到这里；别的下次再记。' % (len(noted), IDEAS_PER_TURN),
                        'IDEAS_PER_TURN')
        self.checkpoint()
        row = note_idea(self.store, ep['persona'], idea, why, key=[ep['_id'], call_id],
                        source={'by': 'character', 'scene_id': ep['scene_id'], 'episode_id': ep['_id'],
                                'turn': turn_kind(ep)})
        return {'noted': row['_id'], 'note': '记下了。它会在你的自我改进时间里再拿出来，现在不用去改。'}, False

    def tool_private_words(self, ep, call_id, args):
        from . import private_words
        if args.get('op') == 'add':
            issue = private_words.problem(*(str(args.get(field) or '').strip() for field in ('category', 'word', 'why')))
            if issue:
                self._found(issue, 'PRIVATE_WORDS_REFUSED')
        if args.get('op') in ('add', 'remove'):
            self.checkpoint()                         # the list is written next
        try:
            return private_words.run(args, home=self._cls(ep) == visibility.OWNER_PRIVATE), False
        except private_words.PrivateWordsError as exc:
            raise Refused(str(exc), ['PRIVATE_WORDS_REFUSED']) from exc

    def tool_group_focus(self, ep, call_id, args):
        from . import focus, places
        op = args.get('op')
        if op not in ('list', 'active', 'rest', 'condense', 'keep', 'mute', 'unmute'):
            raise Refused('do 是 list、active、rest、condense、keep、mute 或 unmute%s。' % _given(args, 'op'), ['ARGS_ENUM'])
        if op in ('condense', 'keep') and not (turn_kind(ep) in CONDENSE_TURNS or (
                turn_kind(ep) in CONDENSE_AT_HOME and self._cls(ep) == visibility.OWNER_PRIVATE)):
            raise Refused(CONDENSE_REFUSED, ['CONDENSE_REFUSED'])
        if op == 'list':
            return {'groups': focus.listing(self.store, ep['persona']), 'usual': '平常常驻 %d 个以内' %
                    focus.soft_limit(self.store.config)}, False
        place = self._text(args, 'place', 40, required=False)
        here = scene_records.get(self.store, ep['scene_id'])
        if place:
            found = places.find(self.store.config, place, self.store)
            shared = None if found else places.shared_name(self.store, ep['persona'], place, 'place', '改不了')
            if shared:
                raise Refused(shared, ['GROUP_AMBIGUOUS'])
            if not found:
                raise Refused('没有「%s」这个群；place 写 group_focus 的 list 或能去的地方里一处的名字（或它的 place）。'
                              % echoed(place), ['PLACE_UNKNOWN'])
            scene = scene_records.get(self.store, found[0])
        elif (here or {}).get('kind') == 'group':
            scene = here
        else:
            raise Refused('在家里要写 place：group_focus 的 list 或能去的地方里一处的名字（或它的 place）。', ['ARGS_MISSING'])
        if not scene:
            raise Refused('这个群还没有记录（还没人在那儿说过话）；等有人说话以后再改。', ['GROUP_NOT_RECORDED'])
        if op in ('condense', 'keep'):
            from . import condense
            if scene.get('kind') != 'group':
                raise Refused('只有群的对话能这样压。', ['CONDENSE_NOT_GROUP'])
            self.checkpoint()
            if op == 'keep':
                return condense.unmark(self.store, scene, ep), False
            answer = condense.mark(self.store, scene, ep)
            scheduler = getattr(self.coordinator, 'scheduler', None)
            if scheduler:                     # the home plan that looks every few minutes while a group is marked
                scheduler.ensure_condense()
            return answer, False
        if op in ('mute', 'unmute'):
            return self._mute(ep, scene, op == 'mute', args.get('hours')), False
        self.checkpoint()
        try:
            return focus.set_focus(self.store, ep, scene, op == 'active', ep['persona']), False
        except ValueError as exc:
            raise Refused(words(exc), [code_of(exc)]) from None

    def tool_find_member(self, ep, call_id, args):
        from . import group_members
        scene = scene_records.get(self.store, ep['scene_id'])
        return group_members.find(self.store, scene, ep['persona'], self._text(args, 'name', 20)), False

    # ── her questions (ADR-061) ─────────────────────────────────────
    def _ask_place(self, ep, wanted, homes_only=True):
        """One `to` entry as a source: this conversation, another home place a note reaches, or the action brain."""
        from . import notes, places, questions
        from .people import People
        people = People(self.store, ep['persona'])
        wanted = ' '.join(str(wanted or '').split())
        if wanted in questions.HERE or wanted == places.place_id(ep['scene_id']):
            scene = scene_records.get(self.store, ep['scene_id'])
            return {'to': places.place_id(ep['scene_id']), 'scene_id': ep['scene_id'], 'kind': 'here',
                    'name': people.scene_title(scene)}
        found = notes.allowed(self.store, ep['scene_id'], visibility.OWNER_PRIVATE, notes.opening(self.store, ep))
        place = notes._resolve(self.store, ep['persona'], found, wanted, visibility.OWNER_PRIVATE)
        homes = {p: sid for p, (sid, kind) in found.items() if kind == 'home'}
        if place and (place in homes or not homes_only):
            scene = scene_records.get(self.store, found[place][0])
            return {'to': place, 'scene_id': found[place][0], 'kind': 'home', 'name': people.scene_title(scene)}
        names = '、'.join('%s（%s）' % (people.scene_title(scene_records.get(self.store, sid)), p)
                         for p, sid in homes.items())
        if place:
            raise Refused('「%s」不是家里的对话：ask 问的是家里的几处（%s）和这里；'
                          '在群里或别人的私聊里问，用 note 送过去，到那边自己问。' % (echoed(wanted), names or '没有别处'), ['ASK_PLACE_NOT_HOME'])
        raise Refused('问不到「%s」：to 写 %s这里。' % (echoed(wanted), names + '、' if names else ''), ['ASK_PLACE_UNKNOWN'])

    def tool_ask_ask(self, ep, call_id, args):
        from . import ingress, notes, questions
        from .questions import QUESTION_CHARS
        text = self._scrubbed(self._text(args, 'question', QUESTION_CHARS))
        patience = args.get('patience') or questions.DEFAULT_PATIENCE
        if patience not in questions.PATIENCE:
            raise Refused('patience 是 %s 之一%s；不写就是 %s。'
                          % ('、'.join(questions.PATIENCE), _given(args, 'patience'), questions.DEFAULT_PATIENCE),
                          ['ASK_PATIENCE_UNKNOWN'])
        wanted = args.get('to')
        wanted = [wanted] if isinstance(wanted, str) else wanted
        if not isinstance(wanted, list) or not wanted or not all(isinstance(w, str) and w.strip() for w in wanted):
            raise Refused('to 写问谁（一到 %d 处）：能送便条的地方里家里的 place，或这里。'
                          % questions.PLACES_MAX, ['ASK_TO_REQUIRED'])
        wanted = list(dict.fromkeys(' '.join(w.split()) for w in wanted))
        if len(wanted) > questions.PLACES_MAX:
            raise Refused('一个问题最多问 %d 处，写了 %d 处：挑最想问的。' % (questions.PLACES_MAX, len(wanted)), ['ASK_TOO_MANY'])
        sources = [self._ask_place(ep, w) for w in wanted]
        if any(source['kind'] == 'action' for source in sources) and 'delegate' not in (ep.get('turn_tools') or ()):
            raise Refused('这一次不能动手，问不了；问别处，或者等能动手的时候。', ['ASK_NO_ACTION_BRAIN'])
        # ADR-098: the action brain's copy is checked and expanded before anything is sent; hers stays contracted.
        from . import local_roots
        toward = self._toward_action(ep, text) if any(s['kind'] == 'action' for s in sources) else None
        text = local_roots.contract(text)
        self.checkpoint()
        qid = questions.question_id([ep['_id'], call_id])
        row = questions.get(self.store, qid)
        if not row:
            for source in sources:
                if source['kind'] == 'here':
                    source['episode'] = ep['_id']
                elif source['kind'] == 'home':
                    if not self.coordinator.scheduler:
                        raise Refused('现在没有定时服务，问不过去（不是你的错）；重试也一样，先问这里。', ['ASK_NOT_SENT'])
                    try:
                        sent = self.coordinator.scheduler.note(
                            ep, visibility.OWNER_PRIVATE, {'to': source['to'], 'mode': 'wake',
                                                           'text': questions.NOTE_TEXT % (qid, text)},
                            '%s:ask:%s' % (call_id, source['to']), question=qid)
                    except notes.NoteRefused as exc:
                        raise Refused('问不到「%s」：%s' % (source['name'], exc), ['ASK_NOT_SENT', exc.code]) from None
                    note = notes.get(self.store, sent['note'])
                    source['note'] = note['_id']
                    source['episode'] = ingress.episode_id({'scene_id': note['to_scene'], 'event_id': note.get('event_id'),
                                                            'episode_kind': 'note'})
                else:
                    self._depth(ep)
                    task = self.coordinator.delegate(ep, '%s:ask' % call_id, ' '.join(text.split())[:80],
                                                     questions.BRIEF % toward)
                    source['task'] = task['_id']
            row = questions.record(self.store, ep, qid, text, patience, sources)
        return {'id': qid, 'to': [questions.place_words(source) for source in row['sources']],
                'note': questions.asked_note(row['sources'])}, False

    def tool_ask_read(self, ep, call_id, args):
        from . import questions
        qid = self._text(args, 'id', 40, required=False)
        if qid:
            # Her own questions read at home as at home, also in a turn a note from outside opened (ADR-088 §4.2).
            found = questions.read(self.store, ep['persona'], qid, outside=visibility.OWNER_PRIVATE not in (
                self._cls(ep), self._place(ep)))
            if not found:
                raise Refused(ASK_UNKNOWN % echoed(qid) + refs_usable(self._listed_questions(ep)), ['ASK_QUESTION_UNKNOWN'])
            return found, False
        wanted = args.get('to')
        wanted = wanted[0] if isinstance(wanted, list) and len(wanted) == 1 else wanted
        if not isinstance(wanted, str) or not wanted.strip():
            raise Refused('read 写 id（读一个问题的回答），或只写一处 to（看以前问那处怎样）。', ['ASK_READ_WHAT'])
        source = self._ask_place(ep, wanted, homes_only=False)
        return questions.history(self.store, ep['persona'], None if source['kind'] == 'action' else source['scene_id'],
                                 source['name']), False

    def tool_ask_close(self, ep, call_id, args):
        from . import questions
        from .questions import TOOK_CHARS
        qid = self._text(args, 'id', 40)
        took = self._text(args, 'took', TOOK_CHARS)
        if qid is None:                               # no question to look up: what was found is the refusal
            self.checkpoint()
        row, words = questions.close(self.store, ep['persona'], qid, took, ready=self.checkpoint)
        if not row:
            raise Refused(ASK_UNKNOWN % echoed(qid) + refs_usable(self._listed_questions(ep)), ['ASK_QUESTION_UNKNOWN'])
        return {'id': qid, 'closed': words}, False

    def _listed_questions(self, ep):
        """The ids of her questions this turn lists (questions_from_program)."""
        listed = ((ep.get('context') or {}).get('questions_from_program') or {}).get('items') or []
        return [item.get('id') for item in listed if isinstance(item, dict)]

    def tool_ideas_read(self, ep, call_id, args):
        from . import schedule_rules
        try:
            page = int(args.get('page') or 1)
        except (TypeError, ValueError):
            raise Refused('page 是从 1 开始的整数%s。' % _given(args, 'page'), ['ARGS_TYPE']) from None
        search = self._text(args, 'search', 40, required=False)
        total = len(idea_rows(self.store, ep['persona'], search))
        pages = max(1, -(-total // IDEAS_PAGE))
        if page < 1 or page > pages:
            raise Refused('只有 %d 页（%d 条）：page 写 1–%d。' % (pages, total, pages), ['PAGE_OUT_OF_RANGE'])
        items = ideas_block(self.store, ep['persona'], schedule_rules.now_utc(), page=page, search=search)
        after = total - (page - 1) * IDEAS_PAGE - len(items)
        if not items:
            note = ('没有带「%s」的、还没处理完的想法。' % search) if search else '想法本里没有还没处理完的想法。'
        else:
            note = '逐条用 ideas 的 review 写下处理结果；采纳的用 delegate 动手去做。'
        return {'items': items, 'page': '第 %d 页，共 %d 页（%d 条%s）' % (page, pages, total,
                                                                        '带「%s」' % search if search else ''),
                **({'more': '后面还有 %d 条：page=%d 接着看。' % (after, page + 1)} if after > 0 else {}),
                'note': note}, False

    def tool_task_page(self, ep, call_id, args):
        from .tasks import page_title, task_pages
        unknown = sorted(set(args) - {'op', 'task', 'page'})
        if unknown:
            raise Refused('task 的 page 不认识参数 %s：只收 task 和 page。' % '、'.join(unknown), ['ARGS_UNDECLARED'])
        task_id = self._text(args, 'task', 80)
        try:
            page = int(args.get('page'))
        except (TypeError, ValueError):
            raise Refused('page 是从 1 开始的整数%s。' % _given(args, 'page'), ['ARGS_TYPE']) from None
        # At home every task of hers; anywhere else only the tasks this conversation sent (as reading a file by path).
        home = self._cls(ep) == visibility.OWNER_PRIVATE
        place = self._as_place(ep)          # a turn a note from outside opened reads the tasks of where it came from
        fence = {} if home else {'scene': place['scene_id'], 'scope': place['scope_key'],
                                 'epoch': place['policy_epoch']}
        task = task_records.get(self.store, task_id, ['result.text', 'title', 'goal', 'intent_revision',
                                                      'classifier_held'], **fence)
        if not task:
            raise Refused('「%s」不是%s的任务；task 照抄交回来的结果里的 task，或你手上的事里的 id。%s'
                          % (echoed(task_id), '你' if home else '这个对话里', refs_usable([ep.get('task_id'), *self._listed_tasks(ep)])),
                          ['TASK_UNKNOWN'])
        if task.get('classifier_held') and not home:
            from . import guard
            raise Refused(guard.HARMFUL, ['flagged'])            # ADR-135 D9: a held result is not read outside
        text = (task.get('result') or {}).get('text')
        if not isinstance(text, str) or not text:
            raise Refused('这个任务还没有报告：它还在跑，或者没交回文字。', ['TASK_NO_REPORT'])
        from . import machine_words
        # The report's pages, then its tool records; outside home nothing of the machine (ADR-050), page by page.
        pages = task_pages(self.store, task, (lambda value: value) if home else machine_words.clean)
        if not 1 <= page <= len(pages):
            raise Refused('这份报告共 %d 页：page 写 1–%d。' % (len(pages), len(pages)), ['PAGE_OUT_OF_RANGE'])
        return {'task': task_id, 'title': task.get('title') or task.get('goal'),
                'page': '第 %d/%d 页（原文 %d 字）' % (page, len(pages), len(text)),
                'text': pages[page - 1] if home else machine_words.text(pages[page - 1]),
                'more': ('page=%d 接着读：「%s」' % (page + 1, page_title(pages[page])) if page < len(pages)
                         else '报告到这里完了')}, False

    def tool_ideas_review(self, ep, call_id, args):
        idea_id = self._text(args, 'id', 200)
        decision = args.get('decision')
        why = self._text(args, 'why', IDEA_CHARS)
        if decision not in ('adopt', 'defer', 'drop'):
            raise Refused('decision 是 adopt、defer 或 drop%s。' % _given(args, 'decision'), ['ARGS_ENUM'])
        row = idea_records.get(self.store, idea_id, persona=ep['persona']) if idea_id is not None else None
        if idea_id is not None and (not row or row.get('state') not in ('open', 'deferred')):
            raise Refused('「%s」不是想法本里还没处理完的一条；照想法本或 ideas 的 read 里的原样抄 _id。%s'
                          % (echoed(idea_id), refs_usable(row['_id'] for row in idea_rows(self.store, ep['persona'], None))),
                          ['IDEA_UNKNOWN'])
        self.checkpoint()
        state = {'adopt': 'adopted', 'defer': 'deferred', 'drop': 'dropped'}[decision]
        from .state import now
        idea_records.save(self.store, {**row, 'state': state, 'decisions': [*(row.get('decisions') or []),
            {'decision': decision, 'why': why, 'episode_id': ep['_id'], 'at': now()}]},
            expected=row['revision'], stream=idea_id)
        note = {'adopt': '采纳了：用 delegate 动手去做。', 'defer': '暂缓了，下次自我改进时还会看到它。',
                'drop': '放弃了，理由已留档。'}[decision]
        return {'idea': idea_id, 'state': state, 'note': note}, False

    def tool_promote_memory(self, ep, call_id, args):
        item = {k: args[k] for k in ('fact', 'appraisal', 'signal', 'why', 'source_ids', 'visibility', 'about')
                if args.get(k) is not None}
        from . import memory_tiers
        if item.get('about') is not None and item['about'] not in memory_tiers.ABOUT:
            raise Refused('about 写 %s 之一%s。' % ('、'.join(memory_tiers.ABOUT), _given(item, 'about')), ['ARGS_ENUM'])
        for field in ('fact', 'appraisal', 'signal', 'why'):
            self._text(item, field, 2000)
        if not isinstance(item.get('source_ids'), list) or not item['source_ids'] or not all(
                isinstance(x, str) for x in item['source_ids']):
            raise Refused('source_ids 是来源的列表（至少一条，都是文字）：照抄 %s 里的编号或那一行。'
                          % _intake.named('promotion_candidates', '可以提升的记忆'), ['ARGS_TYPE'])
        # ADR-137 D1 (map G3): a candidate that is a person's line, by that line; ids as before.
        candidates = ((ep.get('context') or {}).get('settlement_from_program') or {}).get('promotion_candidates') or []
        by_line = {c['line_place']: c['memory_id'] for c in candidates if isinstance(c, dict) and c.get('line_place')}
        item['source_ids'] = [by_line.get(x.strip(), x) for x in item['source_ids']]
        return promote(self.store, ep, item, key='promote:' + call_id, ready=self.checkpoint), False


def note_idea(store, persona, idea, why, *, key, source):
    """One entry in her improvement-idea notebook, from either brain; read only in her self-improvement turns."""
    from .state import now
    idea_id = 'idea-' + sha(canonical(key))[:32]
    row = idea_records.get(store, idea_id)
    if not row:
        row = idea_records.save(store, {'_id': idea_id, 'persona': persona, 'idea': idea, 'why': why, 'state': 'open',
                                  'source': source, 'decisions': [], 'created_at': now(),
                                  'scope_key': visibility.owner_private_scope(persona)}, stream=idea_id)
    return row


def idea_rows(store, persona, search=None):
    """Her undecided ideas in reading order: open ones first (oldest first), then deferred ones, so ideas she put
    off never crowd out new ones. search keeps those whose idea or reason contains it."""
    return [row for state in ('open', 'deferred')
            for row in idea_records.of_persona(store, persona, state=state, search=search).rows()]


def ideas_block(store, persona, moment, limit=None, page=1, search=None):
    """Her notebook in words, one page (ideas_left counts what the first page leaves out)."""
    from .people import People
    people = People(store, persona)
    limit = limit or IDEAS_PAGE
    rows = idea_rows(store, persona, search)[(page - 1) * limit:page * limit]
    items = []
    for row in rows:
        source = row.get('source') or {}
        where = idea_place(store, people, source)
        items.append({'_id': row['_id'], 'idea': row['idea'], 'why': row['why'],
                      'from': '你自己' if source.get('by') == 'character' else '动手做事时',
                      **({'where': where} if where else {}),                          # ADR-018 §5.8
                      **({'at': row['created_at']} if row.get('created_at') else {}),     # for_model shows it
                      **({'deferred_before': row['decisions'][-1]['why']} if row.get('state') == 'deferred' and row.get('decisions') else {})})
    return items


IDEA_BY_NOTE = '%s（你在那边写的便条带来的%s）'
IDEA_OWNER_LINE = '，便条里有主人本人的原话'
IDEA_PLACE_UNKNOWN = '归属未定（是便条叫起来的那一次记的，那张便条找不到了）'


def idea_place(store, people, source):
    """Where an idea came from, in words: the conversation its turn ran in, or, when a note opened that turn, the
    conversation the note was written in (ADR-088 step 1: such a turn runs at home, which is not where the idea came
    from). Read from the note itself, so ideas noted before this rule read right too; a note turn whose note is gone
    says so rather than naming the most likely place (her rule, 2026-10-21)."""
    from . import notes
    first = notes.opening(store, {'_id': source['episode_id']}) if source.get('episode_id') else None
    if not first and source.get('turn') == 'note':
        return IDEA_PLACE_UNKNOWN
    scene_id = (first or {}).get('from_scene') or source.get('scene_id')
    scene = scene_records.get(store, scene_id) if scene_id else None
    if not scene:
        return None
    title = people.scene_title(scene)
    return IDEA_BY_NOTE % (title, IDEA_OWNER_LINE if first.get('owner_line') else '') if first else title


def ideas_left(store, persona, shown):
    """Words for the open or deferred ideas a listing of ``shown`` items leaves out, or None."""
    waiting = idea_records.count(store, persona, ['open', 'deferred'])
    return ('还有 %d 条没列出：ideas 的 read 翻页（page）或按字找（search），处理掉几条也会轮到它们。' % (waiting - shown)
            if waiting > shown else None)


def _seed_text(store, slug):
    for seed in (store.config.get('persona_contribution') or {}).get('seeds', []):
        if seed.get('slug') == slug:
            return seed['kind'], Path(seed['path']).read_text(encoding='utf-8')
    return None, None


def read_sections(store, ep, items, cls):
    """recall with sections: readable section text, and what could not be read (in words)."""
    from . import crossing, forwards
    docs, out, missing = DocumentStore(store, ep['persona']), [], []
    for item in items:
        if item['doc'] in (forwards.DOC, crossing.DOC):
            if item['doc'] == forwards.DOC:
                section, why = forwards.read(store, ep['scene_id'], item['sid'])
            else:
                from . import schedule_rules
                here = scene_records.get(store, ep['scene_id']) or {'_id': ep['scene_id']}
                section, why = crossing.fetch(store, here, item['sid'], schedule_rules.her_zone(store.config))
            out.append(section) if section else missing.append(why)
            continue
        _, content = docs.read(item['doc'])
        from .documents import named_section
        section = named_section((content or {}).get('sections', []), item['sid'])
        if not section:
            missing.append('%s#%s：没有这一节' % (item['doc'], item['sid']))
        elif not visibility.readable(section['visibility'], cls):
            missing.append('%s#%s：这里读不到' % (item['doc'], item['sid']))
        else:
            out.append({'doc': item['doc'], 'sid': section['sid'], 'heading': section['heading'],
                        'body': section['body'], 'visibility': section['visibility']})
            from . import carried, memory_tiers
            tier = carried.tier_line(store, ep['persona'], item['doc'], section)
            if tier:
                out[-1]['tier'] = tier                  # ADR-096: what she wrote and where it is, when they differ
            # A section once shortened reads with the earlier full version, said for what it is.
            verbatim = memory_tiers.detail(store, ep['persona'], memory_tiers.Tiers(store, ep['persona']).item(
                item['doc'], section['sid']))
            if verbatim:
                out[-1]['detail'] = {'what': memory_tiers.DETAIL_WHAT, 'text': verbatim}
            # What a claim that someone said something rests on (ADR-108 D2), as this conversation reads it.
            source = memory_tiers.sources(store, ep['persona'], item['doc'],
                                          scene_records.get(store, ep['scene_id']) or {'_id': ep['scene_id']}
                                          ).get(section['sid'])
            if source:
                out[-1]['source'] = source
    return out, missing


def _from_home(store, persona, source_ids, episodes):
    """Whether any source of a promotion was said in an owner-private conversation: a source turn's class, or a
    memory unit kept in her home scope."""
    home_scope = visibility.owner_private_scope(persona)
    if memory_records.many(store, list(source_ids), scope=home_scope).first(fields=['_id']):
        return True
    for row in episode_records.many(store, list(episodes)).rows(fields=['manifest.session_class', 'scene_id',
                                                                         'person_id']):
        cls = (row.get('manifest') or {}).get('session_class')
        if cls is None:
            scene = scene_records.get(store, row.get('scene_id')) or {'_id': row.get('scene_id')}
            cls = visibility.session_class(store.config, store, scene, row.get('person_id'))
        if cls == visibility.OWNER_PRIVATE:
            return True
    return False


def promote(store, ep, item, *, key, ready=None):
    """Settlement only: quota, ≥ min_roots different turns and ≥ min_dates local dates behind the sources. `ready`,
    when given, runs after the checks and before the first write (the handler's checkpoint, ADR-132 D2)."""
    from .config import character_id
    from .persona_model import effective
    from .render import model_and_policy
    from .rhythm import episode_dates
    from .schedule_rules import her_zone
    if ep.get('episode_kind') != 'settlement':
        raise Denied('PROMOTE_ONLY_IN_SETTLEMENT')
    model, policy = model_and_policy(store, ep['persona'])
    quota = int(effective(model, 'memory.promotion.daily_quota', policy) or 0)
    promoted = [call for call in (ep.get('tool_calls') or {}).values()
                if call.get('tool') == 'promote_memory' and 'result' in call]
    if len(promoted) >= quota:
        raise Denied('PROMOTION_QUOTA: ' + ('已经提升了 %d 条，配额 %d 条；剩下的留到下次沉淀' % (len(promoted), quota) if quota
                                           else '配额是 0（没开记忆提升）；重试也一样'))
    from . import memory_tiers
    window = effective(model, 'memory.promotion.window_days', policy) or 7
    # Its candidates are what she recalled in different conversations (her acts).
    picked = memory_tiers.recalled(store, window)
    episodes = set()
    for source in item['source_ids']:
        unit = memory_records.get(store, source, ['episode_id'])
        if episode_records.get(store, source, fields=['_id']):
            episodes.add(source)
        elif source.startswith('in-') and episode_records.get(store, source[3:], fields=['_id']):
            episodes.add(source[3:])
        elif unit:
            episodes.update([unit['episode_id']] if unit.get('episode_id') else picked.get(source, []))
    dates = set(episode_dates(store, episodes, her_zone(store.config)['name']).values())
    need_roots = int(effective(model, 'memory.promotion.min_roots', policy) or 2)
    need_dates = int(effective(model, 'memory.promotion.min_dates', policy) or 2)
    if len(episodes) < need_roots or len(dates) < need_dates:
        raise Denied('PROMOTION_SOURCES_INSUFFICIENT: 这些来源只来自 %d 次、%d 个日期，要至少 %d 次、%d 个日期；'
                     '在 promotion_candidates 里再加别的时候、别的日子的 id，凑不够就先不提升'
                     % (len(episodes), len(dates), need_roots, need_dates))
    if item.get('visibility') == 'public' and _from_home(store, ep['persona'], item['source_ids'], episodes):
        # A public memory shows in every conversation; one built on anything said at home stays at home (ADR-050).
        raise Denied('PROMOTION_NOT_PUBLIC: 这条的来源里有家里的对话，置公开会把家里的话带到每个群和私聊里；'
                     '要提升就把 visibility 写成 owner_private，留在家里')
    if ready:
        ready()
    landed_note = None
    if item.get('about'):
        landed, landed_note = memory_tiers.land(store, ep, item, episodes)
        if landed:
            store.audit(ep['_id'], 'memory.promoted', {'landed': landed, 'about': item['about'], 'why': item['why'],
                                                       'source_ids': item['source_ids']},
                        'global-safe' if item.get('visibility') == 'public' else visibility.owner_private_scope(ep['persona']))
            return {'landed': landed, 'note': landed_note}
    scope = 'global-safe' if item.get('visibility') == 'public' else visibility.owner_private_scope(ep['persona'])
    body = f"事实：{item['fact']}\n评价：{item['appraisal']}\n信号：{item['signal']}"
    doc = {'_id': 'mu-' + sha(canonical([ep['_id'], 'promote', key])), 'kind': 'memory_unit', 'scope_key': scope,
           'policy_epoch': 1, 'persona': ep['persona'], 'character_id': character_id(store.config),
           'fact': item['fact'], 'appraisal': item['appraisal'], 'signal': item['signal'], 'body_markdown': body,
           'epistemic_type': 'character_interpretation', 'source_ids': item['source_ids'],
           'source_event_ids': item['source_ids'], 'depends_on': item['source_ids'], 'episode_id': ep['_id'],
           'status': 'active', 'embedding_status': 'PENDING', 'origin': 'asuna', 'why': item['why']}
    if not memory_records.get(store, doc['_id']):
        memory_records.save(store, doc, stream=ep['_id'])
        # ADR-017: what she brought home from other conversations, and why, in her own audited record.
        store.audit(ep['_id'], 'memory.promoted', {'memory_id': doc['_id'], 'scope_key': scope, 'why': item['why'],
                                                   'source_ids': item['source_ids']}, scope)
    return {'memory_id': doc['_id'], 'scope_key': scope, **({'note': landed_note} if landed_note else {})}
