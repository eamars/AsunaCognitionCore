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
  is, to her (你). One table, a data file the plugin ships, maps each internal name to its wording. The plugin applies
  it when it writes the notice (`index.js` `message()`, after composition; README §3.2 step 4), so the program keeps
  its internal names everywhere else. A path keyed by data is marked in the table and its keys pass as they are:
  store labels in `things_from_program.places`, kind words in `note_places_from_program.arrives`, tool names in
  `tools_week_from_program.calls.by_tool`, package names in `restart_from_program.loaded.selections`, block paths in
  `trimmed_from_program.left_out`. The table has a version: each notice records it in `source.carried`, and it is
  part of each block's digest, so a change of wording sends the block again. A key the table lacks at run time is
  shown under its code name and recorded once as a fault, and her turn goes on; the census at the build (every key
  the code writes, checked against the table) keeps that from happening.
- **G2 Notes.** A block's fixed `note` (an explanation the same every time) moves to the description of the tool that
  acts on the block; where no tool acts on it, into 「程序的规矩」 (G8). A note worded for this turn stays with its block
  as a fact. A note in a tool's description must be the same for the whole conversation, because the tools sit in
  the cached prefix: a value per person or per turn (`understanding_update_from_program`'s `target`) stays in the
  notice as a fact.
- **G3 Ids.** Nothing is numbered anew. The review before the build (README §9.7, S1) replaced the counters this rule
  first had. Three cases:
  - **a thing with a place is named by it:** a line by 〔n〕, its conversation's own number, which only grows (in
    another conversation, with where it is: 「造的群1〔812〕」); 「这条」 for the line that called her; a picture, file or
    sticker that came with a line, by that line and its place on it (「〔812〕的第 2 张图」); a memory that is a person's
    line, by that line (a chunk is cut from one row, `memory.py:231`; a line longer than one chunk adds which part);
    a document section by 「节」 (today `section` in ledgers and `sid` in group notes, for the same thing);
  - **an id a tool takes or she cites in her own records stays as stored:** task, plan, idea, question, switch and
    watch ids, an affect `event_id` and a `proposal_id` (`feel` takes both), `artifact_id`, a picture's `ref`, a
    sticker's `candidate`, `doc:…`, `blob-…`. So does an identifier she checks against another record: commit hashes,
    package ids, `selections.*.candidate`, `loaded.commit`, and a picture's `sha256` and byte count (her rules: she
    signs by commit, trusts an install only by `loaded.commit`, and names a picture by its sha256 prefix and size);
    and so does the id of an item with no place that a later notice points back at: a folded list names its items by
    their ids (her unsent lines' `_id`, her thoughts' `mono-…`), so the full item shows the same id;
  - **every other id is dropped** (`ref_index`, a line's `event_id`, the `_id` of a row that has its 〔n〕,
    `revision_id`, place ids), once the tools that took it accept the place instead.

  Places and stored ids are both stable for good: a line's number is never reused or changed, and a stored id is the
  object's own. So nothing is assigned, backfilled or renumbered, and the store makes no new promise. She writes them
  into her ledgers, group notes and notes, and they name the same thing a month later in another conversation (her
  reading, 0751). An item folded into 「这个列表里另有 N 条同上」 is listed there by its place or id, as today's form
  lists the ids (step 3, 2026-11-28: with the number alone she read 「另有 3 条」 as 4 twice). A place is named by its
  name (as `note.to` already takes 「家里」), never by its `g…` id. A thing of another conversation she can reach is
  named by where it is and its place there, never left without one.
  **Build order:** the tools that take a line or a memory accept its place first, mapped back by the program (a line's
  number to its row, a row to its chunk), and **keep accepting today's ids for good**: her ledgers, group notes and
  notes already hold many (`blob-…`, `in-ep-…`, event ids, `doc:…`), and she looks things up by them (her reading,
  2026-11-28). A notice stops showing an id only once the tools accept the place.
- **G4 People's words.** A line of this conversation arrives as a line, with its 〔n〕 at the end of its head (the
  conversation's own number, which only grows), and is pointed at by that number. Words from elsewhere
  (another conversation, a memory, a peer line, a task's result) are a row with its speaker, where and when beside it.
  Every person named is a label; facts about a person sit in that person's entry under 「说到的人」.
- **G5 Codes.** An English code or enum becomes words (`RECEIVED`, `inbound`, `own_item`, task states, `mentioned_account`,
  `public`, `owner_private`), from the program's existing wording where there is one (`attend.GATED` for wake reasons).
  Tool names and the values a tool takes stay as the tool names them.
- **G6 Times.** Every time is on her clock face, as words or as `11/28 12:21` (today the settlement's `ts` is raw UTC).
- **G7 Empty.** An empty value says so in words (「还没写过」「没有」「平台没说」).
- **G8 Rules and facts.** Rules addressed to her are in 「程序的规矩」, a list of rules, each named by the block it
  belongs to, so an unchanged rule folds item by item (today's folding works on lists only, `context-delivery.js:130-138`);
  facts are everywhere else. Two exceptions, each said where it applies, every time:
  - the request to think first stays the last sentence of the turn's first message, where it is today
    (`coordinator.py:60`);
  - **a wake fact that hands her a choice carries her freedom with it**, in the words it has today, and is never
    skipped as unchanged, because a rule skipped as unchanged cannot answer what is handed to her in that turn (her
    reading: an @ is not an IOU). The class: `role_tools.CALLED_NOTE` (「有人叫了你。回不回、什么时候回、回多少，由你定；
    先放着也可以，只是对方不会知道。」, today sent once per conversation), `context.CHAIN_NOTE` (「…跟不跟、怎么跟由你定…」),
    `context.PROACTIVE_NOTE` (「…值不值得说、说多少、还是继续旁听，都由你定…」, reworded for the intake, §10), the
    awaited note (「…是不是在回你由你判断。」) and the caught-up text (「…现在还用不用答。」: it has no 「由你定」, but it hands
    her the same choice, so it is in the class and never skipped). The relevance gate's own sentence (`attend.py:44`)
    is not: it is the gate's, in its own call (§10).
- **G9 Order.** A notice reads from where she is to what woke her and what it brings. First 在哪 with 这里算不算家里.
  Then what woke her (是什么叫醒了你, or 为什么叫醒你), then 叫醒你的那一行 and its facts, with G8's freedom sentence.
  Next the delivery's own lists (这几块整块没变, 这些行前面给过, 对话刚整理过), where the plugin puts them today
  (`context-delivery.js:286-287`), then 说到的人, then the blocks in the persona's order as today (`context.py:74-98`),
  then 程序的规矩. Last comes the content a program-opened turn brings (叫醒你的事, 交回来的结果), where `event` is last
  today. The request to think first follows the notice, as today.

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
| `group_continuity_from_program` | a group line, visit or note (its wake's own sub-keys: §10) | S | 为什么叫醒你 (`wake_reason`, `attend.GATED`'s words); 那一行回复的是 (a line number, or 「没有回复哪一行」); 那一行 @ 了谁; 那一行是不是在回你 (`answers_her`); 和那一行有关的几行 (numbers; the rows L); 群里在跟的队形 (`chain`) | `topic_id`, `topic_via` X |

## 2. The delivery's own keys (written by the Host)

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `unchanged_from_program` | a block unchanged since its last copy | R | 这几块整块没变 | lists blocks by their new names; her name |
| `repeated_from_program` | rows still visible were left out | R | 这些行前面给过 | units in words (「44 行」); her name |
| `restored_from_program` | after a compaction | R | 对话刚整理过 | the fact; the blocks follow in full |
| `trimmed_from_program` | a notice over 48,000 characters | R | 太长、这次省掉的 | counts in words; its note G2 |
| `same_as_before` | inside a folded list | R | 这个列表里另有 N 条同上 | with each folded item's place or id (G3); her name |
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
| `delivered_history` | every turn, newest 12 | L | | lines before the notice, in a message of their own that records the rows it shows (README §9.7, B3); her own rows headed 「你」; `direction`, `delivery_state` X |
| `undelivered_outbound_not_public` | her lines not yet sent here | R | 你说了、还没发出去的 | `_id` stays: no tool takes it, but a later folded list names the item by it (G3) |
| `unsent_from_program` | body text that never left | R | 你上次写了没发出去的 | her words |
| `notices_from_program` | held platform notices | R | 平台的通知 | rows: about whom, when, what |
| `passed_from_program` | lines she let pass | R | 你看过、没接的 | |
| `media_from_program` | the calling line has pictures, files, stickers | R | 那一行带的东西 | `ref` stays (`read_image` takes it); `source_message_id` → the line (G3); `url_host` kept, as 从哪个网站来 |
| `pictures_from_program` | the first delivery of a group turn with pictures | R | 这次随话来的图 | `ref` stays, with the line each came from (G3); its note G2; her name (others posted these; what she can send is 你能发的图) |
| `pace_from_program` | group turns | R | 这里说话的节奏 | |
| `recent_phrasing_from_program` | she repeats herself here | R | 你最近常说的说法 | |
| `condensed_from_program` | the first turn after a group was condensed | R | 这个群的对话整理过 | |
| `muted_here_from_program` | she is muted here | R | 你在这里被禁言了 | |

## 5. Her own

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `self_state_from_program` | every turn | R | 你写下的自己 | her writing; `revision_id` X |
| `things_from_program` | every turn | R | 你放东西的地方 | the English in brackets X |
| `recent_thoughts_from_program` | when she has thoughts here | R | 你最近的心里话 | `mono-…` ids stay where a later folded list names the item by them (G3) |
| `ledgers_from_program` | readable ledgers | R | 你的活账 | `revision` X; `section` → 节 |
| `doc_refs_from_program` | ledgers or persona sections | R | 你可以引用的文档段落 | kept: short, and `feel` takes them |
| `group_notes_from_program` | group turns | R | 你给这个群记的 | `sid` → 节 |
| `affect_from_program` | the affect ledger on | R | 你的心情 | `event_id` stays (`feel` close/void takes it) |
| `how_to_record_from_program` | the affect ledger on | T | `feel` | the tool exists only when this block does |
| `affect_proposals_from_program` | pending proposals | R | 等你定的心情提案 | `proposal_id` stays (`feel` takes it) |
| `memories` | every turn | R | 你记得的、和这次有关的 | rows with speaker, when, where (G4); a memory that is a person's line is named by that line, another keeps its id where a tool takes it, else `_id` X (G3); sources → 出自那一行 or where and when |
| `coverage_from_program` | retrieval found too little | R | 想起来的够不够 | already words |
| `held_back_from_program` | never in a notice (a recall result only) | X | | the recall result keeps its own wording |
| `stickers_from_program` | where stickers go out | R | 你的表情包 | |
| `sticker_candidates_from_program` | where stickers go out | R | 可以收的表情包 | `candidate` stays (`sticker`'s keep takes it) |
| `faces_from_program` | platforms with faces | R | 这个群最近有人用过的表情 | |
| `image_artifacts_from_program` | pictures may go out | R | 你能发的图 | `artifact_id`, `sha256` and the byte count stay (G3: `speak` takes the id; her rule names a picture by sha256 and size). **Her skills cite this key (6 files) and `artifact_id`** |
| `file_artifacts_from_program` | files may go out | R | 你能发的文件 | `artifact_id` stays (`speak`'s `file` takes it) |
| `your_pictures_from_program` | home | R | 你画过的图 | ids as stored (G3) |
| `credentials_from_program` | home | R | 你能用的凭据 | the names she drops by stay |
| `ideas_from_program` | self-development turns | R | 你记下的想法 | `idea-…` stays |
| `cared_from_program` | with the tools week | R | 你在意的 | |

## 6. Time, plans, tasks, notes

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `clock_from_program` | every turn | R | 现在 | |
| `rhythm_from_program` | home; outside if public | R | 现在 (merged: 是不是你睡觉的时候, 主人上次说话) | `local_time` equal to the clock X |
| `plans_from_program` | plans here | R | 你的计划 | `plan-…` stays |
| `scheduled_plan_from_program` | a plan came due | R | 到点的计划 | `plan-…` stays; `last_occurrence_id` X; outcome in words |
| `plan_fault_from_program` | a missed plan | R | 没跑成的计划 | |
| `task_state_from_program` | tasks here | R | 你在动手的事 | `task-…` stays; states in words |
| `ongoing_development_task_id_from_program` | self-development events with a task | R | 正在做的那件事 | the task id stays |
| `fault_from_program` | a turn here failed | R | 你上次在这里没做成的 | |
| `watching_from_program` | she watches someone | R | 你在留意的人 | the watch id stays; `who` a label |
| `waiting_from_program` | she waits for an answer | R | 你还在等的回话 | places by name |
| `questions_from_program` | questions she asked | R | 你问过的问题 | `q-…` stays (`note.question` takes it) |
| `note_from_program` | a turn a note opened | R | 这张便条 | her own writing from elsewhere; `asked_by` a label |
| `notes_from_program` | notes to here | R | 送到这里的便条 | |
| `notes_sent_from_program` | notes from here | R | 你从这里写出去的便条 | |
| `note_places_from_program` | a note can go | R | 便条能送到的地方 | place ids X; its note G2 (`note`) |
| `errand_places_from_program` | home | R | 能托人跑腿的地方 | places by name |
| `errands_from_program` | home | R | 你托的事 | |
| `errand_from_program` | after an errand reached a platform conversation | R | 托你的事 | |
| `understanding_update_from_program` | private turns | T | `understand_person` | the tool is offered only then; its fixed note T, its `target` stays in the notice as a fact (G2) |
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
| `visit_from_program` | R | 这次去串门 | files and pictures by `ref` and line (G3) |
| `night_from_program` | R | 夜里你做过的 | |
| `night_stage_from_program` | R | 夜里的安排 | |
| `recent_experience_from_program` | R | 你最近经历的 | rows with speaker, where, when; task ids stay (G3: `task` takes them); task states in words; `scene_id` as the place's name |
| `settlement_from_program` | R | 夜里的结账 | ids as G3; `ts` on her clock (G6) |
| `stickers_review_from_program` | R | 表情包的整理 | |
| `tools_week_from_program` | R | 你这周用工具的情况 | tool names stay |
| `self_review_from_program` | R | 你这周的回顾 | states in words |
| `map_from_program` | R | 你的地图 | sections by 节 |
| `memory_week_from_program` | R | 这周的记忆 | |
| `dice_review_from_program` | R | 掷骰子的回顾 | the policy names she sets stay as `set_policy` names them |
| `switches_from_program` | R | 开着的开关 | the switch id stays |
| `host_from_program` | R | 程序停过的时候 | |
| `restart_from_program` | R | 重启 | commit hashes, package ids, `selections.*.candidate` and `loaded.commit` exactly as stored (G3); the path keys `loaded`, `selections`, `candidate` and `commit` keep their names, since her skills cite them; the rest in words. **Her skills cite this key (3 files)** |
| `retrieval_diagnostic_from_host` | R | 找记忆时出了错 | the traceback X: what failed, in words |
| `prior_input_failure_from_host` | R | 上次没处理成 | in words |

## 8. Outside the notices

- **Tool results that hand her an id to copy** (the inventory's §7): the same places and ids (G3) and the same names,
  from the same table, so what a notice shows and what a tool returns agree.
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
  self-checks with the names and publishes when they pass. Her skills also cite sub-keys (`artifact_id` 40 times in
  the image skill; `loaded`, `selections`, `candidate`): those keep their names (G3, and the `restart` row). Every
  sub-key that does change is listed for her with the build's commit.
- **The changeover's names** (changed after the review, README §9.7, S6). A conversation holds notices of both forms
  until its next compaction. The plugin writes 「新名（旧代码名）」 in its own lists only for a block whose newest visible
  copy is old-form (the notice's version mark, G1), so this closes itself block by block. Model-facing text outside
  the notices names keys by their new names from the install, since every block a turn carries is named in its notice,
  either sent or listed with both names. No second landing waits on a count. Her skills may keep both names as long as
  she likes; the count of surfaces still showing an old-form notice is hers to ask for. The mixed conversation of
  step 3 is the check: does she read an old-form key as what its new name says.

## 9. Found on the way (fixed by the intake, or a small fix of their own)

- The guide's waiting note says `wait=yes`; `speak.wait` takes only `no` or `question`. Goes with the guide.
- `memory_source_rules` and a top-level `proactive_from_program` are listed for ordering and never written (the
  latter is written inside `group_continuity_from_program`, §10); the affect guide note exists only in a non-default
  mode. Go with the guide.
- Raw values that reach her today: the settlement's `ts` in UTC, a `scene_id` on linked-scene pictures, English task
  states and `scene_id` in recent experience, `kind: own_item` on memory items, a retrieval traceback, restart's
  `loaded` as stored, `direction` and `delivery_state` on history rows. Each is a row above (G3, G5, G6).
- `feel.ref` accepts only `event_id`, `ref_index`, document references, memory ids and task ids (`context.py:151`),
  while history and thread rows show an `_id` beside each line that it refuses. Under G3 she cites lines by 〔n〕 and
  「这条」, and `feel` accepts them.
- Unknown: the shape of restart's `loaded` (written outside `src/asuna`); whether a peer line can count as outside home
  (the guide treats `lines_from_program` as home only). Read at the build.

## 10. Found by the review before the build (README §9.7)

Sub-keys that reach her and had no row (S8). The words are proposals, hers to approve before the build (her rule
0298). The build lists every sub-key from the code for the census; one found there and not here gets its row then,
and she reads it with the build's commit.

| Today | When | Becomes | Her key | Notes |
|---|---|---|---|---|
| `group_continuity_from_program.proactive_from_program` | a proactive wake | R | 程序为什么来问你 | the freedom class (G8). `PROACTIVE_NOTE` names `related_messages`, `topic_id` and `speaker` by code, which become lines and labels; proposed: 「这是一段没有@你的群讨论。程序按这个群的闸门（安静时段、群里现在的语速、同一话题没人接之前只试一次、不催问）判断现在可以问你一句；值不值得说、说多少、还是继续旁听，都由你定。沉默不需要理由，也不因为"有机会"就该开口。这条话题线到目前为止的原话在前面（里面有没@你的），是谁说的看每行的标签。」 (「（里面有没@你的）」 her addition, 20:33: the old sentence said these lines were not to her) |
| `…chain_from_program` | a chain wake | R | 群里在跟的队形 (`what` 跟的是什么, `people` 几个人接连发了) | `CHAIN_NOTE` is of the freedom class (G8) |
| `…caught_up_from_program` | a missed line read after a reconnect | R | 补读进来的旧话 | already words; of the freedom class |
| `…awaited_from_program` | her last line @'d or answered this person | R | 可能是在回你 | its note is of the freedom class (G8) |
| `…blocked` | the line is from someone she blocked | R | 这个人你屏蔽了 | the wake code it holds in words (`attend.GATED`, G5) |
| `event.trusted_context_events`, kind `action_question` | her action side asks her | R | 你动手时被问的问题 (`question` 问的是什么, `action_context` 当时在做的) | |
| … kind `task_time` | a task's time is reported | R | 任务用的时间 | `version`, `ran`, `steps`, `lately`, `queue`, `more_so_far` each in words; `window` → 算的是哪一段时间 (her ask: a count says its window) |
| … kind `development_publish_result` | a publish of hers finished | R | 你发布改动的结果 | `task_id`, `candidate` and `changed_files` as stored (G3); `state` in words (`ACTIVE` 在用); `boot_probe` 启动检查 |
| … the short re-delivery (`report`, `report_pages`) | a task's report sent again short | R | 结果 (with its pages) | |
| the notice tail's resume diagnostic (`coordinator.py:244-267`) | a turn resumed after a failure | R | 上次中断的原因 | as `retrieval_diagnostic_from_host`: what failed, in words; the traceback is dropped, not shown |

**Not in D1: the relevance gate's input** (`attend.py:157-208`). Its English keys are explained by its own system
prompt, which this map's G1 would not allow. It is a different call (short, low effort, its own system prompt) and
stays as it is in D1 (the owner, 2026-11-28); it is a follow-up of its own.
