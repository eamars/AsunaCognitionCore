/** Her Host's long garbage-collection pauses, in the Host log (ADR-122): each major collection that blocked the Host
 * longer than PAUSE_MS, with its length and the heap as it stands after it, so a stall of hers can be told from a
 * collection by its time. Node's own GC entries (perf_hooks); nothing is sampled or kept. */
import { PerformanceObserver, constants } from 'node:perf_hooks';
import v8 from 'node:v8';

export const PAUSE_MS = 100;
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
