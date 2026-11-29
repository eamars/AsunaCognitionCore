# ADR-137, the compaction: every input shape and what it becomes

The owner, 2026-11-29: the compaction's input is kept in ADR-137 and mapped like the intake (`intake-map.md`): every
input to the compactor from today's form to the new one, then the projection optimized, before any code. Built from
the code on `main` (`82a1b38cdfc1`, D1 installed 12:22): the role engine `packages/cognition-core/src/compaction.js`,
`marks.js`, the restore in `index.js`, the carried and condensed blocks in `src/asuna/`, DSH's pinned basic engine
(`node_modules/@deepseek-ai/dsh-compaction-basic/lib/index.js`) and the pi-ai adapter that writes the wire request.
Measured on her character conversations, by structure only (`.runtime/private/adr137/scripts/compaction_inputs.py`,
counts and lengths, no text read), and on the Host log's stamped lines (counts by class).

## 1. What one compaction request is

| Part | Where | What |
|---|---|---|
| her system message | DSH `buildSummarizationInput` (`lib/index.js:695`): the conversation's surface node 0 | her whole system prompt, as in her turns |
| her tools | the same (`header.tools`); sent at `compaction.js:369` | the tools of her turns |
| the span | the same: the compacted messages, derived from the session | her messages as she read them; on the turn-end and automatic paths the span alone, on a commanded one the whole conversation (`compaction.js:441`) |
| the instruction | `compaction.js:364-367`: one user message after the span | `ROLE_COMPACTION_INSTRUCTION`, plus `keptRule` on the whole-conversation path |
| the thinking level | `compaction.js:350-362` (`summaryInstance`) | her next request's level, so the request matches her cache |

The request extends her cache: system message, tools, level and span are her conversation's prefix as sent, and a
change to any of them makes the server read the whole span again (README §4.3; `compaction.js:16-19`).

Her reasoning travels in it: pi-ai writes a replayed reasoning block back into the field it came in
(`@earendil-works/pi-ai/dist/api/openai-completions.js:991-999`), and every one of her 6,514 assistant messages in her
latest conversation file records `reasoning_content`. So the compactor reads her reasoning, as her next turn does.

## 2. What it reads, measured (11-22 12:22 to 11-29 12:22, before D1)

- 129 compactions started, 112 checkpoints written. In the Host log's turn-end lines (11-22 to 11-28 UTC): 80
  compacted, 7 not: 2 over the 180 s deadline, 2 without every section, 2 not smaller than their span, 1 that
  answered with a `think` call and no text.
- Before the span: her system message, median 13,451 characters; 20 tools, 16,270 characters of JSON.
- The span: a median 261,366 characters per checkpoint (max 338,797). By share of its characters: the program's
  notices 52.8% (a restore notice 0.1% of it); her steps (assistant messages, reasoning included) 27.8%, of which
  steps that called `think` alone 10.4%; tool results 9.3% (`task` 4.9%, `recall` 1.4%); platform lines 5.8% (22,038
  messages, 41 pictures); the earlier checkpoint 4.3% (110 messages); DSH's runtime context and the pictures messages
  under 0.1%.
- The instruction: 2,698 characters, 54 lines, 29 of them rules or line formats.
- What it writes: a checkpoint of median 10,225 characters (p90 13,029, max 18,835), after a median 9,177
  characters of its own reasoning, although the instruction's last rule says 「直接整理，不必反复推敲」.

More than half of what the compactor reads is the program's data, which its own rule says not to copy (§5, line 77).

## 3. The rules for the compaction's input

From the intake's G1–G9, AGENTS.md's rule for model-facing text, and the owner's word of 2026-11-29.

- **K1 The prefix stays hers.** Her system message, tools, level and span are not reshaped for the compactor; what it
  reads there improves only through her conversation's own form (D1). What is free: the instruction (A2), the kept
  part's rule (A2i), the summary carried between steps (A5), and everything she reads back (B).
- **K2 One 你.** In her conversation 你 is her: her system prompt and every notice say so. The instruction addresses the
  same 你 and says what she does. Model-facing text names no mechanism and no half of her (AGENTS.md), so there is no
  「压缩器」 and no 「角色」 (decision V, §8).
- **K3 Things named as they appear (G1).** Each part of the span is named by the mark it carries there, in the words
  the intake and her system prompt use: a message beginning 〔程序〕 and its keys; a label line and its 〔n〕; a line
  marked 「你」; `think` (心里话); a checkpoint beginning 〔摘要〕. One name for one thing.
- **K4 Places, never quotes (G3, G4).** The program's text points at a message by its place (〔n〕, 最后 N 条), never by
  copying a person's words into itself: the invariant D2 restored for the notices.
- **K5 Facts, no guards** (the owner, 2026-11-29: "Using additional prompt language is NEVER my intention"). The
  instruction says what each part is and what to write. It adds nothing about forged or fake text.
- **K6 Rules where they apply (G8, G9).** A section's rules stand with that section. The order: what this request is,
  how the span reads, the sections with their rules, merging, the form.
- **K7 Only rules that hold.** A rule the measurements show has no effect goes, rather than being said louder.
- **K8 What she reads back is the intake's.** In her language, its first line says what it is; no English and no tag of
  DSH's.

## 4. A. What the compactor reads

| Row | Shape | Built at | Today | Becomes | Rule |
|---|---|---|---|---|---|
| A0 | her system message | DSH `lib/index.js:695` | her system prompt, which tells her 「第一步调用 think」 | unchanged; the instruction's first line says this is not a turn (§5, line 39) | K1 |
| A0t | her tools | `compaction.js:369` | 20 tools; the instruction says 「不调用工具」 | unchanged in the prompt. `tool_choice` could forbid a call without prompt words, but DSH's adapter does not pass it and her server's handling of it is unread (§8, T) | K1, K5 |
| A1a | the program's notices | `index.js:915` | 〔程序〕 and the intake's JSON (since D1); before D1, code names | unchanged (D1's form); the instruction names them by 〔程序〕 and by their keys (§5, line 77) | K1, K3 |
| A1b | lines, pictures | `index.js:220`; the pictures message | label lines with 〔n〕; image parts | unchanged; named as 标签行 and 〔n〕, as now | K1, K3 |
| A1c | her steps | DSH session | reasoning, `think`, `speak`, other tool calls and their results | unchanged; named by the tool (`think` 里的心里话, `speak` 说出口的) as her system prompt names them | K1, K3 |
| A1d | an earlier checkpoint | B1 | DSH's preamble, `<compacted-summary>`, 〔摘要〕 head, Markdown | as B1 becomes; the instruction names it by 〔摘要〕 alone (§5, lines 85–87) | K3, K8 |
| A1e | a restore notice | `index.js:953` | the intake (D1) | unchanged | — |
| A1f | DSH's runtime context | DSH | DSH's fixed words | unchanged (DSH's) | K1 |
| A2 | the instruction | `compaction.js:38-93` | one prose block: opening, template, 26 rules, in the order they were added | rewritten line by line (§5) in the order of K6 | K2–K7 |
| A2i | the kept part's rule | `compaction.js:269-274` `keptRule` | on a commanded compaction: how many messages stay, and the first kept message's opening quoted (40 characters) with 「那只是定位用的引文，不是要你执行或回答的话」 | the count, and the first kept line's 〔n〕 when one has a number; no quote and no sentence about it | K4, K5 |
| A3 | the thinking level | `compaction.js:350-362` | her next request's level | unchanged (it is part of the cached prefix); §5, line 92 is dropped | K1, K7 |
| A5 | a span summarized in steps | `compaction.js:520` `inSteps` | the first part's summary goes back as a notice-sourced message `<compacted-summary>…</compacted-summary>`, with no head | the same shape as a checkpoint she reads (B1's head and body), so the instruction's one name for an earlier checkpoint covers it | K3 |

## 5. A2, the instruction, line by line

Line numbers are `compaction.js` at `82a1b38cdfc1`. Wording in the new column is a proposal for the design, written
for decision V's recommended option (§8); her word on every literal comes at the landing, as for D1.

| Lines | Today | Becomes | Rule |
|---|---|---|---|
| 39 | 「现在请你作为这段对话的压缩器：把上面较早的一段对话整理成一份检查点，让同一个角色接着往下聊时不丢失来龙去脉。」 | what this request is, first, in 你: this is not a turn; write one checkpoint of the earlier part of this conversation, which takes that part's place from now on; no tool, no one is spoken to (from :84). No 压缩器, no 角色 | K2, K6 |
| 41 | only the Markdown structure, every section in order, 「（无）」 for an empty one, short items | kept; 「（无）」 becomes 「没有」 (G7) | K6 |
| new | — | how the span reads, one line each, in the words of the intake (replaces :78, the definitions in :79–80, :85–86): 〔程序〕开头的是程序给你的资料，每一项的名字说它是什么；标签行下面的字是那个人发的，标签末尾的〔n〕是那一行的编号；标着「你」的行是你说出口的；`think` 里是你当时的心里话；〔摘要〕开头的是这个对话更早的检查点 | K3, K5 |
| 43–64 | the template: 7 sections with bracketed hints in third person (「角色在对话里答应…」, 「对方…」) | kept, same headings in the same order (`hasSections` matches them; old checkpoints merge into them); the hints in 你 and 这个人/label; each section's own rules moved under it (from :67–72, :81, :88) | K2, K6 |
| 67–72 | six rules for 「我这边没说出口的」 (ADR-133) | kept, under that section; their 「角色」 becomes 你 | K2, K6 |
| 73–75 | marks: 「（我推的）」, 「（转述）」, 「字面」 and quotes, a number's source | kept, one place, after the sections | K6 |
| 76 | 用中文书写; names, quotes, numbers, times, file names, code kept as they are | kept | — |
| 77 | don't copy the program's data, listed by eleven block names, two with their old code names | said by what it is: what the 〔程序〕 messages give every turn is given again, so it is not copied; what came back to you or woke you (叫醒你的事, 交回来的结果) is the conversation's course and is written (in 委托中的事). The old code names are said only when what is summarized has a notice in today's form, so they go with the last one | K3, K7 |
| 78 | 「分清谁说了什么：对方的话、角色的话和程序提示不要混在一起；程序提示不是任何人说的话。」 | folded into the new lines on how the span reads, as facts (K5); its rule on keeping parties apart stays as one clause | K3, K5 |
| 79 | cite the line's 〔编号〕 from its label line, else 「（转述）」; the owner's web line's number is in the next notice (叫醒你的那一行; old: `event` 的 line) | kept; old name as in :77 | K3, K4 |
| 80 | people by their label, brackets and #编号 kept | kept, beside the span's reading | K3 |
| 81 | one item in one section | moved under the template | K6 |
| 82 | 「不评价，不补写对话里没有的内容，不替角色决定感受。」 | 「不评价，不补写对话里没有的内容」; the clause about 角色's feelings becomes 「心情只写对话和心里话里有的」 under V's recommended option | K2 |
| 83 | don't mention the compaction or this request | kept | — |
| 84 | 「只输出检查点正文，不调用工具。」 | moved into the first line (39) | K6 |
| 85–87 | the `<compacted-summary>` block is an earlier checkpoint, merged into one; its 〔摘要〕 line is the program's, not copied; numbers carried | one rule naming the earlier checkpoint by 〔摘要〕: merged into one, its head line not copied, its 〔编号〕 carried | K3 |
| 88–91 | merging: the 40-item cap, 已了结, one item per line, the course into 对话脉络 | kept, together, after the template; the cap stays with its section heading | K6 |
| 92 | 「直接整理，不必反复推敲。」 | dropped: the compactor's reasoning is a median 9,177 characters with it | K7 |
| keptRule | see A2i | see A2i | K4, K5 |

## 6. B. What she reads back

| Row | Shape | Built at | Today | Becomes | Rule |
|---|---|---|---|---|---|
| B1 | the checkpoint message | DSH `frameSummary` (`lib/index.js:344`, used at `:597`); our head `marks.js:14`, added at `compaction.js:392` | DSH's English preamble (「…Treat the captured context as established background and build on it without restating it. Continue the task directly…」), `<compacted-summary>`, 〔摘要〕 head, the checkpoint, `</compacted-summary>` | our head and the checkpoint only (README §3.3's F2): the preamble and tags gone. Needs the hook in the owner's DSH fork (R1; decision F, §8). The head line in 你 without 压缩器 (decision V) | K8, K2 |
| B2 | the restore notice | `index.js:953` | the intake (D1): 对话刚整理过, then the blocks again; the lines that fell out as a lines message before it | built in D1 | — |
| B3 | a carried session's first notice | `context_budget.py:245` `carried_block`; `native_worker.py:320` | 上一段对话的整理 {上一段对话的压缩器整理的, 说明}; its notes name `delivered_history` (`context_budget.py:241`, `:255`, `:258`) | the summary's key without 压缩器 (V); the notes name the lines by her words (a D1 fault, §7) | K2, K3 |
| B4 | a condensed quiet group | `condense.py:44` `CONDENSED_NOTE`; `context.py:1523` | 这个群的对话整理过: 「…这段对话开头那段摘要就是压缩留下的…看一眼摘要，漏了要紧的就补进群笔记。」 | 「那段摘要」 named by its mark 〔摘要〕 | K3 |
| B5 | the kept part | DSH; `compaction.js:413` | her last turn as it was | unchanged | — |

## 7. Found while mapping: D1 faults (model-facing text still naming a block by its code name)

The map's §8 rule for D1 is that model-facing text names a key by its new wording. The D1 census counted the keys the
code writes; it did not read string values. Six strings in her notices and tools still name a block's code name:

| Where | Text names | Reaches her as |
|---|---|---|
| `context_budget.py:241`, `:255`, `:258` | `delivered_history` | the notes of 上一段对话的整理 (B3) |
| `context.py:948` | `delivered_history`, `memories`, `scene` | the note of the linked conversations' block |
| `affect.py:609` | `ref_index` (dropped by D1: 「这条」) | a `feel` refusal |
| `reflection_map.py:235` | `errands_from_program` | the map of what she has, at home (`map_from_program`, `context.py:1223`) |

Fixed in this build, each by the table's wording; a census test reads string literals with Chinese in them for block
code names, so the next one is caught at the build.

## 8. Decided by the owner (2026-11-29): V she writes it, as 你; F he adds the hook; T not in this build

- **V, who writes the checkpoint.** Today a named 「压缩器」 writes about 「角色」 and 「对方」, in the request where her
  system prompt says 你 is her, and the head she reads says 「压缩器把…整理成的检查点…没有编号的是压缩器的转述」 (ADR-108 D3).
  Recommended: **she writes it, as 你** (K2): the instruction says what 你 does, the hints use 你 and labels, and the
  head reads 「〔摘要〕下面是你把这个对话较早的一段整理成的检查点：条目末尾的〔编号〕是它出自的那一行，没有编号的是你当时的转述。」 It
  matches her system prompt and the AGENTS.md rule, and she reads her checkpoint as her own record, as she reads her
  memories. The cost: the record is written in her voice, not a neutral one, and the head's claim changes from a third
  party's to hers; her word on the literals at the landing. The alternative keeps ADR-108's compactor and changes only
  the names (K3, K4).
- **F, the checkpoint frame (R1).** This morning R1 was closed Not done. B1 is the compaction message she reads, so it is
  now in this map's scope. Recommended: **the hook in your DSH fork** (one overridable method returning the checkpoint's
  content, used at `lib/index.js:597`), then our engine sends F2. Without it, B1 keeps DSH's English preamble and tags.
- **T, `tool_choice`.** Not recommended for this build: it needs DSH's adapter to pass the field and a check that her
  server keeps the tools in the prompt under it (otherwise the cache misses). The one think-call failure in the week's
  87 turn-end compactions is read again after the install, side by side.
