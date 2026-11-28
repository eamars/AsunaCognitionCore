/** Per-turn context delivery for the character brain: of the whole context the worker prepares every turn, only
 * what her session does not still show is sent.
 *
 * A block, history row (of `delivered_history`, or a line in `group_continuity_from_program`) or memory is left out,
 * and so is one of her own thoughts (a recalled one, or one of her recent thoughts) whose `think` call the session
 * still shows, while an identical copy is anywhere on the session surface (everything after the last compaction
 * checkpoint). A recalled memory (not one of her thoughts) whose every source line is visible is left out too. Within
 * one notice a line (by its message id) is sent once, in its primary block: `delivered_history` (the conversation)
 * first, then the group's thread lines, then her recent experience; a task's original input that is such a line is
 * named by its id (`original_input_id`) instead of its text, and so is the line that called her: while it is in front
 * of her, `event` names it by its number (`line`) and leaves out its `text`. Each
 * notice records what it carries in its own `source.carried`, so the session log is the only state; nothing is cached
 * in the worker or Mongo.
 *
 * A compaction can take a copy a notice relied on off the surface. When one commits after a notice was composed, the
 * next step's start (index.js pre-step) sends what of that notice's context is no longer visible as a short follow-up
 * notice (`restoreContext`), so nothing a notice called unchanged is missing when the model reads the next request.
 *
 * A list block (a list of items, or a block with `items`) whose whole copy is not visible goes item by item
 * (ADR-056), and so does every list of objects in a block's fields (by its field path): an item still visible is
 * folded into one `same_as_before` line that says how many and in what state,
 * except an item waiting on her (`waiting_on_you`), which is always sent; the same block again with every item still
 * visible is named in `unchanged_from_program` instead of sending an empty wrapper. What these lines mean is in her system
 * prompt (block_guide.py), so they carry no explanation of their own. */
import { createHash } from 'node:crypto';

/** Orientation and the turn's trigger are always sent, and so is the line beside the trigger saying her words cannot
 * go out where she is muted. What woke her when no one spoke (`woken_by_program`, ADR-108 D5) is the trigger's own
 * orientation: its words repeat from one turn of a kind to the next, and a repeat folded as unchanged would leave the
 * turn with no word of what woke it. */
const ALWAYS = new Set(['scene', 'speaker', 'woken_by_program', 'session_class', 'muted_here_from_program', 'event']);
const HEAD = ['scene', 'speaker', 'woken_by_program', 'session_class'];
const NOTES = new Set(['unchanged_from_program', 'repeated_from_program']);

const digest = value => createHash('sha256').update(JSON.stringify(value ?? null)).digest('hex').slice(0, 16);

/** A copy's digest in the form it is drawn in: today's form has none, the intake's (ADR-137 D1) carries the table's
 * version, so a change of wording sends the block again. */
const drawn = (value, version) => version ? digest([version, value]) : digest(value);

/** A block's digest with each of its object lists taken as a set of items: the same items in another order (a mood's
 * reasons re-ranked as they fade) are the same block, which every visible item already shows. */
function shapeDigest(value, version) {
  const shape = node => {
    const list = listOf(node);
    if (list) return { items: list.items.map(digest).sort(), rest: shape(list.rest) };
    if (!node || typeof node !== 'object' || Array.isArray(node)) return node;
    return Object.fromEntries(Object.entries(node).map(([key, inner]) => [key, shape(inner)]));
  };
  return drawn(shape(value), version);
}

/** What the surface already carries. Messages about to join it in the same step (lines waiting in the inbox,
 * navigation.js, and notices claimed with them) count too, as its newest. A block counts only as its newest copy:
 * the last notice that sent it, whole (its digest) or folded (its shape), hides every older copy; so does a list item
 * with a handle (HANDLES), per path and handle. */
export function visibleCarried(session, pending = []) {
  const visible = { blocks: new Set(), items: new Set(), handles: new Map(), lists: new Set(), rows: new Set(),
    memories: new Set(), episodes: new Set(), thoughts: new Set(), native: new Set(), pictures: new Set() };
  const newest = new Map();
  const take = (content, source) => {
    // Her own thought, as she wrote it with `think` (its call id ends the stored thought's id).
    if (Array.isArray(content)) for (const block of content)
      if (block?.type === 'tool-call' && block.name === 'think' && block.id) visible.thoughts.add(block.id);
    // A platform line projected into the conversation as it arrived (navigation.js) is its own row.
    if (source?.kind === 'user' && source.channel && source.receipt) { visible.rows.add(source.receipt); return; }
    const carried = source?.kind === 'asuna' ? source.carried : undefined;
    if (!carried) return;
    // A list block sent folded: the whole block as it was then (its items on this and older notices).
    // A block sent cut (trimTurn) is its newest copy too: it hides the older ones and matches nothing.
    const blocks = carried.blocks ?? {}, lists = carried.lists ?? {};
    for (const key of new Set([...Object.keys(blocks), ...Object.keys(lists), ...carried.cut ?? []]))
      newest.set(key, { block: blocks[key], list: lists[key] });
    for (const [key, values] of Object.entries(carried.items ?? {})) for (const value of values) visible.items.add(key + ':' + value);
    for (const [key, named] of Object.entries(carried.handles ?? {}))
      for (const [handle, value] of Object.entries(named)) visible.handles.set(key + ':' + handle, value);
    for (const id of carried.rows ?? []) visible.rows.add(id);
    for (const id of carried.memories ?? []) visible.memories.add(id);
    // A turn's pictures in their message of their own, by their refs (ADR-137 D1, B3).
    for (const ref of carried.pictures ?? []) visible.pictures.add(ref);
    if (carried.episode) visible.episodes.add(carried.episode);
  };
  for (const seq of session.surface.nodes) {
    const event = session.eventAt(seq);
    if (!event) continue;
    const message = session.deriveEventMessage(event);
    // A line written in the Web composer is on the surface as itself: its id is the line's platform event id.
    if (event.type === 'user/message' && !event.data?.source?.channel && message?.id) visible.native.add(message.id);
    take(message?.content ?? '', event.type === 'user/message' ? event.data?.source : undefined);
  }
  for (const message of pending) {
    if (message.source?.kind === 'user' && !message.source.channel && message.id) visible.native.add(message.id);
    take(message.content, message.source);
  }
  for (const [key, { block, list }] of newest) {
    if (block !== undefined) visible.blocks.add(key + ':' + block);
    if (list !== undefined) visible.lists.add(key + ':' + list);
  }
  return visible;
}

/** An `ask` read result (ADR-061) without the text of an answer whose line the conversation still shows, by its
 * message id or, for a line written in the Web composer, its platform event id: the answer is named, not sent again. */
export function withoutVisibleAnswers(value, visible) {
  if (!value || typeof value !== 'object' || !Array.isArray(value.to)) return value;
  const shown = answer => answer && typeof answer.text === 'string'
    && (visible.rows.has(answer.line) || (visible.native ?? new Set()).has(answer.event_id));
  return { ...value, to: value.to.map(place => !Array.isArray(place?.answers) || !place.answers.some(shown) ? place
    : { ...place, answers: place.answers.map(answer => {
      if (!shown(answer)) return answer;
      const { text: _text, ...rest } = answer;
      return { ...rest, text: ANSWER_IN_VIEW };
    }) }) };
}

/** What an answer still in view reads instead of its text. */
const ANSWER_IN_VIEW = '这句就在这个对话里，往上看';

/** After a compaction, what of a notice's context is no longer visible: the blocks, rows, memories and items to send
 * again (the turn's own orientation and trigger only when the notice itself is gone; the trigger also when it named
 * the line that called her, `named`, and that line is gone), with `restored_from_program` naming the blocks; null when
 * nothing fell out. `line` as for composeContext. */
export function restoreContext(context, visible, episode, line, named = false, options = {}) {
  const composed = composeContext(context, visible, line, options);
  const gone = !visible.episodes.has(episode);
  const unnamed = named && typeof composed.context.event?.text === 'string';
  const always = alwaysOf(options);
  // Always sent under the intake, a group's thread still comes back when lines of it fell out (ADR-137 D1, B3).
  const thread = (key, value) => key === 'group_continuity_from_program'
    && ['related_messages', 'current_speaker_tail'].some(field => Array.isArray(value?.[field]) && value[field].length);
  const entries = Object.entries(composed.context).filter(([key, value]) => !NOTES.has(key)
    && !composed.empty.has(key) && !(Array.isArray(value) && !value.length)
    && (gone || !always.has(key) || key === 'event' && unnamed || thread(key, value)));
  if (!entries.length) return null;
  composed.context = { restored_from_program: entries.map(([key]) => key), ...Object.fromEntries(entries) };
  return composed;
}

/** A list block's items and how to rebuild the block around fewer of them, or null for any other block. */
function listOf(value) {
  const objects = items => items.length > 0 && items.every(item => item && typeof item === 'object' && !Array.isArray(item));
  if (Array.isArray(value)) return objects(value) ? { items: value, rest: {}, wrap: (items, same) => ({ items, same_as_before: same }) } : null;
  if (value && typeof value === 'object' && Array.isArray(value.items) && objects(value.items)) {
    const { items, ...rest } = value;
    return { items, rest, wrap: (kept, same) => ({ ...rest, items: kept, same_as_before: same }) };
  }
  return null;
}

/** Fold a block's object lists: its own list (a list, or `items`) under the block's key, and every object list in
 * its fields, at any depth, under that field's path (`block.field.field`). An item still visible under its path folds,
 * except one waiting on her: one with a handle only while its newest copy is this one, one without while any copy is.
 * Returns the value to send, the digests of the items sent per path and of those with a handle by handle, and how many
 * items were folded and kept. */
function fold(path, value, visible, options = {}) {
  const list = listOf(value);
  const version = options.version, handleOf = handleFor(options);
  if (list) {
    // An item still shown in either form: its copy in the intake's (this version) or in today's (ADR-137 D1).
    const shown = item => {
      const handle = handleOf(item), key = path + ':' + handle;
      if (handle && visible.handles?.has(key)) return [drawn(item, version), digest(item)].includes(visible.handles.get(key));
      const items = visible.items ?? new Set();
      return items.has(path + ':' + drawn(item, version)) || items.has(path + ':' + digest(item));
    };
    const kept = list.items.filter(item => item.waiting_on_you === true || !shown(item));
    const folded = list.items.filter(item => !kept.includes(item));
    const named = kept.filter(handleOf).map(item => [handleOf(item), drawn(item, version)]);
    return { value: folded.length ? list.wrap(kept, sameAsBefore(folded, options)) : value,
      sent: { [path]: kept.map(item => drawn(item, version)) },
      named: named.length ? { [path]: Object.fromEntries(named) } : {}, folded: folded.length, kept: kept.length };
  }
  if (!value || typeof value !== 'object' || Array.isArray(value)) return { value, sent: {}, named: {}, folded: 0, kept: 0 };
  const out = {}, sent = {}, named = {};
  let folded = 0, kept = 0;
  for (const [field, inner] of Object.entries(value)) {
    const nested = fold(path + '.' + field, inner, visible, options);
    out[field] = nested.value; Object.assign(sent, nested.sent); Object.assign(named, nested.named);
    folded += nested.folded; kept += nested.kept;
  }
  return { value: folded ? out : value, sent, named, folded, kept };
}

/** The fields an item is acted on by (a plan's _id, a picture's artifact_id, a place): copied, never recalled. */
const HANDLES = ['_id', 'id', 'plan_id', 'task_id', 'artifact_id', 'event_id', 'place'];

/** An item's handle: the first of its HANDLES it has, or undefined. */
const handleOf = item => HANDLES.map(field => item[field]).find(value => typeof value === 'string' && value);
/** The handles in force: the intake's own lists add theirs (options.handles). */
const handleFor = options => !options.handles?.length ? handleOf : item =>
  [...options.handles, ...HANDLES].map(field => item[field]).find(value => typeof value === 'string' && value);

/** The blocks always sent: the intake adds its own (options.always). */
const alwaysOf = options => options.always?.length ? new Set([...ALWAYS, ...options.always]) : ALWAYS;

/** "其余 4 条同前（读过了 3、已送到 1）：p1、p2、p3、p4": how many items were folded, their states when they have one,
 * and the handle of each that has one. The copy shown earlier can be far back; the handle to act on it is here.
 * Under the intake the same as a structure its render words: each folded item by its place (a line's number, a place's
 * name) or its id, a rule by the block it belongs to (ADR-137 D1, map G3). */
function sameAsBefore(folded, options = {}) {
  const states = new Map();
  for (const item of folded) if (typeof item.state === 'string') states.set(item.state, (states.get(item.state) ?? 0) + 1);
  if (options.version) return { __same: true, count: folded.length, states: [...states],
    handles: folded.map(item => item.rule_of ? { rule_of: item.rule_of }
      : Number.isInteger(item.scene_seq) ? '〔' + item.scene_seq + '〕'
        : typeof item.place === 'string' && typeof (item.name ?? item.group) === 'string' ? item.name ?? item.group
          : handleFor(options)(item))
      .filter(Boolean) };
  const tally = [...states].map(([state, count]) => state + ' ' + count).join('、');
  const handles = folded.map(handleOf).filter(Boolean);
  return '其余 ' + folded.length + ' 条同前' + (tally ? '（' + tally + '）' : '') + (handles.length ? '：' + handles.join('、') : '');
}

/** The context this notice sends, what it carries, and what it left out (for the audit). `line`: the input row id of
 * the platform line that called her (the stage's `channel_input`), when one did. */
export function composeContext(context, visible, line, options = {}) {
  const entries = [], carried = { blocks: {}, items: {}, handles: {}, lists: {}, rows: [], memories: [] }, unchanged = [];
  const empty = new Set(), old = new Set(), version = options.version, always = alwaysOf(options);
  let rows = 0, memories = 0, thoughts = 0, items = 0;
  const shownThought = id => typeof id === 'string' && id.startsWith('mono-')
    && (visible.thoughts ?? new Set()).has(id.slice(id.lastIndexOf(':') + 1));
  // Her own reply is visible while the turn that produced it is.
  const unseen = row => !visible.rows.has(row._id)
    && !(row.direction === 'outbound' && row.episode_id && visible.episodes.has(row.episode_id));
  // The lines this notice places in the conversation itself; another block does not send them again.
  const placed = new Set((Array.isArray(context.delivered_history) ? context.delivered_history : [])
    .filter(unseen).map(row => row?._id).filter(Boolean));
  const inView = id => placed.has(id) || visible.rows.has(id);
  for (let [key, value] of Object.entries(context)) {
    if (key === 'recent_thoughts_from_program' && Array.isArray(value?.items)) {
      // Her recent thoughts she can still read where she wrote them are not listed again.
      const items = value.items.filter(item => !shownThought(item._id));
      thoughts += value.items.length - items.length;
      if (!items.length) continue;
      value = { ...value, items };
    }
    if (key === 'group_continuity_from_program' && value && typeof value === 'object') {
      // The thread's lines and the speaker's last lines that the conversation still shows, or this notice's history
      // carries, are not listed again.
      const lines = {};
      for (const field of ['related_messages', 'current_speaker_tail']) if (Array.isArray(value[field])) {
        const kept = value[field].filter(row => unseen(row) && !placed.has(row._id));
        rows += value[field].length - kept.length;
        for (const row of kept) if (row._id) placed.add(row._id);
        carried.rows.push(...kept.map(row => row._id).filter(Boolean));
        lines[field] = kept.map(({ episode_id: _episode, ...row }) => row);
      }
      value = { ...value, ...lines };
    }
    if (key === 'recent_experience_from_program' && Array.isArray(value?.messages)) {
      // Lines of the conversation in front of her are not listed again among her recent experience.
      const kept = value.messages.filter(row => !inView(row?._id));
      rows += value.messages.length - kept.length;
      value = { ...value, messages: kept };
    }
    // The line that called her in front of her (a platform line by its input row, a Web line by its message id): the
    // notice names it by its number, not by its words.
    if (key === 'event' && value?.line && typeof value.text === 'string'
        && (line ? inView(line) : (visible.native ?? new Set()).has(value.event_id))) {
      const { text: _text, ...named } = value;
      value = named;
    }
    if (key === 'event' && Array.isArray(value?.trusted_context_events)) {
      // A task's original input that is a line in front of her is named by its id, not sent again.
      value = { ...value, trusted_context_events: value.trusted_context_events.map(item => {
        if (!item || typeof item !== 'object' || !('original_input_id' in item)) return item;
        const { original_input: text, original_input_id: id, ...rest } = item;
        return inView(id) ? { ...rest, original_input_id: id } : { ...rest, original_input: text };
      }) };
    }
    if (key === 'delivered_history' && Array.isArray(value)) {
      const kept = value.filter(unseen);
      rows += value.length - kept.length;
      carried.rows.push(...kept.map(row => row._id).filter(Boolean));
      entries.push([key, kept.map(({ episode_id: _episode, ...row }) => row)]);
    } else if (key === 'memories' && Array.isArray(value)) {
      // A memory is shown already when its copy is, or when every line it was made from is still on the surface.
      const shown = item => visible.memories.has(item._id) || item.kind !== 'monologue'
        && Array.isArray(item.source_event_ids) && item.source_event_ids.length > 0
        && item.source_event_ids.every(id => visible.rows.has(id));
      const kept = value.filter(item => !shown(item) && !shownThought(item._id));
      thoughts += value.filter(item => !shown(item) && shownThought(item._id)).length;
      memories += value.filter(shown).length;
      carried.memories.push(...kept.map(item => item._id).filter(Boolean));
      entries.push([key, kept]);
    } else if (always.has(key)) {
      entries.push([key, value]);
    } else {
      // Its newest copy in the form drawn now, or in today's form: the same content under its old names, which the
      // intake's list then names both ways (ADR-137 D1, the changeover).
      const value_digest = drawn(value, version);
      // A turn's pictures block is shown only while its pictures are: once their message is compacted away, the block
      // comes back (ADR-137 D1, B3), each picture by its ref and line.
      const picturesGone = version && key === 'pictures_from_program' && Array.isArray(value?.items)
        && value.items.some(item => typeof item?.ref === 'string' && !(visible.pictures ?? new Set()).has(item.ref));
      if (!picturesGone && visible.blocks.has(key + ':' + value_digest)) { unchanged.push(key); continue; }
      if (!picturesGone && version && visible.blocks.has(key + ':' + digest(value))) { unchanged.push(key); old.add(key); continue; }
      // Its pictures gone, the block goes whole: no item of it counts as shown by an older copy.
      const folding = fold(key, value, picturesGone ? { items: new Set(), handles: new Map() } : visible, options);
      Object.assign(carried.items, folding.sent);
      Object.assign(carried.handles, folding.named);
      const shape_digest = shapeDigest(value, version);
      if (!folding.folded) {
        carried.blocks[key] = value_digest;
        if (folding.kept) carried.lists[key] = shape_digest;
        entries.push([key, value]); continue;
      }
      // Only a block sent whole may later count as unchanged: the folded items rest on older notices. The same block
      // again (its lists' items in any order) with every item still visible, though, is wholly before her: it is
      // named unchanged, with no wrapper.
      items += folding.folded;
      if (!folding.kept && visible.lists?.has(key + ':' + shape_digest)) { unchanged.push(key); continue; }
      if (version && !folding.kept && visible.lists?.has(key + ':' + shapeDigest(value))) {
        unchanged.push(key); old.add(key); continue;
      }
      carried.lists[key] = shape_digest;
      if (!folding.kept) empty.add(key);
      entries.push([key, folding.value]);
    }
  }
  const notes = [];
  if (unchanged.length) notes.push(['unchanged_from_program', unchanged]);
  if (rows || memories || thoughts) notes.push(['repeated_from_program', { history_rows: rows, memories,
    ...(thoughts ? { your_thoughts: thoughts } : {}) }]);
  const head = entries.filter(([key]) => HEAD.includes(key)), rest = entries.filter(([key]) => !HEAD.includes(key));
  if (version) carried.version = version;
  return { context: Object.fromEntries([...head, ...notes, ...rest]), carried, empty, old, options,
    omitted: { blocks: unchanged, history_rows: rows, memories, ...(thoughts ? { thoughts } : {}), ...(items ? { items } : {}) } };
}

/** The turn's ceiling on what this notice sends (the worker's table, context_budget.ceiling): over it, the oldest rows
 * of the listed lists go first, then the longest text left is halved, again and again, saying how much went. Under it
 * nothing is cut, so a block she still sees never costs another one its text, and the same content is sent the same
 * way. What is cut is no longer counted as carried. Returns what was left out. */
export function trimTurn(composed, ceiling) {
  const size = value => JSON.stringify(value ?? null).length;
  if (!ceiling || size(composed.context) <= ceiling.chars) return {};
  const context = structuredClone(composed.context), carried = composed.carried, left = {}, touched = new Set();
  const sent = row => drawn(row, carried.version), handleOfRow = handleFor(composed.options ?? {});
  let total = size(context);
  const ROWS = new Set(['delivered_history', 'group_continuity_from_program']);
  // A row or memory goes from what the notice carries; a block that lost anything no longer counts as sent whole.
  const forget = (block, path, row) => {
    touched.add(block);
    if (ROWS.has(block) && row?._id) carried.rows = carried.rows.filter(id => id !== row._id);
    else if (block === 'memories' && row?._id) carried.memories = carried.memories.filter(id => id !== row._id);
    else if (row && carried.items[path]) {
      const index = carried.items[path].indexOf(sent(row));
      if (index >= 0) carried.items[path].splice(index, 1);
      // An item left out was not shown: its newest copy is still the one before.
      const handle = handleOfRow(row);
      if (handle && carried.handles[path]?.[handle] === sent(row)) delete carried.handles[path][handle];
    }
  };
  for (const [block, inner, end] of ceiling.order) {
    const holder = context[block];
    let rows = inner && holder && typeof holder === 'object' && !Array.isArray(holder) ? holder[inner] : holder;
    if (rows && !Array.isArray(rows) && Array.isArray(rows.items)) rows = rows.items;      // a folded list
    if (!Array.isArray(rows)) continue;
    const floor = block === 'delivered_history' ? ceiling.keep_history_rows : 0;
    const path = !inner || inner === 'items' ? block : block + '.' + inner, name = block + (inner ? '.' + inner : '');
    while (rows.length > floor && total > ceiling.chars) {
      const [row] = rows.splice(end === 'oldest' ? 0 : -1, 1);
      total -= size(row) + 1;
      forget(block, path, row);
      left[name] = (left[name] ?? 0) + 1;
    }
    if (total <= ceiling.chars) break;
  }
  let shortened = 0;
  while (total > ceiling.chars) {
    const found = longestText(context);
    if (!found) break;
    const { holder, key, text, block, row } = found;
    const keep = Math.max(ceiling.short_text, Math.floor(text.length / 2));
    const cut = text.slice(0, keep) + ceiling.cut_note.replace('%d', String(text.length - keep));
    if (cut.length >= text.length) break;
    holder[key] = cut;
    total = size(context);
    shortened += 1;
    if (ROWS.has(block) || block === 'memories') forget(block, block, row);
    else {
      touched.add(block);
      for (const path of Object.keys(carried.items)) if (path === block || path.startsWith(block + '.')) delete carried.items[path];
      // Its items with a handle were sent, perhaps cut: each is the newest copy and matches nothing.
      for (const path of Object.keys(carried.handles)) if (path === block || path.startsWith(block + '.'))
        for (const handle of Object.keys(carried.handles[path])) carried.handles[path][handle] = null;
    }
  }
  if (shortened) left.shortened_texts = shortened;
  for (const block of touched) {
    // Sent, though not whole: recorded as cut, so no older copy of it counts as the one she sees.
    if (block in carried.blocks || block in carried.lists) (carried.cut ??= []).push(block);
    delete carried.blocks[block]; delete carried.lists[block];
  }
  const entries = Object.entries(context), at = entries.findIndex(([key]) => !HEAD.includes(key));
  entries.splice(at < 0 ? entries.length : at, 0, ['trimmed_from_program', { left_out: left, note: ceiling.note }]);
  composed.context = Object.fromEntries(entries);
  composed.omitted.trimmed = left;
  return left;
}

/** The longest string in the context, where it sits, its top-level block and the nearest row with an `_id` above it. */
function longestText(context) {
  let best = null;
  for (const [block, value] of Object.entries(context)) {
    const stack = [[value, null]];
    while (stack.length) {
      const [node, row] = stack.pop();
      const near = node && typeof node === 'object' && !Array.isArray(node) && node._id ? node : row;
      const pairs = Array.isArray(node) ? node.entries() : node && typeof node === 'object' ? Object.entries(node) : [];
      for (const [key, inner] of pairs) {
        if (typeof inner === 'string') {
          if (!best || inner.length > best.text.length) best = { holder: node, key, text: inner, block, row: near };
        } else if (inner && typeof inner === 'object') stack.push([inner, near]);
      }
    }
  }
  return best;
}
