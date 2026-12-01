/**
 * The Host supervisor (ADR-034): the launcher stays as DSH's parent, restarts it when she asks or when it exits on
 * its own, and brings it back down a fallback ladder when a start fails. "Back" means the worker wrote
 * runtime.ready, not that the page answers.
 *
 * Files, in <data>/restart/ (ASUNA_DATA_ROOT, else .runtime):
 *   request.json  written by the worker when her restart is due (asuna/restarts.py); taken and removed here
 *   last.json     the record of the latest start: the launcher's own, her restart, or one after a crash; written here
 *                 once she is back (and at every failed start); the worker reads it
 */
import fs from 'node:fs/promises';
import fsSync from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
export const READY_SECONDS = 600;               // a start that installs packages takes minutes
export const POLL_MS = 2000;
export const BACKOFF_SECONDS = [60, 300, 900, 1800];
// The ladder: what each start after a failed one changes.
export const RUNGS = [
  'the same packages again',                    // 0: as the owner's start does: sync the checkout, apply selections
  'the previous running version',               // 1: a selection being applied goes back to the one that ran before
  'what is installed, without syncing',         // 2: nothing changes; retried with backoff, never given up
];

export const dataRoot = (env = process.env) => path.resolve(env.ASUNA_DATA_ROOT || path.join(root, '.runtime'));
export const restartFolder = env => path.join(dataRoot(env), 'restart');

/** The Host's console, kept: `restart/host.log` takes what the Host and the supervisor write, and at HOST_LOG_BYTES
 * it becomes `host.log.1` (the one before it goes), so the newest 5 MB or more are always there after a crash. */
export const HOST_LOG_BYTES = 5 * 1024 * 1024;
export function hostLog(file, limit = HOST_LOG_BYTES) {
  fsSync.mkdirSync(path.dirname(file), { recursive: true });
  let size = 0;
  try { size = fsSync.statSync(file).size; } catch { /* a new log */ }
  return chunk => {
    try {
      if (size + chunk.length > limit && size > 0) {
        fsSync.renameSync(file, file + '.1');
        size = 0;
      }
      fsSync.appendFileSync(file, chunk);
      size += chunk.length;
    } catch { /* the console still has it */ }
  };
}

/** Whether a worker that started after `since` (ms) has written runtime.ready in its reports folder. */
export async function readySince(reports, since) {
  let names = [];
  try { names = await fs.readdir(reports); } catch { return false; }
  for (const name of names) {
    if (!name.startsWith('native-host-')) continue;
    const folder = path.join(reports, name);
    const stat = await fs.stat(folder).catch(() => null);
    if (!stat || stat.mtimeMs < since - 1000) continue;
    const files = await fs.readdir(folder).catch(() => []);
    for (const file of files) {
      if (!file.endsWith('-runtime.ready.json')) continue;
      const made = await fs.stat(path.join(folder, file)).catch(() => null);
      if (made && made.mtimeMs >= since - 1000) return true;
    }
  }
  return false;
}

/** A selection being applied goes straight back to the one that ran before it (rung 1). Returns notes. */
export function revertSelections(selection, now = new Date().toISOString()) {
  const notes = [];
  for (const [id, selected] of Object.entries(selection.projects ?? {})) {
    if (!['APPLIED', 'HOST_RESTART_REQUIRED'].includes(selected.state) || !selected.previous?.artifact) continue;
    const { previous, boots, ...failed } = selected;
    selection.projects[id] = { ...previous, state: 'HOST_RESTART_REQUIRED', reverted_at: now,
      reverted_from: { candidate: failed.candidate, sha256: failed.sha256, published_at: failed.published_at,
                       starts: boots ?? 0, by: 'supervisor' } };
    notes.push(id + ': returned to the previous running version');
  }
  return notes;
}

export function killTree(child, platform = process.platform) {
  if (!child?.pid || child.exitCode !== null) return;
  if (platform === 'win32') spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], { windowsHide: true });
  else { try { process.kill(-child.pid, 'SIGKILL'); } catch { child.kill('SIGKILL'); } }
}

/**
 * The loop. `d` gives the world:
 *   prepare(rung, {fastForward, id})  sync/selection for that rung of the restart `id` (may throw)
 *   spawnHost()              a running DSH child (emits 'exit')
 *   ready(since)             whether the worker is ready since that time
 *   takeRequest()            her due restart request, removed once taken, else null
 *   loaded()                 what actually runs: commit and packages
 *   writeRecord(record)      last.json
 *   note(text)               a line for the console
 *   now(), sleep(ms), stopped(), onStop(fn)
 */
export async function supervise(d) {
  const poll = d.pollMs ?? POLL_MS, readyMs = (d.readySeconds ?? READY_SECONDS) * 1000;
  let rung = 0, failures = 0, reverted = [], asked = false;
  const begin = fields => ({ id: 'restart-' + new Date(d.now()).toISOString().replace(/[-:.TZ]/g, '').slice(0, 14),
                             down_at: new Date(d.now()).toISOString(), attempts: [], ...fields });
  // The launcher's own start is recorded like any other: last.json then describes the Host that runs, not the restart
  // before it (her finding, 2026-10-21: after a start from start-asuna.cmd her block read an old record as running).
  let record = begin({ asked: 'launcher' });
  while (!d.stopped()) {
    const since = d.now();
    if (record?.drill && !record.drilled) {
      record.drilled = true;
      record.attempts.push({ rung, ok: false, at: new Date(since).toISOString(), reason: 'drill: this start failed on purpose' });
      rung = 1;
      continue;
    }
    let child = null, outcome, code = null;
    try {
      // Only the first start of a restart she asked for brings origin/main in; the owner's starts never do.
      const prepared = await d.prepare(rung, { fastForward: asked && rung === 0, id: record.id });
      asked = false;
      reverted.push(...((Array.isArray(prepared) ? prepared : prepared?.notes) ?? []));
      if (prepared?.checkout && record) record.checkout = prepared.checkout;
      child = d.spawnHost();
      outcome = await new Promise(resolve => {
        let done = false;
        const finish = value => { if (!done) { done = true; clearInterval(timer); resolve(value); } };
        child.once('exit', exitCode => { code = exitCode; finish('the Host exited before it was ready (code ' + exitCode + ')'); });
        const timer = setInterval(async () => {
          if (d.stopped()) finish('stopped');
          else if (await d.ready(since)) finish('ready');
          else if (d.now() - since > readyMs) finish('not ready within ' + Math.round(readyMs / 60000) + ' minutes');
        }, poll);
      });
    } catch (error) {
      outcome = 'the start could not be prepared: ' + (error?.message ?? error);
    }
    if (d.stopped()) { if (child) killTree(child); break; }
    if (outcome !== 'ready') {
      if (child) killTree(child);
      record ??= begin({ asked: 'nobody', why: 'a start that failed' });
      record.attempts.push({ rung, ok: false, at: new Date(since).toISOString(), reason: outcome,
                             ...(code !== null ? { code } : {}) });
      // Written at every failed start, not only once it is back: a Host that never comes up still leaves its record.
      record.result = 'not_back';
      try { await d.writeRecord(record); } catch (error) { d.note('Asuna supervisor: record not written: ' + error.message); }
      d.note('Asuna supervisor: start failed (' + RUNGS[rung] + '): ' + outcome);
      if (rung < RUNGS.length - 1) { rung++; continue; }
      const wait = BACKOFF_SECONDS[Math.min(failures, BACKOFF_SECONDS.length - 1)];
      failures++;
      d.note('Asuna supervisor: trying again in ' + wait + ' s');
      await d.sleep(wait * 1000);
      continue;
    }
    if (record) {
      record.attempts.push({ rung, ok: true, at: new Date(since).toISOString() });
      record.back_at = new Date(d.now()).toISOString();
      // Back on the same packages unless a later rung was needed for a real failure (a drill's planned one is not).
      const real = record.attempts.filter(a => !a.ok && !String(a.reason).startsWith('drill:')).length;
      record.result = real === 0 && !reverted.length ? 'running' : 'fell_back';
      record.rung = RUNGS[rung];
      if (reverted.length) record.reverted = [...reverted];
      record.loaded = { result: record.result, ...await d.loaded() };
      // A record that cannot be written is said, never the end of supervision: the Host that came back runs on
      // (2026-12-02: an unwritten record here ended the supervisor, and the Host with it, after a fallback had worked).
      try { await d.writeRecord(record); } catch (error) { d.note('Asuna supervisor: record not written: ' + error.message); }
      record = null;
    }
    rung = 0; failures = 0; reverted = [];
    const event = await new Promise(resolve => {
      let done = false;
      const finish = value => { if (!done) { done = true; clearInterval(timer); resolve(value); } };
      child.once('exit', code => finish({ kind: 'exit', code }));
      d.onStop(() => finish({ kind: 'stop' }));
      const timer = setInterval(async () => {
        const request = await d.takeRequest();
        if (request) finish({ kind: 'request', request });
      }, poll);
    });
    if (event.kind === 'stop') { child.kill(); break; }
    if (event.kind === 'request') {
      record = begin(event.request);
      asked = true;
      d.note('Asuna supervisor: restarting because she asked: ' + (event.request.why ?? ''));
      killTree(child);
      continue;
    }
    // Ctrl+C reaches DSH too (one console on Windows): an exit right before the stop is the owner's, not a crash.
    await d.sleep(1000);
    if (d.stopped()) break;
    record = begin({ asked: 'nobody', why: 'the Host exited on its own (code ' + event.code + ')', exit_code: event.code,
                     result: 'not_back' });
    // Written before the next start: that start's worker reads it to record the stop as a crash, not an outside kill.
    try { await d.writeRecord(record); } catch (error) { d.note('Asuna supervisor: record not written: ' + error.message); }
    d.note('Asuna supervisor: the Host exited on its own (code ' + event.code + '); starting it again');
  }
}

/** What actually runs after a start: each package's digest and the commit it was installed from. Only installed
 * packages run (launch.json's record of the last install); a selection (activation.json) changes the digest of the
 * installed package it is for, which a fallback changes without a new install. A selection is for the package named
 * by its folder (the core's) or by its id (a persona's, whose folder is a frozen snapshot); one for no installed
 * package, such as a removed channel's, runs nothing. A selection that fell back names the digest it returned from.
 * The commit is the checkout's at the install that put the running core in place (setup_native_profile records it,
 * and `edited` when tracked files differed from it): never the checkout's commit now, which a start that failed to
 * install did not run. A core running from a selection, or an install that recorded none, has no commit (null). */
export async function loaded(base, launchFile) {
  const read = async file => { try { return JSON.parse(await fs.readFile(file, 'utf8')); } catch { return {}; } };
  const selection = await read(path.join(base, 'activation.json'));
  const launch = await read(launchFile);
  const short = sha => String(sha).slice(0, 12);
  const packages = Object.fromEntries(Object.entries(launch.installed ?? {}).map(([name, sha]) => [name, short(sha)]));
  const installedCore = packages['@asuna/cognition-core'];
  for (const [id, selected] of Object.entries(selection.projects ?? {})) {
    const name = selected.packageRoot && selected.sha256
      && ['@asuna/' + path.basename(selected.packageRoot), '@asuna/' + id].find(each => each in packages);
    if (name) packages[name] = short(selected.sha256);
  }
  const commit = launch.commit && packages['@asuna/cognition-core'] === installedCore ? launch.commit : null;
  return {
    commit,
    ...(commit && launch.edited ? { edited: true } : {}),
    packages,
    selections: Object.fromEntries(Object.entries(selection.projects ?? {}).map(([id, s]) =>
      [id, { state: s.state, candidate: s.candidate ? short(s.candidate) : null,
             ...(s.reverted_from ? { reverted_from: short(s.reverted_from.sha256 ?? s.reverted_from.candidate ?? '') } : {}) }])),
  };
}

export async function takeRequest(env) {
  const file = path.join(restartFolder(env), 'request.json');
  try {
    const request = JSON.parse(await fs.readFile(file, 'utf8'));
    await fs.rm(file, { force: true });
    return request;
  } catch { return null; }
}

export async function writeRecord(env, record) {
  const folder = restartFolder(env);
  await fs.mkdir(folder, { recursive: true });
  await fs.writeFile(path.join(folder, 'last.json.tmp'), JSON.stringify(record, null, 2));
  await renameOver(path.join(folder, 'last.json.tmp'), path.join(folder, 'last.json'));
  // Each restart once it is back, kept beside last.json so a later one does not wipe an earlier one's failures.
  if (record.back_at) await keepHistory(path.join(folder, 'history.jsonl'), record);
}

/** Windows refuses to rename over a file another process has open (a reader of last.json: a landing, her tools):
 * the rename is tried again for a few seconds before it fails. */
export async function renameOver(from, to, { tries = 30, waitMs = 100 } = {}) {
  for (let n = 1; ; n++) {
    try { return await fs.rename(from, to); } catch (error) {
      if (n >= tries || !['EPERM', 'EBUSY', 'EACCES'].includes(error?.code)) throw error;
      await new Promise(resolve => setTimeout(resolve, waitMs));
    }
  }
}

/** history.jsonl keeps the newest HISTORY_KEPT finished restarts, one line each. */
export const HISTORY_KEPT = 200;
async function keepHistory(file, record) {
  let lines = [];
  try { lines = (await fs.readFile(file, 'utf8')).split('\n').filter(Boolean); } catch { /* the first */ }
  lines.push(JSON.stringify(record));
  await fs.writeFile(file + '.tmp', lines.slice(-HISTORY_KEPT).join('\n') + '\n');
  await fs.rename(file + '.tmp', file);
}
