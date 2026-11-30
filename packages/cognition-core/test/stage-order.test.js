// ADR-127 on the installed DSH loop: one copy of a stage's message (S1), a stage current only in the turn that answers
// it (S2), her Web messages carried by the stage that answers them (S3), and a malformed step requested again once
// (R1); and ADR-037 T1: a step offers its stage's tools, and her Web message reaches the worker before any turn takes
// it. Inference is a scripted fixture adapter. The worker double keeps the real worker's order where S3 is tested: one
// episode at a time, so her input is answered only after the result of a stage it sent before.
import test from 'node:test';
import assert from 'node:assert/strict';
import { Context } from '@deepseek-ai/cordis';
import LlmRuntime, { LlmAdapter, createUserMessage } from '@deepseek-ai/dsh-llm';
import SessionStore from '@deepseek-ai/dsh-session';
import SessionProjectionRegistry from '@deepseek-ai/dsh-session-projection';
import AgentRegistry from '@deepseek-ai/dsh-agent';
import AgentLoop from '@deepseek-ai/dsh-agent-loop';
import { start } from './dsh-start.js';
import * as NativeToolRegistry from '@deepseek-ai/dsh-tool-registry-native';
import SystemPrompt from '@deepseek-ai/dsh-system-prompt';
import Tools from '@deepseek-ai/dsh-tools';
import Loader from '@deepseek-ai/cordis-plugin-loader';
import { AgentPresetRegistry } from '@deepseek-ai/dsh-agent-preset-registry';
import { CognitionCore, failureText } from '../src/index.js';

/** Each request takes the next answer: 'ok', a failure code, or a promise the answer waits for first. `specs`: her
 * tools in this conversation, as the worker gives them. */
async function harness(t, answers, onInput, onResult, specs = []) {
  const ctx = new Context();
  new LlmRuntime(ctx); new SessionStore(ctx); new SessionProjectionRegistry(ctx);
  await start(new AgentRegistry(ctx)); await start(new SystemPrompt(ctx, {})); new Tools(ctx);
  await ctx.plugin(AgentLoop, { agents: [], maxParallelToolCalls: 4 });
  await ctx.plugin(NativeToolRegistry);
  new Loader(ctx, { baseUrl: import.meta.url });
  await start(new AgentPresetRegistry(ctx, { default: 'asuna', selectedDefault: { get: () => undefined } }));
  const requests = [], tools = [];
  class Adapter extends LlmAdapter {
    async *stream(options) {
      requests.push(JSON.stringify(options.messages));
      tools.push((options.tools ?? []).map(tool => tool.name));
      let answer = answers.shift() ?? 'ok';
      if (answer instanceof Promise) answer = await answer;
      if (answer === 'ok') {
        yield { type: 'text-delta', index: 0, text: 'answer ' + requests.length };
        yield { type: 'finish', reason: { kind: 'stop' } };
        return;
      }
      yield { type: 'text-delta', index: 0, text: 'cut' };
      yield { type: 'finish', reason: { kind: 'error', failure: { message: 'arguments are not JSON', code: answer } } };
    }
  }
  ctx.llm.registerAdapter(['fixture'], new Adapter());
  const core = new CognitionCore(ctx, { routes: { character: { provider: 'fixture', model: 'one-model' } } });
  core.ready = async () => {};
  ctx.provide('asuna', core);
  const results = [];
  core.worker = { async call(method, args) {
    if (method === 'role_tool_specs') return specs;
    if (method === 'input') await onInput?.(core, args);
    if (method === 'result') {
      results.push(args);
      await core.onEvent({ kind: 'turn_done', session_id: 'role' });
      await onResult?.(core, args);
    }
    return { accepted: true };
  } };
  const handles = [];
  t.after(async () => { for (const handle of handles) await handle.dispose(); await ctx.fiber.dispose(); });
  await ctx.agentPresets.register({ id: 'asuna', plugins: [{ name: new URL('../src/role.js', import.meta.url).href }] });
  const handle = await ctx.agents.create({ sessionId: 'role', agentOptions: { provider: 'fixture', model: 'one-model' },
    setup: async scope => { await ctx.agentPresets.mount(scope, 'asuna'); } });
  handles.push(handle);
  return { core, requests, tools, results, role: handle.agent };
}

const stage = (token, extra = {}) => ({ kind: 'stage', session_id: 'role', token, phase: 'TURN', lane: 'character',
  system: 'persona', text: 'stage text ' + token, binding: { scene_id: 'local-scene' }, ...extra });
const of = (role, type) => role.session.snapshotEvents().filter(event => event.type === type);
const settled = async role => { await role.whenIdle(); await new Promise(resolve => setTimeout(resolve, 20)); await role.whenIdle(); };
const until = async (check, what) => {
  for (let i = 0; i < 500 && !check(); i++) await new Promise(resolve => setTimeout(resolve, 10));
  assert.ok(check(), what);
};
const human = text => createUserMessage({ source: { kind: 'user' }, content: [{ type: 'text', text }] });
/** Two tools of hers, as the worker's role_tool_specs gives them. */
const SPECS = ['speak', 'stay_silent'].map(name => ({ name, description: name + ' fixture',
  parameters: { text: { type: 'string' } } }));
const count = (text, part) => text.split(part).length - 1;
/** The real worker's order: her input waits behind the episode whose stage it sent first; its answer comes after
 * that stage's result. */
const serial = () => {
  let ids = null;
  return {
    onInput: async (core, args, first) => { ids = args.message_ids; if (first) await core.onEvent(first); },
    onResult: async (core, args) => {
      if (args.token !== 'beat' || !ids) return;
      const inputs = ids; ids = null;
      await core.onEvent(stage('web', { inputs }));
    },
    get ids() { return ids; },
  };
};

test('R1: a malformed step is requested again once, and its turn answers once', async t => {
  const h = await harness(t, ['MALFORMED_RESPONSE', 'ok']);
  await h.core.onEvent(stage('s1'));
  await settled(h.role);
  assert.deepEqual(of(h.role, 'asuna/retry').map(event => event.data), [{ turn: 1, step: 1, code: 'MALFORMED_RESPONSE', by: 'retry' }]);
  assert.equal(of(h.role, 'assistant/message').length, 1);
  assert.equal(h.results.length, 1);
  assert.equal(h.results[0].result.content, 'answer 2');
  // The step's input was sent once: the second request is the first one again, not the stage twice.
  assert.equal(h.requests[1].split('stage text s1').length, 2);
});

test('R1: broken again, the turn fails once, its cause led by the code and marked as requested again', async t => {
  const h = await harness(t, ['MALFORMED_RESPONSE', 'MALFORMED_RESPONSE']);
  await h.core.onEvent(stage('s1'));
  await settled(h.role);
  assert.equal(of(h.role, 'asuna/retry').length, 1);
  assert.equal(h.requests.length, 2);
  assert.equal(h.results.length, 1);
  assert.match(h.results[0].error, /^ASUNA_RETRIED_ONCE\nMALFORMED_RESPONSE: /);
});

test('R1: another code keeps DSH\'s own handling', async t => {
  const h = await harness(t, ['TRANSPORT']);
  await h.core.onEvent(stage('s1'));
  await settled(h.role);
  assert.equal(of(h.role, 'asuna/retry').length, 0);
  assert.equal(h.requests.length, 1);
  assert.match(h.results[0].error, /^TRANSPORT: /);
});

test('R1: not when that step holds a tool call, nor when its records cannot be read; another step\'s call does not stop it', () => {
  const core = Object.create(CognitionCore.prototype);
  core.ctx = { logger: { warn() {} } };
  const failure = { code: 'MALFORMED_RESPONSE' };
  const agent = events => ({ session: { appended: [], snapshotEvents: () => events,
    append(type, data) { this.appended.push([type, data]); } } });
  const failed = { kind: undefined };
  const own = agent([{ type: 'tool/call', data: { turn: 3, step: 2 } }]);
  assert.equal(core.retryBroken({ agent: own, turn: 3, step: 2, failure }, failed), failed);
  const other = agent([{ type: 'tool/call', data: { turn: 3, step: 1 } }, { type: 'tool/result', data: { turn: 3, step: 1 } }]);
  assert.deepEqual(core.retryBroken({ agent: other, turn: 3, step: 2, failure }, failed), { kind: 'retry' });
  assert.deepEqual(other.session.appended, [['asuna/retry', { turn: 3, step: 2, code: 'MALFORMED_RESPONSE', by: 'retry' }]]);
  const unreadable = { session: { snapshotEvents() { throw new Error('unreadable'); }, append() { throw new Error('no'); } } };
  assert.equal(core.retryBroken({ agent: unreadable, turn: 3, step: 2, failure }, failed), failed);
  // The fallback took this step already (by: 'fallback'): one extra request per step, the two together.
  const retried = agent([{ type: 'asuna/retry', data: { turn: 3, step: 2, by: 'fallback' } }]);
  assert.equal(core.retryBroken({ agent: retried, turn: 3, step: 2, failure }, failed), failed);
  assert.equal(core.retryBroken({ agent: other, turn: 3, step: 2, failure: { code: 'TIMEOUT' } }, failed), failed);
  // DeepSeek's refusal under its content review comes as its own code, and its step is requested again the same way.
  const refused = agent([]);
  assert.deepEqual(core.retryBroken({ agent: refused, turn: 4, step: 1, failure: { code: 'CONTENT_REFUSED' } }, failed),
    { kind: 'retry' });
  assert.deepEqual(refused.session.appended, [['asuna/retry', { turn: 4, step: 1, code: 'CONTENT_REFUSED', by: 'retry' }]]);
  // A retry DSH already decided stands as it is.
  const dsh = { kind: 'retry', delayMs: 5 };
  assert.equal(core.retryBroken({ agent: agent([]), turn: 3, step: 2, failure }, dsh), dsh);
});

test('S1: a stage sent again while its copy waits in DSH\'s inbox leaves one copy, the removed one recorded', async t => {
  const h = await harness(t, []);
  const copy = createUserMessage({ content: [{ type: 'text', text: 'stage text s1' }],
    source: { kind: 'asuna', form: 'notice', summary: 'asuna:character:TURN', operation: 's1', lane: 'character', phase: 'TURN' } });
  h.role.send(copy, 'next-turn', false);         // kept by DSH across a restart, no turn started for it
  await h.core.onEvent(stage('s1'));
  await settled(h.role);
  assert.deepEqual(of(h.role, 'asuna/stage-copy-replaced').map(event => event.data),
    [{ operation: 's1', where: 'next-turn', chars: 'stage text s1'.length }]);
  assert.equal(h.requests.length, 1);
  assert.equal(h.requests[0].split('stage text s1').length, 2);
  assert.equal(h.results.length, 1);
});

test('S2: a stage arriving while a turn with no stage runs waits, and is answered by its own turn', async t => {
  let release;
  const gate = new Promise(resolve => { release = () => resolve('ok'); });
  const h = await harness(t, [gate, 'ok']);
  // A turn of the program's notice with no stage of its own (a stale copy).
  h.role.followup(createUserMessage({ content: [{ type: 'text', text: 'stale copy' }],
    source: { kind: 'asuna', form: 'notice', summary: 'asuna:character:TURN', operation: 'old', lane: 'character', phase: 'TURN' } }));
  while (h.requests.length === 0) await new Promise(resolve => setTimeout(resolve, 2));
  await h.core.onEvent(stage('s2'));
  assert.equal(h.core.state('role').current, null, 'not current under a turn that never read it');
  assert.deepEqual(of(h.role, 'asuna/stage-waited').map(event => event.data), [{ operation: 's2', behind: 'turn', waiting: 1 }]);
  assert.equal(of(h.role, 'asuna/stage-copy-replaced').length, 0, 'a wait is not a replaced copy');
  release();
  await settled(h.role);
  assert.equal(h.requests.length, 2);
  assert.ok(!h.requests[0].includes('stage text s2'));
  assert.ok(h.requests[1].includes('stage text s2'));
  assert.deepEqual(h.results.map(r => [r.token, r.result?.content]), [['s2', 'answer 2']]);
});

test('T1: her Web message on an idle agent goes to the worker; the turn it woke makes no request, and the first request of the stage that answers it offers that stage\'s tools and carries her message once', async t => {
  const answer = (core, args) => core.onEvent(stage('web', { inputs: args.message_ids, tools: ['speak'] }));
  const h = await harness(t, [], answer, null, SPECS);
  assert.equal(h.role.status, 'idle');
  h.role.followup(human('Human input'));
  await until(() => h.results.length === 1, 'answered');
  await settled(h.role);
  assert.equal(h.requests.length, 1, 'only the stage\'s turn asked the model');
  assert.deepEqual(of(h.role, 'turn/end').map(e => e.data.reason.kind), ['completed', 'completed']);
  assert.deepEqual(h.tools[0], ['speak'], 'the stage\'s tools, not every tool of hers');
  assert.equal(count(h.requests[0], 'Human input'), 1);
  assert.ok(h.requests[0].includes('stage text web'));
  assert.deepEqual(of(h.role, 'asuna/input-returned').map(e => e.data), [{ operation: 'web', messages: 1 }]);
  assert.equal(h.core.state('role').handed.size, 0);
});

test('T1: a stage the worker starts offers its own tools from its first request, and the next stage its own', async t => {
  const h = await harness(t, [], null, null, SPECS);
  await h.core.onEvent(stage('line', { tools: ['stay_silent'] }));
  await settled(h.role);
  await h.core.onEvent(stage('beat', { tools: ['speak', 'stay_silent'] }));
  await settled(h.role);
  assert.equal(h.requests.length, 2);
  assert.deepEqual(h.tools, [['stay_silent'], ['speak', 'stay_silent']]);
});

test('S3: her Web message handed while the worker still owes an earlier stage: that stage runs in its own turn, then her message with its answer', async t => {
  const worker = serial();
  const h = await harness(t, [], (core, args) => worker.onInput(core, args, stage('beat', { inputs: [] })),
    worker.onResult);
  h.role.followup(human('Human input'));
  await until(() => h.results.length === 2, 'both answered');
  await settled(h.role);
  assert.deepEqual(h.results.map(r => r.token), ['beat', 'web']);
  assert.equal(h.requests.length, 2, 'the turn her message woke made no request');
  assert.ok(h.requests[0].includes('stage text beat') && !h.requests[0].includes('Human input'));
  assert.equal(count(h.requests[1], 'Human input'), 1);
  assert.ok(h.requests[1].includes('stage text web'));
  assert.deepEqual(of(h.role, 'asuna/input-returned').map(e => e.data), [{ operation: 'web', messages: 1 }]);
  assert.equal(h.core.state('role').handed.size, 0);
});

test('S3: her Web message during another stage\'s turn goes to the worker at once; the stage waiting behind runs first', async t => {
  let release;
  const gate = new Promise(resolve => { release = () => resolve('ok'); });
  const worker = serial();
  const h = await harness(t, [gate], (core, args) => worker.onInput(core, args), worker.onResult);
  h.role.followup(createUserMessage({ content: [{ type: 'text', text: 'stale copy' }],
    source: { kind: 'asuna', form: 'notice', summary: 'asuna:character:TURN', operation: 'old', lane: 'character', phase: 'TURN' } }));
  while (h.requests.length === 0) await new Promise(resolve => setTimeout(resolve, 2));
  await h.core.onEvent(stage('beat', { inputs: [] }));      // waits behind the running turn
  h.role.followup(human('Human input'));                     // while that turn runs
  assert.equal(h.role.inbox.nextTurn.length, 0, 'not left in DSH\'s inbox for the next turn to claim');
  await until(() => worker.ids, 'handed to the worker while the turn runs');
  release();
  await until(() => h.results.length === 2, 'both answered');
  await settled(h.role);
  assert.deepEqual(h.results.map(r => r.token), ['beat', 'web']);
  assert.ok(h.requests[1].includes('stage text beat') && !h.requests[1].includes('Human input'));
  assert.equal(count(h.requests[2], 'Human input'), 1);
});

test('S3: two Web messages handed while an earlier stage is owed: that stage\'s turn carries neither; the first answer carries both, each once', async t => {
  const inputs = []; let n = 0;
  const h = await harness(t, [], async (core, args) => { inputs.push(args.message_ids); },
    async (core) => { if (inputs.length) await core.onEvent(stage('web' + (++n), { inputs: inputs.shift() })); });
  h.role.followup(human('First words'));
  h.role.followup(human('Second words'));
  await until(() => inputs.length === 2, 'both handed to the worker');
  await h.core.onEvent(stage('beat', { inputs: [] }));       // the worker's earlier work
  await until(() => h.results.length === 3, 'all answered');
  await settled(h.role);
  assert.deepEqual(h.results.map(r => r.token), ['beat', 'web1', 'web2']);
  assert.ok(h.requests[0].includes('stage text beat'));
  assert.ok(!h.requests[0].includes('First words') && !h.requests[0].includes('Second words'), 'the turn of the beat is its own');
  assert.equal(count(h.requests[1], 'First words'), 1);
  assert.equal(count(h.requests[1], 'Second words'), 1);
  // A request holds the conversation so far: each of her messages is in it once, never carried twice.
  assert.equal(count(h.requests[2], 'First words'), 1);
  assert.equal(count(h.requests[2], 'Second words'), 1);
});

test('T1: before her first turn, the turn a Web message wakes sends nothing; the platform lines waiting there wait for her next stage, whose first request carries them', async t => {
  const answer = (core, args) => core.onEvent(stage('web', { inputs: args.message_ids }));
  const h = await harness(t, [], answer);
  // A conversation with no turn yet keeps its received lines in the next-step inbox (navigation.js).
  const line = createUserMessage({ source: { kind: 'user', channel: 'qq', receipt: 'r1' },
    content: [{ type: 'text', text: 'platform line' }] });
  h.role.inbox.append('next-step', line);
  h.role.followup(human('Human input'));
  await until(() => h.results.length === 1, 'answered');
  await settled(h.role);
  assert.equal(h.requests.length, 1, 'no request without a stage');
  assert.deepEqual(of(h.role, 'turn/end').map(e => e.data.reason.kind), ['completed', 'completed']);
  assert.ok(h.requests[0].includes('stage text web'));
  assert.equal(count(h.requests[0], 'platform line'), 1);
  assert.equal(count(h.requests[0], 'Human input'), 1);
});

test('T1: a Web message the worker refuses ends one turn in an error with its code; no later turn carries it, and the next one goes through', async t => {
  let refuse = true;
  const answer = async (core, args) => {
    // The worker's own answer: its Denied code, as worker.js gives a reply error.
    if (refuse) { refuse = false; throw Object.assign(new Error('NATIVE_CONVERSATION_RETIRED'), { reply: true }); }
    await core.onEvent(stage('web', { inputs: args.message_ids }));
  };
  const h = await harness(t, [], answer);
  h.role.followup(human('Refused words'));
  await until(() => of(h.role, 'turn/end').some(e => e.data.reason.kind === 'error'), 'the refusal shown as a turn');
  await settled(h.role);
  const failed = of(h.role, 'turn/end').filter(e => e.data.reason.kind === 'error');
  assert.equal(failed.length, 1);
  assert.match(failed[0].data.reason.error.message, /NATIVE_CONVERSATION_RETIRED/);
  assert.equal(h.requests.length, 0, 'failed before any request');
  assert.equal(h.role.inbox.nextTurn.length + h.role.inbox.nextStep.length, 0, 'out of DSH\'s inbox after its turn');
  assert.equal(h.core.state('role').refused.size, 0);
  h.role.followup(human('Next words'));
  await until(() => h.results.length === 1, 'the next message answered');
  await settled(h.role);
  assert.equal(h.requests.length, 1);
  assert.equal(count(h.requests[0], 'Next words'), 1);
  assert.equal(count(h.requests[0], 'Refused words'), 0, 'the refused message is in no request');
  assert.equal(of(h.role, 'turn/end').filter(e => e.data.reason.kind === 'error').length, 1, 'no later turn fails on it');
});

test('S2: a waiting stage whose episode the worker gave up on is dropped, not run', async t => {
  let release;
  const gate = new Promise(resolve => { release = () => resolve('ok'); });
  const h = await harness(t, [gate]);
  h.role.followup(createUserMessage({ content: [{ type: 'text', text: 'stale copy' }],
    source: { kind: 'asuna', form: 'notice', summary: 'asuna:character:TURN', operation: 'old', lane: 'character', phase: 'TURN' } }));
  while (h.requests.length === 0) await new Promise(resolve => setTimeout(resolve, 2));
  await h.core.onEvent(stage('late'));
  await h.core.onEvent({ kind: 'task_fenced', token: 'late', session_id: 'role', reason: 'STAGE_TIMEOUT' });
  release();
  await settled(h.role);
  assert.equal(h.requests.length, 1);
  assert.equal(h.results.length, 0);
  assert.deepEqual(of(h.role, 'asuna/stage-dropped').map(e => e.data), [{ operation: 'late', reason: 'STAGE_TIMEOUT' }]);
});

test('failureText', () => {
  const session = { snapshotEvents: () => [] };
  assert.equal(failureText(session, Object.assign(new Error('multi\nline'), { code: 'TIMEOUT' })), 'TIMEOUT: Error: multi line');
  assert.equal(failureText(session, new Error('plain')), 'Error: plain');
});
