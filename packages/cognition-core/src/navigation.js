/** Her conversations as DSH sessions: `organizeNativeWorkspaces` creates and titles the workspaces and sessions the
 * worker plans, and `recordChannelInput` writes a received platform line into its conversation without starting a turn. */
import { Session } from '@deepseek-ai/dsh-session-store';
import { readsBack } from './window-seed.js';
import { projectionCacheDomainSpec } from '@deepseek-ai/dsh-session-projection-cache';
import { localWorkspace } from './paths.js';
import { hold, isHeld, mustHold } from './pairing.js';

const needsTitle = (events, title, previous) => {
  const latest = events.findLast(event => event.type === 'session/title')?.data;
  return !latest?.title || latest.title === 'Untitled'
    || previous && latest.title === previous && latest.title !== title;
};
const titleData = title => ({ title, source: { kind: 'user' }, messageSeqs: [] });

/** ADR-122: write to a conversation without loading it. `build(events)` returns what to append ([{ type, data }]);
 * the stored log is read, appended and checkpointed, as a cold write of a channel line is. For a conversation carried
 * away (never opened again: collab.js, children.js). */
export async function appendCold(ctx, id, build) {
  const handle = await ctx.sessionPersistence.open(id, 'write');
  try {
    const { events } = await handle.read();
    const added = (await build(events)).map((event, index) => ({ ...event, seq: events.length + index, time: Date.now() }));
    if (!added.length) return;
    await handle.append(added); events.push(...added);
    await handle.flush(); await checkpointCold(ctx, handle.header, handle.inheritedEventCount, events);
  } finally { await handle.close(); }
}

async function checkpointCold(ctx, header, inheritedEventCount, events) {
  // coldSnapshot owns the fold and write-back. Await its public durability
  // event so the first sidebar listing can already read the checkpoint.
  let dispose, timer;
  try {
    await new Promise((resolve, reject) => {
      dispose = ctx.on('domain/changed', change => {
        if (change.domain === projectionCacheDomainSpec.name && change.key === header.id
            && ctx.sessionProjectionCache.cachedSnapshot(header)?.asOfSeq === events.length - 1) resolve();
      });
      timer = setTimeout(() => reject(new Error('NATIVE_TITLE_CHECKPOINT_TIMEOUT: ' + header.id)), 10000);
      ctx.sessionProjectionCache.coldSnapshot(header, inheritedEventCount, events);
    });
  } finally { clearTimeout(timer); await dispose?.(); }
}

/** Lines kept waiting before her first turn in a conversation: the most a catch-up brings (context.py). */
export const PENDING_LINES = 40;

/** The next-step list DSH's inbox fold reconstructs from a log's durable splices. */
const pendingOf = events => events.reduce((list, { type, data }) => type !== 'agent/inbox/spliced'
  || data.target !== 'next-step' ? list : list.toSpliced(data.start, data.removedCount ?? 0, ...data.inserted), []);

/** The splices that queue one line, dropping the oldest beyond PENDING_LINES (they stay in Mongo). */
const queueing = (pending, message) => {
  const excess = Math.max(pending.length + 1 - PENDING_LINES, 0);
  return [...excess ? [{ target: 'next-step', start: 0, removedCount: excess, inserted: [], outcome: 'canceled' }] : [],
    { target: 'next-step', start: pending.length - excess, inserted: [message] }];
};

/** Settles when a running first turn has written its head, or has stopped without one. */
function headOrIdle(ctx, agent) {
  let dispose;
  const head = new Promise(resolve => { dispose = ctx.on('session/event', (session, event) => {
    if (session === agent.session && event.type === 'system/message') resolve();
  }); });
  return Promise.race([head, agent.whenIdle()]).finally(() => dispose());
}

/** Record a received platform message in her conversation without starting inference. Returns 'held' when the line
 * waits to join (pairing.js): its receipt is acknowledged when it is written, not now.
 *
 * DSH requires a conversation's first visible event to be the system head its agent writes on its first
 * step; a line placed before that makes the log unloadable after the turn. So a line that arrives before
 * her first turn here waits in the conversation's durable inbox (next-step), and that turn's first step
 * claims it right after the head, in arrival order, before the stage notice. Once headed, a line joins the
 * surface as it arrives. The inbox is used only while no turn runs: a line claimed after a turn had begun
 * would add a model step outside the stage it belongs to. */
export async function recordChannelInput(core, receipt) {
  const { ctx } = core, { session_id: id, binding, input } = receipt;
  const channel = core.channelOf(binding.scene_id);
  if (!await ctx.sessionPersistence.stat(id)) await organizeNativeWorkspaces(core, {
    first: false, archive_ids: [], workspaces: { [channel.title]: binding.cwd },
    entries: [{ session_id: id, workspace: channel.title, binding }] });
  await ctx.workspaceRegistry.unarchiveSession(id);
  const message = await channelMessage(core, receipt);
  const headed = events => events.some(event => event.type === 'system/message');
  const contains = events => events.some(event => event.type === 'user/message' && event.data.source.receipt === input.id)
    || pendingOf(events).some(line => line.source.receipt === input.id);
  // A held line is acknowledged when it joins the conversation (pairing.js release), not before.
  if (isHeld(core, id, input.id)) return 'held';
  const agent = ctx.agents.get(id);
  if (agent?.status === 'running' && !headed(agent.session.snapshotEvents())) await headOrIdle(ctx, agent);
  const hot = ctx.sessions.get(id);
  if (hot) {
    const events = hot.snapshotEvents();
    if (contains(events)) { /* already recorded */ }
    // While one of her steps runs the line waits too (pairing.js): a request is built from the surface when the step
    // starts, so a line appended later would sit after a call that never saw it. It waits while a compaction runs
    // here as well, which refuses a summary of a surface that changed under it.
    else if (mustHold(events, agent)) { hold(core, id, message); return 'held'; }
    else if (headed(events)) hot.append('user/message', message, { surfaceOp: 'append' });
    else if (agent) for (const splice of queueing(agent.inbox.nextStep, message))
      agent.inbox.splice('next-step', splice.start, splice.removedCount ?? 0, splice.inserted);
    else for (const splice of queueing(pendingOf(events), message)) hot.append('agent/inbox/spliced', splice);
    await ctx.sessions.flush(hot);
  } else {
    const handle = await ctx.sessionPersistence.open(id, 'write');
    try {
      const { events } = await handle.read();
      if (!contains(events)) {
        const added = (headed(events) ? [{ type: 'user/message', data: message, surfaceOp: 'append' }]
          : queueing(pendingOf(events), message).map(data => ({ type: 'agent/inbox/spliced', data })))
          .map((event, index) => ({ ...event, seq: events.length + index, time: Date.now() }));
        await handle.append(added); events.push(...added);
      }
      await handle.flush(); await checkpointCold(ctx, handle.header, handle.inheritedEventCount, events);
    } finally { await handle.close(); }
  }
  const catalog = await ctx.sessionController.list({}, new AbortController().signal);
  const summary = catalog.items.find(row => row.sessionId === id);
  if (summary) ctx.emit('api-session/added', summary);
}

/** A received platform line as her conversation records it. */
async function channelMessage(core, { binding, input }) {
  const { createUserMessage } = await import('@deepseek-ai/dsh-llm');
  return createUserMessage({ source: { kind: 'user', channel: core.channelOf(binding.scene_id).kind, receipt: input.id,
    sender: input.sender, received_at: input.received_at },
    content: [{ type: 'text', text: input.text }] });
}

/** The line a stage answers is in the conversation, or waiting in this agent's inbox, before that stage's turn
 * begins. On a conversation's first turn the record can miss: a line written to a loaded session that had no
 * agent yet was not in the log the agent then opened, so the turn began without it and the line only arrived
 * with the next stage, after her monologue. Queue it again on the agent itself; its first step claims it right
 * after the head, before the stage notice. Returns whether the line had to be placed. */
export async function lineBeforeTurn(core, agent, receipt) {
  const events = agent.session.snapshotEvents(), id = receipt.input.id;
  if (events.some(event => event.type === 'user/message' && event.data.source?.receipt === id)
    || agent.inbox.nextStep.some(line => line.source?.receipt === id)) return false;
  const message = await channelMessage(core, receipt);
  if (events.some(event => event.type === 'system/message')) agent.session.append('user/message', message, { surfaceOp: 'append' });
  else for (const splice of queueing(agent.inbox.nextStep, message))
    agent.inbox.splice('next-step', splice.start, splice.removedCount ?? 0, splice.inserted);
  await core.ctx.sessions.flush(agent.session);
  return true;
}

/** The title a workspace shows: the character's name, then the viewer's word for it (api.js) or its key, so every
 * page says whose conversations these are (ADR-020 D3). */
export function workspaceTitle(core, key) {
  const name = core.personas?.get(core.config?.persona)?.display_name;
  const word = core.workspaceTitles?.[key] ?? key;
  return name ? name + ' · ' + word : word;
}

/** Title an existing session: in place when it is loaded, otherwise cold, without resuming its Agent or replaying its
 * inbox. A page open during a start can load the session between the check and the cold open (its write handle is then
 * taken): the title then goes to the loaded session instead of failing the start. */
async function titleExisting(ctx, id, binding) {
  for (let attempt = 0; ; attempt++) {
    const session = ctx.sessions.get(id);
    if (session) {
      if (needsTitle(session.snapshotEvents(), binding.native_title, binding.previous_native_title))
        session.append('session/title', titleData(binding.native_title));
      await ctx.sessionProjectionCache.write(session);
      return;
    }
    let handle;
    try { handle = await ctx.sessionPersistence.open(id, 'write'); }
    catch (error) {
      if (error?.name !== 'SessionAlreadyOwnedError' || attempt >= 100) throw error;
      await new Promise(resolve => setTimeout(resolve, 50));
      continue;
    }
    try {
      const { events } = await handle.read();
      if (needsTitle(events, binding.native_title, binding.previous_native_title)) {
        const title = { type: 'session/title', seq: events.length, time: Date.now(),
          data: titleData(binding.native_title) };
        await handle.append([title]);
        events.push(title);
      }
      await handle.flush();
      await checkpointCold(ctx, handle.header, handle.inheritedEventCount, events);
    } finally { await handle.close(); }
    return;
  }
}

/** A conversation's title changed while running (a group made active or resting): retitle it and show it. */
export async function retitleSession(core, { session_id: id, binding }) {
  await titleExisting(core.ctx, id, binding);
  const catalog = await core.ctx.sessionController.list({}, new AbortController().signal);
  const summary = catalog.items.find(row => row.sessionId === id);
  if (summary) core.ctx.emit('api-session/added', summary);
  return { session_id: id };
}

/** Native workspace/session migration. No client layout or alternate chat store. */
export async function organizeNativeWorkspaces(core, plan) {
  const { ctx } = core;
  const workspaces = new Map();
  // Platform workspaces list above the local chat, so a plan for one conversation (a new line's, a carry's) that
  // names only its own workspace still has the local one to order against.
  const named = { ...plan.workspaces, Local: plan.workspaces.Local ?? localWorkspace(ctx.asunaFloor.dataRoot) };
  for (const [title, directory] of Object.entries(named)) {
    // The key stays the identifier; the title shown carries the character's name (workspaceTitle).
    const shown = workspaceTitle(core, title);
    const workspace = await ctx.workspaceRegistry.create(directory, shown);
    await workspace.setTitle(shown);
    workspaces.set(title, workspace);
  }
  core.navigationWorkspaces = new Map([...core.navigationWorkspaces ?? [], ...workspaces]);
  for (const entry of plan.entries) {
    const { session_id: id, binding } = entry;
    const persisted = await ctx.sessionPersistence.stat(id);
    let session = ctx.sessions.get(id);
    if (session || persisted) {
      await titleExisting(ctx, id, binding);
    } else {
      let seed, windowed = false, projections;
      const source = binding.source_session_id;
      if (entry.seed === 'window') {
        // ADR-122: a conversation continued at a size starts from its window as it stands now (window-seed.js,
        // windowAtMaking), never from the old session's history.
        ({ seed, projections } = await core.windowAtMaking(entry.from));
        windowed = true;
      } else if (source && await ctx.sessionPersistence.stat(source)) {
        const handle = await ctx.sessionPersistence.open(source, 'read');
        try {
          const result = await handle.read();
          // Migrate a completed prefix only. Pending tools/messages are never
          // admitted a second time by opening the continued conversation.
          const end = result.events.findLastIndex(event => event.type === 'turn/end');
          if (end >= 0) seed = result.events.slice(0, end + 1);
        } finally { await handle.close(); }
      }
      // The store validates the id, metadata and seed and builds the header; its prepared session stays read-only
      // until the store announces it (DSH 0.2.2), so the conversation is written through a detached copy of it.
      const prepared = ctx.sessions.prepare(id, { meta: { cwd: binding.cwd,
        agentPreset: core.personas.get(core.config.persona).preset,
        ...(seed ? { isSeeded: true, ...(windowed ? {} : { parentSession: source }) } : {}) },
        ...(seed ? { seed, inheritedEventCount: seed.length } : {}) });
      session = Session.create(id, prepared.snapshotEvents(), prepared.header, prepared.inheritedEventCount, projections);
      session.append('session/title', titleData(binding.native_title));
      const handle = await ctx.sessionPersistence.create(session.header,
        { inheritedEventCount: session.inheritedEventCount });
      try {
        await handle.append(session.snapshotEvents()); await handle.flush();
        await checkpointCold(ctx, handle.header, handle.inheritedEventCount, session.snapshotEvents());
      }
      finally { await handle.close(); }
      // A window seed is used only once DSH reads it back: a stored log it would not read never takes her place.
      if (windowed) await readsBack(ctx, id);
    }
    await workspaces.get(entry.workspace).attachSession(id);
    if (!persisted || plan.first) await ctx.workspaceRegistry.unarchiveSession(id);
  }
  for (const id of plan.archive_ids) {
    if (await ctx.sessionPersistence.stat(id)) await ctx.workspaceRegistry.archiveSession(id);
  }
  if (plan.first) {
    const keep = new Set([...workspaces.values()].map(workspace => workspace.id));
    for (const workspace of ctx.workspaceRegistry.list())
      if (!keep.has(workspace.id)) await ctx.workspaceRegistry.delete(workspace.id);
  }
  // Platform workspaces (QQ, …) list above the local chat.
  for (const [title, workspace] of workspaces)
    if (title !== 'Local') await ctx.workspaceRegistry.insertBefore(workspace.id, workspaces.get('Local').id);
}
