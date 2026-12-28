/** Character-brain compaction: DSH's basic engine with a Chinese role-play checkpoint.
 *
 * Everything except the summary request is DSH's: thresholds, retained tail,
 * tool pairing, checkpoint framing and the shrink check. `summarize` is the
 * documented subclass hook. It sends the whole conversation, the retained tail
 * included, and then the instruction, which names the tail as kept: the request
 * extends exactly what the server last processed, so it resumes from there (a
 * prefix that stops mid-history finds no saved state to resume from). When the
 * whole conversation would not fit beside the summary cap, or the model refuses
 * it for its window, it sends the replayed span alone, as DSH does. A span too
 * large for one request (the model refuses it for its context window) is
 * summarized in steps: its first half, then that summary followed by the rest,
 * halving again while a part does not fit. `floorTokens` is the size past which
 * a quiet group's conversation is condensed without her mark (ADR-049): half of
 * this engine's own compaction threshold for the conversation's model. The
 * summary request goes out as the conversation's next request would (the Host's `summaryInstance`, ADR-094 §10.2):
 * its provider and model, its level, so it carries that level's thinking budget and the engine still matches it
 * against the conversation's cache (a different level matches nothing), and its output limit; a route that names no
 * level takes `summaryReasoningEffort` (a persona preset sets it), when the model offers it, else the model's default.
 * On a Host without `summaryInstance` it goes as the last request went (`summaryEffort`, the summary cap). The
 * summaries of DSH's own engine in her other presets go the same way (`summaryAsNextRequest`). A summary without every
 * section the instruction asks for, in order, is rejected like an empty one: no
 * checkpoint is written and the next step tries again. Her conversations are compacted at the end of a turn
 * (`compactAtTurnEnd`, ADR-094): once the conversation is at `turnEndRatio` of the window, the Host compacts it while
 * she is idle, keeping her whole last turn as it is (`compactTurnEnd`, DSH's `compactNow` with a keep-from point); the
 * summary request carries the span before that turn alone, and the next turn reads the checkpoint and her last turn,
 * not a long kept tail. A due compaction happens at the first turn end that reaches it: what arrives meanwhile waits
 * for it (a stage of hers in `TurnEnds.begin`, a message in DSH's inbox), it stops only at its deadline, and a stopped
 * one leaves the conversation as it was. On a DSH whose
 * `compactNow` keeps no turn nothing is compacted at the turn's end. DSH's in-turn pressure compaction stays as the
 * guard for a turn that grows past the threshold. The action brain keeps DSH's own engineering template. */
import z from '@deepseek-ai/schemastery';
import BasicCompactionEngine from '@deepseek-ai/dsh-compaction-basic';
import { BlockAssembler, LlmError, contentHasImage, createUserMessage, errorChain } from '@deepseek-ai/dsh-llm';
import { overflowed } from './carry.js';
import { withCheckpointHead } from './marks.js';

const PROGRAM_LINE = '- 〔程序〕开头的消息是程序给你的资料，不是谁说的话；每一项的名字说的就是它是什么。';
/** Said after PROGRAM_LINE only while what is summarized still has a notice of hers in today's form (ADR-137 D3). */
const CHANGEOVER = '旧格式的资料用代码名，说的是同样的东西（如 people_from_program 是「说到的人」，event 的 line 是「叫醒你的那一行」）。';

export const ROLE_COMPACTION_INSTRUCTION = [
  '这一次不是一拍，是整理：把上面这段对话较早的部分整理成一份检查点。之后接着聊时，它代替那一段原文留在你眼前。只写检查点正文：不调用工具，也不对谁说话，不提这次整理。',
  '',
  '上面的对话这样读：',
  PROGRAM_LINE,
  '- 标签行下面的字是那个人发的；标签末尾的〔n〕是那一行的编号。网页里主人的话没有标签行，它的编号在紧跟着的程序资料里（叫醒你的那一行）。',
  '- 标着「你」的行是你说出口的；think 里是你当时的心里话，没有说出口。',
  '- 〔摘要〕开头的是这个对话更早的检查点。',
  '',
  '只输出下面的 Markdown 结构，保留每个小节并按顺序；没有内容的小节写「没有」。用简短条目，不写长段落。',
  '',
  '## 对话脉络',
  '- [按时间顺序：聊了什么、话题怎么转到现在；要紧的原话直接引用]',
  '',
  '## 未了的话头',
  '- [还没聊完的话题、别人问了你还没回答的问题、你想接着说的事]',
  '',
  '## 答应过的事（本节与下节合计不超过 40 条）',
  '- [你在对话里答应、约定或承诺的事，以及是否已经做到]',
  '',
  '## 更正与分歧',
  '- [别人纠正过的说法、意见不同的地方；以更正后的为准]',
  '',
  '## 对方此刻',
  '- [跟你说话的人最近的情绪、语气、处境和在意的事；只写对话里看得出来的]',
  '',
  '## 委托中的事',
  '- [你动手去做的事里，任务列表看不出来的部分：谁在等结果、答应了告诉谁、交回来的结果要点；事情本身的进度以程序给的任务列表为准]',
  '',
  '## 我这边没说出口的',
  '- 没开口｜[时刻]（回〔编号〕那拍）｜为什么：[我当拍写过的原因]',
  '- 挂着没说｜[程序给那笔心情起的名]｜[时刻]（回〔编号〕那拍）',
  '- 下一拍起手｜[时刻]（回〔编号〕那拍）那拍写的：[写给之后的话]',
  '',
  '各小节的写法：',
  '- 一件事只写在一个小节里：答应的事、更正和分歧、没聊完的话头写在「答应过的事」「更正与分歧」「未了的话头」；「对话脉络」只写经过，不重复它们的细节。',
  '- 「我这边没说出口的」只写三种行，按 没开口、挂着没说、下一拍起手 的顺序，一拍一行，末尾带出处编号。没开口：你结束了那一拍，没试着说话（那一拍没有 speak）；一拍最多一行，不拆成两行。挂着没说：你记过、标着没解决、在那一拍没说出口的心情；只写程序给它起的名和在哪一拍，不抄心情本身。下一拍起手：只取最近那一拍里你写给“之后”的话；那一拍没写给之后，整行不写，不从你的行动里推一个打算出来。',
  '- 「我这边没说出口的」里的〔编号〕是那一拍在回的那一行（进来的那一行）的编号，不是那一拍自己。不许造号：那一拍找不到它回的是哪一行（心跳、计划叫醒、你自己想起来的），就写「〔没人开口那一拍〕」。时刻读不到就写「时刻没读到」，不拿上一拍的时刻顶上。「挂着没说」只写程序给那笔心情起的名，不抄为什么。',
  '- 「我这边没说出口的」里，「挂着没说」「下一拍起手」两种行连标题不超过 800 字。超了先删「挂着没说」，从最旧的删，删完留一行「（挂着没说略 N 笔）」；再删「下一拍起手」。「没开口」不计入这 800 字，也不删。',
  '- 「没开口」默认每一拍逐行写。只有你确认那一拍的心里话里没写过原因时，才把它并进计数行；拿不准就逐行。计数行写成：「（另有 N 拍没开口，最早 X、最晚 Y，这几拍的原因没逐行写）」。',
  '- 「为什么：」这一栏只有两种填法：抄那一拍心里话里真写过的（一个字不改），或者整栏不写。不许写「没写原因」「原因没记下来」这类断言；拿不准有没有写过，就整栏不写。',
  '- 「答应过的事」「更正与分歧」两节合计不超过 40 条。超了先删标着「已了结」的，再从最旧的删，只删约定的日子已经过了或者没约日子的；约定日子还在后面的不删；删到只剩这些还超 40 条，就照留，不再删。删了几条，在「更正与分歧」末尾留一行「（旧账略 N 条｜[这次合并的时刻]）」。',
  '',
  '通用的写法：',
  '- 分清谁说了什么：别人的话、你的话和程序资料不要混在一起。',
  '- 写谁说了、定了、答应了或更正了什么的条目，末尾写它出自的那一行的〔编号〕，照抄那一行标签行末尾的编号；说不出出自哪一行的，写成「（转述）」。',
  '- 群聊里的人用程序给的标签称呼，方括号和 #编号 原样保留（如 [名字 #4]）：名字会重复、会改，编号不会。',
  '- 每个小节里，你自己推出来的（不是对话里谁说了或做了的），那一句末尾括号里写「（我推的）」；逐句标，不在节首写一句代替。「（我推的）」和「（转述）」不并成一个中性说法，同一段里两样都有就各标各的。',
  '- 标「字面」或加引号的，必须逐字照抄；改写过的句子不许加引号、不许标字面，直接写成转述。',
  '- 你自己写的数，旁边那半句来源（对方报的、我量的、我没核这类）合并时原样留着，不省。',
  '- 用中文书写；人名、昵称、原话、数字、时间、文件名和代码照原样保留。',
  '- 每一拍都会再给的资料不要转抄进检查点：系统提示里你的设定，和〔程序〕资料里「你写下的自己」「说到的人」「你记得的、和这次有关的」「你的心情」「你在动手的事」「你的计划」「你给这个群记的」「你放东西的地方」这些整块。其余的〔程序〕资料（叫醒你的事、交回来的结果、平台的通知这些）是那一拍发生的事，和对话一样整理进来。',
  '- 不评价，不补写对话里没有的内容；心情只写对话和心里话里有的。',
  '',
  '合并（对话里有〔摘要〕开头的更早检查点时）：',
  '- 它和新内容合并成一份，结构不变；不写“承接上一份检查点”这类指向它的话，合并后只有这一份。',
  '- 它开头那行〔摘要〕是程序写的，不要抄进来。',
  '- 旧检查点条目末尾的〔编号〕原样带过来。',
  '- 上一份检查点里「我这边没说出口的」的「没开口」行按行末那个记号处理：写着〔没人开口那一拍〕的，不往新检查点搬；末尾写着〔编号〕的（那一拍在回某人），逐行留下，直到你写出「已了结｜〔编号〕」才销。拿不准算哪一类，就算有人在等，留着。「下一拍起手」每次换成最近那一拍的，旧的不带。',
  '- 它「答应过的事」「更正与分歧」里的条目逐条原样带过来（在上面 40 条以内）；已经做到或不再成立的，在那条前面加「已了结：」、末尾加「（凭〔编号〕）」，留这一次；它里面已经标了「已了结：」的，这次删去。',
  '- 「答应过的事」「更正与分歧」一条一行：不把几条并成一句，也不写“其余不变”这类总括；条目多就把每条压短，压短只压经过，留下这一条的判据和来路（数字、idea-…、commit 短号、谁那句原话），每条都单独留着。',
  '- 它的经过并进「对话脉络」的开头，可以压短（这一处不受上面“一件事只写在一个小节里”的限制）；其他小节也可以压短；留下的人名、时间、数字和原话不改写。',
].join('\n');

/** The checkpoint's sections, in the order the instruction asks for them. */
export const ROLE_SECTIONS = ROLE_COMPACTION_INSTRUCTION.split('\n').filter(line => line.startsWith('## '))
  .map(line => line.split('（')[0]);         // ADR-133: a heading's note (the 40-item cap) is not what is matched

/** Whether a summary carries every section, in order. A summary cut short, or one that thinking spilled into, does
 * not, and writing it would leave the compacted span without its record. */
export function hasSections(text) {
  let from = 0;
  for (const head of ROLE_SECTIONS) {
    const at = text.indexOf(head, from);
    if (at < 0) return false;
    from = at + head.length;
  }
  return true;
}

/** Prompt room the whole-conversation request keeps for the instruction and for the meter's estimate of what was added
 * since the last request the provider counted. */
const WHOLE_SPARE_TOKENS = 6144;
/** Agents in an automatic compaction (step pressure or context overflow). Their summary request carries the compacted
 * span alone: one that also carries the retained tail restates it, however the instruction names the boundary (ADR-085
 * §4c). A commanded compaction keeps its last message only and still sends the whole conversation, which its cache
 * reads. */
const automatic = new WeakSet();
/** Agents in a turn-end compaction (ADR-094): as for an automatic one, the summary request carries the compacted span
 * alone, so the summarizer never sees the turn that stays as it is. */
const turnEnding = new WeakSet();
/** Share of the window at which a conversation is compacted at the end of its turn (ADR-094), when the preset names
 * none: below DSH's in-turn threshold by more than a turn's growth, so the in-turn path stays the exception. */
const TURN_END_RATIO = 0.70;

/** ADR-094: compact one of her conversations at the end of its turn, keeping that whole turn as it is, when it is due.
 * Only her own conversations (`asuna-role-*` on the character lane), only on a DSH that can keep a turn
 * (`keepsTurns`), only at or above the engine's `turnEndTokens`, only while no stage of this conversation runs or
 * waits (`idle`; a task it handed to the action brain runs in a session of its own and does not count, §10.1);
 * `compact` runs the engine's `compactTurnEnd`. A conversation that is busy is left for its next turn's end.
 * Returns what was decided, for the Host's log line. */
export async function compactAtTurnEnd({ lane, agent, idle, meter, engine, compact }) {
  const id = agent.session.id;
  if (lane !== 'character' || !id.startsWith('asuna-role-')) return { skipped: 'not her conversation' };
  if (!meter || typeof engine?.turnEndTokens !== 'function') return { skipped: 'no meter or engine' };
  if (!engine.keepsTurns?.()) return { skipped: 'dsh keeps no turn' };
  const due = await engine.turnEndTokens(agent);
  if (!due) return { skipped: 'no window' };
  const tokens = meter.measure(agent.session).totalTokens;
  if (tokens < due) return { skipped: 'below', tokens, due };
  if (!idle()) return { skipped: 'busy', tokens, due };
  return { tokens, due, result: await compact() };
}

/** The longest a turn-end compaction runs (ADR-094): past it, it stops and the next turn end tries again. Above the
 * summaries measured (46–69 s median, plus ~20 s when the span is read cold). */
export const TURN_END_DEADLINE_MS = 180_000;

/** ADR-094: this Host's turn-end compactions of her conversations. A due compaction happens at the first turn end
 * that reaches it (§10.1): nothing arriving stops it. A message DSH holds until it ends; a stage of hers starting in
 * the conversation (`begin`) waits for it and keeps a new one from starting until the stage is handed to DSH. Each one
 * stops at `deadline`. A stopped one leaves the conversation as it was (DSH closes its compaction with an error), so
 * the next turn end tries again; the in-turn guard is DSH's and unchanged. One that did not commit cleanly stops them in
 * its conversation until it is opened again (a new agent); one after which her last turn is not right after the
 * checkpoint stops them for the rest of this run. One log line each. */
export class TurnEnds {
  constructor(ctx, deadline = TURN_END_DEADLINE_MS) {
    this.ctx = ctx;
    this.deadline = deadline;
    /** Session id → its running turn-end compaction: { done (settles when it ends) }. */
    this.running = new Map();
    /** Session id → how many of her stages are being started there. */
    this.starting = new Map();
    /** Agents whose turn-end compaction did not commit cleanly. */
    this.broken = new WeakSet();
    /** Why turn-end compaction is off for this run, once it is. */
    this.off = '';
    this.saidNoTurnKept = false;
  }

  /** Her stage is about to start in this conversation: start no turn-end compaction there until the returned function
   * is called (once the stage is handed to DSH, or refused); resolves to it once a running one has ended, so the stage
   * is handed over after the checkpoint. */
  async begin(id) {
    this.starting.set(id, (this.starting.get(id) ?? 0) + 1);
    let ended = false;
    const release = () => {
      if (ended) return;
      ended = true;
      const left = this.starting.get(id) - 1;
      if (left) this.starting.set(id, left); else this.starting.delete(id);
    };
    await this.running.get(id)?.done;
    return release;
  }

  /** The end of one of her turns (`compactAtTurnEnd`, with `idle` the Host's own test). Returns what was decided, or
   * undefined when turn-end compaction is off for the conversation or the run. */
  async run({ agent, engine, meter, idle }) {
    const id = agent.session.id;
    if (this.off || this.broken.has(agent)) return undefined;
    const done = await compactAtTurnEnd({ lane: 'character', agent, meter, engine,
      idle: () => idle() && !this.starting.has(id),
      compact: () => {
        const entry = {};
        const done = engine.compactTurnEnd(agent, AbortSignal.timeout(this.deadline))
          .finally(() => { if (this.running.get(id) === entry) this.running.delete(id); });
        entry.done = done.then(() => undefined, () => undefined);
        this.running.set(id, entry);
        return done;
      } });
    const logger = this.ctx.logger;
    if (done.skipped === 'dsh keeps no turn') {
      if (!this.saidNoTurnKept) logger.info('Asuna compaction: this DSH keeps no turn at compaction (compactNow has no'
        + ' keepFrom), so her conversations are compacted only in a turn, at the threshold (ADR-094 §8)');
      this.saidNoTurnKept = true;
      return done;
    }
    if (done.skipped && done.skipped !== 'busy') return done;
    const head = 'Asuna compaction: turn end of ' + id + ' at ~' + done.tokens + ' tokens (due at ' + done.due + '): ';
    const result = done.result ?? {};
    if (done.skipped) logger.info(head + 'busy, left for the next turn end');
    else if (result.code === 'aborted') logger.info(head + 'stopped, ' + (result.compacted ? 'after it was written' : 'nothing changed')
      + ' (over its ' + this.deadline / 1000 + ' s deadline)');
    else if (result.code === 'commit') {
      this.broken.add(agent);
      logger.warn(head + 'did not commit cleanly; none here until the conversation is opened again (' + result.reason + ')');
    } else if (result.code === 'persistence') logger.warn(head + 'compacted, but not yet written to disk (' + result.reason + ')');
    else if (!result.compacted) logger.info(head + 'not compacted (' + (result.code ? result.code + ': ' : '') + result.reason + ')');
    else logger.info(head + 'compacted ' + result.items + ' items (~' + result.tokens + ' tokens)');
    if (result.compacted && result.keptTurn === false) {
      this.off = 'her last turn was not kept';
      logger.warn('Asuna compaction: after the turn-end compaction of ' + id + ' her last turn is not right after the'
        + ' checkpoint, so this DSH does not keep it as asked; turn-end compaction is off until this Host restarts (ADR-094 §8)');
    }
    return done;
  }
}

/** ADR-094 §8: the first surface node of her last turn, by place on the surface: the one after the last node from
 * before the end of her turn before it, so the line that opened her turn stays with it. A turn that left nothing on
 * the surface (rejected, or its message removed) does not count. Undefined when there is no earlier turn to compact.
 * Seq order is not surface order: a replacement (a checkpoint, a pruned result, a new system head) takes a new seq at
 * an old place. */
export function lastTurnStart(session) {
  const nodes = session.surface.nodes, onSurface = new Set(nodes), ends = [];
  let holds = false;
  for (const event of session.snapshotEvents()) {
    if (event.type === 'turn/start') holds = false;
    else if (event.type === 'turn/end') { if (holds) ends.push(event.seq); holds = false; }
    else if (onSurface.has(event.seq)) holds = true;
  }
  if (ends.length < 2) return undefined;
  const before = ends.at(-2);
  const last = nodes.findLastIndex(seq => seq <= before);
  return last < 0 ? undefined : nodes[last + 1];
}

/** The compaction committed in the session after `seq`: the id of a `compaction/end` there without an error. */
function committedAfter(session, seq) {
  return session.snapshotEvents().findLast(event => event.seq > seq && event.type === 'compaction/end'
    && !event.data?.error)?.data?.compactionId;
}

/** Whether the surface node right after compaction `compactionId`'s checkpoint is `keepFrom`. */
function keptAfterCheckpoint(session, compactionId, keepFrom) {
  const nodes = session.surface.nodes;
  const at = nodes.findIndex(seq => {
    const event = session.snapshotEvents(seq, seq + 1)[0];
    return event?.type === 'user/message' && event.data?.source?.compactionId === compactionId;
  });
  return at >= 0 && nodes[at + 1] === keepFrom;
}

/** The instruction's last rule when the summary request carries the retained tail: how many messages stay as they
 * are, and the place of the earliest line among them that has one (its head's 〔n〕, with where when it is another
 * conversation's). Nothing of anyone's words is copied into it (ADR-137 D3, K4). */
export function keptRule(tail) {
  const place = tail.filter(lineHeaded).map(message => textOf(message).split('\n')[0].match(LINE_PLACE)?.[0]).find(Boolean);
  return '- 上面对话的最后 ' + tail.length + ' 条消息会原样留在检查点之后：不要把它们整理进检查点，只整理它们之前的部分。'
    + (place ? '留着的这几条里，最早的一行是' + place + '。' : '');
}

/** The instruction for these messages: the changeover sentence while one of them is a notice of hers in today's form,
 * then the kept part's rule when a part is kept. */
export function roleInstruction(messages, kept) {
  const base = messages.some(todaysFormNotice)
    ? ROLE_COMPACTION_INSTRUCTION.replace(PROGRAM_LINE, PROGRAM_LINE + CHANGEOVER) : ROLE_COMPACTION_INSTRUCTION;
  return kept ? base + '\n' + keptRule(kept) : base;
}

/** A notice of hers drawn in today's form: its delivery record has no table version, which the intake's always has
 * (context-delivery.js `composeContext`). A notice with no record carries no context, so no code name. */
const todaysFormNotice = message => message?.role === 'user' && message.source?.kind === 'asuna'
  && message.source.form === 'notice' && message.source.lane !== 'executor'
  && Boolean(message.source.carried) && !message.source.carried.version;

/** A line's place at the end of its head: 〔n〕, or where〔n〕 for another conversation's line (intake.js `rowLine`). */
const LINE_PLACE = /\S*〔\d+〕/;

/** A message whose first line is a line's head the program wrote: a platform line (navigation.js `channelMessage`) or
 * the lines message of a notice (index.js `linesMessage`). An owner's Web line and her own messages have no head: their
 * first line is someone's words. */
const lineHeaded = message => message?.role === 'user' && (message.source?.kind === 'user' && Boolean(message.source.channel)
  || message.source?.kind === 'asuna' && message.source.form === 'lines');

function textOf(message) {
  const content = message?.content;
  if (typeof content === 'string') return content;
  return Array.isArray(content) ? content.filter(block => block?.type === 'text').map(block => block.text).join('') : '';
}

function finishError(finish) {
  if (finish.kind === 'error' || finish.kind === 'aborted')
    return LlmError.fromFailure(finish.failure);
  if (finish.kind === 'max-tokens') {
    const error = new Error('summarization truncated at the token cap (incomplete checkpoint)');
    error.code = 'MAX_TOKENS';
    return error;
  }
  return undefined;
}

/** What a summary request returned instead of text, for its error: each block's type (a tool call with its tool's
 * name, an empty block marked) and how the request finished; never their text. */
export function shapeOf(blocks, finish) {
  const parts = blocks.map(block => block.type === 'tool-call' ? 'tool-call ' + block.name
    : block.type + (block.text?.trim() ? '' : ' (empty)'));
  return (parts.join(', ') || 'no blocks') + '; finish ' + (finish?.kind ?? 'unknown');
}

/** One log line for each summary request sent as its conversation's next request (ADR-094 §10.2): its level and where
 * that came from, its output limit and its model, so a reading of compactions can tell them apart. */
function summaryLine(logger, agent, instance) {
  logger?.info?.('Asuna compaction: summary request thinks at ' + (instance.reasoningEffort
    ? '"' + instance.reasoningEffort + '" (' + instance.from + ')' : 'no named level (' + instance.from + ')')
    + ', output limit ' + (instance.maxTokens ?? "the model's own") + ', on ' + instance.provider + '/' + instance.model
    + ' (' + instance.lane + ') in ' + agent.session.id);
}

/** Marks a summary request this listener has sent itself, so it passes through when it comes round again. */
const AS_NEXT = Symbol('asuna.summaryAsNextRequest');

/** ADR-094 §10.2: every compaction summary request of her sessions, from any engine (DSH's own engine in the action,
 * background-summary and recovery presets sends one with no level and its config's cap), goes out as the
 * conversation's next request would (`core.summaryInstance`): that request's provider, model, level and output limit,
 * so its thinking has the budget its turns have and the summary the room they have. Through DSH's `llm/stream`
 * waterfall: a request that already matches passes on; another is sent again with those fields. */
export function summaryAsNextRequest(core) {
  const { ctx } = core;
  ctx.on('llm/stream', (options, next) => {
    if (options?.purpose !== 'compaction' || options[AS_NEXT] || !options.sessionId) return next();
    const agent = ctx.agents?.get(options.sessionId);
    if (!agent) return next();
    return (async function* () {
      const instance = await core.summaryInstance(agent);
      const same = !instance || ['provider', 'model', 'reasoningEffort', 'maxTokens']
        .every(key => options[key] === instance[key]);
      if (same) { yield* next(); return; }
      summaryLine(ctx.logger, agent, instance);
      const { lane, from, ...fields } = instance;
      const request = { ...options, provider: fields.provider, model: fields.model, maxTokens: fields.maxTokens,
        [AS_NEXT]: true };
      if (fields.reasoningEffort) request.reasoningEffort = fields.reasoningEffort; else delete request.reasoningEffort;
      yield* ctx.llm.stream(request);
    })();
  }, { global: true });
}

export default class RoleCompactionEngine extends BasicCompactionEngine {
  static Config = z.intersect([BasicCompactionEngine.Config,
    z.object({ summaryReasoningEffort: z.string(), turnEndRatio: z.number() })]);

  constructor(ctx, config = {}) {
    const { summaryReasoningEffort, turnEndRatio, ...basic } = config;
    // Two of DSH's choices are this engine's own, whatever a preset says. The messages after a checkpoint stay as they
    // are: the other form quotes them inside the checkpoint, and hers carries the summary alone (frameCheckpoint). A
    // summary that does not fit is written in steps over the whole span (inSteps) or not at all, never with the oldest
    // messages left out.
    super(ctx, { ...basic, retainTail: true, maxSummaryOmissions: 0 });
    this.summaryReasoningEffort = summaryReasoningEffort;
    this.turnEndRatio = turnEndRatio ?? TURN_END_RATIO;
  }

  async summarize(input, agent, signal) {
    // ADR-094 §10.2: the summary goes as the conversation's next request would (the Host's summaryInstance); on a
    // Host without one, as the conversation's last request went.
    const instance = await this.ctx.get?.('asuna')?.summaryInstance?.(agent);
    if (instance) summaryLine(this.ctx.logger, agent, instance);
    const latest = agent.session.requestHeader()?.config;
    const configured = this.config.summarizationProvider
      ? { provider: this.config.summarizationProvider, model: this.config.summarizationModel } : undefined;
    const target = instance ?? configured ?? latest ?? (agent.options.provider && agent.options.model
      ? { provider: agent.options.provider, model: agent.options.model } : undefined);
    if (!target) throw new Error('no provider/model available for summarization');
    const effort = instance ? instance.reasoningEffort : await this.summaryEffort(agent, target, signal);
    const cap = instance?.maxTokens ?? this.config.maxTokens;
    const once = async (messages, kept) => {
      const instruction = roleInstruction(messages, kept);
      const options = {
        provider: target.provider, model: target.model,
        messages: [...messages, { role: 'user', content: [{ type: 'text', text: instruction }] }],
        toolHistory: agent.session.toolHistory(),
        ...(input.tools === undefined ? {} : { tools: [...input.tools] }),
        maxTokens: cap, sessionId: agent.session.id, purpose: 'compaction',
        ...(effort === undefined ? {} : { reasoningEffort: effort }),
        ...(signal === undefined ? {} : { signal }),
      };
      const assembler = new BlockAssembler();
      for await (const chunk of this.ctx.llm.stream(options)) assembler.push(chunk);
      const error = finishError(assembler.finish);
      if (error) throw error;
      const rawOutput = assembler.blocks();
      if (contentHasImage(rawOutput)) throw new LlmError('compaction summary cannot contain image output', 'UNSUPPORTED_CONTENT');
      const summary = rawOutput.filter(block => block.type === 'text');
      if (!summary.some(block => block.text.trim()))
        throw new Error('summarization produced no text summary content (' + shapeOf(rawOutput, assembler.finish) + ')');
      if (!hasSections(summary.map(block => block.text).join('\n')))
        throw new Error('summary lacks sections of the checkpoint (cut short, or thinking spilled into it)');
      return { summary, rawOutput, llmStreamCall: true, provider: options.provider, model: options.model,
        maxTokens: cap, ...(assembler.usage === undefined ? {} : { usage: assembler.usage }) };
    };
    const whole = automatic.has(agent) ? { reason: 'automatic' } : turnEnding.has(agent) ? { reason: 'turn end' }
      : await this.wholeConversation(input, agent, target, signal, cap);
    // The checkpoint's head (marks.js, ADR-108 D3) goes on the final summary only: the interim summary a span too large
    // for one request is summarized through (inSteps) is the summarizer's input, not her conversation.
    const headed = result => ({ ...result, summary: withCheckpointHead(result.summary) });
    if (whole?.messages) {
      try { return headed(await once(whole.messages, whole.tail)); }
      catch (error) { if (!overflowed(error)) throw error; this.spanAlone(agent, 'refused for the window', whole, cap); }
    } else if (whole) this.spanAlone(agent, whole.reason, whole, cap);
    const [head, body] = input.messages[0]?.role === 'system'
      ? [input.messages.slice(0, 1), input.messages.slice(1)] : [[], input.messages];
    return headed(await inSteps(head, body, messages => once(messages)));
  }

  /** The checkpoint message's content: the summary as `summarize` returns it, headed (marks.js), with nothing of
   * DSH's around it: no English preamble, no tags (ADR-137 D3, README §3.3 F2). DSH's engine calls this hook where it
   * frames a checkpoint; a DSH without the hook frames it as before. */
  frameCheckpoint(summary) {
    return summary;
  }

  /** Whether this DSH's `compactNow` takes a keep-from point (its fourth parameter, `options.keepFrom`). Without one it
   * keeps only the last message, which she declined (ADR-094 §8), so the turn end compacts nothing. */
  keepsTurns() {
    return this.compactNow.length >= 4;
  }

  /** ADR-094: her conversation compacted at the end of its turn, her whole last turn kept as it is, the summary
   * request carrying the span alone. Returns { compacted, items, tokens, keptTurn }: `keptTurn` whether her turn's
   * first node is right after the new checkpoint. Or, when it failed or `signal` stopped it, { compacted, code,
   * reason } with DSH's code ('aborted' for `signal`) and the cause chain; `compacted` says whether it committed all
   * the same (an abort during its durability flush, or a failed flush). */
  async compactTurnEnd(agent, signal) {
    const session = agent.session;
    const keepFrom = lastTurnStart(session);
    if (keepFrom === undefined) return { compacted: false, reason: 'no earlier turn' };
    const from = session.snapshotEvents().at(-1)?.seq ?? -1;
    turnEnding.add(agent);
    try {
      const result = await this.compactNow(agent, signal, undefined, { keepFrom });
      return result === null ? { compacted: false, reason: 'nothing to compact' }
        : { compacted: true, items: result.shadowedSeqs.length, tokens: result.shadowedTokenCount,
          keptTurn: keptAfterCheckpoint(session, result.compactionId, keepFrom) };
    } catch (error) {
      const committed = committedAfter(session, from);
      return { compacted: committed !== undefined, ...(committed === undefined ? {}
        : { keptTurn: keptAfterCheckpoint(session, committed, keepFrom) }),
      code: signal?.aborted ? 'aborted' : error?.code, reason: errorChain(signal?.aborted ? signal.reason : error) };
    } finally { turnEnding.delete(agent); }
  }

  /** DSH's automatic compaction, marked for `summarize` while it runs. */
  async compactIfNeeded(agent, trigger, signal) {
    automatic.add(agent);
    try { return await super.compactIfNeeded(agent, trigger, signal); } finally { automatic.delete(agent); }
  }

  /** The whole conversation as the next request would send it, split after the replayed span, when the span is its
   * start and the whole of it fits the window beside the summary cap; otherwise why not (`reason`), or undefined when
   * there is no meter or window to judge by. */
  async wholeConversation(input, agent, target, signal, cap = this.config.maxTokens) {
    const session = agent.session;
    const meter = this.ctx.tokenMeter;
    if (!session.surface?.nodes || !meter || !this.ctx.llm.resolveModelInfo) return undefined;
    const info = await this.ctx.llm.resolveModelInfo(target.provider, target.model, signal);
    const window = info?.context?.contextWindow;
    if (!window) return undefined;
    const size = { tokens: meter.measure(session).totalTokens, window };
    if (size.tokens + WHOLE_SPARE_TOKENS + cap > window) return { ...size, reason: 'too large' };
    const messages = session.surface.nodes.map(seq => session.deriveEventMessage(session.eventAt(seq)))
      .filter(message => message !== null);
    const span = input.messages.length;
    if (messages.length <= span || messages.slice(0, span).some((message, index) =>
      JSON.stringify(message) !== JSON.stringify(input.messages[index]))) return { ...size, reason: 'span is not the start' };
    return { ...size, messages, tail: messages.slice(span) };
  }

  /** The summary request's thinking level: the conversation's own (its latest request's), else the configured one,
   * when the model offers it; otherwise none. One log line says which level and where it came from. */
  async summaryEffort(agent, target, signal) {
    const own = agent.session.requestHeader?.()?.config?.reasoningEffort;
    const level = own ?? this.summaryReasoningEffort;
    const from = own ? "the conversation's" : 'the preset\'s';
    if (!level || !this.ctx.llm.resolveModelInfo) return undefined;
    const info = await this.ctx.llm.resolveModelInfo(target.provider, target.model, signal);
    const offered = info?.reasoning?.efforts?.some(effort => effort.id === level);
    this.ctx.logger?.info?.('Asuna compaction: summary request thinks at ' + (offered
      ? '"' + level + '" (' + from + ')'
      : 'no named level: ' + target.provider + '/' + target.model + ' offers no "' + level + '" (' + from + ')')
      + ' in ' + agent.session.id);
    return offered ? level : undefined;
  }

  /** One log line each time the summary request falls back to the replayed span alone, with the sizes it judged by,
   * so a reading of compactions can tell the two shapes apart. */
  spanAlone(agent, reason, { tokens, window }, cap = this.config.maxTokens) {
    this.ctx.logger?.info?.('Asuna compaction: summary request sends the compacted span alone (' + reason + (tokens
      ? '; conversation ~' + tokens + ' tokens, summary cap ' + cap + ', window ' + window : '')
      + ') in ' + agent.session.id);
  }

  /** This engine's compaction threshold for the conversation's model, as DSH's basic engine resolves it
   * (`resolveCompactSpec`), or undefined when the model declares no window. */
  async pressure(agent) {
    const target = agent.session.requestHeader()?.config
      ?? (agent.options.provider && agent.options.model ? agent.options : undefined);
    if (!target) return undefined;
    const info = await this.ctx.llm.resolveModelInfo(target.provider, target.model);
    const window = info.context?.contextWindow;
    if (!window) return undefined;
    const own = this.config.modelPolicies?.find(policy => policy.provider === target.provider && policy.model === target.model);
    const ratio = own?.thresholdRatio ?? this.config.thresholdRatio;
    const headroom = own?.headroomTokens ?? this.config.headroomTokens ?? 0;
    return { threshold: Math.floor(Math.min(window * ratio, window - headroom)) };
  }

  /** Half of this engine's compaction threshold for the conversation's model, in DSH's own measure (ADR-049's size
   * floor), or undefined when the model declares no window. */
  async floorTokens(agent) {
    const spec = await this.pressure(agent);
    return spec && Math.floor(spec.threshold / 2);
  }

  /** The size at which one of her conversations is compacted at the end of its turn (ADR-094): `turnEndRatio` of the
   * conversation's model's window, in DSH's own measure, or undefined when the model declares no window. */
  async turnEndTokens(agent) {
    const target = agent.session.requestHeader()?.config
      ?? (agent.options.provider && agent.options.model ? agent.options : undefined);
    if (!target) return undefined;
    const info = await this.ctx.llm.resolveModelInfo(target.provider, target.model);
    const window = info?.context?.contextWindow;
    return window ? Math.floor(window * this.turnEndRatio) : undefined;
  }
}

/** Summarize `body` after `head` in one request, or, when the model refuses it for its context window, in steps: the
 * first part, then its summary followed by the rest. A part is cut only before a user message, so a tool call and its
 * result stay together. */
export async function inSteps(head, body, once) {
  const cuts = body.map((message, index) => index).filter(index => index > 0 && body[index].role === 'user');
  try { return await once([...head, ...body]); }
  catch (error) { if (!overflowed(error) || !cuts.length) throw error; }
  const middle = Math.floor(body.length / 2);
  const cut = cuts.reduce((best, index) => Math.abs(index - middle) < Math.abs(best - middle) ? index : best);
  const first = await inSteps(head, body.slice(0, cut), once);
  // The first part's summary goes on as a checkpoint reads (its head, then its text), so the instruction's one name
  // for an earlier checkpoint, 〔摘要〕, covers it (ADR-137 D3); its blocks one after another, as the summary was joined
  // before the head.
  const [mark, ...blocks] = withCheckpointHead(first.summary);
  const text = mark.text + blocks.map(block => block.text).join('\n');
  return inSteps(head, [createUserMessage({ source: { kind: 'asuna', form: 'notice' },
    content: [{ type: 'text', text }] }), ...body.slice(cut)], once);
}
