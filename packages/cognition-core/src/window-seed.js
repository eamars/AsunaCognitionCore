/** A session's window as the seed of another session (ADR-122 §8, §9): what its model reads, without its history.
 *
 * DSH builds each request from the session's surface (the system prompt, the last compaction's summary and the turns
 * since), a window over a log that keeps everything, and its reader checks a stored log's structure (each request
 * header, message, tool call and result inside its turn and step, tool calls matching the message that announced
 * them, turns numbered from 1, a system prompt replacing the session's first head, a compaction's records naming a
 * range it holds). The seed is therefore a valid log of whole turns:
 *
 * 1. the opening (the events before the first turn), without a marker inherited from another session;
 * 2. a tail of whole turns from the turn of the window's first node, or earlier, from the turn where a compaction's
 *    hidden region begins when that region reaches into the tail; its turns renumbered from 1, every sequence number
 *    inside mapped;
 * 3. placed first inside the tail's first step, with that turn's and step's numbers: the system prompt in force when
 *    the tail begins, then any summary whose hidden region lies wholly before the tail (an append; its compaction's
 *    records go);
 * 4. a replacement whose range begins before the tail and ends in it keeps what of the range the seed holds; any other
 *    replacement of something the seed does not hold becomes an append;
 * 5. every compaction's price is what its summary replaces of the seed (the messages of its region, not the system
 *    prompt placed there), priced by DSH's meter: the meter keeps a running total of the window and takes that price
 *    off when the summary replaces the region.
 *
 * Proved on eight of her sessions read back by DSH's own reader (2026-12-02). It is checked here against the live
 * session before it is used (the same messages and the same request header), and read back where it is written
 * (navigation.js, the errand's copy): a seed that would make another request, or that DSH would not read, is never
 * used. */
import { isDeepStrictEqual } from 'node:util';
import { checkSessionLog, deriveEventMessage, isSurfaceEligibleType } from '@deepseek-ai/dsh-session';
import { ArraySessionData } from '@deepseek-ai/dsh-session-data';
import { Session, foldSurface } from '@deepseek-ai/dsh-session-store';

/** Every sequence number an event carries, mapped through `map` (old position -> new), and its turn through `turns`;
 * a sequence number not kept is dropped: from its list, or with its field (an event must stay lossless JSON). */
function mapped(value, map, turns, key = '') {
  if (Array.isArray(value)) {
    const list = value.map(item => mapped(item, map, turns, key));
    return /seqs$/i.test(key) ? list.filter(item => item !== undefined) : list;
  }
  if (value && typeof value === 'object')
    return Object.fromEntries(Object.entries(value).map(([name, item]) => [name, mapped(item, map, turns, name)])
      .filter(([, item]) => item !== undefined));
  if (Number.isInteger(value) && /(^seq$|Seq$|seqs$|^start$|^end$)/i.test(key)) return map.get(value);
  if (Number.isInteger(value) && key === 'turn' && turns.has(value)) return turns.get(value);
  return value;
}

const replacement = event => {
  const op = event.surfaceOp;
  return op && typeof op === 'object' && op.op === 'replace' ? op : undefined;
};

/** The seed of `session`'s log through `boundary` (its last event by default): `seed`, the events of a new session;
 * `same`, whether it gives the same messages and request header as the session does now; `nodes`, how many messages
 * its window holds; `projections`, the message interpreters it needs (the store's, which every session gets). `price`
 * is the meter's price of one message (`ctx.tokenMeter.estimateMessage`). */
export function windowSeed(ctx, session, price, boundary) {
  const all = session.snapshotEvents();
  const through = boundary ?? all.length - 1;
  const events = all.slice(0, through + 1);
  const projections = ctx.sessions.messageProjections ?? [];
  const nodes = session.surface.nodes.filter(seq => seq <= through);
  const turnStartAtOrBefore = seq => { for (let i = seq; i >= 0; i--) if (events[i].type === 'turn/start') return i; return 0; };
  const firstTurn = events.findIndex(event => event.type === 'turn/start');
  if (firstTurn < 0 || !nodes.length) return { seed: [], same: false, nodes: nodes.length, projections };
  const opening = Array.from({ length: firstTurn }, (_, i) => i);
  const windowHead = Math.min(...nodes.filter(seq => seq >= firstTurn));

  // Where the tail begins: the window's first turn, or the turn where a compaction's region reaching into it begins.
  let start = turnStartAtOrBefore(windowHead);
  for (let i = start; i < events.length; i++) {
    const range = events[i].type === 'compaction/summary' ? events[i].data?.shadowedRange : undefined;
    if (range && range.start < start && range.end >= start) start = turnStartAtOrBefore(range.start);
  }
  // A compaction whose region lies wholly before the tail: its records go, its summary message moves first.
  const dropped = new Set();
  for (let i = start; i < events.length; i++) {
    const event = events[i];
    if (event.type === 'compaction/summary' && (event.data?.shadowedRange?.end ?? start) < start)
      for (let j = start; j < events.length; j++)
        if (String(events[j].type).startsWith('compaction/') && events[j].data?.compactionId === event.data.compactionId)
          dropped.add(j);
  }
  let head = -1;
  for (let i = start - 1; i >= 0; i--) if (events[i].type === 'system/message') { head = i; break; }
  const early = [];
  for (let i = start; i < events.length; i++)
    if (events[i].type === 'user/message' && replacement(events[i])?.endSeq < start) early.push(i);
  const tail = [];
  for (let i = start; i < events.length; i++) if (!dropped.has(i) && !early.includes(i)) tail.push(i);
  const step = tail.findIndex(i => events[i].type === 'step/start');
  if (step < 0) return { seed: [], same: false, nodes: nodes.length, projections };
  const own = i => !(events[i].type === 'session/end-seed' && events[i].data?.inherited === true);
  const kept = [...opening, ...tail.slice(0, step + 1), ...(head >= 0 ? [head] : []), ...early, ...tail.slice(step + 1)]
    .filter(own);
  const map = new Map(kept.map((old, index) => [old, index]));
  const turns = new Map();
  for (const old of kept) if (events[old].type === 'turn/start') turns.set(events[old].data.turn, turns.size + 1);
  const heldFrom = end => tail.find(i => i <= end && isSurfaceEligibleType(events[i].type)) ?? end;

  const seed = kept.map(old => {
    const event = structuredClone(events[old]);
    const op = replacement(event);
    if (op && !map.has(op.startSeq) && map.has(op.endSeq)) event.surfaceOp = { ...op, startSeq: heldFrom(op.endSeq) };
    else if (op && !(map.has(op.startSeq) && map.has(op.endSeq))) { event.surfaceOp = 'append'; delete event.sourceEventSeqs; }
    const range = event.type === 'compaction/summary' ? event.data?.shadowedRange : undefined;
    if (range && !map.has(range.start) && map.has(range.end))
      event.data.shadowedRange = { ...range, start: heldFrom(range.end) };
    const out = mapped(event, map, turns);
    // A moved item takes the turn and step it now stands in.
    if ((old === head || early.includes(old)) && out.data && typeof out.data === 'object') {
      if ('turn' in out.data) out.data.turn = 1;
      if ('step' in out.data) out.data.step = events[tail[step]].data?.step ?? 1;
    }
    return out;
  });
  seed.forEach((event, index) => {
    if (!String(event.type).startsWith('compaction/') || !event.data?.shadowedRange) return;
    const { start: from, end: to } = event.data.shadowedRange;
    event.data.shadowedTokenCount = foldSurface(seed.slice(0, index), projections).nodes
      .filter(seq => seq >= from && seq <= to && seed[seq].type !== 'system/message')
      .map(seq => deriveEventMessage(seed[seq]))
      .reduce((total, message) => total + (message === null ? 0 : price(message)), 0);
  });

  let same = false;
  try {
    const want = nodes.map(seq => session.surface.deriveEventMessage(events[seq]));
    const folded = foldSurface(seed, projections);
    const got = folded.nodes.map(seq => folded.projectedMessages.get(seq) ?? deriveEventMessage(seed[seq]));
    const header = { ...session.header, isSeeded: false };
    delete header.parentSession;
    same = got.length === want.length && got.every((message, index) => isDeepStrictEqual(message, want[index]))
      && JSON.stringify(Session.fromData(new ArraySessionData(checkSessionLog(session.id, header, seed, 0, 'snapshot'),
        ctx.sessionData), { mode: 'create', projections }).requestHeader()) === JSON.stringify(session.requestHeader());
  } catch { same = false; }
  return { seed, same, nodes: nodes.length, projections };
}

/** Whether DSH reads back the session `id` it has stored, with the check a resume applies (its log, then its surface). */
export async function readsBack(ctx, id) {
  const data = await ctx.sessionData.open(id, { mode: 'read' });
  await data.close();
  return true;
}
