// ADR-122: a conversation whose log has grown past the line continues, at a turn end, in a session seeded with its
// window: the new session gives the model the same messages, and the old one is archived and closed.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { Context } from '@deepseek-ai/cordis';
import { deriveEventMessage } from '@deepseek-ai/dsh-session';
import SessionStore, { foldSurface } from '@deepseek-ai/dsh-session-store';
import PersistedSessionDataService from '@deepseek-ai/dsh-session-data-persisted';
import SessionProjectionRegistry from '@deepseek-ai/dsh-session-projection';
import SessionProjectionCache from '@deepseek-ai/dsh-session-projection-cache';
import TokenMeter from '@deepseek-ai/dsh-token-meter';
import { titleProjectionDefinition } from '@deepseek-ai/dsh-session-title';
import Storage from '@deepseek-ai/dsh-storage';
import * as JsonStorage from '@deepseek-ai/dsh-storage-json';
import * as Domain from '@deepseek-ai/dsh-storage-domain';
import Workspace from '@deepseek-ai/dsh-workspace';
import LlmRuntime, { LlmAdapter, createUserMessage } from '@deepseek-ai/dsh-llm';
import AgentRegistry from '@deepseek-ai/dsh-agent';
import AgentLoop from '@deepseek-ai/dsh-agent-loop';
import { start, systemPromptConfig } from './dsh-start.js';
import * as NativeToolRegistry from '@deepseek-ai/dsh-tool-registry-native';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import Tools from '@deepseek-ai/dsh-tools';
import Loader from '@deepseek-ai/cordis-plugin-loader';
import { AgentPresetRegistry } from '@deepseek-ai/dsh-agent-preset-registry';
import Persistence from '../src/persistence.js';
import { CognitionCore } from '../src/index.js';
import { carrySession } from '../src/carry.js';
import { windowSeed } from '../src/window-seed.js';

const messagesOf = (surface, events) => surface.nodes.map(seq => surface.projectedMessages.get(seq) ?? deriveEventMessage(events[seq]));

test('a conversation past the line continues from its window; the old one is archived and closed', async t => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), 'asuna-rotate-'));
  const ctx = new Context();
  t.after(() => ctx.fiber.dispose());
  t.after(() => fs.rm(root, { recursive: true, force: true }));
  new SessionStore(ctx); new PersistedSessionDataService(ctx); new SessionProjectionRegistry(ctx); new Storage(ctx);
  ctx.sessionProjections.register(titleProjectionDefinition);
  new LlmRuntime(ctx); await start(new AgentRegistry(ctx)); await start(new SystemPrompt(ctx, systemPromptConfig())); new Tools(ctx);
  await ctx.plugin(AgentLoop, { maxParallelToolCalls: 4 });
  await ctx.plugin(NativeToolRegistry);
  new Loader(ctx, { baseUrl: import.meta.url });
  await start(new AgentPresetRegistry(ctx, { default: 'ordinary', selectedDefault: { get: () => undefined } }));
  await ctx.plugin(JsonStorage, { root: path.join(root, 'state') });
  await ctx.plugin(Domain, { backend: 'json' });
  await ctx.plugin(Persistence, { root: path.join(root, 'sessions') });
  await ctx.plugin(SessionProjectionCache, { writeEveryEvents: 100, writeIntervalMs: 1000 });
  await ctx.plugin(TokenMeter);
  await ctx.plugin(Workspace);
  await new Promise(resolve => ctx.inject(['workspaceRegistry', 'sessionProjectionCache'], () => resolve()));
  const local = path.join(root, 'work', 'local-user');
  await fs.mkdir(local, { recursive: true });
  ctx.provide('asunaFloor', { dataRoot: root });
  let n = 0;
  class Adapter extends LlmAdapter {
    async *stream() {
      yield { type: 'text-delta', index: 0, text: 'answer ' + ++n };
      yield { type: 'finish', reason: { kind: 'stop' } };
    }
  }
  ctx.llm.registerAdapter(['fixture'], new Adapter());
  const route = { provider: 'fixture', model: 'single-model' };
  const core = new CognitionCore(ctx, { persona: 'demo', deployment: { chat: { workspace: local } }, routes: { character: route } });
  core.ready = async () => {}; core.personas.set('demo', { preset: 'ordinary' });
  ctx.provide('asuna', core);
  ctx.provide('sessionController', { list: async () => ({ items: [] }) });
  await ctx.agentPresets.register({ id: 'ordinary', plugins: [] });

  const old = await ctx.agents.create({ sessionId: 'old', meta: { cwd: local }, agentOptions: route });
  core.handles.set('old', old);
  await (await ctx.workspaceRegistry.create(local, 'Local')).attachSession('old');
  for (const text of ['first line', 'second line']) {
    old.agent.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text }] }));
    await old.agent.whenIdle();
  }
  await ctx.sessions.flush(old.agent.session);
  const before = windowSeed(ctx, old.agent.session, core.price());
  assert.ok(before.same && before.nodes > 0, 'the window checks out');
  const want = old.agent.session.surface.nodes.map(seq => old.agent.session.surface.deriveEventMessage(old.agent.session.snapshotEvents()[seq]));

  const asked = [];
  // The worker binds the new session and asks the Host to make it (native_worker.carry_session, `why` 'size').
  core.worker = { call: async (method, args) => {
    asked.push([method, args]);
    const binding = { _id: 'next', cwd: local, scene_id: 'local', native_title: 'Local chat' };
    await carrySession(core, { session_id: args.session_id, plan: { first: false, archive_ids: [], workspaces: { Local: local },
      entries: [{ session_id: 'next', workspace: 'Local', binding, seed: 'window', from: args.session_id }] } });
    return { successor: 'next' };
  } };
  core.rotateBytes = Number.MAX_SAFE_INTEGER;
  await core.rotateIfLong(old.agent);
  assert.deepEqual(asked, [], 'below the line nothing happens');

  const said = [], info = ctx.logger.info.bind(ctx.logger);
  ctx.logger.info = (line, ...rest) => { said.push(String(line)); return info(line, ...rest); };
  core.rotateBytes = 1;
  await core.rotateIfLong(old.agent);
  assert.deepEqual(asked.map(([method]) => method), ['session.rotate']);
  const handle = await ctx.sessionPersistence.open('next', 'read');
  const stored = await handle.read().finally(() => handle.close());
  const events = [...stored.events];
  assert.deepEqual(messagesOf(foldSurface(events), events), want, 'the new session gives the model the same messages');
  assert.ok(!events.some(event => event.type === 'asuna/stage'), 'none of the old session\'s history is in it');
  for (let i = 0; i < 50 && ctx.agents.get('old'); i++) await new Promise(resolve => setTimeout(resolve, 20));
  assert.ok(ctx.workspaceRegistry.archivedSessionIds.includes('old'), 'the old session is archived');
  assert.equal(ctx.agents.get('old'), undefined, 'and its agent closed');
  assert.equal(ctx.sessions.get('old'), undefined, 'its log is out of memory');
  assert.ok(!ctx.sessions.list().some(session => session.id === 'old'), 'and out of the live list');
  assert.match(said.find(line => line.startsWith('Asuna heap: ')) ?? '', /^Asuna heap: 0 sessions in memory hold 0 records/,
    'the Host log says what DSH holds after it: nothing, the new session is not opened until its next turn');
  assert.ok(!core.handles.has('old'));

  // A task begun there reports back after the carry: written to the stored log, the conversation never reopened.
  core.worker = { call: async (method, args) => method === 'session'
    ? { _id: args.session_id, successor_id: 'next', cwd: local, scene_id: 'local' } : null };
  await core.collab.add('old', { id: 'report:t1', thread: 't1', task_id: 't1', kind: 'report', at: new Date().toISOString() });
  const after = await ctx.sessionPersistence.open('old', 'read');
  const kept = await after.read().finally(() => after.close());
  assert.ok(kept.events.some(event => event.type === 'asuna/collab' && event.data.id === 'report:t1'), 'the entry is in its log');
  assert.equal(ctx.agents.get('old'), undefined, 'the old conversation is not opened again');
  assert.equal(ctx.sessions.get('old'), undefined);
  assert.ok(ctx.workspaceRegistry.archivedSessionIds.includes('old'), 'and stays archived');
});
