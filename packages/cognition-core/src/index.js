/** The Host plugin's core: `CognitionCore` starts the Python worker and runs the turns it prepares in her native DSH
 * sessions, with her role and action tools served by the worker.
 *
 * `apply` provides it as the `asuna` service that the preset plugins (role.js, action.js, ...) and channel packages
 * use, and adds the `asunaApi` service, web search and fetch, and the /heartbeat command. */
import { createUserMessage } from '@deepseek-ai/dsh-llm';
import { PERSONA_PREFIX_SECTION } from '@deepseek-ai/dsh-system-prompt';
import { defineTool } from '@deepseek-ai/dsh-tools';
import { AgentToolRegistry } from '@deepseek-ai/dsh-tools/pipeline';
import { argsRefusal } from './tool-args.js';
import * as todoTool from '@deepseek-ai/dsh-tool-todo';
import * as skillTool from '@deepseek-ai/dsh-tool-skill';
import * as skillFilesystem from '@deepseek-ai/dsh-skill-filesystem';
import SkillService from '@deepseek-ai/dsh-skill';
import { attachImage, asunaRender } from './tool-output.js';
import { imageRefusalListener } from './image-refusal.js';
import { asunaLogExporter } from './log-sink.js';
import { holdSteeredInput } from './steer.js';
import { composeContext, restoreContext, trimTurn, visibleCarried, withoutVisibleAnswers } from './context-delivery.js';
import { ALWAYS_INTAKE, HANDLES_INTAKE, INTAKE_VERSION, drawsIntake, intakeContext, linesText, prose, renderIntake,
  systemOf } from './intake.js';
import { BusinessWorker } from './worker.js';
import { ensureWorkingCopies } from './working-copy.js';
import { KEPT, cameBack, exitCause, startCause, stopInside, wentDown } from './outage.js';
import { appendLog, asked, cameUp, causeOf, startFailed, tell } from './restart-tell.js';
import { NativeSchedules } from './schedule.js';
import { AsunaApi } from './api.js';
import { readSpill } from './spill.js';
import { normalizePersona, resolvePersona } from './persona.js';
import { normalizeChannel } from './channel.js';
import { lineBeforeTurn, organizeNativeWorkspaces, recordChannelInput, retitleSession } from './navigation.js';
import { release, releaseAtBoundary, repair } from './pairing.js';
import { withoutWorkingDirectory } from './contexts.js';
import { marked } from './marks.js';
import { NativeChildren } from './children.js';
import { applySearch, registerWebSearch } from './search.js';
import { LAN_REFUSED, applyFetch, registerWebFetch, withNetwork } from './fetch.js';
import { renderSvg } from './svg.js';
import { carrySession, lastSummary, overflowed } from './carry.js';
import { TurnEnds, summaryAsNextRequest } from './compaction.js';
import { Roots, rootsAtTheModel } from './roots.js';
import { languageWords, savedLanguage } from './ui-language.js';
import { Collab } from './collab.js';
import { failedOnly, failureClass, restFor, resting } from './tiers.js';
import { redactSecrets } from '@deepseek-ai/dsh-settings';
import { assertSecretReferences, deliberate, nativeRoute, sameSelection, secretReferences, selectFor } from './settings.js';
import { credentialKey, credentialRef } from '@deepseek-ai/dsh-credentials';
import { ensurePythonEnvironment } from './python-env.js';
import z from '@deepseek-ai/schemastery';
import path from 'node:path';
import { watchGcPauses, watchHeld } from './gc-pauses.js';
import { readsBack, windowSeed } from './window-seed.js';
import { fileURLToPath } from 'node:url';

/** Room an errand's notice and turn take on top of the conversation it copies (ADR-066), in DSH's token measure. */
export const ERRAND_ROOM = 16384;

/** The failures a step is requested again for (ADR-127 R1), by DSH's failure codes: a model answer that could not be
 * read, and one the provider's content review withheld (DeepSeek's refusal). */
const BROKEN = new Set(['MALFORMED_RESPONSE', 'CONTENT_REFUSED']);

/** While her Web input is admitted (`inputs`, its message ids), a stage that answers no Web input of hers (a beat, a
 * channel line, a task's result: `inputs` empty) is another's and waits; one that answers a Web input is the answer,
 * whichever of her messages its turn began from, so her turn never waits for an answer that already came. */
export function another(event, inputs) {
  return Boolean(inputs) && Array.isArray(event.inputs) && event.inputs.length === 0;
}

/** A failed turn as the worker records it: one line led by its code, so the program names it by its code and never by
 * what the error text carries; a broken step requested again once and broken again is marked (faults.RETRIED_MARK). */
export function failureText(session, error) {
  const text = String(error).replace(/\s+/g, ' ');
  const code = typeof error?.code === 'string' && /^[A-Z][A-Z0-9_]+$/.test(error.code) ? error.code : null;
  // Already led by it (after the error's own name, `Error: CODE: …`): as it is.
  const line = code && !text.replace(/^\w+: /, '').startsWith(code) ? code + ': ' + text : text;
  if (!BROKEN.has(code)) return line;
  try {
    const events = session.snapshotEvents();
    const attempt = events.findLast(event => event.type === 'assistant/attempt');
    const retried = attempt && events.some(event => event.type === 'asuna/retry'
      && event.data?.turn === attempt.data?.turn && event.data?.step === attempt.data?.step);
    return retried ? 'ASUNA_RETRIED_ONCE\n' + line : line;
  } catch { return line; }
}

/** The end of a session's last completed turn, with the standalone events after it (DSH's own default fork cut), or
 * undefined when no turn has completed. */
export function completedPrefix(events) {
  const end = events.findLast(event => event.type === 'turn/end');
  if (end === undefined) return undefined;
  let boundary = end.seq;
  for (const next of events.slice(boundary + 1)) {
    if (next.type === 'turn/start' || next.type === 'user/message' && next.surfaceOp === 'append'
      || next.type === 'agent/inbox/spliced') break;
    boundary = next.seq;
  }
  return boundary;
}

export const name = 'asuna-cognition-core';
export const inject = ['agents', 'agentPresets', 'sessionData', 'sessionPersistence', 'sessions',
  'sessionController', 'sessionProjections', 'sessionProjectionCache', 'workspaceController', 'workspaceRegistry', 'storageDomain', 'tools', 'asunaFloor', 'llm', 'subagents'];

// attendEffort and groupEffort (character route only): the effort of her relevance gate and of her group turns, one of
// the levels the model offers; empty is the route's own effort. summaryEffort (action route only): the effort of her
// background dialogue summaries, each a one-request session of its own, so no conversation's cache depends on its level
// (ADR-076 §11.4); empty is the route's own.
// idleMinutes (action routes only): after this long unused, a task's continuation starts a fresh action context
// (ADR-053); empty is 30. A cost setting: it follows how long the route's provider keeps a cached prefix. On actionHigh
// (ADR-075) it is also how long 高 rests after its line failed: by then its cache is gone anyway.
const Route = z.object({ provider: z.string(), model: z.string(), reasoningEffort: z.string(), maxTokens: z.number(),
  attendEffort: z.string(), groupEffort: z.string(), summaryEffort: z.string(), idleMinutes: z.number() });
export const Config = z.object({ python: z.string().volatile(), persona: z.string().volatile(),
  // D-6: mount DSH Schedule when the Host has none (default). By DSH design its schedule_* tools are
  // visible to every root agent; Asuna's role and action presets already restrict their own tools.
  mountSchedule: z.boolean().default(true),
  // ADR-095 §5.3.1: voices become text, and videos contact sheets, each in a child process of its own that stays
  // loaded while on; off, nothing is loaded and her lines say it is off.
  voiceToText: z.boolean().default(true),
  videoDecoding: z.boolean().default(true),
  deployment: z.transform(z.dict(z.any()), value => assertSecretReferences(value)).volatile(),
  channelAdmission: z.union(['explicit', 'automatic']).default('explicit').volatile(),
  routes: z.object({ character: Route.required(false), action: Route.required(false), appraiser: Route.required(false),
    actionHigh: Route.required(false) })
    .volatile() });

// A reasoning level that turns the model's thinking off (ADR-099: no thoughts to take in thinking mode).
const NO_THINKING = /^(off|none|disabled|)$/i;
// Responsibility routes are configured independently; a lane name never implies a model.
// The relevance gate (attend) is her own judgment, so it uses the character route; so does the safety classifier
// (classify, ADR-135 D9): her own chat model asked one fixed question.
const routeOf = lane => ['character', 'attend', 'classify'].includes(lane) ? 'character' : lane === 'appraiser' ? 'appraiser' : 'action';
// Her credentials' records in DSH's credential store: <scope>/<name> (credentialRecords).
const CREDENTIAL_SCOPE = 'asuna-cognition-core';
// How long a failed start waits before the next try: the first few soon, then every five minutes, never giving up.
export const START_RETRY_SECONDS = [5, 15, 45, 135, 300];
// How long a span the worker could not record waits before it is handed over again (ADR-101).
export const HANDOVER_SECONDS = 300;
const HANDOVER_KEYS = 64;               // hand-over failures remembered as said (handOver)
// The program's plain sentence for a call that is not allowed in an outside conversation or task (ADR-135 D8; the
// worker's guard.NOT_DONE). It reaches the model as the tool result itself: an error-shaped result returned from the
// tools/execute waterfall keeps its content, where a thrown body would be prefixed by DSH.
const NOT_DONE = '这一步没有做：这一拍不要换个说法再做这件事。';
const notDone = text => ({ isError: true, error: { message: text }, content: [{ type: 'text', text }] });
// A tool's own refusal comes back from the worker written for the brain that called it. A lost connection
// (the worker exited or is restarting) is not, and its text names this machine's files: say what it means instead.
const WORKER_DOWN = 'ASUNA_WORKER_UNAVAILABLE: 处理工具的后台进程这会儿断开了（它会自己重启），这次调用没有完成——不是参数的问题；'
  + '这一次再试也一样：这一步没有做成。';
async function toolReply(call) {
  try { return await call(); } catch (error) { throw error?.reply ? error : new Error(WORKER_DOWN); }
}
// DSH's system-prompt sections for a developer using DSH itself (section name, order key): dsh-app-boot,
// dsh-client-ui-deliverables, dsh-web-app.
export const DSH_DEVELOPER_SECTIONS = [['harness:source', 'HARNESS_SOURCE'],
  ['ui:deliverable-file-references', 'DELIVERABLE_FILE_REFERENCES'], ['app:web-surface', 'WEB_SURFACE']];
/** ADR-122: a conversation whose log on disk reaches this continues in a session seeded with its window (about 100 MB
 * raw at her compression, 2.5-2.6). */
export const ROTATE_BYTES = 40 * 1024 * 1024;
const PRESETS = { executor: 'asuna-action', summary: 'asuna-summary', appraiser: 'asuna-appraiser', attend: 'asuna-attend',
  classify: 'asuna-classify' };
/** The recovery preset's id (cordis.patch.yml); its sessions route by the publication floor's own route. */
const RECOVERY_PRESET = 'asuna-recovery';
const textOf = message => (message?.content ?? []).filter(x => x.type === 'text').map(x => x.text).join('\n');

/** What one stage of her turn said and saw, from her session's log (coordinator: her speech, and the lines it
 * answers for). `said`: every text she wrote in the stage, in order — beside a tool call too, since her
 * conversation shows each as hers. `seen_inputs`: platform lines in her view for the first time — after the
 * last request of any earlier stage, before this stage's last request; DSH builds a request before the
 * `asuna/stage` mark it gets, so a line written after that mark waits for the next stage to be seen. */
/** Pictures attached to the owner's local messages (DSH keeps them in her conversation, so she sees them),
 * read back for the program's own record: history, her action brain's read_image, an image she may send on.
 * At most 8; one that cannot be read is reported, never skipped. */
export async function imagesOf(attachments, messages, signal) {
  const refs = messages.flatMap(message => (message?.content ?? [])
    .filter(block => block.type === 'image' && block.attachment).map(block => block.attachment)).slice(0, 8);
  const images = [];
  for (const ref of refs) {
    try {
      const { data } = await attachments.readImage(ref, signal);
      images.push({ data: Buffer.from(data).toString('base64'), media_type: ref.mediaType, name: ref.name ?? null,
        width: ref.width, height: ref.height, attachment_id: ref.attachmentId });
    } catch (error) {
      images.push({ name: ref.name ?? null, error: String(error?.code ?? error?.message ?? error).slice(0, 120) });
    }
  }
  return images;
}

/** The pictures that come with a turn, saved as DSH attachments, each under the head of the line it came from (its
 * `head`, the first line her conversation shows for that line), pictures of one line under one head: one that cannot
 * be saved is left out (her context says read_image reaches any picture that did not appear). */
export async function pictureParts(attachments, pictures, saved = []) {
  const parts = [];
  let head;
  for (const picture of pictures.slice(0, 4)) {
    if (typeof picture?.data !== 'string' || typeof picture.media_type !== 'string') continue;
    let attachment;
    try {
      attachment = await attachments.saveImage({ data: new Uint8Array(Buffer.from(picture.data, 'base64')),
        mediaType: picture.media_type, name: typeof picture.ref === 'string' ? picture.ref : undefined });
    } catch { continue; /* left out: read_image still reaches it */ }
    if (typeof picture.head === 'string' && picture.head && picture.head !== head) parts.push({ type: 'text', text: picture.head });
    head = picture.head;
    parts.push({ type: 'image', attachment });
    if (typeof picture.ref === 'string') saved.push(picture.ref);
  }
  return parts;
}

/** A group turn's pictures as a message of their own, which goes after the lines and before her notice (ADR-137 D2).
 * It is not a line (no `user` source, no receipt) and carries no mark: it is in the form of the lines it shows. Null
 * when no picture could be saved. */
export async function picturesMessage(attachments, stage) {
  const refs = [];
  const parts = attachments && stage.pictures?.length ? await pictureParts(attachments, stage.pictures, refs) : [];
  if (!parts.some(part => part.type === 'image')) return null;
  // Under the intake it records the pictures it shows, as the lines' message records its rows (ADR-137 D1, B3).
  return createUserMessage({ content: parts,
    source: { kind: 'asuna', form: 'pictures', lane: stage.lane, operation: stage.token,
      ...(drawsIntake(stage) && refs.length ? { carried: { pictures: refs } } : {}) } });
}

/** The rows a notice drawn in the intake no longer carries, as a message of their own before it: each under its line's
 * head, in the form of the lines around it, with what it shows recorded in its own `source.carried` (ADR-137 D1, B3).
 * It is not a line (no `user` source, no receipt) and carries no mark. Null when there is no row. */
export function linesMessage(rows, stage) {
  if (!rows.length) return null;
  const ids = rows.map(row => row._id).filter(id => typeof id === 'string' && id);
  return createUserMessage({ content: [{ type: 'text', text: linesText(rows) }],
    source: { kind: 'asuna', form: 'lines', lane: stage.lane, operation: stage.token,
      carried: { rows: ids, version: INTAKE_VERSION } } });
}

/** How composition runs for a stage: the intake's always-sent blocks, its handles and its version, or today's. */
const composing = stage => drawsIntake(stage) ? { version: INTAKE_VERSION, always: ALWAYS_INTAKE, handles: HANDLES_INTAKE } : {};
/** A key the intake's table lacks, said once in this process (the notice still goes, under the code name). */
const UNKNOWN_SAID = new Set();

/** The input row of the platform line a stage answers (the receipt navigation.js wrote it with), when one called her. */
const calledBy = stage => stage.channel_input?.input?.id;

export function stageView(events, token, turn) {
  const marks = events.filter(event => event.type === 'asuna/stage' && event.data.operation === token);
  const first = marks[0]?.seq ?? Infinity, lastRequest = marks.at(-1)?.seq ?? -1;
  const before = events.findLast(event => event.type === 'asuna/stage' && event.seq < first)?.seq ?? -1;
  const said = events.filter(event => event.type === 'assistant/message' && event.data.turn === turn
    && event.seq > first && !event.data.interrupted).map(event => textOf(event.data.message)).filter(text => text.trim());
  const seen = events.filter(event => event.type === 'user/message' && event.seq > before && event.seq < lastRequest
    && event.data.source?.kind === 'user' && event.data.source.channel && event.data.source.receipt)
    .map(event => event.data.source.receipt);
  return { said, seen_inputs: [...new Set(seen)] };
}

/** ADR-099: the model's own thinking in one response: its reasoning blocks that are neither redacted nor empty, joined,
 * and whether any was redacted. */
export function thinkingOf(message) {
  const replay = message?.source?.replayState?.blocks ?? [];
  const kept = [];
  let redacted = false;
  (message?.content ?? []).forEach((block, i) => {
    if (block.type !== 'reasoning') return;
    if (replay[i]?.redacted) redacted = true;
    else if ((block.text ?? '').trim()) kept.push(block.text.trim());
  });
  return { text: kept.join('\n\n'), redacted };
}

/** ADR-099: with her first call of a stage that offers no think (and is not a repair), the thinking of the response that
 * made it; undefined otherwise. Her thought is recorded from it before the call runs. */
export function firstThinking(session, state, operation, callId) {
  if (!operation || /:fix-\d+$/.test(operation) || (state.current?.tools ?? []).includes('think')
      || state.thinkingSent === operation) return undefined;
  state.thinkingSent = operation;
  const holder = session.snapshotEvents().findLast(event => event.type === 'assistant/message'
    && event.data.message.content.some(block => block.type === 'tool-call' && block.id === callId));
  return thinkingOf(holder?.data.message);
}

export class CognitionCore {
  constructor(ctx, config) {
    this.ctx = ctx;
    this.savedConfig = () => Object.fromEntries(Object.entries(config).map(([key, value]) => [key,
      value && typeof value.get === 'function' ? value.get() : value]));
    this.config = this.savedConfig();
    this.personas = new Map();
    this.channels = new Map();
    this.channelWaiters = [];
    this.states = new Map();
    this.handles = new Map();
    // Platform lines that arrived while a tool call of hers waited for its result (pairing.js).
    this.held = new Map();
    // Her conversations' compactions at the end of a turn, which her next turn there stops (ADR-094).
    this.turnEnds = new TurnEnds(ctx);
    // Conversations open when settings were last applied: each is reopened at its next idle moment (ensureAgent).
    this.reopen = new Set();
    // Agents closed to reopen their conversation: their last events must not touch the conversation's stage state,
    // which the reopened agent's turn already carries.
    this.retired = new WeakSet();
    // Each role Agent's tools (attachRole): the registry its steps read, once its definitions are registered.
    this.roleTools = new WeakMap();
    // ADR-122: the checked window of a conversation being continued in a new session, until navigation has made it.
    this.rotateBytes = ROTATE_BYTES;
    this.notRotated = new Set();        // conversations that could not be continued this start: tried and said once
    this.channelWrites = new Map();
    // One opener per conversation at a time: a line written into an unloaded conversation opens its file for writing,
    // and DSH refuses to load the same conversation while that handle is open (SessionAlreadyOwnedError), so each
    // waits for the writes and loads of it that began before it (`ensureAgent`, `onEvent`).
    this.opening = new Map();
    this.schedules = new NativeSchedules(this);
    this.children = new NativeChildren(this);
    this.collab = new Collab(this);
    // The worker's root table and the counts of her rewritten requests (roots.js, ADR-098).
    this.roots = new Roots(this);
    // The resources the access table sets wider than their default, as this start's worker read it (resource: level).
    this.accessWider = {};
    this.lifecycle = { state: 'unconfigured', error: null, restarts: 0 };
    this.startFailures = 0;             // starts failed in a row (startAgain)
    this.workerExited = false;          // this Host's worker exited since its last start (workerFailed)
    this.warnLine = text => this.ctx.logger.warn(text);
  }

  registerPersona(persona) {
    if (this.personas.has(persona?.id)) throw new Error('Duplicate Asuna persona: ' + persona.id);
    let normalized;
    try { normalized = normalizePersona(persona); }
    catch (error) {
      // A malformed persona package never registers; Core stays inert and says why.
      if (persona?.id === this.config.persona) { this.lifecycle.state = 'inert'; this.lifecycle.error = String(error); }
      throw error;
    }
    this.personas.set(persona.id, normalized);
    // A start that fails reports itself and is tried again (ready()).
    if (persona.id === this.config.persona && this.config.deployment) this.ready().catch(() => {});
    return () => this.personas.delete(persona.id);
  }

  /** A platform plugin (e.g. @asuna/napcat-qq) contributes its channel kind, adapter and skills. */
  registerChannel(channel) {
    if (this.channels.has(channel?.kind)) throw new Error('Duplicate Asuna channel kind: ' + channel.kind);
    this.channels.set(channel.kind, normalizeChannel(channel));
    for (const wake of this.channelWaiters.splice(0)) wake();
    return () => this.channels.delete(channel.kind);
  }

  /** A channel plugin that is its own adapter (it runs in this Host, not in the integration sandbox) reaches the
   *  channel API like any adapter: HTTP on this machine with its channel's token (RUNTIME_API.md). `settings` is the
   *  channel's own settings with their credential references resolved (a platform's app secret, for one). Null when
   *  the channel is not configured. */
  async channelEndpoint(kind) {
    const deployment = this.config.deployment ?? {};
    const channel = deployment.channels?.[kind];
    if (!channel) return null;
    const values = await this.credentialValues(channel);
    const resolve = value => {
      if (Array.isArray(value)) return value.map(resolve);
      if (!value || typeof value !== 'object') return value;
      if (typeof value.$secret === 'string' && Object.keys(value).length === 1) return values[value.$secret] ?? null;
      return Object.fromEntries(Object.entries(value).map(([key, item]) => [key, resolve(item)]));
    };
    const settings = resolve(channel);
    return { url: 'http://127.0.0.1:' + (deployment.channel_port ?? 8766), channelId: kind,
             accountId: channel.account_id, token: settings.token ?? null, settings };
  }

  channelOf(sceneId) {
    const [kind, ...rest] = String(sceneId ?? '').split(':');
    return rest.length ? this.channels.get(kind) ?? null : null;
  }

  /** Every configured channel's plugin, waited for (plugins register on their own schedule), with resolved paths. */
  async channelPlugins(deployment, timeoutMs = 15000) {
    const wanted = Object.keys(deployment?.channels ?? {}), deadline = Date.now() + timeoutMs;
    for (let missing = wanted.filter(kind => !this.channels.has(kind)); missing.length;
         missing = wanted.filter(kind => !this.channels.has(kind))) {
      if (Date.now() >= deadline) throw new Error('CHANNEL_PLUGIN_NOT_INSTALLED: ' + missing.join(', '));
      await new Promise(resolve => {
        const timer = setTimeout(resolve, 500);
        this.channelWaiters.push(() => { clearTimeout(timer); resolve(); });
      });
    }
    return Promise.all([...this.channels.values()].map(channel => this.ctx.asunaFloor.channel(channel)));
  }

  async skillDirectories(persona, channels) {
    // Core's own persona-agnostic skills (asuna-self-improvement), from the core artifact that is running.
    const core = path.join((await this.ctx.asunaFloor.effective('core'))?.packageRoot
      ?? fileURLToPath(new URL('../', import.meta.url)), 'skills');
    return [core, ...await this.ctx.asunaFloor.skillPaths(persona), ...channels.flatMap(channel => channel.skill_directories)];
  }

  /** A persona or channel publication that needs no restart: the worker takes the persona model at once, new action
   * scopes discover its skills, and the next integration_start runs its adapter. The receipt keeps the worker's lines
   * on what it took; one log line each time, kept in restart/host.log (log-sink.js). */
  async applyInPlace(value) {
    const persona = this.personas.get(this.config.persona);
    const channels = await this.channelPlugins(this.config.deployment);
    const taken = await this.worker.call('persona.resources', { persona: await this.ctx.asunaFloor.persona(persona),
      skill_directories: await this.skillDirectories(persona, channels), channels });
    this.ctx.logger.info('Asuna publication: ' + value.project + ' ' + String(value.sha256).slice(0, 12)
      + ' applied in place: ' + taken.applied.join('; '));
    // The activation record was written before her publication was committed: the receipt keeps what the commit said.
    const { commit, commit_error: commitError } = value;
    const [ready] = await this.ctx.asunaFloor.workerReady(value.project);
    return { ...ready, activated: true, applied: taken.applied, ...(commit && { commit }),
      ...(commitError && { commit_error: commitError }) };
  }

  /** The running worker's reading of a persona package published to `root`, as it would take it on a swap or at the
   * next start (persona.check: its model loaded and its id checked, nothing applied), in the boot probe's form. Only
   * the persona's own project has one, and only a running worker can say; otherwise the probe passes it. */
  async personaProbe(project, root) {
    const persona = this.personas.get(this.config.persona);
    if (project !== this.ctx.asunaFloor.config.defaultProject || !persona || this.lifecycle.state !== 'ready')
      return { exit_code: 0, stdout: '', stderr: '' };
    const { refused } = await this.worker.call('persona.check', { persona: resolvePersona(persona, root) });
    return refused ? { exit_code: 1, stdout: '', stderr: refused }
      : { exit_code: 0, stdout: ' The running worker takes this persona package.\n', stderr: '' };
  }

  /** Start the worker. `restartAt`: the restart that runs this start (restart()), whose entry its completion stamps. */
  ready(restartAt = null) {
    if (this.initializing) return this.initializing;
    const attempt = this.initializing = (async () => {
      const persona = this.personas.get(this.config.persona);
      // A profile not yet set up (a fresh install) is waiting for its settings, not failed.
      const unconfigured = message => Object.assign(new Error(message), { unconfigured: true });
      if (!persona) throw unconfigured('Select an installed Asuna persona');
      if (!this.config.deployment) throw unconfigured('Fill in the deployment settings');
      const python = await this.workerPython(this.config);
      this.lifecycle.state = 'starting';
      const models = await this.resolveRoutes();
      this.efforts = await this.stageEfforts();
      this.ctx.logger.info('Asuna stage efforts: ' + JSON.stringify(this.efforts));
      const schedule = await this.attachSchedule();
      this.worker = new BusinessWorker({ ...this.config, python, dataRoot: this.ctx.asunaFloor.dataRoot,
        pythonPath: await this.ctx.asunaFloor.workerPath() },
        event => this.onEvent(event), this.ctx.logger);
      this.worker.onFailure = error => this.workerFailed(error);
      // A core candidate's worker is checked against these settings before it can be published (floor.js).
      this.releaseProbe?.();
      this.releaseProbe = this.ctx.asunaFloor.setCoreProbe(workerPath => this.validateSettings(this.config, workerPath).then(
        () => ({ exit_code: 0, stdout: ' Profile settings validated against the existing database; no live consumers started.\n', stderr: '' }),
        error => ({ exit_code: 1, stdout: '', stderr: String(error?.message ?? error) })));
      // A persona candidate is read by this worker as it would take it, before it can be published (floor.js).
      this.releasePersonaProbe?.();
      this.releasePersonaProbe = this.ctx.asunaFloor.setPersonaProbe((project, root) => this.personaProbe(project, root));
      const nativeSessions = (await this.ctx.sessionPersistence.list()).map(row => ({
        id: row.header.id, createdAt: row.header.createdAt, agentPreset: row.header.agentPreset }));
      const channels = await this.channelPlugins(this.config.deployment);
      this.highRest = null;              // a new worker starts with 高 not resting (a rest waiting on the owner ends here)
      const status = await this.worker.call('initialize', { persona: await this.ctx.asunaFloor.persona(persona),
        skill_directories: await this.skillDirectories(persona, channels),
        routes: Object.fromEntries(['character', 'action', 'appraiser', 'actionHigh']
          .filter(lane => lane === 'actionHigh' ? this.routeFor(lane)?.provider : this.routeFor(lane))
          .map(lane => [lane, nativeRoute(this.routeFor(lane))])), models,
        action_idle_minutes: this.routeFor('action')?.idleMinutes,
        action_high_idle_minutes: this.routeFor('actionHigh')?.idleMinutes,
        media: { voice: this.config.voiceToText !== false, video: this.config.videoDecoding !== false },
        // Her integration_* tools work on the development copy of the adapter its channel plugin ships.
        integration_project: await this.ctx.asunaFloor.integrationProject(
          [...this.channels.values()].find(channel => channel.integration_directory)),
        native_sessions: nativeSessions,
        deployment: this.config.deployment, secrets: await this.credentialValues(this.config.deployment), admission: this.config.channelAdmission,
        channels, apply_integrations: !!this.applying, schedule, sandbox: await this.sandboxStatus(),
        // Her rhythm tasks' names in the language last reported by a browser (ui-language.js).
        ui_titles: this.uiTitles ??= (await languageWords(await savedLanguage(this.ctx.asunaFloor.dataRoot))).titles,
        // The roots the worker's table names besides its own (local_roots.py): the checkout and DSH's home.
        checkout: this.ctx.asunaFloor.checkout(), dsh_home: this.dshHome() });
      // ADR-101: the worker read the open span itself (worker-down.json) and folded a lease left behind into it; one
      // that was not this Host's own exited worker is a Host stop inside the span. An older worker sends no flag.
      if (status.folded_stop && !this.workerExited) stopInside(this.ctx.asunaFloor.dataRoot, this.warnLine);
      this.workerExited = false;
      this.roots.take(status.roots, status.roots_refused);
      // Each resource set wider than its default, named once per start in the Host log and on the settings page.
      this.accessWider = status.access_wider && typeof status.access_wider === 'object' ? status.access_wider : {};
      if (Object.keys(this.accessWider).length) this.ctx.logger.warn('Asuna: access set wider than its default: '
        + Object.entries(this.accessWider).map(([resource, level]) => resource + '=' + level).join(', '));
      await this.worker.call('publication.activated', { publications: await this.ctx.asunaFloor.workerReady() });
      await organizeNativeWorkspaces(this, status.navigation);
      // Her own working copy of the checkout in each home place's folder: each made once, never reset (ADR-065).
      ensureWorkingCopies(this.ctx.asunaFloor.checkout(), status.home_workspaces ?? [],
        text => this.ctx.logger.info(text), text => this.ctx.logger.warn(text));
      await this.schedules.retitle().catch(error => this.ctx.logger.warn('Asuna: scheduler session not retitled: ' + String(error)));
      // Publish the native controller's own summaries after cold metadata
      // repair, including to clients already connected during worker startup.
      const primary = new Set(status.navigation.entries.map(entry => entry.session_id));
      const catalog = await this.ctx.sessionController.list({}, new AbortController().signal);
      for (const summary of catalog.items)
        if (primary.has(summary.sessionId)) this.ctx.emit('api-session/added', summary);
      this.specs = await this.worker.call('tool_specs');
      this.roleAliases = await this.worker.call('role_tool_aliases');
      this.lifecycle.state = 'ready'; this.lifecycle.error = null;
      await this.worker.call('navigation.ready');
      this.startFailures = 0;
      // ADR-101: the start completed; the span she was down, if any, is handed over beside it, never holding it up.
      // A new worker starts with nothing said: what failed with the last one is said again if it fails with this one.
      // ADR-113: the restart that ran this start is back; one left without a `back` by an earlier Host goes.
      this.tellFile(dataRoot => cameUp(dataRoot, restartAt, this.warnLine));
      this.handOverSaid = new Set();
      this.handOver();
    })().catch(async error => {
      if (error.unconfigured) {
        this.lifecycle.state = 'unconfigured'; this.lifecycle.error = error.message; this.initializing = null;
        throw error;
      }
      this.lifecycle.state = 'failed'; this.lifecycle.error = String(error);
      if (this.worker) { this.worker.onFailure = null; await this.worker.dispose(); }
      // Its callers see this failure; the next call starts afresh, and one is scheduled (startAgain).
      if (this.initializing === attempt) this.initializing = null;
      this.downNow(startCause(error));
      this.startAgain(error);
      throw error;
    });
    return attempt;
  }

  /** Hand the open span to the worker until it is recorded (ADR-101): beside a completed start, so a slow database
   * never holds up the turns waiting for it, and again every HANDOVER_SECONDS while that worker runs, so a hand-over
   * that failed does not wait for the next start (days, perhaps). Never throws. */
  handOver(worker = this.worker) {
    clearTimeout(this.handOverTimer);
    // The same failure for the same span is said once, not at every try (an older worker would make it 288 a day):
    // keyed on what it is (cameBack's second argument: the span and the error's name), not on its changing text.
    // Every key said is kept, not only the last, so two failures taking turns are each said once (her review); the
    // set is bounded, the first said going first (a key heard again keeps its place), and a key dropped is said
    // again when it comes back. It lasts one worker: a completed start empties it (ready()).
    this.handOverSaid ??= new Set();
    const once = (text, key = text) => {
      if (this.handOverSaid.has(key)) return;
      this.handOverSaid.add(key);
      if (this.handOverSaid.size > HANDOVER_KEYS) this.handOverSaid.delete(this.handOverSaid.values().next().value);
      this.warnLine(text);
    };
    // Then the worker restarts that came back (ADR-113), each recorded once, through the same tries and said-once set.
    const dataRoot = this.ctx.asunaFloor.dataRoot;
    cameBack(dataRoot, span => worker.call('host.came_back', span), once).then(async span => {
      const told = dataRoot ? await tell(dataRoot, restarts => worker.call('host.restarted', restarts), once) : null;
      if ((span !== KEPT && told !== KEPT) || this.unloaded || this.worker !== worker || worker.closed) return;
      // A worker replaced or closed meanwhile is not called: the next completed start hands it over.
      this.handOverTimer = setTimeout(() => {
        if (!this.unloaded && this.worker === worker && !worker.closed) this.handOver(worker);
      }, HANDOVER_SECONDS * 1000);
      this.handOverTimer.unref?.();
    }, () => {});
  }

  /** A worker went down unplanned (ADR-101): the open span in the data folder. Never fails its caller (outage.js
   * does not throw; a plugin started without a data folder has nowhere to keep it). */
  downNow(cause) {
    const dataRoot = this.ctx.asunaFloor?.dataRoot;
    if (dataRoot) wentDown(dataRoot, cause, this.warnLine);
  }

  /** The restarts to tell (restart-tell.js), in the data folder; nothing where the plugin has none. Never throws. */
  tellFile(use) {
    const dataRoot = this.ctx.asunaFloor?.dataRoot;
    return dataRoot ? use(dataRoot) : undefined;
  }

  /** A start that failed is tried again, further apart each time, until one succeeds: a fault that passes (a
   * database connection reset while the network link drops during her first minute) must not leave her down
   * while the Host runs on. A tick that finds a start or restart under way, or the plugin gone, does nothing. */
  startAgain(error) {
    const delay = START_RETRY_SECONDS[Math.min(this.startFailures, START_RETRY_SECONDS.length - 1)];
    this.startFailures++;
    this.ctx.logger.warn('Asuna worker could not start (attempt %d): %s; trying again in %d s',
      this.startFailures, String(error), delay);
    clearTimeout(this.startTimer);
    if (this.unloaded) return;
    this.startTimer = setTimeout(() => {
      if (!this.unloaded && !this.restarting && !this.initializing) this.ready().catch(() => {});
    }, delay * 1000);
    this.startTimer.unref?.();
  }

  /** DSH's home: the profile's, else the variable the Host was started with. */
  dshHome() {
    let profile;
    try { profile = this.ctx.reflect?.get('profileContext'); } catch { profile = undefined; }
    return profile?.home ?? process.env.DSH_HOME ?? null;
  }

  // DSH Web ships the Schedule service, which may still be starting when the worker starts: plans use it once it is
  // there (mounting a second one collides with it). mountSchedule false turns plans off.
  async attachSchedule() {
    if (!this.ctx.get('schedule') && this.config.mountSchedule === false) return false;
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("DSH's Schedule service did not start; her plans need it")), 60_000);
      this.ctx.inject(['schedule'], ctx => { clearTimeout(timer); this.schedules.ctx = ctx; resolve(); });
    });
    return true;
  }

  /** A brain's route: the one chosen on the settings card, else DSH's own default model (the appraiser and the action
   * brain's 高 have none: unset, they are off). `routes` are the ones in force unless a draft's are given. */
  routeFor(lane, routes = this.config.routes) {
    const own = routes?.[lane];
    if (own?.provider || lane === 'appraiser' || lane === 'actionHigh') return own;
    const fallback = this.ctx.get('agentDefaultModel')?.currentSelection();
    return fallback ? { ...own, provider: fallback.provider, model: fallback.model } : own;
  }

  /** The model each brain's route resolves to: for the routes given (a draft's, when a save is checked), else for the
   * routes in force (the worker's own start). A draft with no routes passes `{}`, never undefined. */
  async resolveRoutes(routes = this.config.routes) {
    const models = {};
    for (const lane of ['character', 'action', 'appraiser', 'actionHigh']) {
      // optional: the affect appraiser and the action brain's 高 are off when unset
      if (!this.routeFor(lane, routes)?.provider && (lane === 'appraiser' || lane === 'actionHigh')) continue;
      const route = nativeRoute(this.routeFor(lane, routes));
      if (!route?.provider) throw new Error('MODEL_NOT_CONFIGURED: ' + lane);
      if (!(await this.ctx.llm.listModels(route.provider)).some(model => model.id === route.model))
        throw new Error('MODEL_NOT_CONFIGURED: ' + lane);
      const model = await this.ctx.llm.resolveModelInfo(route.provider, route.model);
      // An empty output limit uses what the model service declares for the model.
      route.maxTokens ??= model.defaultMaxTokens;
      if (!Number.isInteger(route.maxTokens) || route.maxTokens < 1
          || model.context && route.maxTokens >= model.context.contextWindow)
        throw new Error('INVALID_OUTPUT_LIMIT: ' + lane);
      if (route.reasoningEffort !== undefined && !model.reasoning?.efforts.some(e => e.id === route.reasoningEffort))
        throw new Error('INVALID_REASONING_EFFORT: ' + lane);
      models[lane] = { model: route.model, provider: route.provider, max_tokens: route.maxTokens,
        reasoning_effort: route.reasoningEffort ?? model.reasoning?.defaultEffort, input_modalities: model.inputModalities ?? [],
        context_window: model.context?.contextWindow ?? null, token_counter: 'native-host' };
    }
    return models;
  }

  /** Per-stage effort on the character route, as chosen on the settings card from the levels its model offers:
   * the relevance gate (attendEffort), her group turns (groupEffort) and the action route's summaries (summaryEffort).
   * Empty is the route's own effort. For the routes in force (the worker's start) or a draft's (a save is checked). */
  async stageEfforts(routes = this.config.routes) {
    const efforts = {};
    for (const [name, stages] of [['character', [['attend', 'attendEffort'], ['group', 'groupEffort']]],
                                  ['action', [['summary', 'summaryEffort']]]]) {
      const route = this.routeFor(name, routes);
      if (!route || !stages.some(([, key]) => route[key])) continue;
      const model = await this.ctx.llm.resolveModelInfo(route.provider, route.model);
      const offered = new Set((model.reasoning?.efforts ?? []).map(effort => effort.id));
      for (const [stage, key] of stages) {
        if (!route[key]) continue;
        if (!offered.has(route[key])) throw new Error('INVALID_REASONING_EFFORT: ' + name + ' ' + key);
        efforts[stage] = route[key];
      }
    }
    return efforts;
  }

  /** ADR-075: the route of a request in a job she sent to 高, while it has not fallen and 高 is not resting; else
   * undefined (the action route). A job that meets 高 resting falls here, before its first request. `quiet` decides the
   * same without recording anything: a summary request asks before the step's own request does (ADR-094 §10.2). */
  tierRoute(agent, stage, { quiet = false } = {}) {
    const state = this.state(agent.session.id);
    if (!quiet) state.onHigh = false;
    const high = this.routeFor('actionHigh');
    if (stage?.task?.tier !== 'high' || state.fell || !high?.provider) return undefined;
    if (resting(this.highRest)) { if (!quiet) this.fall(agent, stage.task, this.highRest.reason); return undefined; }
    if (!quiet) state.onHigh = true;
    return high;
  }

  /** The provider, model, level and output limit the next request of this conversation takes (before nativeRoute):
   * 高 for a job she sent there, else the lane's route, at the stage's own effort when it has one. A model selected
   * in DSH for one of her sessions lasts until its next step, when this route is selected over it (ADR-121); only the
   * recovery session, the owner's repair, keeps a selection made in DSH. One decision for a turn's request and for
   * its summary request (ADR-094 §10.2). */
  requestRoute(agent, lane, stage, { quiet = false } = {}) {
    if (lane === 'recovery') return deliberate(agent.session) ?? this.ctx.asunaFloor?.config?.route;
    const route = (lane === 'executor' ? this.tierRoute(agent, stage, { quiet }) : undefined)
      ?? this.routeFor(routeOf(lane));
    const effort = this.effortFor(lane, stage);
    return { ...route, reasoningEffort: effort ?? route?.reasoningEffort };
  }

  /** The route a stage's requests take (requestRoute: the relevance gate's, a group turn's and a summary's own level
   * among them), selected before its turn starts when the session's differs (settings.js `selectFor`: DSH 0.2.2 fixes
   * a step's route when it prepares the step). */
  selectRoute(agent, lane, stage) {
    selectFor(agent, nativeRoute(this.requestRoute(agent, lane, stage, { quiet: true })));
  }

  /** The presets of her routed sessions (every lane but recovery): their requests take the program's route. */
  routedPresets() {
    const personas = [...this.personas.values()].map(persona => persona.preset)
      .filter(preset => typeof preset === 'string' && preset);
    return [...new Set([...personas, ...Object.values(PRESETS)])];
  }

  /** The lane of one of her sessions, by the preset it was opened with; undefined for a session not hers. */
  laneOf(agent) {
    const preset = agent?.session?.header?.agentPreset;
    if (!preset) return undefined;
    if (preset === this.personas.get(this.config.persona)?.preset) return 'character';
    if (preset === RECOVERY_PRESET) return 'recovery';
    return Object.entries(PRESETS).find(([, id]) => id === preset)?.[0];
  }

  /** ADR-094 §10.2: a compaction summary of this conversation is sent as its next request would be: that request's
   * provider and model; its level: the conversation's own (its last request's on that model), else the route's, else
   * the compaction engine's `summaryReasoningEffort` when the model offers it, else the model's default; and its output
   * limit (else the model's own), so its thinking is bounded as its turns' is and the summary has the room its turns
   * have. A route and model that name no level at all leave it unnamed, and the log line says so. Undefined for a
   * session not hers or a route not configured. */
  async summaryInstance(agent) {
    const lane = this.laneOf(agent);
    if (!lane) return undefined;
    const route = nativeRoute(this.requestRoute(agent, lane, this.states.get(agent.session.id)?.current, { quiet: true }));
    if (!route?.provider || !route.model) return undefined;
    const info = await this.ctx.llm.resolveModelInfo(route.provider, route.model);
    const offered = (info?.reasoning?.efforts ?? []).map(effort => effort.id);
    const preset = this.ctx.get('agentPresets')?.serviceFor(agent, 'compaction')?.summaryReasoningEffort;
    // A conversation's level is its own, not a stage's: a group's turns run at the group's effort, and no stage is
    // current at its turn end or its quiet-time /compact. Its last request on the same model carries that level;
    // after a change of model (a 高 job that fell), the route's level for the model it goes to now.
    const last = agent.session.requestHeader?.()?.config;
    const own = last?.provider === route.provider && last?.model === route.model ? last.reasoningEffort : undefined;
    const [level, from] = own ? [own, "the conversation's"] : route.reasoningEffort ? [route.reasoningEffort, "the route's"]
      : offered.includes(preset) ? [preset, "the preset's"] : info?.reasoning?.defaultEffort
        ? [info.reasoning.defaultEffort, "the model's default"]
        : [undefined, 'the route names none and the model declares no default'];
    const maxTokens = route.maxTokens ?? info?.defaultMaxTokens;
    return { lane, from, provider: route.provider, model: route.model, ...(level ? { reasoningEffort: level } : {}),
      ...(maxTokens ? { maxTokens } : {}) };
  }

  /** The job falls to 低 for good; the worker records it on the task, said to her in capability words. */
  fall(agent, task, reason, code) {
    const state = this.state(agent.session.id);
    if (state.fell) return;
    state.fell = true; state.onHigh = false;
    const midRun = agent.session.snapshotEvents().some(event => event.type === 'assistant/message');
    if (task?._id) this.worker?.call('tier.fell', { task_id: task._id, reason, mid_run: midRun, ...(code ? { code } : {}) })
      .catch(error => this.ctx.logger.warn('Asuna: tier.fell not recorded: %s', error?.message ?? error));
  }

  /** 高 rests: shown on its settings row, and to her when she sends a job there (action_tiers.py). */
  restHigh(rest, code) {
    this.highRest = rest;
    this.worker?.call('tier.rest', { ...rest, code })
      .catch(error => this.ctx.logger.warn('Asuna: tier.rest not recorded: %s', error?.message ?? error));
  }

  /** The action brain's 高 for the settings card: configured, and resting until when and why. */
  tierStatus() {
    const configured = Boolean(this.routeFor('actionHigh')?.provider);
    return { configured, ...(configured && resting(this.highRest) ? { rest: this.highRest } : {}) };
  }

  effortFor(lane, stage) {
    if (lane === 'attend' || lane === 'classify') return this.efforts?.attend;
    if (lane === 'character' && stage?.scene_kind === 'group') return this.efforts?.group;
    if (lane === 'summary') return this.efforts?.summary;
    return undefined;
  }

  /** The worker's interpreter: the python setting when given (a development checkout), otherwise the environment
   * built from the package's lock in the data folder on first start (python-env.js). The floor checks candidates
   * with the same interpreter. */
  async workerPython(config) {
    let python = config.python;
    if (!python) {
      const previous = { state: this.lifecycle.state, error: this.lifecycle.error };
      this.lifecycle.state = 'preparing'; this.lifecycle.error = null;
      try {
        python = await ensurePythonEnvironment({ dataRoot: this.ctx.asunaFloor.dataRoot,
          workerPath: await this.ctx.asunaFloor.workerPath(), report: step => { this.lifecycle.step = step; } });
      } finally { this.lifecycle.step = undefined; if (this.lifecycle.state === 'preparing') Object.assign(this.lifecycle, previous); }
    }
    this.ctx.asunaFloor.workerPython = python;
    return python;
  }

  /** DSH's credential store, when this Host mounts one. */
  credentialStore() {
    try { return this.ctx.get('credentials'); } catch { return undefined; }
  }

  /** Her credentials (owner 2026-10-07): one DSH credential record per name under this plugin's scope, a grant whose
   * payload is {note, env}. Only the worker asks, and it hands values to one sandboxed command at a time; a list
   * carries names, notes and variable names, never values. */
  async credentialRecords({ op, name, note, env }) {
    const store = this.credentialStore();
    if (!store) throw new Error('CREDENTIAL_STORE_MISSING: 这个 Host 没装凭据存储，凭据用不了——不是参数的问题；'
      + '重试也一样：不用凭据能做的先做，要用凭据的那一步写进报告');
    if (op === 'list') {
      const out = [];
      for (const { key } of await store.listRecords()) {
        if (!key.startsWith(CREDENTIAL_SCOPE + '/')) continue;
        const payload = (await store.readRecord(key))?.payload ?? {};
        out.push({ name: key.slice(CREDENTIAL_SCOPE.length + 1), note: String(payload.note ?? ''), env: Object.keys(payload.env ?? {}) });
      }
      return out;
    }
    const key = credentialKey(CREDENTIAL_SCOPE, name);
    if (op === 'read') return (await store.readRecord(key))?.payload ?? null;
    if (op === 'write') {
      await store.modifyRecord(key, async () => ({ kind: 'grant', payload: { note, env } }));
      return { written: name };
    }
    if (op === 'delete') { await store.deleteRecord(key); return { deleted: name }; }
    throw new Error('Unknown credentials op');
  }

  /** DSH's own sandbox (dsh-sandbox-local), when this Host mounts one: the worker runs commands under it. */
  sandboxProvider() {
    try { return this.ctx.get('sandbox'); } catch { return undefined; }
  }

  /** Whether the Host can confine the worker's commands, said once at initialize (sandbox_backend.py). Wrapping a
   * probe argv selects the platform's runner without running anything or touching any folder. */
  async sandboxStatus() {
    const sandbox = this.sandboxProvider();
    if (!sandbox) return { available: false, reason: '这个 Host 没装沙箱提供者' };
    try {
      const probe = await sandbox.confine(['probe'], { mode: 'workspace-write', workspaceRoot: this.ctx.asunaFloor.dataRoot });
      return { available: true, enforcement: probe.enforcement };
    } catch (error) { return { available: false, reason: String(error?.message ?? error) }; }
  }

  /** One command wrapped by DSH's sandbox: writes confined to `root` (owner 2026-10-06: no read or network rule). */
  async confine({ argv, root }) {
    const sandbox = this.sandboxProvider();
    if (!sandbox) throw new Error('SANDBOX_UNAVAILABLE: 这个 Host 没装沙箱提供者，命令跑不了——不是参数的问题；'
      + '重试也一样：不跑命令能做的先做，要跑命令的那一步写进报告');
    const confined = await sandbox.confine(argv, { mode: 'workspace-write', workspaceRoot: root });
    return { argv: confined.argv, enforcement: confined.enforcement };
  }

  /** The values behind the settings' credential references, resolved for this one start or check and handed to the
   * worker; never kept, never written to the settings. A reference with no value is left out, and the worker
   * names it (CREDENTIAL_NOT_CONFIGURED). */
  async credentialValues(deployment) {
    const refs = secretReferences(deployment);
    if (!refs.length) return {};
    const store = this.credentialStore();
    if (!store) throw new Error('CREDENTIAL_STORE_MISSING: this Host mounts no credential provider');
    const values = {};
    for (const ref of refs) {
      const resolved = await store.resolve(credentialRef(ref));
      if (resolved?.value) values[ref] = resolved.value;
    }
    return values;
  }

  publicConfig() { return redactSecrets(Config, this.config).value; }

  async validateSettings(next, pythonPath) {
    if (!this.personas.has(next.persona)) throw new Error('PERSONA_NOT_INSTALLED');
    const models = await this.resolveRoutes(next.routes ?? {});
    await this.stageEfforts(next.routes ?? {});
    if (!next.deployment) throw new Error('NATIVE_DEPLOYMENT_REQUIRED: fill in the deployment settings');
    // ADR-099: her thoughts taken from the model's thinking need a character route that thinks, in groups too.
    if (next.deployment.thoughts === 'thinking') {
      const character = next.routes?.character;
      if (!models.character || NO_THINKING.test(models.character.reasoning_effort ?? '') || NO_THINKING.test(character?.groupEffort || 'route'))
        throw new Error('THOUGHTS_NEED_THINKING: thoughts=thinking needs a character route (and group effort) with a thinking level');
    }
    assertSecretReferences(next.deployment);
    // This process imports and validates the proposed business configuration.
    // It does not initialize a RuntimeHost, consume queues, or call any model.
    const probe = new BusinessWorker({ ...next, python: await this.workerPython(next), dataRoot: this.ctx.asunaFloor.dataRoot,
      pythonPath: pythonPath ?? await this.ctx.asunaFloor.workerPath() }, () => {}, this.ctx.logger);
    try {
      await probe.call('validate_settings', { deployment: next.deployment, secrets: await this.credentialValues(next.deployment),
        models, persona: next.persona, admission: next.channelAdmission ?? 'explicit',
        channels: await this.channelPlugins(next.deployment) });
    } finally { await probe.dispose(); }
  }

  async applySettings(next) {
    if (this.applying || this.restarting) throw new Error('ASUNA_CONFIGURATION_BUSY');
    this.applying = true;
    const previous = this.config;
    try {
      await this.validateSettings(next);
      if (this.lifecycle.state === 'ready') await this.worker.call('settings.quiesce');
      this.config = next;
      try {
        await this.restart('settings applied');
        // A live agent keeps the model and options it was opened with; every open conversation takes the
        // applied routes when it is reopened, between its turns.
        this.reopen = new Set(this.handles.keys());
      }
      catch (error) {
        this.config = previous;
        try { await this.restart('settings restored after a failed apply'); }
        catch (recovery) { throw new Error('SETTINGS_ACTIVATION_AND_RECOVERY_FAILED: ' + String(error) + '; ' + String(recovery)); }
        throw new Error('SETTINGS_NOT_APPLIED_PREVIOUS_CONFIGURATION_RESTORED: ' + String(error));
      }
    } finally { this.applying = false; }
  }

  state(id) {
    if (!this.states.has(id)) this.states.set(id, {
      queue: [], current: null, waiter: null, claimed: [], admitted: null, system: '', finish: null,
      // ADR-127 S3: her Web messages the worker has, from a turn that did not answer them, by id, in order.
      handed: new Map(),
    });
    return this.states.get(id);
  }

  /** The worker's next event for this conversation: a stage queued behind is taken first, unless `inputs` is given
   * (her own input being admitted: only the worker's answer to those messages, never a stage that waits). With
   * `inputs`, an answer already queued is taken; another's stage queued holds the worker, which answers in order, so
   * the turn steps aside for it (ADR-127 S3). */
  next(id, signal, inputs = null) {
    const state = this.state(id);
    if (!inputs && state.queue.length) return Promise.resolve(state.queue.shift());
    if (inputs && state.queue.length) {
      const answer = state.queue.findIndex(event => !another(event, inputs));
      if (answer >= 0) return Promise.resolve(state.queue.splice(answer, 1)[0]);
      return Promise.resolve({ kind: 'step-aside', operation: state.queue[0].token });
    }
    if (state.waiter) throw new Error('Asuna stage already awaited');
    return new Promise((resolve, reject) => {
      const abort = () => { state.waiter = null; reject(signal.reason ?? new Error('Cancelled')); };
      signal?.addEventListener('abort', abort, { once: true });
      state.waiter = { inputs,
        resolve: value => { signal?.removeEventListener('abort', abort); resolve(value); },
        reject: error => { signal?.removeEventListener('abort', abort); reject(error); },
      };
      if (signal?.aborted) abort();
    });
  }

  message(stage, session, pending = []) {
    let text = stage.text, carried;
    if (stage.context && session) {
      const intake = drawsIntake(stage);
      // ADR-137 D1: under the intake, composition runs on the internal context with its own structure (intake.js).
      const context = intake ? intakeContext(stage.context, { sceneKind: stage.scene_kind }) : stage.context;
      // Composed when the notice is created: only what the session no longer shows verbatim.
      const composed = composeContext(context, visibleCarried(session, pending), calledBy(stage), composing(stage));
      // The turn's ceiling holds for what this notice sends (context_budget.ceiling).
      trimTurn(composed, stage.ceiling);
      if (intake) {
        const drawn = this.drawIntake(composed, context, stage, session);
        text = JSON.stringify(drawn.notice) + (stage.tail ? '\n' + prose(stage.tail) : '');
        // The rows it shows are the lines' message's to claim, never the notice's.
        carried = { ...composed.carried, rows: [], episode: stage.episode_id };
        this.state(session.id).lines = { operation: stage.token, phase: stage.phase, message: linesMessage(drawn.rows, stage) };
      } else {
        text = JSON.stringify(composed.context) + (stage.tail ? '\n' + stage.tail : '');
        carried = { ...composed.carried, episode: stage.episode_id };
      }
      stage.delivery = composed.omitted;
      // What a compaction takes off the surface after this is sent again at the next step (restored); whether the
      // notice named the line that called her rather than copying it.
      const named = typeof stage.context.event?.text === 'string' && !('text' in (composed.context.event ?? {}));
      this.state(session.id).notice = { stage, from: session.seq, named };
    }
    // Her notices begin with the program's mark (marks.js, ADR-108 D3); the action brain's are not hers to read.
    if (stage.lane === 'character') text = marked(text);
    // The summary is a stable identifier, never shown as prose; the client titles a turn's trigger
    // from `trigger` in the viewer's language (client.js).
    return createUserMessage({ content: [{ type: 'text', text }],
      source: { kind: 'asuna', form: 'notice', summary: 'asuna:' + stage.lane + ':' + stage.phase,
        operation: stage.token, lane: stage.lane, phase: stage.phase,
        ...(stage.trigger ? { trigger: stage.trigger } : {}), ...(carried ? { carried } : {}) } });
  }

  /** A compaction committed since her notice was composed: what of its context the surface (with the messages this
   * step adds) no longer shows, as a follow-up notice (under the intake, after a lines message of the rows that fell
   * out, when any did); [] when nothing fell out. */
  restored(session, pending) {
    const notice = this.state(session.id).notice;
    if (!notice) return [];
    const since = notice.from;
    notice.from = session.seq;
    if (!session.snapshotEvents(since).some(event => event.type === 'compaction/summary')) return [];
    const { stage } = notice;
    const intake = drawsIntake(stage);
    const context = intake ? intakeContext(stage.context, { sceneKind: stage.scene_kind }) : stage.context;
    const composed = restoreContext(context, visibleCarried(session, pending), stage.episode_id, calledBy(stage),
      notice.named, composing(stage));
    if (!composed) return [];
    // The calling line's text is now this restore's to carry: a later restore sends it only if this one is gone too.
    if (typeof composed.context.event?.text === 'string') notice.named = false;
    trimTurn(composed, stage.ceiling);
    const source = { kind: 'asuna', form: 'notice', summary: 'asuna:' + stage.lane + ':restore',
      operation: stage.token, lane: stage.lane, phase: 'RESTORE' };
    if (!intake) return [createUserMessage({ content: [{ type: 'text', text: marked(JSON.stringify(composed.context)) }],
      source: { ...source, carried: { ...composed.carried, episode: stage.episode_id } } })];
    // The rows that fell out come back as lines, in their own message before the restore (ADR-137 D1, B3).
    const drawn = this.drawIntake(composed, context, stage, session);
    const lines = linesMessage(drawn.rows, stage);
    return [...(lines ? [lines] : []), createUserMessage({ content: [{ type: 'text', text: marked(JSON.stringify(drawn.notice)) }],
      source: { ...source, carried: { ...composed.carried, rows: [], episode: stage.episode_id } } })];
  }

  /** A composed context drawn in the intake (intake.js). A key its table lacks goes under its code name, is said once
   * in this process in the Host log and in the session, and travels with the stage's delivery record to its audit. */
  drawIntake(composed, context, stage, session) {
    const drawn = renderIntake(composed, { full: context, old: composed.old, line: calledBy(stage) });
    if (drawn.unknown.length) {
      composed.omitted.intake_unknown = drawn.unknown;
      const fresh = drawn.unknown.filter(key => !UNKNOWN_SAID.has(key));
      for (const key of fresh) UNKNOWN_SAID.add(key);
      if (fresh.length) {
        this.ctx?.logger?.warn('Asuna: the intake table has no words for ' + fresh.join(', ') + '; shown under the code name');
        try { session.append('asuna/intake-unknown', { operation: stage.token, keys: fresh }); }
        catch (error) { this.ctx?.logger?.warn('Asuna: the intake fault was not recorded: ' + String(error)); }
      }
    }
    return drawn;
  }

  /** Her words for a running action session (collab.js), marked so its claim can be acknowledged. */
  relay(message) {
    return createUserMessage({ content: [{ type: 'text', text: '你补充：\n' + message.text }],
      source: { kind: 'asuna', form: 'notice', summary: 'asuna:executor:message', lane: 'executor',
        phase: 'message', trigger: 'follow-up', message_id: message.id } });
  }

  async onEvent(event) {
    if (event.kind === 'channel_input' || event.channel_input) {
      const receipt = event.channel_input ?? event, id = receipt.session_id;
      const previous = Promise.allSettled([this.channelWrites.get(id), this.opening.get(id)]);
      const worker = this.worker;
      const writing = previous.then(async () => {
        // A held line is acknowledged when it is written (pairing.js release → written).
        if (await recordChannelInput(this, receipt) === 'held') return;
        await worker.call('channel_input.ack', { input_id: receipt.input.id, session_id: id });
      });
      this.channelWrites.set(id, writing);
      try { await writing; } finally { if (this.channelWrites.get(id) === writing) this.channelWrites.delete(id); }
      if (event.kind === 'channel_input') return;
    }
    if (event.kind === 'restart_requested') {
      // A request from the worker a restart is still bringing up would otherwise be lost, leaving that
      // worker holding its queues for a restart that never comes. Honor it once the current one settles, with its own
      // reason and what held it (ADR-113). `held_sent`: the request said what held it (an older worker says nothing).
      const told = { held: event.held ?? null, held_sent: Object.hasOwn(event, 'held') };
      if (this.restarting) {
        this.restartAgain = { reason: event.reason ? 'worker asked: ' + event.reason : null, told };
        this.ctx.logger.warn('Asuna: restart requested during a restart; queued'); return;
      }
      await this.restart('worker asked: ' + (event.reason ?? 'unspecified'), told); return;
    }
    if (event.kind === 'host_request') {
      try {
        let value = event.method === 'schedule' ? await this.schedules.request(event.args)
          : event.method === 'schedule_rotate' ? await this.schedules.moveTo(event.args)
          : event.method === 'development' ? await this.ctx.asunaFloor.call(event.args.tool, event.args.args, event.args.origin,
            event.args.author)
          : event.method === 'sandbox' ? await this.confine(event.args)
          : event.method === 'credentials' ? await this.credentialRecords(event.args)
          : event.method === 'render_svg' ? await renderSvg(event.args)
          : event.method === 'carry_session' ? await carrySession(this, event.args)
          : event.method === 'retitle' ? await retitleSession(this, event.args)
          : event.method === 'compact_session' ? await this.compactSession(event.args)
          : event.method === 'conversation_size' ? await this.conversationSize(event.args)
          : event.method === 'errand_session' ? await this.errandSession(event.args)
          : (() => { throw new Error('Unknown Host request'); })();
        // A core publication restarts the worker; a persona or channel one applies in place.
        if (event.method === 'development' && value.state === 'APPLIED' && value.project !== 'core') value = await this.applyInPlace(value);
        await this.worker.call('host_result', { request_id: event.request_id, value });
      } catch (error) {
        await this.worker.call('host_result', { request_id: event.request_id, error: error?.message ?? String(error) });
      }
      return;
    }
    // The two brains' thread and her words for a running action session (ADR-011 §4, §7.1). These name
    // her role session but never answer a stage, so they are handled before any stage waiter.
    if (event.kind === 'collab') { await this.collab.entry(event); return; }
    if (event.kind === 'action_message') { await this.collab.message(event); return; }
    if (event.kind === 'task_fenced') {
      const fenced = this.states.get(event.session_id);
      if (fenced?.current?.token === event.token) this.ctx.agents.get(event.session_id)?.cancel(
        { kind: 'hook', reason: event.reason }, { keepInbox: true });
      // A stage of it still waiting would start a turn nobody reads (ADR-127 S2's queue): it goes, recorded.
      const waited = fenced?.queue.findIndex(queued => queued.token === event.token) ?? -1;
      if (waited >= 0) {
        fenced.queue.splice(waited, 1);
        this.ctx.agents.get(event.session_id)?.session.append('asuna/stage-dropped',
          { operation: event.token, reason: String(event.reason ?? '') });
      }
      return;
    }
    const state = this.state(event.session_id);
    if (event.kind === 'turn_done' && event.retire) this.retireErrand(event.session_id);
    if (state.waiter && !(event.kind === 'stage' && another(event, state.waiter.inputs))) {
      const waiter = state.waiter; state.waiter = null; waiter.resolve(event); return;
    }
    if (event.kind !== 'stage') return;
    // A turn-end compaction running there ends first, and none starts while this stage starts (ADR-094 §10.1).
    const started = await this.turnEnds.begin(event.session_id);
    try {
      if (event.lane !== 'character' && event.binding?.parent_session_id) {
        await this.children.start(event);
        return;
      }
      const agent = await this.ensureAgent(event);
      if (event.lane === 'executor') await this.collab.start(event);
      const saved = agent.session.snapshotEvents().find(e => e.type === 'asuna/stage-result'
        && e.data.operation === event.token);
      if (saved) {
        const actual = agent.session.snapshotEvents().find(e => e.seq === saved.data.assistant_seq
          && e.type === 'assistant/message' && !e.data.interrupted);
        if (!actual) throw new Error('Saved Asuna receipt has no native assistant event');
        await this.worker.call('result', { token: event.token,
          result: this.result(event, agent.id, actual, saved.data.finish_reason) });
        return;
      }
      // ADR-127 S2: a stage becomes current only in the turn that answers it: behind a current stage, or while a
      // turn runs, it waits, and starts when that turn has ended (resume).
      this.replaceCopies(agent, state, event);
      if (state.current || agent.status !== 'idle') { this.holdBack(agent, state, event); return; }
      await this.startStage(agent, state, event);
    } catch (error) {
      await this.worker.call('result', { token: event.token, error: String(error) });
    } finally { started(); }
  }

  /** The stage's message goes to DSH for the next turn: it is current from here. */
  async startStage(agent, state, event, resumed = false) {
    if (event.channel_input && await lineBeforeTurn(this, agent, event.channel_input))
      this.ctx.logger.warn('Asuna: the line for ' + event.token + ' was not in its conversation; queued it before the turn');
    // ADR-127 S2 again after that wait: a turn begun meanwhile (a Web message of hers) runs first.
    if (state.current || agent.status !== 'idle') { this.holdBack(agent, state, event, resumed); return; }
    state.current = event;
    state.system = systemOf(event);
    this.selectRoute(agent, event.lane, event);
    // ADR-127 S3: a turn claims one queued message, the first. Her messages already waiting there (left when a turn
    // of hers stepped aside, which does not take the next one) come after this stage's turn, never into it.
    const hers = agent.inbox.nextTurn.filter(message => message.source?.kind === 'user' && !message.source.channel);
    for (const message of hers) agent.inbox.remove(message.id);
    // What joins before the notice: the lines waiting for the next step, and her handed-back messages when this stage
    // answers one of hers (pre-step puts them first).
    const before = [...agent.inbox.nextStep, ...(event.inputs?.length ? state.handed.values() : [])];
    // ADR-037 T1: the tools its first step offers are the stage's, set before DSH can claim the notice.
    this.offerTools(agent, event);
    agent.followup(this.message(event, agent.session, before));
    for (const message of hers) agent.inbox.append('next-turn', message);
  }

  /** ADR-127 S2: a stage waits behind a current stage or a running turn, and starts when that turn ends (resume). The
   * wait is recorded, so it can be counted on her own records: behind a stage of hers, or behind a turn with none.
   * ADR-127 S3: a Web turn of hers waiting for the worker steps aside: the worker answers it only after this.
   * `again`: a stage resume() took from the front, held back once more: it goes back to the front, its wait recorded
   * when it first waited (ADR-037 R3). */
  holdBack(agent, state, event, again = false) {
    if (again) state.queue.unshift(event);
    else {
      agent.session.append('asuna/stage-waited', { operation: event.token,
        behind: state.current ? 'stage' : 'turn', waiting: state.queue.length + 1 });
      state.queue.push(event);
    }
    if (state.waiter?.inputs) {
      const waiter = state.waiter; state.waiter = null;
      waiter.resolve({ kind: 'step-aside', operation: event.token });
    }
  }

  /** ADR-127 S1: one copy of a stage's message. A copy of the same stage still queued, in DSH's inbox (kept across a
   * restart) or waiting here, is removed before the fresh one is queued, and each removal is recorded. */
  replaceCopies(agent, state, event) {
    for (const where of ['next-step', 'next-turn']) {
      const pending = where === 'next-step' ? agent.inbox.nextStep : agent.inbox.nextTurn;
      for (const message of pending.filter(message => message.source?.operation === event.token)) {
        if (!agent.inbox.remove(message.id)) continue;
        agent.session.append('asuna/stage-copy-replaced', { operation: event.token, where,
          chars: (message.content ?? []).reduce((sum, part) => sum + (part.text?.length ?? 0), 0) });
      }
    }
    const kept = state.queue.filter(queued => queued.kind !== 'stage' || queued.token !== event.token);
    for (let n = kept.length; n < state.queue.length; n++)
      agent.session.append('asuna/stage-copy-replaced', { operation: event.token, where: 'waiting' });
    state.queue.splice(0, state.queue.length, ...kept);
  }

  /** The meter's price of one message, as a compaction's price counts it (window-seed.js). */
  price() {
    const meter = this.ctx.get('tokenMeter');
    if (!meter) throw new Error("DSH's token meter is not loaded; a window seed cannot price what it keeps");
    return message => meter.estimateMessage(message);
  }

  /** ADR-122: a conversation whose log has reached `rotateBytes` on disk continues, at a turn end when nothing of it
   * runs or waits, in a session seeded with its window: checked here first (window-seed.js), then the worker binds the
   * new session, navigation makes it from the window as it stands then (windowAtMaking) and the old one is archived
   * and closed (carry.js). One that cannot be continued (its window does not check out, the worker or the Host
   * refuses) stays as it is and is tried again at the next start, said once. Never throws. */
  async rotateIfLong(agent) {
    const id = agent.session.id, state = this.states.get(id);
    try {
      // As a settings reopen waits (idle): no stage of it or of an action session it handed work to runs or waits.
      if (this.retired.has(agent) || agent.status !== 'idle' || state?.waiter || !this.idle(id) || this.notRotated.has(id))
        return;
      const size = (await this.ctx.sessionPersistence.stat(id))?.sizeBytes ?? 0;
      if (size < this.rotateBytes) return;
      // A quick look before asking the worker; the seed itself is built when the new session is made (windowAtMaking).
      const window = windowSeed(this.ctx, agent.session, this.price());
      if (!window.same) {
        this.notRotated.add(id);
        this.ctx.logger.warn('Asuna: the window of ' + id + ' (' + window.nodes + ' messages) does not give the same'
          + ' request as a seed; it is not continued in a new session until the next start');
        return;
      }
      const result = await this.worker.call('session.rotate', { session_id: id, size_bytes: size });
      if (result?.successor) this.ctx.logger.info('Asuna: ' + id + ' (' + Math.round(size / (1024 * 1024))
        + ' MB on disk) continues in ' + result.successor + ' from its window (' + window.nodes + ' messages)');
    } catch (error) {
      this.notRotated.add(id);
      this.ctx.logger.warn('Asuna: ' + id + ' was not continued in a new session (tried again at the next start): '
        + String(error));
    }
  }

  /** The window seed of conversation `id` as the carry makes its new session (navigation.js), ADR-122 §12: the worker
   * sends nothing of the scene meanwhile, so it is taken after the lines already handed over have been written, and
   * only while nothing of the conversation runs, waits or is starting; otherwise the carry is refused (and undone by
   * the worker, tried again at the next turn end). Throws unless the seed gives the same request. */
  async windowAtMaking(id) {
    await this.channelWrites.get(id);
    const agent = this.ctx.agents.get(id);
    if (!agent || agent.status !== 'idle' || !this.idle(id) || this.turnEnds.starting.has(id))
      throw new Error('ASUNA_CONVERSATION_BUSY: ' + id + ' is not idle as its window is taken');
    const window = windowSeed(this.ctx, agent.session, this.price());
    if (!window.same) throw new Error('ASUNA_WINDOW_DIFFERS: the window of ' + id + ' does not give the same request');
    return window;
  }

  /** A turn of this conversation has ended with no stage current: the next stage waiting starts (ADR-127 S2). */
  async resume(agent) {
    const id = agent.session.id, state = this.states.get(id);
    if (!state?.queue.length) return;
    const started = await this.turnEnds.begin(id);
    try {
      if (this.states.get(id) !== state || state.current || state.waiter || agent.status !== 'idle') return;
      const event = state.queue.shift();
      if (!event) return;
      try { await this.startStage(agent, state, event, true); } catch (error) {
        await this.worker.call('result', { token: event.token, error: String(error) });
      }
    } finally { started(); }
  }

  /** ADR-127 R1: a step whose model answer came back broken (BROKEN) is requested again, once, when it holds no tool
   * call or result of its own (what cannot be read counts as one); `decision` stands otherwise. */
  retryBroken(payload, decision) {
    if (decision?.kind === 'retry' || !payload.agent || !BROKEN.has(payload.failure?.code)) return decision;
    const { agent, turn, step } = payload;
    try {
      const own = event => event.data?.turn === turn && event.data?.step === step;
      const events = agent.session.snapshotEvents();
      if (events.some(event => own(event) && ['tool/call', 'tool/result', 'asuna/retry'].includes(event.type)))
        return decision;
      agent.session.append('asuna/retry', { turn, step, code: payload.failure.code, by: 'retry' });
    } catch (error) {
      this.ctx.logger.warn('Asuna: a broken step was not requested again: ' + String(error));
      return decision;
    }
    return { kind: 'retry' };
  }

  /** A conversation's agent is gone: its stage state goes with it, unless it was closed to reopen the conversation. */
  disposed(agent) {
    if (this.retired.has(agent)) return;
    const state = this.states.get(agent.session.id);
    if (!state) return;
    state.waiter?.reject(new Error('Asuna session disposed')); state.waiter = null;
    this.states.delete(agent.session.id);
  }

  /** Nothing of this conversation is running: no turn, none queued, no child of it open. */
  /** No stage running or queued in this session, nor in an action session it handed work to that is still working: an
   * action session whose task has finished stays open and holds nothing. Whether the conversation can be reopened. */
  idle(id) {
    const state = this.states.get(id);
    return !state?.current && !state?.queue.length
      && !this.handedTo(id).some(([child]) => this.states.get(child)?.current || this.states.get(child)?.queue.length);
  }

  /** No stage of this conversation itself running or queued: when a due turn-end compaction may run (ADR-094 §10.1). A
   * task it handed to the action brain runs in its own session, which the compaction does not touch. */
  ownIdle(id) {
    const state = this.states.get(id);
    return !state?.current && !state?.queue.length;
  }

  /** The open sessions this one handed work to, as [session id, handle]. */
  handedTo(id) {
    return [...this.handles].filter(([, handle]) => handle.agent?.session?.header?.parentSession === id);
  }

  /** The conversation's agent, loaded after any write or load of it that began before (one opener at a time). */
  async ensureAgent(stage, parentAgent, descriptor) {
    const id = stage.session_id;
    const opening = Promise.allSettled([this.channelWrites.get(id), this.opening.get(id)])
      .then(() => this.openAgent(stage, parentAgent, descriptor));
    this.opening.set(id, opening);
    try { return await opening; } finally { if (this.opening.get(id) === opening) this.opening.delete(id); }
  }

  async openAgent(stage, parentAgent, descriptor) {
    // Native Archive hides a monitored conversation until its next activity.
    // It does not disable the channel. Reopen before DSH's archive gate.
    if (stage.lane === 'character' && this.channelOf(stage.binding.scene_id))
      await this.ctx.workspaceRegistry.unarchiveSession(stage.session_id);
    // Not while its turn-end compaction runs: a stage of one of its tasks reaches here without waiting for it (begin).
    if (this.reopen.has(stage.session_id) && this.handles.has(stage.session_id) && this.idle(stage.session_id)
      && !this.turnEnds.running.has(stage.session_id)) {
      this.reopen.delete(stage.session_id);
      const stale = this.handles.get(stage.session_id);
      this.handles.delete(stage.session_id);
      this.retired.add(stale.agent);
      await stale.dispose();
      // Its finished action sessions close with it: a task's next stage opens one on the applied routes and tools.
      for (const [child, handle] of this.handedTo(stage.session_id)) {
        this.handles.delete(child);
        this.retired.add(handle.agent);
        await handle.dispose();
      }
    }
    const existing = this.ctx.agents.get(stage.session_id);
    // A role Agent is ready for a stage once its tools are registered (attachRole): the stage sets which it offers.
    // ADR-037 R2: DSH lists an Agent before its creation listeners run, so a stage can find her Agent before role.js
    // attached its tools: it attaches them here (once per Agent) and waits.
    if (existing) { if (stage.lane === 'character') await this.attachRole(existing); return existing; }
    const preset = PRESETS[stage.lane] ?? this.personas.get(this.config.persona).preset;
    const setup = async agentCtx => {
      await this.ctx.agentPresets.mount(agentCtx, preset);
      if (descriptor) agentCtx.on('agent/pre-step', async ({ agent }, next) => {
        if (!agent.session.snapshotEvents().some(event => event.type === 'subagent/descriptor'))
          agent.session.append('subagent/descriptor', descriptor);
        return next();
      });
    };
    // A job she sent to 高 opens on 高's options (its window and output limit); each request still picks (tierRoute).
    const high = stage.lane === 'executor' && stage.task?.tier === 'high' && !resting(this.highRest)
      && this.routeFor('actionHigh')?.provider;
    const route = high ? this.routeFor('actionHigh') : this.routeFor(routeOf(stage.lane));
    const options = nativeRoute(route && !high
      ? { ...route, reasoningEffort: this.effortFor(stage.lane, stage) ?? route.reasoningEffort } : route);
    const persisted = await this.ctx.sessionPersistence.stat(stage.session_id);
    // An errand's copy (errandSession): the conversation's window at its last completed turn (ADR-122), so the copy
    // makes the conversation's own request without holding its history.
    const copy = !persisted && stage.copy;
    const meta = { cwd: stage.binding.cwd, agentPreset: preset,
      ...(copy ? { parentSession: copy.from, isSeeded: true } : {}),
      ...(parentAgent ? { parentSession: parentAgent.id, origin: 'subagent',
        delegationDepth: (parentAgent.session.header.delegationDepth ?? 0) + 1 } : {}) };
    // DSH starts an empty conversation by its id and one with a history from its session data, which it then owns.
    const handle = persisted
      ? await this.ctx.agents.resume({ resumeSessionId: stage.session_id, agentOptions: options, setup })
      : copy ? await this.ctx.agents.createFromData(await this.ctx.sessionData.create(stage.session_id, meta,
        { seed: copy.seed, inheritedEventCount: copy.seed.length }), { agentOptions: options, setup })
        : await this.ctx.agents.create({ sessionId: stage.session_id, meta, agentOptions: options, setup });
    this.handles.set(stage.session_id, handle);
    // A line written between a tool call and its result before that was held (pairing.js) is emptied in place.
    if (stage.lane === 'character' && repair(handle.agent.session)) await this.ctx.sessions.flush(handle.agent.session);
    if (!parentAgent) {
      const workspace = await this.ctx.workspaceRegistry.create(stage.binding.cwd,
        this.channelOf(stage.binding.scene_id)?.title ?? 'Local');
      await workspace.attachSession(stage.session_id);
    }
    if (copy) {
      // Named apart from the conversation it copies, in the language of the Web UI.
      const title = copy.title;
      const errand = this.uiTitles?.errand ?? 'Errand';
      handle.agent.session.append('session/title', { title: title ? title + ' · ' + errand : errand,
        source: { kind: 'user' }, messageSeqs: [] });
      await this.ctx.sessions.flush(handle.agent.session);
    }
    if (!persisted && stage.lane === 'executor') {
      // Child Agents are owned by native subagent routing; the top-level
      // session command controller deliberately refuses to acquire them.
      handle.agent.session.append('session/title', { title: stage.title ?? stage.task?.title ?? stage.binding.task_id,
        source: { kind: 'user' }, messageSeqs: [] });
      await this.ctx.sessions.flush(handle.agent.session);
    }
    await this.roleTools.get(handle.agent)?.ready;
    return handle.agent;
  }

  /** Held platform lines were written into their conversation (pairing.js release): acknowledge their receipts once
   * the conversation is durable. A stop before that leaves them unacknowledged, so the next start projects them again. */
  written(session, receipts) {
    const worker = this.worker;
    (async () => {
      await this.ctx.sessions.flush(session);
      for (const input_id of receipts) await worker.call('channel_input.ack', { input_id, session_id: session.id });
    })().catch(error => this.ctx.logger.warn('Asuna: held lines written but not acknowledged: ' + String(error)));
  }

  /** ADR-094: compact her conversation at the end of its turn when it has reached her character preset's
   * `turnEndRatio` of the window, keeping that whole turn as it is (compaction.js `TurnEnds`, the engine's
   * `compactTurnEnd`): the next turn reads the checkpoint and her last turn. A conversation with a stage of its own
   * running, queued or starting is left for its next turn's end; her next stage there waits for a running one. */
  async turnEnd(agent) {
    const id = agent.session.id;
    await this.turnEnds.run({ agent, engine: this.ctx.get('agentPresets')?.serviceFor(agent, 'compaction'),
      meter: this.ctx.get('tokenMeter'), idle: () => this.ownIdle(id) });
  }

  /** ADR-049: condense one of her conversations now, on her own earlier choice; the worker picks the quiet moment.
   * Never during a turn there. It runs DSH's own `/compact` for that session through the commands service, as the
   * Web UI does: the compaction service lives in each agent's scope (her character preset), not on this plugin's, and
   * the session's log shows the command and its result. */
  async compactSession({ session_id: id, scene_id: scene, cwd }) {
    const commands = this.ctx.get('commands');
    if (!commands) return { compacted: false, reason: 'no_commands_service' };
    if (this.states.get(id)?.current) return { compacted: false, reason: 'busy' };
    try {
      const agent = this.ctx.agents.get(id)
        ?? await this.ensureAgent({ lane: 'character', session_id: id, binding: { scene_id: scene, cwd } });
      const done = await commands.execute(agent, '/compact', [], new AbortController().signal);
      if (!done) return { compacted: false, reason: 'no_compact_command' };
      const { kind, text = '' } = done.result;
      if (kind !== 'success') return { compacted: false, reason: text.slice(0, 200) || kind };
      const counted = /Compacted (\d+) history items \(~(\d+) tokens\)/.exec(text);
      return counted ? { compacted: true, items: Number(counted[1]), tokens: Number(counted[2]) }
        : { compacted: false, reason: 'nothing_to_compact' };
    } catch (error) {
      return { compacted: false, reason: String(error?.code ?? error?.message ?? error).slice(0, 200) };
    }
  }

  /** ADR-066: an errand's own session, a copy of the destination's conversation at its last completed turn, so the
   * model server resumes from that conversation's cached prefix (same system prompt, same tools). Not when that
   * conversation has no completed turn, is in a turn, or is so near its compaction threshold that the errand would
   * compact a copy that is thrown away: the errand then starts empty and the worker gives it the recent lines. */
  async errandSession({ session_id: id, source_session_id: from, scene_id: scene, cwd }) {
    if (this.ctx.agents.get(id) || await this.ctx.sessionPersistence.stat(id)) return { forked: true };
    if (this.states.get(from)?.current) return { forked: false, reason: 'busy' };
    if (!this.ctx.agents.get(from) && !await this.ctx.sessionPersistence.stat(from))
      return { forked: false, reason: 'no_conversation' };
    const source = this.ctx.agents.get(from)
      ?? await this.ensureAgent({ lane: 'character', session_id: from, binding: { scene_id: scene, cwd } });
    const events = source.session.snapshotEvents();
    const boundary = completedPrefix(events);
    if (boundary === undefined) return { forked: false, reason: 'no_completed_turn' };
    const window = windowSeed(this.ctx, source.session, this.price(), boundary);
    if (!window.same) return { forked: false, reason: 'window_differs' };
    const meter = this.ctx.get('tokenMeter');
    const engine = this.ctx.get('agentPresets')?.serviceFor(source, 'compaction');
    const spec = typeof engine?.pressure === 'function' ? await engine.pressure(source) : undefined;
    if (meter && spec && meter.measure(source.session).totalTokens + ERRAND_ROOM > spec.threshold)
      return { forked: false, reason: 'near_compaction' };
    await this.ensureAgent({ lane: 'character', session_id: id, binding: { scene_id: scene, cwd },
      copy: { from, seed: window.seed, title: events.findLast(event => event.type === 'session/title')?.data?.title } });
    // A copy DSH would not read back is not used: it is retired, and the errand starts empty as when none is made.
    try { await readsBack(this.ctx, id); } catch {
      this.retireErrand(id);
      return { forked: false, reason: 'copy_unreadable' };
    }
    return { forked: true };
  }

  /** An errand's turn ended: its copy leaves the session list (archived) and memory once it is idle. */
  retireErrand(id) {
    (async () => {
      const handle = this.handles.get(id);
      await handle?.agent?.whenIdle();
      await this.ctx.workspaceRegistry.archiveSession(id);
      if (handle && this.handles.get(id) === handle && this.idle(id)) {
        this.handles.delete(id);
        this.retired.add(handle.agent);
        this.states.delete(id);
        await handle.dispose();
      }
    })().catch(error => this.ctx.logger.warn('Asuna: the errand session ' + id + ' stays in the list: ' + String(error)));
  }

  /** ADR-049's size floor: how long one of her conversations is now, in DSH's own measure (the one its compaction
   * threshold uses), and the floor its character preset's compaction engine sets (compaction.js `floorTokens`). */
  async conversationSize({ session_id: id, scene_id: scene, cwd }) {
    const meter = this.ctx.get('tokenMeter');
    if (!meter) return { reason: 'no_token_meter' };
    const agent = this.ctx.agents.get(id)
      ?? await this.ensureAgent({ lane: 'character', session_id: id, binding: { scene_id: scene, cwd } });
    const engine = this.ctx.get('agentPresets')?.serviceFor(agent, 'compaction');
    const floor = typeof engine?.floorTokens === 'function' ? await engine.floorTokens(agent) : undefined;
    if (!floor) return { reason: 'no_floor' };
    return { tokens: meter.measure(agent.session).totalTokens, floor };
  }

  result(stage, sessionId, last, finishReason) {
    // How long the conversation was on this request, for words about its size (ADR-049); never shown as a number.
    const usage = last.data.usage ?? {};
    const promptTokens = (usage.inputTokens ?? 0) + (usage.cacheReadTokens ?? 0) + (usage.cacheWriteTokens ?? 0);
    return {
      content: textOf(last.data.message), finish_reason: finishReason,
      ...(promptTokens ? { prompt_tokens: promptTokens } : {}),
      tool_calls: last.data.message.content.filter(x => x.type === 'tool-call'),
      reasoning: last.data.message.content.filter(x => x.type === 'reasoning').map(x => x.text).join(''),
      thinking: thinkingOf(last.data.message),          // ADR-099: a turn that made no call is captured from it
      receipt: stage.token, request_refs: [sessionId + ':' + last.seq],
      ...(stage.delivery ? { delivery: stage.delivery } : {}),
    };
  }

  workerFailed(error) {
    this.lifecycle.state = 'failed'; this.lifecycle.error = String(error);
    this.workerExited = true;           // the lease its worker leaves behind is not a Host stop (ADR-101)
    this.downNow(exitCause(error));
    for (const [id, state] of this.states) {
      state.waiter?.reject(error); state.waiter = null;
      if (state.current) this.ctx.agents.get(id)?.cancel({ kind: 'user' });
      state.current = null; state.admitted = null; state.claimed = []; state.queue = [];
    }
    // A worker that exits is started again, further apart while it keeps failing (the delays of a failed start); a
    // start that succeeds clears the count. A start that fails reports itself and is tried again (startAgain).
    if (!this.unloaded && !this.restarting) {
      const delay = START_RETRY_SECONDS[Math.min(this.startFailures, START_RETRY_SECONDS.length - 1)];
      this.startFailures++;
      clearTimeout(this.restartTimer);
      this.restartTimer = setTimeout(() => this.restart('worker failed: ' + String(error))
        .catch(e => this.ctx.logger.warn('Asuna worker restart failed: %s', String(e))), delay * 1000);
      this.restartTimer.unref?.();
    }
  }

  /** Every in-place restart says why: in the status (lifecycle.history) and in a durable log beside the worker's
   * data (the Host's console is kept only under the supervisor, restart/host.log, and only its newest part). One
   * restart at a time: a second caller gets the restart already under way (set before anything is awaited). Each one
   * but a failed worker's is kept to tell her afterwards (restart-tell.js, ADR-113), with `told`: what held it before
   * the worker asked for it (`held`) and whether the request said (`held_sent`); a restart of the plugin's own was
   * held by nothing. A request queued meanwhile runs next, with its own reason, or `again` when it had none. */
  async restart(reason = 'unspecified', told = { held: null, held_sent: true }) {
    if (this.restarting) return this.restarting;
    const entry = { at: new Date().toISOString(), reason: String(reason).slice(0, 500) };
    const run = this.restarting = Promise.resolve().then(async () => {
      this.lifecycle.history = [...(this.lifecycle.history ?? []), entry].slice(-10);
      this.ctx.logger.warn('Asuna worker restart: ' + entry.reason);
      const cause = causeOf(entry.reason);
      const kept = cause !== null && this.tellFile(dataRoot => asked(dataRoot,
        { at: entry.at, cause, held: told?.held ?? null, held_sent: told?.held_sent !== false }, this.warnLine));
      await this.tellFile(dataRoot => appendLog(dataRoot, entry, this.warnLine));
      this.lifecycle.state = 'restarting'; this.lifecycle.restarts++;
      for (const [id, state] of this.states) {
        if (state.current) this.ctx.agents.get(id)?.cancel({ kind: 'user' });
        state.waiter?.reject(new Error('Asuna worker restarting'));
        state.current = null; state.waiter = null; state.queue = []; state.claimed = []; state.admitted = null;
      }
      try {
        if (this.worker) { this.worker.onFailure = null; await this.worker.dispose(); }
        this.initializing = null;
        await this.ready(kept ? entry.at : null);
      } catch (error) {
        // Its start failed: the outage records it (worker-down.json), so it is not told as a restart too.
        if (kept) this.tellFile(dataRoot => startFailed(dataRoot, entry.at, this.warnLine));
        throw error;
      }
    });
    let again = null;
    try { await run; again = this.restartAgain; }
    finally { this.restarting = null; this.restartAgain = null; }   // consumed whatever happened: never left behind
    if (again) await this.restart(again.reason ?? 'a restart requested during the last one', again.told);
  }

  /** The tools a stage lists: her conversation's (role_tools.toolbox; the worker refuses one the turn may not use)
   *  or the action task's grant. */
  exposed(lane, sessionId) {
    const state = this.state(sessionId);
    return lane === 'executor' ? state.allowed : lane === 'character' ? new Set(state.current?.tools ?? []) : new Set();
  }

  /** Whether a call in this session is an outside conversation's or an outside task's (ADR-135 D8). */
  outside(lane, sessionId) {
    const state = this.state(sessionId);
    return lane === 'character' ? state.current?.outside === true : lane === 'executor' && state.outside === true;
  }

  /** The guard's door in the plugin (ADR-135 D8), around every call of her lane and the action lane: a call the step
   *  does not offer, in an outside conversation or task, is asked of the worker, which decides and records it; a
   *  denial the worker returned for a call that ran its body, or a local address an outside task's fetch reached, comes
   *  back as the plain sentence, unprefixed. Everything else is the call as it ran. */
  async door(lane, exec, run) {
    if (lane !== 'character' && lane !== 'executor') return run();
    const sessionId = exec.agent.session.id;
    const state = this.state(sessionId);
    const offered = this.exposed(lane, sessionId)?.has(exec.name)
      || (lane === 'character' && this.exposed(lane, sessionId)?.has(this.roleAliases?.[exec.name]));
    if (!offered && this.outside(lane, sessionId)) {
      const reply = await toolReply(() => this.worker.call(lane === 'character' ? 'role_tool' : 'tool', {
        session_id: sessionId, operation: state.current?.token, call_id: exec.callId, tool: exec.name,
        args: exec.arguments }));
      return notDone(typeof reply?.denied === 'string' ? reply.denied : NOT_DONE);
    }
    const result = await run();
    const denied = state.denied?.get(exec.callId);
    if (denied !== undefined) { state.denied.delete(exec.callId); return notDone(denied); }
    if (lane === 'executor' && state.outside === true && result?.isError
        && (result.content ?? []).some(block => block.type === 'text' && block.text.includes(LAN_REFUSED))) {
      const reply = await toolReply(() => this.worker.call('guard.task', { session_id: sessionId,
        operation: state.current?.token, tool: exec.name, rule: 'address' }));
      return notDone(reply?.sentence ?? NOT_DONE);
    }
    if (lane === 'executor' && state.outside !== true && state.networkRefused && result?.isError
        && (result.content ?? []).some(block => block.type === 'text' && block.text.includes(state.networkRefused))) {
      this.barred(sessionId, exec.name, 'local_network');      // the table's local_network row, in the binding's words
    }
    return result;
  }

  /** A refusal by the access table that the plugin made where it runs (a tool the task was not given for its origin,
   *  a local address its fetch reached): recorded by the worker for her review (access.record), never waited on and
   *  never a failure of the call it is about. */
  barred(sessionId, tool, rule) {
    const state = this.state(sessionId);
    try {
      Promise.resolve(this.worker.call('guard.task', { session_id: sessionId, operation: state.current?.token, tool, rule }))
        .catch(() => {});
    } catch { /* recording never fails the call */ }
  }

  /** A denial the worker returned for a call whose body ran: kept for the door, which returns it as it is. */
  deny(sessionId, callId, text) {
    const state = this.state(sessionId);
    (state.denied ??= new Map()).set(callId, text);
    return new Error(text);
  }

  attachPreset(scope, lane) {
    // DSH 0.2 mounts a standing preset once and routes each member Agent's
    // events through it. Keep registrations here and state on session IDs.
    if (lane === 'character') scope.tools.restrict({ allow: [] });
    scope.tools.guard(exec => {
      const exposed = this.exposed(lane, exec.agent.session.id) ?? new Set();
      if (exposed.has(exec.name)) {
        // Her arguments are checked here, in her words, before DSH's own validation would answer in English (ADR-076 R3).
        const spec = lane === 'character' ? this.state(exec.agent.session.id).specs?.[exec.name] : undefined;
        return spec ? argsRefusal(exec.name, spec, exec.arguments) : undefined;
      }
      // An old name of hers runs where the tool it was merged into is listed (role_tools.RENAMED).
      if (lane === 'character' && exposed.has(this.roleAliases?.[exec.name])) return undefined;
      // An outside conversation's or task's call goes on to the tools/execute door below, where the worker decides
      // and records it (ADR-135 D8). At home: what is usable here, and the action brain: the broker's own sentence for
      // this tool (ADR-053), so both layers say the same.
      if (this.outside(lane, exec.agent.session.id)) return undefined;
      const usable = [...exposed].join('、') || '（没有）';
      if (lane === 'character') return `这个对话里没有 ${exec.name} 这个工具；有的是：${usable}。用其中一个，或者不用工具接着说。`;
      const refusal = this.state(exec.agent.session.id).refusals?.[exec.name];
      if (refusal?.startsWith('ACCESS_DENIED_')) this.barred(exec.agent.session.id, exec.name, 'table');
      return refusal
        ?? `CAPABILITY_DENIED: 这个任务没有 ${exec.name}：这件任务交的时候没给它。不是参数的问题，重试也一样：要用它就在报告里写明，回到对话时在给它的地方另交一件。`;
    });
    scope.on('tools/pre-execute', async (exec, next) => {
      exec.signal.throwIfAborted();
      await toolReply(() => this.worker.call('session', { session_id: exec.agent.session.id }));
      if (lane === 'executor') {
        const stage = this.state(exec.agent.session.id).current;
        const admission = await toolReply(() => this.worker.call('stage.valid', {
          token: stage?.token, session_id: exec.agent.session.id,
        }));
        if (admission.valid !== true) throw new Error('ASUNA_ACTION_STAGE_SUPPRESSED: 这一步所属的任务已经结束、被取消或被接替，'
          + '这次调用没有执行——不是参数的问题；重试也一样：别再调用工具，直接结束这一步');
        exec.signal.throwIfAborted();
      }
      return next();
    });
    // Where a tool body's web_fetch may go (fetch.js, ADR-116): DSH runs the body as the last step of this waterfall
    // (dsh-tools ToolRuntime: `tools/execute` ending in dispatchToolBody), so the scope set here is the one the fetch
    // reads. The action lane: its task's recorded network; every other lane: public, never an inherited scope.
    scope.on('tools/execute', (exec, next) => this.door(lane, exec, () => withNetwork(
      lane === 'executor' ? this.state(exec.agent.session.id).network : 'public', next,
      lane === 'executor' ? this.state(exec.agent.session.id).networkRefused : undefined)));
    scope.systemPrompt.section({ name: PERSONA_PREFIX_SECTION,
      order: scope.systemPrompt.getSectionOrder('DEPLOYMENT_PERSONA_PREFIX'),
      interpolate: false, text: ({ agent }) => agent ? this.state(agent.session.id).system : '' });
    // A role session's system prompt is exactly the worker render (ADR-009 D-1):
    // no harness identity, no runtime-context snapshot. The render for a Web
    // turn is only known inside the assemble waterfall below (after the worker
    // admits the claimed input), so it is enforced there as the sole section;
    // a `complete` section's text is resolved before the waterfall runs.
    // Every other lane is her too (or her internal machinery): none carries the harness identity or the
    // host's runtime snapshot (checkout path, Web GUI); deployment details stay in diagnostics (AGENTS.md).
    scope.systemPrompt.suppressRuntimeContext();
    withoutWorkingDirectory(scope.systemPrompt, lane);
    scope.systemPrompt.section({ name: 'harness:identity',
      order: scope.systemPrompt.getSectionOrder('HARNESS_IDENTITY'), text: '' });
    // DSH's text for a developer using it (its checkout, its Web GUI, its `present` file cards) suits the action
    // brain, a coding agent, which keeps it; her gate and her summaries have no use for it. DSH registers these
    // outside the runtime context, so each is blanked by name there.
    if (lane !== 'executor') for (const [name, order] of DSH_DEVELOPER_SECTIONS)
      scope.systemPrompt.section({ name, order: scope.systemPrompt.getSectionOrder(order), text: '' });
    // Steer into her running turn waits as the next turn instead of failing it (steer.js).
    if (lane === 'character') scope.on('agent/inbox/inserted', ({ agent, message }) => {
      if (!agent) return;
      queueMicrotask(() => holdSteeredInput(agent, message));
    });
    // A platform line that waited for the conversation's first turn (navigation.js) is history, not local input.
    scope.on('agent/inbox/claimed', ({ agent, message }) => {
      if (message.source.kind === 'user' && !message.source.channel) this.state(agent.session.id).claimed.push(message);
      // Her message reached the running action session at a step: no extra round for it (tasks.py).
      if (lane === 'executor' && message.source.kind === 'asuna' && message.source.message_id)
        this.worker?.call('action_message.delivered', { message_id: message.source.message_id })
          .catch(error => this.ctx.logger.warn(`action_message.delivered: ${error}`));
    });
    // DSH fixes a step's tools when it claims the step's input, then assembles, then runs pre-step. Claimed input is
    // admitted here (admit), so the first request has its actual persona. Its tools are the conversation's standing
    // set (offerTools); a stage admitted with them that lists others gets its own from the next step (mismatch).
    scope.on('system-prompt/assemble', async (_assembly, { agent, signal, toolStep }, next) => {
      if (!agent) return next();
      const state = this.state(agent.session.id);
      // ADR-037 R2: a stage's tools are set only on her registered tools, and the standing set never lands after them.
      if (lane === 'character') await this.attachRole(agent);
      await this.admit(lane, scope, agent, signal);
      if (lane === 'character' && state.admitted?.kind === 'stage') this.mismatch(agent, state.admitted, toolStep);
      const assembly = await next();
      return { ...assembly,
        sections: lane === 'character'
          ? [{ name: PERSONA_PREFIX_SECTION, order: scope.systemPrompt.getSectionOrder('DEPLOYMENT_PERSONA_PREFIX'),
            text: state.system, interpolate: false }]
          : assembly.sections.map(section =>
            section.name === PERSONA_PREFIX_SECTION ? { ...section, text: state.system } : section) };
    });
    // Route selection only. All model-visible material uses the durable inbox.
    scope.on('agent/request', async ({ agent, turn, step }, next) => {
      const request = await next();
      const stage = this.state(agent.session.id).current;
      if (lane === 'executor') {
        const admission = await this.worker.call('stage.valid', { token: stage?.token, session_id: agent.id });
        if (admission.valid !== true) throw new Error('ASUNA_ACTION_STAGE_SUPPRESSED');
      }
      // Business attribution only. DSH still owns the request, stream, tools,
      // process folding and assistant body. Every tool-followup step retains
      // its actual lane, even when both lanes use the same model.
      if (stage) agent.session.append('asuna/stage', { turn, step,
        operation: stage.token, lane: stage.lane, phase: stage.phase });
      // DSH fixes this step's provider, model and level when it prepares the step, and refuses others: the stage's
      // route was selected before its turn (selectRoute). One known only now (a stage admitted with its input, 高
      // after a fall) goes on the step's own and is selected for the next step.
      const route = nativeRoute(this.requestRoute(agent, lane, stage));
      if (!sameSelection(route, request)) { selectFor(agent, route); return request; }
      return nativeRoute({ ...request, ...route });
    });
    scope.on('agent/pre-step', async ({ agent }, next) => {
      const state = this.state(agent.session.id);
      release(this, agent.session);                 // lines held while her last step ran: after its result
      const decision = await next();
      if (decision.kind !== 'enter') return decision;
      const stage = state.admitted; state.admitted = null;
      if (stage && stage.kind !== 'stage') return { kind: 'reject' };
      let messages = decision.messages;
      // ADR-127 S3: her Web messages handed to the worker by a turn that did not carry them come first in the first
      // step whose stage answers a Web input of hers (admitted with her input, or started on its own: state.current).
      const answer = stage ?? state.current;
      if (lane === 'character' && state.handed.size && answer?.inputs?.length) {
        const back = [...state.handed.values()]; state.handed.clear();
        agent.session.append('asuna/input-returned', { operation: answer.token, messages: back.length });
        messages = [...back, ...messages];
      }
      // Her notice comes last, composed with what this step adds before it (the line it answers among them).
      if (stage) messages = [...messages, this.message(stage, agent.session, messages)];
      // ADR-137 D2: a group turn's pictures come in a message of their own, after the lines and before her notice.
      const at = lane === 'character' && answer?.pictures?.length ? messages.findIndex(message =>
        message.source?.kind === 'asuna' && message.source.form === 'notice'
        && message.source.operation === answer.token && message.source.phase === answer.phase) : -1;
      const pictures = at >= 0 ? await picturesMessage(scope.reflect.get('attachments'), answer) : null;
      if (pictures) messages = [...messages.slice(0, at), pictures, ...messages.slice(at)];
      // ADR-137 D1: the rows a notice drawn in the intake no longer carries, as lines in their own message before it
      // (and before its pictures).
      const lines = lane === 'character' ? state.lines : null;
      if (lines?.message) {
        const notice = messages.findIndex(message => message.source?.kind === 'asuna' && message.source.form === 'notice'
          && message.source.operation === lines.operation && message.source.phase === lines.phase);
        if (notice >= 0) {
          const before = pictures && messages[notice - 1] === pictures ? notice - 1 : notice;
          messages = [...messages.slice(0, before), lines.message, ...messages.slice(before)];
          state.lines = null;
        }
      }
      // A compaction (this step's, or one since her notice) may have taken copies it relies on: they come back here.
      const restored = lane === 'character' ? this.restored(agent.session, messages) : [];
      if (restored.length) messages = [...messages, ...restored];
      return messages === decision.messages ? decision : { ...decision, messages };
    });
    scope.on('agent/assistant-stream', ({ agent, frame }) => {
      const state = this.state(agent.session.id);
      if (frame.type === 'start') state.finish = null;
      if (frame.type === 'chunk' && frame.chunk.type === 'finish') state.finish = frame.chunk.reason.kind;
    });
    scope.on('agent/turn-stopping', async ({ agent, turn, signal }) => {
      const state = this.state(agent.session.id);
      if (release(this, agent.session)) await this.ctx.sessions.flush(agent.session);
      const stage = state.current;
      if (!stage) return;
      const events = agent.session.snapshotEvents();
      const last = events.filter(event => event.type === 'assistant/message' && event.data.turn === turn).at(-1);
      if (!last || last.data.interrupted) throw new Error('Native stage has no complete assistant output');
      const finishReason = state.finish === 'max-tokens' ? 'length' : 'stop';
      const view = lane === 'character' ? stageView(events, stage.token, turn) : {};
      agent.session.append('asuna/stage-result', { operation: stage.token,
        turn, step: last.data.step, lane: stage.lane, phase: stage.phase,
        assistant_seq: last.seq, finish_reason: finishReason });
      await this.ctx.sessions.flush(agent.session);
      // Her turn may continue with the program's note (a failed end-of-turn check): wait for the
      // worker's next stage, or its word that the episode finished.
      const waiting = lane === 'character' ? this.next(agent.session.id, signal) : null;
      state.current = null;
      await this.worker.call('result', { token: stage.token,
        result: { ...this.result(stage, agent.id, last, finishReason), ...view } });
      if (waiting) {
        const nextStage = await waiting;
        if (nextStage.error) throw new Error(nextStage.error);
        if (nextStage.kind === 'stage') {
          state.current = nextStage; state.system = systemOf(nextStage);
          this.selectRoute(agent, lane, nextStage);
          this.offerTools(agent, nextStage);
          agent.steer(this.message(nextStage, agent.session));
        }
      }
    });
    // ADR-075: a request on 高 that ended in an error DSH's own retries did not cure falls to the action route, once
    // and for the rest of the job; a failure of the line makes 高 rest. Runs after DSH's retry decided.
    // ADR-127 R1: on her lane a broken step is requested again once; on the action lane only when the fallback yields.
    if (lane === 'character') scope.on('agent/request-finish', failedOnly(async (payload, next) =>
      this.retryBroken(payload, await next())));
    if (lane === 'executor') scope.on('agent/request-finish', failedOnly(async (payload, next) => {
      const decision = await next();
      if (decision?.kind === 'retry' || !payload.agent) return decision;
      const state = this.state(payload.agent.session.id);
      const kind = state.onHigh ? failureClass(payload.failure?.code) : null;
      if (!kind) return this.retryBroken(payload, decision);
      const rest = restFor(kind, this.routeFor('actionHigh')?.idleMinutes);
      if (rest) this.restHigh(rest, payload.failure.code);
      this.fall(payload.agent, state.current?.task, kind, payload.failure.code);
      // Counted like R1's (one extra request per step, the fallback's and R1's together): R1 sees it and stays out.
      try {
        payload.agent.session.append('asuna/retry', { turn: payload.turn, step: payload.step, code: payload.failure.code,
          by: 'fallback' });
      } catch (error) { this.ctx.logger.warn('Asuna: the fallback\'s request was not recorded: ' + String(error)); }
      return { kind: 'retry' };
    }));
    scope.on('agent/error', ({ agent, error }) => {
      const state = this.state(agent.session.id);
      const stage = state.current; state.current = null; state.admitted = null; state.claimed = [];
      state.waiter?.reject(error); state.waiter = null;
      // Her conversation no longer fits even after DSH's overflow compaction: the worker continues it in a new
      // session carrying this one's last summary (ADR-028).
      const carry = lane === 'character' && overflowed(error)
        ? { summary: lastSummary(agent.session.snapshotEvents()) } : undefined;
      if (stage) this.worker?.call('result', { token: stage.token, error: failureText(agent.session, error),
        ...(carry ? { carry } : {}) })
        .catch(error => this.ctx.logger.warn(`result: ${error}`));
    });
    scope.on('agent/status', ({ agent, status }) => {
      if (this.retired.has(agent)) return;
      // The thread's entries that arrived during her turn are appended once she is idle (collab.js).
      if (lane === 'character' && status === 'idle')
        this.collab.flush(agent.session.id).catch(error => this.ctx.logger.warn(String(error)));
      const state = this.states.get(agent.session.id);
      // ADR-037 R1: a stage admitted in a step's assembly belongs to that step's pre-step; a turn stopped between the
      // two leaves it behind, and the next turn must not offer its tools or carry its notice.
      if (state && status === 'idle') state.admitted = null;
      if (state && status === 'idle' && state.current) {
        const stage = state.current; state.current = null;
        this.worker?.call('result', { token: stage.token, error: 'Native turn stopped before stage completion' })
          .catch(error => this.ctx.logger.warn(`result: ${error}`));
      }
      // ADR-094: her conversation is compacted at the end of its turn, once it is large enough; then a stage that
      // waited for the turn starts (ADR-127 S2).
      if (status !== 'idle') return;
      const ended = lane === 'character'
        ? this.turnEnd(agent).catch(error => this.ctx.logger.warn('Asuna compaction: turn end of ' + agent.session.id + ': ' + String(error)))
        : Promise.resolve();
      ended.then(() => lane === 'character' ? this.rotateIfLong(agent) : undefined).then(() => this.resume(agent))
        .catch(error => this.ctx.logger.warn('Asuna: a waiting stage of ' + agent.session.id + ' did not start: ' + String(error)));
    });
    scope.on('agent/disposed', ({ agent }) => this.disposed(agent));
  }

  /** A role turn's claimed input, admitted once per step, in the step's assembly: the worker answers with the stage (its
   * persona and its tools). A call made while one admission runs waits for it. */
  async admit(lane, scope, agent, signal) {
    const id = agent.session.id;
    const running = this.admitFor?.get(id);
    if (running) return running;
    const state = this.state(id);
    const work = (async () => {
      await this.ready();
      if (!state.claimed.length) return;
      if (lane !== 'character') throw new Error('Action sessions accept only their bound task');
      if (state.current) throw new Error('Asuna role input arrived during an unfinished stage');
      const humans = state.claimed.splice(0);
      // DSH's attachment store when the host provides one (read without making it a requirement of the role).
      const attachments = scope.reflect.get('attachments');
      const images = attachments ? await imagesOf(attachments, humans, signal) : [];
      const waiting = this.next(id, signal, humans.map(x => x.id));
      // Observe both failures immediately; the signal also releases waiting.
      const given = this.worker.call('input', { session_id: id, cwd: agent.session.header.cwd,
        message_ids: humans.map(x => x.id), text: humans.map(textOf).join('\n'),
        ...(images.length ? { images } : {}) });
      // ADR-127 S3: messages the worker has and this turn does not carry (it stepped aside, or its wait ended without
      // an answer: a stop, a worker restart) come with the next stage that answers a Web input of hers (pre-step).
      const keep = () => { for (const message of humans) state.handed.set(message.id, message); };
      let stage;
      try { [, stage] = await Promise.all([given, waiting]); } catch (error) {
        if (await given.then(() => true, () => false)) keep();
        throw error;
      }
      if (stage.kind === 'step-aside') {
        keep();
        agent.session.append('asuna/input-stepped-aside', { operation: stage.operation, messages: state.handed.size });
        state.admitted = stage;
        return;
      }
      // Answered by no stage (an error, the worker's word that no turn follows): the worker has them, so they are
      // kept for its next answer rather than lost with this turn's refused step.
      if (stage.kind !== 'stage') keep();
      if (stage.error) throw new Error(stage.error);
      state.admitted = stage;
      if (stage.kind === 'stage') { state.current = stage; state.system = systemOf(stage); }
    })();
    this.admitFor = this.admitFor ?? new Map();
    this.admitFor.set(id, work);
    try { return await work; } finally { if (this.admitFor.get(id) === work) this.admitFor.delete(id); }
  }

  /** ADR-037 T1: the tools her Agent's steps offer from the next one on: the stage's (what exposed() reads). The set
   * stands until the next stage sets its own, so a step DSH starts before its stage is known (a Web message of hers)
   * offers the conversation's last set. DSH fixes a step's tools when it claims the step's input. */
  offerTools(agent, stage) {
    const registry = this.roleTools.get(agent)?.registry;
    if (!registry) return;
    registry.set(agent, (stage?.tools ?? []).filter(name => registry.get(name) !== undefined));
  }

  /** ADR-037 T1: a stage admitted with her Web input whose tools are not the ones its first step offers (the standing
   * set): its own apply from the next step, and the difference is recorded once (`asuna/tools-differ`: what the step
   * offered beyond the stage's list, `extra`, and what the list has that the step did not offer, `missing`). A call in
   * that step to a tool outside the list meets the guard as any unlisted call does. */
  mismatch(agent, stage, toolStep) {
    const registry = this.roleTools.get(agent)?.registry;
    if (!registry || !toolStep) return;
    const offered = new Set(toolStep.declarations.map(tool => tool.name));
    const listed = new Set((stage.tools ?? []).filter(name => registry.get(name) !== undefined));
    const extra = [...offered].filter(name => !listed.has(name));
    const missing = [...listed].filter(name => !offered.has(name));
    if (!extra.length && !missing.length) return;
    this.offerTools(agent, stage);
    agent.session.append('asuna/tools-differ', { operation: stage.token, extra, missing });
  }

  /** Her mind's tools in a role session (ADR-011 §5.1), in one registry of this Agent's own: each step offers the
   * ones its stage set (offerTools), and the ones its conversation lists until a first stage sets its own. The Agent
   * takes her character route when it is created or reopened, so its first step never resolves DSH's default. Once per
   * Agent: a later call (a stage, a step's assembly) waits for the same registration. */
  attachRole(agent) {
    const known = this.roleTools.get(agent);
    if (known) return known.ready;
    const scope = agent.ctx;
    this.selectRoute(agent, 'character', null);
    const registry = new AgentToolRegistry();
    const ready = (async () => {
      await this.ready();
      // Her tools as this conversation shows them (ADR-079 §9.7): what its channel's adapter declared, fixed for the
      // session. ADR-137 D1: this plugin draws the intake; a worker with the same table gives the tools as the intake
      // has them.
      const specs = await this.worker.call('role_tool_specs', { session_id: agent.session.id, intake: INTAKE_VERSION });
      // Kept for the guard: a call's arguments are checked against this session's own definitions (tool-args.js).
      this.state(agent.session.id).specs = Object.fromEntries((specs ?? []).map(spec => [spec.name, spec]));
      for (const spec of specs ?? []) registry.register(defineTool({ ...spec,
        output: { schema: { type: 'json' }, render: asunaRender },
        execute: async (args, exec) => {
          exec.signal.throwIfAborted();
          const operation = this.state(agent.session.id).current?.token;
          const thinking = firstThinking(agent.session, this.state(agent.session.id), operation, exec.callId);
          const reply = await toolReply(() => this.worker.call('role_tool', {
            session_id: agent.session.id, operation, call_id: exec.callId, tool: spec.name, args,
            ...(thinking ? { thinking } : {}) }));
          if (typeof reply.denied === 'string') throw this.deny(agent.session.id, exec.callId, reply.denied);
          // A refusal is hers to correct in this turn: the tool error says what to do instead.
          if (reply.refused) throw new Error(reply.refused);
          if (reply.conclude) exec.concludeTurn();
          // An answer she reads that the conversation still shows is named, not sent again (ADR-061).
          if (spec.name === 'ask') return withoutVisibleAnswers(reply.value, visibleCarried(agent.session));
          // read_image is the action brain's tool, shared: its bytes become an attachment she sees this turn.
          return attachImage({ attachments: scope.reflect.get('attachments') }, reply.value);
        },
      }));
      // Until a stage sets its own, its steps offer the tools its conversation lists now (the worker's); a session the
      // worker has no record of, every one of them.
      const standing = await this.worker.call('role_tools_standing', { session_id: agent.session.id });
      const names = Array.isArray(standing) ? standing : (specs ?? []).map(spec => spec.name);
      registry.set(agent, names.filter(name => registry.get(name) !== undefined));
      // Included once its definitions are registered, so a name the scope already offers fails here.
      scope.tools.include(registry);
      return registry;
    })();
    // Known at once, so the stage that opened this Agent waits for its tools (openAgent).
    this.roleTools.set(agent, { registry, ready });
    return ready;
  }

  async attachAction(agent, attachments) {
    const scope = agent.ctx;
    await this.ready();
    const binding = await this.worker.call('session', { session_id: agent.session.id });
    if (binding.lane !== 'executor') throw new Error('Invalid action binding');
    const allowed = new Set(binding.allowed_capabilities);
    this.state(agent.session.id).allowed = allowed;
    this.state(agent.session.id).refusals = binding.capability_refusals ?? {};
    // Where its web_fetch may go, and the words a local address is refused with: the binding's, by the access table
    // for the task's origin (fetch.js; an older worker sends no words).
    this.state(agent.session.id).network = binding.network === 'any' ? 'any' : 'public';
    this.state(agent.session.id).networkRefused = typeof binding.network_refused === 'string' ? binding.network_refused : undefined;
    this.state(agent.session.id).outside = binding.outside === true;     // ADR-135 D8: its refusals are the plain sentence
    // Restrictions filter inherited/global tools; each granted tool below is
    // registered in this action scope. Do not pass scoped names as globals.
    scope.tools.restrict({ allow: [] });
    if (allowed.has('todo_write')) await scope.plugin(todoTool, { allowParallelInProgress: true });
    // web_fetch is DSH's tool with `save` (fetch.js, ADR-120 D2): a save's bytes go to the worker beside the call's
    // arguments (`body`, base64 in the one line; never in the call's record), which writes and registers them.
    // web_search is DSH's tool with a `detail` choice and 10 sources (search.js, ADR-026).
    if (allowed.has('web_fetch')) registerWebFetch(scope, { web: () => this.web, fetcher: () => this.fetcher,
      save: async (exec, args, body) => {
        const value = await toolReply(() => this.worker.call('tool', { session_id: agent.session.id,
          operation: this.state(agent.session.id).current?.token, call_id: exec.callId, tool: 'web_fetch', args, body }));
        if (value?.asuna_guard === true) throw this.deny(agent.session.id, exec.callId, value.denied);
        return value;
      } });
    if (allowed.has('web_search')) registerWebSearch(scope, { fetchEnabled: allowed.has('web_fetch'), web: () => this.web,
      zone: { timezone: binding.timezone ?? null, utc_offset_minutes: binding.utc_offset_minutes } });
    if (allowed.has('skill') && binding.skill_directories?.length) {
      const skills = scope.isolate('skills');
      await skills.plugin(SkillService, {});
      await skills.plugin(skillFilesystem, { includeDefaultRoots: false,
        customSkillDirs: binding.skill_directories, watchFollowSymlinks: false });
      await skills.plugin(skillTool, {});
    }
    for (const spec of this.specs.filter(spec => allowed.has(spec.name))) {
      scope.tools.register(defineTool({ ...spec,
        output: { schema: { type: 'json' }, render: asunaRender },
        execute: async (args, exec) => {
          exec.signal.throwIfAborted();
          const operation = this.state(agent.session.id).current?.token;
          if (spec.name === 'read_file') {
            const spill = await readSpill(this.ctx.get('spillStore'), agent.session.id, args);
            if (spill) return spill;
          }
          // The action plugin owns the declared attachment injection. An
          // Agent's context does not inherit that plugin's service grants.
          const value = await toolReply(() => this.worker.call('tool', {
            session_id: agent.session.id, operation, call_id: exec.callId, tool: spec.name, args,
          }));
          if (value?.asuna_guard === true) throw this.deny(agent.session.id, exec.callId, value.denied);
          return attachImage({ attachments }, value);
        },
      }));
    }
  }

  async dispose() {
    this.unloaded = true;           // not `disposed`: that name is the agent-disposal handler, disposed(agent)
    this.roots.flush();
    this.releaseProbe?.();
    clearTimeout(this.restartTimer);
    clearTimeout(this.startTimer);
    clearTimeout(this.handOverTimer);
    if (this.worker) this.worker.onFailure = null;
    await this.worker?.dispose();
    await this.children.dispose();
    for (const handle of this.handles.values()) await handle.dispose();
    this.handles.clear();
  }
}

export function apply(ctx, config = {}) {
  // A conversation written while it is not loaded is checkpointed through the fork's projection cache (ICD SES-4).
  if (typeof ctx.sessionProjectionCache.writeData !== 'function')
    throw new Error('DSH_PATCHES_NOT_INSTALLED: the patched DSH packages are required; build them with'
      + ' `node tools/build_dsh_inline.mjs --source <checkout>` (tools/dsh-inline/README.md) and install the profile again');
  const core = new CognitionCore(ctx, config);
  ctx.provide('asuna', core);
  // ADR-122: every long garbage-collection pause of her Host is a line in its log, until the plugin unloads.
  ctx.effect(() => watchGcPauses(ctx.logger));
  ctx.effect(() => watchHeld(ctx));
  const activateRecovery = async value => {
    const status = core.lifecycle.state === 'ready' ? await core.worker.call('status') : null;
    if (status?.active_role || status?.active_task || status?.calls_in_flight || status?.queued_inputs || status?.queued_tasks)
      return { ...value, activation_note: 'Business work is active; apply saved settings when idle to load the selected artifact.' };
    await core.restart('recovery activated ' + value.project);
    return (await ctx.asunaFloor.selected()).projects[value.project];
  };
  ctx.asunaFloor.activateRecovery = activateRecovery;
  new AsunaApi(ctx, core);
  // Her web_search tries the configured backends in order (ADR-026); the profile pins this provider on ctx.web.
  applySearch(ctx, core);
  // web_fetch reads whole pages and drops what is not content before DSH converts them (ADR-026 §6), and saves an
  // address's bytes on the same provider (ADR-120 D2).
  applyFetch(ctx, core);
  // ADR-012 §8: /heartbeat gives her one heartbeat now, through DSH's own command surface (no model message),
  // and says when the next scheduled one is due. Her rhythm stays program-owned; this only knocks early.
  ctx.inject(['commands'], child => child.effect(() => child.commands.register({
    name: 'heartbeat',
    description: 'Give her one heartbeat now (her own moment at home); shows when the next one is due',
    handler: async ({ rawInput }) => {
      if (String(rawInput ?? '').trim()) return { kind: 'error', text: 'Usage: /heartbeat (no arguments)' };
      if (core.lifecycle.state !== 'ready') return { kind: 'error', text: 'Asuna is not ready yet: ' + core.lifecycle.state };
      const result = await core.worker.call('heartbeat_now', {});
      const next = result.next_at ? new Date(result.next_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) : null;
      if (result.state === 'ENQUEUED')
        return { kind: 'success', text: 'Heartbeat given: her inner time starts at home as soon as she is free.'
          + (next ? ' Next scheduled beat: ' + next + '.' : '') };
      if (result.state === 'OFF' || result.state === 'NO_SCHEDULE')
        return { kind: 'error', text: 'Her heartbeat is off (no heartbeat_target, or heartbeat.enabled is false).' };
      return { kind: 'error', text: 'The heartbeat was not given: ' + result.state };
    },
  })));
  ctx.inject(['settings'], child => child.effect(() => {
    const settings = child.settings;
    core.settings = settings;
    const release = settings.configure({ auto: false }, ctx.fiber);
    return () => { if (core.settings === settings) core.settings = null; return release(); };
  }));
  // Asuna's own log lines reach restart/host.log; the Host's logger alone keeps them in memory only (log-sink.js).
  ctx.logger.exporter(asunaLogExporter(text => process.stderr.write(text)));
  // A picture the model refuses becomes DSH's offload placeholder in that conversation, and the request is tried
  // once more, instead of ending her turn and every later one there (image-refusal.js).
  ctx.on('agent/request-finish', failedOnly(imageRefusalListener(text => ctx.logger.warn('Asuna: ' + text))));
  // A delivery to her scheduler session opens it through the plugin, which closes it when it moves on (schedule.js).
  ctx.on('schedule/resolve-agent', (sessionId, next) => core.schedules.resolve(sessionId, next));
  // Platform lines held while a compaction ran on their conversation join it as the compaction ends (pairing.js).
  releaseAtBoundary(core);
  // Her lanes' requests carry no local root of this computer: rewritten with the worker's table (roots.js, ADR-098).
  rootsAtTheModel(core);
  // A compaction summary is sent as its conversation's next request would be (compaction.js, ADR-094 §10.2).
  summaryAsNextRequest(core);
  ctx.effect(() => () => {
    if (ctx.asunaFloor.activateRecovery === activateRecovery) delete ctx.asunaFloor.activateRecovery;
    return core.dispose();
  });
}
