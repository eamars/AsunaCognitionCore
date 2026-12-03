"""Business ownership for native DSH reminders; no host time wheel.

ADR-005 P3 起，这里同时是"自然语言安排"的落点：角色在 DECIDE 里给出 intent + 计时，
本模块把它换算成 plans 行与**原生那一次钟点**；每日/每周到期后由本模块再挂一次原生单次。
计时与唤醒仍然只有 DSH 一个时钟——这里没有线程、没有轮询、没有第二个 scheduler。
"""
from __future__ import annotations

import contextlib
import re
import threading

from . import clock
from . import intake as _intake
from .channels import route_for_scene, route_members
from .integration import event_profile
from .state import Conflict, Denied, now
from .records import scenes as scene_records
from .records import messages as message_records
from .records import episodes as episode_records
from .records import receipts as receipt_records
from .records import plans as plan_records
from .records import tasks as task_records

from . import schedule_rules

# Her rhythm plans belong to the program (ADR-012 §4.3): she never sees them in her plan list, so she cannot
# cancel or retime them there; she sets the heartbeat's pace through her policy keys.
RHYTHM_KINDS = ('presence', 'settlement', 'self_development', 'condense')
# ADR-021: night self-development stages ride one native tick; each tick decides whether a stage is due.
NIGHT_PLAN = 'plan-asuna-self-development-night'
NIGHT_TICK_SECONDS = 600
# A logged firing the callback has not brought for this long is handed on by the rhythm watch (ADR-119 F10); the
# watch runs every host.RHYTHM_WATCH_SECONDS, so a live callback, which takes seconds, is never overtaken.
HANDOFF_LATE_SECONDS = 300
HANDOFF_UNSEEN = '定时那一拍没把它递过来，原因没记下来'
INTENT_CHARS = 1000
NOT_IN_SCOPE = 'SCHEDULE_PLAN_NOT_IN_SCOPE: 「%s」不是这个对话里的安排（别处建的要在那里改）；照抄你的计划里的 plan_id'
SOURCE_STALE = 'SCHEDULE_SOURCE_STALE: 这个对话的授权刚变过（不是你的错），这次安排不了；重试也一样，下次再安排'
NATIVE_INCOMPLETE = ('NATIVE_SCHEDULE_CREATE_INCOMPLETE: 定时服务没有确认这条提醒（不是你的错）；再试一次，'
                     '还不行就在回话里说没安排上')


def intent_problem(intent):
    """What is wrong with a plan's intent, with its length and the length she is asked for."""
    if not isinstance(intent, str) or not intent.strip():
        return 'intent 要写届时要重新考虑的事（文字，不能空）'
    from .config import soft, too_long
    return too_long('intent', intent.strip(), INTENT_CHARS, soft(INTENT_CHARS), as_list=True)


def night_stage_busy(store):
    """Why a night stage would stack on an earlier one, or None: a self-development turn or its task still at work,
    or one of her publications still being activated. One waiting for a Host restart does not hold the night: only
    that project takes no new publication until then (floor.js publish, waiting_restart)."""
    # A turn still at work (one waiting on its task is judged by the task below).
    if episode_records.open(store, ['ATTENDING', 'PREPARED', 'TURN'],
                            kind='self_development').first(fields=['_id']):
        return 'STAGE_BUSY'
    # Only a queued or running task is at work: one a restart cut comes back to her (ADR-112 §12.3), and counted as
    # busy, a task waiting for her held every later night stage, the one place she would see it (ADR-112 C5).
    for task in task_records.in_states(store, ['READY', 'RUNNING']).each(fields=['episode_id']):
        if (episode_records.get(store, task.get('episode_id'), fields=['episode_kind']) or {}).get(
                'episode_kind') == 'self_development':
            return 'STAGE_BUSY'
    if receipt_records.sink_of_kind(store, 'self_development_publish', state='APPLIED').first(fields=['_id']):
        return 'PUBLISH_NOT_RUNNING'
    return None


def waiting_restart(store):
    """Her publications that run only once the Host restarts: [(project, published_at)], oldest first."""
    rows = receipt_records.sink_of_kind(store, 'self_development_publish', state='HOST_RESTART_REQUIRED',
                                        by='published_at').rows(fields=['project', 'published_at'])
    return [(row.get('project'), row.get('published_at')) for row in rows]
PRESENCE_PLAN = 'plan-asuna-presence'
HEARTBEAT_BEATS_PER_DAY = 24          # beats that reach the model, per local day
HEARTBEAT_GRACE_SECONDS = 300         # a heartbeat silent for two beats and this long is rebuilt
# How her reminders are named in DSH's own task page (ADR-012 §8), where the owner sees each one's next run
# and delivery records. Her own plans are named by what she wrote; her rhythms by what they are.
# Her rhythm tasks' names in DSH's task page, in the language of the browser that last opened the Web UI: the Host
# gives them from the core's locale files (ui-language.js, set_titles). The night tick only asks whether a night stage
# is due (ADR-021), so it is named apart from the daily turn.
RHYTHM_TITLES = {'presence': 'Heartbeat', 'settlement': 'Nightly settlement', 'condense': 'Condense quiet groups',
                 'self_development': 'Daily self-improvement', 'self_development_night': 'Night self-improvement check'}


RHYTHM_KINDS = ('presence', 'settlement', 'self_development', 'condense')


def set_titles(titles):
    """The Host's words for her rhythm tasks; keys it does not know are ignored."""
    for key, value in (titles or {}).items():
        if key in RHYTHM_TITLES and isinstance(value, str) and value.strip():
            RHYTHM_TITLES[key] = value.strip()[:TITLE_CHARS]
TITLE_CHARS = 60
LEGACY_TITLE = 'Asuna · '
# An in-place timing change names DSH's own timing kind (its `every` carries every_seconds).
NATIVE_KIND = {'every_seconds': 'every'}
# The native kinds DSH repeats by itself (ADR-119 F10): the shown next run moves on and each firing is counted.
SELF_REPEATING = ('daily', 'weekly', 'every')


def plan_title(plan):
    if plan.get('kind') == 'self_development' and plan.get('night'):
        return RHYTHM_TITLES['self_development_night']
    if plan.get('kind') in RHYTHM_TITLES:
        return RHYTHM_TITLES[plan['kind']]
    # Her words as she wrote them, without Markdown's bold and code marks, which a plain-text title shows raw.
    line = ' '.join(re.sub(r'\*\*|`', '', str(plan.get('intent') or '')).split())
    return (line[:TITLE_CHARS] + '…' if len(line) > TITLE_CHARS else line) or LEGACY_TITLE + plan.get('_id', '')


def _matches(native, timing):
    """Whether the native record still runs at this pace (the owner may have edited it in the task page)."""
    key, value = next(iter(timing.items()))
    if key == 'every_seconds':
        return native.get('kind') == 'every' and native.get('everySeconds') == value
    return True


def _take(log, e):
    """One more row of the scheduler session's log, and what it changes of what the log says (_grouped's rules)."""
    log['events'].append(e)
    log['seq'] = e['seq']
    data = e['data']
    if data.get('operation') == 'create':
        log['creates'][data['schedule']['id']] = data['schedule']
    elif data.get('operation') == 'update' and data.get('schedule', {}).get('id') in log['creates']:
        log['creates'][data['schedule']['id']] = data['schedule']
    elif data.get('operation') == 'dispatch':
        log['dispatched'].add(data.get('id'))
    elif data.get('operation') == 'delete':
        log['deleted'].add(data.get('id'))


class _Log(list):
    """The rows read so far, as a list, with what they say as of this reading."""

    def __init__(self, log):
        super().__init__(log['events'])
        self.creates, self.dispatched, self.deleted = dict(log['creates']), set(log['dispatched']), set(log['deleted'])


class ScheduleService:
    handoff_refused = None            # (when, cause) of the last refused callback in this process
    native_log = None                 # the scheduler session's rows read so far, and what they say (_native_events)
    log_lock = threading.Lock()       # one service per worker

    def __init__(self, app, controller, *, lane=None):
        self.app, self.controller, self.store = app, controller, app.store
        self.deliver_lock = threading.RLock()
        self.rhythm_lock = threading.RLock()
        self.server = self.thread = None
        self.lane = lane
        if lane is None:
            raise ValueError('NATIVE_HOST_SCHEDULE_REQUIRED')
        self.reconcile()
        self.ensure_self_development()
        self.ensure_night_development()
        for ensure in (self.ensure_presence, self.ensure_settlement, self.ensure_condense):
            try:
                ensure()
            except Exception as exc:          # a refused heartbeat/settlement plan never blocks the host
                self.store.audit('rhythm-plans', 'rhythm.plan_refused', {'plan': ensure.__name__, 'error': str(exc)[:300]})

    def close(self):
        if self.lane:
            self.lane.close()

    def _native_events(self, session=None):
        """The scheduler session's `asuna/schedule` rows, in log order (ADR-122): read whole once, then only the rows
        after the last one read (`after`), kept with what they say (_grouped). A Host that sends them all is read the
        same way (each row is taken once, by its sequence number); rows without one are read whole every time.
        `session`: one named before the current one (a reminder it delivered while the session moved), read whole."""
        if session and session != self.lane.scheduler_session:
            events = self.lane.schedule('/schedule/events', None, session=session)
            if not isinstance(events, list):
                raise ValueError('INVALID_NATIVE_SCHEDULE_LOG')
            return events
        session = self.lane.scheduler_session
        with self.log_lock:
            log = self.native_log if self.native_log and self.native_log['session'] == session else None
            events = self.lane.schedule('/schedule/events', {'after': log['seq']} if log else None)
            if not isinstance(events, list):
                raise ValueError('INVALID_NATIVE_SCHEDULE_LOG')
            if not all(isinstance(e, dict) and type(e.get('seq')) is int for e in events):
                self.native_log = None
                return events
            if log is None:
                log = {'session': session, 'seq': -1, 'events': [], 'creates': {}, 'dispatched': set(), 'deleted': set()}
            for e in events:
                if e['seq'] > log['seq']:
                    _take(log, e)
            self.native_log = log
            # Copies: a later reading adds to the log while a caller still reads these.
            return _Log(log)

    def _grouped(self, events):
        """原生事件日志分三份：建过哪些、派发过哪些、删过哪些——认领与版本护栏只看这三样。"""
        if isinstance(events, _Log):
            return events.creates, events.dispatched, events.deleted
        creates = {e['data']['schedule']['id']: e['data']['schedule'] for e in events
                   if e['data'].get('operation') == 'create'}
        for e in events:
            # An in-place update keeps the id; it is neither a delete nor a second create.
            if e['data'].get('operation') == 'update' and e['data'].get('schedule', {}).get('id') in creates:
                creates[e['data']['schedule']['id']] = e['data']['schedule']
        dispatched = {e['data'].get('id') for e in events if e['data'].get('operation') == 'dispatch'}
        deleted = {e['data'].get('id') for e in events if e['data'].get('operation') == 'delete'}
        return creates, dispatched, deleted

    def _live(self, plan_id, creates, dispatched, deleted, exclude=None):
        """这个计划名下还活着（建过、没派发、没删）的原生记录，按事件顺序从旧到新。"""
        return [row for native_id, row in creates.items()
                if native_id not in dispatched and native_id not in deleted and native_id != exclude
                and row.get('prompt') == 'ASUNA_PLAN:' + plan_id]

    def _created(self, plan_id, events):
        matches = [e['data']['schedule'] for e in events
                   if e['data'].get('operation') == 'create'
                   and e['data'].get('schedule', {}).get('prompt') == 'ASUNA_PLAN:' + plan_id]
        if len(matches) > 1:
            raise ValueError('DUPLICATE_NATIVE_PLAN')
        return matches[0] if matches else None

    def _create_native(self, plan_id, timing):
        plan = plan_records.get(self.store, plan_id) or {'_id': plan_id}
        return self.lane.schedule('/schedule/create', {'plan_id': plan_id, 'title': plan_title(plan), **timing})

    def her(self):
        """她的钟面（schedule_rules.her_zone）：每个场景都一样。一条计划自己存着的钟面另算（plan_zone）。"""
        return schedule_rules.her_zone(self.app.config)

    def ensure_self_development(self):
        """Register one native recurring opportunity, with no second host clock."""
        settings = self.app.config.get('self_development', {})
        if not settings.get('enabled'):
            # Switched off, its plan goes as the other rhythms' do (ADR-119 F10), with its rhythm.disabled line.
            self._retire('plan-asuna-self-development', 'self_development disabled')
            return
        # ADR-009 §10.3: policy > persona model > 1440 min.
        from .persona_model import self_development_minutes
        from .render import model_and_policy
        minutes, _ = self_development_minutes(*model_and_policy(self.store, self.controller.settings['persona']))
        interval = int(minutes) * 60
        if type(interval) is not int or not schedule_rules.MIN_INTERVAL_SECONDS <= interval <= schedule_rules.MAX_INTERVAL_SECONDS:
            raise ValueError('SELF_DEVELOPMENT_INTERVAL_INVALID')
        self._ensure_development_plan('plan-asuna-self-development', interval, '回顾近期经历，自主决定是否继续自我开发')

    def ensure_night_development(self):
        """ADR-021: a native tick every NIGHT_TICK_SECONDS; each tick asks whether a night stage is due (_night_stage),
        so her own window and pace apply at once, with no record to re-arm."""
        settings = self.app.config.get('self_development', {})
        if not settings.get('enabled') or settings.get('night') is False:
            # Her night_hours = 0 keeps the plan (her pace, NIGHT_OFF); the owner's switch removes it.
            self._retire(NIGHT_PLAN, 'self_development disabled' if not settings.get('enabled') else 'night disabled')
            return
        self._ensure_development_plan(NIGHT_PLAN, NIGHT_TICK_SECONDS, '夜里分段自我开发：每段只做一件事', night=True)

    def _ensure_development_plan(self, plan_id, interval, intent, **fields):
        scene_id, person_id = self.controller.settings['scene_id'], self.controller.settings['person_id']
        scene = scene_records.authorize(self.store, scene_id, person_id)
        plan = plan_records.get(self.store, plan_id)
        if plan and (plan.get('kind') != 'self_development' or plan['scene_id'] != scene_id
                     or plan['person_id'] != person_id or plan['policy_epoch'] != scene['policy_epoch']):
            raise Denied('SELF_DEVELOPMENT_PLAN_BINDING_CHANGED')
        if not plan:
            plan = plan_records.save(self.store, {'_id': plan_id, 'kind': 'self_development',
                'scene_id': scene_id, 'person_id': person_id, 'scope_key': scene['scope_key'],
                'policy_epoch': scene['policy_epoch'], 'status': 'CREATING', 'intent': intent,
                'rule': {'every_seconds': interval}, 'plan_version': 1, **fields,
                'created_at': now()}, stream=plan_id)
        events=self._native_events()
        creates, _, deleted=self._grouped(events)
        if plan.get('schedule_id') in creates and plan['schedule_id'] not in deleted:
            if plan['rule'].get('every_seconds') != interval:
                # Her interval changed (set_policy, or the persona model): the live record is retimed in place
                # (ADR-119 F14); DSH rebuilds it from now, so the next run is now plus the new interval.
                native = self.lane.schedule('/schedule/update', {'id': plan['schedule_id'],
                    'change': {'kind': 'every', 'every_seconds': interval}})
                if not isinstance(native, dict) or native.get('id') != plan['schedule_id']:
                    raise ValueError('NATIVE_SCHEDULE_UPDATE_FAILED')
                current = plan_records.get(self.store, plan_id)
                plan = plan_records.save(self.store, {**current, 'rule': {'every_seconds': interval},
                    'next_fire_at': native.get('scheduledAt'), 'scheduled_at': native.get('scheduledAt')},
                    expected=current['revision'], stream=plan_id)
                self.store.audit(plan_id, 'rhythm.retimed', {'from': current['rule'], 'to': plan['rule']},
                                 plan['scope_key'])
            if not plan.get('native_recurring'):
                # A record from before ADR-119 F10 lacks the two shown fields; the count starts now, not back-filled.
                plan_records.save(self.store, {**plan, 'native_recurring': True, 'fire_count_since': now(),
                    'next_fire_at': creates[plan['schedule_id']].get('scheduledAt')},
                    expected=plan['revision'], stream=plan_id)
            return
        native = (self._created(plan_id,events) if not plan.get('schedule_id') else None) or self._create_native(
            plan_id, {'every_seconds': interval})
        if not isinstance(native, dict) or not native.get('id'):
            raise ValueError('NATIVE_SELF_DEVELOPMENT_CREATE_INCOMPLETE')
        current = plan_records.get(self.store, plan_id)
        if current['rule'].get('every_seconds') != interval:
            self.store.audit(plan_id, 'rhythm.retimed', {'from': current['rule'], 'to': {'every_seconds': interval}},
                             current['scope_key'])
        plan_records.save(self.store, {**current, 'schedule_id': native['id'], 'native_scheduler_session': self.lane.scheduler_session,
            'scheduled_at': native['scheduledAt'], 'next_fire_at': native['scheduledAt'], 'native_recurring': True,
            'rule': {'every_seconds': interval}, 'status': 'ACTIVE'}, expected=current['revision'], stream=plan_id)

    def _night_stage(self, plan, occurrence):
        """One night stage when it is due (ADR-021): inside her window, her pace after the last stage, and nothing of
        an earlier stage still open; otherwise the reason it is not (recorded on the plan, no model call)."""
        from .persona_model import effective
        from .rhythm import NIGHT_STAGE_TEXT
        if (self.app.config.get('self_development') or {}).get('night') is False:
            return 'NIGHT_OFF'
        _, model, policy = self._persona()
        start = int(effective(model, 'self_development.night_start_hour', policy) or 0)
        hours = int(effective(model, 'self_development.night_hours', policy) or 0)
        every = int(effective(model, 'self_development.night_every_min', policy) or 30)
        if hours <= 0:
            return 'NIGHT_OFF'
        her = self.her()['tz']
        moment = schedule_rules._aware(now())
        local = schedule_rules.local_moment(her, moment)
        into = ((local.hour - start) % 24) * 60 + local.minute
        if into >= hours * 60:
            return 'OUTSIDE_NIGHT'
        last = plan.get('last_stage_at')
        if last and (moment - schedule_rules._aware(last)).total_seconds() < every * 60 - NIGHT_TICK_SECONDS // 2:
            return 'NOT_DUE'
        busy = night_stage_busy(self.store)
        if busy:
            return busy
        left = hours * 60 - into
        stage = {'window': '%02d:00–%02d:00' % (start, (start + hours) % 24), 'every_min': every,
                 'last_stage': left <= every}
        waiting = [{'project': project, 'published': schedule_rules.local_moment(
                        her, schedule_rules._aware(at)).strftime('%H:%M')
                    if at else ''} for project, at in waiting_restart(self.store)]
        if waiting:
            stage['waiting_restart'] = waiting
        self.controller.offer_self_development('self-development:night:' + occurrence, text=NIGHT_STAGE_TEXT,
                                               stage=stage)
        current = plan_records.get(self.store, plan['_id'])
        plan_records.save(self.store, {**current, 'last_stage_at': now()}, expected=current['revision'], stream=plan['_id'])
        return 'ENQUEUED'

    # ── ADR-009 §10: heartbeat (presence) and nightly settlement ─────
    def _persona(self):
        from .render import model_and_policy
        persona = self.controller.settings['persona']
        return persona, *model_and_policy(self.store, persona)

    def _owner_private_target(self, scene_id, label):
        from . import visibility
        scene = scene_records.get(self.store, scene_id)
        if not scene:
            raise Denied(label + '_TARGET_UNKNOWN')
        person = self.app.config['chat']['person_id'] if scene_id == self.app.config['chat']['scene_id'] else scene['members'][0]
        if visibility.session_class(self.app.config, self.store, scene, person) != visibility.OWNER_PRIVATE:
            raise Denied(label + '_TARGET_NOT_OWNER_PRIVATE')
        return scene, person

    def _rhythm_plan(self, plan_id, kind, scene, person, rule, timing, extra=None):
        """Create the plan and its native rule, or retime it in place with schedule_update."""
        plan = plan_records.get(self.store, plan_id)
        if plan and (plan['scene_id'] != scene['_id'] or plan.get('kind') != kind):
            self.cancel(plan_id, plan['scene_id'], plan['person_id'], plan['policy_epoch'])
            plan = None
        if plan and plan['status'] == 'CANCELLED':
            plan_records.save(self.store, {**plan, 'status': 'CREATING', 'schedule_id': None, 'rule': rule, **(extra or {})},
                           expected=plan['revision'], stream=plan_id)
            plan = plan_records.get(self.store, plan_id)
        if not plan:
            plan = plan_records.save(self.store, {'_id': plan_id, 'kind': kind, 'scene_id': scene['_id'], 'person_id': person,
                'scope_key': scene['scope_key'], 'policy_epoch': scene['policy_epoch'], 'status': 'CREATING',
                'intent': {'presence': '在场机会（心跳）', 'settlement': '夜间沉淀', 'condense': '安静了的群压一压对话'}[kind],
                'rule': rule,
                'plan_version': 1, 'created_at': now(), **(extra or {})}, stream=plan_id)
        creates, _, deleted = self._grouped(self._native_events())
        live = plan.get('schedule_id') in creates and plan['schedule_id'] not in deleted
        native = creates.get(plan.get('schedule_id')) or {}
        title = RHYTHM_TITLES[kind]
        if live and plan['rule'] == rule and _matches(native, timing):
            if native.get('title') != title:
                named = self.lane.schedule('/schedule/update', {'id': plan['schedule_id'], 'title': title})
                if isinstance(named, dict) and named.get('id') == plan['schedule_id'] and named.get('scheduledAt'):
                    native = named
                else:                         # a refused rename is said, not taken for done
                    self.store.audit(plan_id, 'rhythm.rename_refused', {'result': named}, plan['scope_key'])
            if native.get('scheduledAt') and native['scheduledAt'] != plan.get('next_fire_at'):
                current = plan_records.get(self.store, plan_id)
                plan = plan_records.save(self.store, {**current, 'next_fire_at': native['scheduledAt']},
                                      expected=current['revision'], stream=plan_id)
            return plan
        if live:
            key = next(iter(timing))
            native = self.lane.schedule('/schedule/update', {'id': plan['schedule_id'], 'title': title,
                                                             'change': {'kind': NATIVE_KIND.get(key, key), **timing}})
            if not isinstance(native, dict) or native.get('id') != plan['schedule_id']:
                raise ValueError('NATIVE_SCHEDULE_UPDATE_FAILED')
            # Her pace changed, or the record drifted from it (edited in the task page): her pace holds.
            self.store.audit(plan_id, 'rhythm.retimed', {'from': plan['rule'], 'to': rule,
                                                         'drift': plan['rule'] == rule}, plan['scope_key'])
        else:
            native = self._create_native(plan_id, timing)
            if not isinstance(native, dict) or not native.get('id'):
                raise ValueError('NATIVE_SCHEDULE_CREATE_INCOMPLETE')
        current = plan_records.get(self.store, plan_id)
        return plan_records.save(self.store, {**current, 'rule': rule, 'schedule_id': native['id'], 'status': 'ACTIVE',
            'native_scheduler_session': self.lane.scheduler_session, 'scheduled_at': native.get('scheduledAt'),
            'next_fire_at': native.get('scheduledAt'), 'native_recurring': True, **(extra or {})},
            expected=current['revision'], stream=plan_id)

    def _retire(self, plan_id, reason):
        plan = plan_records.get(self.store, plan_id)
        if plan and plan['status'] not in ('CANCELLED',):
            self.cancel(plan_id, plan['scene_id'], plan['person_id'], plan['policy_epoch'])
            self.store.audit(plan_id, 'rhythm.disabled', {'reason': reason}, plan['scope_key'])

    def ensure_presence(self):
        """Heartbeat needs the persona model (heartbeat.enabled) and the owner's local target scene."""
        from .persona_data import persona_runtime
        from .persona_model import HEARTBEAT_EVERY_MIN, effective
        persona, model, policy = self._persona()
        target = persona_runtime(self.app.config, persona).get('heartbeat_target')
        if not (effective(model, 'heartbeat.enabled', policy) and target):
            self._retire('plan-asuna-presence', 'heartbeat disabled or no heartbeat_target')
            return None
        scene, person = self._owner_private_target(target, 'PRESENCE')
        low, high = HEARTBEAT_EVERY_MIN
        every = min(high, max(low, int(effective(model, 'heartbeat.every_min', policy) or 60))) * 60
        with self.rhythm_lock:
            return self._rhythm_plan(PRESENCE_PLAN, 'presence', scene, person, {'every_seconds': every},
                                     {'every_seconds': every})

    def pause_presence(self, minutes):
        """Her heartbeat.pause_min: beats keep ticking but skip until then, and resume by themselves."""
        plan = plan_records.get(self.store, PRESENCE_PLAN)
        if not plan or plan['status'] != 'ACTIVE':
            return None
        until = schedule_rules.minutes_later(minutes, now()) if minutes else None
        plan_records.save(self.store, {**plan, 'paused_until': until}, expected=plan['revision'], stream=plan['_id'])
        self.store.audit(plan['_id'], 'rhythm.paused' if until else 'rhythm.resumed', {'until': until}, plan['scope_key'])
        return until

    def watch_rhythm(self, deep=False):
        """Watchdog (ADR-012 §4.3): a heartbeat that went quiet for two beats is rebuilt, and she is told.
        Called after every turn and at every other rhythm dispatch (a database read), and with deep=True from
        the host's existing watch thread, which also recreates a deleted native record, restores her pace on
        one edited elsewhere and keeps the shown next run current. It never raises into its caller."""
        try:
            with self.rhythm_lock:
                if deep:
                    self.ensure_presence()
                watched = self._watch_presence()
        except Exception as exc:
            self.store.audit('rhythm-plans', 'rhythm.watch_failed', {'error': str(exc)[:300]})
            watched = None
        if deep:
            try:                        # a changed interval reaches the live plan (ADR-119 F14), its own failure
                self.ensure_self_development()
            except Exception as exc:
                self.store.audit('rhythm-plans', 'rhythm.watch_failed', {'error': str(exc)[:300]})
            try:
                self.hand_on_late()
            except Exception as exc:
                self.store.audit('rhythm-plans', 'schedule.handoff_watch_failed', {'error': str(exc)[:300]})
        return watched

    def hand_on_late(self):
        """Each firing DSH logged that its callback has not brought within HANDOFF_LATE_SECONDS is delivered now, by
        the path a start uses (ADR-119 F10): a scheduler turn that ended before its hook, or a refused callback, no
        longer waits for the next start. `_deliver` takes each seq at most once."""
        events = self._native_events()
        creates = self._grouped(events)[0]
        moment = schedule_rules._aware(now())
        plans = {}
        for event in events:
            data = event['data']
            if data.get('operation') != 'dispatch' or not data.get('acceptedAt'):
                continue
            prompt = (creates.get(data.get('id')) or {}).get('prompt', '')
            if not prompt.startswith('ASUNA_PLAN:'):
                continue
            plan_id = prompt.removeprefix('ASUNA_PLAN:')
            if plan_id not in plans:
                plans[plan_id] = plan_records.get(self.store, plan_id,
                                                  fields=['last_dispatch_seq', 'last_dispatch_session', 'status'])
            plan = plans[plan_id]
            if not plan or plan['status'] in ('CANCELLED', 'FIRED') \
                    or event['seq'] <= self._last_seq(plan, self.lane.scheduler_session):
                continue
            try:
                due = schedule_rules._aware(data['acceptedAt'])
            except ValueError:
                continue
            if (moment - due).total_seconds() < HANDOFF_LATE_SECONDS:
                continue
            refused = self.handoff_refused
            why = '代码 ' + refused[1] if refused and refused[0] >= due else HANDOFF_UNSEEN
            self.store.audit(plan_id, 'schedule.handoff_late', {'seq': event['seq'], 'due': data['acceptedAt'],
                                                                'why': why}, None)
            try:
                self._deliver(event['seq'], data['id'], creates, late={'due': data['acceptedAt'], 'why': why})
            except Exception as exc:            # one firing's failure stays its own; the others are still handed on
                self.store.audit(plan_id, 'schedule.handoff_failed', {'seq': event['seq'], 'error': str(exc)[:300]})
            plans.pop(plan_id, None)            # read again: the delivery moved its seq on

    def _watch_presence(self):
        plan = plan_records.get(self.store, PRESENCE_PLAN)
        if not plan or plan.get('status') != 'ACTIVE' or not plan.get('schedule_id'):
            return None
        every = int((plan.get('rule') or {}).get('every_seconds') or 0)
        since = plan.get('last_occurrence_at') or plan.get('scheduled_at')
        if not every or not since:
            return None
        moment = schedule_rules._aware(now())
        limit = 2 * every + HEARTBEAT_GRACE_SECONDS
        if (moment - schedule_rules._aware(since)).total_seconds() <= limit:
            return None
        if plan.get('missed_at') and (moment - schedule_rules._aware(plan['missed_at'])).total_seconds() <= limit:
            return None                       # already rebuilt for this silence; try again after another two beats
        self.store.audit(plan['_id'], 'rhythm.heartbeat_missed', {'since': since, 'every_seconds': every,
            'native_schedule_id': plan['schedule_id']}, plan['scope_key'])
        try:                                  # the record may look alive and still not fire: replace it
            self.lane.schedule('/schedule/delete', {'id': plan['schedule_id']})
        except Exception:
            pass
        rebuilt = self.ensure_presence()
        current = plan_records.get(self.store, PRESENCE_PLAN)
        plan_records.save(self.store, {**current, 'missed_at': now(), 'reconnected_at': now()},
                       expected=current['revision'], stream=PRESENCE_PLAN)
        self.store.audit(PRESENCE_PLAN, 'rhythm.heartbeat_rebuilt',
                         {'native_schedule_id': (rebuilt or {}).get('schedule_id')}, plan['scope_key'])
        return 'REBUILT'

    def ensure_settlement(self):
        """Nightly settlement: native daily at rhythm.settle_at in an explicit IANA zone; once per local date."""
        from .persona_data import persona_runtime
        from .persona_model import effective
        persona, model, policy = self._persona()
        settle_at = effective(model, 'rhythm.settle_at', policy)
        her = self.her()
        zone = her['name']
        if not settle_at or her['source'] == 'unset' or not schedule_rules.is_iana(zone):
            self._retire('plan-asuna-settlement', 'no settle_at or no IANA time zone')
            return None
        target = persona_runtime(self.app.config, persona).get('internal_scene') or self.app.config['chat']['scene_id']
        scene, person = self._owner_private_target(target, 'SETTLEMENT')
        rule = {'clock': {'time': settle_at}, 'settlement_zone': zone}
        return self._rhythm_plan('plan-asuna-settlement', 'settlement', scene, person, rule,
                                 {'daily': {'time': settle_at + ':00', 'time_zone': zone}}, {'timezone': zone})

    def ensure_condense(self):
        """ADR-049: a home plan that looks every few minutes while she is in any group (marked ones, size floor)."""
        from . import condense
        from .persona_data import persona_runtime
        if not condense.watched(self.store):
            self._retire(condense.PLAN_ID, 'no group to look at')
            return None
        persona, _, _ = self._persona()
        target = persona_runtime(self.app.config, persona).get('internal_scene') or self.app.config['chat']['scene_id']
        scene, person = self._owner_private_target(target, 'CONDENSE')
        every = condense.LOOK_EVERY_SECONDS
        with self.rhythm_lock:
            return self._rhythm_plan(condense.PLAN_ID, 'condense', scene, person, {'every_seconds': every},
                                     {'every_seconds': every})

    def _condense(self, plan, occurrence):
        """One look: condense the marked groups that are due, off this thread (a summary takes a while)."""
        from . import condense
        persona, _, _ = self._persona()
        worker = getattr(self.lane, 'worker', None)
        if not worker:
            return 'SKIPPED:NO_HOST'

        def compact(session_id, scene_id, cwd):
            return worker.host_call('compact_session', {'session_id': session_id, 'scene_id': scene_id, 'cwd': cwd})

        def size(session_id, scene_id, cwd):
            return worker.host_call('conversation_size', {'session_id': session_id, 'scene_id': scene_id, 'cwd': cwd})

        def run():
            try:
                condense.look(self.store, persona, compact, size=size, offer_notes=self.condense_notes_visit)
            finally:
                try:
                    self.ensure_condense()            # retires itself once she is in no group
                except Exception as exc:
                    self.store.audit('condense', 'condense.plan_failed', {'error': str(exc)[:200]})
        threading.Thread(target=run, name='asuna-condense', daemon=True).start()
        return 'LOOKING'

    def condense_notes_visit(self, scene):
        """ADR-049's size floor: before a group past it is condensed, a notes visit there (not one of her own visits:
        it is not in her plan's ledger and has no daily limit). Returns its event id, or None when no member route
        can authorize a turn there."""
        from . import places
        found = places.find(self.app.config, places.place_id(scene['_id']))
        if not found or not scene.get('channel_id'):
            return None
        _, route, channel = found
        person = places.visitor(route, channel)
        if not person:
            return None
        event_id = 'visit:%s:condense-%s' % (scene['_id'], schedule_rules._aware(now()).strftime('%Y%m%dT%H%M%S'))
        self.controller.offer_internal('visit', event_id, scene['_id'], person, places.visit_text('condense', None),
            scene_tick=True,
            group_context={'wake_reason': places.WAKE_REASON, 'topic_id': event_id, 'reply_to': None,
                           'reply_message_id': None, 'mentioned_account_ids': []},
            visit={'intent': 'condense', 'topic': None, 'artifact_id': None, 'from': 'condense'})
        return event_id

    def next_beat(self):
        """When DSH will next deliver her heartbeat (its own record), or None."""
        plan = plan_records.get(self.store, PRESENCE_PLAN)
        if not plan or plan.get('status') != 'ACTIVE':
            return None
        creates, _, deleted = self._grouped(self._native_events())
        return None if plan.get('schedule_id') in deleted else (creates.get(plan.get('schedule_id')) or {}).get('scheduledAt')

    def beat_now(self):
        """The owner's /heartbeat (ADR-012 §8): one beat now through the same path, without the gates."""
        plan = plan_records.get(self.store, PRESENCE_PLAN)
        if not plan or plan.get('status') != 'ACTIVE':
            return {'state': 'OFF'}
        occurrence = 'owner-' + schedule_rules._aware(now()).strftime('%Y%m%dT%H%M%S%f')
        with self.deliver_lock:
            outcome = self._presence(plan, occurrence, forced=True)
        return {'state': outcome, 'next_at': self.next_beat()}

    def visit(self, ep, place, intent, topic, artifact_id):
        """Her visit (ADR-012 §4.2): checked against the same rules her places view shows, then a public turn
        in that group. Only the category, her short topic and an optional picture cross over: one this turn may send
        there (own_files.carry), which is that group's own from then on."""
        from . import own_files, places
        from .persona_model import effective
        persona, model, policy = self._persona()
        if not effective(model, 'heartbeat.visits', policy):
            raise ValueError('VISIT_OFF: heartbeat.visits 关着；想出门先用 set_policy 把它设成 true，不然这回就不去')
        found = places.find(self.app.config, place, self.store)
        shared = None if found else places.shared_name(self.store, persona, place, 'place', '去不了')
        if shared:
            raise ValueError('GROUP_AMBIGUOUS: ' + shared)
        scene = found and scene_records.get(self.store, found[0])
        if not scene:
            raise ValueError('VISIT_PLACE_UNKNOWN: 「%s」不在能去的地方里；写那里一处的名字（或它的 place）' % place)
        _, route, channel = found
        if not scene.get('channel_id'):
            raise ValueError('VISIT_PLACE_UNKNOWN: 「%s」没接到平台，去不了（不是你的错）；挑能去的地方里别的' % place)
        moment = schedule_rules._aware(now())
        date = places.local_date(self.app.config, moment)
        plan = plan_records.get(self.store, PRESENCE_PLAN) or {}
        can, why = places.eligibility(self.store, scene, plan, places.settings(model, policy), moment, date)
        if not can:
            raise ValueError('VISIT_NOT_NOW: %s；哪儿现在能去看能去的地方里的 %s，想晚点再去就用 plan 定个时间'
                             % (why, _intake.named('can_visit', '能不能去')))
        person = places.visitor(route, channel)
        if not person:
            raise ValueError('VISIT_NOT_NOW: 这个群里没有可以接待你的成员授权（不是你的错）；重试也一样，挑能去的地方里别的群')
        if artifact_id:
            own_files.carry(self.store, ep, artifact_id, scene, 'visit')
        event_id = 'visit:%s:%s' % (scene['_id'], ep['source_event_id'])
        # Her own moment in the group, not a platform input: no channel envelope (that would be shown in the
        # group's session as a member's message). It wakes as a scene tick; publishing targets the group's route.
        self.controller.offer_internal('visit', event_id, scene['_id'], person, places.visit_text(intent, topic),
            scene_tick=True,
            group_context={'wake_reason': places.WAKE_REASON, 'topic_id': event_id, 'reply_to': None,
                           'reply_message_id': None, 'mentioned_account_ids': []},
            visit={'intent': intent, 'topic': topic, 'artifact_id': artifact_id, 'from': ep['_id']})
        if plan:
            current = plan_records.get(self.store, PRESENCE_PLAN)
            plan_records.save(self.store, {**current, **places.record(current, scene['_id'], event_id, intent, moment, date)},
                           expected=current['revision'], stream=PRESENCE_PLAN)
        self.store.audit(PRESENCE_PLAN, 'visit.offered', {'scene_id': scene['_id'], 'event_id': event_id,
                                                          'intent': intent, 'from': ep['_id']}, scene['scope_key'])
        from .people import People
        return {'going_to': People(self.store, persona).scene_title(scene), 'for': places.INTENTS[intent],
                'note': '程序会在那个群里给你开一次；你在那儿看了现场再决定说不说、说什么。结果下次心跳带回来。'}

    def errand(self, ep, call_id, place, request, exactly, artifact_id=None):
        """An errand someone at home gave her: a turn in that chat with home's authority (errands.py), in its own copy of
        that conversation, the request named as whose it is. No visit limits (she was asked), a daily cap; what comes
        home is the program's status only."""
        from . import errands, places
        found = places.find_errand(self.app.config, place, self.store)
        shared = None if found else places.shared_name(self.store, self._persona()[0], place, 'place', '办不了这趟差',
                                                       errand=True)
        if shared:
            raise ValueError('GROUP_AMBIGUOUS: ' + shared)
        scene = found and scene_records.get(self.store, found[0])
        if not scene or not scene.get('channel_id'):
            raise ValueError('ERRAND_PLACE_UNKNOWN: 「%s」不在能去办差的地方里；写那里一处的名字（或它的 place）' % place)
        _, route, channel = found
        done = places.errands_lately(self.store, clock.now())
        if done >= places.ERRANDS_PER_DAY:
            raise ValueError('ERRAND_LIMIT: 最近一天已经跑了 %d 趟，上限 %d 趟；明天才能再办'
                             % (done, places.ERRANDS_PER_DAY))
        person = places.visitor(route, channel)
        if not person:
            raise ValueError('ERRAND_PLACE_UNKNOWN: 「%s」那边没有可以接待你的成员授权（不是你的错），这趟去不了' % place)
        if artifact_id:
            # What this turn may send there goes, and is that conversation's own from then on (ADR-120).
            from . import own_files
            own_files.carry(self.store, ep, artifact_id, scene, 'errand', kinds=('image', 'file'))
        from .evidence import canonical, sha
        from .people import People
        persona, _, _ = self._persona()
        people = People(self.store, persona)
        author = people.person(ep.get('person_id'))
        by = None if author == (self.app.config.get('chat') or {}).get('person_id') else (people.named(author) or author)
        event_id = 'visit:errand:%s:%s:%s' % (scene['_id'], ep['source_event_id'], sha(canonical([ep['_id'], call_id]))[:12])
        topic = 'errand:' + event_id
        self.controller.offer_internal('visit', event_id, scene['_id'], person, places.errand_text(exactly, by),
            scene_tick=True,
            group_context={'wake_reason': places.WAKE_REASON, 'topic_id': topic, 'reply_to': None,
                           'reply_message_id': None, 'mentioned_account_ids': []},
            visit={'intent': 'errand', 'topic': None, 'artifact_id': artifact_id, 'request': request,
                   'exactly': bool(exactly), 'from': ep['_id'], 'by': by, 'author': author})
        self.store.audit(ep['_id'], 'errand.offered', {'scene_id': scene['_id'], 'event_id': event_id,
                                                       'exactly': bool(exactly), 'chars': len(request),
                                                       'author': author},
                         scene['scope_key'])
        return {'going_to': people.scene_title(scene),
                'note': ('程序会在那边开一次，带着家里的权限，排在那边手上的事后面；%d 分钟内轮不到就不发了（话题过去了）。'
                         '办没办成，下次在家会看到。' % errands.PATIENCE_MINUTES)}

    def note(self, ep, cls, args, call_id, question=None):
        """A note of hers to another of her conversations (ADR-018). A `wake` note is an input at the tail of that
        scene's queue: at home its own `note` turn, in a group a visit with intent `note` (from home it counts as a
        visit, under the same limits). Nothing is sent into a running turn."""
        from . import notes, places
        moment = schedule_rules._aware(now())
        draft, existing = notes.prepare(self.store, ep, cls, args, call_id, moment, question=question)
        if existing:
            return notes.result(self.store, existing)
        scene = scene_records.get(self.store, draft['to_scene'])
        counted = deferred = None
        if draft['mode'] == notes.WAKE and draft['kind'] == 'group':
            # A group muted or with its day used up is woken by no note, from wherever it was written.
            persona, model, policy = self._persona()
            plan = plan_records.get(self.store, PRESENCE_PLAN) or {}
            date = places.local_date(self.app.config, moment)
            can, why = places.eligibility(self.store, scene, plan, places.settings(model, policy), moment, date)
            if not can and notes.NEXT_TIME not in notes.modes(draft['from_class'], 'group', draft['reply_to'])[1]:
                raise notes.NoteRefused('NOTE_VISIT_NOT_NOW', notes.WAKE_ONLY_NOT_NOW % why)
            if not can and args.get('mode'):
                raise notes.NoteRefused('NOTE_VISIT_NOT_NOW', ('现在叫不醒那个群：%s。想晚点叫醒就用 plan 定个时间，到时再递；'
                                                        '或者改成 next_time，下次在那边有你的时候看到（那个群歇着的话可能要等很久，三天没读就过期）。') % why)
            if not can:
                # No deliver given (ADR-087 §4.4): the note waits for that group's next turn, and the result says so.
                draft, deferred = {**draft, 'mode': notes.NEXT_TIME}, notes.NEXT_TIME_INSTEAD % why
            elif draft['trust'] == notes.TRUSTED:
                counted = (plan, date)          # a note from home that wakes a group is one of her visits
        person = notes.receiver(self.app.config, draft['to_scene'])
        if draft['mode'] == notes.WAKE and not person:
            # next_time is offered only where she may choose it (from a group a note can only wake, notes.MODES).
            later = notes.NEXT_TIME in notes.modes(draft['from_class'], draft['kind'], draft['reply_to'])[1]
            raise notes.NoteRefused('NOTE_TARGET_UNKNOWN', '那边没有可以接待你的成员授权，叫不醒' +
                                    ('；可以改成 next_time。' if later else '；从这里写的便条只能马上叫醒那边，这张没送出去。'))
        if draft['mode'] != notes.WAKE:
            return {**notes.result(self.store, notes.record(self.store, draft)), **({'arrives': deferred} if deferred else {})}
        if draft['kind'] == 'home':
            event_id = 'note:%s:%s' % (draft['to_scene'], draft['_id'])
            row = notes.record(self.store, draft, event_id)
            self.controller.offer_internal('note', event_id, draft['to_scene'], person, notes.WAKE_TEXT,
                                           note={'id': draft['_id'], 'trust': draft['trust'], 'hop': draft['hop']})
        else:
            # Her own moment in that group, as a visit: no channel envelope, so no member is shown saying it.
            event_id = 'visit:note:%s:%s' % (draft['to_scene'], draft['_id'])
            row = notes.record(self.store, draft, event_id)
            self.controller.offer_internal('visit', event_id, draft['to_scene'], person, notes.WAKE_TEXT,
                scene_tick=True,
                group_context={'wake_reason': places.WAKE_REASON, 'topic_id': event_id, 'reply_to': None,
                               'reply_message_id': None, 'mentioned_account_ids': []},
                visit={'intent': 'note', 'topic': None, 'artifact_id': None, 'note': draft['_id'], 'from': ep['_id']})
            if counted and counted[0]:
                current = plan_records.get(self.store, PRESENCE_PLAN)
                plan_records.save(self.store, {**current, **places.record(current, draft['to_scene'], event_id, 'note',
                                                                    moment, counted[1])},
                               expected=current['revision'], stream=PRESENCE_PLAN)
        return notes.result(self.store, row)

    def _last_home_beat(self, plan):
        """Her last internal turn at home: a heartbeat, or a settlement or self-improvement turn."""
        times = [plan.get('last_presence_at')]
        times += [row.get('last_occurrence_at') for row in plan_records.with_outcome(
            self.store, plan['scene_id'], ['settlement', 'self_development'], 'ENQUEUED').rows(
            fields=['last_occurrence_at'])]
        times = [moment for moment in times if moment]
        return max(times, key=schedule_rules._aware) if times else None

    def _news_since(self, home, since):
        """Something for her since then: anyone who reached her (home, a DM, or a group that woke her),
        or one of her tasks that finished. Group talk that did not wake her is not news; P5 has that."""
        scenes = {home}
        for channel in self.app.config.get('channels', {}).values():
            scenes.update(route['scene_id'] for route in channel.get('routes', {}).values())
        reached = message_records.inbound(self.store, scenes=sorted(scenes), since_after=since,
                                          not_outcome='RECORDED_NO_WAKE', by=None).first(fields=['_id'])
        return bool(reached or task_records.finished_since(self.store, since, fields=['_id']))

    def _presence(self, plan, occurrence, forced=False):
        """Deterministic pre-gates; a skip calls no model and leaves one counting audit. forced (the owner's
        /heartbeat) skips the gates; the beat still counts toward the day."""
        from .config import ago
        from .persona_model import effective
        from .rhythm import HEARTBEAT_EARLY, HEARTBEAT_RECONNECTED, HEARTBEAT_TEXT
        persona, model, policy = self._persona()
        moment = schedule_rules._aware(now())
        today = schedule_rules.local_moment(self.her()['tz'], moment).date().isoformat()
        beats = plan['beats'] if (plan.get('beats') or {}).get('date') == today else {'date': today, 'count': 0}
        reason = None
        with self.controller.pending.mutex:
            queued = bool(self.controller.pending.queue.queues.get(plan['scene_id']))
        # A role turn running or waiting at home makes her busy; the action brain working on a task does not.
        if queued or self.controller.active is not None:
            reason = 'BUSY'
        if not reason and plan.get('paused_until') and schedule_rules._aware(plan['paused_until']) > moment:
            reason = 'PAUSED'
        last = self._last_home_beat(plan)
        if not reason and last:
            gap = (moment - schedule_rules._aware(last)).total_seconds() / 60
            if gap < float(effective(model, 'heartbeat.min_gap_min', policy) or 0) \
                    and not self._news_since(plan['scene_id'], last):
                reason = 'MIN_GAP'
        if not reason and beats['count'] >= HEARTBEAT_BEATS_PER_DAY:
            reason = 'DAILY_BUDGET'
        if forced:
            self.store.audit(plan['_id'], 'presence.forced', {'occurrence': occurrence, 'gate': reason}, plan['scope_key'])
            reason = None
        if reason:
            self.store.audit(plan['_id'], 'presence.skipped', {'reason': reason, 'occurrence': occurrence}, plan['scope_key'])
            return 'SKIPPED:' + reason
        # ADR-058: the die. A 'nothing' beat reaches her only when waiting an hour would lose something only a
        # heartbeat shows (or the owner knocked it by hand); every roll is recorded with the distribution it used.
        from . import dice, lines
        period, weights = dice.table(model, policy, self.app.config, moment)
        if not (self.app.config.get('self_development') or {}).get('enabled'):
            weights = {**weights, 'self_development': 0}            # no self-improvement turns on this machine
        homes = [line['label'] for line in lines.peer_lines(self.store)]
        if not homes:
            weights = {**weights, 'reach_out': 0}                   # no line at home to reach out on
        if not sum(weights.values()):
            weights = {**weights, 'interesting': 1}
        outcome = dice.roll(occurrence, weights)
        lost = dice.losses(self.store, persona, moment) if outcome == 'nothing' and not forced else {}
        reaches = outcome != 'nothing' or forced or bool(lost)
        # Why a 'nothing' beat still reached her is kept with the roll, for her dice review and day counts.
        self.store.audit(plan['_id'], 'presence.rolled', {'occurrence': occurrence, 'period': period,
                         'weights': weights, 'outcome': outcome, 'reaches': reaches,
                         **({'forced': True} if forced else {}), **({'lost': lost} if lost else {})},
                         plan['scope_key'])
        if not reaches:
            return 'SKIPPED:DICE_NOTHING'
        opening = dice.line(outcome, period, weights, homes, model)
        # 'idle' (the seventh face, 2026-10-14, her own): this beat carries only its line and hint — no heartbeat
        # framing, no readings (no dice envelope), no task. The six older faces keep the text byte for byte.
        text = opening + ('' if outcome == 'idle' else '\n' + HEARTBEAT_TEXT) + (HEARTBEAT_EARLY if forced else '')
        reconnected = plan.get('reconnected_at')
        if reconnected and reconnected != plan.get('reconnect_told_at'):
            hours = max(0.0, (moment - schedule_rules._aware(reconnected)).total_seconds() / 3600)
            text += HEARTBEAT_RECONNECTED % ago(hours)
        if outcome == 'self_development':
            self.controller.offer_self_development('self-development:dice:' + occurrence,
                                                   text=opening + '\n' + dice.DEV_TEXT)
        else:
            self.controller.offer_internal('presence', 'presence:' + occurrence, plan['scene_id'], plan['person_id'],
                                           text, **({'dice': outcome} if outcome in ('self_evaluation', 'review_dice') else {}))
        current = plan_records.get(self.store, plan['_id'])
        plan_records.save(self.store, {**current, 'last_presence_at': now(), 'beats': {**beats, 'count': beats['count'] + 1},
                                 **({'reconnect_told_at': reconnected} if reconnected else {})},
                       expected=current['revision'], stream=plan['_id'])
        return 'ENQUEUED'

    def _settlement(self, plan, occurrence):
        local_date = schedule_rules.local_moment(plan['rule']['settlement_zone'], now()).date().isoformat()
        if plan.get('last_settled_date') == local_date:
            self.store.audit(plan['_id'], 'settlement.skipped', {'reason': 'ALREADY_SETTLED', 'date': local_date}, plan['scope_key'])
            return 'SKIPPED:ALREADY_SETTLED'
        self.controller.offer_internal('settlement', 'settlement:' + local_date, plan['scene_id'], plan['person_id'],
            '这是今天的夜间沉淀机会，不是有人跟你说话。看看挂着的情绪、待决的提案、活账和晋升候选，'
            '决定哪些了结（close）、哪些作废（void，要写理由）、哪些值得晋升成长期记忆（promote），也可以什么都不做。')
        current = plan_records.get(self.store, plan['_id'])
        plan_records.save(self.store, {**current, 'last_settled_date': local_date}, expected=current['revision'], stream=plan['_id'])
        return 'ENQUEUED'

    def create(self, ep, spec, plan_id=None, where=None):
        """where: {scene_id, person_id} of a peer line when she plans from home into that line (role_tools checks
        the turn is home); the plan then lives, fires and is changed in that line."""
        intent = spec.get('intent') if isinstance(spec, dict) else None
        if not isinstance(intent, str) or not 1 <= len(intent.strip()) <= 1000:
            raise ValueError('PLAN_INTENT_INVALID: ' + intent_problem(intent))
        rule = schedule_rules.normalize_rule(spec)          # 形状/间隔/钟点先判完，不碰库
        scene = scene_records.authorize(self.store, ep['scene_id'], ep['person_id'])
        if scene['policy_epoch'] != ep['policy_epoch']:
            raise Denied(SOURCE_STALE)
        target = {'scene_id': ep['scene_id'], 'person_id': ep['person_id'], 'scope_key': ep['scope_key'],
                  'policy_epoch': ep['policy_epoch']}
        if where:
            scene = scene_records.authorize(self.store, where['scene_id'], where['person_id'])
            target = {'scene_id': scene['_id'], 'person_id': where['person_id'], 'scope_key': scene['scope_key'],
                      'policy_epoch': scene['policy_epoch']}
        zone = self.her()
        fire_at = schedule_rules.next_fire(rule, zone['tz'], now())   # 已过/本地不存在都明确抛回
        rule = schedule_rules.pin_at(rule, fire_at)       # 约好的时刻就是那一刻，不再依赖任何钟面
        # One turn may make several plans: each of her plan calls names its own (role_tools).
        plan_id = plan_id or 'plan-' + ep['_id'][3:]
        plan = plan_records.get(self.store, plan_id)
        if not plan:
            source = message_records.get(self.store, 'in-' + ep['_id'])
            # ADR-111: whose work the plan is for, recorded only where it lives (a line plan or one made on an errand is
            # her own where it fires), so its firing carries no grant from elsewhere.
            from . import whose as whose_of
            whose = whose_of.for_plan(self.store, whose_of.of(self.store, ep), target['scene_id'], target['person_id'])
            plan = plan_records.save(self.store, {'_id': plan_id, **target, 'whose': whose,
                **({'from_scene_id': ep['scene_id']} if where else {}), 'source_episode_id': ep['_id'],
                'intent': intent.strip(), 'rule': rule,
                **({'timezone': zone['name']} if schedule_rules.has_wall_zone(rule) else {}),
                'next_fire_at': fire_at.isoformat(timespec='seconds'), 'plan_version': 1,
                # 计划到期第一版不带窄授权（owner 2026-10-11 经 Claude 定）：agent_home 回合挂的计划，到期事件
                # 里不带 integration_profile。这是定死的行为差异，不是漏改 —— 到期处（同一判断）一起定死。
                'integration_profile': 'owner' if not where and event_profile(self.app.config, (source or {}).get('event', {}),
                                                        getattr(self.app, 'store', None)) == 'owner' else None,
                'status': 'CREATING', 'created_at': now()}, stream=plan_id)
        elif plan['source_episode_id'] != ep['_id'] or plan['intent'] != intent.strip() or plan['rule'] != rule:
            raise Denied('SCHEDULE_PLAN_CONTENT_CHANGED')
        if plan.get('schedule_id'):
            return plan
        existing = self._created(plan_id, self._native_events())
        recurring = schedule_rules.native_recurring(rule, zone['name'])
        native = existing or self._create_native(plan_id,
            recurring or schedule_rules.native_payload(rule, fire_at, now()))
        if not isinstance(native, dict) or not native.get('id'):
            raise ValueError(NATIVE_INCOMPLETE)
        current = plan_records.get(self.store, plan_id)
        return plan_records.save(self.store, {**current, 'schedule_id': native['id'], 'native_scheduler_session': self.lane.scheduler_session,
            'scheduled_at': native['scheduledAt'], 'native_recurring': native.get('kind') in SELF_REPEATING,
            'status': current['status'] if current['status'] in ('FIRED','CANCELLED') else 'ACTIVE'},
            expected=current['revision'], stream=plan_id)

    def update(self, ep, plan_id, spec):
        """改期/改内容：在**同一条 plans** 下换掉底层原生提醒，只有当前版本会产生行动。

        先建新、再删旧：建新失败时旧的那一条还挂着，什么都没丢；删旧失败时多出来的那一条
        会被版本护栏挡住（派发时 schedule_id 对不上就不行动），不会多出两个同时有效的版本。
        """
        if not isinstance(spec, dict) or set(spec) - {'plan_id', 'intent', 'schedule'}:
            raise ValueError('INVALID_SCHEDULE_UPDATE')
        plan = plan_records.get(self.store, plan_id, scene=ep['scene_id'], person=ep['person_id'],
                                epoch=ep['policy_epoch'])
        if not plan:
            raise Denied(NOT_IN_SCOPE % plan_id)
        if plan['status'] not in ('CREATING', 'ACTIVE'):
            raise Denied('SCHEDULE_PLAN_NOT_ACTIVE: 「%s」已经是 %s，改不了；要再安排就新建一条' % (plan_id, plan['status']))
        scene = scene_records.authorize(self.store, ep['scene_id'], ep['person_id'])
        if scene['policy_epoch'] != ep['policy_epoch']:
            raise Denied(SOURCE_STALE)
        her = self.her()
        timing = spec.get('schedule') if isinstance(spec.get('schedule'), dict) else \
            {key: value for key, value in spec.items() if key not in ('plan_id', 'intent')}
        # A new timing is written on her clock; only new wording keeps the plan's timing and the zone it is in
        # (her plan tool, op=update with an intent alone).
        zone = her if timing else schedule_rules.plan_zone(plan, her)
        rule = schedule_rules.normalize_rule(timing) if timing else plan['rule']
        intent = spec.get('intent') or plan['intent']
        if not isinstance(intent, str) or not 1 <= len(intent.strip()) <= 1000:
            raise ValueError('PLAN_INTENT_INVALID: ' + intent_problem(intent))
        intent = intent.strip()
        fire_at = schedule_rules.next_fire(rule, zone['tz'], now())
        if timing:
            rule = schedule_rules.pin_at(rule, fire_at)
        current = plan_records.get(self.store, plan_id)
        # The plan was written on another clock than hers and now takes a timing: it moves onto hers, even when the
        # timing she gives reads the same.
        other = schedule_rules.moved_from(current, her, bool(timing))
        from_other = other is not None
        if current['rule'] == rule and current['intent'] == intent and not from_other:
            # 什么都没变就别动原生记录；上一次改期留下的 last_update 不是这一次的，不带出去
            return {key: value for key, value in current.items() if key != 'last_update'}
        recurring = schedule_rules.native_recurring(rule, zone['name'])
        change = recurring and {'kind': next(iter(recurring)), **recurring} or (
            {'kind': 'every', 'every_seconds': rule['every_seconds']} if 'every_seconds' in rule else None)
        native, title = None, plan_title({**current, 'intent': intent})
        in_place = None
        if current.get('schedule_id') and current['rule'] == rule and not from_other:
            # New wording only: the native record keeps its timing; its title follows the wording.
            in_place = {'id': current['schedule_id'], 'title': title}
        elif change and current.get('schedule_id') and (current.get('native_recurring') or 'every_seconds' in current['rule']):
            # ADR-009 D-5: change a native recurring rule in place (schedule_update), no delete + create.
            in_place = {'id': current['schedule_id'], 'change': change, 'title': title}
        if in_place:
            updated_native = self.lane.schedule('/schedule/update', in_place)
            if isinstance(updated_native, dict) and updated_native.get('id') == current['schedule_id']                     and updated_native.get('scheduledAt'):
                native = updated_native
        native = native or self._create_native(plan_id,
            recurring or schedule_rules.native_payload(rule, fire_at, now()))
        if not isinstance(native, dict) or not native.get('id'):
            raise ValueError(NATIVE_INCOMPLETE)
        stale, note = current.get('schedule_id'), None
        if stale and stale != native['id']:
            try:
                self.lane.schedule('/schedule/delete', {'id': stale})
            except BaseException as exc:                     # 旧的那条没删掉也不会重复行动
                note = 'STALE_NATIVE_DELETE_FAILED: ' + str(exc)
        record = {**current, 'rule': rule, 'intent': intent,
            'schedule_id': native['id'], 'native_scheduler_session': self.lane.scheduler_session, 'scheduled_at': native['scheduledAt'],
            'next_fire_at': fire_at.isoformat(timespec='seconds'),
            'native_recurring': native.get('kind') in SELF_REPEATING,
            'plan_version': current.get('plan_version', 1) + 1,
            'updated_at': now(), 'status': 'ACTIVE',
            'last_update': {'from_rule': current['rule'], 'from_schedule_id': stale, 'note': note,
                            **({'from_timezone': other} if from_other else {})}}
        if intent != current['intent']:
            # ADR-111: what a plan asks is the turn's that wrote it, so a new wording records that turn's whose (as
            # making the plan did); a new time alone keeps the plan's.
            from . import whose as whose_of
            record['whose'] = whose_of.for_plan(self.store, whose_of.of(self.store, ep), current['scene_id'],
                                                current['person_id'])
        if timing:
            # The zone is stored only for a rule that has a wall zone, and then it is hers.
            record.pop('tz_source', None)
            if schedule_rules.has_wall_zone(rule):
                record['timezone'] = her['name']
            else:
                record.pop('timezone', None)
        updated = plan_records.save(self.store, record, expected=current['revision'], stream=plan_id)
        self.store.audit(plan_id, 'schedule.updated', {'from_rule': current['rule'], 'to_rule': rule,
            'from_schedule_id': stale, 'native_schedule_id': native['id'], 'note': note,
            'plan_version': updated['plan_version'], 'next_fire_at': updated['next_fire_at']},
            plan['scope_key'])
        return updated

    def cancel(self, plan_id, scene_id, person_id, policy_epoch):
        plan = plan_records.get(self.store, plan_id, scene=scene_id, person=person_id, epoch=policy_epoch)
        if not plan:
            raise Denied(NOT_IN_SCOPE % plan_id)
        if plan['status'] == 'CANCELLED':
            return plan
        if plan.get('schedule_id'):
            self.lane.schedule('/schedule/delete', {'id': plan['schedule_id']})
        current = plan_records.get(self.store, plan_id)
        cancelled = plan_records.save(self.store, {**current, 'status': 'CANCELLED', 'cancelled_at': now(),
            'next_fire_at': None}, expected=current['revision'], stream=plan_id)
        self.store.audit(plan_id, 'schedule.cancelled', {'native_schedule_id': plan.get('schedule_id'),
            'was_status': plan['status']}, plan['scope_key'])
        return cancelled

    def _rearm(self, plan_id, floor=None):
        """每日/每周到期后只再挂一次原生单次：错过的不补发，下一次永远只算未来。

        floor 是刚到期那一次的钟点：回调比宿主时钟早到几秒时，不拿它当"还没到"原地重挂，
        否则同一天会连响两次。
        """
        plan = plan_records.get(self.store, plan_id)
        if not plan or plan['status'] in ('CANCELLED', 'FIRED', 'SUSPENDED'):
            return
        zone = schedule_rules.plan_zone(plan, self.her())
        moment = schedule_rules._aware(now()) if not floor else \
            max(schedule_rules._aware(now()), schedule_rules._aware(floor))   # 比时刻，不比字符串
        try:
            fire_at = schedule_rules.next_fire(plan['rule'], zone['tz'], moment)
        except ValueError as exc:
            current = plan_records.get(self.store, plan_id)
            plan_records.save(self.store, {**current, 'status': 'SUSPENDED', 'last_outcome': str(exc),
                'schedule_id': None, 'next_fire_at': None}, expected=current['revision'], stream=plan_id)
            self.store.audit(plan_id, 'schedule.suspended', {'reason': str(exc)}, plan['scope_key'])
            return
        creates, dispatched, deleted = self._grouped(self._native_events())
        live = self._live(plan_id, creates, dispatched, deleted, exclude=plan.get('schedule_id'))
        # 上次崩在"原生已建、plans 还没落库"之间时先认领那一条，不建第二份。
        native = live[-1] if live else self._create_native(plan_id,
            schedule_rules.native_payload(plan['rule'], fire_at, now()))
        if not isinstance(native, dict) or not native.get('id'):
            raise ValueError('NATIVE_SCHEDULE_CREATE_INCOMPLETE')
        for _ in range(2):
            current = plan_records.get(self.store, plan_id)
            if current['status'] in ('CANCELLED', 'FIRED'):
                # 到期与取消撞在一起：刚挂的这条不属于任何有效版本，删掉，不留给后台复活。
                if not live:
                    try:
                        self.lane.schedule('/schedule/delete', {'id': native['id']})
                    except BaseException:
                        pass
                return
            try:
                plan_records.save(self.store, {**current, 'schedule_id': native['id'], 'native_scheduler_session': self.lane.scheduler_session,
                    'scheduled_at': native['scheduledAt'],
                    'next_fire_at': fire_at.isoformat(timespec='seconds'),
                    'fire_count': current.get('fire_count', 0) + 1, 'status': 'ACTIVE'},
                    expected=current['revision'], stream=plan_id)
                break
            except Conflict:
                continue
        self.store.audit(plan_id, 'schedule.rearmed', {'native_schedule_id': native['id'],
            'next_fire_at': fire_at.isoformat(timespec='seconds'), 'adopted': bool(live),
            'extra_live_native': max(0, len(live) - 1)}, plan['scope_key'])

    def reconcile(self):
        events = self._native_events()
        creates, dispatched, deleted = self._grouped(events)
        # 先补做派发，再认领/重挂：反过来会把停机期间到期的那一次当成"旧版本"吞掉。
        for event in events:
            if event['data'].get('operation') == 'dispatch':
                self._deliver(event['seq'], event['data']['id'], creates)
        # 补做派发时可能已经顺手挂好了下一次：重新读一遍原生日志再判断谁还缺底层记录，
        # 不然拿旧快照会把刚挂上的那一条当成"不存在"，又挂一份出来。
        creates, dispatched, deleted = self._grouped(self._native_events())
        for native in creates.values():
            prompt = native.get('prompt', '')
            if not prompt.startswith('ASUNA_PLAN:'):
                continue
            plan_id = prompt.removeprefix('ASUNA_PLAN:')
            plan = plan_records.get(self.store, plan_id)
            if not plan or plan['status'] in ('CANCELLED', 'SUSPENDED'):
                continue
            if plan['status'] == 'FIRED' and native['id'] in dispatched and native['id'] not in deleted:
                self._remove_fired(plan_id, native['id'])
                continue
            if (native.get('title') or '') != plan_title(plan) and native['id'] == plan.get('schedule_id') \
                    and native['id'] not in deleted and plan['status'] == 'ACTIVE':
                try:                          # the task page names it by what it is (ADR-012 §8)
                    named = self.lane.schedule('/schedule/update', {'id': native['id'], 'title': plan_title(plan)})
                    if not (isinstance(named, dict) and named.get('id') == native['id'] and named.get('scheduledAt')):
                        self.store.audit(plan_id, 'schedule.rename_refused', {'result': named}, plan['scope_key'])
                except Exception as exc:
                    self.store.audit(plan_id, 'schedule.rename_refused', {'error': str(exc)[:300]}, plan['scope_key'])
            if not plan.get('schedule_id'):
                plan_records.save(self.store, {**plan, 'schedule_id': native['id'], 'native_scheduler_session': self.lane.scheduler_session,
                    'scheduled_at': native['scheduledAt'], 'status': plan['status']
                        if plan['status'] in ('FIRED','CANCELLED') else 'ACTIVE'},
                    expected=plan['revision'], stream=plan_id)
                continue
            if plan['status'] == 'ACTIVE' and (plan['schedule_id'] not in creates
                    or plan['schedule_id'] in dispatched or plan['schedule_id'] in deleted):
                # 底层记录已经不在了（改期或重建时断在中间）：先认领还活着的那一条，
                # 没有可认领的再按规则重挂下一次——不让一条 ACTIVE 挂着空指针等重启。
                live = self._live(plan_id, creates, dispatched, deleted, exclude=plan['schedule_id'])
                if live:
                    newest = live[-1]
                    plan_records.save(self.store, {**plan, 'schedule_id': newest['id'], 'native_scheduler_session': self.lane.scheduler_session,
                        'scheduled_at': newest['scheduledAt']}, expected=plan['revision'], stream=plan_id)
                elif schedule_rules.rearms_after_fire(plan['rule']) and not plan.get('native_recurring'):
                    self._rearm(plan_id)

    def retitle(self):
        """Her rhythm tasks renamed after the Host gave new words (set_titles); her own plans keep their wording."""
        creates, _, deleted = self._grouped(self._native_events())
        for plan in plan_records.in_status(self.store, status='ACTIVE', kinds=RHYTHM_KINDS).each():
            native = creates.get(plan.get('schedule_id'))
            if not native or native['id'] in deleted or (native.get('title') or '') == plan_title(plan):
                continue
            try:
                self.lane.schedule('/schedule/update', {'id': native['id'], 'title': plan_title(plan)})
            except Exception as exc:
                self.store.audit(plan['_id'], 'schedule.rename_refused', {'error': str(exc)[:300]}, plan['scope_key'])

    def rotate(self, session):
        """ADR-122 step 2, asked by the Host: the scheduler session `session` has had its firings and continues in a
        new one (NativeScheduleLane.rotate). None when it is not the current one (already moved)."""
        if session != self.lane.scheduler_session:
            return None
        new = self.lane.rotate()
        with self.log_lock:
            self.native_log = None
        return new

    def _last_seq(self, plan, session):
        """The plan's last dispatch number in this scheduler session: the numbers are each session's own (ADR-122
        step 2), and one stored before sessions were named belongs to the first."""
        if plan.get('last_dispatch_session', getattr(self.lane, 'legacy', self.lane.scheduler_session)) != session:
            return -1
        return plan.get('last_dispatch_seq', -1)

    def deliver(self, payload):
        """The scheduler session's new dispatches, in log order: the native log is read once for the whole batch."""
        if not isinstance(payload, dict) or set(payload) != {'session', 'dispatches'} \
                or not isinstance(payload['dispatches'], list):
            raise ValueError('INVALID_SCHEDULE_CALLBACK')
        session = payload['session']
        # A session named before the current one still delivers what fired there while the session moved; one the
        # Host has just moved to is named once the move ends (the lane's lock is held through it, rotate).
        with getattr(self.lane, 'lock', contextlib.nullcontext()):
            named = list(getattr(self.lane, 'named', [self.lane.scheduler_session]))
        if session not in named or not all(isinstance(d, dict)
                and type(d.get('seq')) is int and isinstance(d.get('id'), str) for d in payload['dispatches']):
            raise Denied('SCHEDULE_CALLBACK_SOURCE_MISMATCH')
        try:
            events = self._native_events(session)
            logged = {(e['seq'], e['data'].get('id')) for e in events if e['data'].get('operation') == 'dispatch'}
            creates = self._grouped(events)[0]
            for dispatch in payload['dispatches']:
                if (dispatch['seq'], dispatch['id']) not in logged:
                    raise Denied('SCHEDULE_DISPATCH_NOT_FOUND')
                self._deliver(dispatch['seq'], dispatch['id'], creates, session=session)
        except Exception as exc:
            # The callback's refusal is the cause a late handoff names (hand_on_late); kept for this process.
            from .faults import cause
            self.handoff_refused = (schedule_rules._aware(now()), cause(str(exc) or type(exc).__name__))
            raise

    def _deliver(self, seq, schedule_id, creates, late=None, session=None):
        # Startup reconciliation and a live native callback can see the same
        # durable dispatch. Serialize only the short host state transition;
        # never hold this lock across DSH, model, or tool execution.
        with self.deliver_lock:
            action = self._deliver_locked(seq, schedule_id, creates, late, session or self.lane.scheduler_session)
        if action and action.get('kind') in ('settlement', 'self_development'):
            self.watch_rhythm()               # her other rhythms look after the heartbeat too
        if action and action.get('rearm'):
            # 锁外挂下一次：不在原生调用上持锁。floor=刚到期那一次，回调早到也不原地重挂。
            self._rearm(action['plan_id'], action.get('fired_at'))
        if action and action.get('fired'):
            self._remove_fired(action['plan_id'], schedule_id)

    def _remove_fired(self, plan_id, schedule_id):
        """A one-off that has fired leaves DSH's task page, as a cancelled one does; the plan keeps its record."""
        try:
            self.lane.schedule('/schedule/delete', {'id': schedule_id})
        except Exception as exc:
            plan = plan_records.get(self.store, plan_id, fields=['scope_key']) or {}
            self.store.audit(plan_id, 'schedule.remove_refused', {'native_schedule_id': schedule_id,
                'error': str(exc)[:300]}, plan.get('scope_key'))

    def _deliver_locked(self, seq, schedule_id, creates, late, session):
        native = creates.get(schedule_id)
        if not native or not native.get('prompt', '').startswith('ASUNA_PLAN:'):
            raise Denied('SCHEDULE_PLAN_LINK_MISSING')
        plan_id = native['prompt'].removeprefix('ASUNA_PLAN:')
        plan = plan_records.get(self.store, plan_id)
        if not plan:
            raise Denied('SCHEDULE_PLAN_MISSING')
        occurrence = f'{session}:{seq}'
        if seq <= self._last_seq(plan, session) or plan['status'] in ('CANCELLED', 'FIRED'):
            return None
        if plan.get('schedule_id') and plan['schedule_id'] != schedule_id:
            # 改期换掉了底层提醒：旧版本那一次不再产生行动，只把序号记下来。
            current = plan_records.get(self.store, plan_id)
            plan_records.save(self.store, {**current, 'last_dispatch_seq': max(seq, self._last_seq(current, session)),
                'last_dispatch_session': session, 'last_outcome': 'STALE_PLAN_VERSION'},
                expected=current['revision'], stream=plan_id)
            self.store.audit(plan_id, 'schedule.stale_dispatch', {'occurrence': occurrence,
                'native_schedule_id': schedule_id, 'current_schedule_id': plan['schedule_id']},
                plan['scope_key'])
            return None
        failed = None
        try:
            scene = scene_records.authorize(self.store, plan['scene_id'], plan['person_id'])
            if scene['policy_epoch'] != plan['policy_epoch']:
                raise Denied('SCHEDULE_POLICY_STALE')
            if plan.get('kind') == 'self_development' and plan.get('night'):
                outcome = self._night_stage(plan, occurrence)
            elif plan.get('kind') == 'self_development':
                self.controller.offer_self_development('self-development:' + occurrence)
                outcome = 'ENQUEUED'
            elif plan.get('kind') == 'presence':
                outcome = self._presence(plan, occurrence)
            elif plan.get('kind') == 'settlement':
                outcome = self._settlement(plan, occurrence)
            elif plan.get('kind') == 'condense':
                outcome = self._condense(plan, occurrence)
            else:
                # A due plan is a core notice, not a platform input: it carries no channel envelope (that would
                # be re-checked as a member's message and shown as one in the conversation). It wakes as a
                # scene tick; what she says goes out on the conversation's own route (publish.py).
                if scene.get('channel_id'):
                    route = route_for_scene(self.app.config, scene['channel_id'], scene['_id'])
                    from .integration import owner_line
                    if plan['person_id'] not in {m['person_id'] for m in route_members(route).values()}                             and not owner_line(self.app.config, scene['_id'], plan['person_id']):
                        raise Denied('SCHEDULE_ROUTE_REVOKED')
                event = {'event_id': 'schedule:' + occurrence, 'scene_id': plan['scene_id'],
                         'person_id': plan['person_id'], 'adapter_id': 'scheduler',
                         'episode_kind': 'scheduled', 'scheduled_plan_id': plan_id,
                         'scene_tick': True, **({'handed_late': {**late, 'handed': now()}} if late else {}),
                         'text': '你之前安排的计划「' + plan['intent'] + '」现在到期了。请重新判断是否继续；到期本身不是新授权或已完成的行动。'}
                if scene.get('channel_id') and scene['kind'] == 'group':
                    event['group_context'] = {'wake_reason': 'scheduled_plan',
                        'topic_id': event['event_id'], 'reply_to': None,
                        'reply_message_id': None, 'mentioned_account_ids': []}
                # 同上：只有 owner 那份全量授权随到期事件带过去；agent_home 不带（第一版定死，不是漏改）。
                if plan.get('integration_profile') == 'owner' and event_profile(self.app.config,
                        {**event, 'integration_profile': 'owner'},
                        getattr(self.app, 'store', None)) == 'owner':
                    event['integration_profile'] = 'owner'
                self.controller.receive(event)
                outcome = 'ENQUEUED'
        except Exception as exc:
            # 一次到期没排进去：记在这一条计划上，并告诉她（ADR-119 F10）；下一次登记、这个场景的聊天都不跟着消失。
            outcome = str(exc) or type(exc).__name__
            failed = exc
        current = plan_records.get(self.store, plan_id)
        repeating = schedule_rules.rearms_after_fire(current['rule']) and not current.get('native_recurring')
        status = current['status']
        if status != 'CANCELLED':
            status = 'ACTIVE' if repeating else ('FIRED' if native['kind'] in ('after', 'at') else status)
        next_fire_at = None if status == 'FIRED' else current.get('next_fire_at')
        extra = {}
        if current.get('native_recurring') and status == 'ACTIVE':
            # The native rule repeats by itself; only the displayed next occurrence moves on.
            zone = schedule_rules.plan_zone(current, self.her())
            moment = max(schedule_rules._aware(now()), schedule_rules._aware(native.get('scheduledAt') or now()))
            # DSH's own next target when it has already moved on; otherwise computed from the rule.
            next_fire_at = native['scheduledAt'] if native.get('scheduledAt') and \
                schedule_rules._aware(native['scheduledAt']) > schedule_rules._aware(now()) else \
                schedule_rules.next_fire(current['rule'], zone['tz'], moment).isoformat(timespec='seconds')
            extra = {'fire_count': current.get('fire_count', 0) + 1}
        plan_records.save(self.store, {**current, 'last_occurrence_id': occurrence,
            'last_dispatch_seq': seq, 'last_dispatch_session': session, 'last_occurrence_at': now(), 'last_outcome': outcome,
            'next_fire_at': next_fire_at, 'status': status, **extra}, expected=current['revision'], stream=plan_id)
        self.store.audit(plan_id, 'schedule.dispatched', {'occurrence': occurrence,
            'native_schedule_id': schedule_id, 'outcome': outcome, 'rearm': repeating}, plan['scope_key'])
        if failed is not None:
            from . import faults
            faults.plan_failed(self.store, current, failed, goes_on=status == 'ACTIVE')
        return {'plan_id': plan_id, 'kind': plan.get('kind'), 'rearm': repeating and status == 'ACTIVE',
            'fired_at': native.get('scheduledAt'), 'fired': status == 'FIRED'}
