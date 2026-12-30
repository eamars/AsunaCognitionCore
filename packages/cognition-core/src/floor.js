/** Minimal publication floor, deliberately independent of the business worker.
 * Immutable artifacts run; authorized source candidates remain writable.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash, randomUUID } from 'node:crypto';
import { spawn, execFile } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { resolvePersona } from './persona.js';
import { resolveChannel } from './channel.js';
import { dataRoot, floorState } from './paths.js';
import * as privateWords from './private-words.js';

export const name = 'asuna-publication-floor';
const packageRoot = fileURLToPath(new URL('../', import.meta.url));
const hash = data => createHash('sha256').update(data).digest('hex');
const excluded = new Set(['.runtime', '.venv', '.git', 'node_modules', '__pycache__', '.pytest_cache', 'reports', '.tmp']);
// The floor and everything it imports (ADR-011 §6.4): persona.js and channel.js for floor.js,
// settings.js for recovery.js. A publication can never replace what keeps the Host bootable.
// The frozen copies a project keeps beyond those activation.json names (ADR-141): a margin for going back.
export const KEEP_FROZEN = 5;
const FLOOR_FILES = ['floor.js', 'recovery.js', 'persistence.js', 'persona.js', 'channel.js', 'settings.js', 'paths.js'];
// The launcher runs the packer and installer on every start (owner 2026-10-07), so they are the floor too.
const protectedPaths = new Set(['start-asuna.cmd', 'start-asuna.sh', 'tools/asuna-launch.mjs',
  'tools/pack_plugins.py', 'tools/setup_native_profile.py',
  ...FLOOR_FILES.map(name => 'packages/cognition-core/src/' + name), 'packages/cognition-core/runtime-manifest.json',
  ...FLOOR_FILES.map(name => 'src/' + name), 'runtime-manifest.json']);
// A child process that really imports a plugin entry, resolving bare packages from this Host's own
// installation when the frozen artifact has none of its own, and reads the package's structured files.
const PROBE_LOADER = `let fallback;
export async function initialize(data) { fallback = data; }
export async function resolve(specifier, context, next) {
  try { return await next(specifier, context); }
  catch (error) {
    if (/^[./]|^[a-z][a-z0-9+.-]*:/i.test(specifier)) throw error;
    return next(specifier, { ...context, parentURL: fallback });
  }
}`;
const PROBE = `import { register } from 'node:module';
import { pathToFileURL } from 'node:url';
import path from 'node:path';
import fs from 'node:fs/promises';
const [entry, fallback, model, patch, persona] = process.argv.slice(1);
register('data:text/javascript,' + encodeURIComponent(process.env.ASUNA_PROBE_LOADER), import.meta.url, { data: fallback });
const loaded = await import(pathToFileURL(entry).href);
const relative = path.relative(process.cwd(), entry).split(path.sep).join('/');
if (typeof loaded.apply !== 'function') throw new Error('PLUGIN_ENTRY_HAS_NO_APPLY: 入口 ' + relative
  + ' 没有导出 apply 函数，Host 装不上这个插件；导出 export function apply(ctx, config) 再发布');
if (model !== '-') {
  const value = JSON.parse(await fs.readFile(model, 'utf8'));
  if (typeof value?.persona?.id !== 'string' || !value.persona.id) throw new Error('PERSONA_MODEL_HAS_NO_ID: '
    + 'persona-model.json 里没有 persona.id（要非空字符串）；补回原来的 id 再发布');
  if (persona !== '-' && value.persona.id !== persona) throw new Error('PERSONA_MODEL_ID_CHANGED: '
    + 'persona-model.json 的 persona.id 改成了 ' + JSON.stringify(value.persona.id) + '，原来是 ' + JSON.stringify(persona)
    + '；id 是这个人格存档的身份，不能改：改回 ' + JSON.stringify(persona) + ' 再发布');
}
if (patch !== '-') {
  const { parse } = await import('yaml');
  const value = parse(await fs.readFile(patch, 'utf8'));
  if (value !== null && typeof value !== 'object') throw new Error('CORDIS_PATCH_NOT_A_DOCUMENT: '
    + 'cordis.patch.yml 解析出来是 ' + JSON.stringify(value).slice(0, 80) + '，不是列表或映射；改成 YAML 列表或映射再发布');
}
console.log('Plugin entry imported; ' + (model !== '-' ? 'persona model, ' : '') + (patch !== '-' ? 'cordis patch, ' : '') + 'structure valid.');`;
const privateName = name => /(^|\/)(\.env(?:\..*)?|.*\.local\.json(?:\..*)?|local\.json(?:\..*)?|credentials\.json|secrets\.json|.*\.(?:key|pem|p12|pfx))$/i.test(name);
const inside = (root, value) => { const relative = path.relative(root, value); return relative !== '' && !relative.startsWith('..') && !path.isAbsolute(relative); };
async function exists(file) { try { await fs.access(file); return true; } catch { return false; } }
// Her own argument, quoted back short (it may be anything a model wrote).
const given = value => value === undefined ? '（没写）' : typeof value === 'string' ? `'${value.slice(0, 200)}'`
  : String(JSON.stringify(value) ?? value).slice(0, 80);
// A filesystem refusal on a path she named, as a coded error: the raw one names host folders and no fix.
// EEXIST from writing the file stays as it is: the worker turns it into DEVELOPMENT_FILE_EXISTS.
function pathFault(error, project, relative, writing) {
  const name = given(relative);
  // Making its folders: some folder on the way is a file.
  if (writing === 'mkdir' && (error?.code === 'EEXIST' || error?.code === 'ENOTDIR'))
    return new Error(`DEVELOPMENT_PARENT_NOT_DIRECTORY: ${name} 的上级里有一级是文件，不能在它下面建目录；换一条路径写`);
  if (error?.code === 'ENOENT' || error?.code === 'ENOTDIR') return new Error(`DEVELOPMENT_FILE_NOT_FOUND: 项目 ${project.id} `
    + `的候选里没有 ${name}；路径照 development_files 列出的 path 写（prefix 可缩小范围）`);
  if (error?.code === 'EISDIR') return new Error(`DEVELOPMENT_NOT_A_FILE: ${name} 是目录，不是文件；`
    + (writing ? '写到它下面的文件路径' : `用 development_files 加 prefix '${String(relative).replace(/\/$/, '')}/' 列出它下面的文件`));
  return error;
}
async function json(file, fallback) { return await exists(file) ? JSON.parse(await fs.readFile(file, 'utf8')) : fallback; }
async function atomic(file, value) {
  await fs.mkdir(path.dirname(file), { recursive: true });
  const temporary = file + '.' + randomUUID() + '.tmp';
  await fs.writeFile(temporary, JSON.stringify(value, null, 2)); await fs.rename(temporary, file);
}
async function files(root) {
  const result = new Map();
  async function visit(directory) {
    for (const entry of await fs.readdir(directory, { withFileTypes: true })) {
      if (excluded.has(entry.name) || entry.isSymbolicLink()) continue;
      const file = path.join(directory, entry.name), relative = path.relative(root, file).split(path.sep).join('/');
      if (privateName(relative) || /\.(?:pyc|tgz)$/.test(relative)) continue;
      if (entry.isDirectory()) await visit(file);
      else if (entry.isFile()) result.set(relative, file);
    }
  }
  await visit(root); return result;
}
/** The files git tracks in a repository project's source (its index): only these reach the candidate, so a file
 * someone left untracked in the checkout never rides along on her next publication (the owner, 2026-10-28). A source
 * that is not a git checkout, or a machine without git, is refused in words, never answered with every file. */
async function tracked(root) {
  const git = args => new Promise((resolve, reject) => execFile('git', ['-C', root, ...args],
    { maxBuffer: 64 * 1024 * 1024 }, (error, stdout) => error ? reject(error) : resolve(stdout)));
  const refused = () => new Error('DEVELOPMENT_SOURCE_NOT_TRACKED: 读不到这个项目的源目录里哪些文件是 git 跟踪的（它不是一个 git '
    + '检出的根目录，或这台机器没有 git）——这是 Host 的配置问题，不是参数的问题；重试也一样：不改代码能做的先做，要改的写进报告，请 owner 检查');
  try {
    // The root itself must be a checkout's top: a folder inside another repository would answer with that one's files.
    const top = (await git(['rev-parse', '--show-toplevel'])).trim();
    const same = (a, b) => process.platform === 'win32' ? a.toLowerCase() === b.toLowerCase() : a === b;
    if (!same(path.resolve(top), await fs.realpath(root))) throw refused();
    return new Set((await git(['ls-files', '-z'])).split('\0').filter(Boolean));
  } catch (error) {
    throw error?.message?.startsWith('DEVELOPMENT_SOURCE_NOT_TRACKED') ? error : refused();
  }
}
/** A repository project is the core's own paths: only these are copied into its candidate and only these publish. */
const REPOSITORY_PATHS = /^(src\/|packages\/cognition-core\/|docs\/|tests\/|tools\/|(?:pyproject.toml|uv.lock|package.json|package-lock.json|README.md|AGENTS.md|INSTALL.md|RUN_ASUNA.md|NATIVE_PLUGIN.md|RUNTIME_API.md)$)/;
const inProject = (project, relative) => project.format !== 'repository' || REPOSITORY_PATHS.test(relative);
/** What a repository candidate's tests read beyond its own paths (the other packages, the example configs, the line
 * ending rules): kept as the source has them, read-only, never published. */
const REFERENCE_PATHS = /^(?:packages\/(?:channels|personas)\/|config\/[^/]+\.example\.\w+$|\.gitattributes$)/;
const isReference = (project, relative) => project.format === 'repository' && REFERENCE_PATHS.test(relative);

/** A repository candidate's reference packages, made the same as the source's: changed or new files copied, gone ones
 * removed. */
async function mirrorReferences(project, sourceFiles, candidate) {
  for (const [relative, file] of sourceFiles) {
    if (!isReference(project, relative)) continue;
    const target = path.join(candidate, relative), wanted = await fs.readFile(file);
    if (await exists(target) && wanted.equals(await fs.readFile(target))) continue;
    await fs.mkdir(path.dirname(target), { recursive: true }); await fs.writeFile(target, wanted);
  }
  for (const relative of (await files(candidate)).keys())
    if (isReference(project, relative) && !sourceFiles.has(relative)) await fs.unlink(path.join(candidate, relative));
}
const PYTHONS = new Set(['python3', 'python', 'python3.exe', 'python.exe']);
/** A new temporary folder for one command in a core candidate, inside its `.tmp` (the system's is not writable there;
 * `.tmp` is outside what publishes), removed when the command ends (as sandbox_backend.command_temp). */
async function commandTemp(candidate) {
  const temp = path.join(candidate, '.tmp', randomUUID().replaceAll('-', '').slice(0, 12));
  await fs.mkdir(temp, { recursive: true });
  return temp;
}
/** What a failed or stopped command's temporary folder held, in her words, or undefined when nothing (as
 * sandbox_backend.temp_removed). */
async function tempRemoved(temp) {
  // The folder's own files: never through a link or junction the command made (Node's recursive readdir follows a
  // junction on Windows).
  const count = async folder => {
    let total = 0;
    for (const entry of await fs.readdir(folder, { withFileTypes: true }).catch(() => [])) {
      if (entry.isSymbolicLink()) continue;
      total += entry.isDirectory() ? await count(path.join(folder, entry.name)) : entry.isFile() ? 1 : 0;
    }
    return total;
  };
  const files = await count(temp);
  if (!files) return undefined;
  const names = (await fs.readdir(temp)).sort();
  const shown = names.slice(0, 10).join('、') + (names.length > 10 ? `等 ${names.length} 项` : '');
  return `这条命令的临时文件夹（TMPDIR）随它结束删了：里面有 ${files} 个文件，最上层是 ${shown}；两条命令之间要留的写进候选`;
}
/** Removes a command's temporary folder; a file still held open by another program stays, the result stands. */
async function removeTemp(temp) {
  await fs.rm(temp, { recursive: true, force: true, maxRetries: 2 }).catch(() => {});
}
/** What a sandboxed command inherits: enough for Windows and Python to start, no credentials (as sandbox_backend.py). */
function commandEnvironment(candidate, temp) {
  const keep = ['SYSTEMROOT', 'WINDIR', 'COMSPEC', 'PATHEXT', 'PATH', 'TEMP', 'TMP', 'SYSTEMDRIVE', 'PROGRAMDATA',
    'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'LANG', 'HOME', 'USERPROFILE'];
  const env = Object.fromEntries(Object.entries(process.env).filter(([key]) => keep.includes(key.toUpperCase())));
  // A core candidate's commands get their own temporary folder (commandTemp) as TMPDIR, and their Pythons make folders
  // they can use (src/asuna/sandbox_site). TEMP and TMP stay the candidate's `.tmp`, where DSH's Windows runner keeps
  // its shared ACL lock files (as sandbox_backend.environment).
  const site = candidate && path.join(candidate, 'src', 'asuna', 'sandbox_site');
  const shared = temp && path.dirname(temp);
  const own = site ? { TEMP: shared, TMP: shared, TMPDIR: temp, PYTHONPATH: site } : {};
  // A nested `python3` falls through PATH to the Windows Python install manager, which would install a whole
  // Python into the candidate (it has no LOCALAPPDATA here); it answers "no runtimes" instead.
  // As sandbox_backend.GIT_CONFIG: on Windows git uses its bundled OpenSSL (Schannel has no credentials under the
  // restricted token) and no credential helper (they start through sh.exe, which cannot start there) (ADR-065).
  const tls = process.platform === 'win32' ? { GIT_CONFIG_COUNT: '2', GIT_CONFIG_KEY_0: 'http.sslBackend',
    GIT_CONFIG_VALUE_0: 'openssl', GIT_CONFIG_KEY_1: 'credential.helper', GIT_CONFIG_VALUE_1: '' } : {};
  return { ...env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1',
    PYTHON_MANAGER_AUTOMATIC_INSTALL: 'false', ...tls, ...own };
}
async function run(command, args, options = {}) {
  return new Promise((resolve, reject) => {
    const { runMs, input, ...spawnOptions } = options;
    const child = spawn(command, args, { windowsHide: true, ...spawnOptions, stdio: [input === undefined ? 'ignore' : 'pipe', 'pipe', 'pipe'] });
    if (input !== undefined) child.stdin.end(input);
    let stdout = '', stderr = '', limited = false;
    const collect = (key, data) => {
      if (stdout.length + stderr.length + data.length > 262144) { limited = true; child.kill(); return; }
      if (key === 'stdout') stdout += data; else stderr += data;
    };
    child.stdout.on('data', data => collect('stdout', data)); child.stderr.on('data', data => collect('stderr', data));
    // A command given its own time (development_run) is stopped then and says so; others keep the floor's 90 s.
    let timedOut = false;
    const timer = setTimeout(() => { if (runMs) timedOut = true; else limited = true; child.kill(); }, runMs ?? 90000);
    child.on('error', error => { clearTimeout(timer); reject(error); });
    child.on('exit', code => { clearTimeout(timer); resolve({ exit_code: code, stdout, stderr, limited,
      ...(runMs ? { timed_out: timedOut } : {}) }); });
  });
}

// The publication scan's own time: it reads every changed file, at about ten thousand lines a second.
const SCAN_MS = 300000;

/** The git checkout that keeps a project's source: { prefix, git } (prefix: the source inside it, '' or ending in /),
 * or undefined when git does not keep it (no repository, or the source lies in an ignored folder). */
async function repositoryOf(source) {
  const top = await run('git', ['rev-parse', '--show-toplevel'], { cwd: source });
  if (top.exit_code !== 0) return undefined;
  const root = top.stdout.trim(), git = (args, env = {}) => run('git', args, { cwd: root, env: { ...process.env, ...env } });
  const inside = path.relative(root, path.resolve(source)).split(path.sep).join('/');
  if (inside && (await git(['check-ignore', '-q', '--', inside])).exit_code === 0) return undefined;
  return { prefix: inside ? inside + '/' : '', git, root };
}

export class PublicationFloor {
  constructor(config, root = dataRoot(null, config)) {
    this.config = config;
    this.dataRoot = root;
    // Each profile has its own data folder, so it can never select or publish another profile's artifacts.
    // Candidates (work/) and their baselines (state) are always in the same folder: a candidate found without
    // its baseline would read as every file deleted, and publishing that would delete them from the source.
    this.base = floorState(root, config);
    this.workRoot = path.join(root, 'work');
    this.activationFile = path.join(this.base, 'activation.json');
    this.projects = new Map((config.projects ?? []).map(project => [project.id, project]));
    this.serial = Promise.resolve();
    this.coreProbe = null;
    this.personaProbe = null;
  }

  /** Core lends the floor a settings check for a core candidate's worker (see prepare). Returns the release. */
  setCoreProbe(probe) {
    this.coreProbe = probe;
    return () => { if (this.coreProbe === probe) this.coreProbe = null; };
  }

  /** Core lends the floor its running worker's reading of a persona package (see prepare). Returns the release. */
  setPersonaProbe(probe) {
    this.personaProbe = probe;
    return () => { if (this.personaProbe === probe) this.personaProbe = null; };
  }

  /** The selection record (activation.json): each project's published selection (`projects`) and the one that last ran (`active`). */
  async selected() { return json(this.activationFile, { projects: {}, active: {} }); }

  /** A project's frozen copies that nothing needs, removed (ADR-141): kept are those activation.json names (the
   *  selected and the active entry, and the previous of each) and the newest KEEP_FROZEN. A folder that cannot be
   *  removed stays for the next sweep. Returns the names removed. */
  async sweepFrozen(projectId) {
    const dir = path.join(this.base, 'development', projectId, 'frozen');
    const names = await fs.readdir(dir).catch(() => []);
    const selected = await this.selected();
    const named = new Set([selected.projects?.[projectId], selected.active?.[projectId]]
      .flatMap(entry => entry ? [entry.candidate, entry.previous?.candidate] : []).filter(Boolean));
    const dated = await Promise.all(names.map(async name =>
      ({ name, at: (await fs.stat(path.join(dir, name)).catch(() => null))?.mtimeMs ?? Infinity })));
    const newest = new Set(dated.sort((a, b) => b.at - a.at).slice(0, KEEP_FROZEN).map(entry => entry.name));
    const removed = [];
    for (const { name } of dated) {
      if (named.has(name) || newest.has(name)) continue;
      const done = await fs.rm(path.join(dir, name), { recursive: true, force: true, maxRetries: 2 })
        .then(() => true, () => false);
      if (done) removed.push(name);
    }
    return removed;
  }

  /** sweepFrozen for every project that has frozen copies: at each Host start. */
  async sweepAll() {
    const projects = await fs.readdir(path.join(this.base, 'development')).catch(() => []);
    const removed = {};
    for (const id of projects) removed[id] = await this.sweepFrozen(id).catch(() => []);
    return removed;
  }

  /** What runs for a project now: its selection once installed (APPLIED or ACTIVE), else the one that last ran. */
  async effective(id) {
    const selected = await this.selected(), pending = selected.projects[id];
    return pending && pending.state !== 'HOST_RESTART_REQUIRED' ? pending : selected.active?.[id];
  }

  /** The worker's Python package: the core selection's, else this package's own. */
  async workerPath() {
    return (await this.effective('core'))?.workerPath ?? path.join(packageRoot, 'python');
  }

  /** The persona package's skill folders, from its selected artifact. */
  async skillPaths(persona) {
    return (await this.persona(persona)).skill_directories;
  }

  /** Every persona path resolves against the published package artifact when one is selected. */
  async persona(persona) {
    const root = (await this.effective(this.config.defaultProject))?.packageRoot;
    return resolvePersona(persona, root ?? persona.resource_root);
  }

  /** A channel plugin's paths, against its own published artifact when one is selected. */
  async channel(channel) {
    const root = (await this.effective(channel.project))?.packageRoot;
    return resolveChannel(channel, root ?? channel.resource_root);
  }

  /** The worker has started on the selections: each APPLIED one becomes ACTIVE, the one that last ran (index.js calls this once the worker is ready). */
  async workerReady(projectId) {
    const selected = await this.selected(); selected.active ??= {};
    const activated = [];
    for (const [id, value] of Object.entries(selected.projects)) {
      if (projectId && id !== projectId) continue;
      if (value.state !== 'APPLIED' && value.state !== 'ACTIVE') continue;
      value.state = 'ACTIVE'; value.activated_at ??= new Date().toISOString(); delete value.boots;
      selected.active[id] = value; activated.push(value);
    }
    await atomic(this.activationFile, selected); return activated;
  }

  /** The writable development copy of a channel plugin's adapter: her integration_* tools work there. */
  async integrationProject(channel) {
    // A profile that has not made the channel a development project (a fresh install) has no integration copy.
    if (!channel?.integration_directory || !this.projects.has(channel.project)) return null;
    const project = await this.ensure(channel.project);
    const directory = path.resolve(project.candidate, channel.integration_directory);
    if (!inside(project.candidate, directory)) throw new Error('CHANNEL_INTEGRATION_PATH_INVALID');
    return directory;
  }

  /** The local checkout: the repository project's source root, or undefined when this Host has none. */
  checkout() {
    const repository = [...this.projects.values()].find(project => project.format === 'repository');
    return repository ? path.resolve(repository.root) : undefined;
  }

  /** A development project by id, refused in words when this Host has no such project. */
  async ensure(id = this.config.defaultProject) {
    const project = this.projects.get(id);
    if (!project || !/^[a-z][a-z0-9-]{0,50}$/.test(id)) {
      const ids = [...this.projects.keys()];
      throw new Error('DEVELOPMENT_PROJECT_NOT_AUTHORIZED: ' + (!ids.length
        ? '这个 Host 没有配置任何开发项目——不是参数的问题；重试也一样：不改代码能做的先做，要改的写进报告'
        : (id === undefined ? '没写 project，这个 Host 也没有默认项目' : `没有项目 ${given(id)}`)
          + `；有的是 ${ids.join('、')}，project 写其中一个`
          + (this.config.defaultProject ? `（不写就是 ${this.config.defaultProject}）` : '')));
    }
    const source = path.resolve(project.root);
    if (!await exists(source)) throw new Error(`DEVELOPMENT_PROJECT_ROOT_MISSING: 项目 ${id} 配置的源目录不存在或读不了——`
      + '这是 Host 的配置问题，不是参数的问题；重试也一样：换个项目做，或把要改的写进报告，请 owner 修好配置');
    const candidate = path.join(this.workRoot, 'self-development', id);
    const baselineFile = path.join(this.base, 'development', id, 'baseline.json');
    const baseline = await json(baselineFile, {});
    let sourceFiles = await files(source);
    if (project.format === 'repository') {
      const known = await tracked(source);
      sourceFiles = new Map([...sourceFiles].filter(([relative]) => known.has(relative)));
    }
    for (const [relative, prior] of Object.entries(baseline)) {
      if (sourceFiles.has(relative)) continue;
      const target = path.resolve(candidate, relative);
      if (!inside(candidate, target)) throw new Error(`DEVELOPMENT_BASELINE_PATH_INVALID: 项目 ${id} 的基线记录里有一条路径 `
        + `${given(relative)} 落在候选目录外——这是程序的状态坏了，不是参数的问题；重试也一样：把这件事写进报告，请 owner 检查`);
      if (await exists(target) && hash(await fs.readFile(target)) === prior) {
        await fs.unlink(target); delete baseline[relative];
      }
    }
    for (const [relative, file] of sourceFiles) {
      if (!inProject(project, relative)) continue;
      const target = path.join(candidate, relative), prior = baseline[relative];
      const present = await exists(target), current = present ? hash(await fs.readFile(target)) : null;
      if (present && current !== prior || !present && prior) continue;
      await fs.mkdir(path.dirname(target), { recursive: true }); await fs.copyFile(file, target);
      baseline[relative] = hash(await fs.readFile(file));
    }
    await atomic(baselineFile, baseline);
    await mirrorReferences(project, sourceFiles, candidate);
    return { ...project, source, candidate, baselineFile, baseline };
  }

  /** One development_* tool call on a project's candidate copy. */
  async call(tool, args = {}, origin = {}, author = undefined) {
    const execute = async () => {
      const project = await this.ensure(args.project);
      const safePath = async (relative, writing = false) => {
        const denied = why => new Error('DEVELOPMENT_PATH_DENIED: ' + why);
        if (typeof relative !== 'string' || !relative)
          throw denied(`path 要是非空字符串（给的是 ${given(relative)}）；写项目里的相对路径，如 development_files 列出的 path`);
        if (relative.includes('\\')) throw denied(`${given(relative)} 用了反斜杠；路径分隔用正斜杠 /，如 src/a.py`);
        if (path.isAbsolute(relative)) throw denied(`${given(relative)} 是绝对路径；写相对于项目根的路径，如 development_files `
          + '列出的 path（/task 只在 development_run 的 argv 里指候选目录）');
        const result = path.resolve(project.candidate, relative);
        const normalized = path.relative(project.candidate, result).split(path.sep).join('/');
        if (!inside(project.candidate, result)) throw denied(`${given(relative)} 落在项目候选外面（或就是项目根）；写项目里的文件路径，不要用 ..`);
        if (privateName(normalized)) throw denied(`${given(relative)} 是私密文件（.env、local.json、*.local.json、credentials.json、`
          + 'secrets.json、*.key、*.pem、*.p12、*.pfx），development_* 不读也不写；重试也一样：不用它继续');
        if (writing && isReference(project, normalized)) throw denied(`${normalized} 是别的包，在这里只给测试用，跟主干保持一样、不发布；`
          + '要改它，换成它自己的项目（development_files 结果里的 projects）');
        if (writing && protectedPaths.has(normalized)) throw denied(`${normalized} 是发布底座的文件（启动器、打包和安装脚本、floor 和它导入的模块），`
          + 'development_write 不能改；重试也一样：不改它，需要改就写进报告，请 owner 改');
        let parent = result;
        while (!await exists(parent)) parent = path.dirname(parent);
        const real = await fs.realpath(parent), root = await fs.realpath(project.candidate);
        if (real !== root && !inside(root, real)) throw new Error(`DEVELOPMENT_SYMLINK_DENIED: ${given(relative)} `
          + '经过一个指向候选目录外的链接；重试也一样：换一条不经过这个链接的路径');
        return result;
      };
      if (tool === 'development_files') {
        const current = await files(project.candidate);
        const offset = args.offset ?? 0, limit = args.limit ?? 100, prefix = args.prefix ?? '';
        if (!Number.isSafeInteger(offset) || offset < 0 || !Number.isSafeInteger(limit) || limit < 1 || limit > 100 || typeof prefix !== 'string')
          throw new Error('DEVELOPMENT_PAGE_INVALID: ' + [
            !Number.isSafeInteger(offset) || offset < 0 ? `offset 是 ${given(offset)}，只能是 0 或更大的整数` : '',
            !Number.isSafeInteger(limit) || limit < 1 || limit > 100 ? `limit 是 ${given(limit)}，只能 1..100` : '',
            typeof prefix !== 'string' ? `prefix 是 ${given(prefix)}，要是字符串` : ''].filter(Boolean).join('，')
            + '；改了再列，下一页用上次结果里的 next_offset');
        const rows = [...current].filter(([name]) => name.startsWith(prefix)).sort(([a], [b]) => a.localeCompare(b));
        // A file she changed whose source also moved after her baseline: publishing it would be refused
        // (EFFECTIVE_PROJECT_CHANGED), so say so before she builds on it (ADR-010 D9).
        const moved = async name => {
          const source = path.join(project.source, name);
          return (await exists(source) ? hash(await fs.readFile(source)) : undefined) !== project.baseline[name];
        };
        const listed = await Promise.all(rows.slice(offset, offset + limit).map(async ([name, file]) => {
          const digest = hash(await fs.readFile(file));
          if (isReference(project, name)) return { path: name, sha256: digest, reference: true };
          const changed = digest !== project.baseline[name];
          return { path: name, sha256: digest, changed, ...(changed && await moved(name) ? { stale: true } : {}) };
        }));
        const deleted = Object.keys(project.baseline).filter(name => !current.has(name));
        const staleDeleted = (await Promise.all(deleted.map(async name => await moved(name) ? name : null))).filter(Boolean);
        return { project: project.id, candidate: project.candidate, projects: [...this.projects.keys()],
          total: rows.length, next_offset: offset + limit < rows.length ? offset + limit : null,
          files: listed, deleted, ...(staleDeleted.length ? { stale_deleted: staleDeleted } : {}),
          ...(listed.some(row => row.stale) || staleDeleted.length ? { stale_note: 'stale：你改过这个文件，'
            + '而它的源在你的基线之后也变了，照现在这样发布会被拒绝（EFFECTIVE_PROJECT_CHANGED）。先把它恢复成你最初读到的原样，'
            + '下一次 development_* 调用会换上新的源版本，再在新版本上重做你的改动' } : {}),
          selected: await this.selected() };
      }
      if (tool === 'development_read') {
        const file = await safePath(args.path);
        try {
          const size = (await fs.stat(file)).size;
          if (size > 262144) throw new Error(`DEVELOPMENT_READ_LIMIT: ${given(args.path)} 有 ${size} 字节（约 `
            + `${Math.ceil(size / 1024)} KiB），development_read 一次最多 256 KiB；重试也一样：用 development_run 跑 python3 只读需要的那一段`);
          const bytes = await fs.readFile(file); return { path: args.path, text: bytes.toString('utf8'), sha256: hash(bytes) };
        } catch (error) { throw pathFault(error, project, args.path, false); }
      }
      if (tool === 'development_write') {
        const file = await safePath(args.path, true);
        if (typeof args.text !== 'string') throw new Error(`DEVELOPMENT_WRITE_LIMIT: text 要是字符串（给的是 ${given(args.text)}）；`
          + '把文件的全部内容作为一个字符串传');
        if (Buffer.byteLength(args.text) > 1048576) throw new Error(`DEVELOPMENT_WRITE_LIMIT: text 有 ${Buffer.byteLength(args.text)} `
          + '字节，一次最多 1 MiB（1048576 字节）；拆成几个文件写，或删掉用不着的部分');
        try { await fs.mkdir(path.dirname(file), { recursive: true }); }
        catch (error) { throw pathFault(error, project, args.path, 'mkdir'); }
        try { await fs.writeFile(file, args.text, { flag: args.overwrite ? 'w' : 'wx' }); }
        catch (error) { throw pathFault(error, project, args.path, true); }
        return { path: args.path, written: true, sha256: hash(args.text) };
      }
      if (tool === 'development_run') {
        const argvInvalid = why => new Error('DEVELOPMENT_ARGV_INVALID: ' + why);
        if (!Array.isArray(args.argv) || !args.argv.length)
          throw argvInvalid(`argv 要是非空的字符串数组（给的是 ${given(args.argv)}）；如 ["python3", "/task/check.py"]`);
        if (args.argv.length > 40) throw argvInvalid(`argv 有 ${args.argv.length} 项，最多 40 项；把长参数写进脚本（development_write）再运行它`);
        const bad = args.argv.findIndex(a => typeof a !== 'string' || a.includes('\0'));
        if (bad >= 0) throw argvInvalid(`argv[${bad}] 不是字符串，或含有空字符（\\0）；每一项都写成普通字符串`);
        const seconds = args.timeout ?? 35;
        if (!Number.isInteger(seconds) || seconds < 1 || seconds > 600) throw new Error('DEVELOPMENT_TIMEOUT_INVALID: timeout 是 1 到 600 '
          + `的整数秒（给的是 ${given(args.timeout)}）；不写就是 35 秒`);
        if (args.argv.join('').length > 16000) throw argvInvalid(`argv 合起来 ${args.argv.join('').length} 个字符，最多 16000；`
          + '把长内容写进文件（development_write），让命令去读它');
        // DSH's own sandbox (owner 2026-10-06): the command may write only its candidate. It runs natively on this
        // machine: python3 is the worker's Python, and /task names the candidate folder (as her tools say).
        const sandbox = this.sandbox?.();
        if (!sandbox) throw new Error('SANDBOX_UNAVAILABLE: 这个 Host 没装沙箱提供者，development_run 跑不了命令——不是参数的问题；'
          + '重试也一样：不跑命令能做的先做，要跑命令的那一步写进报告');
        const root = project.candidate.replaceAll('\\', '/');
        const argv = args.argv.map((arg, index) => index === 0 && PYTHONS.has(arg) ? this.config.python ?? this.workerPython
          : arg === '/task' || arg.startsWith('/task/') ? root + arg.slice(5) : arg);
        const confined = await sandbox.confine(argv, { mode: 'workspace-write', workspaceRoot: project.candidate });
        const core = project.format === 'repository';
        const temp = core ? await commandTemp(project.candidate) : undefined;
        let result, removed;
        try {
          result = await run(confined.argv[0], confined.argv.slice(1), { cwd: project.candidate, runMs: seconds * 1000,
            env: commandEnvironment(core ? project.candidate : undefined, temp) });
          if (temp && (result.exit_code !== 0 || result.timed_out)) removed = await tempRemoved(temp);
        } finally {
          if (temp) await removeTemp(temp);
        }
        return { ...result, argv: args.argv, sandbox: 'dsh', writes: 'candidate only', ...(result.timed_out ? { stopped:
          `命令跑满 ${seconds} 秒还没结束，被停下；上面是它停下前的输出。要更久就把 timeout 写大（最多 600 秒），或把活拆小` } : {}),
          ...(removed ? { temp_removed: removed } : {}) };
      }
      if (tool === 'development_publish') return this.publish(project, args.reason ?? '', origin, author);
      throw new Error(`UNKNOWN_DEVELOPMENT_TOOL: 发布底座不认识 ${given(tool)}——程序两边对不上，不是参数的问题；`
        + '重试也一样：不用它能做的先做，没做成的写进报告');
    };
    const pending = this.serial.then(execute); this.serial = pending.catch(() => {}); return pending;
  }

  /** Publish a candidate: refuse changed floor files, probe its boot, pack it and select it: ACTIVE when the package is byte for byte the running one (nothing to load), HOST_RESTART_REQUIRED when JavaScript, package or lock files changed (the launcher installs it at the next start), else APPLIED. */
  async publish(project, reason, origin = {}, author = undefined) {
    // An unattended self-improvement turn never stacks a change on one that has not run yet (ADR-021 D4).
    if (origin.unattended && (await this.selected()).projects?.[project.id]?.state === 'HOST_RESTART_REQUIRED')
      throw new Error(`DEVELOPMENT_PUBLISH_WAITING_RESTART: 项目 ${project.id} 上一次发布的改动还在等宿主重启，`
        + '重启前，没人在场时的自我开发不能再往它发布，免得没验过的改动叠上去；重试也一样：这次改动留在候选里，'
        + '这一段做别的项目或只读检查，重启生效、验过以后再发布');
    // The reason becomes the commit message of a public repository: nothing on her list and no number shaped like
    // a QQ or group number goes into it. Refused before anything is frozen, packed or selected. (Where the publication
    // scan runs, it checks the reason again with the release's own rules, publicationFindings.)
    const leaks = privateWords.findings(reason, privateWords.load(this.dataRoot));
    if (leaks.length) throw new Error(`PUBLISH_REASON_NAMES_PRIVATE: 发布说明会成为公开仓库的提交信息，${privateWords.describe(leaks)}；`
      + '改写成「某个群」「那一条私聊」这样的说法，细节记在你自己的流水里，再发布；这次什么都没发布');
    // Anything else in the candidate (logs, scratch folders, a tool's own install) is work, not the project.
    const current = new Map([...await files(project.candidate)].filter(([name]) => inProject(project, name))), hashes = {};
    for (const [name, file] of current) {
      let bytes = await fs.readFile(file);
      // The project keeps text with LF line endings (.gitattributes); a script run on Windows writes CRLF. A text file
      // she changed (no NUL byte, as git tells text) is stored with LF before it is hashed, frozen and copied out.
      if (hash(bytes) !== project.baseline[name] && !bytes.subarray(0, 8000).includes(0) && bytes.includes('\r\n')) {
        bytes = Buffer.from(bytes.toString('latin1').replaceAll('\r\n', '\n'), 'latin1'); await fs.writeFile(file, bytes);
      }
      hashes[name] = hash(bytes);
    }
    const touched = Object.keys(hashes).filter(name => hashes[name] !== project.baseline[name]);
    const gone = Object.keys(project.baseline).filter(name => !(name in hashes));
    // What the source's repository ignores is not the project (a copy the Host writes into her candidate, generated
    // files): it is neither published nor committed, so what lands in the source is what is committed.
    const ignored = new Set(await this.ignoredPaths(project, [...touched, ...gone]));
    const changed = touched.filter(name => !ignored.has(name)), deleted = gone.filter(name => !ignored.has(name));
    const left = ignored.size ? { ignored_files: [...ignored], ignored_note: '这几个路径被仓库的 .gitignore 排除，不算项目的文件：'
      + '没有发布，也不进提交，留在你的候选里' } : {};
    if (!changed.length && !deleted.length) return { state: 'NO_CHANGES', project: project.id, ...left };
    // What she changes becomes part of a public repository: the checks that guard main, refused before anything is
    // frozen, packed, selected or committed. They cover what is committed; an ignored path never leaves her machine.
    const scanned = await this.publicationFindings(project, changed, reason);
    if (scanned.reasonFound.length) throw new Error(`PUBLISH_REASON_NAMES_PRIVATE: 发布说明会成为公开仓库的提交信息，`
      + `${scanned.reasonFound.join('；')}；改写成「某个群」「那一条私聊」这样的说法再发布；这次什么都没发布`);
    if (scanned.found.length) throw new Error(`PUBLISH_CONTENT_NAMES_PRIVATE: 候选里改动的文件会进公开仓库：${scanned.found.join('；')}`
      + '；换成占位（测试夹具里那套 900000xxx 号码、「这个人格」这样的说法）再发布；这次什么都没发布');
    for (const name of [...changed, ...deleted]) {
      if (protectedPaths.has(name)) throw new Error(`DEVELOPMENT_FLOOR_PROTECTED: ${name} 是发布底座的文件，候选里它被改了或删了，`
        + '发布不能替换它；撤销对它的改动（删了的恢复原样）再发布，做不到就写进报告，请 owner 处理');
      const source = path.join(project.source, name);
      const actual = await exists(source) ? hash(await fs.readFile(source)) : undefined;
      if (actual !== project.baseline[name]) throw new Error(`EFFECTIVE_PROJECT_CHANGED: ${name} 你改过（或删了），而它的源在你的基线`
        + '之后也变了，发布会盖掉那次变化；重试也一样：把它恢复成你最初读到的原样，下一次 development_* 调用会换上新的源版本，'
        + '在新版本上重做你的改动再发布；做不到就写进报告，请 owner 合并');
    }
    const identity = hash(JSON.stringify(Object.entries(hashes).sort()));
    const frozen = path.join(this.base, 'development', project.id, 'frozen', identity);
    if (!await exists(frozen)) {
      for (const [name, file] of current) { const target = path.join(frozen, name);
        await fs.mkdir(path.dirname(target), { recursive: true }); await fs.copyFile(file, target); }
    }
    const prepared = await this.prepare(project, frozen);
    if (prepared.boot_probe.exit_code !== 0) return { state: 'BOOT_FAILED', candidate: identity,
      project: project.id, changed_files: changed, activated: false, ...prepared };
    const destination = path.join(prepared.packageRoot, '.runtime/packages'); await fs.mkdir(destination, { recursive: true });
    const packed = process.platform === 'win32'
      ? await run('cmd.exe', ['/d', '/s', '/c', 'npm.cmd pack --ignore-scripts --json --pack-destination .runtime/packages'], { cwd: prepared.packageRoot })
      : await run('npm', ['pack', '--ignore-scripts', '--json', '--pack-destination', '.runtime/packages'], { cwd: prepared.packageRoot });
    if (packed.exit_code !== 0) return { state: 'PACK_FAILED', project: project.id, boot_probe: packed, activated: false };
    const packageInfo = JSON.parse(packed.stdout)[0];
    const artifact = path.join(destination, packageInfo.filename), bytes = await fs.readFile(artifact);
    const addressed = path.join(destination, packageInfo.filename.replace('.tgz', '-' + hash(bytes).slice(0, 12) + '.tgz'));
    await fs.copyFile(artifact, addressed);
    // A channel plugin's python/ is imported once by the worker, like the plugin's own JavaScript.
    const restartRequired = [...touched, ...gone].some(name => /(^|\/)(package(?:-lock)?\.json|cordis\.patch\.yml|uv\.lock|pyproject\.toml)$/.test(name)
      || /\.(?:js|mjs|ts|tsx|jsx)$/.test(name) || project.format === 'package' && name.startsWith('python/'));
    const selected = await this.selected();
    // A package byte for byte the one running (her change lay outside its `files`, docs/ for one) has nothing new to
    // load: it is selected as already running, so no worker or Host restart follows it.
    const same = selected.active?.[project.id]?.sha256 === hash(bytes);
    const published = new Date().toISOString();
    // Each publication has its own receipt: the same content published again (a revert) is another publication.
    const value = { candidate: identity, packageRoot: prepared.packageRoot, workerPath: prepared.workerPath,
      artifact: addressed, sha256: hash(bytes), state: same ? 'ACTIVE' : restartRequired ? 'HOST_RESTART_REQUIRED' : 'APPLIED',
      project: project.id, changed_files: changed, deleted_files: deleted, reason,
      receipt_id: 'self-publish-' + identity.slice(0, 32) + '-' + published.replace(/[-:.]/g, ''), origin,
      content_check: scanned.check, ...(scanned.scan && { content_scan: scanned.scan }),
      published_at: published, boot_probe: prepared.boot_probe };
    // No rollback pointer. The next successful publication advances this record.
    // The last selection that actually ran: the launcher returns to it when this one never starts (§6.4).
    const previous = selected.active?.[project.id];
    if (previous) { const { previous: _older, boots: _boots, ...kept } = previous; value.previous = kept; }
    if (same) { value.activated_at = value.published_at; selected.active[project.id] = value; }
    selected.projects[project.id] = value; await atomic(this.activationFile, selected);
    await this.sweepFrozen(project.id).catch(() => []);      // ADR-141: the new copy is named now, so it stays
    // Updating authorized source does not alter the already loaded artifact.
    for (const name of deleted) await fs.unlink(path.join(project.source, name));
    for (const name of changed) { const target = path.join(project.source, name);
      await fs.mkdir(path.dirname(target), { recursive: true }); await fs.copyFile(current.get(name), target); }
    // An ignored path keeps the baseline the source gave it: the source did not take her copy.
    for (const name of ignored) { if (name in project.baseline) hashes[name] = project.baseline[name]; else delete hashes[name]; }
    await atomic(project.baselineFile, hashes);
    // `activated`: this publication is what runs now. A package byte for byte the running one is, with nothing swapped
    // (`unchanged`); a persona or channel one becomes it in the Host's in-place apply (index.js applyInPlace).
    return { ...value, activated: same, ...(same && { unchanged: true }), ...left,
      ...await this.commitPublished(project, [...changed, ...deleted], reason, identity, author) };
  }

  /** The names (relative to the project) that the repository keeping its source ignores; none where git does not keep
   * it. A tracked file is never ignored. NUL-separated both ways, so any file name comes back as it is. */
  async ignoredPaths(project, names) {
    const repository = names.length ? await repositoryOf(project.source).catch(() => undefined) : undefined;
    if (!repository) return [];
    const asked = await run('git', ['check-ignore', '--stdin', '-z'], { cwd: repository.root,
      input: names.map(name => repository.prefix + name + '\0').join('') });
    // 0: some are ignored, 1: none; anything else is git failing, and the commit then says what went wrong.
    if (asked.exit_code !== 0) return [];
    return asked.stdout.split('\0').filter(Boolean).map(name => name.slice(repository.prefix.length));
  }

  /** The checks that guard main, on the files her candidate changes and on her reason, before anything is published
   * (tools/publication_scan.py: the private list in every file and name; the release's personal-data and persona-name
   * checks in what it ships). Returns { found: her words for each hit (file, line, category, never the word),
   * reasonFound, check: what the receipt says was checked, scan: which version of the checks ran }. A source outside
   * this Host's checkout, or a checkout without the scan, is skipped and the receipt says so; a scan that is there but
   * cannot run, or cannot read a changed file, refuses the publication. */
  async publicationFindings(project, changed, reason) {
    const checkout = this.checkout();
    if (!checkout) return { found: [], reasonFound: [], check: 'skipped: this Host has no checkout' };
    const relative = path.relative(checkout, path.resolve(project.source));
    if (relative.startsWith('..') || path.isAbsolute(relative))
      return { found: [], reasonFound: [], check: 'skipped: the source is not in this Host\'s checkout' };
    const python = this.config.python ?? this.workerPython, tool = path.join(checkout, 'tools', 'publication_scan.py');
    const failed = why => new Error(`PUBLISH_CONTENT_CHECK_FAILED: 发布前的隐私检查没跑成（${why}）——不是你改动的问题；`
      + '这次什么都没发布，重试也一样的话写进报告，请 owner 看');
    if (!await exists(tool)) return { found: [], reasonFound: [], check: 'skipped: this checkout has no tools/publication_scan.py' };
    if (!python) throw failed('不知道用哪个 Python 跑它');
    const request = path.join(this.base, 'development', project.id, 'publication-scan.json');
    await fs.mkdir(path.dirname(request), { recursive: true });
    await fs.writeFile(request, JSON.stringify({ root: path.resolve(project.candidate),
      prefix: relative.split(path.sep).join('/'), paths: changed, reason }));
    const result = await run(python, [tool, request], { runMs: SCAN_MS,
      env: { ...process.env, ASUNA_DATA_ROOT: this.dataRoot } });
    if (result.timed_out) throw failed(`${SCAN_MS / 1000} 秒内没扫完`);
    if (result.limited) throw failed('它的输出超过了上限');
    let answer;
    try { answer = JSON.parse(result.stdout); } catch { answer = undefined; }
    if (result.exit_code !== 0 || !Array.isArray(answer?.findings))
      throw failed(String(result.stderr || '').trim().split('\n').pop().slice(0, 200) || '没有回答');
    // A changed file it could not read is unchecked, never clean.
    if (Array.isArray(answer.unread) && answer.unread.length)
      throw failed(`改动的文件里有 ${answer.unread.length} 个读不到：${answer.unread.slice(0, 5).join('、')}`);
    const words = { account_id: '有一串像账号或群号的数字', private_address: '有内网地址', denylist: '有不公开清单上的东西',
      timezone: '有时区名', persona_name: '有人格的名字（这里的文件要跟人格无关）' };
    const say = item => (String(item.category).startsWith('listed:')
      ? `有名单上的词（${item.category.slice(7)} 类，名单第 ${item.entry} 行）` : words[item.category] ?? '有不该进公开仓库的东西');
    const found = answer.findings.map(item => `${item.path ?? '一个文件的名字里'}${item.line ? ` 第 ${item.line} 行` : '（文件名）'}`
      + say(item));
    if (answer.total > found.length) found.push(`一共 ${answer.total} 处，上面是前 ${found.length} 处`);
    return { found, reasonFound: (answer.reason ?? []).map(item => `第 ${item.line} 行${say(item)}`),
      ...(typeof answer.scan === 'string' && { scan: answer.scan }),
      check: answer.list === 'missing' ? 'checked without a private list (not configured on this machine): the release checks ran, the list did not'
        : 'checked' };
  }

  /** Her publication committed where it was copied, under her name (`author` {name, email}, the character's git name),
   * so the checkout holds no change of hers waiting for someone to commit it. Only the published paths are committed
   * (others' staged work stays as it was); a source git does not track is left alone. A commit that fails is reported
   * in the receipt and never fails the publication, which is already selected; her paths are unstaged again, so
   * nobody else's commit takes them in. */
  async commitPublished(project, names, reason, identity, author) {
    try {
      const repository = await repositoryOf(project.source);
      if (!repository) return {};
      const { git } = repository, paths = names.map(name => repository.prefix + name);
      const who = author?.name && author?.email ? { GIT_AUTHOR_NAME: author.name, GIT_AUTHOR_EMAIL: author.email,
        GIT_COMMITTER_NAME: author.name, GIT_COMMITTER_EMAIL: author.email } : {};
      const message = (reason.trim() || 'Self-development publication')
        + `\n\nPublished from her candidate (${project.id} ${identity.slice(0, 12)}).`;
      const added = await git(['add', '-A', '--', ...paths]);
      const made = added.exit_code === 0 ? await git(['commit', '-q', '--only', '-m', message, '--', ...paths], who) : added;
      if (made.exit_code !== 0) {
        await git(['reset', '-q', '--', ...paths]);
        return { commit_error: (made.stderr || made.stdout).trim().slice(0, 300) };
      }
      return { commit: (await git(['rev-parse', '--short', 'HEAD'])).stdout.trim() };
    } catch (error) { return { commit_error: String(error.message ?? error).slice(0, 300) }; }
  }

  /** Check and pack a frozen candidate: its package.json, exports and composition against the running ones, and a boot probe that imports it. */
  async prepare(project, frozen) {
    const target = project.format === 'repository' ? path.join(frozen, 'packages/cognition-core') : frozen;
    // A file of the package as her development tools name it (relative to the project).
    const at = name => path.relative(frozen, path.join(target, name)).split(path.sep).join('/');
    const packageJson = async () => {
      try { return await json(path.join(target, 'package.json'), null); }
      catch (error) { throw new Error(`PACKAGE_JSON_MISSING_OR_INVALID: ${at('package.json')} 不是合法的 JSON（${String(error.message).slice(0, 200)}）；改好再发布`); }
    };
    if (project.id === 'core' && project.format === 'repository') {
      const manifest = await json(path.join(packageRoot, 'runtime-manifest.json'));
      for (const [source, destination] of manifest.files) {
        const output = path.join(target, destination);
        if (!await exists(path.join(frozen, source))) throw new Error(`DEVELOPMENT_RUNTIME_FILE_MISSING: 候选里没有 ${source}，`
          + 'runtime-manifest.json 要把它打进运行时；恢复这个文件再发布');
        await fs.mkdir(path.dirname(output), { recursive: true }); await fs.copyFile(path.join(frozen, source), output);
      }
      if (!await exists(path.join(frozen, 'src/asuna'))) throw new Error('DEVELOPMENT_RUNTIME_FILE_MISSING: 候选里没有 src/asuna，'
        + 'worker 的模块都在那里；恢复它再发布');
      const bundled = new Set(manifest.files.map(([source]) => source));
      const excludedModule = /^(?:ui(?:_.*)?|dsh_lane|provider_proxy|cli|native_ui|doctor|.*_trials?|review.*|reporting|experiments|behavior_trials)\.py$/;
      for (const [name, file] of await files(path.join(frozen, 'src/asuna'))) {
        if (name.endsWith('.py') && !excludedModule.test(name) && !bundled.has('src/asuna/' + name)) {
          const output = path.join(target, 'python/asuna', name);
          await fs.mkdir(path.dirname(output), { recursive: true }); await fs.copyFile(file, output);
        }
      }
      await fs.copyFile(path.join(packageRoot, 'python/pyproject.toml'), path.join(target, 'python/pyproject.toml'));
    }
    if (project.id === 'core') {
      const trusted = await json(path.join(packageRoot, 'package.json'));
      const proposed = await packageJson();
      if (!proposed) throw new Error(`PACKAGE_JSON_MISSING_OR_INVALID: 候选里没有 ${at('package.json')}（或它是空的）；恢复它再发布`);
      if (proposed.type !== 'module') throw new Error(`DEVELOPMENT_FLOOR_MODULE_TYPE_PROTECTED: ${at('package.json')} 的 type 是 `
        + `${given(proposed.type)}，必须是 "module"（发布底座靠它加载）；改回 "module" 再发布`);
      for (const key of ['./floor', './recovery', './persistence', './projection-cache', './compaction-engine']) {
        if (proposed.exports?.[key] !== trusted.exports[key]) throw new Error(`DEVELOPMENT_FLOOR_EXPORT_PROTECTED: ${at('package.json')} `
          + `的 exports["${key}"] 是 ${given(proposed.exports?.[key])}，必须保持 ${given(trusted.exports[key])}（cordis.patch.yml 装它，Host 靠它启动）；改回再发布`);
      }
      const composition = path.join(target, 'cordis.patch.yml');
      if (!await exists(composition) || !(await fs.readFile(composition)).equals(await fs.readFile(path.join(packageRoot, 'cordis.patch.yml'))))
        throw new Error(`DEVELOPMENT_FLOOR_COMPOSITION_PROTECTED: ${at('cordis.patch.yml')} 和正在运行的不一样（或缺了）；它决定 Host `
          + '装哪些插件，只能由 owner 改：撤销你对它的改动再发布，做不到就写进报告，请 owner 处理');
    }
    const workerPath = project.id === 'core' ? path.join(target, 'python') : null;
    let probe = { exit_code: 0, stdout: 'Persona resources packaged; existing live self heads preserved.', stderr: '' };
    for (const [name, file] of await files(target)) {
      if (name.endsWith('.js') || name.endsWith('.mjs')) {
        probe = await run(process.execPath, ['--check', file]); if (probe.exit_code !== 0) return { packageRoot: target, workerPath, boot_probe: probe };
      }
    }
    // Syntax alone is not a start: import the plugin entry as the Host would, and read its structure.
    const manifest = await packageJson();
    if (!manifest) return { packageRoot: target, workerPath, boot_probe: { exit_code: 1, stdout: '',
      stderr: `PACKAGE_JSON_MISSING_OR_INVALID: 候选里没有 ${at('package.json')}（或它是空的），Host 装不上这个包；补上再发布` } };
    const main = typeof manifest.exports === 'string' ? manifest.exports : manifest.exports?.['.'] ?? manifest.main;
    if (typeof main === 'string') {
      const optional = async name => await exists(path.join(target, name)) ? path.join(target, name) : '-';
      // A persona's id is her state's identity: a candidate keeps the id its source already has.
      const persona = (await json(path.join(project.source, 'persona-model.json'), null))?.persona?.id ?? '-';
      const imported = await run(process.execPath, ['--input-type=module', '-e', PROBE, path.resolve(target, main),
        new URL('../package.json', import.meta.url).href, await optional('persona-model.json'), await optional('cordis.patch.yml'),
        persona], { cwd: target, env: { ...process.env, ASUNA_PROBE_LOADER: PROBE_LOADER } });
      if (imported.exit_code !== 0) return { packageRoot: target, workerPath, boot_probe: imported };
      probe = { ...imported, stdout: imported.stdout + probe.stdout };
    }
    if (!workerPath && await exists(path.join(target, 'python'))) {
      // A channel plugin's Python must at least parse before it can be published.
      probe = await run(this.config.python ?? this.workerPython, ['-c', 'import ast, pathlib, sys\n'
        + 'for f in pathlib.Path(sys.argv[1]).rglob("*.py"): ast.parse(f.read_text(encoding="utf-8"), str(f))',
        path.join(target, 'python')]);
      if (probe.exit_code !== 0) return { packageRoot: target, workerPath, boot_probe: probe };
    }
    const model = path.join(target, 'persona-model.json');
    const python = this.config.python ?? this.workerPython;
    if (!workerPath && python && await exists(model)) {
      // The next start loads a persona model through the worker's schema: a model it would refuse is refused here,
      // where it can still be fixed, not at that start (2026-10-16).
      const checked = await run(python, ['-c', 'import json, sys\n'
        + 'from asuna.persona_model import PersonaModelError, validate\n'
        + 'model = json.load(open(sys.argv[1], encoding="utf-8"))\n'
        + 'try:\n    validate(model, (model.get("persona") or {}).get("id"))\n'
        + 'except PersonaModelError as exc:\n    sys.exit(str(exc) + "：下次启动装不上这个人格模型；照这个改 persona-model.json 再发布")\n'
        + 'print("Persona model valid against the running Core.")', model],
        { env: { ...process.env, PYTHONPATH: await this.workerPath(), PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1' } });
      if (checked.exit_code !== 0) return { packageRoot: target, workerPath, boot_probe: checked };
      probe = { ...probe, stdout: probe.stdout + checked.stdout };
    }
    // With Core running, its worker reads a persona package as it would take it, now or at the next start: one it
    // would refuse is refused here, before anything is selected or committed.
    if (!workerPath && this.personaProbe) {
      const read = await this.personaProbe(project.id, target);
      if (read.exit_code !== 0) return { packageRoot: target, workerPath, boot_probe: read };
      probe = { ...probe, stdout: probe.stdout + read.stdout };
    }
    if (workerPath) {
      probe = await run(this.config.python ?? this.workerPython, ['-c', 'import asuna.native_worker; print("Worker imports.")'],
        { cwd: frozen, env: { ...process.env, ASUNA_DATA_ROOT: this.dataRoot, PYTHONPATH: workerPath, PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1' } });
      // With Core running, the candidate's worker also validates this profile's settings against the existing
      // database (validate_settings: no consumers, no model): Core holds the settings, the floor never reads them.
      if (probe.exit_code === 0 && this.coreProbe) {
        const validated = await this.coreProbe(workerPath);
        probe = { ...validated, stdout: probe.stdout + validated.stdout };
      }
    }
    const skills = path.join(target, 'skills');
    if (probe.exit_code === 0 && python && await exists(skills)) {
      // A skill header the program would refuse (ADR-078: an unknown key, a scene kind outside the set) is refused
      // here, where it can still be fixed, never left to read as home only.
      const checked = await run(python, ['-m', 'asuna.skills', skills],
        { env: { ...process.env, PYTHONPATH: workerPath ?? await this.workerPath(), PYTHONUTF8: '1', PYTHONDONTWRITEBYTECODE: '1' } });
      probe = { ...checked, stdout: probe.stdout + checked.stdout };
    }
    return { packageRoot: target, workerPath, boot_probe: probe };
  }
}

export function apply(ctx, config = {}) {
  const floor = new PublicationFloor(config, dataRoot(ctx, config));
  // DSH's own sandbox, when the Host mounts one (development_run).
  floor.sandbox = () => { try { return ctx.get('sandbox'); } catch { return undefined; } };
  floor.sweepAll().catch(() => {});      // ADR-141: the copies nothing needs, cleared at each start, not awaited
  ctx.provide('asunaFloor', floor);
}
