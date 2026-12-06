// ADR-009 D-5: native schedule_update in place, logged so reconciliation never sees delete + create.
import test from 'node:test';
import assert from 'node:assert/strict';
import { NativeSchedules } from '../src/schedule.js';

function harness() {
  const events = [];
  // DSH 0.2.2's Schedule: Host-wide tasks with a delivery target; changes go through edit, checked by revision.
  let record = { id: 'n1', target: { kind: 'session', sessionId: 's' }, prompt: 'ASUNA_PLAN:p1', kind: 'daily',
    status: 'active', time: '09:00:00', timeZone: 'UTC', scheduledAt: '2026-01-02T09:00:00Z',
    updatedAt: '2026-01-01T00:00:00.000Z' };
  const agent = { session: { id: 's', append: (type, data) => events.push({ type, data, seq: events.length + 1 }),
    snapshotEvents: () => events } };
  const calls = [];
  const ctx = { sessions: { flush: async () => {} }, schedule: {
    catalog: async () => [record],
    view: async ({ id }) => (id === record.id ? record : { id, code: 'schedule_not_found' }),
    edit: async (request, actor) => { calls.push({ request, actor });
      if (request.expectedUpdatedAt !== undefined && request.expectedUpdatedAt !== record.updatedAt)
        return { id: request.id, code: 'schedule_conflict' };
      if (request.action === 'delete') return { id: request.id, deleted: true };
      const timing = request.patch.timing;
      // DSH stores a daily or weekly timing flat (time, timeZone, weekdays) on the record.
      const clock = timing?.daily ?? timing?.weekly;
      record = { ...record, ...(timing ? { kind: timing.kind } : {}), ...(clock ? { time: clock.time, timeZone: clock.time_zone } : {}),
        ...(request.patch.title ? { title: request.patch.title } : {}), updatedAt: '2026-01-01T00:00:01.000Z' };
      return record; },
  } };
  const schedules = new NativeSchedules({ ctx, config: {} });
  schedules.agent = async () => agent;
  events.push({ type: 'asuna/schedule', seq: 1, data: { operation: 'create', schedule: { ...record } } });
  return { schedules, agent, events, calls };
}

test('T5.8 schedule_update changes timing in place, as her own session, and reconciliation keeps one live record', async () => {
  const h = harness();
  const result = await h.schedules.request({ session_id: 's', path: '/schedule/update',
    payload: { id: 'n1', change: { kind: 'daily', daily: { time: '10:15:00', time_zone: 'UTC' } } } });
  assert.equal(result.id, 'n1');
  assert.deepEqual(h.calls[0].request.patch, { timing: { kind: 'daily', daily: { time: '10:15:00', time_zone: 'UTC' } } });
  assert.equal(h.calls[0].request.expectedUpdatedAt, '2026-01-01T00:00:00.000Z', 'checked against the revision just read');
  assert.equal(h.calls[0].actor, 's', 'made as her scheduler session: DSH sends it no change notice');
  await h.schedules.refresh(h.agent);
  const ops = h.events.filter(e => e.type === 'asuna/schedule').map(e => e.data.operation);
  assert.deepEqual(ops, ['create', 'update']);
  assert.equal(h.events.at(-1).data.schedule.time, '10:15:00');
});

test('ADR-012: a task is named as she reads it, and what DSH changes is logged as an update', async () => {
  const h = harness();
  const created = [];
  h.schedules.ctx.schedule.create = async (request, actor) => { created.push({ request, actor });
    return { id: 'n2', ...request, kind: 'every', everySeconds: request.timing.every_seconds, scheduledAt: '2026-01-02T10:00:00Z' }; };
  await h.schedules.request({ session_id: 's', path: '/schedule/create',
    payload: { plan_id: 'plan-asuna-presence', title: '心跳 · Heartbeat', every_seconds: 3600 } });
  assert.equal(created[0].request.title, '心跳 · Heartbeat');
  assert.equal(created[0].request.prompt, 'ASUNA_PLAN:plan-asuna-presence');
  assert.deepEqual(created[0].request.timing, { kind: 'every', every_seconds: 3600 });
  assert.deepEqual(created[0].request.target, { kind: 'session', sessionId: 's' });
  assert.equal(created[0].actor, 's');
  // A title-only update sends no timing change.
  await h.schedules.request({ session_id: 's', path: '/schedule/update', payload: { id: 'n1', title: 'Named' } });
  assert.deepEqual(h.calls.at(-1).request.patch, { title: 'Named' });
  // DSH moves the next target after a delivery: the next refresh logs the record as it is now, once.
  const before = h.events.length;
  h.schedules.ctx.schedule.catalog = async () => [{ id: 'n1', target: { kind: 'session', sessionId: 's' }, prompt: 'ASUNA_PLAN:p1',
    kind: 'daily', status: 'active', time: '09:00:00', timeZone: 'UTC', scheduledAt: '2026-01-03T09:00:00Z', title: 'Named' }];
  await h.schedules.refresh(h.agent);
  await h.schedules.refresh(h.agent);
  const logged = h.events.slice(before).filter(e => e.data.operation === 'update');
  assert.equal(logged.length, 1);
  assert.equal(logged[0].data.schedule.scheduledAt, '2026-01-03T09:00:00Z');
});

test('an update that changes nothing answers with the record, and is not logged', async () => {
  // Regression: a wording-only change of a daily plan sent the same timing; the worker read the record's fields off
  // a status (KeyError 'scheduledAt'). DSH 0.2.2 answers every edit with the record.
  const h = harness();
  const before = h.events.length;
  const result = await h.schedules.request({ session_id: 's', path: '/schedule/update',
    payload: { id: 'n1', change: { kind: 'daily', daily: { time: '09:00:00', time_zone: 'UTC' } } } });
  assert.equal(result.id, 'n1');
  assert.equal(result.scheduledAt, '2026-01-02T09:00:00Z');
  assert.equal(h.events.length, before, 'a no-op is not logged as an update');
});

test('a change notice from DSH is never read as a firing; a finished one-shot leaves her log', async () => {
  const h = harness();
  const change = { id: 'notice', source: { kind: 'schedule' }, content: [{ type: 'text',
    text: '[SCHEDULE CHANGE]\nchange: updated\nschedule_id_json: "n1"\nschedule_title_json: "x"' }] };
  const firing = { id: 'fire', source: { kind: 'schedule' }, content: [{ type: 'text',
    text: '[SCHEDULE REMINDER]\nschedule_id_json: "n1"\noccurrence_at: 2026-01-02T09:00:00Z' }] };
  for (const message of [change, firing]) h.events.push({ type: 'agent/inbox/spliced', seq: h.events.length + 1,
    data: { target: 'next-turn', start: 0, inserted: [message] } });
  await h.schedules.refresh(h.agent);
  const dispatches = h.events.filter(e => e.data?.operation === 'dispatch');
  assert.deepEqual(dispatches.map(e => e.data.message_id), ['fire']);
  h.schedules.ctx.schedule.catalog = async () => [{ id: 'n1', target: { kind: 'session', sessionId: 's' }, prompt: 'ASUNA_PLAN:p1',
    kind: 'daily', status: 'ended', time: '09:00:00', timeZone: 'UTC', scheduledAt: '2026-01-02T09:00:00Z' }];
  await h.schedules.refresh(h.agent);
  assert.ok(h.events.some(e => e.data?.operation === 'delete' && e.data.id === 'n1'), 'an ended task leaves her log');
});

test('reminders queued in the scheduler session are removed once read; one arriving meanwhile stays', async () => {
  // Regression: DSH claims one queued reminder per turn, so reminders that arrived during a turn stayed in the
  // scheduler session's queue for good (the owner saw "4 queued messages"). Delivery reads the log, not the queue.
  const h = harness();
  const reminder = id => ({ id, source: { kind: 'schedule' }, content: [{ type: 'text',
    text: '[SCHEDULE REMINDER BATCH]\nreminders_json: ' + JSON.stringify([{ schedule_id: 'n1', occurrence_at: id }]) }] });
  let queue = [reminder('old-1'), reminder('old-2')];
  for (const message of queue) h.events.push({ type: 'agent/inbox/spliced', seq: h.events.length + 1,
    data: { target: 'next-turn', start: 0, inserted: [message] } });
  h.agent.inbox = { get nextTurn() { return queue; }, remove: id => { queue = queue.filter(m => m.id !== id); return true; } };
  const delivered = [];
  h.schedules.core = { ready: async () => {}, worker: { call: async (method, args) => {
    delivered.push(...args.dispatches.map(d => d.id));
    if (delivered.length) queue = [...queue, reminder('arrived-meanwhile')];
  } } };
  await h.schedules.delivered(h.agent);
  assert.deepEqual(queue.map(m => m.id), ['arrived-meanwhile']);
  assert.ok(delivered.length >= 2, 'both queued reminders were delivered from the log');
});

test('each reading sends only the dispatches the worker has not had, in one call', async () => {
  // Regression: every reminder re-sent the whole dispatch history one call at a time, and the worker re-read the
  // native log for each; with 2,127 dispatches a reminder reached her ~100 s late, one arriving meanwhile later still.
  const h = harness();
  const reminder = (id, at) => ({ id, source: { kind: 'schedule' }, content: [{ type: 'text',
    text: '[SCHEDULE REMINDER BATCH]\nreminders_json: ' + JSON.stringify([{ schedule_id: 'n1', occurrence_at: at }]) }] });
  const arrive = (id, at) => h.events.push({ type: 'agent/inbox/spliced', seq: h.events.length + 1,
    data: { target: 'next-turn', start: 0, inserted: [reminder(id, at)] } });
  h.agent.inbox = { nextTurn: [], remove: () => true };
  const calls = [];
  h.schedules.core = { ready: async () => {}, worker: { call: async (method, args) => calls.push(args.dispatches) } };
  arrive('m1', '09:00'); arrive('m2', '09:05');
  await h.schedules.delivered(h.agent);
  arrive('m3', '09:10');
  await h.schedules.delivered(h.agent);
  await h.schedules.delivered(h.agent);
  assert.deepEqual(calls.map(batch => batch.length), [2, 1]);
  assert.ok(calls[1][0].seq > calls[0][1].seq);
});

test('the schedule session is read-only: it only delivers her plans and alarms', async () => {
  const { AsunaApi } = await import('../src/api.js');
  const headers = { 'asuna-scheduler-1': { cwd: '/data', agentPreset: 'asuna-scheduler' }, chat: { cwd: '/data' } };
  const sent = [];
  const core = { ready: async () => {},
    ctx: { sessions: { get: id => ({ header: headers[id] }) }, sessionPersistence: { stat: async () => null } },
    worker: { call: async (method, args) => { sent.push(args); return { chat: { key: 'internal' } }; } } };
  const policies = await AsunaApi.prototype.inputPolicies.call({ core }, ['asuna-scheduler-1', 'chat']);
  assert.deepEqual(policies, { 'asuna-scheduler-1': { key: 'schedules' }, chat: { key: 'internal' } });
  assert.deepEqual(sent[0].sessions, [{ id: 'asuna-scheduler-1', cwd: '/data' }, { id: 'chat', cwd: '/data' }]);
});

test('ADR-122: the log is read whole once and then only what is new; the worker gets the rows after the last it has', async () => {
  const h = harness();
  const reads = [];
  const all = h.agent.session.snapshotEvents;
  // DSH's slice: the events from a position on (sequence numbers here start at 1, so the filter keeps it exact).
  h.agent.session.snapshotEvents = (from = 0) => { reads.push(from); return all().filter(e => e.seq >= from); };
  const firing = id => ({ type: 'agent/inbox/spliced', seq: h.events.length + 1, data: { target: 'next-turn', start: 0,
    inserted: [{ id, source: { kind: 'schedule' }, content: [{ type: 'text',
      text: '[SCHEDULE REMINDER]\nschedule_id_json: "n1"\noccurrence_at: 2026-01-02T09:00:00Z' }] }] } });
  h.events.push(firing('m1'));
  const whole = await h.schedules.request({ session_id: 's', path: '/schedule/events', payload: {} });
  const last = whole.at(-1).seq;
  assert.deepEqual(whole.map(e => e.data.operation), ['create', 'dispatch']);
  assert.equal(reads[0], 0, 'read whole once');
  h.events.push(firing('m2'));
  reads.length = 0;
  const after = await h.schedules.request({ session_id: 's', path: '/schedule/events', payload: { after: last } });
  assert.deepEqual(after.map(e => [e.data.operation, e.data.message_id]), [['dispatch', 'm2']]);
  assert.ok(reads.every(from => from > last), 'only what came after: ' + reads);
  const again = await h.schedules.request({ session_id: 's', path: '/schedule/events', payload: {} });
  assert.deepEqual(again.filter(e => e.data.operation === 'dispatch').map(e => e.data.message_id), ['m1', 'm2'],
    'each firing logged once');
});

test('ADR-122 step 2: past its firings the scheduler session moves every task to a new one, then is archived', async () => {
  const order = [];
  const session = id => {
    const events = [];
    return { id, events, append: (type, data) => events.push({ type, data, seq: events.length }),
      snapshotEvents: (from = 0) => events.filter(e => e.seq >= from) };
  };
  const agents = {};
  const make = id => (agents[id] = { session: session(id), inbox: { nextTurn: [], remove: () => true },
    whenIdle: async () => {} });
  const old = make('old');
  let rows = [
    { id: 'n1', target: { kind: 'session', sessionId: 'old' }, prompt: 'ASUNA_PLAN:p1', kind: 'every', status: 'active' },
    { id: 'n2', target: { kind: 'session', sessionId: 'old' }, prompt: 'ASUNA_PLAN:p2', kind: 'daily', status: 'active' },
    { id: 'n3', target: { kind: 'session', sessionId: 'chat' }, prompt: 'someone else', kind: 'at', status: 'active' }];
  const ctx = { sessions: { flush: async () => {} }, logger: { info: () => {}, warn: line => order.push('warn ' + line) },
    schedule: {
      catalog: async () => rows.map(row => ({ ...row })),
      edit: async ({ id, patch }) => {
        order.push('move ' + id);
        rows = rows.map(row => (row.id === id ? { ...row, target: patch.target } : row));
        return rows.find(row => row.id === id);
      } },
    // DSH's archive stops every task still delivering to the session (stopSessionTasks).
    workspaceRegistry: { archiveSession: async id => {
      order.push('archive ' + id);
      rows = rows.filter(row => row.target.sessionId !== id);
    } } };
  const handles = new Map([['old', { agent: old, dispose: async () => order.push('close old') }]]);
  const core = { ctx, handles, retired: new Set(), ready: async () => {}, worker: { call: async (method, args) => {
    if (method !== 'scheduler.rotate') return null;
    // The worker names the new session and asks back (native_worker NativeScheduleLane.rotate).
    await schedules.moveTo({ from: args.session, to: 'new' });
    return { successor: 'new' };
  } } };
  const schedules = new NativeSchedules(core);
  schedules.agent = async id => agents[id] ?? make(id);
  schedules.sessionId = 'old';
  schedules.rotateTurns = 2;
  old.session.append('turn/start', {});
  await schedules.delivered(old);
  assert.equal(schedules.rotating, null, 'below the line it stays');
  old.session.append('turn/start', {});
  await schedules.delivered(old);
  await schedules.rotating;
  for (let i = 0; i < 20 && !order.includes('close old'); i++) await new Promise(resolve => setTimeout(resolve, 5));
  assert.deepEqual(order, ['move n1', 'move n2', 'archive old', 'close old'], 'every task moved before the archive');
  assert.deepEqual(rows.map(row => [row.id, row.target.sessionId]), [['n1', 'new'], ['n2', 'new'], ['n3', 'chat']]);
  assert.equal(schedules.sessionId, 'new');
  assert.deepEqual(agents.new.session.events.filter(e => e.type === 'asuna/schedule').map(e => e.data.schedule.id),
    ['n1', 'n2'], 'the new session logs the tasks it now delivers');
  assert.ok(!handles.has('old') && !schedules.known.has('old'));
});

test('ADR-138: a scheduler session DSH opens for a delivery is the plugin\'s, closed when it moves on and not opened again', async () => {
  const loaded = new Map();                         // DSH's live agents
  const stored = { old: [{ type: 'asuna/schedule', seq: 3, data: { operation: 'dispatch', id: 'n1', message_id: 'm' } }] };
  const agentOf = id => {
    const events = [];
    return { session: { id, events, append: (type, data) => events.push({ type, data, seq: events.length }),
      snapshotEvents: (from = 0) => events.filter(e => e.seq >= from) },
    inbox: { nextTurn: [], remove: () => true }, whenIdle: async () => {} };
  };
  const opened = [];
  const open = id => { opened.push(id); const agent = agentOf(id); loaded.set(id, agent);
    return { agent, dispose: async () => loaded.delete(id) }; };
  let rows = [{ id: 'n1', target: { kind: 'session', sessionId: 'old' }, prompt: 'ASUNA_PLAN:p1', kind: 'every', status: 'active' }];
  const ctx = { sessions: { flush: async () => {} }, logger: { info: () => {}, warn: () => {} },
    agents: { get: id => loaded.get(id), resume: async ({ resumeSessionId }) => open(resumeSessionId),
      create: async ({ sessionId }) => open(sessionId) },
    agentPresets: { mount: async () => {} }, asunaFloor: { dataRoot: '/data' },
    sessionController: { rename: async () => {} },
    sessionPersistence: {
      stat: async id => (id === 'old' ? { header: { agentPreset: 'asuna-scheduler' } } : id === 'chat' ? { header: {} } : undefined),
      open: async id => ({ read: async () => ({ events: stored[id] ?? [] }), close: async () => {} }) },
    schedule: { catalog: async () => rows.map(row => ({ ...row })),
      edit: async ({ id, patch }) => { rows = rows.map(row => (row.id === id ? { ...row, target: patch.target } : row));
        return rows.find(row => row.id === id); } },
    workspaceRegistry: { archiveSession: async () => {} } };
  const core = { ctx, handles: new Map(), retired: new Set(), ready: async () => {}, routeFor: () => null,
    worker: { call: async (method, args) => {
      if (method !== 'scheduler.rotate') return null;
      await schedules.moveTo({ from: args.session, to: 'new' });
      return { successor: 'new' };
    } } };
  const schedules = new NativeSchedules(core);
  const dsh = id => async () => open(id).agent;      // what DSH would do without the plugin
  // Another session's delivery stays DSH's; the scheduler session's, at a start before the worker read it, is ours.
  assert.equal((await schedules.resolve('chat', async () => 'dsh')), 'dsh');
  const old = await schedules.resolve('old', dsh('old'));
  assert.ok(core.handles.has('old'), 'the plugin holds the scheduler session it opened for DSH');
  schedules.sessionId = 'old';
  schedules.rotateTurns = 1;
  old.session.append('turn/start', {});
  await schedules.delivered(old);
  await schedules.rotating;
  for (let i = 0; i < 20 && loaded.has('old'); i++) await new Promise(resolve => setTimeout(resolve, 5));
  assert.ok(!loaded.has('old'), 'closed when it moved on');
  // The worker reads the reminder the old session delivered while it moved: from its stored log.
  const read = await schedules.request({ session_id: 'old', current: 'new', path: '/schedule/events', payload: {} });
  assert.deepEqual(read.map(e => e.seq), [3]);
  assert.ok(!loaded.has('old'), 'the read did not open it again');
  assert.deepEqual(opened, ['old', 'new']);
});
