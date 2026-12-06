/** Business receipt adapter over the single native Host scheduler.
 * These are Asuna acknowledgments, never fabricated DSH schedule/change events.
 *
 * Every change is made as her scheduler session (DSH's `actorSessionId`): DSH tells each other session a task involves
 * about a change by an injected `[SCHEDULE CHANGE]` notice, and a change of hers would otherwise reach a model. A
 * firing is told from such a notice by its first line, `[SCHEDULE REMINDER` (single or batch); both carry
 * `schedule_id_json`.
 */
import { nativeRoute } from './settings.js';

const FIRING = '[SCHEDULE REMINDER';
/** Python sends DSH's selector alone ({after_seconds}, {every_seconds}, {daily}, {weekly}); DSH takes it with its kind. */
const KINDS = { after_seconds: 'after', every_seconds: 'every', daily: 'daily', weekly: 'weekly', at: 'at' };
export function timingOf(selector) {
  const keys = Object.keys(selector);
  if (keys.length !== 1 || !KINDS[keys[0]]) throw new Error('Asuna schedule timing needs exactly one selector: ' + keys.join(', '));
  return { kind: KINDS[keys[0]], [keys[0]]: selector[keys[0]] };
}
/** A task of hers: delivered to that session. */
const targets = (row, sessionId) => row.target?.kind === 'session' && row.target.sessionId === sessionId;
/** DSH 0.2.2 ends a finished one-shot; a record stored by an older DSH reads `inactive`. */
const ended = status => status === 'ended' || status === 'inactive';
/** ADR-122 step 2: the scheduler session continues in a new one after this many firings (each one a turn there), so
 * a plan's linked session stays small to open (owner, 2026-12-04: by turn count). */
export const SCHEDULER_ROTATE_TURNS = 3000;
export class NativeSchedules {
  constructor(core) {
    this.core = core; this.ctx = core.ctx; this.serial = Promise.resolve();
    this.known = new Map();         // scheduler session → what its log says so far (index)
    this.through = new Map();       // scheduler session → the last dispatch the worker has
    this.rotateTurns = SCHEDULER_ROTATE_TURNS;
    this.rotating = null; this.notRotated = false;
    this.opening = new Map();       // scheduler session → its agent being opened (agent)
  }

  /** A scheduler session's agent, opened here so the plugin holds its handle and closes it when the session moves on
   * (moveTo, ADR-138). One opening per session at a time: DSH's delivery and the worker's read may ask at once. */
  agent(sessionId) {
    const existing = this.ctx.agents.get(sessionId);
    if (existing) return Promise.resolve(existing);
    if (!this.opening.has(sessionId))
      this.opening.set(sessionId, this.open(sessionId).finally(() => this.opening.delete(sessionId)));
    return this.opening.get(sessionId);
  }

  /** DSH opens a session for a delivery through `schedule/resolve-agent`: a scheduler session (by its stored preset)
   * is opened by agent(), any other one by DSH (`next`). */
  async resolve(sessionId, next) {
    if (this.opening.has(sessionId)) return this.agent(sessionId);
    if (this.ctx.agents.get(sessionId)) return next();
    const header = (await this.ctx.sessionPersistence.stat(sessionId))?.header;
    return header?.agentPreset === 'asuna-scheduler' ? this.agent(sessionId) : next();
  }

  async open(sessionId) {
    const setup = scope => this.ctx.agentPresets.mount(scope, 'asuna-scheduler').then(() => undefined);
    // DSH 0.2.2 resolves a turn's model before its pre-step hooks run, so an agent without one ends every turn in an
    // error before the scheduler preset can hand the reminders on. It carries the character brain's route and never
    // calls it: the preset rejects every step (scheduler.js).
    const agentOptions = nativeRoute(this.core.routeFor('character'));
    const saved = await this.ctx.sessionPersistence.stat(sessionId);
    const handle = saved
      ? await this.ctx.agents.resume({ resumeSessionId: sessionId, agentOptions, setup })
      : await this.ctx.agents.create({ sessionId, meta: { cwd: this.ctx.asunaFloor.dataRoot,
        agentPreset: 'asuna-scheduler' }, agentOptions, setup });
    this.core.handles.set(sessionId, handle);
    if (!saved) await this.ctx.sessionController.rename({ sessionId, title: this.core.uiTitles?.schedules ?? 'Asuna schedules' });
    return handle.agent;
  }

  /** The scheduler session's title in the language of the names the program gives (ui-language.js). */
  async retitle() {
    const title = this.core.uiTitles?.schedules;
    if (!this.sessionId || !title) return;
    const agent = await this.agent(this.sessionId);
    if (agent.session.snapshotEvents().findLast(event => event.type === 'session/title')?.data?.title !== title)
      await this.ctx.sessionController.rename({ sessionId: this.sessionId, title });
  }

  exclusive(work) {
    const result = this.serial.then(work);
    this.serial = result.catch(() => {});
    return result;
  }

  /** The scheduler session's `asuna/schedule` rows after `after` (a sequence number), in log order; all of them when
   * `after` is not a number. */
  rows(agent, after) {
    const from = Number.isInteger(after) ? after + 1 : 0;
    return agent.session.snapshotEvents(from).filter(e => e.seq >= from && e.type === 'asuna/schedule');
  }

  /** rows() of a scheduler session that is not opened for it: its live log if something holds it, else its stored
   * one. */
  async stored(sessionId, after) {
    const live = this.ctx.agents.get(sessionId);
    if (live) return this.rows(live, after);
    const from = Number.isInteger(after) ? after + 1 : 0;
    const handle = await this.ctx.sessionPersistence.open(sessionId, 'read');
    try { return (await handle.read()).events.filter(e => e.seq >= from && e.type === 'asuna/schedule'); }
    finally { await handle.close(); }
  }

  // The fields that say what a record is and when it runs next. When DSH changes one (it advances the next
  // target after each delivery, or the owner edits the task in DSH's task page), the change is logged as an
  // update, so the worker always reads the record as it is now.
  static fields(record) {
    const { kind, title, prompt, scheduledAt, everySeconds, afterSeconds, at, time, timeZone, weekdays, expression, status } = record;
    return JSON.stringify({ kind, title, prompt, scheduledAt, everySeconds, afterSeconds, at, time, timeZone, weekdays, expression, status });
  }

  /** What the scheduler session's log says so far, read once whole and then only what is new (ADR-122): the records
   * created and their latest form, the dispatches and the deletes, and the firings read from its inbox and not yet
   * logged as dispatches. Kept per session; a session read for the first time in this process is read whole. */
  index(agent) {
    const id = agent.session.id;
    if (!this.known.has(id))
      this.known.set(id, { session: id, next: 0, turns: 0, created: new Set(), latest: new Map(), dispatches: new Set(),
        dispatched: new Set(), deleted: new Set(), firings: [] });
    const known = this.known.get(id);
    for (const event of agent.session.snapshotEvents(known.next)) {
      if (event.seq < known.next) continue;
      known.next = event.seq + 1;
      if (event.type === 'turn/start') known.turns++;
      if (event.type === 'asuna/schedule') {
        const { operation } = event.data;
        if (operation === 'create') { known.created.add(event.data.schedule.id); known.latest.set(event.data.schedule.id, event.data.schedule); }
        if (operation === 'update') known.latest.set(event.data.schedule.id, event.data.schedule);
        if (operation === 'dispatch') { known.dispatches.add(event.data.id + ':' + event.data.message_id); known.dispatched.add(event.data.id); }
        if (operation === 'delete') known.deleted.add(event.data.id);
        continue;
      }
      // Native inbox persistence is the delivery boundary. Read the actual source
      // messages so a crash between delivery and business acknowledgment is safe.
      const messages = event.type === 'agent/inbox/spliced' ? event.data.inserted
        : event.type === 'user/message' ? [event.data] : [];
      for (const message of messages.filter(m => m.source?.kind === 'schedule')) {
        const text = (message.content ?? []).filter(x => x.type === 'text').map(x => x.text).join('\n');
        if (!text.startsWith(FIRING)) continue;
        const fields = Object.fromEntries(text.split('\n').flatMap(line => {
          const at = line.indexOf(': '); return at < 0 ? [] : [[line.slice(0, at), line.slice(at + 2)]];
        }));
        const deliveries = fields.reminders_json ? JSON.parse(fields.reminders_json)
          : fields.schedule_id_json ? [{ schedule_id: JSON.parse(fields.schedule_id_json),
            occurrence_at: fields.occurrence_at }] : [];
        for (const delivery of deliveries) known.firings.push({ delivery, message_id: message.id, seq: event.seq });
      }
    }
    return known;
  }

  /** Bring the log up to the catalog and the inbox: records DSH has that the log lacks or has in another form, firings
   * not yet logged as dispatches, and records that ended or left the catalog. Reads only what is new since the last
   * time (index). */
  async refresh(agent) {
    const catalog = (await this.ctx.schedule.catalog()).filter(row => targets(row, agent.session.id)
      && row.prompt.startsWith('ASUNA_PLAN:'));
    let known = this.index(agent);
    for (const record of catalog) {
      if (!known.created.has(record.id)) agent.session.append('asuna/schedule', { operation: 'create', schedule: record });
    }
    known = this.index(agent);
    for (const record of catalog) {
      const logged = known.latest.get(record.id);
      if (logged && NativeSchedules.fields(logged) !== NativeSchedules.fields(record))
        agent.session.append('asuna/schedule', { operation: 'update', schedule: record });
    }
    known = this.index(agent);
    const firings = known.firings.splice(0);
    for (const firing of firings) {
      const { delivery, message_id, seq } = firing;
      const key = delivery.schedule_id + ':' + message_id;
      if (known.dispatches.has(key)) continue;
      // A firing for a record not logged yet waits for the reading that logs it, as a whole re-reading did.
      if (!known.created.has(delivery.schedule_id)) { known.firings.push(firing); continue; }
      agent.session.append('asuna/schedule', { operation: 'dispatch', id: delivery.schedule_id,
        message_id, source_seq: seq, acceptedAt: delivery.occurrence_at });
      known = this.index(agent);
    }
    for (const record of catalog) {
      if (!ended(record.status) || known.deleted.has(record.id)) continue;
      if (!known.dispatched.has(record.id) || !['after', 'at'].includes(record.kind)) {
        agent.session.append('asuna/schedule', { operation: 'delete', id: record.id });
        known = this.index(agent);
      }
    }
    for (const id of [...known.created]) {
      if (!catalog.some(row => row.id === id) && !known.deleted.has(id)) {
        agent.session.append('asuna/schedule', { operation: 'delete', id });
        known = this.index(agent);
      }
    }
    await this.ctx.sessions.flush(agent.session);
  }

  request({ session_id: sessionId, current, path, payload }) {
    return this.exclusive(async () => {
      // The session the worker names now; a read of one named before (`session_id`) does not change it.
      this.sessionId = current ?? sessionId;
      // One it moved away from (a reminder it delivered while it moved) is read from its stored log: opened again, it
      // would stay in memory, archived, until the next start (ADR-138).
      if (path === '/schedule/events' && current && sessionId !== current) return this.stored(sessionId, payload?.after);
      const agent = await this.agent(sessionId);
      // The worker reads the log whole once, then asks for the rows after the last it has (`after`, ADR-122).
      if (path === '/schedule/events') { await this.refresh(agent); return this.rows(agent, payload?.after); }
      if (path === '/schedule/create') {
        // The worker names each task as she and the owner read it (her plan's words, or her rhythm).
        const { plan_id: planId, title, ...timing } = payload;
        const result = await this.ctx.schedule.create({ title: title || 'Asuna · ' + planId, prompt: 'ASUNA_PLAN:' + planId,
          timing: timingOf(timing), target: { kind: 'session', sessionId } }, sessionId);
        if (result.id) agent.session.append('asuna/schedule', { operation: 'create', schedule: result });
        await this.ctx.sessions.flush(agent.session);
        return result;
      }
      if (path === '/schedule/update') {
        // ADR-009 D-5: change timing in place, logged like create/delete so reconciliation never mistakes it for a
        // delete followed by a create. The edit is checked against the revision just read (`expectedUpdatedAt`).
        const current = await this.ctx.schedule.view({ id: payload.id });
        if (current.code) return { id: payload.id, updated: false, code: current.code };
        const patch = {};
        if (payload.change) patch.timing = payload.change;
        if (payload.title) patch.title = payload.title;
        const result = await this.ctx.schedule.edit({ id: payload.id, action: 'update', patch,
          expectedUpdatedAt: current.updatedAt ?? null }, sessionId);
        if (result.code) return { id: payload.id, updated: false, code: result.code };
        // An edit that leaves the task as it was (the same timing again) answers with the record and is not logged.
        if (NativeSchedules.fields(result) !== NativeSchedules.fields(current)) {
          agent.session.append('asuna/schedule', { operation: 'update', schedule: result });
          await this.ctx.sessions.flush(agent.session);
        }
        return result;
      }
      if (path === '/schedule/delete') {
        const result = await this.ctx.schedule.edit({ id: payload.id, action: 'delete' }, sessionId);
        if (result.deleted) agent.session.append('asuna/schedule', { operation: 'delete', id: payload.id });
        await this.ctx.sessions.flush(agent.session);
        return result;
      }
      throw new Error('Unknown Asuna scheduler operation');
    });
  }

  async delivered(agent) {
    // DSH claims one queued reminder per turn; reminders that arrive during a turn would stay queued for good.
    // The log is what delivers them (refresh reads every inserted reminder), so the ones queued before this
    // reading are removed once it has been read. One arriving later stays and wakes its own turn.
    const queued = agent.inbox.nextTurn.filter(message => message.source?.kind === 'schedule').map(message => message.id);
    // The worker has every dispatch up to `through`: only newer ones go, in one call, so a reminder costs the same
    // however long the log grows. The first reading after a start sends them all once; the worker drops the old.
    const id = agent.session.id;
    const rows = await this.exclusive(async () => { await this.refresh(agent); return this.rows(agent, this.through.get(id)); });
    await this.core.ready();
    const fresh = rows.filter(e => e.data.operation === 'dispatch');
    if (fresh.length) {
      await this.core.worker.call('schedule.deliver', { session: id,
        dispatches: fresh.map(e => ({ seq: e.seq, id: e.data.id })) });
      this.through.set(id, fresh.at(-1).seq);
    }
    for (const queuedId of queued) agent.inbox.remove(queuedId);
    if (queued.length) await this.ctx.sessions.flush(agent.session);
    // Past the line, the session continues in a new one once this turn has ended (it is the one delivering now).
    if (id === this.sessionId && !this.rotating && !this.notRotated && this.index(agent).turns >= this.rotateTurns)
      this.rotating = agent.whenIdle().then(() => this.rotate(agent)).finally(() => { this.rotating = null; });
  }

  /** ADR-122 step 2: the scheduler session has had its firings. The worker names the new one and keeps the dispatch
   * numbers per session; it asks back (moveTo). Never throws: a refusal is said once and not tried again until the
   * next start. */
  async rotate(agent) {
    const from = agent.session.id, turns = this.index(agent).turns;
    try {
      const result = await this.core.worker.call('scheduler.rotate', { session: from });
      if (result?.successor) this.ctx.logger.info('Asuna: the scheduler session ' + from + ' (' + turns
        + ' firings) continues in ' + result.successor);
    } catch (error) {
      this.notRotated = true;
      this.ctx.logger.warn('Asuna: the scheduler session ' + from + ' was not continued in a new one (tried again at'
        + ' the next start): ' + String(error));
    }
  }

  /** ADR-122 step 2, asked by the worker: scheduler session `from` continues in `to`, in DSH's order. Make `to`; move
   * every task that delivers to `from` there with DSH's own edit (a task keeps its id, history and timing); log them
   * in `to`; only then archive `from` (archiving stops every task still delivering to it) and close its agent. A move
   * that fails part way is put back and refused, so no task is left behind; `to` stays, empty, for the next try. */
  moveTo({ from, to }) {
    return this.exclusive(async () => {
      const next = await this.agent(to);
      const moving = (await this.ctx.schedule.catalog()).filter(row => targets(row, from));
      const moved = [];
      const move = (id, sessionId) => this.ctx.schedule.edit({ id, action: 'update',
        patch: { target: { kind: 'session', sessionId } } }, from);
      try {
        for (const row of moving) {
          const result = await move(row.id, to);
          if (result.code) throw new Error('ASUNA_SCHEDULE_NOT_MOVED: ' + row.id + ': ' + result.code);
          moved.push(row.id);
        }
      } catch (error) {
        for (const id of moved) await move(id, from).catch(() => {});
        throw error;
      }
      this.sessionId = to;
      await this.refresh(next);
      const old = this.core.handles.get(from);
      const closing = async () => {
        await old?.agent.whenIdle();
        await this.ctx.workspaceRegistry.archiveSession(from);
        if (old) { this.core.handles.delete(from); this.core.retired.add(old.agent); await old.dispose(); }
        this.known.delete(from); this.through.delete(from);
      };
      closing().catch(error => this.ctx.logger.warn('Asuna: the scheduler session ' + from + ' stays open: '
        + String(error)));
      return { moved: moved.length };
    });
  }
}
