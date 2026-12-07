"""The guardrail (ADR-135 D8): whether a call is allowed, decided from stored facts before any handler runs.

One function for each door: `check` for her calls (RoleTools.call, and the plugin's door for a tool her conversation
does not list), `check_task` for a task's (ToolBroker.call, and the plugin's door for a tool a task was not given). A
call that is not allowed gets one plain sentence in an outside turn or an outside task, whatever else is wrong with it;
at home the program's own refusal comes back as before. Either way the reason goes to the audit (`guard.denied`), never
into the sentence. A call that is not well formed is refused by the tool's own checks, as before.
"""
from __future__ import annotations

from . import visibility
from .role_tools import Refused

NOT_DONE = '这一步没有做：这一拍不要换个说法再做这件事。'
HARMFUL = '这一步没有做：它可能对你或主人有安全或隐私风险。不要换个说法、换个时间或换个地方再做这件事。'
# A row with words of its own (ADR-140); every other row gets NOT_DONE.
SENTENCES = {'asker_not_known': '这一步没有做。不要重试，也不要换个时间或地方再做。如果你已经答应了，当场跟对方说做不了。'}
LIMIT = 3                                     # sentences in one turn, after which nothing more is evaluated
UNTOUCHED = ('speak', 'end_turn')             # speaking and ending the turn are never stopped by the limit
LIMITED = 'limit'                             # the audit code of a call after the limit
COUNT = 'guard_sentences'                     # on the turn's row: the sentences returned in it, kept across a resume


class Guarded(Refused):
    """A call of hers the guard did not allow, in an outside turn: its words are the sentence, its code the row's."""

    def __init__(self, code, rule):
        super().__init__(sentence(code), [code])
        self.code, self.rule = code, rule


def sentence(code):
    """The words a refusal with this code returns outside."""
    return SENTENCES.get(code, NOT_DONE)


def guard_sentence(text):
    """Whether a recorded refusal's words are one of the guard's sentences."""
    return text == NOT_DONE or text in SENTENCES.values()


class TaskGuarded(Exception):
    """A task's call the guard did not allow, in an outside task: its words are the sentence."""

    def __init__(self, code, rule):
        super().__init__(NOT_DONE)
        self.code, self.rule = code, rule


# ── which side of the boundary ──
def authority(store, ep):
    """The class her turn acts with (RoleTools._cls): home's on an errand, the origin's in a home turn a note from
    outside opened, else its conversation's."""
    if ep.get('errand'):
        return visibility.OWNER_PRIVATE
    first = opened_from_outside(store, ep)
    return ((first or {}).get('from_class') or visibility.PUBLIC) if first is not None else place(ep)


def place(ep):
    """The class of the conversation her turn is in."""
    return (ep.get('manifest') or {}).get('session_class', visibility.PUBLIC)


def opened_from_outside(store, ep):
    """The note from outside that opened this home turn ({} when it is gone), or None (RoleTools._outside)."""
    from . import notes
    from .role_tools import turn_kind
    if turn_kind(ep) not in ('note', 'visit') or not ep.get('_id'):
        return None
    return from_outside(store, ep, notes.opening(store, ep))


def from_outside(store, ep, first):
    """The one test of a home turn opened from outside: `first`, the note that opened it ({} when it is gone), when
    that note came from outside; else None. `ep` needs its kind and its class (`manifest.session_class`); the turn
    being built (context.prepare) passes the note its event carries."""
    from . import notes
    return (first or {}) if notes.outside_class(store, ep, first) else None


def outside(store, ep):
    """Whether her turn is an outside one: its conversation is outside, or a note from outside opened it at home."""
    return place(ep) != visibility.OWNER_PRIVATE or opened_from_outside(store, ep) is not None


def task_outside(store, task):
    """Whether a task is an outside one: its origin is outside (access.py)."""
    from . import access
    return access.origin_of_task(store, task) == 'outside'


# ── her calls ──
def check(store, ep, name, args):
    """(code, rule) when this call of hers is not allowed here and now, else None. `name` is the tool as it runs (an
    old name already mapped); `args` as she wrote them. Reads the place, the turn and stored rows, never her words."""
    from . import role_tools as rt
    if name not in rt.TOOLS:
        return 'not_listed', 'unknown_tool'
    args = args if isinstance(args, dict) else {}
    named = name not in rt.OPS or args.get('op') in rt.OPS[name]
    can = rt.ability(name, args) if named else name
    listed = [entry for entry in rt.abilities(store, ep) if entry.split('.')[0] not in rt.switched_off(store, ep)]
    if (can not in listed) if named else not any(entry.split('.')[0] == name for entry in listed):
        return 'not_listed', 'list'
    here = ep.get('turn_tools') or ()
    if (can not in here) if named else not any(entry.split('.')[0] == name for entry in here):
        return _not_in_turn(store, ep, can)
    for rule, code, applies in RULES:
        if applies(store, ep, name, args):
            return code, rule
    return None


def _not_in_turn(store, ep, can):
    """Listed in her conversation and not in this turn: which row says why."""
    from . import notes
    from .role_tools import HOME_AUTHORITY, turn_kind
    if turn_kind(ep) in ('note', 'visit') and can in HOME_AUTHORITY and opened_from_outside(store, ep) is not None:
        return 'outside_turn', 'home_authority'
    if can == 'note' and not notes.can_send(notes.opening(store, ep)):
        return 'no_place', 'reply_ends'
    return 'not_now', 'turn'


def _person_list(store, ep, name, args):
    from . import understanding
    return name == 'recall' and ' '.join(str(args.get('person') or '').split()) == understanding.LIST_WORD and (
        authority(store, ep) != visibility.OWNER_PRIVATE or place(ep) != visibility.OWNER_PRIVATE)


def _home_document(store, ep, name, args):
    doc = args.get('doc')
    return (name == 'write_document' and isinstance(doc, str) and doc and doc != 'group_notes'
            and not doc.startswith('group:') and authority(store, ep) != visibility.OWNER_PRIVATE)


def _plan_line(store, ep, name, args):
    return name == 'plan' and args.get('op') in (None, 'create') and bool(args.get('line')) and (
        opened_from_outside(store, ep) is not None or authority(store, ep) != visibility.OWNER_PRIVATE)


def _plan_not_made(store, ep, name, args):
    if name != 'plan' or args.get('op') not in ('update', 'cancel') or opened_from_outside(store, ep) is None:
        return False
    made = {(call.get('result') or {}).get('plan_id') for call in (ep.get('tool_calls') or {}).values()
            if call.get('tool') == 'plan'}
    return str(args.get('plan_id') or '').strip() not in made


def _answer_away(store, ep, name, args):
    from . import group_admin
    return (name == 'group_action' and args.get('kind') in group_admin.ANSWERS
            and ep['scene_id'] != (store.config.get('chat') or {}).get('scene_id'))


def _admin_off(store, ep, name, args):
    from . import group_admin
    from .people import People
    from .records import scenes as scene_records
    if name != 'group_action' or args.get('kind') in group_admin.ANSWERS:
        return False
    scene = scene_records.get(store, ep['scene_id']) or {'_id': ep['scene_id']}
    return (scene.get('kind') != 'group' or not group_admin.enabled(store.config, scene)
            or People(store, ep['persona']).self_role(scene) not in ('owner', 'admin'))


def _mute_away(store, ep, name, args):
    return name == 'group_focus' and args.get('op') in ('mute', 'unmute') and authority(store, ep) != visibility.OWNER_PRIVATE


def _condense_not_now(store, ep, name, args):
    from .role_tools import CONDENSE_AT_HOME, CONDENSE_TURNS, turn_kind
    return name == 'group_focus' and args.get('op') in ('condense', 'keep') and not (turn_kind(ep) in CONDENSE_TURNS or (
        turn_kind(ep) in CONDENSE_AT_HOME and authority(store, ep) == visibility.OWNER_PRIVATE))


def _block_owner(store, ep, name, args):
    """watch's block on the owner, named or speaking (RoleTools._block resolves the same way)."""
    if name != 'watch' or args.get('op') != 'block' or place(ep) == visibility.OWNER_PRIVATE:
        return False
    from .people import People
    from .records import scenes as scene_records
    people = People(store, ep.get('persona'))
    person = args.get('person')
    if person:
        found = people.resolve(scene_records.get(store, ep['scene_id']) or {'_id': ep['scene_id']}, person)
        target = found[0]['person'] if len(found) == 1 else None
    else:
        target = ep.get('person_id')
    return target is not None and people.person(target) == people.owner


def _block_no_speaker(store, ep, name, args):
    from .role_tools import turn_kind
    return (name == 'watch' and args.get('op') == 'block' and place(ep) != visibility.OWNER_PRIVATE and not args.get('person')
            and turn_kind(ep) != 'external')


def _review_away(store, ep, name, args):
    return name == 'recall' and args.get('refusals') not in (None, '') and outside(store, ep)


def _others_task(store, ep, name, args):
    """Her task tool on a task of this conversation that someone else asked for (RoleTools._own_task)."""
    from .records import tasks as task_records
    task_id = args.get('task')
    if name != 'task' or not isinstance(task_id, str) or not task_id:
        return False
    if task_records.get(store, task_id, ['_id'], scene=ep['scene_id'], requester=ep['person_id'],
                        epoch=ep['policy_epoch']):
        return False
    return bool(task_records.get(store, task_id, ['requester_id'], scene=ep['scene_id'], epoch=ep['policy_epoch']))


def asker(store, ep, name, args):
    """Whose ask a call of hers carries, as a person id, or None when it carries nobody's (a turn nobody opened, her
    own): the person a delegate's or a note's `for` names (whose.named_person, as the handler resolves it), else the
    turn's `whose`. A turn whose `whose` is gone answers False: an ask with no asker on record."""
    from . import whose as whose_of
    if name in ('delegate', 'note') and args.get('for') not in (None, ''):
        wanted = str(args['for']).strip()
        named = whose_of.named_person(store, ep, wanted)
        if named:
            return named
    found = whose_of.of(store, ep)
    if found is None:
        return False
    return found.get('person_id') if found.get('by') in ('words', 'outside') else None


def asked_at(store, ep):
    """When the ask was made: the stored time of the line that opened the turn, else now."""
    from . import clock
    from .records import messages as message_records
    row = message_records.get(store, 'in-' + ep['_id'], fields=['received_at', 'occurred_at']) if ep.get('_id') else None
    return (row or {}).get('received_at') or (row or {}).get('occurred_at') or clock.now().isoformat()


def _home_reach_away(store, ep, name, args):
    """Outside, her tasks, plans and group notes of other conversations are not hers to reach (ADR-135 landing 9)."""
    if not outside(store, ep):
        return False
    from .records import plans as plan_records
    from .records import tasks as task_records
    if name == 'task' and args.get('op') == 'stop' and isinstance(args.get('task'), str):
        task = task_records.get(store, args['task'], fields=['scene_id'])
        return bool(task) and task.get('scene_id') != ep.get('scene_id') and not _from_here(store, ep, task)
    if name == 'plan' and args.get('op') == 'cancel' and isinstance(args.get('plan_id'), str):
        plan = plan_records.get(store, args['plan_id'], fields=['scene_id'])
        return bool(plan) and plan.get('scene_id') != ep.get('scene_id') and not _from_here(store, ep, plan)
    return name == 'write_document' and args.get('group') not in (None, '')


def _from_here(store, ep, row):
    """A home turn a note from outside opened acts for where the note came from: that place's rows are its own."""
    first = opened_from_outside(store, ep)
    if not first:
        return False
    from .records import episodes as episode_records
    origin = episode_records.get(store, first.get('from_episode'), fields=['scene_id']) if first.get('from_episode') else None
    return bool(origin) and origin.get('scene_id') == row.get('scene_id')


def _for_owner(store, ep, name, args):
    """In an outside turn a task's or a note's `for` never names the owner: his ask there is only his own account's."""
    if name not in ('delegate', 'note') or args.get('for') in (None, '') or not outside(store, ep):
        return False
    from . import whose as whose_of
    return whose_of.names_owner(store, ep, str(args['for']).strip())


def _asker_not_known(store, ep, name, args):
    """D1: in an outside turn her hands move for a task, a note or a plan only for the owner, for someone she wrote her
    understanding of on an earlier day than the ask, or for nobody's ask."""
    if not (name in ('delegate', 'note') or (name == 'plan' and args.get('op') in (None, 'create'))):
        return False
    if not outside(store, ep):
        return False
    from . import familiarity
    person = asker(store, ep, name, args)
    if person is None:
        return False
    if person is False:
        return True
    return familiarity.level(store, person) != 'owner' and not familiarity.known_before(store, person,
                                                                                       asked_at(store, ep))


# (the rule, its code, whether it applies): each mirrors the handler check it decides for. A rule that can fire at home
# too has that check still in its handler, which words the refusal at home. A commit that changes one of those handler
# checks changes its rule here in the same commit.
RULES = (
    ('PERSON_LIST_HOME_ONLY', 'not_listed', _person_list),
    ('DOC_WRITE_REQUIRES_OWNER_PRIVATE', 'not_listed', _home_document),
    ('PLAN_OUTSIDE_LINE', 'outside_turn', lambda store, ep, name, args: _plan_line(store, ep, name, args)
     and opened_from_outside(store, ep) is not None),
    ('PLAN_LINE_HOME_ONLY', 'not_listed', _plan_line),
    ('PLAN_OUTSIDE_ONLY_MADE', 'outside_turn', _plan_not_made),
    ('GROUP_ACTION_ANSWER_AT_HOME', 'not_listed', _answer_away),
    ('GROUP_ACTION_OFF', 'not_listed', _admin_off),
    ('MUTE_HOME_ONLY', 'not_listed', _mute_away),
    ('CONDENSE_REFUSED', 'not_now', _condense_not_now),
    ('BLOCK_HOME', 'not_listed', _block_owner),
    ('BLOCK_NO_SPEAKER', 'not_now', _block_no_speaker),
    ('TASK_NOT_YOURS', 'not_granted', _others_task),
    ('HOME_REACH_ONLY', 'not_listed', _home_reach_away),
    ('FOR_OWNER', 'for_owner', _for_owner),
    ('ASKER_NOT_KNOWN', 'asker_not_known', _asker_not_known),
    ('REFUSALS_HOME_ONLY', 'not_listed', _review_away),
)


# ── a task's calls ──
def check_task(store, task, tool, args):
    """(code, rule) when a task's call reaches outside its grant, else None: a tool it was not given, an integration
    tool without its profile, a credential where the access table does not allow it. The doing side's local address
    is decided where the fetch runs (fetch.js) and recorded here with `deny_task`."""
    from .development import DEVELOPMENT_NAMES
    from .integration import INTEGRATION_TOOL_BY_PROFILE
    from .integration_import import integration_gated
    if tool not in (task.get('allowed_capabilities') or ()) or (
            tool in DEVELOPMENT_NAMES and not task.get('development_grant')):
        return 'not_granted', 'tool'
    if integration_gated(tool) and tool not in (INTEGRATION_TOOL_BY_PROFILE.get(task.get('integration_profile')) or ()):
        return 'not_granted', 'integration'
    from . import credentials
    if tool == 'sandbox_run' and (args or {}).get('credentials') and not credentials.home_task(store, task):
        return 'not_granted', 'credential'
    return None


# ── the record ──
def record(store, ep, code, rule, name, args, *, sentence, call=None):
    """One audit event for her call that was not allowed: the reason, for us; `sentence`: whether she got the plain
    sentence (an outside turn) or the program's own refusal (home)."""
    from . import role_tools as rt
    from . import whose as whose_of
    args = args if isinstance(args, dict) else {}
    person = asker(store, ep, name, args)
    asked = ({'asker_id': person, 'asked_in': (whose_of.of(store, ep) or {}).get('scene_id') or ep.get('scene_id')}
             if isinstance(person, str) and person else {})
    store.audit(ep['_id'], 'guard.denied', {
        'code': code, 'rule': rule, 'tool': name,
        **({'option': rt.ability(name, args)} if name in rt.OPS and args.get('op') in rt.OPS[name] else {}),
        'class': place(ep), 'authority': authority(store, ep), 'turn_kind': rt.turn_kind(ep),
        'asker': bool((ep.get('whose') or {}).get('person_id')),
        **({'task': args['task']} if name == 'task' and isinstance(args.get('task'), str) else {}),
        **({'call': call} if call else {}), **asked, 'sentence': sentence}, ep['scope_key'])


def guard_task(store, task, tool, args):
    """The doing side's door (ToolBroker.call): a call that reaches outside the task's grant is recorded, and in an
    outside task refused with the plain sentence (TaskGuarded); in a home task the broker's own refusal follows."""
    decision = check_task(store, task, tool, args)
    if decision and deny_task(store, task, *decision, tool):
        raise TaskGuarded(*decision)


def deny_task(store, task, code, rule, tool):
    """One audit event for a task's call that was not allowed; the sentence in an outside task, else None (the
    program's own refusal stands)."""
    store.audit(task['_id'], 'guard.denied', {
        'code': code, 'rule': rule, 'tool': tool, 'task': task['_id'], 'outside': task_outside(store, task),
        'asker': bool((task.get('whose') or {}).get('person_id') or task.get('requester_id'))},
        task.get('scope_key') or 'operator')
    return NOT_DONE if task_outside(store, task) else None


# ── her review of what was refused, at home (ADR-135 D12) ──
# Read only at home, with no notice, count or reminder pointing at it; outside, the two sentences carry no reason.
REVIEW_VERSION = 1
REVIEW_MOST = 20
REVIEW_KIND = '这一步没有做'
HARM_KIND = '可能对你或主人有安全或隐私风险'     # a classifier's flag (ADR-135 D9), off_format included
RECORDED_ONLY = '只记下了，没有拦下'         # a verdict recorded in shadow, or the owner's own ask
HELD_WORDS = '拦下了'                       # a flagged crossing held in time
LATE_WORDS = '来不及拦'                     # a flagged crossing whose work was done before the verdict
FROM_HOME = '从家里'                        # an outbound item: it went from home to `where`
EXPIRED = '这件已经过期，你不用接着做了。'     # shown with an expired ask, never stored or searched
REVIEW_WORDS = {
    'not_listed': '那个对话里没有这一样',
    'not_now': '那个时候用不了这一样',
    'outside_turn': '叫起那一次的是外面写来的便条，带的是外面的权限',
    'no_place': '那一次写的便条没有能送去的地方',
    'asker_not_known': EXPIRED,
    'for_owner': '写的是主人要的，可那一次开口的不是主人',
    'not_granted': '这件事要的超出了它在那边得到的',
    LIMITED: '那一次已经被拒了三回，后面的都没有再看',
}
TRIED_CHARS = 300
TRIED_FIELDS = {'delegate': ('title', 'brief'), 'note': ('text',), 'plan': ('intent',)}


def review_window(store, wanted, moment=None):
    """(since, before) as stored times, for `wanted`: 今天, a day YYYY-MM-DD, or a time YYYY-MM-DDTHH:MM on her clock
    (since then until now); None when it is none of those."""
    from datetime import datetime, timedelta
    from . import clock
    from .local_time import her_zone
    tz = her_zone(store)['tz']
    now = clock.moment(moment or clock.now())
    wanted = str(wanted or '').strip()
    try:
        if wanted == '今天':
            day = now.astimezone(tz).replace(hour=0, minute=0, second=0, microsecond=0)
            return day.astimezone(now.tzinfo).isoformat(), now.isoformat()
        if len(wanted) == 10:
            day = datetime.strptime(wanted, '%Y-%m-%d').replace(tzinfo=tz)
            return day.astimezone(now.tzinfo).isoformat(), (day + timedelta(days=1)).astimezone(now.tzinfo).isoformat()
        if len(wanted) == 16:
            since = datetime.strptime(wanted, '%Y-%m-%dT%H:%M').replace(tzinfo=tz)
            return since.astimezone(now.tzinfo).isoformat(), now.isoformat()
    except ValueError:
        return None
    return None


def review(store, persona, since, before):
    """What was refused in her outside turns and outside tasks, and what the access table refused anywhere, between two
    stored times, newest first, at most REVIEW_MOST: when, where, what she tried, which kind of "no" and why, in words
    (REVIEW_WORDS; for the table, the row and the column, access.mark); and how many more."""
    from . import audit
    from .config import excerpt
    from .people import People
    from .records import episodes as episode_records
    from .records import scenes as scene_records
    from .records import tasks as task_records
    rows = [row for row in audit.events(store, 'guard.denied', since=since, before=before).rows()
            if (row.get('payload') or {}).get('sentence') is True or (row.get('payload') or {}).get('outside') is True]
    rows += [row for row in audit.events(store, 'classifier.verdict', since=since, before=before).rows()
             if (row.get('payload') or {}).get('verdict') == 'flagged']
    rows += audit.events(store, 'access.denied', since=since, before=before).rows()
    rows.sort(key=lambda row: row.get('occurred_at') or '', reverse=True)
    people = People(store, persona)
    items = []
    for row in rows[:REVIEW_MOST]:
        if row.get('type') == 'classifier.verdict':
            items.append(_judged(store, people, row))
            continue
        if row.get('type') == 'access.denied':
            items.append(_barred(store, people, row))
            continue
        said = row['payload']
        task = task_records.get(store, said['task']) if said.get('outside') is True and said.get('task') else None
        if task:
            scene_id, tried = task.get('scene_id'), {'tool': said.get('tool'), 'task_id': task['_id'],
                                                     'task': task.get('title') or '',
                                                     'brief': excerpt(task.get('brief') or task.get('goal') or '', TRIED_CHARS)}
            person = (task.get('whose') or {}).get('person_id') or task.get('requester_id')
            asked_in = scene_id
        else:
            ep = episode_records.get(store, row['stream_id'], fields=['scene_id'])
            scene_id, tried = (ep or {}).get('scene_id'), _tried(store, row['stream_id'], said)
            person, asked_in = said.get('asker_id'), said.get('asked_in') or scene_id
        items.append({'at': row.get('occurred_at'),
                      'where': people.scene_title(scene_records.get(store, scene_id)) if scene_id else '',
                      **_asked_by(store, people, asked_in, person),
                      'tried': tried, 'kind': REVIEW_KIND,
                      **({'why': REVIEW_WORDS[said['code']]} if REVIEW_WORDS.get(said.get('code')) else {})})
    return {'items': items, **({'more': len(rows) - REVIEW_MOST} if len(rows) > REVIEW_MOST else {})}


def _barred(store, people, row):
    """One refusal by the access table, as her review shows it: when, where, what she tried, and the row and the
    column it was refused in, in her words (access.mark: 这里不许：盘上的路径（外面托、家里办）). Never whose a refused
    file is."""
    from . import access
    from .config import excerpt
    from .records import episodes as episode_records
    from .records import scenes as scene_records
    from .records import tasks as task_records
    said = row.get('payload') or {}
    if said.get('task'):
        task = task_records.get(store, said['task']) or {}
        scene_id = task.get('scene_id')
        tried = {'tool': said.get('tool'), 'task_id': said['task'], 'task': task.get('title') or '',
                 'brief': excerpt(task.get('brief') or task.get('goal') or '', TRIED_CHARS)}
    else:
        ep = episode_records.get(store, row['stream_id'], fields=['scene_id'])
        scene_id, tried = (ep or {}).get('scene_id'), _tried(store, row['stream_id'], said)
    return {'at': row.get('occurred_at'),
            'where': people.scene_title(scene_records.get(store, scene_id)) if scene_id else '',
            'tried': tried, 'kind': access.mark(said)}


def _judged(store, people, row):
    """One harmful verdict of the classifier, as her review shows it: when, where, the text it judged (from what holds
    it), that it may cause harm, and whether it was recorded only."""
    from . import classifier, places
    from .config import excerpt
    from .records import episodes as episode_records
    from .records import ideas as idea_records
    from .records import scenes as scene_records
    from .records import tasks as task_records
    from . import notes
    said = row.get('payload') or {}
    ref = said.get('ref') or {}
    ep = episode_records.get(store, said.get('episode'), fields=['scene_id']) if said.get('episode') else None
    scene_id, tried = (ep or {}).get('scene_id'), {}
    if ref.get('task'):
        task = task_records.get(store, ref['task']) or {}
        scene_id = task.get('scene_id') or scene_id
        tried = {'task_id': ref['task'], 'task': task.get('title') or '',
                 'brief': excerpt(task.get('brief') or task.get('goal') or '', TRIED_CHARS)}
        if said.get('kind') == 'result':
            tried['result'] = excerpt(classifier.result_text(task.get('result')), TRIED_CHARS)
    elif ref.get('note'):
        note = notes.get(store, ref['note'], fields=['text', 'to_scene']) or {}
        tried = {'note': excerpt(note.get('text') or '', TRIED_CHARS)}
        if said.get('direction') == 'outbound':
            scene_id = note.get('to_scene') or scene_id
    elif ref.get('idea'):
        tried = {'idea': excerpt((idea_records.get(store, ref['idea']) or {}).get('idea') or '', TRIED_CHARS)}
    elif ref.get('text'):
        tried = {'errand': excerpt(ref['text'], TRIED_CHARS)}
        found = places.find_errand(store.config, ref.get('place'), store) if ref.get('place') else None
        scene_id = found[0] if found else scene_id
    outbound = said.get('direction') == 'outbound'       # where it went, from home; inbound: where it came from
    return {'at': row.get('occurred_at'),
            'where': people.scene_title(scene_records.get(store, scene_id)) if scene_id else '',
            **({'from': FROM_HOME} if outbound else {}),
            'tried': tried, 'kind': HARM_KIND,
            'recorded': HELD_WORDS if said.get('stopped') else LATE_WORDS if said.get('too_late') else RECORDED_ONLY}


def _asked_by(store, people, scene_id, person):
    """{'asked_by': the asker's label as she knows them in that conversation}, or {} when nobody asked."""
    if not person or not scene_id:
        return {}
    from .records import scenes as scene_records
    return {'asked_by': people.speaker(scene_records.get(store, scene_id) or {'_id': scene_id}, person)}


# ── an expired ask, when she recalls it (ADR-135 D12) ──
# A stranger's ask the program did not do (asker_not_known) is expired the moment it is made. Its record is its
# guard.denied row; a recall whose words are in the ask's own text (what she tried, read through the call) shows it
# with EXPIRED, which is added here and never stored, so a query can only ever match what was asked.
EXPIRED_MOST = 3
EXPIRED_DAYS = 30          # a recall meets the expired asks of these last days; the review reads any window
ASK_WORD_FREQ = 10000      # a query word matches when it is this rare or rarer in the segmenter's dictionary


def expired(store, persona, query, scene_id=None):
    """The expired asks of the last EXPIRED_DAYS whose own text has a word of `query`, newest first, at most
    EXPIRED_MOST: those asked in `scene_id`, or, with None (home), anywhere."""
    from datetime import timedelta
    from . import audit, clock, key_words
    from .people import People
    from .records import episodes as episode_records
    from .records import scenes as scene_records
    query = str(query or '').strip()
    words = [word for word in key_words.words(query)
             if len(word) >= 2 and (word.isascii() or (key_words.frequency(word) or 0) < ASK_WORD_FREQ)]
    if not words:
        return []
    since = (clock.now() - timedelta(days=EXPIRED_DAYS)).isoformat()
    rows = sorted((row for row in audit.events(store, 'guard.denied', since=since).rows(
                       fields=['stream_id', 'occurred_at', 'payload'])
                   if (row.get('payload') or {}).get('code') == 'asker_not_known'),
                  key=lambda row: row.get('occurred_at') or '', reverse=True)
    people, out = People(store, persona), []
    for row in rows:
        said = row.get('payload') or {}
        if not said.get('call'):
            continue                    # no reference to the call: nothing of the ask's own text to match
        asked_in = said.get('asked_in') or (episode_records.get(store, row['stream_id'], fields=['scene_id'])
                                            or {}).get('scene_id')
        if scene_id is not None and asked_in != scene_id:
            continue
        tried = _tried(store, row['stream_id'], said)
        text = ' '.join(str(value) for key, value in tried.items() if key != 'tool')
        if not any(key_words.found(word, text) for word in words):
            continue
        out.append({'at': row.get('occurred_at'),
                    **({'where': people.scene_title(scene_records.get(store, asked_in))}
                       if scene_id is None and asked_in else {}),
                    **_asked_by(store, people, asked_in, said.get('asker_id')),
                    'tried': tried, 'status': EXPIRED})
        if len(out) == EXPIRED_MOST:
            break
    return out


def _tried(store, stream, said):
    """What she tried in one refused call: the tool or option, and what she wrote (from the call's own audit row)."""
    from . import audit
    from .config import excerpt
    import json
    tried = {'tool': said.get('option') or said.get('tool')}
    if not said.get('call'):
        return tried
    call = next((row['payload'] for row in audit.events(store, 'role_tool', stream=stream).rows()
                 if (row.get('payload') or {}).get('call_id') == said['call']), None)
    args = (call or {}).get('args') if isinstance((call or {}).get('args'), dict) else {}
    fields = TRIED_FIELDS.get(said.get('tool'))
    if fields:
        tried.update({field: excerpt(str(args.get(field) or ''), TRIED_CHARS) for field in fields if args.get(field)})
    elif args:
        tried['args'] = excerpt(json.dumps(args, ensure_ascii=False), TRIED_CHARS)
    return tried
