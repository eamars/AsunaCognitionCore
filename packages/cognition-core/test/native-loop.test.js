// Installed DSH loop and scope services; only inference and business I/O are
// synthetic. Live-model/Web evidence is recorded separately in NATIVE_PLUGIN.md.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Context } from '@deepseek-ai/cordis';
import LlmRuntime, { LlmAdapter, createUserMessage, requestImageHandleText, resolveImageAttachmentAccess }
  from '@deepseek-ai/dsh-llm';
import LocalFileSystem from '@deepseek-ai/dsh-fs-local';
import SessionStore from '@deepseek-ai/dsh-session';
import SessionProjectionRegistry from '@deepseek-ai/dsh-session-projection';
import AgentRegistry from '@deepseek-ai/dsh-agent';
import AgentLoop from '@deepseek-ai/dsh-agent-loop';
import { start } from './dsh-start.js';
import * as NativeToolRegistry from '@deepseek-ai/dsh-tool-registry-native';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import Tools, { defineTool } from '@deepseek-ai/dsh-tools';
import Loader, { Group } from '@deepseek-ai/cordis-plugin-loader';
import { AgentPresetRegistry } from '@deepseek-ai/dsh-agent-preset-registry';
import TokenMeter from '@deepseek-ai/dsh-token-meter';
import Commands from '@deepseek-ai/dsh-commands';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { readFileSync } from 'node:fs';
import YAML from 'yaml';
import { CognitionCore, pictureParts } from '../src/index.js';
import { asunaRender, attachImage } from '../src/tool-output.js';
import { rootsAtTheModel } from '../src/roots.js';
import Persistence from '../src/persistence.js';

async function harness(t, finish = 'stop', composition) {
  const ctx = new Context();
  new LlmRuntime(ctx); new SessionStore(ctx); new SessionProjectionRegistry(ctx);
  await start(new AgentRegistry(ctx)); await start(new SystemPrompt(ctx, {})); new Tools(ctx);
  await ctx.plugin(AgentLoop, { agents: [], maxParallelToolCalls: 4 });
  await ctx.plugin(NativeToolRegistry);   // DSH runs tool calls only through a mounted root registry
  new Loader(ctx, { baseUrl: import.meta.url });
  await start(new AgentPresetRegistry(ctx, { default: 'asuna', selectedDefault: { get: () => undefined } }));
  if (composition) { ctx.loader.builtins.group = Group; await start(new TokenMeter(ctx)); new Commands(ctx); }
  const requests = [];
  let enter;
  const entered = new Promise(resolve => { enter = resolve; });
  const notes = [];
  let note;              // what DSH's DeepSeek adapter writes beside an image, built while the request is read
  class Adapter extends LlmAdapter {
    async *stream(options) {
      requests.push(options);
      enter();
      if (note) { await new Promise(resolve => setTimeout(resolve, 2)); notes.push([options.sessionId, note()]); }
      if (finish === 'wait') await new Promise((_, reject) => {
        options.signal.addEventListener('abort', () => reject(options.signal.reason), { once: true });
      });
      yield { type: 'text-delta', index: 0, text: 'actual native assistant event' };
      yield { type: 'finish', reason: { kind: finish } };
    }
  }
  ctx.llm.registerAdapter(['fixture'], new Adapter());
  const core = new CognitionCore(ctx, { routes: { character: { provider: 'fixture', model: 'one-model' } } });
  core.ready = async () => {};
  ctx.provide('asuna', core);
  const business = [], stages = new Map();
  // The worker ends each character turn with turn_done (coordinator._turn); stages name their session.
  const onEvent = core.onEvent.bind(core);
  core.onEvent = async event => { if (event.kind === 'stage') stages.set(event.token, event.session_id); return onEvent(event); };
  core.worker = { async call(method, args) {
    if (method === 'role_tool_specs') return [];          // her tools for the session: none in these fixtures
    business.push({ method, args });
    // Her Web input's stage, as the worker sends it: its conversation's binding and the message ids it answers.
    if (method === 'input') await core.onEvent({ kind: 'stage', session_id: args.session_id,
      token: 'stage-' + args.session_id, phase: 'TURN', lane: 'character', binding: { scene_id: 'local-scene' },
      inputs: args.message_ids, system: 'Current persona from existing state: ' + args.session_id,
      text: 'Internal context' });
    if (method === 'result') await core.onEvent({ kind: 'turn_done', session_id: stages.get(args.token) ?? args.token.slice(6) });
    return { accepted: true };
  } };
  const handles = [];
  t.after(async () => { for (const handle of handles) await handle.dispose(); await ctx.fiber.dispose(); });
  await ctx.agentPresets.register({ id: 'asuna', plugins: composition ?? [{ name: new URL('../src/role.js', import.meta.url).href }] });
  await ctx.agentPresets.register({ id: 'ordinary', plugins: [] });
  async function create(id, asuna = true) {
    const handle = await ctx.agents.create({ sessionId: id, agentOptions: { provider: 'fixture', model: 'one-model' },
      setup: async scope => { await ctx.agentPresets.mount(scope, asuna ? 'asuna' : 'ordinary'); } });
    handles.push(handle);
    return handle.agent;
  }
  return { ctx, core, requests, business, create, entered, notes, imageNote: fn => { note = fn; } };
}

/** A Web message's whole path: its hand-over to the worker, then the turn of the stage that answers it. */
async function settled(core, agent) {
  for (let i = 0; i < 200; i++) {
    await core.state(agent.session.id).handing;
    await agent.whenIdle();
    await new Promise(resolve => setTimeout(resolve, 2));
    const state = core.state(agent.session.id);
    if (agent.status === 'idle' && !state.current && !state.queue.length) return;
  }
  assert.fail('the conversation did not settle');
}

test('first native request has persona; one real input and no duplicate assistant history', async t => {
  const h = await harness(t);
  const role = await h.create('role');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'Human input' }] }));
  await settled(h.core, role);
  assert.equal(h.requests.length, 1, JSON.stringify(role.session.snapshotEvents().filter(event => event.type === 'turn/end')));
  assert.match(JSON.stringify(h.requests[0].messages), /Current persona from existing state/);
  assert.equal(h.business.filter(x => x.method === 'input').length, 1);
  const events = role.session.snapshotEvents();
  assert.equal(events.filter(x => x.type === 'assistant/message').length, 1);
  assert.equal(events.filter(x => x.type === 'user/message' && x.data.source.kind === 'user').length, 1);
  assert.equal(events.filter(x => x.type === 'user/message' && x.data.source.kind === 'asuna').length, 1);
  const stage = events.find(x => x.type === 'asuna/stage');
  // Turn 1 is the one her message woke: it claimed nothing and made no request; her stage's turn is the next.
  assert.deepEqual(stage.data, { turn: 2, step: 1, operation: 'stage-role', lane: 'character', phase: 'TURN' });
  assert.equal(events.find(x => x.type === 'user/message' && x.data.source.kind === 'asuna').data.source.lane, 'character');
  assert.ok(stage.seq < events.find(x => x.type === 'assistant/message').seq);
  assert.equal(h.business.find(x => x.method === 'result').args.result.content, 'actual native assistant event');
});

test('ordinary native sessions retain their own prompt, tools and input handling', async t => {
  const h = await harness(t);
  h.ctx.tools.register(defineTool({ name: 'ordinary_tool', description: 'ordinary only', parameters: {},
    output: { schema: { type: 'json' }, render: () => [] }, execute: () => ({}) }));
  await h.create('role');
  const ordinary = await h.create('ordinary', false);
  ordinary.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'Ordinary input' }] }));
  await ordinary.whenIdle();
  assert.equal(h.business.length, 0);
  assert.equal(ordinary.session.snapshotEvents().filter(event => event.type === 'asuna/stage').length, 0);
  assert.doesNotMatch(JSON.stringify(h.requests[0].messages), /Current persona|Internal context/);
  assert.ok(h.requests[0].tools.some(x => x.name === 'ordinary_tool'));
});

test('native max-token finish remains incomplete at the business boundary', async t => {
  const h = await harness(t, 'max-tokens');
  const role = await h.create('role');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'Input' }] }));
  await settled(h.core, role);
  assert.equal(h.business.find(x => x.method === 'result').args.result.finish_reason, 'length');
});

test('one standing preset serves two role agents without sharing input or persona state', async t => {
  const h = await harness(t);
  const first = await h.create('role-one');
  const second = await h.create('role-two');
  for (const agent of [first, second]) agent.followup(createUserMessage({ source: { kind: 'user' },
    content: [{ type: 'text', text: 'Input for ' + agent.id }] }));
  await Promise.all([settled(h.core, first), settled(h.core, second)]);
  assert.equal(h.requests.length, 2);
  for (const id of ['role-one', 'role-two']) {
    const request = h.requests.find(x => JSON.stringify(x.messages).includes('Input for ' + id));
    assert.match(JSON.stringify(request.messages), new RegExp('Current persona from existing state: ' + id));
    assert.equal(h.business.filter(x => x.method === 'input' && x.args.session_id === id).length, 1);
    assert.equal(h.business.filter(x => x.method === 'result' && x.args.token === 'stage-' + id).length, 1);
  }
});

test('native cancellation fails the pending business stage instead of reporting success', async t => {
  const h = await harness(t, 'wait');
  const role = await h.create('role');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'Input' }] }));
  await h.entered;
  role.cancel({ kind: 'user' });
  await role.whenIdle();
  const results = h.business.filter(x => x.method === 'result');
  assert.equal(results.length, 1);
  assert.ok(results[0].args.error);
  assert.equal(results[0].args.result, undefined);
  assert.equal(role.session.snapshotEvents().findLast(x => x.type === 'turn/end').data.reason.kind, 'aborted');
});

test('business revision cancels only its exact running native operation', async t => {
  const h = await harness(t, 'wait');
  const role = await h.create('role');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'Input' }] }));
  await h.entered;
  await h.core.onEvent({ kind: 'task_fenced', session_id: role.id, token: 'older-operation', reason: 'task_revised' });
  assert.equal(h.requests[0].signal.aborted, false, 'a delayed old notice cannot abort a newer native run');
  await h.core.onEvent({ kind: 'task_fenced', session_id: role.id, token: 'stage-role', reason: 'task_revised' });
  await role.whenIdle();
  const end = role.session.snapshotEvents().findLast(event => event.type === 'turn/end');
  assert.deepEqual(end.data.reason, { kind: 'aborted', reason: { kind: 'hook', reason: 'task_revised' } });
  assert.ok(h.business.find(row => row.method === 'result').args.error);
  assert.equal(role.session.snapshotEvents().filter(event => event.type === 'asuna/stage-result').length, 0);
});

test('T0.5 role system prompt is exactly the worker render, without harness identity or runtime context', async t => {
  const h = await harness(t);
  h.ctx.systemPrompt.context({ name: 'fixture-runtime-context', order: 1, text: 'RUNTIME_CONTEXT_FIXTURE' });
  const role = await h.create('role');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'Human input' }] }));
  await settled(h.core, role);
  const ordinary = await h.create('ordinary', false);
  ordinary.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'Ordinary input' }] }));
  await ordinary.whenIdle();
  const system = request => request.messages.filter(m => m.role === 'system')
    .map(m => typeof m.content === 'string' ? m.content : m.content.map(x => x.text).join('')).join('\n');
  const [roleRequest, ordinaryRequest] = h.requests;
  assert.equal(system(roleRequest), 'Current persona from existing state: role');
  assert.doesNotMatch(JSON.stringify(roleRequest.messages), /powered by DeepSeek Harness|RUNTIME_CONTEXT_FIXTURE/);
  // Ordinary sessions keep the native identity and runtime context untouched.
  assert.match(system(ordinaryRequest), /You are an AI agent powered by DeepSeek Harness\./);
  assert.match(JSON.stringify(ordinaryRequest.messages), /RUNTIME_CONTEXT_FIXTURE/);
});

test('ADR-011: her other lanes carry neither the harness identity nor the host runtime context', async t => {
  const h = await harness(t);
  h.ctx.systemPrompt.context({ name: 'fixture-runtime-context', order: 1, text: 'RUNTIME_CONTEXT_FIXTURE' });
  await h.ctx.agentPresets.register({ id: 'summary-fixture',
    plugins: [{ name: new URL('../src/summary.js', import.meta.url).href }] });
  const handle = await h.ctx.agents.create({ sessionId: 'summary', agentOptions: { provider: 'fixture', model: 'one-model' },
    setup: async scope => { await h.ctx.agentPresets.mount(scope, 'summary-fixture'); } });
  t.after(() => handle.dispose());
  handle.agent.followup(createUserMessage({ source: { kind: 'asuna', form: 'notice', lane: 'summary', phase: 'summary' },
    content: [{ type: 'text', text: 'Summarize' }] }));
  await handle.agent.whenIdle();
  assert.equal(h.requests.length, 1);
  assert.doesNotMatch(JSON.stringify(h.requests[0].messages), /powered by DeepSeek Harness|RUNTIME_CONTEXT_FIXTURE/);
});

test('T6.4 the action brain question runs as her turn in the idle role session while its tool waits; no lock is kept', async t => {
  const h = await harness(t);
  const role = await h.create('role');
  let toolDone = false;
  let releaseTool;
  const actionTool = new Promise(resolve => { releaseTool = resolve; }).then(() => { toolDone = true; });
  await h.core.onEvent({ kind: 'stage', session_id: 'role', token: 'task-1:consult:0', phase: 'TURN', trigger: 'question',
    lane: 'character', system: 'Current persona from existing state: role', text: 'Question from the action',
    binding: { scene_id: 'local-scene' } });
  await role.whenIdle();
  const consult = h.business.find(x => x.method === 'result' && x.args.token === 'task-1:consult:0');
  assert.equal(consult.args.result.content, 'actual native assistant event');
  assert.equal(toolDone, false, 'the action tool was still waiting when the role answered');
  const state = h.core.states.get('role');
  assert.equal(state.current, null);
  assert.equal(state.waiter, null, 'the worker ended her answering turn (turn_done)');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'Human input' }] }));
  await settled(h.core, role);
  assert.equal(h.business.filter(x => x.method === 'input').length, 1);
  assert.equal(h.business.filter(x => x.method === 'result').length, 2);
  releaseTool();
  await actionTool;
});


// ADR-063 D2: a compaction after her notice was composed takes the copies it relied on; the next request has them.
test('what a compaction took from under her notice is in the next request again', async t => {
  const h = await harness(t);
  const role = await h.create('role');
  const context = { scene: 'home', self_state_from_program: { core: 'SELF-COPY' }, event: { text: 'one' } };
  const stage = (token, episode) => ({ kind: 'stage', session_id: 'role', token, phase: 'TURN', lane: 'character',
    system: 'Current persona from existing state: role', text: 'Internal context', context, episode_id: episode,
    binding: { scene_id: 'local-scene' } });
  await h.core.onEvent(stage('op-1', 'ep-1'));
  await role.whenIdle();
  assert.match(JSON.stringify(h.requests[0].messages), /SELF-COPY/);
  // The next turn's notice relies on the first one's copy; a compaction at that turn's first step summarizes it.
  let compact = true;
  h.ctx.on('agent/pre-step', async ({ agent }, next) => {
    if (compact && agent === role) {
      compact = false;
      const session = role.session, nodes = session.surface.nodes;
      const first = nodes.find(seq => session.eventAt(seq).type !== 'system/message'), last = nodes.at(-1);
      const turn = session.snapshotEvents().findLast(event => event.type === 'turn/start').data.turn;
      session.append('compaction/start', { compactionId: 'c1', turn });
      const summary = session.append('compaction/summary', { compactionId: 'c1', summary: [{ type: 'text', text: 'earlier' }],
        shadowedRange: { start: first, end: last }, shadowedSeqs: nodes.filter(seq => seq >= first),
        shadowedTokenCount: 10, provider: 'fixture', model: 'one-model' });
      session.append('user/message', createUserMessage({ source: { kind: 'compact-checkpoint', compactionId: 'c1' },
        content: [{ type: 'text', text: '<compacted-summary>earlier</compacted-summary>' }] }),
      { surfaceOp: { op: 'replace', startSeq: first, endSeq: last }, sourceEventSeqs: [summary.seq, ...nodes.filter(seq => seq >= first)] });
      session.append('compaction/end', { compactionId: 'c1', turn });
    }
    return next();
  });
  await h.core.onEvent(stage('op-2', 'ep-2'));
  await role.whenIdle();
  const sent = JSON.stringify(h.requests.at(-1).messages);
  assert.match(sent, /unchanged_from_program/, 'the notice relied on the earlier copy');
  assert.match(sent, /SELF-COPY/, 'and the copy is back before the request');
  assert.match(sent, /restored_from_program/);
});

test('a picture that cannot become an attachment says why, in a result the tool host accepts', async () => {
  const value = { ref: 'att-1', image: { media_type: 'image/gif', data: Buffer.from('GIF89a').toString('base64') } };
  const refused = Object.assign(new Error('unsupported'), { code: 'ATTACHMENT_TYPE_UNSUPPORTED' });
  for (const ctx of [{ attachments: { saveImage: async () => { throw refused; } } }, {}]) {
    const result = await attachImage(ctx, value);
    assert.equal('image' in result, false, 'the inline bytes are dropped, not set to undefined');
    assert.deepEqual(JSON.parse(JSON.stringify(result)), result);
    assert.match(result.visual, /^unavailable:(ATTACHMENT_TYPE_UNSUPPORTED|ATTACHMENT_SERVICE_MISSING)$/);
    assert.match(result.note, /重试也一样/);
  }
});

test('pictures of a group turn become image parts under their line\'s head; one that cannot be saved is left out', async () => {
  const saved = [];
  const attachments = { saveImage: async ({ name, mediaType }) => {
    if (name === 'att-bad') throw new Error('unsupported');
    saved.push(name); return { attachmentId: 'a-' + name, mediaType };
  } };
  const data = Buffer.from('png').toString('base64');
  const parts = await pictureParts(attachments, [{ ref: 'att-1', media_type: 'image/png', data },
    { ref: 'att-bad', media_type: 'image/png', data }, { ref: 'att-2' }]);
  assert.deepEqual(parts, [{ type: 'image', attachment: { attachmentId: 'a-att-1', mediaType: 'image/png' } }]);
  assert.deepEqual(saved, ['att-1']);
  // Pictures of one line share its head; a line whose every picture was left out shows no head.
  const image = name => ({ type: 'image', attachment: { attachmentId: 'a-' + name, mediaType: 'image/png' } });
  const headed = await pictureParts(attachments, [{ ref: 'att-bad', media_type: 'image/png', data, head: 'A' },
    { ref: 'att-3', media_type: 'image/png', data, head: 'B' }, { ref: 'att-4', media_type: 'image/png', data, head: 'B' },
    { ref: 'att-5', media_type: 'image/png', data, head: 'C' }]);
  assert.deepEqual(headed, [{ type: 'text', text: 'B' }, image('att-3'), image('att-4'), { type: 'text', text: 'C' }, image('att-5')]);
});

// ADR-137 D2: the program's message carries no person's words or pictures. Through DSH's loop, a platform line's turn.
test('a group turn reads its line, then its pictures in a message of their own, then the notice naming the line', async t => {
  const h = await harness(t);
  const core = h.core;
  const role = await h.create('group-g');
  core.channels.set('qq', { kind: 'qq', title: 'QQ' });
  // The Host services navigation.js reads to write a line into a conversation that exists.
  const host = { sessionPersistence: { stat: async () => true }, workspaceRegistry: { unarchiveSession: async () => {} },
    sessionController: { list: async () => ({ items: [] }) } };
  core.ctx = new Proxy(h.ctx, { get: (target, key) => key in host ? host[key] : target[key] });
  h.ctx.provide('attachments', { saveImage: async ({ name, mediaType }) => ({ attachmentId: 'a-' + name, mediaType }) });
  const data = Buffer.from('png').toString('base64');
  const binding = { scene_id: 'qq:group:1', cwd: '/data' };
  const head = '[某人 #4] 11/26 23:52 〔12〕', earlier = '[某人 #2] 11/26 23:50 〔10〕';
  await core.onEvent({ kind: 'stage', session_id: 'group-g', token: 'turn-1', phase: 'TURN', lane: 'character',
    scene_kind: 'group', system: 'persona', text: 'tail', tail: '你的回合', episode_id: 'ep-1', binding,
    context: { scene: '群', event: { event_id: 'evt-1', text: '看图', line: '〔12〕', trusted_context_events: [] } },
    channel_input: { session_id: 'group-g', binding, input: { id: 'in-ep-1', text: head + '\n  看图', sender: '10001',
      received_at: '2026-11-26T10:52:00Z', state: 'ACCEPTED' } },
    pictures: [{ ref: 'att-1', media_type: 'image/png', data, head }, { ref: 'att-2', media_type: 'image/png', data, head: earlier }] });
  await role.whenIdle();
  const users = role.session.snapshotEvents().filter(event => event.type === 'user/message').map(event => event.data);
  assert.deepEqual(users.map(message => message.source.form ?? message.source.kind), ['user', 'pictures', 'notice'],
    'the line, its pictures, then the notice: the program\'s own words stay last before her turn');
  const [line, pictures, notice] = users;
  assert.equal(line.source.receipt, 'in-ep-1');
  assert.deepEqual(pictures.source, { kind: 'asuna', form: 'pictures', lane: 'character', operation: 'turn-1' },
    'not a line: no user source, no receipt');
  assert.deepEqual(pictures.content.map(part => part.type === 'text' ? part.text : part.attachment.attachmentId),
    [head, 'a-att-1', earlier, 'a-att-2']);
  assert.deepEqual(notice.content.map(part => part.type), ['text'], 'the notice carries no image part');
  const sent = JSON.parse(notice.content[0].text.split('\n')[1]);
  assert.deepEqual(sent.event, { event_id: 'evt-1', line: '〔12〕', trusted_context_events: [] }, 'named, not copied');
  // Both pictures reach the model in the request, in the message before the notice.
  assert.equal(JSON.stringify(h.requests[0].messages).split('a-att-').length - 1, 2);
});

// ADR-137 D2a: a notice that named its line has no copy of the line's words. When a compaction takes the line, the
// restore brings the words back once; a later compaction that leaves that restore in view sends them no more.
test('the restore that brought back the calling line\'s words is the last to send them while it is in view', async t => {
  const h = await harness(t);
  const core = h.core;
  const role = await h.create('group-g');
  core.channels.set('qq', { kind: 'qq', title: 'QQ' });
  const host = { sessionPersistence: { stat: async () => true }, workspaceRegistry: { unarchiveSession: async () => {} },
    sessionController: { list: async () => ({ items: [] }) } };
  core.ctx = new Proxy(h.ctx, { get: (target, key) => key in host ? host[key] : target[key] });
  const binding = { scene_id: 'qq:group:1', cwd: '/data' };
  await core.onEvent({ kind: 'stage', session_id: 'group-g', token: 'turn-1', phase: 'TURN', lane: 'character',
    scene_kind: 'group', system: 'persona', text: 'tail', episode_id: 'ep-1', binding,
    context: { scene: '群', event: { event_id: 'evt-1', text: '看图', line: '〔12〕', trusted_context_events: [] } },
    channel_input: { session_id: 'group-g', binding, input: { id: 'in-ep-1', text: '[某人 #4] 11/26 23:52 〔12〕\n  看图',
      sender: '10001', received_at: '2026-11-26T10:52:00Z', state: 'ACCEPTED' } } });
  await role.whenIdle();
  // A compaction at the next step: of everything, or of everything before the restore still in view.
  const plan = [];
  let n = 0;
  h.ctx.on('agent/pre-step', async ({ agent }, next) => {
    const how = agent === role ? plan.shift() : undefined;
    if (how) {
      const session = role.session, nodes = session.surface.nodes;
      const first = nodes.find(seq => session.eventAt(seq).type !== 'system/message');
      const kept = how === 'all' ? -1 : nodes.findIndex(seq => session.eventAt(seq).data?.source?.phase === 'RESTORE');
      assert.ok(how === 'all' || kept > nodes.indexOf(first), 'the restore is on the surface to be kept');
      const last = how === 'all' ? nodes.at(-1) : nodes[kept - 1];
      const shadowed = nodes.filter(seq => seq >= first && seq <= last);
      const turn = session.snapshotEvents().findLast(event => event.type === 'turn/start').data.turn;
      const id = 'c' + ++n;
      session.append('compaction/start', { compactionId: id, turn });
      const summary = session.append('compaction/summary', { compactionId: id, summary: [{ type: 'text', text: 'earlier' }],
        shadowedRange: { start: first, end: last }, shadowedSeqs: shadowed, shadowedTokenCount: 10, provider: 'fixture',
        model: 'one-model' });
      session.append('user/message', createUserMessage({ source: { kind: 'compact-checkpoint', compactionId: id },
        content: [{ type: 'text', text: '<compacted-summary>earlier</compacted-summary>' }] }),
      { surfaceOp: { op: 'replace', startSeq: first, endSeq: last }, sourceEventSeqs: [summary.seq, ...shadowed] });
      session.append('compaction/end', { compactionId: id, turn });
    }
    return next();
  });
  const restores = () => role.session.snapshotEvents()
    .filter(event => event.type === 'user/message' && event.data.source?.phase === 'RESTORE')
    .map(event => ({ seq: event.seq, sent: JSON.parse(event.data.content[0].text.split('\n')[1]) }));
  plan.push('all');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'one' }] }));
  await settled(h.core, role);
  const [first] = restores();
  assert.equal(first?.sent.event?.text, '看图', 'the line was taken: its words come back with the restore');
  plan.push('kept');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'two' }] }));
  await settled(h.core, role);
  assert.equal(n, 2, 'both compactions ran');
  assert.ok(role.session.surface.nodes.includes(first.seq), 'the first restore is still in view');
  assert.deepEqual(restores().slice(1).filter(restore => 'text' in (restore.sent.event ?? {})), [],
    'no later restore sends the words again');
});

// ADR-098: what the model reads in her lanes holds no local root of this computer; the action brain's requests and
// every stored message stay as they were.
const PATHS = JSON.parse(readFileSync(new URL('../../../tests/fixtures/path_placeholders.json', import.meta.url), 'utf8'));
const WIN = PATHS.hosts.windows;
const BS = '\\';

async function rootsHarness(t, wire, refused) {
  const h = await harness(t);
  h.core.config.persona = 'fixture';
  h.core.personas.set('fixture', { preset: 'asuna' });
  h.core.roots.take(wire, refused);
  rootsAtTheModel(h.core);
  // DSH's working-folder line, a required runtime context as dsh-working-directory registers it.
  h.ctx.systemPrompt.context({ name: 'working-directory:current', order: 1, required: true, interpolate: false,
    text: ({ agent }) => agent ? 'Current working directory: ' + JSON.stringify(agent.session.header.cwd) + '.' : '' });
  const calls = [];
  const call = h.core.worker.call.bind(h.core.worker);
  h.core.worker.call = async (method, args) => {
    calls.push({ method, args });
    if (method === 'roots.tally' || method === 'roots.refused') return { kept: true };
    if (method === 'input') {
      await h.core.onEvent({ kind: 'stage', session_id: args.session_id, token: 'stage-' + args.session_id, phase: 'TURN',
        lane: 'character', binding: { scene_id: 'local-scene' }, inputs: args.message_ids,
        system: 'Persona. 你的源码在 ' + WIN.workspace + BS + 'packages', text: 'Internal context' });
      return { accepted: true };
    }
    return call(method, args);
  };
  const open = async (id, preset, mount) => {
    const handle = await h.ctx.agents.create({ sessionId: id, agentOptions: { provider: 'fixture', model: 'one-model' },
      meta: { cwd: WIN.data + BS + 'work' + BS + 'local-user', agentPreset: preset },
      setup: async scope => { await h.ctx.agentPresets.mount(scope, mount); } });
    t.after(() => handle.dispose());
    return handle.agent;
  };
  return { ...h, calls, open };
}

// Any of the fixture's roots or its account name, in any count of backslashes, any case.
const ROOTS = new RegExp([WIN.workspace, WIN.home, WIN.user].map(text => text.split(BS)
  .map(part => part.replace(/[.^$|?*+()[\]{}]/g, ch => BS + ch)).join('[' + BS + BS + '/]+')).join('|'), 'i');

test('ADR-098: her requests carry zero roots and zero user names; the action brain\'s are unchanged', async t => {
  const h = await rootsHarness(t, PATHS.tables.windows);
  const role = await h.open('role', 'asuna', 'asuna');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text',
    text: '看 ' + WIN.home + BS + 'Desktop' + BS + 'a.txt 和 ' + JSON.stringify(WIN.workspace + BS + 'src')
      + '，whoami 是 ' + WIN.user }] }));
  await settled(h.core, role);
  const action = await h.open('action', 'asuna-action', 'ordinary');
  action.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'do ' + WIN.workspace }] }));
  await action.whenIdle();
  assert.equal(h.requests.length, 2);
  const [hers, actions] = h.requests.map(request => request.messages.flatMap(m => m.content.map(x => x.text ?? '')).join('\n'));
  assert.doesNotMatch(hers, ROOTS, 'no root and no user name in the request of her lane');
  assert.doesNotMatch(hers, /Current working directory/, 'DSH keeps it as a required context; her lane blanks it (ADR-108 A11)');
  assert.ok(hers.includes('你的源码在 ${ASUNA_WORKSPACE}' + BS + 'packages'));
  assert.ok(hers.includes('看 ${ASUNA_HOME}' + BS + 'Desktop' + BS + 'a.txt 和 "${ASUNA_WORKSPACE}' + BS + BS + 'src"'));
  assert.ok(hers.includes('whoami 是 ${ASUNA_USER}'));
  assert.match(actions, ROOTS, "the action brain's request keeps the real paths");
  // Storage stays raw: her conversation's log keeps what was written.
  assert.match(JSON.stringify(role.session.snapshotEvents()), ROOTS);
  h.core.roots.flush();
  const tally = h.calls.find(x => x.method === 'roots.tally').args.sessions;
  assert.deepEqual(tally, [{ session_id: 'role', lane: 'character', requests: 1, rewritten: 1 }]);
  assert.equal(h.core.roots.status().rewritten, 1);
});

// ADR-108 A11, end to end through the preset mount: DSH registers the working folder as a REQUIRED runtime context, which
// the plugin's suppression keeps; the preset's scoped blank shadows it for her lanes and not for the action brain's.
// (The Windows fixtures above need a Windows host; this one opens its sessions in a POSIX folder.)
test('ADR-108 A11: her request carries no working directory; the action brain\'s does', async t => {
  const h = await rootsHarness(t, PATHS.tables.windows);
  const cwd = '/srv/asuna/work/local-user';
  const open = async (id, preset, mount) => {
    const handle = await h.ctx.agents.create({ sessionId: id, agentOptions: { provider: 'fixture', model: 'one-model' },
      meta: { cwd, agentPreset: preset }, setup: async scope => { await h.ctx.agentPresets.mount(scope, mount); } });
    t.after(() => handle.dispose());
    return handle.agent;
  };
  const role = await open('role', 'asuna', 'asuna');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'hello' }] }));
  await settled(h.core, role);
  const action = await open('action', 'asuna-action', 'ordinary');
  action.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'do it' }] }));
  await action.whenIdle();
  assert.equal(h.requests.length, 2);
  const [hers, actions] = h.requests.map(request => request.messages.flatMap(m => m.content.map(x => x.text ?? '')).join('\n'));
  assert.doesNotMatch(hers, /Current working directory/);
  assert.doesNotMatch(hers, /runtime context/i, 'nothing of the host reaches her request');
  assert.ok(actions.includes('Current working directory: "' + cwd + '".'), 'the action brain works in a folder and keeps its line');
});

test('ADR-098: without a table her lane is refused with the coded fault and one audit event; the action lane runs', async t => {
  const h = await rootsHarness(t, null, 'ROOT_TABLE_REFUSED: fixture');
  for (const id of ['role', 'role-two']) {
    const role = await h.open(id, 'asuna', 'asuna');
    role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'hello' }] }));
    await settled(h.core, role);
  }
  assert.equal(h.requests.length, 0, 'nothing of hers reached the model');
  const failed = h.calls.filter(x => x.method === 'result' && x.args.error);
  assert.equal(failed.length, 2);
  assert.ok(failed.every(x => x.args.error.startsWith('Error: ASUNA_ROOT_TABLE_MISSING:')), failed[0]?.args.error);
  assert.equal(h.calls.filter(x => x.method === 'roots.refused').length, 1);
  const action = await h.open('action', 'asuna-action', 'ordinary');
  action.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'do it' }] }));
  await action.whenIdle();
  assert.equal(h.requests.length, 1);
  assert.equal(h.core.roots.status().refused, 'ROOT_TABLE_REFUSED: fixture');
});

test("ADR-098: the image note's path is contracted in her request only (DSH's fs host-path mapping, in her scope)", async t => {
  const h = await rootsHarness(t, PATHS.tables.windows);
  new LocalFileSystem(h.ctx, { cwd: process.cwd(), diffBasisMaxBytes: 1 << 20 });
  const host = WIN.data + BS + 'adr008' + BS + 'home' + BS + 'attachments' + BS + 'ab' + BS + 'abcdef.jpg';
  const ref = { attachmentId: 'sha256:abcdef0123456789', name: 'photo.jpg', width: 64, height: 48, mediaType: 'image/jpeg' };
  // As dsh-llm-deepseek resolves it: the attachment's host path through the fs service of its own scope.
  const adapterScope = h.ctx.extend ? h.ctx.extend() : h.ctx;
  h.imageNote(() => requestImageHandleText(ref, { width: 64, height: 48 }, resolveImageAttachmentAccess(
    { imageHostPath: () => host }, path => adapterScope.get('fs')?.processPathFromHostPath(path), ref)));
  const role = await h.open('role', 'asuna', 'asuna');
  role.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'look' }] }));
  await settled(h.core, role);
  const action = await h.open('action', 'asuna-action', 'ordinary');
  action.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'open it' }] }));
  await action.whenIdle();
  const hers = h.notes.find(([id]) => id === 'role')?.[1], actions = h.notes.find(([id]) => id === 'action')?.[1];
  assert.ok(hers && actions, 'both requests built an image note');
  assert.doesNotMatch(hers, ROOTS, 'no root in the note of her request');
  assert.ok(hers.includes('"${ASUNA_DATA}' + BS + BS + 'adr008'), hers);
  assert.match(actions, ROOTS, "the action brain's note keeps the real path");
  assert.equal(h.ctx.get('fs').processPathFromHostPath(host), host, 'outside a request of hers the mapping is unchanged');
});


test('a reminder reaches the worker through a real scheduler turn, with no model request', async t => {
  // Regression (DSH 0.2.2): the agent loop resolves a turn's model before its pre-step hooks, so a scheduler agent
  // made without one ended every turn in an error and no reminder reached the worker. Unit tests that call
  // `delivered` directly could not see it; this one runs the turn.
  const h = await harness(t);
  const record = { id: 'n1', target: { kind: 'session', sessionId: 'sched' }, prompt: 'ASUNA_PLAN:p1', kind: 'every',
    everySeconds: 300, status: 'active', scheduledAt: '2026-01-02T09:00:00Z' };
  // The Host services the scheduler reads around the loop (its catalog, the store's stat, the floor, the rename).
  const host = { schedule: { catalog: async () => [record] }, sessionPersistence: { stat: async () => false },
    asunaFloor: { dataRoot: '/data' }, sessionController: { rename: async () => {} } };
  h.core.schedules.ctx = new Proxy(h.ctx, { get: (target, key) => key in host ? host[key] : target[key] });
  await h.ctx.agentPresets.register({ id: 'asuna-scheduler',
    plugins: [{ name: new URL('../src/scheduler.js', import.meta.url).href }] });
  const agent = await h.core.schedules.agent('sched');
  t.after(() => h.core.handles.get('sched')?.dispose());
  agent.session.append('asuna/schedule', { operation: 'create', schedule: record });
  agent.followup(createUserMessage({ source: { kind: 'schedule' }, content: [{ type: 'text',
    text: '[SCHEDULE REMINDER BATCH]\nreminders_json: ' + JSON.stringify([{ schedule_id: 'n1', occurrence_at: 'x' }]) }] }));
  await agent.whenIdle();
  const ends = agent.session.snapshotEvents().filter(e => e.type === 'turn/end').map(e => e.data.reason);
  assert.deepEqual(ends, [{ kind: 'blocked' }], JSON.stringify(ends));
  assert.equal(h.requests.length, 0, 'the scheduler never asks a model');
  const deliver = h.business.find(x => x.method === 'schedule.deliver');
  assert.deepEqual(deliver?.args.dispatches.map(d => d.id), ['n1']);
});

/** A model with levels, as a reasoning model's adapter declares them, on provider `thinking`; its requests are recorded
 * with the harness's. */
function thinking(h) {
  class Thinking extends LlmAdapter {
    resolveModel(provider, id) {
      return Promise.resolve({ provider, id, name: id, reasoning: { defaultEffort: 'high',
        efforts: ['low', 'medium', 'high'].map(effort => ({ id: effort, name: effort })) } });
    }
    async *stream(options) {
      h.requests.push(options);
      yield { type: 'text-delta', index: 0, text: 'actual native assistant event' };
      yield { type: 'finish', reason: { kind: 'stop' } };
    }
  }
  h.ctx.llm.registerAdapter(['thinking'], new Thinking());
}

test("a gate question and her group turns run at their stage's own level through DSH's loop", async t => {
  // Regression (DSH 0.2.2): the loop fixes a step's provider, model and level when it prepares the step, and refuses a
  // request that names others; the request hook named the stage's level only after that, so every gate question and
  // a group turn failed with "agent/request proposed reasoning effort ... after step preparation fixed ...".
  const h = await harness(t);
  const core = h.core;
  thinking(h);
  core.config = { ...core.config, persona: 'p', routes: { character: { provider: 'thinking', model: 'one-model',
    reasoningEffort: 'high', attendEffort: 'low', groupEffort: 'medium' } } };
  core.personas.set('p', { preset: 'asuna' });
  core.efforts = { attend: 'low', group: 'medium' };          // stageEfforts, as the Host reads them at start
  // Sessions are stored, so a gate's repair resumes its session; the workspace a conversation is listed in is the
  // Host's.
  const stored = await fs.mkdtemp(path.join(os.tmpdir(), 'asuna-stage-route-'));
  t.after(() => fs.rm(stored, { recursive: true, force: true }));
  await h.ctx.plugin(Persistence, { root: stored });
  await new Promise(resolve => h.ctx.inject(['sessionPersistence'], () => resolve()));
  const host = { workspaceRegistry: { create: async () => ({ attachSession: async () => {} }), unarchiveSession: async () => {} } };
  core.ctx = new Proxy(h.ctx, { get: (target, key) => key in host ? host[key] : target[key] });
  await h.ctx.agentPresets.register({ id: 'asuna-attend',
    plugins: [{ name: new URL('../src/attend.js', import.meta.url).href }] });
  const results = new Map();
  const done = token => new Promise(resolve => results.set(token, resolve));
  const group = { _id: 'group-g', cwd: '/data', scene_id: 'g1' };
  core.worker = { async call(method, args) {
    if (method === 'role_tool_specs') return [];
    if (method === 'stage.valid') return { valid: true };
    if (method === 'session') return group;
    // Local input in the group's conversation: the worker's stage that answers it, with the message ids it answers.
    if (method === 'input') await core.onEvent({ kind: 'stage', session_id: args.session_id, lane: 'character',
      scene_kind: 'group', phase: 'TURN', token: 'turn-input', text: 'typed here', system: 'persona', binding: group,
      inputs: args.message_ids });
    if (method === 'result') {
      results.get(args.token)?.(args);
      if (args.token.startsWith('turn-')) setImmediate(() => core.onEvent({ kind: 'turn_done', session_id: group._id }));
    }
    return { accepted: true };
  } };
  t.after(async () => { await core.children.dispose(); for (const [, handle] of core.handles) await handle.dispose(); });
  const effortOf = id => h.requests.filter(r => r.sessionId === id).map(r => r.reasoningEffort);
  // A gate question: its own hidden session, at the gate's level.
  const ask = async token => {
    const answered = done(token);
    await core.onEvent({ kind: 'stage', session_id: 'asuna-attend-1', lane: 'attend', phase: 'attend', token,
      text: 'join in?', system: 'gate', binding: { _id: 'asuna-attend-1', cwd: '/data', scene_id: 'g1',
        parent_session_id: group._id, lane: 'attend' } });
    const result = await answered;
    assert.equal(result.error, undefined, result.error);
    return effortOf('asuna-attend-1').at(-1);
  };
  assert.equal(await ask('attend-1'), 'low');
  // Its repair resumes the stored session, whose last request was at another level: the gate's own is selected.
  core.efforts = { attend: 'medium', group: 'medium' };
  assert.equal(await ask('attend-1:fix-1'), 'medium');
  assert.deepEqual(effortOf('asuna-attend-1'), ['low', 'medium'], 'one stored session, two questions');
  // A stored session holding the program's own selection loads again (its mark is an event DSH may skip).
  assert.equal(await ask('attend-1:fix-2'), 'medium');
  // Her turns in the group: at the group's level.
  const turn = async token => {
    const answered = done(token);
    await core.onEvent({ kind: 'stage', session_id: group._id, lane: 'character', scene_kind: 'group', phase: 'TURN',
      token, text: 'a line in the group', system: 'persona', binding: group });
    const result = await answered;
    assert.equal(result.error, undefined, result.error);
    await h.ctx.agents.get(group._id).whenIdle();               // the worker said the episode is done: the turn ends
    return effortOf(group._id).at(-1);
  };
  assert.equal(await turn('turn-1'), 'medium');
  // A level changed on the settings card applies to the next turn: the program's own selection is not deliberate.
  core.efforts = { attend: 'low', group: 'low' };
  assert.equal(await turn('turn-2'), 'low');
  // Local input's stage is known before its turn, like any other: its first request is at the stage's own level.
  const agent = h.ctx.agents.get(group._id);
  core.efforts = { attend: 'low', group: 'medium' };
  const typed = done('turn-input');
  agent.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'typed here' }] }));
  assert.equal((await typed).error, undefined, (await typed).error);
  await settled(h.core, agent);
  assert.equal(effortOf(group._id).at(-1), 'medium');
  assert.equal(await turn('turn-4'), 'medium');
  // A model chosen in DSH for this conversation lasts until its next step: the program's route is selected over it
  // (ADR-121), and the session's last selection is the program's.
  agent.model.select({ provider: 'thinking', model: 'one-model', reasoningEffort: 'high' });
  assert.equal(await turn('turn-5'), 'medium');
  const events = agent.session.snapshotEvents();
  const ours = new Set(events.filter(e => e.type === 'asuna/route').map(e => e.data.selection_seq));
  assert.ok(ours.has(events.findLast(e => e.type === 'model/selection').seq), "the last selection is the program's");
  const ends = agent.session.snapshotEvents().filter(e => e.type === 'turn/end').map(e => e.data.reason?.kind);
  // Five stage turns, and the one the typed line woke, which made no request.
  assert.deepEqual(ends, Array(6).fill('completed'));
  assert.equal(effortOf(group._id).length, 5);
});


test("a repair session runs on the publication floor's route through DSH's loop, also on an agent opened on another", async t => {
  // The emergency path (recovery.js): the same regression as the stages', in its own request hook. A recovery session
  // the owner opened on another model or level kept failing before it could repair anything.
  const h = await harness(t);
  thinking(h);
  h.ctx.provide('asunaFloor', { config: { route: { provider: 'thinking', model: 'one-model', reasoningEffort: 'low' } },
    call: async () => ({}) });
  await h.ctx.agentPresets.register({ id: 'asuna-recovery',
    plugins: [{ name: new URL('../src/recovery.js', import.meta.url).href }] });
  const handle = await h.ctx.agents.create({ sessionId: 'repair', agentOptions: { provider: 'thinking',
    model: 'one-model', reasoningEffort: 'high' }, setup: async scope => { await h.ctx.agentPresets.mount(scope, 'asuna-recovery'); } });
  t.after(() => handle.dispose());
  const agent = handle.agent;
  agent.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'repair it' }] }));
  await agent.whenIdle();
  const ends = agent.session.snapshotEvents().filter(e => e.type === 'turn/end').map(e => e.data.reason);
  assert.deepEqual(ends.map(reason => reason.kind), ['completed'], JSON.stringify(ends));
  assert.deepEqual(h.requests.map(r => r.reasoningEffort), ['low'], "the floor's own level");
  const offered = (h.requests[0].tools ?? []).map(tool => tool.name);
  assert.ok(['development_files', 'development_publish'].every(name => offered.includes(name)), String(offered));
  // A model chosen in DSH for the repair stays authoritative.
  agent.model.select({ provider: 'thinking', model: 'one-model', reasoningEffort: 'medium' });
  agent.followup(createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text: 'again' }] }));
  await agent.whenIdle();
  assert.equal(h.requests.at(-1).reasoningEffort, 'medium');
});
