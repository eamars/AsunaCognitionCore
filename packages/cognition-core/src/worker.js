/** Runs the Python business worker (`asuna.native_worker`) as a child process in the profile's data folder and
 * talks to it in JSON lines: `call` sends a request and waits for its answer; a line without an id is an event for
 * index.js. */
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { TABLE_PATH } from './intake.js';

/** The machine's own time zone as an IANA name on every platform ('' when the runtime cannot say). The worker uses it
 * only when the deployment's `timezone` setting is not set (schedule_rules.her_zone). */
function hostZone() {
  try { return Intl.DateTimeFormat().resolvedOptions().timeZone || ''; } catch { return ''; }
}

/** One private process connection. Model token streams never cross this boundary. */
export class BusinessWorker {
  constructor(config, onEvent, logger) {
    this.pending = new Map();
    this.serial = 0;
    this.closed = false;
    // The worker runs in, and writes only to, this profile's data folder (paths.js).
    mkdirSync(config.dataRoot, { recursive: true });
    this.process = spawn(config.python, ['-u', '-m', 'asuna.native_worker'], {
      cwd: config.dataRoot, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8', PYTHONDONTWRITEBYTECODE: '1',
        ASUNA_DATA_ROOT: config.dataRoot, ASUNA_HOST_TIMEZONE: hostZone(),
        // ADR-137 D1: the intake's table this plugin draws by; a worker that reads it words its side the same way.
        ASUNA_INTAKE_TABLE: TABLE_PATH,
        PYTHONPATH: config.pythonPath ?? fileURLToPath(new URL('../python', import.meta.url)) },
    });
    this.lines = createInterface({ input: this.process.stdout });
    this.lines.on('line', line => {
      try {
        const message = JSON.parse(line);
        if (message.id !== undefined) {
          const pending = this.pending.get(message.id);
          if (!pending) return;
          this.pending.delete(message.id);
          // `reply`: the worker's own answer, written for its caller (index.js toolReply), not a lost connection.
          if (message.error) pending.reject(Object.assign(new Error(message.error), { reply: true }));
          else pending.resolve(message.value);
        } else Promise.resolve(onEvent(message)).catch(error => logger.warn(String(error)));
      } catch (error) {
        this.fail(new Error(`Asuna business worker wrote a line that is not JSON (${line.length} chars): ${error.message ?? error}`));
      }
    });
    // The last line it wrote to stderr travels with an unexpected exit (usually its traceback's last line).
    this.stderrTail = '';
    this.process.stderr.on('data', chunk => {
      const text = chunk.toString();
      logger.warn(text);
      this.stderrTail = (this.stderrTail + text).slice(-2000);
    });
    this.process.on('error', error => this.fail(error));
    this.process.on('exit', code => {
      const last = this.stderrTail.trim().split(/\r?\n/).pop()?.slice(0, 300);
      this.fail(new Error(`Asuna business worker exited (${code})` + (last ? ': ' + last : '')));
    });
  }

  fail(error) {
    this.closed = true;
    for (const pending of this.pending.values()) pending.reject(error);
    this.pending.clear();
    this.onFailure?.(error);
  }

  call(method, args = {}) {
    if (this.closed) return Promise.reject(new Error('Asuna business worker is unavailable'));
    const id = ++this.serial;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.process.stdin.write(JSON.stringify({ id, method, args }) + '\n', error => {
        if (error) { this.pending.delete(id); reject(error); }
      });
    });
  }

  async dispose() {
    this.process.stdin.end();
    if (this.process.exitCode !== null) return;
    await new Promise(resolve => {
      const timer = setTimeout(() => { this.process.kill(); resolve(); }, 5000);
      this.process.once('exit', () => { clearTimeout(timer); resolve(); });
    });
    this.lines.close();
  }
}
