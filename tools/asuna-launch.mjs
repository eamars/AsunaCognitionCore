/** Stable entry: native Web and repair tools boot without importing Python code. */
import fs from 'node:fs/promises';
import path from 'node:path';
import { spawn } from 'node:child_process';
import net from 'node:net';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';

const root = fileURLToPath(new URL('../', import.meta.url));
const read = async (file, fallback) => {
  try { return JSON.parse(await fs.readFile(file, 'utf8')); }
  catch (error) { if (error.code === 'ENOENT' && fallback !== undefined) return fallback; throw error; }
};
const usage = 'Usage: asuna-launch.mjs ui [--profile <name>] [--config <path>] [--port <port>] [--no-sync] [--once] [--dry-run] | --list';
const exists = file => fs.access(file).then(() => true, () => false);

// DSH installs plugins by running `pnpm` from PATH. pnpm comes through corepack, so a machine
// without its own pnpm still has one: the DSH child gets a one-line shim to it. Node up to 24 keeps corepack
// next to node; from 25 it is a package of its own, installed on PATH. Without this, every restart meant to
// activate a published candidate falls back to the repair floor; with neither, the log says so.
export async function packageManagerEnv(env, { nodeDir = path.dirname(process.execPath),
  shimDir = path.join(root, '.runtime/bin'), log = text => process.stderr.write(text + '\n') } = {}) {
  const key = Object.keys(env).find(name => name.toUpperCase() === 'PATH') ?? 'PATH';
  const dirs = (env[key] ?? '').split(path.delimiter).filter(Boolean);
  const names = process.platform === 'win32' ? ['pnpm.cmd', 'pnpm.exe'] : ['pnpm'];
  for (const dir of dirs) for (const name of names) if (await exists(path.join(dir, name))) return env;
  const corepackName = process.platform === 'win32' ? 'corepack.cmd' : 'corepack';
  let corepack = null;
  for (const dir of [nodeDir, ...dirs]) {
    if (await exists(path.join(dir, corepackName))) { corepack = path.join(dir, corepackName); break; }
  }
  if (!corepack) {
    log('Asuna: neither pnpm nor corepack is on PATH or next to node; DSH cannot install or update plugins');
    return env;
  }
  await fs.mkdir(shimDir, { recursive: true });
  if (process.platform === 'win32') await fs.writeFile(path.join(shimDir, 'pnpm.cmd'), `@"${corepack}" pnpm %*\r\n`);
  else await fs.writeFile(path.join(shimDir, 'pnpm'), `#!/bin/sh\nexec "${corepack}" pnpm "$@"\n`, { mode: 0o755 });
  return { ...env, [key]: [shimDir, ...dirs].join(path.delimiter), COREPACK_ENABLE_DOWNLOAD_PROMPT: '0' };
}

// One start's preparation runs as its own process from the code on disk (prepareFresh): the line it ends with names
// the selection notes that the supervisor records, and a line before it what became of the checkout at her restart.
const NOTES_MARK = 'ASUNA_PREPARE_NOTES ';
const CHECKOUT_MARK = 'ASUNA_PREPARE_CHECKOUT ';
// Her Host's heap limit. Node's default (about 4 GB) is where her Host already sits once it has started (3.7-3.9 GB on
// 2026-12-02, when a start died of it); this is headroom while what fills it is measured.
export const HOST_HEAP = '--max-old-space-size=8192';
const spawnPrepare = argv => spawn(process.execPath, argv, { cwd: root, env: process.env, windowsHide: true,
  stdio: ['ignore', 'pipe', 'pipe'] });

/**
 * Prepare one start (rung 0: sync the checkout and apply selections; rung 1: return selections to the previous
 * running version) in a fresh process of this script, so a change to it or to the tools it runs takes effect at her
 * next restart without restarting this launcher (ADR-034). The output goes to the console and to `logFile`
 * (<data>/restart/prepare-<restart id>-rung<rung>.log, prepareLog); a failure says its last lines and where the rest
 * is.
 * Returns {notes, checkout}: the selection notes and, at her restart, what became of the checkout (fastForwardCheckout).
 */
export async function prepareFresh(rung, args, { logFile, spawnChild = spawnPrepare,
  out = text => process.stdout.write(text), err = text => process.stderr.write(text) }) {
  await fs.mkdir(path.dirname(logFile), { recursive: true });
  const log = await fs.open(logFile, 'w');
  let stdout = '', recent = '';
  try {
    await log.write(new Date().toISOString() + ' preparing a start, rung ' + rung + '\n');
    const code = await new Promise((resolve, reject) => {
      const child = spawnChild([fileURLToPath(import.meta.url), ...args, '--prepare', String(rung)]);
      const take = (text, show) => { show(text); log.write(text); recent = (recent + text).slice(-4000); };
      child.stdout.on('data', chunk => { const text = String(chunk); stdout = (stdout + text).slice(-200000); take(text, out); });
      child.stderr.on('data', chunk => take(String(chunk), err));
      child.once('error', reject);
      child.once('close', status => resolve(status ?? 1));
    });
    if (code !== 0) {
      const tail = recent.split(/\r?\n/).map(line => line.trim()).filter(Boolean).slice(-4).join(' | ');
      throw new Error('preparing failed (exit ' + code + '): ' + tail + ' — the whole output is in '
        + path.relative(root, logFile).split(path.sep).join('/'));
    }
    const lines = stdout.split(/\r?\n/);
    const line = lines.findLast(text => text.startsWith(NOTES_MARK));
    const checkout = lines.findLast(text => text.startsWith(CHECKOUT_MARK));
    return { notes: line ? JSON.parse(line.slice(NOTES_MARK.length)) : [],
      ...(checkout ? { checkout: JSON.parse(checkout.slice(CHECKOUT_MARK.length)) } : {}) };
  } finally { await log.close(); }
}

/** Each start's preparation log is its own: named by the restart's id (last.json's `id`) and the rung, so neither the
 * next rung nor the next restart overwrites the log of one that failed. */
// What was packed (tools/pack_plugins.py: MANIFEST), under a checkout's root.
export const PACKAGES_MANIFEST = '.runtime/adr008/packages/manifest.json';
export const prepareLog = (folder, id, rung) => path.join(folder, 'prepare-' + id + '-rung' + rung + '.log');
export const PREPARE_LOGS_KEPT = 10;              // restarts whose preparation logs are kept

/** Remove the preparation logs of all but the newest `keep` restarts (ids sort by time), and any other `prepare*.log`
 * (a log of an earlier naming). Returns the names removed. */
export async function pruneLogs(folder, keep = PREPARE_LOGS_KEPT) {
  const names = (await fs.readdir(folder).catch(() => [])).filter(name => /^prepare.*\.log$/.test(name));
  const idOf = name => /^prepare-(restart-\d+)-rung\d+\.log$/.exec(name)?.[1];
  const kept = new Set([...new Set(names.map(idOf).filter(Boolean))].sort().slice(-keep));
  const removed = names.filter(name => !kept.has(idOf(name)));
  for (const name of removed) await fs.rm(path.join(folder, name), { force: true });
  return removed;
}

const runGit = (repo, args) => new Promise(resolve => {
  const child = spawn('git', ['-C', repo, ...args], { windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'],
    env: { ...process.env, GIT_TERMINAL_PROMPT: '0', GCM_INTERACTIVE: 'never' } });
  let stdout = '', stderr = '';
  child.stdout.on('data', chunk => { stdout += chunk; }); child.stderr.on('data', chunk => { stderr += chunk; });
  const timer = setTimeout(() => child.kill(), 120000);
  child.once('error', error => { clearTimeout(timer); resolve({ code: 1, stdout: '', stderr: String(error.message) }); });
  child.once('close', code => { clearTimeout(timer); resolve({ code: code ?? 1, stdout: stdout.trimEnd(), stderr: stderr.trim() }); });
});
const lastLine = text => String(text).split(/\r?\n/).map(line => line.trim()).filter(Boolean).at(-1)?.slice(0, 200) ?? '';

/** Her restart brings origin/main into the checkout when it can (owner 2026-10-13, ADR-065): fetch, then a
 * fast-forward only when the branch is main, tracked files are unchanged and main is behind origin/main. It never
 * merges, rebases or resets. Returns {state, detail} for the restart record; restarts.py words it for her. */
export async function fastForwardCheckout(repo, git = args => runGit(repo, args)) {
  const fetched = await git(['fetch', '--quiet', 'origin', '+refs/heads/main:refs/remotes/origin/main']);
  if (fetched.code !== 0) return { state: 'fetch_failed', detail: lastLine(fetched.stderr) || 'exit ' + fetched.code };
  const branch = (await git(['symbolic-ref', '--quiet', '--short', 'HEAD'])).stdout;
  if (branch !== 'main') return { state: 'not_main', detail: branch || 'no branch checked out' };
  const changed = (await git(['status', '--porcelain', '--untracked-files=no'])).stdout.split('\n').filter(Boolean);
  if (changed.length) return { state: 'changed_files', detail: changed.length + ' file(s), first ' + changed[0].slice(3) };
  const head = (await git(['rev-parse', '--short', 'HEAD'])).stdout;
  const target = (await git(['rev-parse', '--short', 'refs/remotes/origin/main'])).stdout;
  if (head === target) return { state: 'up_to_date', detail: head };
  if ((await git(['merge-base', '--is-ancestor', 'HEAD', 'refs/remotes/origin/main'])).code !== 0)
    return { state: 'diverged', detail: head + ' is not behind origin/main ' + target };
  const moved = await git(['merge', '--ff-only', '--quiet', 'refs/remotes/origin/main']);
  if (moved.code !== 0) return { state: 'fast_forward_failed', detail: lastLine(moved.stderr) || 'exit ' + moved.code };
  return { state: 'fast_forwarded', detail: head + '..' + target };
}

// The checkout's own Python (uv sync), which runs the pack and install tools; the worker has its own (python-env.js).
export const checkoutPython = (base = root, platform = process.platform) =>
  platform === 'win32' ? path.join(base, '.venv', 'Scripts', 'python.exe') : path.join(base, '.venv', 'bin', 'python');

/** Which packed packages differ from the ones this profile last installed, or were never installed (a channel
 * package newly added to the profile), by name; all of them when nothing is recorded. A package a failed start set
 * aside (`setAside`: the digests the selection returned from) is not running although it was installed, so it is
 * installed again: a start runs what the checkout holds, and a start that fails again falls back again. */
export function changedPackages(installed, packed, setAside = []) {
  const wanted = Object.keys(installed ?? {});
  if (!wanted.length) return null;
  const now = Object.fromEntries((packed ?? []).map(artifact => [artifact.name, artifact.sha256]));
  return [...wanted.filter(name => now[name] !== installed[name] || setAside.includes(now[name])),
    ...Object.keys(now).filter(name => !(name in installed))];
}

/** The digests the profile's selection returned from after a start that never came up (activation.json). */
export async function setAsideDigests(selectionPath) {
  const selection = await read(selectionPath, { projects: {} });
  return Object.values(selection.projects ?? {}).map(selected => selected.reverted_from?.sha256).filter(Boolean);
}

/** A DSH writer lock (`<file>.lock`, created exclusively, then given its process id) left empty by a Host that died
 * between the two: DSH takes over a lock whose recorded process has exited, but an empty one names nobody, so every
 * later start waits on it and fails. Run only while no Host is running (a start's preparation), so no writer exists.
 * Returns the names removed. */
export async function clearEmptyLocks(home) {
  const removed = [];
  for (const name of await fs.readdir(home).catch(() => [])) {
    if (!name.endsWith('.lock')) continue;
    const file = path.join(home, name);
    const stat = await fs.lstat(file).catch(() => null);
    if (!stat?.isFile() || stat.size !== 0) continue;
    await fs.rm(file, { force: true });
    removed.push(name);
  }
  return removed;
}

/** Owner 2026-10-07: a start installs what the checkout holds now, so a change never waits on a manual install.
 * Packing is deterministic, so packing and comparing digests with the last install is the change check; only a
 * difference runs the installer, which records the previous running package so a start that never comes up returns
 * to it (advanceSelection below). Uncommitted edits are installed too: what is on disk is what runs. */
export async function syncCheckout(launch, exec, report = text => process.stderr.write(text + '\n'),
  { python = checkoutPython(), manifest = path.join(root, PACKAGES_MANIFEST),
    selection = launch.base && path.join(launch.base, 'activation.json') } = {}) {
  const setup = launch.setup;
  if (!setup) { report('Asuna: this profile does not record its packages yet; run tools/setup_native_profile.py once.'); return 'UNKNOWN'; }
  if (!await exists(python)) { report('Asuna: no checkout environment (.venv); run `uv sync` to let starts install changes.'); return 'NO_PYTHON'; }
  const channels = (setup.channel_packages ?? []).flatMap(directory => ['--channel', directory]);
  if (await exec(python, ['tools/pack_plugins.py', '--persona', setup.persona_package, ...channels], { quiet: true }) !== 0)
    throw new Error('Packing the checkout failed; start with --no-sync to run what is installed');
  const packed = await read(manifest, []);
  const changed = changedPackages(launch.installed, packed, selection ? await setAsideDigests(selection) : []);
  if (changed && !changed.length) return 'UP_TO_DATE';
  report('Asuna: installing the checkout (' + (changed ?? ['all packages']).join(', ') + ')');
  const install = ['tools/setup_native_profile.py', '--config', launch.config, '--profile', launch.profile,
    '--persona-package', setup.persona_package, ...(setup.channel_packages ?? []).flatMap(d => ['--channel-package', d])];
  if (await exec(python, install) !== 0) throw new Error('Installing the checkout failed; start with --no-sync to run what is installed');
  return 'INSTALLED';
}

// A selection installed but never confirmed running (ACTIVE) counts each start; past this many the
// launcher returns to the previous ACTIVE selection (ADR-011 §6.4). Only which package runs changes;
// the published source is never rolled back.
export const MAX_UNCONFIRMED_STARTS = 2;

/** Advance one start: count unconfirmed selections and revert those that never came up. Returns notes. */
export function advanceSelection(selection, now = new Date().toISOString()) {
  const notes = [];
  for (const [id, selected] of Object.entries(selection.projects ?? {})) {
    if (selected.state !== 'APPLIED') continue;
    selected.boots = (selected.boots ?? 0) + 1;
    if (selected.boots <= MAX_UNCONFIRMED_STARTS) continue;
    if (!selected.previous?.artifact) { notes.push(id + ': never started, and there is no earlier running selection'); continue; }
    const { previous, boots, ...failed } = selected;
    selection.projects[id] = { ...previous, state: 'HOST_RESTART_REQUIRED', reverted_at: now,
      reverted_from: { candidate: failed.candidate, sha256: failed.sha256, published_at: failed.published_at, starts: boots } };
    notes.push(id + ': returned to the previous running selection after ' + boots + ' starts that never came up');
  }
  return notes;
}

// The owner's original profile keeps its location; any other profile (e.g. the
// demo) has its own DSH home, activation state and launch record.
export function profileBase(profile) {
  const base = path.join(root, '.runtime/adr008');
  return profile === 'asuna-native' ? base : path.join(base, 'profiles', profile);
}

// The profile's data folder, as tools/setup_native_profile.py sets it (data_folder): the owner's profile uses the
// checkout's .runtime, any other profile its own base. Her worker writes its reports and restart requests there.
// The same rule lives in data_folder: change both together.
export function dataFolder(profile) {
  return profile === 'asuna-native' ? path.join(root, '.runtime') : profileBase(profile);
}

export async function resolveLaunch(argv, env = process.env) {
  const args = argv.filter(arg => !['ui', '--native'].includes(arg));
  const options = { profile: env.ASUNA_PROFILE || 'asuna-native', config: env.ASUNA_CONFIG || null, port: null, dryRun: false,
    sync: true, once: false };
  for (let index = 0; index < args.length; index++) {
    const flag = args[index], value = args[index + 1];
    if (flag === '--dry-run') { options.dryRun = true; continue; }
    if (flag === '--no-sync') { options.sync = false; continue; }
    if (flag === '--once') { options.once = true; continue; }       // run DSH once, without the supervisor (ADR-034)
    if (!['--port', '--profile', '--config'].includes(flag) || value === undefined) throw new Error(usage);
    index++;
    if (flag === '--port') {
      if (!/^\d{2,5}$/.test(value)) throw new Error(usage);
      options.port = Number(value);
    } else options[flag.slice(2)] = value;
  }
  if (!/^[a-z][a-z0-9-]{0,50}$/.test(options.profile)) throw new Error('Invalid profile name');
  if (options.port !== null && (options.port < 1024 || options.port > 65535)) throw new Error('Invalid local Web port');
  const base = profileBase(options.profile);
  const launch = await read(path.join(base, 'launch.json'), options.dryRun ? {} : undefined);
  const config = path.resolve(root, options.config ?? launch.config ?? 'config/local.json');
  if (launch.config && path.resolve(launch.config) !== config)
    throw new Error('Profile ' + options.profile + ' was installed for a different local configuration');
  const local = await read(config, {});
  return { profile: options.profile, base, home: path.join(base, 'home'), config, database: local.database,
    // The profile's own port (ADR-020): this start's --port, else the one its install recorded, else 8780.
    port: options.port ?? launch.port ?? 8780, dryRun: options.dryRun, sync: options.sync, once: options.once,
    setup: launch.setup, installed: launch.installed };
}

/** Every installed profile of this checkout: its persona, Web port, database and whether something answers there. */
export async function listProfiles() {
  const base = path.join(root, '.runtime/adr008');
  const names = ['asuna-native', ...await fs.readdir(path.join(base, 'profiles')).catch(() => [])];
  const rows = [];
  for (const profile of names) {
    const launch = await read(path.join(profileBase(profile), 'launch.json'), null);
    if (!launch) continue;
    const local = launch.config ? await read(launch.config, {}) : {};
    const port = launch.port ?? 8780;
    const running = await new Promise(resolve => {
      const socket = net.connect({ host: '127.0.0.1', port }, () => { socket.destroy(); resolve(true); });
      socket.setTimeout(300, () => { socket.destroy(); resolve(false); });
      socket.once('error', () => resolve(false));
    });
    rows.push({ profile, persona: launch.setup ? path.basename(launch.setup.persona_package) : local.chat?.persona ?? '?', port,
      database: local.database ?? '?', running });
  }
  return rows;
}

async function main() {
  if (process.argv.includes('--list')) {
    for (const row of await listProfiles())
      process.stdout.write([row.profile, row.persona, 'port ' + row.port, 'database ' + row.database,
        row.running ? 'answering' : 'not running'].join('  ') + '\n');
    return 0;
  }
  // A fresh preparation process (prepareFresh) is this script with --prepare <rung> after the launcher's own arguments.
  // --fast-forward: the start she asked for brings origin/main into the checkout first (fastForwardCheckout).
  const at = process.argv.indexOf('--prepare');
  const prepareRung = at > 1 ? Number(process.argv[at + 1]) : null;
  const fastForward = prepareRung === 0 && process.argv.includes('--fast-forward');
  const argv = (at > 1 ? [...process.argv.slice(2, at), ...process.argv.slice(at + 2)] : process.argv.slice(2))
    .filter(arg => arg !== '--fast-forward');
  const launch = await resolveLaunch(argv);
  if (launch.dryRun) {
    process.stdout.write(JSON.stringify(launch) + '\n'); return 0;
  }
  const env = await packageManagerEnv({ ...process.env, DSH_HOME: launch.home, DSH_TELEMETRY_DISABLED: '1' });
  const dsh = path.join(root, 'node_modules/@deepseek-ai/dsh/lib/bin.js');
  const run = args => new Promise((resolve, reject) => {
    const child = spawn(process.execPath, [dsh, ...args], { cwd: root, env, windowsHide: true, stdio: 'inherit' });
    child.once('error', reject); child.once('exit', code => resolve(code ?? 1));
    const stop = () => child.kill(); process.once('SIGINT', stop); process.once('SIGTERM', stop);
    child.once('exit', () => { process.removeListener('SIGINT', stop); process.removeListener('SIGTERM', stop); });
  });

  const exec = (command, args, { quiet = false } = {}) => new Promise((resolve, reject) => {
    const child = spawn(command, args, { cwd: root, windowsHide: true, stdio: quiet ? ['ignore', 'ignore', 'inherit'] : 'inherit',
      env: { ...env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' } });
    child.once('error', reject); child.once('exit', code => resolve(code ?? 1));
  });
  const host = ['--profile', launch.profile, '--no-open', '--host', '127.0.0.1', '--port', String(launch.port)];
  const pruneCache = async () => {
    const removed = await pruneProjectionCache(launch.home);
    if (removed) process.stderr.write('Asuna: removed ' + removed + ' projection-cache records of sessions no longer in the store\n');
  };
  // Before any start the Host is down: a writer lock it left empty is cleared (clearEmptyLocks).
  const clearLocks = async () => {
    for (const name of await clearEmptyLocks(launch.home))
      process.stderr.write('Asuna: removed ' + name + ', a writer lock a Host that stopped left empty\n');
  };
  if (prepareRung !== null) {
    let notes = [];
    await clearLocks();
    if (prepareRung === 0) {
      if (fastForward) process.stdout.write(CHECKOUT_MARK + JSON.stringify(await fastForwardCheckout(root)) + '\n');
      if (launch.sync) await syncCheckout(launch, exec);
      await retireOneShotSessions(launch.home, path.join(launch.base, 'archive', 'sessions'));
      await pruneCache();
      // advanceSelection reverts only a selection that never came up in two starts: that is a fallback too.
      notes = (await applySelection(launch, run, advanceSelection)).filter(note => note.includes('returned to'));
    } else if (prepareRung === 1) {
      const { revertSelections } = await import('./asuna-supervisor.mjs');
      notes = await applySelection(launch, run, revertSelections);
    }
    process.stdout.write(NOTES_MARK + JSON.stringify(notes) + '\n');
    return 0;
  }
  if (launch.once) {
    await clearLocks();
    if (launch.sync) await syncCheckout(launch, exec);
    await retireOneShotSessions(launch.home, path.join(launch.base, 'archive', 'sessions'));
    await pruneCache();
    await applySelection(launch, run, advanceSelection);
    return run(host);
  }
  // ADR-034: the launcher stays as DSH's parent and brings it back.
  let stopped = false;
  const stops = [];
  const stop = () => { stopped = true; for (const fn of stops.splice(0)) fn(); };
  process.on('SIGINT', stop); process.on('SIGTERM', stop);
  const supervisor = await import('./asuna-supervisor.mjs');
  const launchFile = path.join(launch.base, 'launch.json');
  // The supervisor reads and writes where her worker does: the profile's data folder, not the launcher's own.
  const data = { ...env, ASUNA_DATA_ROOT: dataFolder(launch.profile) };
  // This process only starts and watches DSH; each start is prepared fresh from the code on disk (prepareFresh).
  const restarts = supervisor.restartFolder(data);
  const keep = supervisor.hostLog(path.join(supervisor.restartFolder(data), 'host.log'));
  await supervisor.supervise({
    prepare: async (rung, { fastForward = false, id } = {}) => {
      if (rung >= 2) return [];
      const logFile = prepareLog(restarts, id, rung);
      await fs.mkdir(restarts, { recursive: true });
      await fs.writeFile(logFile, '');                // this restart counts among the kept ones before older ones go
      await pruneLogs(restarts);
      return prepareFresh(rung, fastForward ? [...argv, '--fast-forward'] : argv, { logFile });
    },
    spawnHost: () => {
      // Its output goes to the console as before and into restart/host.log, so a start that dies leaves its words.
      const child = spawn(process.execPath, [HOST_HEAP, dsh, ...host], { cwd: root, env: { ...env, ASUNA_SUPERVISED: '1' },
        windowsHide: true, stdio: ['inherit', 'pipe', 'pipe'], detached: process.platform !== 'win32' });
      child.stdout.on('data', chunk => { process.stdout.write(chunk); keep(chunk); });
      child.stderr.on('data', chunk => { process.stderr.write(chunk); keep(chunk); });
      return child;
    },
    ready: since => supervisor.readySince(path.join(supervisor.dataRoot(data), 'reports'), since),
    takeRequest: () => supervisor.takeRequest(data),
    loaded: () => supervisor.loaded(launch.base, launchFile),
    writeRecord: record => supervisor.writeRecord(data, record),
    note: text => { process.stderr.write(text + '\n'); keep(new Date().toISOString() + ' ' + text + '\n'); },
    now: () => Date.now(),
    sleep: ms => new Promise(resolve => { const timer = setTimeout(resolve, ms); stops.push(() => { clearTimeout(timer); resolve(); }); }),
    stopped: () => stopped,
    onStop: fn => stops.push(fn),
  });
  return 0;
}

// A dialogue summary and a relevance-gate look are each one request in a session of their own (native_worker.py).
// DSH lists every stored session to the page on each load, reading each one's header, and has no way to remove one,
// so finished ones made the list and the store grow by hundreds a day (6,070 rows, 12.6 MB, ~5 s per load on 10-13;
// gate looks ~80 a day since each became a fresh session). Before DSH starts, such sessions left untouched for a day
// leave the store for the profile's archive, and the archive keeps them for two weeks.
const RETIRED_PREFIXES = ['asuna-summary-', 'asuna-attend-', 'asuna-classify-', 'asuna-errand-', 'asuna-reflect-'];
const RETIRE_AFTER_MS = 24 * 3600 * 1000;
const ARCHIVE_KEEP_MS = 14 * 24 * 3600 * 1000;

/** DSH keeps one projection-cache record per session (`storages/session_projcache/sessions/<id>.json`) and loads
 * them all at once at every start: past about 8,000 files, a Windows process runs out of file handles and the start
 * can fail (EMFILE, ADR-034 addendum 2026-10-21). A session that left the store (retired here, or removed) keeps its
 * record unless the record goes too. Before a start (Host stopped), records of sessions no longer in the store are
 * removed; a session that comes back has its record rebuilt from its log. A store that lists no session at all is
 * left alone rather than read as empty. Returns how many were removed. */
export async function pruneProjectionCache(home) {
  const live = new Set();
  const sessions = path.join(home, 'sessions');
  for (const project of await fs.readdir(sessions).catch(() => []))
    for (const id of await fs.readdir(path.join(sessions, project)).catch(() => [])) live.add(id);
  if (!live.size) return 0;
  const cache = path.join(home, 'storages', 'session_projcache', 'sessions');
  let removed = 0;
  for (const name of await fs.readdir(cache).catch(() => [])) {
    if (!name.endsWith('.json') || live.has(name.slice(0, -5))) continue;
    await fs.rm(path.join(cache, name), { force: true });
    removed++;
  }
  return removed;
}

/** Move finished one-shot sessions out of DSH's store (Host stopped); drop archived ones past their keep. */
export async function retireOneShotSessions(home, archive, now = Date.now()) {
  const sessions = path.join(home, 'sessions');
  let moved = 0, dropped = 0;
  for (const project of await fs.readdir(sessions).catch(() => [])) {
    for (const id of await fs.readdir(path.join(sessions, project)).catch(() => [])) {
      if (!RETIRED_PREFIXES.some(prefix => id.startsWith(prefix))) continue;
      const from = path.join(sessions, project, id);
      const { mtimeMs } = await fs.stat(from);
      if (now - mtimeMs < RETIRE_AFTER_MS) continue;
      await fs.mkdir(path.join(archive, project), { recursive: true });
      await fs.rename(from, path.join(archive, project, id)); moved++;
    }
  }
  for (const project of await fs.readdir(archive).catch(() => [])) {
    for (const id of await fs.readdir(path.join(archive, project)).catch(() => [])) {
      const at = path.join(archive, project, id);
      if (now - (await fs.stat(at)).mtimeMs < ARCHIVE_KEEP_MS) continue;
      await fs.rm(at, { recursive: true, force: true }); dropped++;
    }
  }
  return { moved, dropped };
}

/** Install selected publications waiting for a Host start; `step` decides first (advance or revert). */
async function applySelection(launch, run, step) {
  const selectionPath = path.join(launch.base, 'activation.json');
  const selection = await read(selectionPath, { projects: {} });
  const notes = step(selection);
  for (const note of notes) process.stderr.write('Asuna selection: ' + note + '\n');
  for (const selected of Object.values(selection.projects)) {
    if (selected.state !== 'HOST_RESTART_REQUIRED') continue;
    try {
      const bytes = await fs.readFile(selected.artifact);
      if (createHash('sha256').update(bytes).digest('hex') !== selected.sha256) throw new Error('Selected artifact digest changed');
      const code = await run(['plugin', '--profile', launch.profile, 'add', selected.artifact]);
      if (code !== 0) throw new Error('Native plugin install failed');
      selected.state = 'APPLIED'; selected.installed_at = new Date().toISOString();
      delete selected.install_error;
    } catch (error) {
      selected.install_error = String(error);
      process.stderr.write('Selected plugin could not be installed. Opening native Web with the installed repair floor; the pending candidate is retained.\n');
    }
    await fs.writeFile(selectionPath + '.tmp', JSON.stringify(selection, null, 2));
    await fs.rename(selectionPath + '.tmp', selectionPath);
  }
  if (Object.keys(selection.projects ?? {}).length) {
    await fs.writeFile(selectionPath + '.tmp', JSON.stringify(selection, null, 2));
    await fs.rename(selectionPath + '.tmp', selectionPath);
  }
  return notes;
}

if (path.resolve(process.argv[1] ?? '') === fileURLToPath(import.meta.url)) process.exitCode = await main();
