/** Her Host's heap in the Host log (ADR-122). Each major garbage collection that blocked the Host longer than PAUSE_MS,
 * with its length and the heap as it stands after it, so a stall of hers can be told from a collection by its time
 * (Node's own GC entries, perf_hooks). And what holds the heap: the sessions DSH keeps in memory and their records,
 * every HELD_EVERY_MS and after a conversation continues in a new session (carry.js). Nothing is sampled or kept. */
import { PerformanceObserver, constants } from 'node:perf_hooks';
import v8 from 'node:v8';

export const PAUSE_MS = 100;
export const HELD_EVERY_MS = 6 * 60 * 60 * 1000;
const MB = 1024 * 1024;

/** The line for one pause, or null when it is not one to tell (not major, or short). */
export function pauseLine(entry, heap = v8.getHeapStatistics()) {
  if (entry.detail?.kind !== constants.NODE_PERFORMANCE_GC_MAJOR || entry.duration < PAUSE_MS) return null;
  return 'Asuna GC: a major collection paused the Host ' + Math.round(entry.duration) + ' ms; heap used '
    + Math.round(heap.used_heap_size / MB) + ' MB of ' + Math.round(heap.heap_size_limit / MB) + ' MB';
}

/** Watch from now on; returns the function that stops watching. */
export function watchGcPauses(logger) {
  const observer = new PerformanceObserver(list => {
    for (const entry of list.getEntries()) {
      const line = pauseLine(entry);
      if (line) logger.warn(line);
    }
  });
  observer.observe({ entryTypes: ['gc'] });
  return () => observer.disconnect();
}

/** The line for what DSH holds in memory: its live sessions (`ctx.sessions.list()`), their records, the largest. */
export function heldLine(sessions, heap = v8.getHeapStatistics()) {
  const records = sessions.map(session => session.seq);
  return 'Asuna heap: ' + sessions.length + ' sessions in memory hold ' + records.reduce((a, b) => a + b, 0)
    + ' records (largest ' + Math.max(0, ...records) + '); heap used ' + Math.round(heap.used_heap_size / MB)
    + ' MB of ' + Math.round(heap.heap_size_limit / MB) + ' MB';
}

/** Say what DSH holds every HELD_EVERY_MS from now on; returns the function that stops. */
export function watchHeld(ctx) {
  const timer = setInterval(() => ctx.logger.info(heldLine(ctx.sessions.list())), HELD_EVERY_MS);
  timer.unref?.();
  return () => clearInterval(timer);
}
