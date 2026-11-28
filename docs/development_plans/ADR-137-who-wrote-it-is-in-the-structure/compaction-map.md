# ADR-137, the compaction: every input shape and what it becomes (skeleton)

The owner, 2026-11-29: the compaction's input is kept in ADR-137 and mapped like the intake (`intake-map.md`): every
shape, then the design, then the build. Built from the code on `main` (`82a1b38cdfc1`, D1 installed): the role
engine `packages/cognition-core/src/compaction.js`, its marks `marks.js`, the restore in `index.js`, the carried and
condensed blocks in `src/asuna/`, and DSH's pinned basic engine
(`node_modules/@deepseek-ai/dsh-compaction-basic/lib/index.js`). Nothing was run.

**Skeleton.** Each row says what the shape is, where it is built and what it is today. The column of what the
intake's rules (G1–G9) make of it is filled in the next step (the flesh).

## A. What the compactor reads (one request: the span, then the instruction; her tools attached)

| Row | Shape | Built at | Today | Becomes |
|---|---|---|---|---|
| A1 | **The span**: the part of her conversation being compacted, message by message as she read it | DSH `prepareCompaction`; `compaction.js:441` (the whole conversation), `:476` (the span alone) | her messages unchanged: a prefix of her conversation, so the request extends her cache (README §4.3) | |
| A1a | … the program's notices | `index.js:915` `message()` | 〔程序〕 + the intake's JSON (since D1) | |
| A1b | … the lines messages and pictures messages | `index.js:220` `linesMessage`; the pictures message | label lines; image parts | |
| A1c | … her own steps | DSH session | `think`, `speak`, tool calls and their results | |
| A1d | … an earlier checkpoint | DSH `frameSummary` (B1) | English preamble, `<compacted-summary>`, 〔摘要〕 head, Markdown | |
| A1e | … a restore notice | `index.js:953` `restored()` | the intake (D1) | |
| A1f | … system and developer messages, DSH's runtime context | DSH | DSH's fixed words | |
| A2 | **The instruction**: one user message after the span | `compaction.js:38-93` `ROLE_COMPACTION_INSTRUCTION`, sent at `:364-367` | Chinese prose, one block | |
| A2a | … its opening | `:39-41` | "现在请你作为这段对话的压缩器…"; output only the Markdown structure | |
| A2b | … the checkpoint's template | `:43-64` | 7 sections (`## 对话脉络` … `## 我这边没说出口的`), each with a bracketed hint or line formats | |
| A2c | … the rules about 「我这边没说出口的」 | `:67-72` | 6 rules: three kinds of line, the 〔编号〕 it cites, the 800-character cap, the count line, 「为什么」, merging | |
| A2d | … the marks it writes | `:73-75` | 「（我推的）」, 「（转述）」, 「字面」 and quotes, a number's source | |
| A2e | … what not to copy | `:76-77` | language; the program's data given again each turn (names the intake's words, old names beside them) | |
| A2f | … who said what | `:78-80` | keep the parties apart; cite the line's 〔编号〕 (the owner's web line: 叫醒你的那一行); people by their label | |
| A2g | … the form of the checkpoint | `:81-84`, `:92` | one item in one section; no judging; no mention of the compaction; no tool call; no second thoughts | |
| A2h | … merging with an earlier checkpoint | `:85-91` | the `<compacted-summary>` block, 〔摘要〕 not copied, numbers carried, the 40-item cap, 已了结, one item per line | |
| A2i | … the kept tail | `:269-274` `keptRule` | added when the request carries the kept tail: how many messages stay, 40 characters of the first quoted to locate it | |
| A3 | **Her tools**, attached to the request | `compaction.js:369` (`input.tools`) | the same tools as her turns, so the request matches her cache; the instruction says 「不调用工具」 (`:84`) | |
| A4 | **The thinking budget** | `compaction.js:350-362` (`summaryInstance`) | the level of her next request, its thinking included | |
| A5 | **A span too large for one request**, summarized in steps | `compaction.js:520` `inSteps` | the first part's summary goes in as `<compacted-summary>…</compacted-summary>`, marked a notice, before the rest | |

## B. What she reads back

| Row | Shape | Built at | Today | Becomes |
|---|---|---|---|---|
| B1 | **The checkpoint message** | DSH `frameSummary` (`lib/index.js:344`, used at `:597`); our head `marks.js:14` `CHECKPOINT_MARK`, added at `compaction.js:392` | user message: DSH's English preamble (`:280`), `<compacted-summary>`, 〔摘要〕 head line, the Markdown checkpoint, `</compacted-summary>`. Removing the preamble needs a hook in the owner's DSH fork (R1, Not done) | |
| B2 | **The restore notice** after a compaction | `index.js:953` `restored()` | the intake (D1): the lines that fell out as a lines message, then the notice (对话刚整理过) | built in D1 |
| B3 | **A carried session's first notice** (the old one no longer fit) | `src/asuna/context_budget.py:245` `carried_block`, `native_worker.py:320` | 上一段对话的整理 (`carried_from_program` in the intake's table); its no-checkpoint note names `delivered_history` (`context_budget.py:254-255`) | |
| B4 | **A condensed quiet group** (compacted without her mark) | `src/asuna/context.py:1523` `condense.condensed_block`; the engine's `floorTokens` (`compaction.js:500`) | 这个群的对话整理过 (`condensed_from_program` in the table) | |
| B5 | **The kept part** after a checkpoint | DSH; `compaction.js:413` `compactTurnEnd` | her last turn as it was | |
