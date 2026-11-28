# ADR-137 D1, step 2: every input shape and what it becomes

The map for the intake (README §3.2). Built 2026-11-28 from the code on `main` (`d0bde28af160`): every key the
program can write into a turn notice, read from where it is built (the inventory, with `file:line` for each key, is
`.runtime/private/adr137/intake-map/inventory.md`; nothing was run). The table has 97 rows: the 95 top-level keys
that can reach a notice; `held_back_from_program`, a top-level key built only for a recall, which never reaches one;
and `same_as_before`, which is not a block but sits inside folded lists. Read by her 2026-11-28 (0751); her changes
are in.

| Of the 95 keys | |
|---|---|
| built only at home | 27 |
| carry ids or machine tokens | 42 |
| carry words a person (not she) wrote | 16 |
| carry rules or instructions to her | 50 |
| carry raw English codes | 20 |
| explained only in the system prompt's guide (`block_guide.py`) | 37 |

## The general rules (apply to every row)

- **G1 Keys.** Every key, a block's and every key inside it, is a short phrase in her language that says what its value
  is, to her (你). One table maps each internal name to its wording, applied at one place: the last step before the text
  reaches her. The program keeps its internal names everywhere else. The render fails on a key the table does not have.
- **G2 Notes.** A block's fixed `note` (an explanation the same every time) moves to the description of the tool that
  acts on the block; where no tool acts on it, into 「程序的规矩」, sent once per conversation and skipped when unchanged.
  A note worded for this turn stays with its block as a fact.
- **G3 Ids.** Three kinds, each handled its own way:
  - an id no tool takes and she checks against nothing is dropped, unless a later notice points back at its item:
    an item folded into 「这个列表里另有 N 条同上」 keeps a short handle there, so she can match the N to the earlier
    list (step 3, 2026-11-28: with the number alone she read 「另有 3 条」 as 4 twice; today's form lists the ids and she
    counted right);
  - an identifier she checks against another record stays exactly as it is: commit hashes, package ids,
    `selections.*.candidate`, `loaded.commit` (her rule: she signs by commit and trusts an install only by
    `loaded.commit`);
  - an id a tool takes becomes a short handle in her words, the kind and a number (「计划 2」「任务 1」「问题 3」「提案 1」
    「记忆 4」「图 2」「文件 1」「开关 1」「想法 5」「留意 1」「心情 3」).

  **A handle is stable for good:** one number per object, assigned once from a counter per kind, stored with the
  object, the same in every conversation, never reused and never renumbered. Pictures, files and stickers are
  numbered by their content: the same bytes (sha256) stored twice, in two conversations or twice in one, are one
  handle, so 「图 2」 and 「图 7」 are always two different pictures (her reading: she cites by content today). She writes handles into her ledgers,
  group notes and notes, so a handle copied from one conversation into another, or read a month later, still names
  the same thing. Its lifecycle:
  - *create:* the counter assigns it when the object is created; objects that exist at the install get theirs once,
    in creation order, and by content for pictures, files and stickers, so old copies of the same bytes share one;
  - *use:* the render shows it, and the tools resolve it back;
  - *discard:* a deleted object's number is retired, never handed out again;
  - *survive:* it is stored in Mongo with the object, so a restart or a compaction changes nothing.

  A thing of another conversation she can reach (a picture by `ref` within 7 days, a file another group stored) is
  shown by its handle like any other. A line of another conversation is named by where it is and its number there,
  never left without one. A place is named by its name (as `note.to` already takes 「家里」), never by its `g…` id.
  Document sections keep one name, 「节」 (today `section` in ledgers and `sid` in group notes, for the same thing).
  Lines keep 〔n〕; 「这条」 is the line that called her.
  **Build order:** every tool that takes an id accepts the new handle first, and **keeps accepting today's ids for
  good**: her ledgers, group notes and notes already hold many (`blob-…`, `in-ep-…`, event ids, `doc:…`), and she
  looks things up by them (her reading, 2026-11-28). Only the notices change: from the install they show handles; a
  notice stops showing today's ids (`ref_index`, `event_id`) once the tools accept the handles.
- **G4 People's words.** A line of this conversation arrives as a line, with its 〔n〕 at the end of its head (the
  conversation's own number, which only grows), and is pointed at by that number. Words from elsewhere
  (another conversation, a memory, a peer line, a task's result) are a row with its speaker, where and when beside it.
  Every person named is a label; facts about a person sit in that person's entry under 「说到的人」.
- **G5 Codes.** An English code or enum becomes words (`RECEIVED`, `inbound`, `own_item`, task states, `mentioned_account`,
  `public`, `owner_private`), from the program's existing wording where there is one (`attend.GATED` for wake reasons).
  Tool names and the values a tool takes stay as the tool names them.
- **G6 Times.** Every time is on her clock face, as words or as `11/28 12:21` (today the settlement's `ts` is raw UTC).
- **G7 Empty.** An empty value says so in words (「还没写过」「没有」「平台没说」).
- **G8 Rules and facts.** Rules addressed to her are in 「程序的规矩」; facts are everywhere else. Two exceptions, each
  said where it applies, every time:
  - the request to think first stays the last sentence of the turn's first message, where it is today
    (`coordinator.py:60`);
  - when someone called her, the fact carries her freedom with it, in the words it has today (`role_tools.CALLED_NOTE`:
    「有人叫了你。回不回、什么时候回、回多少，由你定；先放着也可以，只是对方不会知道。」).
    It is never skipped as unchanged, because a rule skipped as unchanged cannot answer what is handed to her in that
    turn (her reading: an @ is not an IOU). Today it is sent once per conversation.

What each row says: **R** renamed (G1-G7 inside), **P** merged into the person's entry, **L** delivered as lines,
**T** moved to a tool's description, **S** split into the keys named, **X** dropped.

## 1. The head and what woke her

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `scene` | every turn | R | 在哪, with 这里算不算家里 (「算」/「不算」) beside it | already words; home said in every turn, not by absence (G7) |
| `speaker` | a person opened the turn | P | 那一行是谁说的 (the label); the person in 说到的人 | |
| `woken_by_program` | the program opened the turn | R | 是什么叫醒了你 | already words (a versioned table) |
| `session_class` | home | R | 这里算不算家里 (with 在哪) | today written only at home, so outside she infers it from absence; her rules (who opens first, the broken-line ladder, one message on a shared line) all turn on it |
| `event` | every turn | S | 叫醒你的那一行 (`line`); 叫醒你的事 (`text`, a program-opened turn, with who wrote it from 是什么叫醒了你); 交回来的结果 (`trusted_context_events`, each a row with who wrote it) | `event_id` X: `feel` cites 「这条」 |
| `ref_index` | every turn | X | | what it let her cite becomes 「这条」; dropped only after `feel` accepts 「这条」 and 〔n〕 (G3, build order) |
| `attend_from_program` | a group turn after the gate chose to join | R | 你刚才为什么决定接话 | her own words |
| `called_from_program` | someone called her | R | 有人叫了你 (`CALLED_NOTE`'s words, whole) | every called turn, never skipped as unchanged (G8) |
| `speak_from_program` | platform conversations | S | 程序的规矩 (`sent` 说话的长度, `new_lines` 中途来的话, `one_self` 你是一个人); 叫醒你那一行之后又有人说了 (`quote`'s numbers, a fact); 能用的功能变了 (`leg`, a fact) | |
| `group_continuity_from_program` | a group line, visit or note | S | 为什么叫醒你 (`wake_reason`, `attend.GATED`'s words); 那一行回复的是 (a line number, or 「没有回复哪一行」); 那一行 @ 了谁; 那一行是不是在回你 (`answers_her`); 和那一行有关的几行 (numbers; the rows L); 群里在跟的队形 (`chain`) | `topic_id`, `topic_via` X |

## 2. The delivery's own keys (written by the Host)

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `unchanged_from_program` | a block unchanged since its last copy | R | 这几块整块没变 | lists blocks by their new names; her name |
| `repeated_from_program` | rows still visible were left out | R | 这些行前面给过 | units in words (「44 行」); her name |
| `restored_from_program` | after a compaction | R | 对话刚整理过 | the fact; the blocks follow in full |
| `trimmed_from_program` | a notice over 48,000 characters | R | 太长、这次省掉的 | counts in words; its note G2 |
| `same_as_before` | inside a folded list | R | 这个列表里另有 N 条同上 | with the handles (G3); her name |
| `carried_from_program` | the first notice of a carried session | R | 上一段对话的整理 | the old checkpoint, said to be the compactor's |

## 3. People

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `sender_identity` | a verified platform profile | P | 说到的人 → 自己起的名字 (群名片, 昵称, 以前用过的); 按账号认定 (编号, 是不是主人, 在这个群的身份); 程序注意到的 (look-alikes, a name with the owner's word) | the case that started this map |
| `people_from_program` | group turns | P | 说到的人 → 你写过的对这个人的理解, 态度, 你对这个人的感觉 | `who` is the entry's 标签 |
| `relationship` | private turns | P | 说到的人 (the one person) | her writing kept as hers |
| `relationship_shared_from_program` | the same person configured across conversations | P | 说到的人 → 在别处也是这个人 | |
| `watched_from_program` | a watched person spoke | P | 说到的人 → 你在留意这个人 (how, why) | |
| `members_from_program` | groups with a member list | R | 这个群的人 | each entry in the person shape: 标签, 在这个群的身份, 最近说话 |
| `your_place_from_program` | group turns | R | 你在这个群的身份 | the admin rights in words |

## 4. What was said

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `delivered_history` | every turn, newest 12 | L | | lines before the notice; `direction`, `delivery_state` X (her own lines are hers by label) |
| `undelivered_outbound_not_public` | her lines not yet sent here | R | 你说了、还没发出去的 | `_id` X (no tool takes it) |
| `unsent_from_program` | body text that never left | R | 你上次写了没发出去的 | her words |
| `notices_from_program` | held platform notices | R | 平台的通知 | rows: about whom, when, what |
| `passed_from_program` | lines she let pass | R | 你看过、没接的 | |
| `media_from_program` | the calling line has pictures, files, stickers | R | 那一行带的东西 | `ref` → 「图 n」; `source_message_id` → the line number |
| `pictures_from_program` | the first delivery of a group turn with pictures | R | 这次随话来的图 | handles; its note G2; her name (others posted these; what she can send is 你能发的图) |
| `pace_from_program` | group turns | R | 这里说话的节奏 | |
| `recent_phrasing_from_program` | she repeats herself here | R | 你最近常说的说法 | |
| `condensed_from_program` | the first turn after a group was condensed | R | 这个群的对话整理过 | |
| `muted_here_from_program` | she is muted here | R | 你在这里被禁言了 | |

## 5. Her own

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `self_state_from_program` | every turn | R | 你写下的自己 | her writing; `revision_id` X |
| `things_from_program` | every turn | R | 你放东西的地方 | the English in brackets X |
| `recent_thoughts_from_program` | when she has thoughts here | R | 你最近的心里话 | `mono-…` ids X |
| `ledgers_from_program` | readable ledgers | R | 你的活账 | `revision` X; `section` → 节 |
| `doc_refs_from_program` | ledgers or persona sections | R | 你可以引用的文档段落 | kept: short, and `feel` takes them |
| `group_notes_from_program` | group turns | R | 你给这个群记的 | `sid` → 节 |
| `affect_from_program` | the affect ledger on | R | 你的心情 | `event_id` → 「心情 n」 |
| `how_to_record_from_program` | the affect ledger on | T | `feel` | the tool exists only when this block does |
| `affect_proposals_from_program` | pending proposals | R | 等你定的心情提案 | `proposal_id` → 「提案 n」 |
| `memories` | every turn | R | 你记得的、和这次有关的 | rows with speaker, when, where (G4); `_id` → 「记忆 n」; sources → 出自那一行 or where and when |
| `coverage_from_program` | retrieval found too little | R | 想起来的够不够 | already words |
| `held_back_from_program` | never in a notice (a recall result only) | X | | the recall result keeps its own wording |
| `stickers_from_program` | where stickers go out | R | 你的表情包 | |
| `sticker_candidates_from_program` | where stickers go out | R | 可以收的表情包 | `candidate` → handle |
| `faces_from_program` | platforms with faces | R | 这个群最近有人用过的表情 | |
| `image_artifacts_from_program` | pictures may go out | R | 你能发的图 | `artifact_id` → 「图 n」; `sha256` X. **Her skills cite this key (6 files)** |
| `file_artifacts_from_program` | files may go out | R | 你能发的文件 | 「文件 n」 |
| `your_pictures_from_program` | home | R | 你画过的图 | 「图 n」 |
| `credentials_from_program` | home | R | 你能用的凭据 | the names she drops by stay |
| `ideas_from_program` | self-development turns | R | 你记下的想法 | 「想法 n」 |
| `cared_from_program` | with the tools week | R | 你在意的 | |

## 6. Time, plans, tasks, notes

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `clock_from_program` | every turn | R | 现在 | |
| `rhythm_from_program` | home; outside if public | R | 现在 (merged: 是不是你睡觉的时候, 主人上次说话) | `local_time` equal to the clock X |
| `plans_from_program` | plans here | R | 你的计划 | 「计划 n」 |
| `scheduled_plan_from_program` | a plan came due | R | 到点的计划 | 「计划 n」; `last_occurrence_id` X; outcome in words |
| `plan_fault_from_program` | a missed plan | R | 没跑成的计划 | |
| `task_state_from_program` | tasks here | R | 你在动手的事 | 「任务 n」; states in words |
| `ongoing_development_task_id_from_program` | self-development events with a task | R | 正在做的那件事 | 「任务 n」 |
| `fault_from_program` | a turn here failed | R | 你上次在这里没做成的 | |
| `watching_from_program` | she watches someone | R | 你在留意的人 | 「留意 n」; `who` a label |
| `waiting_from_program` | she waits for an answer | R | 你还在等的回话 | places by name |
| `questions_from_program` | questions she asked | R | 你问过的问题 | `q-…` → 「问题 n」 (`note.question` takes it) |
| `note_from_program` | a turn a note opened | R | 这张便条 | her own writing from elsewhere; `asked_by` a label |
| `notes_from_program` | notes to here | R | 送到这里的便条 | |
| `notes_sent_from_program` | notes from here | R | 你从这里写出去的便条 | |
| `note_places_from_program` | a note can go | R | 便条能送到的地方 | place ids X; its note G2 (`note`) |
| `errand_places_from_program` | home | R | 能托人跑腿的地方 | places by name |
| `errands_from_program` | home | R | 你托的事 | |
| `errand_from_program` | after an errand reached a platform conversation | R | 托你的事 | |
| `understanding_update_from_program` | private turns | T | `understand_person` | the tool is offered only then |
| `action_capabilities_from_program` | home | R | 你能动手做的 | the `${ASUNA_…}` placeholders stay (the root table) |
| `linked_scenes_from_program` | configured | R | 你在别处也能看的对话 | |

## 7. Home only (places, nights, reviews, the Host)

Every key in this section appears only in home turns, each under its own condition (the inventory gives each one).

| Today | Becomes | Her key | Notes |
|---|---|---|---|
| `places_from_program` | R | 你待的地方 | places by name; the tools that take a place (`visit`, `group_focus`, `set_policy`) accept the name |
| `last_visits_from_program` | R | 你最近去过的地方 | |
| `lines_from_program` | R | 你的线 | the peer label as the place |
| `peer_asides_from_program` | R | 线上的旁白 | rows with speaker (G4) |
| `elsewhere_from_program` | R | 别处的情况 | |
| `visit_from_program` | R | 这次去串门 | files and pictures by handle |
| `night_from_program` | R | 夜里你做过的 | |
| `night_stage_from_program` | R | 夜里的安排 | |
| `recent_experience_from_program` | R | 你最近经历的 | rows with speaker, where, when; ids and English task states X |
| `settlement_from_program` | R | 夜里的结账 | 「心情 n」「记忆 n」; `ts` on her clock (G6) |
| `stickers_review_from_program` | R | 表情包的整理 | |
| `tools_week_from_program` | R | 你这周用工具的情况 | tool names stay |
| `self_review_from_program` | R | 你这周的回顾 | states in words |
| `map_from_program` | R | 你的地图 | sections by 节 |
| `memory_week_from_program` | R | 这周的记忆 | |
| `dice_review_from_program` | R | 掷骰子的回顾 | the policy names she sets stay as `set_policy` names them |
| `switches_from_program` | R | 开着的开关 | 「开关 n」 |
| `host_from_program` | R | 程序停过的时候 | |
| `restart_from_program` | R | 重启 | commit hashes, package ids, `selections.*.candidate` and `loaded.commit` exactly as stored (G3); the rest in words. **Her skills cite this key (3 files)** |
| `retrieval_diagnostic_from_host` | R | 找记忆时出了错 | the traceback X: what failed, in words |
| `prior_input_failure_from_host` | R | 上次没处理成 | in words |

## 8. Outside the notices

- **Tool results that hand her an id to copy** (the inventory's §7): the same handles (G3), the same names, from the
  same per-conversation table, so what a notice shows and what a tool returns agree.
- **Model-facing text that names a key by its code name** (about 45 places: the guide, tool descriptions, refusals such
  as `affect.py:583`, `compaction.js:77`): each names the key by its new wording, from the same table; the guide goes
  (README §3.2, rule 1), the memory-source rules stay.
- **Refusals.** A refusal that names a key gives its new name, with today's code name in brackets during the
  changeover. The one her self-check pins already reads in words at `d0bde28af160`: on `speak`'s picture path she
  sees 「第 N 条 picture 不在你能发的图里」 (raised at `role_tools.py:2625`, `ATTACH_ARTIFACT_NOT_IN_CONTEXT`, passed on
  as raised at `:2401-2403`), the intake's name for the block, so it does not change. It took its words on 11-24 in
  `4132d1519` (ADR-135 landing 8b, D6: source strings name no block by its key; 51 files). The older form,
  「不在 image_artifacts_from_program 里」, is now only in ADR-064's page (`README.md:691`, history) and in her skills. The
  table entry `WORDS['ATTACH_ARTIFACT_NOT_IN_CONTEXT']` (`role_tools.py:1365`, 「只能用你能发的图里列出的 artifact_id。」)
  is read only by `words()` for an exception other than `Refused` that carries this code, and none raises one: she
  never sees it today.
- **A code name stays where it names code.** The program keeps its internal names, so a line that names the code (a
  source file or a symbol, such as `restarts.py`'s `restart_from_program` in `asuna-running-version/SKILL.md:19`) keeps
  the code name; only what her notices show is renamed.
- **Her skills**: three skills, nine files, 24 lines (her count): `image_artifacts_from_program` in 6 files
  (`asuna-image-generation-and-display`, `asuna-turret-frame`) and `restart_from_program` in 3 (`asuna-running-version`).
  Her CHANGELOG lines keep the old name as the record of their version (her choice). A wider search also matched
  `asuna-daily-review/check_skill.py`, on `fetch_groups_from_program`: no such name exists in the core's or the
  channels' code at `d0bde28af160`, so it is outside the intake and nothing here changes it. Hers to change; she
  gets this map before the build, and the build's commit and changed lines when it lands, so she changes her
  self-checks with the names and publishes when they pass.
- **The changeover's names.** Until the changeover closes (no surface carries an old-form notice, a count), a
  conversation can hold notices of both forms. So model-facing text that names a key gives both names, the new one
  first and today's code name after it in brackets, and her skills can do the same; when the count reaches zero, a
  small second landing drops the old names and she is told the day. The mixed conversation of step 3 is the check: does
  she read an old-form key as what its new name says.

## 9. Found on the way (fixed by the intake, or a small fix of their own)

- The guide's waiting note says `wait=yes`; `speak.wait` takes only `no` or `question`. Goes with the guide.
- `memory_source_rules` and a top-level `proactive_from_program` are listed for ordering and never written; the affect
  guide note exists only in a non-default mode. Go with the guide.
- Raw values that reach her today: the settlement's `ts` in UTC, a `scene_id` on linked-scene pictures, English task
  states and `scene_id` in recent experience, `kind: own_item` on memory items, a retrieval traceback, restart's
  `loaded` as stored, `direction` and `delivery_state` on history rows. Each is a row above (G3, G5, G6).
- `feel.ref` accepts only `event_id`, `ref_index`, document references, memory ids and task ids (`context.py:151`),
  while history and thread rows show an `_id` beside each line that it refuses. Under G3 she cites lines by 〔n〕 and
  「这条」, and `feel` accepts them.
- Unknown: the shape of restart's `loaded` (written outside `src/asuna`); whether a peer line can count as outside home
  (the guide treats `lines_from_program` as home only). Read at the build.
