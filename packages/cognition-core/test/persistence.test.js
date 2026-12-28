import test from 'node:test';
import assert from 'node:assert/strict';
import { readdirSync, readFileSync } from 'node:fs';
import { ASUNA_EVENTS } from '../src/persistence.js';

test('every Asuna event the plugin appends to a session is written ignorable', () => {
  // DSH refuses to read a session log holding an event type it does not know unless the writer marked it ignorable
  // (persistence.js marks the ones listed): one missing type makes every session it lands in unreadable.
  const dir = new URL('../src/', import.meta.url);
  const appended = new Set();
  for (const name of readdirSync(dir).filter(file => file.endsWith('.js')))
    for (const [, type] of readFileSync(new URL(name, dir), 'utf8').matchAll(/append\(\s*'(asuna\/[a-z-]+)'/g)) appended.add(type);
  assert.ok(appended.size >= 3, 'found the appends: ' + [...appended]);
  for (const type of appended) assert.ok(ASUNA_EVENTS.has(type), type + ' is appended but not marked ignorable');
});

test('a fork\'s own first events, handed over at creation, are marked as an append would be', async () => {
  // DSH writes them through create's parentSource, never through append (ICD SES-5).
  const { Context } = await import('@deepseek-ai/cordis');
  const { AsunaPersistence } = await import('../src/persistence.js');
  const seen = [];
  const handle = { id: 'child', header: {}, access: 'write', inheritedEventCount: 2 };
  const backend = { create: async (header, options) => { seen.push(options); return handle; } };
  const persistence = new AsunaPersistence(new Context(), backend);
  await persistence.create({ id: 'child' }, { inheritedEventCount: 2, parentSource: { sessionId: 'parent', endSeq: 2, continuation: [
    { type: 'asuna/stage', data: {} }, { type: 'user/message', data: {} }] } });
  assert.deepEqual(seen[0].parentSource.continuation.map(event => event.ignorable), [true, undefined]);
  await persistence.create({ id: 'plain' }, { inheritedEventCount: 0 });
  assert.deepEqual(seen[1], { inheritedEventCount: 0 }, 'a creation without a fork is passed as it is');
});
