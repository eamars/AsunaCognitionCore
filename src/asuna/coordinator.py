"""One character turn per episode (ADR-011 §3).

An episode is one thing that happened to her: a message, an action result, an internal opportunity, a
question from the action brain. Its turn is one native DSH turn in her role session:

    ATTENDING ─(join)→ PREPARED → TURN → COMMITTED / WAITING_TASK (delegated)
                                     ↘ FAILED_PROTOCOL / SUPPRESSED / INTERRUPTED

The worker prepares the turn's context (context.py); the plugin composes it into the turn's first
message. She calls `think` first, then the tools exposed for this turn (role_tools.py); each call is
run here, on this thread, while the native turn waits for its result. In every conversation she speaks
only through `speak`, each part its own message, published while the turn runs (queue_reply); the text
she writes in the body is hers and is never sent (ADR-129 D8). A platform line belongs to the first turn
that had it in view: when that turn ends, the line gets no turn of its own (_absorb). Everything the old
DECIDE/WRITE/SELF/REFLECT stages did is now a tool call.
"""
from __future__ import annotations

import json
import threading

from . import clock
from .config import prompt_path, character_id, excerpt
from .context import ContextBuilder
from .evidence import canonical, sha
from .ingress import program_group_context
from .lanes import Lane
from .publish import PublishService
from .render import episode_system
from . import answers, faults, visibility, role_tools
from .state import Store, Denied, now
from .tasks import FeedbackStale, require_current_feedback
from .queue import database_effects_lock
from .records import scenes as scene_records
from .records import messages as message_records
from .records import episodes as episode_records
from .records import receipts as receipt_records
from .records import sessions as session_records
from .records import tasks as task_records


class ProtocolFailure(RuntimeError):
    pass


class SessionCarried(RuntimeError):
    """Her conversation continues in a new session: it no longer fit the model's window (ADR-028), or it was opened
    with the other source of her thoughts (ADR-099). `note` is what the turn says when it runs again there."""
    def __init__(self, message, successor, note='旧会话太长，模型装不下了，这一次换到新会话重新开始'):
        super().__init__(message)
        self.successor,self.note=successor,note


# Every state a turn can be resumed from after a restart (chat.py, tasks.py, recover()).
RESUMABLE = ('ATTENDING', 'PREPARED', 'TURN', 'INTERRUPTED')
# What started a turn, for the conversation's trigger title (the client words it in the viewer's language).
TRIGGERS = {'task_feedback': 'task_result', 'consult': 'question', 'task_time': 'internal', 'self_development': 'internal',
            'presence': 'internal', 'settlement': 'internal', 'scheduled': 'schedule', 'visit': 'visit', 'note': 'note'}
# The one line of the turn instruction kept at the end of every notice, next to where she writes (ADR-056, 2026-10-14):
# said only in her system prompt, a missing first think was refused 1.75 times as often.
THINK_FIRST = '这一次第一步先调用 think 写心里话。'
# ADR-112 §12.2: in the turn the program asks her about one task, her task tool acts on that task alone.
TIME_UP_OTHER = '这一次只定程序来问你的那一件（%s）；别的事等下一次。'
TIME_UP_BACK = '这件事已经交回来了：要接着做，在它的结果交到你手上的那一次用 task 的 message。'
# ADR-064 phase 2: where only reply speaks, words written in the body come back once in the same turn.
# Said, not pushed (ADR-064, 2026-10-26): most body text written where only speak speaks is her own closing, and the
# old ending (「在这里说话用 speak。」) made her say it; she is told it stayed, and that saying it is speak.
UNSENT_NOTE = '这段没发出去：「%s」。如果这段是写给自己的，就让它留着，这一次到此结束，不用再调用工具把它发出去；要对这里的人说，用 speak。'
UNSENT_CHARS = 40
REPLY_THINK_NOTE = '这一次还没写心里话：先调用 think，再用 speak 说话；不说就不再调用工具。'


def _without_tool_notes(context):
    """Under the intake (ADR-137 D1, map G2) a block's fixed explanation is in the description of the tool that acts on
    it (role_tools._intake_words), not in the notice; what a note says of this turn only stays."""
    from . import notes as _notes
    from .context import UNDERSTANDING_NOTE
    out=dict(context)
    for key,fixed in (('pictures_from_program',role_tools.PICTURES_NOTE),('note_places_from_program',_notes.PLACES_NOTE),
                      ('understanding_update_from_program',UNDERSTANDING_NOTE)):
        block=out.get(key)
        if isinstance(block,dict) and isinstance(block.get('note'),str) and block['note'].startswith(fixed):
            rest=block['note'][len(fixed):]
            out[key]={**{k:v for k,v in block.items() if k!='note'},**({'note':rest} if rest else {})}
    return out


def _intake_cause(diagnostic):
    """What stopped a turn, in words (ADR-137 D1, map §10): the stored failure's first line without paths or a
    traceback; the record keeps the whole."""
    first = next((line.strip() for line in str(diagnostic or '').splitlines() if line.strip()
                  and not line.startswith(('Traceback', '  File ', '    '))), '')
    import re
    first = re.sub(r'([A-Za-z]:)?[\\/][^\s，。；]+', '', first).strip()
    return (first[:200] or '没留下原因') + '。'


def prepared_record(manifest, person_id, policy_epoch):
    """context.prepared (ADR-067): the manifest (what was selected, the context's hash) and who the turn is with, as
    the memory view looks it up (native_cognition); the context itself is the episode's own."""
    return {'manifest':manifest,'context':{'person_id':person_id,'policy_epoch':policy_epoch}}


class Coordinator:
    def __init__(self, store: Store, character: Lane, *, context=None, publisher=None, crash=lambda point:None,
                 task_service=None, **_ignored):
        self.store,self.character = store,character
        self.context=context or ContextBuilder(store)
        self.publisher=publisher or PublishService(store,crash=crash)
        self.crash=crash
        self.lock=threading.RLock()
        self.scheduler=None
        self.native_session_resolver=None
        self.appraiser=None           # optional affect appraiser route; runs after commit, never inside a turn
        self.attend=None              # the relevance gate's lane (attend.py); without it every wake runs the full turn
        self.appraisals={}
        # The plugin's view of the two brains talking (native_worker.py): a collaboration entry for her
        # conversation, and a message for a running action session. Both are optional observers.
        self.on_collab=None
        self.on_action_message=None
        self.restart_pending=lambda:False      # whether a worker restart waits (Chat wires it; ADR-112 §12.2)
        from .tasks import TaskService
        self.tasks=task_service or TaskService(store)
        self.tools=role_tools.RoleTools(self)

    def ingest(self, event: dict, *, persona='P1'):
        with self.lock:
            scene=scene_records.authorize(self.store, event['scene_id'], event['person_id'])
            ep_id='ep-'+sha(canonical([event['scene_id'],event['event_id'],event.get('episode_kind','external')]))[:32]
            existing=episode_records.get(self.store, ep_id)
            if existing:
                self.store.audit(ep_id,'ingress.deduped',{'event_id':event['event_id']},scene['scope_key'])
                return existing
            from .ingress import persist_input
            persist_input(self.store,event)
            from . import attend, whose as whose_of
            whose=whose_of.of_turn(self.store,None,event)          # ADR-111: whose work this turn hands over
            if self.attend and attend.gated(scene,event):
                # The gate first: nothing is recalled until she chooses to join (attend.py).
                ep=episode_records.save(self.store, {'_id':ep_id,'scene_id':scene['_id'],'scope_key':scene['scope_key'],'policy_epoch':scene['policy_epoch'],'source_event_id':event['event_id'],'episode_kind':event.get('episode_kind','external'),'state':'ATTENDING','persona':persona,'person_id':event['person_id'],'attend_event':event,'context':{},'manifest':{},'monologue_refs':[],'whose':whose},stream=ep_id)
                if scene.get('character_context'):
                    ep=self._update(ep,character_context=scene['character_context'])
                if self.native_session_resolver:
                    ep=self._update(ep,native_session_id=self._role_session(event,ep_id,scene,persona))
                return self.advance(ep_id)
            _,context,manifest=self.context.prepare(event,persona)
            self.store.audit(ep_id,'context.prepared',prepared_record(manifest,event['person_id'],scene['policy_epoch']),scene['scope_key'])
            from . import errands
            errand=errands.carried(self.store,event)       # ADR-066: home's authority, for this turn only
            ep=episode_records.save(self.store, {'_id':ep_id,'scene_id':scene['_id'],'scope_key':scene['scope_key'],'policy_epoch':scene['policy_epoch'],'source_event_id':event['event_id'],'episode_kind':event.get('episode_kind','external'),'state':'PREPARED','persona':persona,'manifest':manifest,'context':context,'system_ref':manifest['system_ref'],'person_id':event['person_id'],'monologue_refs':[],'whose':whose,**({'errand':errand} if errand else {}),**{k:event[k] for k in ('task_id','intent_revision','delegation_depth') if k in event}},stream=ep_id)
            if scene.get('character_context'):
                ep=self._update(ep,character_context=scene['character_context'])
            if event.get('native_session_id') or self.native_session_resolver:
                ep=self._update(ep,native_session_id=self._role_session(event,ep_id,scene,persona))
            return self.advance(ep_id)

    def _binding(self, ep):
        binding=f"{character_id(self.store.config)}:{ep['scene_id']}:{ep['policy_epoch']}:{ep['persona']}"
        return binding+':'+ep['character_context'] if ep.get('character_context') else binding

    def _role_session(self, event, ep_id, scene, persona):
        """The native role session this turn runs in; same rule as native binding."""
        if event.get('native_session_id'):
            return event['native_session_id']
        proto={'_id':ep_id,'scene_id':scene['_id'],'scope_key':scene['scope_key'],'person_id':event['person_id'],'persona':persona,
               'policy_epoch':scene['policy_epoch'],**({'character_context':scene['character_context']} if scene.get('character_context') else {}),
               **{k:event[k] for k in ('task_id',) if k in event}}
        return self.native_session_resolver(proto)

    def _update(self, ep, **changes):
        row=episode_records.save(self.store, {**ep,**changes},expected=ep['revision'],stream=ep['_id'])
        if changes.get('state') in ('COMMITTED','WAITING_TASK') and (ep.get('manifest') or {}).get('told'):
            from . import faults
            faults.told(self.store,{**ep,**changes})
        return row

    # ── the action brain asks her (ask_character) ────────────────────
    def consult(self, task, call_key, args):
        """One internal turn in her role session: she answers the action brain with task op answer.

        No publication, no task claim, no new authority. Serialized with her other turns; the action
        brain's tool waits for the answer, never holding the task/effects lock (tasks.py).
        """
        if set(args)-{'question','context'} or not isinstance(args.get('question'),str) or not args['question'].strip():
            raise ValueError('CONSULT_QUESTION_REQUIRED')
        if not isinstance(args.get('context',''),str):raise ValueError('CONSULT_CONTEXT_MUST_BE_TEXT')
        question=args['question'].strip()
        with self.lock:
            ep=self._task_turn(task,'consult',call_key,question,
                {'kind':'action_question','question':question,'action_context':args.get('context','')},
                before=lambda:self.collab(task,'question',{'from':'action','text':question},entry_id='q:'+call_key))
            if ep['state']!='COMMITTED' or not ep.get('answer'):
                raise ProtocolFailure('CONSULT_NOT_ANSWERED: '+str(ep.get('failure') or ep['state']))
            self.collab(task,'answer',{'from':'character','text':ep['answer']},entry_id='a:'+call_key)
            return {'answer':ep['answer'],'kind':'character_interpretation','internal':True,
                'context_diagnostics':{k:ep['context'][k] for k in ('retrieval_diagnostic_from_host',) if k in ep['context']}}

    # ── a stage of the action brain at its limit (ADR-112 §12.2) ──────
    def time_up(self, task, facts, key):
        """Her task_time turn, on a thread of its own while the stage goes on: the program tells her the stage reached
        its limit, and she chooses with her task tool (more, message, stop) or lets it end (time_up.py). A failure is
        recorded; the stage's window still bounds it."""
        from .time_up import TEXT, TIME_UP_VERSION, started
        try:
            with self.lock:
                current=started(self.tasks,task['_id'])
                if not current:
                    self.store.audit(task['_id'],'task.time_up_failed',{'key':key,'error':'STAGE_ALREADY_OVER'},
                                     task['scope_key'])
                    return None          # it ended, or was cut, before her turn could start
                return self._task_turn(current,'task_time','time-up:'+key,TEXT,
                    {'kind':'task_time','version':TIME_UP_VERSION,**facts})
        except Exception as exc:         # noqa: BLE001 recorded; the window ends the stage
            self.store.audit(task['_id'],'task.time_up_failed',{'key':key,'error':type(exc).__name__,
                             'detail':excerpt(str(exc),300)},task['scope_key'])
            return None

    def _task_turn(self, task, kind, event_key, text, trusted, before=None):
        """A turn of hers about a running task, in the conversation the task belongs to: for one begun on an errand,
        the home turn that sent it, whose place, person and scope the task carries (delegate); for work moved to the
        Web chat from a line (ADR-111 §3.5), the task's own session. Runs it unless it already ended."""
        self.tasks.valid(task)
        scene=scene_records.authorize(self.store, task['scene_id'], task['requester_id'])
        from . import errands, whose as whose_of
        begun=episode_records.get(self.store, task['episode_id']) or {}
        belongs=begun.get('errand') or begun
        original=errands.home_turn(self.store,begun) if begun else None
        moved=whose_of.moved(task,begun)
        if moved and original:
            # Authorized by the task's own fields, in the task's session, with that session's persona and character
            # context.
            row=session_records.get(self.store, task.get('native_session_id'),
                                    fields=['persona','character_context']) or {}
            original={'persona':row.get('persona') or original['persona'],
                      'native_session_id':task.get('native_session_id'),
                      **({'character_context':row['character_context']} if row.get('character_context') else {})}
        elif (not original or scene['scope_key']!=task['scope_key']
                or any(belongs.get(field)!=task[key] for field,key in (('scene_id','scene_id'),
                       ('person_id','requester_id'),('scope_key','scope_key'),('policy_epoch','policy_epoch')))):
            raise Denied('CONSULT_CONTEXT_UNAVAILABLE')
        source=message_records.get(self.store,task['raw_input_refs'][0],
            scene=task['scene_id'],scope=task['scope_key'],epoch=task['policy_epoch'])
        if not source and not moved:raise ValueError('CONSULT_SOURCE_MISSING')
        source=source or {'text':None,'_id':None}
        if before:before()
        ep_id='ep-'+sha(canonical([task['scene_id'],event_key,kind]))[:32]
        ep=episode_records.get(self.store, ep_id)
        if not ep:
            event={'event_id':event_key,'scene_id':task['scene_id'],'person_id':task['requester_id'],
                'text':text,'episode_kind':kind,'task_id':task['_id'],
                'trusted_context_events':[{'kind':trusted['kind'],'task':task['_id'],'title':task.get('title') or task['goal'],
                    'brief':task.get('brief') or task['goal'],'original_input':source['text'],
                    'original_input_id':source['_id'],**trusted}]}
            if group:=program_group_context(source):event['group_context']=group
            _,context,manifest=self.context.prepare(event,original['persona'])
            ep=episode_records.save(self.store, {'_id':ep_id,'scene_id':scene['_id'],'scope_key':scene['scope_key'],
                'policy_epoch':scene['policy_epoch'],'source_event_id':event_key,'episode_kind':kind,
                'state':'PREPARED','persona':original['persona'],'person_id':task['requester_id'],
                'manifest':manifest,'context':context,'system_ref':manifest['system_ref'],'monologue_refs':[],
                'task_id':task['_id'],'native_session_id':original.get('native_session_id'),
                'whose':whose_of.of_task(self.store,task),
                **({'character_context':original['character_context']} if original.get('character_context') else {})},
                stream=ep_id)
        if ep['state'] in ('PREPARED','TURN'):
            ep=self._turn(ep)          # a turn that failed is never run again under the same key
        return ep

    # ── one turn ────────────────────────────────────────────────────
    def _notice(self, ep):
        """What follows the prepared context in the turn's first message: what this turn has of its own (a consult, a
        resumed turn), then THINK_FIRST, always last, where the turn asks for her thought. The rest of the turn
        instruction is in her system prompt (block_guide.py, ADR-056)."""
        kind=role_tools.turn_kind(ep)
        asks=role_tools.asks_thought(ep)      # ADR-099: no think in this turn, nothing asks for her thought
        own={'consult':'turn_consult','task_time':'turn_task_time'}.get(kind)
        extra=prompt_path(self.store.config,own+('.md' if asks else '_thinking.md')).read_text(
            encoding='utf-8') if own else ''
        if ep.get('resume_diagnostic'):
            # The stored failure (often a traceback with paths) is read only at home; elsewhere she is told plainly
            # that the turn did not finish, in words she could repeat without giving away the machine (ADR-050). Under
            # the intake (ADR-137 D1, map §10) home is told what failed in words, never the traceback.
            from . import intake as _intake
            home=(ep.get('manifest') or {}).get('session_class')==visibility.OWNER_PRIVATE
            if home and _intake.on():
                extra+='\n宿主上次中断了这一次（不是新的用户指令；继续原来的事）：'+_intake_cause(ep['resume_diagnostic'])
            elif home:
                extra+='\n宿主上次中断了这一次（不是新的用户指令；继续原来的事）：'+ep['resume_diagnostic'][:1200]
            else:
                extra+='\n这一次上次没做完（不是新的消息；接着把原来的事做完）。'
            done=[call['tool'] for call in sorted((ep.get('tool_calls') or {}).values(),key=lambda c:c['seq']) if 'result' in call]
            if done:
                extra+='\n这一次中断前已经生效的工具调用（不用再做一遍）：'+'、'.join(done)
            tasks=task_records.many(self.store,ep.get('task_ids') or []).rows(fields=['title','goal'])
            if tasks:
                extra+='\n这一次中断前已经动手的事（不要再交一遍）：'+'、'.join(
                    '「%s」（%s）'%(row.get('title') or row.get('goal'),row['_id']) for row in tasks)
        return (extra.strip('\n') + ('\n' + THINK_FIRST if asks else '')).lstrip('\n')

    @staticmethod
    def _operation(ep_id, generation):
        return ep_id+':TURN'+(':resume:'+str(generation) if generation else '')

    def _turn(self, ep):
        """Run (or resume) the episode's native turn until it ends or she answers. A turn that fails its check ends
        here, where every turn ends, and is told (ADR-128 D3); the caller gets the failed episode back."""
        try:
            try:
                return self._carried(ep)
            except ProtocolFailure as exc:
                return self._failed(ep['_id'], exc)
        finally:
            # The native turn waits after each stage for another one (a repair note); tell it there is none.
            done=getattr(self.character,'turn_done',None)
            if done:
                done(episode_records.get(self.store, ep['_id']) or ep)

    def _carried(self, ep):
        try:
            return self._run_turn(ep)
        except SessionCarried as exc:
            # ADR-028: the turn runs again, once, in the session that replaced the one that no longer fit.
            self.store.audit(ep['_id'],'turn.carried',{'successor':exc.successor},ep['scope_key'])
            ep=episode_records.get(self.store, ep['_id'])
            ep=self._update(ep,resume_diagnostic=exc.note)
            return self._run_turn(ep)

    def _failed(self, ep_id, exc):
        """The turn failed its check: ended FAILED_PROTOCOL once, then the developer's note and her line where it
        happened (faults.turn_failed). A report that fails is recorded on the turn and never becomes the next
        failure."""
        ep=episode_records.get(self.store, ep_id)
        self.store.audit(ep_id,'phase.failed',{'reason':str(exc)},ep['scope_key'])
        ep=self._update(ep,state='FAILED_PROTOCOL',failure=str(exc))
        try:
            faults.turn_failed(self.store, ep, ep['failure'])
        except Exception as error:       # noqa: BLE001 recorded on the turn; the turn is still ended
            self.store.audit(ep_id,'turn.fault_unreported',{'error':excerpt(str(error),300)},ep['scope_key'])
        return ep

    def _run_turn(self, ep):
        kind=role_tools.turn_kind(ep)
        names=role_tools.exposed(self.store,ep)
        listed=role_tools.toolbox(self.store,ep)     # what the model sees: the conversation's list, every turn
        generation=int(ep.get('turn_generation') or 0)
        fresh=ep['state']=='PREPARED'
        changes={}
        if not fresh:
            # A native turn whose result was saved (its lane receipt) is replayed from it, never generated
            # again; one that never finished runs again as a new native turn.
            if not receipt_records.lane_get(self.store, self._operation(ep['_id'],generation)):
                generation+=1
            # delegate saves its task before the call is recorded: a task this episode made is its own.
            made=[row['_id'] for row in task_records.of_episode(self.store,ep['_id']).rows(fields=['_id'])]
            changes['task_ids']=[*dict.fromkeys([*(ep.get('task_ids') or []),*made])]
        ep=self._update(ep,state='TURN',turn_tools=names,turn_generation=generation,
                        turn_thought=False if fresh else bool(ep.get('turn_thought')),**changes)
        operation=self._operation(ep['_id'],generation)
        instruction=self._notice(ep)
        from . import channel_kinds
        qq=bool(channel_kinds.reply_parts(ep['scene_id']))      # where QQ's rules apply (ADR-129 D9)
        handler=lambda call_id,name,args,thinking=None:self.tools.call(ep['_id'],call_id,name,args,thinking)
        note=''
        seen=[]
        for attempt in range(answers.REPAIRS+1):
            value=self._deliver(ep,operation if not attempt else operation+':fix-'+str(attempt),
                                instruction if not attempt else note,listed,handler,first=not attempt)
            seen+=list(value.seen_inputs or ())
            ep=episode_records.get(self.store, ep['_id'])
            if not attempt and not value.tool_calls:
                # ADR-099: a turn that made no call has its thought from its one response (none when it asks for it).
                ep=self.tools.take_thought(ep,'end',value.thinking or {})
            if not attempt:
                ep=self.tools.thought_not_carried(ep)     # ADR-101: one row for every turn not asking for it
            if value.finish_reason not in answers.MODEL_FINISHES:
                # Not her mistake (a transport error after DSH's retries, an interrupted turn).
                raise ProtocolFailure('TURN_NOT_FINISHED: '+json.dumps({'finish_reason':value.finish_reason,
                    'diagnostic':value.diagnostic,'request_refs':value.request_refs},ensure_ascii=False))
            if kind=='consult' and ep.get('answer'):
                return self._update(ep,state='COMMITTED')
            if kind==role_tools.TASK_TIME:
                # ADR-112 §12.2: she chose with her task tool, or let the stage end; nothing of it is said to anyone.
                return self._update(ep,state='COMMITTED')
            if kind!=role_tools.CONSULT:
                # ADR-064 phase 2, ADR-129 D8: in every conversation only speak speaks. Words in the body never leave:
                # in a turn that spoke they are its ending (ADR-076 R10); written with no speak at all she is told once
                # in this turn that they stayed (leaving them is fine), then her next turn here says they were not
                # sent. Not calling speak is silence. Where QQ's rules apply, a turn with no thought is handed back;
                # in a local conversation, a turn with no speak and nothing written that was cut at its length limit
                # is (a cut is not her silence), and keeps failing as before.
                pieces=[text.strip() for text in (value.said if value.said is not None else [value.content or ''])
                        if isinstance(text,str) and text.strip()]
                speech='' if ep.get('reply') else '\n\n'.join(pieces)
                issue=None
                # ADR-131 D4: a turn she ended with end_turn is not handed back; what it leaves is recorded below.
                ended=any(call.get('tool')==role_tools.END_TURN and call.get('conclude')
                          for call in (ep.get('tool_calls') or {}).values())
                if ended:
                    pass
                elif qq and role_tools.asks_thought(ep) and not ep.get('turn_thought') and not ep.get('reply'):
                    issue,note='no_thought',REPLY_THINK_NOTE
                elif speech and not attempt:
                    issue,note='unsent',UNSENT_NOTE%speech          # whole, as written: she may reply it as is
                elif not qq and not ep.get('reply') and not speech and value.finish_reason=='length':
                    issue,note='length',answers.CUT_SPEAK
                if issue is None or (attempt==answers.REPAIRS and issue!='length'):
                    if speech:
                        scene_records.hold_unsent(self.store, ep['scene_id'], {
                            'text':excerpt(' '.join(speech.split()),UNSENT_CHARS),'episode_id':ep['_id']})
                        self.store.audit(ep['_id'],'turn.unsent_body',{'chars':len(speech)},ep['scope_key'])
                    elif pieces:
                        # Her ending after she spoke: kept as a count for the operator, never told back to her.
                        self.store.audit(ep['_id'],'turn.ending_body',{'chars':len('\n\n'.join(pieces)),
                            'parts':(ep.get('reply') or {}).get('parts')},ep['scope_key'])
                    self._absorb(ep,seen)
                    said=(ep.get('reply') or {}).get('parts')
                    return self._update(ep,state='WAITING_TASK' if self._waits(ep) else 'COMMITTED',
                        **({} if said else {'silent_reason':'这次没有 speak'}))
                self.store.audit(ep['_id'],'turn.rejected',{'operation':operation,'attempt':attempt,'problem':issue,
                    'request_refs':value.request_refs},ep['scope_key'])
                continue
            # A consult turn is not speech in a conversation: its answer goes to the action brain (task answer).
            issue=answers.consult_problem(value)
            self.store.audit(ep['_id'],'turn.rejected',{'operation':operation,'attempt':attempt,'problem':issue,
                'request_refs':value.request_refs},ep['scope_key'])
            note=answers.turn_note(issue)
        raise ProtocolFailure('INVALID_TURN_OUTPUT: '+json.dumps({'problem':issue,'finish_reason':value.finish_reason,
            'request_refs':value.request_refs},ensure_ascii=False))

    def _absorb(self, ep, seen):
        """Platform lines that came into her view for the first time during this turn are hers now: she answered
        them here, or chose not to. Each still waiting for its own turn is marked, and the queue completes it
        without one (chat.py) — the same line is never answered twice."""
        if 'speak' not in (ep.get('turn_tools') or ()):
            return                      # a turn that cannot answer in the conversation does not take its lines (ADR-108 D1)
        own='in-'+ep['_id']
        for input_id in dict.fromkeys(seen):
            row=message_records.get(self.store,input_id,scene=ep['scene_id'],direction='inbound')
            if not row or input_id==own or row.get('absorbed_by') or row.get('ingress_state')!='ACCEPTED':
                continue
            message_records.save(self.store, {**row,'absorbed_by':ep['_id']},expected=row['revision'],stream=ep['_id'])
            self.store.audit(ep['_id'],'input.absorbed',{'input_id':input_id},ep['scope_key'])

    def _deliver(self, ep, operation, text, names, handler, *, first):
        """One delivery to her role session: the turn's notice, or the program's note in the same turn."""
        require_current_feedback(self.store, ep)
        self.store.audit(ep['_id'],'turn.started',{'operation':operation,'tools':names},ep['scope_key'])
        # A group turn brings the pictures of the line that started it (role_tools.turn_pictures).
        pulled,shown=role_tools.turn_pictures(self.store,ep) if first else ([],None)
        context={**ep['context'],'pictures_from_program':shown} if shown else ep['context']
        # What she reads is on the local clock; the stored context keeps UTC for the program (local_time.py).
        from . import local_time
        context=local_time.for_model(context,local_time.her_zone(self.store))
        # What each block is for is in her system prompt; a block saying the same again arrives without it (ADR-056).
        # Under the intake (ADR-137 D1) there is no guide to the keys: the plugin puts each block's note with the
        # program's rules or in its tool's description.
        from . import block_guide, intake
        composes=getattr(self.character,'composes_context',False)
        drawn=intake.on() and composes
        if not drawn:
            context=block_guide.strip(context)
        else:
            context=_without_tool_notes(context)
        if pulled:
            fresh=episode_records.get(self.store, ep['_id'])
            self._update(fresh,looked=[*dict.fromkeys([*(fresh.get('looked') or []),*(ref for ref,_,_ in pulled)])])
        # A native role session composes the notice itself: what it still shows verbatim is not repeated, and the
        # turn's ceiling applies to what it then sends. A context sent whole is held to the ceiling here.
        from . import context_budget
        delivery=({'context':context,'tail':text,'episode_id':ep['_id'],'ceiling':context_budget.ceiling()}
                  if first and getattr(self.character,'composes_context',False) else {})
        if first and 'context' not in delivery:
            import copy
            context=copy.deepcopy(context)
            trimmed=context_budget.trim_turn(context)
            if trimmed:
                self.store.audit(ep['_id'],'context.trimmed',{'left_out':trimmed,'chars':context_budget.size(context)},
                                 ep['scope_key'])
        if pulled:
            # Each under the first line of the line it came from, in a message of their own before her notice.
            delivery['pictures']=[{'ref':ref,**payload['image'],'head':head} for ref,payload,head in pulled]
        body=(json.dumps(context,ensure_ascii=False,default=str)+('\n'+text if text else '')) if first and 'context' not in delivery else text
        if drawn:
            # Both texts go: the plugin draws the intake, and runs with its system text, only when it knows the table.
            delivery={**delivery,'system_intake':episode_system(self.store,ep,intake=True),'intake':intake.version()}
        value=self.character.generate(self._binding(ep),operation,'TURN' if first else 'REPAIR',body,
                                      episode_system(self.store,ep),tools=names,handler=handler,
                                      trigger='note' if ep['context'].get('note_from_program')
                                      else TRIGGERS.get(role_tools.turn_kind(ep),'message'),**delivery)
        self.crash('after_lane_delivery')
        from .state import content_ref
        self.store.audit(ep['_id'],'turn.output',{'operation':operation,**content_ref(value.content),
            'reasoning':content_ref(value.reasoning),'finish_reason':value.finish_reason,'diagnostic':value.diagnostic,
            'request_refs':value.request_refs,'receipt':value.receipt,'delivery':value.delivery},ep['scope_key'])
        if getattr(value,'prompt_tokens',None):
            # ADR-049: words about the conversation's length come from this; the number is never shown to her.
            scene_records.note_tokens(self.store, ep['scene_id'], int(value.prompt_tokens))
        require_current_feedback(self.store, ep)
        return value

    def _waits(self, ep):
        return any((task_records.get(self.store, task_id, fields=['state']) or {}).get('state') in ('READY','RUNNING')
                   for task_id in ep.get('task_ids') or ())

    def queue_reply(self, ep, planned):
        """ADR-064 phase 2: her reply's parts as outbound rows in order, each published at once; where QQ's rules apply
        (ADR-129 D9), at typing pace after what this turn already queued. A part that fails cancels the ones after it.
        Returns each with its state."""
        from .persona_model import effective
        from .render import model_and_policy
        from .rhythm import pacing
        from . import stickers
        from datetime import datetime as _dt, timezone as _tz
        ep_id=ep['_id']
        model,policy=model_and_policy(self.store,ep['persona'])
        earlier=message_records.turn_parts(self.store,ep_id,by=None).rows(fields=['segment_index','not_before','text'])
        start=max([_dt.now(_tz.utc)]+[clock.moment(row['not_before']) for row in earlier if row.get('not_before')])
        texts=([max(earlier,key=lambda row:row.get('segment_index') or 0).get('text') or ''] if earlier else [])+[part['text'] for part in planned]
        times=pacing(texts,start,effective(model,'speak.chars_per_second',policy) or 12,
                     effective(model,'speak.min_gap_s',policy) or 1,effective(model,'speak.max_gap_s',policy) or 5)[-len(planned):]
        first=len(earlier)
        from . import channel_kinds
        paced=bool(channel_kinds.reply_parts(ep['scene_id']))     # a local conversation has no typing pace (D4)
        queued=[]
        for offset,part in enumerate(planned):
            index=first+offset
            key=ep_id+':speak:'+str(index)
            sequence=scene_records.next_seq(self.store, ep['scene_id'])
            row={'_id':key,'publication_key':key,'episode_id':ep_id,'scene_id':ep['scene_id'],'scene_seq':sequence,
                 'scope_key':ep['scope_key'],'policy_epoch':ep['policy_epoch'],'text':part['text'],'direction':'outbound',
                 'author':character_id(self.store.config),'phase':'SPEAK','reply_to':'in-'+ep_id,
                 'monologue_refs':ep.get('monologue_refs') or [],'delivery_state':'READY','segment_index':index,'reply_part':True,
                 **({'errand':True} if ep.get('errand') else {}),**(part.get('fields') or {})}
            if paced and (index or offset):
                row['not_before']=times[offset].isoformat()
            carried=((part.get('fields') or {}).get('attachment') or (part.get('fields') or {}).get('file') or {}).get('artifact_id')
            if carried and part['kind']!='sticker':
                # What a message carries into a conversation is that conversation's own from now on (ADR-120 §4),
                # written before the row, so a row that reaches the byte endpoint always finds it so.
                from . import own_files
                own_files.share(self.store,carried,ep['scope_key'])
            message_records.save(self.store, row,stream=ep_id)
            if part['kind']=='sticker':
                stickers.sent(self.store,ep['persona'],part['name'],ep['scene_id'])
            queued.append({'number':offset+1,'shown':part['shown'],'key':key,'state':'READY','seq':sequence})
        for item in queued:
            published=self.publisher.publish(item['key'])
            item['state']=published.get('delivery_state') or 'READY'
            self.crash('after_reply_part_publish')
            # only FAILED cancels the rest: UNKNOWN (send result unconfirmed) may already be on the platform
            if item['state']=='FAILED':
                self.publisher.cancel_after(published)
                for later in queued[queued.index(item)+1:]:
                    later['state']='CANCELLED_AFTER_FAILURE'
                break
        return queued

    def _attend(self, ep):
        """Ask the gate (attend.py) in her per-group session; 不理 ends the episode before any recall."""
        from . import attend
        from .state import content_ref
        event=ep['attend_event']
        scene=scene_records.authorize(self.store, ep['scene_id'], ep['person_id'])
        row=message_records.get(self.store, 'in-'+ep['_id'])
        operation=ep['_id']+':ATTEND:0'
        self.store.audit(ep['_id'],'phase.started',{'operation':operation,'phase':'ATTEND'},ep['scope_key'])
        try:
            material=attend.material(self.store,scene,event,row,ep['persona'])
            from . import local_time
            material=local_time.for_model(material,local_time.her_zone(self.store))
            question=attend.instruction(self.store.config)+'\n'+json.dumps(material,ensure_ascii=False)
            system=attend.system(self.store,ep['persona'])
            def generate(attempt, note):
                current=operation if not attempt else operation+':fix-'+str(attempt)
                value=self.attend.generate(self._binding(ep),current,'ATTEND',note or question,system)
                self.store.audit(ep['_id'],'phase.output',{'operation':current,'phase':'ATTEND',**content_ref(value.content),
                    'finish_reason':value.finish_reason,'request_refs':value.request_refs},ep['scope_key'])
                return value
            def rejected(attempt, issue, value):
                self.store.audit(ep['_id'],'phase.rejected',{'operation':operation,'phase':'ATTEND','attempt':attempt,
                    'problem':issue,'request_refs':value.request_refs},ep['scope_key'])
            from . import host_stops
            value,verdict=answers.ask(generate,attend.NEED,attend.check,rejected=rejected)
            cause=None
            if verdict is None:          # not the model's mistake: the gate could not answer
                verdict={'choice':'failed','reason':'没判出来：'+value.finish_reason}
                cause=host_stops.missed_cause(finish_reason=value.finish_reason)
        except (Denied,ProtocolFailure):
            raise
        except answers.Rejected as exc:
            verdict={'choice':'failed','reason':'没判出来：没有按 接话／不理 回答'}
            cause='unanswered'
            self.store.audit(ep['_id'],'attend.failed',{'problem':exc.problem},ep['scope_key'])
        except Exception as exc:
            # A gate that cannot answer lets the message pass quietly; it never fails the turn.
            from . import host_stops
            verdict={'choice':'failed','reason':'没判出来：程序出错（%s）'%type(exc).__name__}
            cause=host_stops.missed_cause(error=exc)
            self.store.audit(ep['_id'],'attend.failed',{'error':str(exc)[:300]},ep['scope_key'])
        self.store.audit(ep['_id'],'attend.verdict',verdict,ep['scope_key'])
        if verdict['choice']=='failed':
            host_stops.missed_look(self.store,ep,cause or 'error')
        row=message_records.get(self.store, 'in-'+ep['_id'])     # the chunker may have stamped it meanwhile
        if row:
            # A gate that could not decide is the program's failure, never her 不理 (her ask, 2026-10-14): it is
            # counted apart and shown at home (host_stops.block).
            outcome={'join':'ATTEND_JOIN','failed':'ATTEND_FAILED'}.get(verdict['choice'],'ATTEND_QUIET')
            message_records.save(self.store, {**row,'processing_outcome':outcome,
                                       'attend':verdict},expected=row['revision'],stream=ep['_id'])
        fallback=verdict['choice']=='failed' and attend.addressed(event)
        if fallback:
            # ADR-086 E1 (her condition): a gate that could not answer on an @ or a reply to her is not her 不理:
            # the turn runs as it did before the gate asked, and the record says why.
            self.store.audit(ep['_id'],'attend.fallback',{'reason':verdict['reason']},ep['scope_key'])
        if verdict['choice']!='join' and not fallback:
            from . import notices
            if verdict['choice']=='quiet':
                notices.drop_seen(self.store,ep['scene_id'])    # the notices the gate showed were seen once
                if row:                                         # her next turn there lists it once (her ask)
                    attend.hold_passed(self.store,ep['scene_id'],row['_id'],row.get('received_at'))
            return self._update(ep,state='COMMITTED',attend=verdict,
                                silent_reason=verdict['reason'] if verdict['choice']=='failed' else '不理：'+verdict['reason'])
        _,context,manifest=self.context.prepare(event,ep['persona'])
        if not fallback:
            context['attend_from_program']='你刚才决定接这次话：'+(verdict['reason'] or '想说点什么')
        self.store.audit(ep['_id'],'context.prepared',prepared_record(manifest,ep['person_id'],ep['policy_epoch']),ep['scope_key'])
        return self._update(ep,state='PREPARED',attend=verdict,context=context,manifest=manifest,
                            system_ref=manifest['system_ref'])

    def advance(self, ep_id: str):
        ep=self._advance(ep_id)
        if (self.appraiser and ep.get('state') in ('COMMITTED','WAITING_TASK') and ep['_id'] not in self.appraisals
                and ep.get('episode_kind') not in role_tools.ABOUT_A_TASK and (ep.get('attend') or {}).get('choice')!='quiet'):
            import threading as _threading
            worker=_threading.Thread(target=self.appraiser.run,args=(ep['_id'],),name='asuna-appraise',daemon=True)
            self.appraisals[ep['_id']]=worker
            worker.start()
        return ep

    def _advance(self, ep_id: str):
        with self.lock:
            ep=episode_records.get(self.store, ep_id)
            if not ep:
                raise ValueError('EPISODE_NOT_FOUND')
            if ep['state'] in ('SUPPRESSED', 'COMMITTED'):
                return ep
            from . import classifier
            if ep['state'] in ('PREPARED','ATTENDING') and classifier.held(self.store, ep):
                # ADR-135 D9: the crossing that opened this turn was held; the turn does not start.
                from . import unfinished
                return unfinished.without_turn(self.store, ep_id, 'CLASSIFIER_HELD') or ep
            try:
                require_current_feedback(self.store, ep)
            except FeedbackStale as exc:
                return self._suppress_feedback(ep, exc)
            if self.native_session_resolver and not ep.get('native_session_id'):
                ep=self._update(ep,native_session_id=self.native_session_resolver(ep))
            if ep['state']=='INTERRUPTED':
                # Explicitly resumed role generation keeps its scene/session. Completed tools and
                # publications are not replayed: tool calls keep their recorded results.
                ep=self._update(ep,state='TURN',
                                resume_diagnostic=ep.get('failure','宿主中断'))
            elif ep['state']=='TURN' and not ep.get('resume_diagnostic'):
                ep=self._update(ep,resume_diagnostic='宿主重启时这一次还没结束')
            try:
                if ep['state']=='ATTENDING':
                    ep=self._attend(ep)
                    if ep['state']=='COMMITTED':
                        return ep
                if ep['state'] in ('PREPARED','TURN'):
                    ep=self._turn(ep)
                return ep
            except FeedbackStale as exc:
                return self._suppress_feedback(episode_records.get(self.store, ep_id), exc)

    def _suppress_feedback(self, ep, error):
        self.store.audit(ep['_id'], 'feedback.suppressed', {'reason': str(error)}, ep['scope_key'])
        return self._update(ep, state='SUPPRESSED', feedback_suppression=str(error))

    def recover(self):
        self.store.recover_commits()
        episodes=episode_records.open(self.store,['PREPARED','TURN'],
                                      not_kind=role_tools.ABOUT_A_TASK).rows()
        for ep in episodes:
            if ep['state']=='TURN':
                self.publish_queued(ep['_id'])        # what her reply queued before the Host stopped still leaves
        return [self.advance(ep['_id']) for ep in episodes]

    def publish_queued(self, ep_id):
        """Her reply's parts written but not yet handed on (ADR-064 phase 2), in order; a FAILED one cancels the rest (UNKNOWN does not)."""
        for row in message_records.turn_parts(self.store,ep_id,speech=False,state='READY',reply_parts=True,
                                              by='segment_index').rows():
            published=self.publisher.publish(row['_id'])
            # only FAILED cancels the rest: UNKNOWN (send result unconfirmed) may already be on the platform
            if published.get('delivery_state')=='FAILED':
                self.publisher.cancel_after(published)
                break

    # ── working with the action brain (ADR-011 §4) ──────────────────
    def _grants(self, ep, whose, origin=None):
        """(development, integration profile, capabilities, network) for a task of this `whose` and `origin` (access.py;
        by default the origin a task of this turn would have) delegated from this episode: the development tools where
        `whose` earns them (ADR-111 §2.4), the integration profile the turn whose authority it carries earns
        (errands.home_turn: on an errand, the home turn that sent it), none for work for someone outside; each only
        where the access table allows the origin its resource. `network`: 'any' where the origin may reach the owner's
        own network, else 'public'; with neither network row, web_fetch and web_search are not given."""
        from .tasks import WORKSPACE_TOOLS, ACTION_DSH_CAPABILITIES, WEB_TOOLS, network_of
        from .vision import route_filtered_tool_names
        from .integration import event_profile, integration_tools
        from .grants import for_whose
        from . import access, errands
        config=self.store.config
        origin=origin or access.origin_of_new_task(self.store,ep,whose)
        ep=errands.home_turn(self.store,ep)
        source=message_records.get(self.store, 'in-'+ep['_id']) or {}
        event=source.get('event',{})
        development=(ep.get('episode_kind') not in role_tools.ABOUT_A_TASK and for_whose(self.store,whose)
                     and access.allowed(config,origin,'development'))
        capabilities=list(WORKSPACE_TOOLS)
        if development:
            from .development import DEVELOPMENT_TOOLS, PERSONA_JOB_TOOLS
            capabilities+=[*DEVELOPMENT_TOOLS,*PERSONA_JOB_TOOLS]
        integration=(None if (whose or {}).get('by')=='outside' or not access.allowed(config,origin,'integrations')
                     else event_profile(config,event,self.store))          # 'owner' | 'agent_home' | None
        if integration:capabilities+=integration_tools(integration)  # 按 profile 的白名单加，不整份 += INTEGRATION_TOOLS
        if access.allowed(config,origin,'drawing'):
            from .image_generation import available as image_available, GENERATE_IMAGE_TOOL
            if image_available(config):capabilities.append(GENERATE_IMAGE_TOOL)
            from . import svg_render
            # Rendering runs none of her code and reads only the task folder (owner 2026-10-08).
            if svg_render.available():capabilities.append(svg_render.RENDER_SVG_TOOL)
            # Her list of words that point at real people and places (private_words.py).
            from .private_words import PRIVATE_WORDS_TOOL
            capabilities.append(PRIVATE_WORDS_TOOL)
        from . import sandbox_backend
        # The Host sandbox confines writes only: where the table does not allow commands, the tool is not given.
        if not sandbox_backend.available(config) or not access.allowed(config,origin,'commands'):
            capabilities=[tool for tool in capabilities if (tool['name'] if isinstance(tool,dict) else tool)!='sandbox_run']
        network=network_of(config,origin)
        web=[name for name in ACTION_DSH_CAPABILITIES if network or name not in WEB_TOOLS]
        names=[*dict.fromkeys([*route_filtered_tool_names(capabilities,config),*web])]
        return development,integration,names,network or 'public'

    def delegate(self, ep, call_id, title, brief, tier=None, whose=None):
        """A new task: the action brain's first message is her brief (§4). `tier` (ADR-075): (tier, why) she chose.
        `whose` (ADR-111 §2.5): the one her `for` named, else the turn's."""
        from . import errands, places, whose as whose_of
        from .grants import workspace_grant
        whose=whose or whose_of.of(self.store,ep)
        if not whose:
            raise role_tools.Refused(role_tools.NOT_NOW['delegate'], ['NOT_NOW'])      # a note from outside whose origin is gone
        # A task begun on an errand is home's, and one begun in a reflection runs under home's own session: both turns
        # run in a session retired when they end, which a task would outlive (owner and her, 2026-10-20). Its grants
        # and its input are the home turn's that sent the errand (errands.home_turn).
        home=ep.get('errand') or ep
        authority=errands.home_turn(self.store,ep)
        local,owner=whose_of.home(self.store.config)
        if whose['by']=='outside' and home['scene_id']!=local:
            # Work for someone outside, taken on in another home conversation, runs on the Web chat for the owner
            # (ADR-111 §2.3), in that conversation's live session: a session is bound to one scene.
            scene=scene_records.get(self.store, local)
            where={'scene_id':local,'scope_key':scene['scope_key'],'person_id':owner,'policy_epoch':scene['policy_epoch']}
            session=self.native_session_resolver({'_id':'ep-for-'+sha(canonical([ep['_id'],call_id]))[:24],
                **where,'persona':ep['persona'],**({'character_context':scene['character_context']}
                                                   if scene.get('character_context') else {})}) if self.native_session_resolver else None
        else:
            where={k:home[k] for k in ('scene_id','scope_key','person_id','policy_epoch')}
            if whose.get('chosen') and whose['by']=='words':
                where['person_id']=whose['person_id']           # a person she named in this group turn
            session=self._task_session(ep)
        workspace_grant(self.store.config,where['scene_id'],where['person_id'])
        task_id='task-'+sha(canonical([ep['_id'],call_id]))[:32]
        task=task_records.get(self.store, task_id)
        said=None
        if not task and tier:
            from . import action_tiers
            tier,said=action_tiers.at_dispatch(*tier,self._zone())
        if not task:
            from . import access
            origin=access.origin_of_new_task(self.store,ep,whose)
            development,integration,names,network=self._grants(ep,whose,origin)
            source_ref=('in-'+authority['_id']) if authority.get('episode_kind')!='consult' else None
            if whose.get('chosen') and whose['by']=='words':
                source_ref=whose_of.line_in_turn(self.store,ep,whose['person_id']) or source_ref
            original=task_records.get(self.store, ep.get('task_id')) if ep.get('task_id') else None
            raw=[source_ref] if source_ref and message_records.get(self.store, source_ref, fields=['_id']) else (original or {}).get('raw_input_refs',[])
            with database_effects_lock(self.store.name):
                require_current_feedback(self.store, ep)
                task=task_records.save(self.store, {'_id':task_id,'request_key':task_id,'thread':task_id,'episode_id':ep['_id'],
                    'scene_id':where['scene_id'],'scope_key':where['scope_key'],'requester_id':where['person_id'],
                    'policy_epoch':where['policy_epoch'],'persona_revision':ep['manifest']['persona_revision'],
                    'intent_revision':1,'goal':title,'title':title,'brief':brief,'constraints':[],
                    'raw_input_refs':raw,'state':'READY','fencing_token':0,'tool_steps':0,
                    'integration_profile':integration,'development_grant':development,'network':network,
                    'allowed_capabilities':names,'native_session_id':session,'whose':whose,'origin':origin,
                    **({'errand_place':places.place_id(ep['scene_id'])} if ep.get('errand') else {}),
                    **({'tier':tier} if tier else {}),'created_at':now()},stream=ep['_id'])
            self._audit_whose(task,ep)
            self.crash('after_task_persist')
        fresh=episode_records.get(self.store, ep['_id'])
        self._update(fresh,task_ids=[*dict.fromkeys([*(fresh.get('task_ids') or []),task_id])])
        self.collab(task,'message',{'from':'character','text':brief,'title':title},entry_id='brief:'+task_id)
        return {**task,**({'tier_words':said} if said else {})}

    def _audit_whose(self, task, ep):
        """ADR-111: whose work a new task is, beside where it runs and the turn that handed it over, by structure only."""
        from . import visibility
        whose=task.get('whose') or {}
        def where(scene_id, person_id):
            scene=scene_records.get(self.store, scene_id, fields=['kind']) or {}
            return {'kind':scene.get('kind'),'class':visibility.session_class(self.store.config,self.store,
                                                                            {'_id':scene_id,**scene},person_id)}
        self.store.audit(task['_id'],'task.whose',{'by':whose.get('by'),'chosen':bool(whose.get('chosen')),
            'development_grant':bool(task.get('development_grant')),'integration_profile':task.get('integration_profile'),
            'runs':where(task['scene_id'],task['requester_id']),'turn':where(ep['scene_id'],ep['person_id']),
            **({'inherited':'unrecorded'} if whose.get('unrecorded') else {})},task['scope_key'])

    def _task_session(self, ep):
        """The role session a task of this turn belongs to: its own, or home's live one for a one-shot turn."""
        session=ep.get('native_session_id')
        if not role_tools._one_shot(ep):
            return session
        if ep.get('errand'):
            home=episode_records.get(self.store, ep['errand']['from'], fields=['native_session_id']) or {}
            found=home.get('native_session_id')
        else:
            side=session_records.get(self.store, session, fields=['reflection']) if session else None
            found=((side or {}).get('reflection') or {}).get('home_session_id')
        if not found and session:
            raise role_tools.Refused('家里的会话这会儿找不到（不是你的错）：这件回家再交，或者记一个 plan 到时候交。', ['HOME_SESSION_MISSING'])
        return found or session

    def _zone(self):
        from .schedule_rules import her_zone
        return her_zone(self.store.config)

    def _steer(self, ep, call_id, task, message):
        """Her words into a queued or running action session, read at its next step (ADR-011 §4)."""
        message_id='msg-'+sha(canonical([ep['_id'],call_id]))[:32]
        if not task_records.thread_message(self.store, message_id):
            task_records.save_message(self.store, {'_id':message_id,'task_id':task['_id'],'thread':task.get('thread') or task['_id'],
                'from':'character','text':message,'episode_id':ep['_id'],'delivered':False,
                'scope_key':task['scope_key'],'created_at':now()},stream=task['_id'])
            self.collab(task,'message',{'from':'character','text':message},entry_id=message_id)
            if self.on_action_message:
                self.on_action_message(task,{'id':message_id,'text':message})
        return {'task':task['_id'],'state':'做着的事下一步就会看到这句话',
                'action_brain':'它正在做这件事，接着原来的上下文：之前查到的它都还看得到。'}

    def message_action(self, ep, call_id, task, message):
        """Her words to the action brain about one task: steered into a running one, or continuing a finished one."""
        from . import whose as whose_of
        from .grants import for_whose
        # ADR-111 §2.4: the continuation keeps its task's whose and the grant it earns, never the turn's; the turn may
        # add words to work with the development grant only if its own whose earns it too.
        whose=whose_of.of_task(self.store,task)
        if ep.get('episode_kind')==role_tools.TASK_TIME:
            # The program asking her about this running task (ADR-112 §12.2): her words steer it within its own
            # grants; continuing it once it is back belongs to the turn its result opens.
            if task['state'] not in ('READY','RUNNING'):
                raise role_tools.Refused(TIME_UP_BACK, ['TASK_ALREADY_BACK'])
            return self._steer(ep,call_id,task,message)
        from . import access
        # The continuation keeps the earlier task's origin, never wider (access.py).
        origin=access.origin_of_new_task(self.store,ep,whose,earlier=task)
        development,integration,names,network=self._grants(ep,whose,origin)
        if (task.get('integration_profile')!=integration   # 比值，不是 truthy：owner 回合不能给窄授权任务补话，反过来也不行
                or bool(task.get('development_grant')) and not for_whose(self.store,whose_of.of(self.store,ep))):
            # Work under the owner's grants takes words only from a turn with the same grants (ADR-011 §6.2).
            raise role_tools.Refused('这一次的授权和原来那件事不一样，不能给它补话或接着做；要做就用 delegate 交一件新的。', ['TASK_OTHER_GRANT'])
        if task['state'] in ('READY','RUNNING'):
            return self._steer(ep,call_id,task,message)
        if task['state']=='STALE':
            raise role_tools.Refused('这件事正在被改（不是你的错）：等它的新版本回来再补话，结果回来会再叫你。', ['TASK_BEING_REVISED'])
        if task['state']=='CANCELLED' and task.get('cancel_reason')!='host_stop':
            raise role_tools.Refused('这件事已经叫停了，不能接着做；要再做就用 delegate 交一件新的。', ['TASK_STOPPED'])
        task_id='task-'+sha(canonical([ep['_id'],call_id]))[:32]
        continued=task_records.get(self.store, task_id)
        said=None
        if not continued:
            # ADR-053: decided once, here, and kept on the task: a context idle past the action route's limit is not
            # carried on (its provider has most likely dropped the cache); the continuation starts fresh.
            from .tasks import idle_minutes, last_used
            from . import action_tiers
            limit=idle_minutes(self.store.config,(task.get('tier') or {}).get('ran'))
            idle=(clock.now()-last_used(task)).total_seconds()/60
            fresh={'after_minutes':int(idle),'report_of':task['_id'],'limit':limit} if idle>limit else None
            tier,said=action_tiers.carried(task.get('tier'),fresh,self._zone())
            binding=(f"task:{task_id}:{ep['scope_key']}:{ep['policy_epoch']}:1" if fresh else
                     task.get('execution_binding') or f"task:{task['_id']}:{task['scope_key']}:{task['policy_epoch']}:{task['intent_revision']}")
            source_ref='in-'+ep['_id']
            raw=[source_ref] if message_records.get(self.store, source_ref, fields=['_id']) else task['raw_input_refs']
            with database_effects_lock(self.store.name):
                require_current_feedback(self.store, ep)
                continued=task_records.save(self.store, {'_id':task_id,'request_key':task_id,'thread':task.get('thread') or task['_id'],
                    'episode_id':ep['_id'],'scene_id':ep['scene_id'],'scope_key':ep['scope_key'],'requester_id':ep['person_id'],
                    'policy_epoch':ep['policy_epoch'],'persona_revision':ep['manifest']['persona_revision'],'intent_revision':1,
                    'goal':task.get('title') or task['goal'],'title':task.get('title') or task['goal'],'brief':message,
                    'constraints':[],'raw_input_refs':raw,'state':'READY','fencing_token':0,'tool_steps':0,
                    'integration_profile':integration,'development_grant':development,
                    # The task's own record, never widened (ADR-116 D1): 'any' only while this turn would give it too,
                    # as sandbox_run follows this turn's grants.
                    'network':'any' if task.get('network')=='any' and network=='any' else 'public',
                    'allowed_capabilities':names,'continues_task_id':task['_id'],'execution_binding':binding,
                    'whose':whose,'origin':origin,
                    **({'fresh_context':fresh} if fresh else {}),**({'tier':tier} if tier else {}),
                    'native_session_id':task.get('native_session_id') or ep.get('native_session_id'),
                    'created_at':now()},stream=ep['_id'])
                self._audit_whose(continued,ep)
        fresh=episode_records.get(self.store, ep['_id'])
        self._update(fresh,task_ids=[*dict.fromkeys([*(fresh.get('task_ids') or []),task_id])])
        self.collab(continued,'message',{'from':'character','text':message},entry_id='brief:'+task_id)
        from .tasks import queue_words
        fresh=continued.get('fresh_context')
        context=(('新开一份上下文：这件事上一趟已经闲了约 %d 分钟（超过 %d 分钟就不接着用），之前查到的工具输出它看不到了；'
                  '它手上只有原来的交代、上一趟的报告和你这句话。要它用的东西，就在这句话里写全，或者说清楚让它重新取。')
                 % (fresh['after_minutes'],fresh['limit'])) if fresh else '接着上一趟的上下文做：之前查到的它都还看得到。'
        return {'task':task_id,'continues':task['_id'],'state':'已经动手',
                **({'tier':said} if said else {}),
                'action_brain':context,'queue':queue_words(self.store,task_id),
                'note':'结果回来会再叫你。'}

    def collab(self, task, kind, data, entry_id=None):
        """One entry of the collaboration thread in her conversation (§7.1); the plugin draws it."""
        if not self.on_collab:
            return
        try:
            self.on_collab(task,{'id':entry_id or kind+':'+sha(canonical([task['_id'],kind,data]))[:16],
                                 'kind':kind,'at':now(),**data})
        except Exception as exc:          # the thread is a view; its failure never changes the turn
            self.store.audit(task['_id'],'collab.failed',{'error':str(exc)[:300]},task['scope_key'])
