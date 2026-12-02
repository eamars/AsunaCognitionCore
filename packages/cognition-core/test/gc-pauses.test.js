import test from 'node:test';
import assert from 'node:assert/strict';
import { constants } from 'node:perf_hooks';
import { PAUSE_MS, pauseLine, watchGcPauses } from '../src/gc-pauses.js';

const heap = { used_heap_size: 3900 * 1024 * 1024, heap_size_limit: 8240 * 1024 * 1024 };
const major = duration => ({ duration, detail: { kind: constants.NODE_PERFORMANCE_GC_MAJOR } });

test('a major collection longer than the line is told with its length and the heap; others are not', () => {
  assert.equal(pauseLine(major(1942.4), heap),
    'Asuna GC: a major collection paused the Host 1942 ms; heap used 3900 MB of 8240 MB');
  assert.equal(pauseLine(major(PAUSE_MS - 1), heap), null);
  assert.equal(pauseLine({ duration: 500, detail: { kind: constants.NODE_PERFORMANCE_GC_MINOR } }, heap), null);
});

test('watching stops when asked', () => {
  const stop = watchGcPauses({ warn: () => {} });
  assert.equal(typeof stop, 'function');
  stop();
});
