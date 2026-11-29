"""Her places (ADR-012 §4.2, §4.4): the groups she can visit from home, and what a visit sees.

At home, a heartbeat shows her the groups she is in as words only (how busy each is, when she was last there,
her notes' headings, whether she can go now), never a line anyone wrote. If she chooses to go, the program
opens a turn in that group (schedule.py `visit`): a public turn that sees only that group, plus a short
labelled view of the room right now (after Kazusa's 15-minute window). The words come from the versioned
tables below; she reads no counts, ids or timestamps. Nothing here calls a model or writes a message.
"""
from __future__ import annotations

from datetime import timedelta

from .channels import route_members
from .config import ago, character_id, excerpt
from .evidence import sha
from .records import scenes as scene_records
from .records import messages as message_records
from .records import episodes as episode_records
from .records import tasks as task_records

TABLES_VERSION = 1
# Lines in the group over the last hour → how it reads.
ACTIVITY = ((0, '没人说话'), (5, '零星有人说话'), (30, '有人在聊'), (None, '很热闹'))
# Different people who spoke over the last hour.
VOICES = ((0, '没人说话'), (1, '有一个人说话'), (3, '有两三个人说话'), (None, '有好几个人说话'))
INTENTS = {'errand': '家里有人托你办的事', 'start_topic': '起个话头', 'share_picture': '分享一张图',
           'check_in': '露个面、打个招呼', 'write_notes': '只是看看，把看到的写进群笔记',
           'note': '你自己的一张便条叫你来的',
           'condense': '这个群的对话过了你同意的长度线，压之前来看看，把要紧的写进群笔记'}
VISIT_INTENTS = ('start_topic', 'share_picture', 'check_in', 'write_notes')      # what the visit tool may choose
OUTCOMES = {'answered': '说了话，有人接了', 'unanswered': '说了话，还没人接', 'sending': '说了话，正在发出去',
            'not_sent': '想说的话没发出去', 'notes': '没说话，写了笔记', 'silent': '看了看，没说话',
            'pending': '那边那一次还没跑完，结果还没出来', 'failed': '没去成',
            'seen': '便条在那边别的时候读到了，没再单独去一趟；那一次办没办不知道'}
SENDING = ('READY', 'QUEUED_EXTERNAL', 'SENDING')
# Someone called her (channels.group_context): an @, a reply to her, or her name.
ADDRESSED = ('mentioned_account', 'reply_to_character', 'name_called')
WAKE_REASON = 'visit'
TOPIC_CHARS = 80
VISITS_KEPT = 30
NOTE_HEADINGS = 8
# What each block is for (said once in her system prompt, block_guide.py).
PLACES_NOTE = ('你在的群，只有概况，没有原话（新鲜的内容要去了才看得到）。想去哪个看看，就用 visit：'
               '程序会在那个群里给你开一次，你在那儿再决定说不说、说什么。不去也完全正常。left_today 是今天还能出门几次。')
VISITS_NOTE = '你最近几次出门：去了哪儿、去做什么、结果怎样。'
ERRANDS_NOTE = '你最近替家里的人办的事：去了哪儿、办成没有。那边的人怎么回的不在这里，要看等你去那边。'
HOUR = timedelta(hours=1)
FINISHED = ('COMMITTED', 'WAITING_TASK')
FAILED = ('FAILED_PROTOCOL', 'FAILED_RUNTIME', 'INTERRUPTED')


def _tier(table, value):
    for limit, words in table:
        if limit is None or value <= limit:
            return words


def _at(value):
    """A stored time (clock.moment); None when there is none, which each caller words."""
    from . import clock
    return clock.moment(value) if value else None


def _stamp(value):
    """A time for a context field (ISO, UTC): local_time.for_model shows it on her local clock."""
    return value.isoformat(timespec='seconds') if value else None


def _ago(moment, since):
    return ago(max(0.0, (moment - since).total_seconds() / 3600))


def place_id(scene_id):
    return 'g' + sha(str(scene_id).encode())[:6]


def groups(config):
    """(scene_id, route, channel) for every group she is routed to and nobody blocked."""
    for channel in (config.get('channels') or {}).values():
        blocked = set(channel.get('blocked_groups') or [])
        for route in (channel.get('routes') or {}).values():
            if route['target']['type'] == 'group' and route['target']['id'] not in blocked:
                yield route['scene_id'], route, channel


def find(config, place, store=None):
    """A group she can go to, by its place, or by its name when `store` is given (ADR-137 D1, map G3)."""
    targets = list(groups(config))
    return next(((scene_id, route, channel) for scene_id, route, channel in targets
                 if place_id(scene_id) == place), None) or _named(store, place, targets)


def _named(store, place, targets):
    """The one target whose conversation is called `place`, or None (no store, no such name, or two)."""
    hits = _titled(store, place, targets)
    return hits[0] if len(hits) == 1 else None


def _titled(store, place, targets):
    """The targets whose conversation is called `place` (People.scene_title)."""
    if store is None or not isinstance(place, str) or not place.strip():
        return []
    from .people import People
    people, wanted = People(store), ' '.join(place.split())
    return [target for target in targets
            if (lambda scene: bool(scene) and people.scene_title(scene) == wanted)(scene_records.get(store, target[0]))]


def shared_name(store, persona, place, field, cannot, errand=False):
    """Under the intake (ADR-137 D1), where she names places by name: the words for a name two of the places she can
    reach share (`group_refusal`'s), else None. `errand`: among where an errand can go."""
    from . import intake
    if store is None or not intake.on():
        return None
    targets = list(errand_targets(store.config) if errand else groups(store.config))
    if len(_titled(store, place, targets)) < 2:
        return None
    return group_refusal(store, persona, place, 'GROUP_AMBIGUOUS', field, cannot)


# A group a home turn names, as her review names places (ADR-135 landing 9): `field` is the parameter that names it,
# `cannot` what this call cannot do when the name is not one group's.
GROUP_AMBIGUOUS = '叫「%s」的群不止一个，分不出是哪一个；这一次%s。'
GROUP_UNKNOWN = '没有叫「%s」的群；%s 照抄这些里的一个：%s。'
NO_GROUPS = '（没有群）'


def group_named(store, persona, name):
    """(scene id, None) of the one group whose title (People.scene_title) is `name`; else (None, 'GROUP_AMBIGUOUS')
    when two share it, or (None, 'GROUP_UNKNOWN') with the titles there are (`group_titles`)."""
    from .people import People
    people = People(store, persona)
    wanted = ' '.join(str(name).split())
    groups = {}
    for scene in scene_records.of_kind(store, 'group'):
        groups.setdefault(people.scene_title(scene), []).append(scene['_id'])
    if len(groups.get(wanted) or ()) == 1:
        return groups[wanted][0], None
    return None, 'GROUP_AMBIGUOUS' if wanted in groups else 'GROUP_UNKNOWN'


def group_refusal(store, persona, name, code, field, cannot):
    """The words for a name that is not one group's (`group_named`'s code)."""
    from .config import echoed
    if code == 'GROUP_AMBIGUOUS':
        return GROUP_AMBIGUOUS % (echoed(name), cannot)
    from .people import People
    people = People(store, persona)
    titles = sorted({people.scene_title(scene) for scene in scene_records.of_kind(store, 'group')})
    return GROUP_UNKNOWN % (echoed(name), field, '、'.join(titles) or NO_GROUPS)


# ── errands (ADR-017, owner 2026-10-06): from a home turn the owner may have her say something elsewhere ──────
ERRAND_CHARS = 500
ERRANDS_PER_DAY = 20
ERRANDS_SHOWN = 5
ERRAND_STATES = {'answered': '发出去了，那边有人接', 'unanswered': '发出去了', 'sending': '正在发',
                 'not_sent': '没发出去', 'silent': '那边的你没发', 'notes': '那边的你没发', 'failed': '没办成（出错了）',
                 'pending': '还在路上'}
ERRAND_ENDS = {'ERRAND_LATE': 'late', 'ERRAND_INTERRUPTED': 'interrupted'}       # ADR-066 (chat.py)


def errand_targets(config):
    """(scene_id, route, channel) for every platform chat she has a route to that is not a home one: her groups
    nobody blocked, and the direct chats configured for her."""
    from . import visibility
    home = visibility.owner_private_scenes(config)
    for channel in (config.get('channels') or {}).values():
        blocked = set(channel.get('blocked_groups') or [])
        for route in (channel.get('routes') or {}).values():
            target = route.get('target') or {}
            if route.get('scene_id') in home or target.get('type') not in ('group', 'dm')                     or (target['type'] == 'group' and target.get('id') in blocked):
                continue
            yield route['scene_id'], route, channel


def find_errand(config, place, store=None):
    """Where an errand can go, by its place, or by its name when `store` is given (ADR-137 D1, map G3)."""
    targets = list(errand_targets(config))
    return next(((scene_id, route, channel) for scene_id, route, channel in targets
                 if place_id(scene_id) == place), None) or _named(store, place, targets)


def errand_places(store, persona):
    """errand_places_from_program: where an errand can go, by name."""
    from .people import People
    people = People(store, persona)
    items = []
    for scene_id, route, _ in errand_targets(store.config):
        scene = scene_records.get(store, scene_id)
        if scene:
            items.append({'place': place_id(scene_id), 'name': people.scene_title(scene),
                          'kind': '群' if route['target']['type'] == 'group' else '私聊'})
    return items


def errands_lately(store, moment):
    """Errands queued in the last day (the daily cap counts these)."""
    since = (moment - timedelta(days=1)).isoformat()
    return message_records.visits(store, 'errand', since=since).count()


def errand_text(exactly, by=None):
    """by: who at home asked, when it was not the owner (the program names them; it is never assumed)."""
    who = by or '主人'
    from . import intake
    # Under the intake (ADR-137 D1) the visit's key by the words her notice shows it under.
    where = '原话在这次串门的 「托你的原话」 里。' if intake.on() else '原话在这次串门的 request 里。'
    return ('这是%s在家里托你来这里办的一件事，不是这里有人叫你。' % who + where
            + (('原样转达：照原话发，前面带一句「%s让我转告」。' % who) if exactly else '用适合这里的话把事办了。')
            + '先看看最近的聊天；觉得这里不合适就不发。这一次带着家里的权限（回想得到家里的事），'
            '但这里的人看得到你说的每一句：家里的事别带出来，除非托你的就是这件。')


def errands_block(store, persona, moment):
    """errands_from_program at home: what came of her last errands, as program words only -- never what anyone
    there said back (ADR-017: public words reach home only through her own review)."""
    from . import errands
    from .people import People
    people = People(store, persona)
    rows = message_records.visits(store, 'errand').rows(newest_first=True, limit=ERRANDS_SHOWN,
                                                        fields=['scene_id', 'received_at', 'event.event_id', 'event.visit'])
    items = []
    for row in rows:
        scene = scene_records.get(store, row['scene_id']) or {'_id': row['scene_id']}
        state = outcome(store, {'scene_id': row['scene_id'], 'event_id': row['event']['event_id']})
        words = (errands.interrupted_words(store, row['_id'][len('in-'):]) if state == 'interrupted'
                 else errands.STATES['late'] if state == 'late' else ERRAND_STATES.get(state, state))
        items.append({'to': people.scene_title(scene), 'asked': excerpt(row['event']['visit'].get('request'), 60),
                      'state': words, 'at': _stamp(_at(row.get('received_at')))})
    return {'items': items, 'note': ERRANDS_NOTE}         if items else None


def visitor(route, channel):
    """Who a visit enters the group as: an authorized member, only so the turn is authorized there. A visit
    turn shows no speaker and no per-person blocks (context.py)."""
    blocked = set(channel.get('blocked_senders') or [])
    members = sorted(grant['person_id'] for sender, grant in route_members(route).items() if sender not in blocked)
    return members[0] if members else None


def room(store, scene, moment):
    """The room as it is now, from stored rows only."""
    since = (moment - HOUR).isoformat()
    me = character_id(store.config)
    lines = message_records.inbound(store, scene['_id'], scene['policy_epoch'], people_only=True, since=since,
                                    by=None).rows(fields=['author'])
    last_in = message_records.inbound(store, scene['_id']).first(newest_first=True, fields=['received_at'])
    mine = message_records.spoken(store, scene['_id'], author=me).first(
        newest_first=True, fields=['receipt_at', 'claimed_at', 'scene_seq'])
    called = message_records.inbound(store, scene['_id'], people_only=True, after=(mine or {}).get('scene_seq') or 0,
                                     wakes=ADDRESSED, by=None).first(fields=['_id'])
    return {'lines': len(lines), 'voices': len({row.get('author') for row in lines}),
            'last_line_at': _at((last_in or {}).get('received_at')),
            'mine_at': _at((mine or {}).get('receipt_at') or (mine or {}).get('claimed_at')),
            'called': bool(called)}


# The pace of a group (owner 2026-10-06): how old the talk is and how much was said since, so she can tell a
# line that is still the topic from one the room has moved past. Facts in words only; what counts as stale is
# hers to learn per group. A stretch is talk without a pause of PACE_GAP; PACE_ROWS bounds the look back.
PACE_VERSION = 1
PACE_GAP = timedelta(minutes=30)
PACE_ROWS = 300
SAID = ((0, '还没有别的话'), (5, '几句'), (20, '一二十句'), (60, '几十句'), (None, '很多句'))


def _span(delta):
    minutes = delta.total_seconds() / 60
    return ('%d 分钟' % round(minutes) if minutes < 60 else '%d 小时' % round(minutes / 60) if minutes < 48 * 60
            else '%d 天' % round(minutes / 1440))


def pace(store, scene, zone):
    """The group's talk as it reads now: the current stretch and, before it, the last pause and what came since."""
    from .schedule_rules import line_stamp
    rows = message_records.said(store, scene['_id'], scene['policy_epoch']).rows(
        newest_first=True, limit=PACE_ROWS, fields=['received_at', 'receipt_at'])
    times = [at for at in (_at(row.get('received_at') or row.get('receipt_at')) for row in rows) if at]
    if not times:
        return {'last_line': '还没见过有人说话'}
    # A clock stamp, not "how long ago": the block changes only when someone speaks.
    value = {'last_line': '上一句在 %s' % line_stamp(zone, times[0].isoformat())}
    stretch = 1
    while stretch < len(times) and times[stretch - 1] - times[stretch] < PACE_GAP:
        stretch += 1
    start = times[stretch - 1]
    value['this_stretch'] = '眼下这一段从 %s 开始，到现在说了%s' % (line_stamp(zone, start.isoformat()),
                                                             _tier(SAID, stretch))
    if stretch < len(times):
        before = times[stretch]
        value['before'] = '再往前停过 %s（%s 到 %s）；%s 那句之后又说了%s' % (
            _span(start - before), line_stamp(zone, before.isoformat()), line_stamp(zone, start.isoformat()),
            line_stamp(zone, before.isoformat()), _tier(SAID, stretch))
    else:
        value['before'] = '往前看的这些话中间没停过'
    return value


def episode_key(visit):
    from .ingress import episode_id
    return episode_id({'scene_id': visit['scene_id'], 'event_id': visit['event_id'], 'episode_kind': 'visit'})


def outcome(store, visit):
    """What happened on one visit, read from its turn and the room afterwards."""
    ep_id = episode_key(visit)
    ep = episode_records.get(store, ep_id, fields=['state', 'tool_calls'])
    source = message_records.get(store, 'in-' + ep_id, fields=['ingress_state', 'result_state']) or {}
    if source.get('result_state') in ERRAND_ENDS:
        return ERRAND_ENDS[source['result_state']]
    if source.get('result_state') == 'SEEN_IN_TURN':
        return 'seen'                                               # her note was read there already (ADR-091 D1)
    if not ep:
        return 'failed' if source.get('ingress_state') == 'FAILED' else 'pending'
    if ep.get('state') not in FINISHED + FAILED:
        return 'pending'
    if ep['state'] in FAILED:
        return 'failed'
    spoken = message_records.turn_parts(store, ep_id, outbound=True, by=None).rows(fields=['scene_seq', 'delivery_state'])
    said = max((row for row in spoken if row.get('delivery_state') == 'DELIVERED'),
               key=lambda row: row.get('scene_seq') or 0, default=None)
    if said:
        # a task result there is nobody's answer
        answered = message_records.inbound(store, visit['scene_id'], people_only=True, after=said['scene_seq'],
                                           by=None).first(fields=['_id'])
        return 'answered' if answered else 'unanswered'
    if spoken:
        return 'sending' if any(row.get('delivery_state') in SENDING for row in spoken) else 'not_sent'
    used = {call.get('tool') for call in (ep.get('tool_calls') or {}).values() if 'result' in call}
    return 'notes' if 'write_document' in used else 'silent'


def local_date(config, moment):
    """Her local date, for the daily counts."""
    from . import schedule_rules
    return schedule_rules.local_moment(schedule_rules.her_zone(config)['tz'], moment).date().isoformat()


def today(store, plan, date):
    """Visits made on her local date; one that never got there, or never needed to, does not count."""
    return sum(1 for visit in (plan or {}).get('visits') or []
               if visit.get('date') == date and outcome(store, visit) not in ('failed', 'seen'))


def last_visit(store, plan, scene_id):
    return next((visit for visit in reversed((plan or {}).get('visits') or [])
                 if visit['scene_id'] == scene_id and outcome(store, visit) not in ('failed', 'seen')), None)


def eligibility(store, scene, plan, settings, moment, date):
    """(can go, words). Deterministic; the view and the visit tool use the same answer. When to go is hers: the
    row shows how lively the group is, when she last spoke or came, and the time there."""
    from . import switches
    if switches.muted(store, scene['_id'], moment):
        return False, '你把这个群静音了：静音时不去，到点自己结束'
    if today(store, plan, date) >= settings['per_day']:
        return False, '今天出门的次数用完了'
    return True, '可以去'


def settings(model, policy):
    from .persona_model import effective
    return {'per_day': int(effective(model, 'heartbeat.visits_per_day', policy) or 0),
            'per_beat': int(effective(model, 'heartbeat.visits_per_beat', policy) or 1)}


def places_block(store, persona, model, policy, plan, moment, date):
    """Home view of her groups, in words; None when visits are off or she is in no group."""
    from .documents import DocumentStore
    from .group_admin import notes_slug
    from .people import People
    from .persona_model import effective
    if not effective(model, 'heartbeat.visits', policy):
        return None
    people, docs, rule, items = People(store, persona), DocumentStore(store, persona), settings(model, policy), []
    from . import schedule_rules
    home = schedule_rules.her_zone(store.config)['tz']
    for scene_id, route, channel in groups(store.config):
        scene = scene_records.get(store, scene_id)
        if not scene:
            continue
        here = room(store, scene, moment)
        can, why = eligibility(store, scene, plan, rule, moment, date)
        notes = [section.get('heading') for section in (docs.read(notes_slug(scene_id))[1] or {}).get('sections', [])
                 if section.get('heading')][:NOTE_HEADINGS]
        visit = last_visit(store, plan, scene_id)
        from . import focus, switches
        muted = switches.muted(store, scene_id, moment)
        from . import own_mute
        muted_you = own_mute.place_words(store, scene, {'tz': home}, moment)      # she can still go and look
        row = {'place': place_id(scene_id), 'group': people.scene_title(scene),
               'focus': ('静音：只有叫到你才会醒，你不先开口、不去' if muted else
                         '常驻' if focus.active(store, scene, persona) else '歇着：只有叫到你才会醒'),
               **({'muted_until_at': muted['until']} if muted and muted.get('until') else {}),
               **({'muted_you': muted_you} if muted_you else {}),
               'now': _tier(ACTIVITY, here['lines']) + ('' if here['last_line_at'] else '，还没见过有人说话'),
               **({'last_line_at': _stamp(here['last_line_at'])} if here['last_line_at'] else {}),
               'people': '最近一小时' + _tier(VOICES, here['voices']),
               **({'you_spoke_at': _stamp(here['mine_at'])} if here['mine_at'] else {'you': '你还没在这里说过话'}),
               'your_notes': notes or '你还没写过这个群的笔记',
               'can_visit': why}
        if visit:
            done = outcome(store, visit)
            # A visit whose turn has not run is not a look she took (her question, 2026-10-20).
            row['last_visit'] = ('出门了：' if done == 'pending' else '来看过：') + OUTCOMES[done]
            row['last_visit_at'] = _stamp(_at(visit['at']))
        if here['called']:
            row['called_you'] = '你上次说话以后，有人叫过你'
        items.append((not can, row))
    if not items:
        return None
    return {'items': [row for _, row in sorted(items, key=lambda item: item[0])],
            'left_today': max(0, rule['per_day'] - today(store, plan, date)),
            'this_beat': '这一拍最多去 %d 个群' % rule['per_beat'],
            'note': PLACES_NOTE}


def last_visits_block(store, persona, plan, moment):
    """Her recent visits, brought home: where, when, what happened. A note read in another turn there was not an
    outing (ADR-091 D1): what came of it is on the note, in notes_sent_from_program."""
    from .people import People
    shown = []
    for visit in reversed((plan or {}).get('visits') or []):
        done = outcome(store, visit)
        if done != 'seen':
            shown.append((visit, done))
        if len(shown) == 3:
            break
    if not shown:
        return None
    people = People(store, persona)
    rows = []
    for visit, done in shown:
        scene = scene_records.get(store, visit['scene_id'])
        rows.append({'group': people.scene_title(scene), 'at': _stamp(_at(visit['at'])),
                     'went_to': INTENTS.get(visit.get('intent'), ''), 'what': OUTCOMES[done]})
    return {'items': rows, 'note': VISITS_NOTE}


CONDENSE_VISIT_TEXT = ('这是程序带你来的，不是有人叫你，也不是新的授权：这个群的对话过了你同意的长度线，群里安静下来以后'
                       '就会压缩，更早的原话会变成一段摘要。压之前先看看最近的聊天和你写的群笔记，把值得留下的（谁是谁、'
                       '聊过什么、这里的说法）写进群笔记；不用说话，想说也可以，没有合适的话就不说。')


def visit_text(intent, topic):
    if intent == 'condense':
        return CONDENSE_VISIT_TEXT
    return ('这是你自己从家里决定出门来这个群看看，不是有人叫你，也不是新的授权。你出门时的打算：%s%s。'
            '先看看最近的聊天、这里的现场和你写的群笔记，再决定：说一句、发一张图、'
            '只把看到的写进群笔记，或者什么都不说。没有合适的话就别硬说。'
            % (INTENTS[intent], '；你想聊的话头：' + topic if topic else ''))


def visit_block(store, scene, visit, moment):
    """The room for a visit turn: Kazusa-style labels in words, about this group only."""
    here = room(store, scene, moment)
    block = {'why': INTENTS.get(visit.get('intent'), ''),
             'here_now': {'activity': _tier(ACTIVITY, here['lines']),
                          'last_line': ('上一句是%s' % _ago(moment, here['last_line_at'])) if here['last_line_at'] else '还没见过有人说话',
                          'people': '最近一小时' + _tier(VOICES, here['voices']),
                          'you': ('你%s在这里说过话' % _ago(moment, here['mine_at'])) if here['mine_at'] else '你还没在这里说过话'},
             'basis': '你上次说话以后，有人叫过你' if here['called'] else '没人叫你：开口是你自己的主意',
             'note': ('这是你自己出门来的。先读懂这里在聊什么、是谁在说，再决定要不要开口；接不上就别硬接，'
                      '沉默也是正常结果。看到值得记的（谁是谁、聊什么、什么话题和图合适），可以写进群笔记。')}
    if visit.get('intent') == 'errand':
        who = visit.get('by') or '主人'
        from .errands import OPENING
        block.update(basis='%s托你办的：不是这里有人叫你' % who, request=visit.get('request') or '',
                     how=('原样转达，前面带「%s让我转告」' % who) if visit.get('exactly') else '用适合这里的话说',
                     carries=OPENING,
                     note='这是%s托你来办的事。先读懂这里在聊什么，再用合适的方式把话带到；不合适就不发。' % who)
    if visit.get('intent') == 'note':
        # ADR-018: what the note says is in note_from_program, with where she wrote it.
        block.update(basis='你自己在别处写的便条叫你来的：不是这里有人叫你',
                     note='先读懂这里在聊什么，再决定便条上的事在这里怎么办；不合适就不说。')
    if visit.get('intent') == 'condense':
        block.update(basis='程序带你来的：压缩之前先记笔记，不是这里有人叫你',
                     note='先读最近的聊天，把值得留下的写进群笔记；说不说话随你，没有合适的话就不说。')
    if visit.get('topic'):
        block['topic'] = visit['topic']
    if visit.get('artifact_id'):
        from .records import artifacts as artifact_records
        if (artifact_records.get(store, visit['artifact_id'], fields=['kind']) or {}).get('kind') == 'file':
            block['file'] = {'artifact_id': visit['artifact_id'],
                             'note': '这是托你一起带过去的那个文件，用 speak 的 file 发；看了现场觉得不合适也可以不发。'}
        else:
            block['picture'] = {'artifact_id': visit['artifact_id'],
                                'note': ('这是托你一起带过去的那张图，用 speak 的 picture 发；看了现场觉得不合适也可以不发。'
                                         if visit.get('intent') == 'errand' else
                                         '这是你出门时想分享的那张图；发不发、配什么话，看了现场再定。')}
    return block


def record(plan, scene_id, event_id, intent, moment, date):
    """The plan's ledger after one visit (newest last, bounded); today's count is read from it."""
    visits = [*((plan or {}).get('visits') or []), {'scene_id': scene_id, 'event_id': event_id, 'intent': intent,
                                                    'at': moment.isoformat(), 'date': date}][-VISITS_KEPT:]
    return {'visits': visits}


# ── what she did elsewhere (owner 2026-10-06) ────────────────────────────────────────────────────
# A home turn otherwise knows nothing of her own doings outside: shown the pictures she made, she took them
# for another person's. Only her own actions, as program words -- nobody else's words (ADR-017).
ELSEWHERE_HOURS = 6
ELSEWHERE_NOTE = ('这是你自己最近 %d 小时在别的对话里做过的事（只有你做的，没有别人的话）。每个对话只看得到'
                  '自己那一块，这里补上你在别处干过什么；都是你。' % ELSEWHERE_HOURS)
ELSEWHERE_PLACES = 5


def _lines_word(count):
    return '一句' if count == 1 else '几句' if count <= 4 else '十来句' if count <= 15 else '很多句'


def elsewhere(store, persona, moment, home, private=()):
    """elsewhere_from_program: per other conversation in the last hours (groups, others' chats and her other home
    lines alike; `home` is the one she is in), what she said, sent and handed over."""
    from .people import People
    since = (moment - timedelta(hours=ELSEWHERE_HOURS)).isoformat()
    me = character_id(store.config)
    places = {}
    for row in message_records.spoken(store, author=me, receipt_since=since, not_in=list(home), by=None).rows(
            fields=['scene_id', 'receipt_at', 'attachment', 'sticker', 'errand', 'file']):
        place = places.setdefault(row['scene_id'], {'lines': 0, 'pictures': 0, 'stickers': 0, 'files': 0, 'tasks': [],
                                                    'last': None, 'errand': 0})
        place['errand'] += 1 if row.get('errand') else 0
        if isinstance(row.get('sticker'), dict):
            place['stickers'] += 1
        elif isinstance(row.get('file'), dict):
            place['files'] += 1
        elif row.get('attachment'):
            place['pictures'] += 1
        else:
            place['lines'] += 1
        at = _at(row.get('receipt_at'))
        place['last'] = max(filter(None, (place['last'], at)), default=None)
    for task in task_records.created(store, since, scenes=list(places), besides=list(home)).each(
            fields=['scene_id', 'title', 'state', 'feedback_state', 'cancel_reason']):
        if task.get('title'):
            from .handover import status_words      # the same words as her task list (ADR-030 D7)
            places[task['scene_id']]['tasks'].append('%s（%s）' % (excerpt(task['title'], 40), status_words(task)))
    if not places:
        return None
    people = People(store, persona)
    items = []
    for scene_id, place in sorted(places.items(), key=lambda kv: kv[1]['last'] or moment, reverse=True)[:ELSEWHERE_PLACES]:
        scene = scene_records.get(store, scene_id) or {'_id': scene_id}
        did = []
        if place['lines']:
            did.append('说了%s' % _lines_word(place['lines']))
        if place['pictures']:
            did.append('发了%d张你自己画的图' % place['pictures'])
        if place['stickers']:
            did.append('发了%d个表情包' % place['stickers'])
        if place['files']:
            did.append('发了%d个文件' % place['files'])
        if place['errand']:
            did.append('其中%d条是家里托你去说的（差事）' % place['errand'])
        item = {'where': people.scene_title(scene) + ('（家里）' if scene_id in private else ''), 'you': '，'.join(did) or '没说话',
                **({'last_at': _stamp(place['last'])} if place['last'] else {})}
        if place['tasks']:
            item['handed_over'] = place['tasks'][:3]
        items.append(item)
    return {'items': items,
            'note': ELSEWHERE_NOTE}
