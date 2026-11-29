/** The intake (ADR-137 D1): her turn notice with every key in her words, drawn from the context the worker prepares.
 *
 * One table (`intake.json`, shipped with this plugin) maps each internal key, a block's and every key inside it, to her
 * wording. The program keeps its internal names everywhere else: the worker builds the context with them, and
 * composition, digests and dedup (context-delivery.js) run on them. This module does three things around composition:
 *
 * - `intakeContext`, before it: the parts that are the intake's structure (one entry per person, the program's rules as
 *   a list named by block, notes that live in a tool's description) are put into internal blocks of their own, so they
 *   fold and dedup item by item like any other block;
 * - `renderIntake`, after it: every key renamed by the table, the parts in their order, empty values and codes in
 *   words; people's lines the notice carried come out of it, to arrive as lines in a message of their own
 *   (`linesText`);
 * - `prose`: program text that names a key by its code name names it by its wording.
 *
 * The intake is drawn only when the stage carries the worker's intake system text and the same table version
 * (`drawsIntake`): an older worker sends one text, and its stages are drawn in today's form. A key the table lacks is
 * shown under its code name and reported to the caller once, and the turn goes on. */
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export const TABLE_PATH = fileURLToPath(new URL('./intake.json', import.meta.url));
export const TABLE = JSON.parse(readFileSync(TABLE_PATH, 'utf8'));
export const INTAKE_VERSION = TABLE.version;

/** Whether a stage is drawn in the intake: the worker sent the intake's system text with this table's version. */
export const drawsIntake = stage => stage?.lane === 'character' && typeof stage.system_intake === 'string'
  && stage.intake === INTAKE_VERSION;

/** The system text a stage runs with. */
export const systemOf = stage => drawsIntake(stage) ? stage.system_intake : stage?.system;

/** Blocks always sent under the intake besides context-delivery's own: what woke her and the freedom it hands her
 * (G8: never skipped as unchanged). */
export const ALWAYS_INTAKE = ['called_from_program', 'group_continuity_from_program'];

/** The item fields the intake's own lists are acted on by (context-delivery's HANDLES gains them under the intake). */
export const HANDLES_INTAKE = ['label', 'rule_of'];

/** The blocks merged into one entry per person (map §3). */
const PEOPLE_SOURCES = ['speaker_facts', 'sender_identity', 'people_from_program', 'relationship',
  'relationship_shared_from_program', 'watched_from_program'];
/** A block wholly in a tool's description (map rows T). */
const BLOCK_IN_TOOL = new Set(['how_to_record_from_program']);
/** speak_from_program's rules (map §1): each a rule of its own, named by its words. */
const SPEAK_RULES = ['sent', 'new_lines', 'one_self'];
const PEOPLE = 'people_entries_from_program', RULES = 'rules_from_program';

const plain = value => value && typeof value === 'object' && !Array.isArray(value);

/** The internal context composition runs on under the intake. */
export function intakeContext(context, { sceneKind } = {}) {
  const rules = [], out = {};
  const people = peopleEntries(context, sceneKind, rules);
  let placedPeople = false;
  for (const [key, raw] of Object.entries(context ?? {})) {
    if (PEOPLE_SOURCES.includes(key)) {
      if (!placedPeople && people.length) { out[PEOPLE] = people; placedPeople = true; }
      continue;
    }
    if (BLOCK_IN_TOOL.has(key)) continue;
    let value = raw;
    if (key === 'speak_from_program' && plain(value)) {
      const kept = {};
      for (const [field, text] of Object.entries(value)) {
        if (SPEAK_RULES.includes(field) && typeof text === 'string') rules.push({ rule_of: key + '.' + field, rule: text });
        else kept[field] = text;
      }
      if (!Object.keys(kept).length) continue;
      value = kept;
    }
    if (key === 'understanding_update_from_program' && plain(value)) {
      const { available: _available, ...kept } = value;
      if (!Object.keys(kept).length) continue;
      value = kept;
    }
    // A block's fixed note is one of the program's rules (map G2, G8); a block the table marks `turn_note` has a note
    // worded for this turn (a read that failed, where a note came from, what a new session carries), a fact that
    // stays with its block as 说明.
    if (plain(value) && typeof value.note === 'string' && !blockSpec(key)?.turn_note) {
      const { note, ...kept } = value;
      rules.push({ rule_of: key, rule: note });
      if (!Object.keys(kept).length) continue;
      value = kept;
    }
    if (key === 'event' && rules.length) out[RULES] = rules;
    out[key] = value;
  }
  if (!placedPeople && people.length) out[PEOPLE] = people;
  if (rules.length && !(RULES in out)) out[RULES] = rules;
  return out;
}

/** One entry per person (rules 2 and 3): the speaker and everyone a block names, by label. What a person chose (their
 * names) sits apart from what the program checked (their number, owner, role). */
function peopleEntries(context, sceneKind, rules) {
  const entries = new Map();
  const group = sceneKind === 'group';
  const entry = label => {
    if (!entries.has(label)) entries.set(label, { label });
    return entries.get(label);
  };
  const account = (target, facts) => {
    const number = /#(\d+)\]/.exec(target.label)?.[1];
    target.account = { ...(number ? { number: '#' + number } : {}), owner: facts.owner === true ? '是' : '不是',
      role: group ? roleWord(facts.role) : '这里不是群' };
  };
  const speaker = typeof context.speaker === 'string' && !['你', '程序'].includes(context.speaker) ? context.speaker : null;
  const facts = plain(context.speaker_facts) ? context.speaker_facts : null;
  if (speaker) {
    const own = entry(speaker);
    if (facts) {
      account(own, facts);
      if (facts.verified) own.names = { ...(group || facts.card ? { card: facts.card || '没设' } : {}),
        ...(facts.nickname ? { nickname: facts.nickname } : {}), earlier: facts.earlier?.length ? facts.earlier : '没有' };
      own.noticed = facts.noticed?.length ? facts.noticed : '没有';
    } else if (typeof context.sender_identity === 'string') own.identity = context.sender_identity;
  }
  const people = context.people_from_program;
  if (plain(people)) {
    if (typeof people.note === 'string') rules.push({ rule_of: 'people_from_program', rule: people.note });
    for (const item of Array.isArray(people.items) ? people.items : []) {
      if (!plain(item) || typeof item.who !== 'string') continue;
      const { who, owner, role, ...rest } = item;
      const target = entry(who);
      if (!target.account && (owner !== undefined || role !== undefined)) account(target, { owner, role });
      Object.assign(target, rest);
    }
  }
  if (speaker && plain(context.relationship)) Object.assign(entry(speaker), context.relationship);
  const shared = context.relationship_shared_from_program;
  if (speaker && plain(shared)) {
    if (typeof shared.note === 'string') rules.push({ rule_of: 'relationship_shared_from_program', rule: shared.note });
    entry(speaker).shared = { scope: shared.scope };
  }
  // What she wrote of a person is that entry's 你写过的对这个人的理解; where she wrote nothing, the same key says so in
  // words (G7), from the familiarity the block gives (map §3).
  for (const person of entries.values()) {
    if (typeof person.familiarity !== 'string') continue;
    if (['short', 'short_body', 'person'].some(field => field in person)) delete person.familiarity;
    else if (person.familiarity === '没写过') person.familiarity = '还没写过';
  }
  const watched = context.watched_from_program;
  if (plain(watched)) {
    if (typeof watched.note === 'string') rules.push({ rule_of: 'watched_from_program', rule: watched.note });
    const label = typeof watched.who === 'string' ? watched.who : speaker;
    if (label) entry(label).watched = { how: watched.how, why: watched.why };
  }
  return [...entries.values()];
}

const roleWord = code => TABLE.values.role[code] ?? '平台没说';
/** Fields that hold the program's own words wherever they are (her own notes on a credential are hers: own_notes). */
const PROGRAM_WORDS = new Set(['note', 'clock_note', 'sources']);

// ── the render ────────────────────────────────────────────────────────

const spec = sub => typeof sub === 'string' ? { as: sub } : sub ?? null;
const blockSpec = key => spec(TABLE.blocks[key]);

/** A block's name as her lists name it (这几块整块没变, 程序的规矩's 属于): its own words, or a part's. */
export function blockName(key) {
  const [block, field] = String(key).split('.');
  const own = blockSpec(block);
  if (field) {
    const sub = spec(own?.keys?.[field]);
    if (sub?.as) return sub.as;
  }
  return own?.listed_as ?? own?.as ?? key;
}

const isSame = value => plain(value) && value.__same === true;
const SAME_KEY = count => TABLE.blocks.same_as_before.as.replace('%d', String(count));
const sameValue = (same, names) => {
  const states = same.states?.length ? '（' + same.states.map(([state, n]) => state + ' ' + n).join('、') + '）' : '';
  const handles = (same.handles ?? []).map(handle => handle?.rule_of ? names(handle.rule_of) : handle).filter(Boolean);
  return states + (handles.length ? handles.join('、') : states ? '' : '和前面那份一样');
};
const sameLine = (same, names) => {
  const value = sameValue(same, names);
  return SAME_KEY(same.count) + (value ? '：' + value : '');
};

const valueTable = values => typeof values === 'string' ? TABLE.values[values] ?? {} : values ?? {};
const empty = value => value === null || value === undefined || value === ''
  || (Array.isArray(value) && !value.length) || (plain(value) && !Object.keys(value).length);

/** One value under its spec: objects key by key (a key the table lacks keeps its code name and is reported), lists
 * element by element, codes and booleans in words, empty values in words. */
function word(s, value, path, ctx) {
  if (empty(value)) return s?.empty ?? '没有';
  if (isSame(value)) return sameLine(value, ctx.names);
  if (Array.isArray(value)) return value.map(item => word(s, item, path, ctx));
  if (typeof value === 'boolean') return s?.bool ? s.bool[value ? 0 : 1] : value;
  if (typeof value === 'string') return s?.values ? valueTable(s.values)[value] ?? value : s?.prose ? prose(value) : value;
  if (!plain(value)) return value;
  if (s?.data) {
    const strip = s.strip_key ? new RegExp(s.strip_key, 'g') : null;
    return Object.fromEntries(Object.entries(value).map(([key, inner]) =>
      [strip ? key.replace(strip, '') : key, s.each ? word(spec(s.each), inner, path + '.' + key, ctx) : inner]));
  }
  const out = {};
  let list = null, same = null;
  for (const [key, inner] of Object.entries(value)) {
    if (key === 'same_as_before') { same = inner; continue; }
    if (key === 'items' && !s?.keys?.items) { list = word(s, inner, path, ctx); continue; }
    let sub = spec(s?.keys?.[key] ?? TABLE.common[key]);
    if (!sub) { ctx.unknown(path + '.' + key); out[key] = inner; continue; }
    if (sub.drop) continue;
    // The program's own explanations inside a block (its notes, a plan's clock) name keys by their wording (map §8).
    if (PROGRAM_WORDS.has(key) && !s?.own_notes) sub = { ...sub, prose: true };
    out[sub.as ?? key] = word(sub, inner, path + '.' + key, ctx);
  }
  // A list with nothing beside it but the folded line reads as the list (the folded line its last entry).
  if (list !== null && !Object.keys(out).length) {
    const items = Array.isArray(list) ? list : [list];
    return isSame(same) ? [...items, sameLine(same, ctx.names)] : items;
  }
  if (list !== null) out[spec(TABLE.common.items)?.as ?? '各条'] = list;
  if (isSame(same)) out[SAME_KEY(same.count)] = sameValue(same, ctx.names);
  else if (typeof same === 'string') out[SAME_KEY('几')] = same;
  // An object with one field left reads as that field (`flat`: a place by its name, a text by itself).
  const fields = Object.keys(out);
  return s?.flat && fields.length === 1 ? out[fields[0]] : out;
}

/** The parts of a notice in their order (map G9): where she is, what woke her and its facts, the delivery's own lists,
 * the people, the blocks as composed (the persona's order), the program's rules, and last what a program-opened turn
 * brings. */
const HEAD = ['在哪', '这里算不算家里', '是什么叫醒了你', '为什么叫醒你', '叫醒你的那一行', '那一行是谁说的', '那一行 @ 了谁',
  '那一行回复的是', '那一行是不是在回你', '和那一行有关的几行', '这个人前面刚说的几行', '群里在跟的队形', '程序为什么来问你',
  '补读进来的旧话', '可能是在回你', '这个人你屏蔽了，本来叫醒你的原因', '这个群你在歇着，本来叫醒你的原因', '你刚才为什么决定接话',
  '有人叫了你', '这几块整块没变', '这些行前面给过', '对话刚整理过', '太长、这次省掉的', '上一段对话的整理', '说到的人'];
const TAIL = ['程序的规矩', '叫醒你的事', '交回来的结果'];
const ROW_BLOCKS = ['delivered_history'];
const THREAD_ROWS = ['related_messages', 'current_speaker_tail'];
const THREAD_WORDS = { related_messages: '和那一行有关的几行', current_speaker_tail: '这个人前面刚说的几行' };

/** The composed context drawn in her words. `full`: the internal context before composition (a thread's every line,
 * shown or not, is named by its number). `old`: blocks named unchanged after a copy in today's form, whose old code
 * name goes beside the new one. `line`: the input row id of the platform line that called her, when one did. Returns
 * the notice, the rows it no longer carries (to arrive as lines), and the keys the table lacked. */
export function renderIntake(composed, { full = {}, old = new Set(), line } = {}) {
  const context = composed.context, unknown = new Set(), rules = [];
  const ctx = { unknown: path => unknown.add(path), names: blockName };
  const out = new Map(), body = [];
  const put = (key, value) => {
    if (out.has(key) && plain(out.get(key)) && plain(value)) out.set(key, { ...out.get(key), ...value });
    else out.set(key, value);
  };
  const rows = [];
  const take = row => { if (plain(row) && !rows.some(seen => seen._id && seen._id === row._id)) rows.push(row); };
  for (const [key, value] of Object.entries(context)) {
    const s = blockSpec(key);
    if (ROW_BLOCKS.includes(key)) { for (const row of Array.isArray(value) ? value : []) take(row); continue; }
    switch (key) {
      case 'scene': put('在哪', value); continue;
      case 'session_class': continue;
      case 'speaker': put('那一行是谁说的', value); continue;
      case 'woken_by_program': put('是什么叫醒了你', value); continue;
      case 'attend_from_program':
        put('你刚才为什么决定接话', typeof value === 'string' ? value.replace(/^你刚才决定接这次话：/, '') : value); continue;
      case 'called_from_program': put('有人叫了你', value); continue;
      case 'unchanged_from_program': {
        const names = [];
        for (const name of Array.isArray(value) ? value : []) {
          if (blockSpec(name)?.drop) continue;
          const shown = old.has(name) ? blockName(name) + '（' + name + '）' : blockName(name);
          if (!names.includes(shown)) names.push(shown);
        }
        if (names.length) put('这几块整块没变', names);
        continue;
      }
      case 'repeated_from_program': {
        const units = { history_rows: '行', memories: '条', your_thoughts: '条' };
        put('这些行前面给过', Object.fromEntries(Object.entries(value ?? {})
          .map(([field, n]) => [spec(s.keys[field])?.as ?? (ctx.unknown(key + '.' + field), field), n + ' ' + (units[field] ?? '条')])));
        continue;
      }
      case 'restored_from_program':
        put('对话刚整理过', '前面给过的东西有的已经不在眼前，下面这些是重新给的全份'); continue;
      case 'trimmed_from_program': {
        const left = value?.left_out ?? {};
        put('太长、这次省掉的', Object.fromEntries(Object.entries(left).map(([path, n]) =>
          path === 'shortened_texts' ? ['截短的长文字', n + ' 段'] : [path, n + ' 条'])));
        if (typeof value?.note === 'string') rules.push({ 属于: '太长、这次省掉的', 规矩: prose(value.note) });
        continue;
      }
      case 'event': {
        if (!plain(value)) continue;
        if (value.line) put('叫醒你的那一行', value.line);
        // What a turn the program opened says is the program's (or her action side's) words. A person's calling line,
        // when the notice still carries it (it is not in front of her: a restore after a compaction took it), is never
        // the program's: it arrives as a line under its speaker's head, with its number, like the rows (rule 4).
        const opened = Boolean(full.woken_by_program ?? context.woken_by_program);
        if (typeof value.text === 'string' && opened) body.push(['叫醒你的事', prose(value.text)]);
        else if (typeof value.text === 'string') take(callingRow(value, full.speaker ?? context.speaker, line));
        if (Array.isArray(value.trusted_context_events) && value.trusted_context_events.length) {
          // The line a task was asked in is named by its place when the worker gave it (map G3); composition found it
          // on the surface by its id, which goes here.
          const placed = item => plain(item) && typeof item.original_input_place === 'string'
            ? (({ original_input_place: place, ...rest }) => ({ ...rest, original_input_id: place }))(item) : item;
          body.push(['交回来的结果', word(spec(s.keys.trusted_context_events), value.trusted_context_events.map(placed),
            'event.trusted_context_events', ctx)]);
        }
        for (const field of Object.keys(value)) if (!['line', 'text', 'trusted_context_events', 'event_id'].includes(field))
          put(spec(s.keys[field])?.as ?? (ctx.unknown('event.' + field), field), value[field]);
        continue;
      }
      case 'group_continuity_from_program': {
        if (!plain(value)) continue;
        for (const field of THREAD_ROWS) for (const row of Array.isArray(value[field]) ? value[field] : []) take(row);
        const thread = plain(full.group_continuity_from_program) ? full.group_continuity_from_program : value;
        for (const field of THREAD_ROWS) {
          const numbers = (Array.isArray(thread[field]) ? thread[field] : []).filter(row => Number.isInteger(row?.scene_seq))
            .map(row => '〔' + row.scene_seq + '〕');
          if (numbers.length) put(THREAD_WORDS[field], numbers);
        }
        // A reply to a line with no number (one the program has no record of) says what its label line says.
        if (context.event?.line || value.reply_line) put('那一行回复的是', value.reply_line
          ?? (value.reply_message_id || value.reply_to ? '回复了一条更早的消息' : '没有回复哪一行'));
        for (const [field, inner] of Object.entries(value)) {
          if (THREAD_ROWS.includes(field) || field === 'reply_line') continue;
          const sub = spec(s.keys[field]);
          if (!sub) { ctx.unknown(key + '.' + field); put(field, inner); continue; }
          if (sub.drop) continue;
          if (field === 'mentions' && !context.event?.line) continue;
          put(sub.as, word(sub, inner, key + '.' + field, ctx));
        }
        continue;
      }
      case RULES: {
        const items = Array.isArray(value) ? value : plain(value) && Array.isArray(value.items) ? value.items : [];
        for (const item of items) if (plain(item))
          rules.push({ 属于: blockName(item.rule_of), 规矩: prose(String(item.rule ?? '')) });
        if (plain(value) && isSame(value.same_as_before)) rules.push(sameLine(value.same_as_before, blockName));
        continue;
      }
      case 'memories': {
        // A memory that is a person's line is named by that line (map G3); its id stays the program's.
        const named = item => plain(item) && item.line_place ? (({ _id: _id, ...rest }) => rest)(item) : item;
        const items = Array.isArray(value) ? value.map(named) : value;
        body.push([s.as, word(s, items, key, ctx)]);
        continue;
      }
      case 'undelivered_outbound_not_public': {
        // Her line not sent yet has its number already (it was queued with one): named by it (map G3).
        const named = item => plain(item) && Number.isInteger(item.scene_seq)
          ? (({ _id: _id, scene_seq: seq, ...rest }) => ({ line: '〔' + seq + '〕', ...rest }))(item) : item;
        const list = Array.isArray(value) ? value.map(named)
          : plain(value) && Array.isArray(value.items) ? { ...value, items: value.items.map(named) } : value;
        body.push([s.as, word(s, list, key, ctx)]);
        continue;
      }
      case 'speak_from_program':
        // What is left of it are facts of this turn, each a part of its own (map §1).
        for (const [field, inner] of Object.entries(plain(value) ? value : {})) {
          const sub = spec(s.keys[field]);
          if (!sub) { ctx.unknown(key + '.' + field); put(field, inner); } else if (!sub.drop) put(sub.as, word(sub, inner, key + '.' + field, ctx));
        }
        continue;
      default: {
        if (!s) { unknown.add(key); body.push([key, value]); continue; }
        if (s.drop) continue;
        body.push([s.as, word(s, value, key, ctx)]);
      }
    }
  }
  if (out.has('在哪')) put('这里算不算家里', context.session_class === 'owner_private' ? '算' : '不算');
  for (const [key, value] of body) if (!TAIL.includes(key)) put(key, value);
  if (rules.length) put('程序的规矩', rules);
  for (const [key, value] of body) if (TAIL.includes(key)) put(key, value);
  const notice = {};
  for (const key of HEAD) if (out.has(key)) notice[key] = out.get(key);
  for (const [key, value] of out) if (!HEAD.includes(key) && !TAIL.includes(key)) notice[key] = value;
  for (const key of TAIL) if (out.has(key)) notice[key] = out.get(key);
  return { notice, rows: ordered(rows), unknown: [...unknown] };
}

/** The line that called her as a row of the lines message: its speaker's label, its number from `event.line`, its
 * text; the input row id when a platform line called her, so the lines message records it as shown. */
function callingRow(event, speaker, id) {
  const seq = /〔(\d+)〕/.exec(String(event.line ?? ''))?.[1];
  return { ...(typeof id === 'string' && id ? { _id: id } : {}), ...(typeof speaker === 'string' ? { speaker } : {}),
    ...(seq ? { scene_seq: Number(seq) } : {}), text: event.text };
}

/** Rows of this conversation by their numbers; with a line of another conversation among them, as composed. */
function ordered(rows) {
  const local = rows.every(row => Number.isInteger(row.scene_seq) && !row.scene);
  return local ? [...rows].sort((a, b) => a.scene_seq - b.scene_seq) : rows;
}

/** One line of someone's text as she reads it: a leading > reads full-width, as people.said_line has it. */
const saidLine = line => {
  const stripped = line.trimStart();
  return stripped.startsWith('>') ? line.slice(0, line.length - stripped.length) + '＞' + stripped.slice(1) : line;
};

/** A row the notice no longer carries, as a line: its head (who, when, where when not here, its number) and the text
 * indented below it, in the form of the label lines around it; hers headed 你. */
export function rowLine(row) {
  const number = Number.isInteger(row.scene_seq) ? '〔' + row.scene_seq + '〕' : '';
  const where = typeof row.scene === 'string' && row.scene ? row.scene : '';
  const marks = [row.notice, row.recalled, row.arrived ? '到的时候 ' + row.arrived : null].filter(Boolean);
  const head = [row.speaker ?? '某人', row.at, (where + number) || null].filter(Boolean).join(' ')
    + (marks.length ? '（' + marks.join('；') + '）' : '');
  const lines = [head];
  if (typeof row.quotes === 'string' && row.quotes) lines.push('  > 回复 ' + row.quotes);
  const text = typeof row.text === 'string' ? row.text : '';
  for (const line of text.split('\n')) lines.push('  ' + saidLine(line));
  if (row.not_landed) lines.push('  （' + row.not_landed + '）');
  if (plain(row.attachment) && row.attachment.note) lines.push('  （' + row.attachment.note + '）');
  if (row.attachment_skipped) lines.push('  （' + (typeof row.attachment_skipped === 'string' ? row.attachment_skipped : '附件没跟着发出去') + '）');
  return lines.join('\n');
}

/** The lines a notice no longer carries, as the text of their own message. */
export const linesText = rows => rows.map(rowLine).join('\n');

/** A code identifier (a name with `_` or `.`): the only names `prose` rewrites. A bare word (scene, here, short) is as
 * likely English in her own words or her action side's as a key, so it is never rewritten; program text that names
 * such a key has a twin in her words instead. */
export const CODE_NAME = /[_.]/;

/** Program text that names a key by its code name, with her wording instead (map §8). `both`: the old code name stays
 * in brackets beside it (a refusal during the changeover). */
export function prose(text, { both = false } = {}) {
  if (typeof text !== 'string' || !text) return text;
  const names = Object.keys(TABLE.prose).filter(name => CODE_NAME.test(name)).sort((a, b) => b.length - a.length);
  if (!names.length) return text;
  const pattern = new RegExp('(?<![A-Za-z_.])(' + names.map(name => name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')
    + ')(?![A-Za-z_])', 'g');
  return text.replace(pattern, name => '「' + TABLE.prose[name] + '」' + (both ? '（' + name + '）' : ''));
}
