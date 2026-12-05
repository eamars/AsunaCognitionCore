# ADR-122: A session that never ends: her busiest conversations fill the Host's heap, the scheduler slows its page

Status: **Closed** 2026-12-05 on §15's readings: her Host's heap 645 MB after a day; the 8 GB limit kept as headroom
(the owner's choice); a scheduler session moved away from is opened again, left to ADR-138. **Proposed** 2026-11-09 for the slow plans page (laid down, not measured, not built); **widened 2026-12-02** at
the owner's word to fold in the Host's heap, the same cause with another symptom; **reviewed 2026-12-02** by an
independent session (its own root-cause analysis first, then a review of this page's draft `c2bfc6b38`), folded in
below. The owner settled §5's first two points and the build order on 2026-12-02 (a 100 MB raw line; the large
conversations rotate at their first turn end past it; the scheduler's read-only-what-is-new step first). **Step 1 of
the scheduler built 2026-12-02 (§7)**; conversations rotate (§10, 2026-12-02); **step 2, the scheduler session's own
rotation, built 2026-12-04 (§14)**. All measurements were read 2026-12-02 (local time) from her live data folder, read-only, or on copies
in separate processes: sizes, record counts by type, heap of a parsed file, timings; no content. The review's own
reports and scripts: `.runtime/private/evidence/adr122/` (`independent-rca.md`, `review-of-proposal.md`, `scripts/`).

## 1. What happened

- **The plans page (2026-11-05, DSH 0.2.2):** the Web UI's reminder and Automation page was very slow to load. The
  scheduler session, a single session since 2026-10-02, was 14.7 MB compressed with every firing a turn in it.
- **The heap (2026-12-02):** at 10:46 a start of her Host (the ADR-037 R1-R5 landing, `b99001fc2801`) died 22 s in of a
  JavaScript heap out-of-memory abort (exit 134; two Mark-Compacts at 4083 MB reclaimed nothing; the native stack ends
  turning a Buffer into a string, which DSH's session decoder does per record). The supervisor's fallback came back,
  then the supervisor itself exited on an unwritten `last.json` (fixed in `42e47946dd19`); she was down 6 minutes.
  Once started on the known-good code her Host held 3.7-3.9 GB against Node 26's default limit of about 4.1 GB. The
  Host now starts with `--max-old-space-size=8192` (owner, 2026-12-02) as headroom. R1-R5 were reverted
  (`6975c8912005`); their diff adds no data reads (read, not measured), so the start most likely died because the heap
  was already at the limit.

## 2. What was measured (2026-12-02)

**Her sessions.** 2,569 session files, 1.45 GB compressed. By preset:

| Preset | Files | Compressed | Largest |
|---|---|---|---|
| `asuna-xiaoman` (her conversations) | 65 | 834.5 MB | 259.8 MB |
| `asuna-action` (action-brain tasks) | 2,258 | 581.1 MB | 2.4 MB |
| `asuna-scheduler` | 1 | 28.7 MB | 28.7 MB |
| `asuna-summary`, `asuna-attend`, `asuna-classify` | about 250 | 1.8 MB | under 0.1 MB |

(MB here are MiB; the review's census, taken minutes later, differs by a few files.)

**Heap per session**, decoded by DSH's own backend (`JsonlSessionPersistence.readStoredLog`) in a separate process:

| Rank | Kind | Raw | Records | Heap held | Written since the 11:17 start |
|---|---|---|---|---|---|
| 1 | conversation, since 10-05 | 669 MB | 200,885 | 1,116 MB | yes |
| 2 | conversation, since 10-10 | 487 MB | 112,992 | 840 MB | yes |
| 3 | conversation | 370 MB | 101,021 | 627 MB | no (last 11-11) |
| 5 | conversation | 110 MB | 63,895 | 201 MB | yes |
| 7 | scheduler, since 10-02 | 43 MB | 148,887 | 60 MB | yes |

- A session costs about 1.7 times its raw JSON in heap (1.67, 1.73, 1.70 for ranks 1-3).
- The five sessions written since her 11:17 start (so open in it) hold 2,247 MB; her Host was 2.86-2.92 GB at
  11:49-12:13. Their history is about 80 % of her Host's memory. Which sessions were open at 3.7-3.9 GB is not measured
  (no snapshot of a live Host); one or two more big ones (rank 3 alone is 627 MB) fit.
- **Compaction removes nothing.** After rank 1's last compaction summary come 1.41 MB raw of its 702 MB (0.2 %); rank 2,
  0.57 of 510 MB. The model reads megabytes; the Host holds hundreds.
- Growth: ranks 1 and 2 averaged 4.5 and 3.5 MB a day compressed since October; lately rank 1 about 10 MB raw a day
  (about 17 MB of heap), rank 2 1-11 MB raw. The scheduler: 0.9 MB raw and about 2,440 records a day.

**The plans page and the scheduler** (review, `independent-rca.md` §1.6-1.9):

- On a copy (plain DSH 0.2.3, her sessions and plans, every plan paused, no model): the plans list opens in 14 ms, a
  plan's details at once, its delivery records in 31 ms. DSH 0.2.3's `catalog()` and `history()` open no session. The
  slow view is a plan's "open linked session": the scheduler session's 23,798 turn rows, first content 8.4 s after the
  click (hidden browser pane, so directional). The 0.2.2 page of 11-05 is not on this machine.
- **Per reminder** (388 a day): the Host's `schedule.js` `refresh()` re-reads the whole scheduler session several times
  (69-97 ms of blocking work, measured on a copy), and hands the worker every `asuna/schedule` row ever written: 26.7 MB
  of JSON, 52,482 rows, of which 26,629 are `update`s that only record DSH advancing `scheduledAt`. The worker's parse
  and grouping (`schedule.py` `_native_events`, `_grouped`) take 322-340 ms on its thread. Together about 2.5-3 minutes
  of blocking work a day, growing with the session's age. Her live Host stalled 76-209 ms three times in ten minutes,
  in the same minutes as reminder turns (directional).
- `deliveryHistory` is already bounded by DSH (30 days or 200 records per plan); `schedule.json` is 280 KB.

**How DSH keeps a session:** a loaded session holds its whole event log in memory (`dsh-session`, `this.log`);
`snapshotEvents()` copies all of it and is deprecated by DSH ("new calls are prohibited"). This plugin calls it 35 times
across 9 files.

## 3. The broken invariant

Every persistent state has a full lifecycle (create, use, discard, survive restart and compaction). Her conversation
sessions and the scheduler session have no end: each keeps every event since it began, on disk and, while open, in the
Host's memory, and every whole-log read walks all of it. So memory, start-up decode and every full scan grow with her
age, not her current work. Two symptoms:

- **Heap:** her busiest conversations. 99.8 % of what rank 1 costs is history from before its last compaction.
- **Time:** the scheduler. Its history is small in memory, but the per-reminder path re-reads and re-sends all of it,
  in the Host and in the worker: O(history) work where O(new) suffices.

Action-brain sessions do not share the fault: each task has its own session, which ends.

## 4. Options

1. **A session ends at a line and continues in a successor (recommended for her conversations).** Built so that:
   - it frees the heap at once: the old agent is disposed when the conversation is idle and its action sessions are
     closed (as `openAgent` disposes a stale handle). Today's carry path (`carry.js`) only archives the old session,
     which hides it and frees nothing until a restart;
   - her context does not change: the successor starts from exactly what the turn-end compaction kept (its summary and
     its kept tail, ADR-094), so her next request is the same as without the rotation. Today's carry path carries only
     the summary, as a program block she reads (ADR-028, ADR-099): right for a rare overflow, not for a routine every
     week or two. Anything she would notice is designed as a change and shown to her;
   - it happens only at a turn end right after a compaction, never mid-turn, and a start resumes only the successor.
2. **DSH loads only recent events.** Cleaner for the heap, and in line with DSH's deprecation of whole-log reads. A DSH
   change: the owner's, raised upstream. Asuna's 35 whole-log reads move to DSH's replacement either way.
3. **Keep the 8 GB and watch.** Postpones the failure; ends nothing.

**The scheduler, in this order:**
1. **The per-reminder path reads only what is new.** The Host keeps a cursor (a sequence number) per scheduler session
   and sends the worker only new rows, or the worker reads DSH's catalog, already the authority for what a plan is now,
   instead of re-folding 26,000 `update` rows. This removes the 400 ms per reminder by itself.
2. **Then the scheduler session rotates**, by turn count or age (a size line does not fit it: 0.9 MB a day), so the
   linked-session view stays small. Its plans move with DSH's own `edit` (`patch.target`): the rows keep their ids,
   history and timing. Order, from DSH's code: create the successor and log the current rows into it; retarget every
   row; only then archive the old session (DSH refuses an archived target). The worker accepts reminders from both
   sessions while it runs.
3. **Guard the silent failure.** The worker drops a reminder whose sequence number is not above the plan's stored
   `last_dispatch_seq` (`schedule.py`), and those numbers are the scheduler session's own. A successor starts again
   from 0, so every reminder in it would be dropped for about two months. `last_dispatch_seq`, the Host's cursor and
   the scheduler session's id (today a constant derived from the database name, `native_worker.py`) are kept per
   session. One test: a reminder after a rotation is delivered.

## 5. To settle

- The line for her conversations: the review recommends 100 MB raw (about 170 MB of heap per open conversation), changed
  only on data. Owner's call.
- When: at their first turn end past the line, which is the install for ranks 1 and 2; a dormant one (rank 3) on its
  next use.
- The scheduler's rotation line: turn count or age, after step 1 has proved the per-reminder cost.
- DSH's cold-log memo keeps up to two parsed logs after a read: whether it ever holds a retired big session alive, one
  look once the rotation is proved.

## 6. Closes when

1. Her conversations rotate as in §4 option 1: after the install her Host's memory after a start and after a day of use
   is measured against 2.9 GB (11:49) and 3.7-3.9 GB (10:52), and the large sessions have continued in successors.
2. The scheduler's per-reminder cost (the Host's scans and the worker's parse) is measured before and after step 1, and
   after its rotation a real reminder is delivered and the linked-session view's open time is measured on a copy before
   and after.
3. The 8 GB heap flag is reviewed with the owner: kept as headroom, or removed with its reason.

## 7. Built

**Step 1 of the scheduler (2026-12-02): the per-reminder path reads only what is new.**

- The Host (`schedule.js`): `index()` reads the scheduler session's log whole once per process and session, then only
  the events after the last it read (DSH's `snapshotEvents(from)` is a slice; an event's sequence number is its
  position), keeping the records created and their latest form, the dispatches, the deletes and the firings not yet
  logged. `refresh()` decides from that. `/schedule/events` answers rows after `after` when the worker names it, every
  row otherwise, and the reminder hand-off reads only rows after its cursor (`through`).
- The worker (`schedule.py`): `_native_events()` reads whole once, then asks for rows after the last sequence number it
  has, and keeps what they say (`_take`); `_grouped()` answers from that. A Host that sends every row (an older plugin)
  is read the same way, each row taken once; rows without sequence numbers are read whole every time; a new scheduler
  session is read whole.
- Measured on a copy of her scheduler session (149,007 events, 16 plans) with the real class, old and new source, one
  reminder at a time (`.runtime/private/evidence/adr122/scripts/reminder_cost.mjs`): the Host's work per reminder
  380-530 ms before, 0-1 ms after; handed to the worker 24.6 MB of JSON before, 206 bytes after (so the worker's
  322-340 ms parse goes with it); the first reading after a start 417 ms before, 102 ms after.
- Tests: `packages/cognition-core/test/schedule.test.js` (the log read whole once, then only what is new; each firing
  logged once) and `tests/test_schedule_log_reads.py` (the worker's reading, an older Host's, a new session's); the
  first of each fails on the code before this change.

**Her Host's long collections in its log (2026-12-02).** After step 1 a ten-minute probe of her Web port (12:58-13:09)
found six stalls over 50 ms, the longest 1.9 s, against three and 209 ms that morning; none fell near a reminder or a
turn of hers (her last turn began 12:42), and her Host had grown to 3.9 GB without turns. Not explained. The plugin now
writes each major garbage collection longer than 100 ms to the Host log (`gc-pauses.js`: its length and the heap after
it), so the next stall is matched to a collection or ruled one out. Whether the 8 GB limit lengthens the collections
(§6.3) is read from those lines.
Read after its install (2026-12-02 13:28-13:39, the same ten-minute probe): two collections logged, 210 ms at the
start and 107 ms at 13:34, both on a 2.2 GB heap; three stalls (280, 338 and 61 ms) at 13:37:22 and 13:38:03-04, none
at a collection and each within 2-7 s after a reminder (13:37:15, 13:38:01). So the stalls are not collections, and the
8 GB limit is not lengthening them. With step 1's 0-1 ms per reminder, what is left is most likely DSH's own work for a
turn in a scheduler session of 149,000 events (inferred from timing, not measured inside DSH); step 2 shrinks it. The
1.9 s stalls of 12:58-13:09 did not recur and stay unexplained.

## 8. DSH's window, measured (2026-12-02), and a seed that reproduces it

The owner asked whether DSH keeps a sliding window, where its head is, and whether the history before it is kept twice.

- **What else keeps her history.** Her database (13.6 GB in 47 collections) keeps every line she received and sent
  (`messages`, 2.0 GB), each turn's tool calls with a hash of their arguments and their results (`episodes`), and her
  thoughts (by reference). Only DSH's log keeps the exact requests the model was sent, its raw output and reasoning,
  tool-call arguments and token use; two tools read those from the files on disk, not from the Host's memory
  (`.agents/skills/asuna-cache-readout`, her `asuna-usage-readout`). So the history before the window is needed on
  disk for those readers and nowhere in memory.
- **The window, by DSH's own fold** (`foldSurface` over a copy decoded by DSH's backend;
  `.runtime/private/claude-tools/window_head.mjs`): the model reads 55, 61 and 557 surface nodes in ranks 1, 2 and 5,
  beginning at positions 201,263 of 201,424, 112,870 of 113,063 and 63,186 of 63,919. The events before that head are
  670, 486 and 109 MB raw: over 99.8 % of each log is never read by the model again. After a compaction the window is
  a fresh system prompt (a `system/message` marked as a reset), the summary (a `user/message` tagged with the
  compaction's id) and the turns since.
- **A seed that reproduces it** (`.runtime/private/claude-tools/window_seed.mjs`): the opening's settings (its events
  before the first turn that carry no message), then the window's nodes in DSH's order, each appended (a replacement
  of a range the seed does not hold cannot stand), renumbered from 0 with every sequence number inside mapped. DSH's
  fold of that seed gives the same messages, field for field, as the fold of the whole log: rank 1 61 events / 0.60 MB
  for 55 of 55 messages; rank 2 68 / 0.72 MB, 61 of 61; rank 3 123 / 1.13 MB, 117 of 117; rank 5 564 / 0.62 MB, 557
  of 557. Seeds that kept positions in log order failed: a replacement whose range is gone is invalid, and an append in
  log order puts the reset system prompt last instead of first.
- So option 1 of §4 needs no carried summary block and loses nothing she reads: the successor starts from DSH's
  window. Not yet shown: that a DSH Agent created on such a seed makes the same request (the request also takes the
  tools and system sections the plugin sets per step, and DSH's request-header fold), which a staged turn on the demo
  profile with a stub model that logs its request shows.

## 9. What her session logs are for, who reads them, and the design (proposed 2026-12-02)

**Requirements (the owner, 2026-12-02).** Her internal data comes first; the Web view is last.
1. Generation and context: the window the model reads. Short.
2. Diagnosis and her self-review: about a week, read from the files.
3. A copy she works in on her behalf (an errand, a subagent) is under the same budget.
4. The Web view: up to about 7 days, or capped by a number of records; no strong requirement.

**Who reads them** (read from the code 2026-12-02):

| Reader | What | Where | How far back |
|---|---|---|---|
| DSH's request and compaction | the window (surface) | memory | the window |
| This plugin's 35 whole-log reads | last title, route, compaction, the current stage's result, pending lines; two "already seen" sets (`collab.js` her action-thread entries, `pairing.js` her recorded lines) | memory | recent turns |
| Errand copies (`index.js` `errandSession`) | a fork of her conversation up to its last completed turn (`buildForkSeed`) | memory | **the whole history today** (up to 670 MB): breaks requirement 3 |
| Action-brain sessions | their own short logs, nothing inherited | memory | their task |
| The Web page | the conversation as one scrolls back | memory / disk | requirement 4 |
| Her `asuna-usage-readout` (weekly), `.agents/skills/asuna-cache-readout`, big sis's diagnosis tools | requests, cache and token use, compactions | disk | about a week |
| Erasure (`privacy.py`) | a person's session folders, by the session records | disk | every file, successors included |

Not readers: her failure scan (it reads the model-request logs), her database (it keeps its own copies of her lines,
turns and thoughts).

**Design.**
- **In memory, the window only.** A conversation whose log passes the line (100 MB raw, §5) continues, at a turn end
  when it is idle and none of its action sessions runs, in a successor session seeded with DSH's window (§8: the
  opening's settings and the window's nodes in DSH's order, each appended): her next request is the same as without
  the rotation, and no summary block is sent. The worker binds the successor through the carry path with its own
  `why` (`size`), without a carried summary. The old agent is disposed at once; the old session is archived.
- **On disk, the old files stay**, cold and closed, for the week the readers need; nothing in this ADR deletes them
  (1.5 GB in all). A retention for files past a few weeks is a later page if disk ever matters.
- **Errand copies take the window**, not the whole history: the same seed instead of `buildForkSeed` over everything.
- **The Web view** shows the live session: since its last rotation, about ten days at her busiest pace today; older
  history is in the archived session. That meets requirement 4 loosely, as the owner allows.
- **The two "already seen" sets** are checked in the build: a rotation happens only when no action session of hers
  runs and her lines are acknowledged by receipts in the database, so nothing is taken twice; a test shows it.

**Proof before building** (the demo profile, a stub model that logs each request): a staged conversation rotated by
this seed makes the same request on its next turn as without the rotation; an errand copy seeded by the window makes
the same request as one forked from the whole log.

**The proof (2026-12-02), on her own data rather than a staged one.** A request takes from the log what DSH folds:
the surface's messages and the request header (`requestHeader()`, folded from `request/header` events: the tools and
the model settings); the rest (system sections, the tools offered) the plugin sets on each step, the same with or
without history. Built with DSH's own `Session.create` on copies of the four sessions, the whole log against a seed:

| Rank | Seed | Messages | Request header |
|---|---|---|---|
| 1 (671 MB raw) | 62 events, 0.63 MB | identical, 55 of 55 | identical |
| 2 (487 MB) | 69 events, 0.74 MB | identical, 61 of 61 | identical |
| 3 (370 MB) | 124 events, 1.16 MB | identical, 117 of 117 | identical |
| 5 (110 MB) | 565 events, 0.64 MB | identical, 557 of 557 | identical |

The seed is the opening's settings, the **latest `request/header` event** (without it the seed has no tools or model
settings: 0 of 15,663 bytes), then the window's nodes in DSH's order, each appended; it starts a new session with a
plain header (`isSeeded: false`, no parent). An errand copy seeded the same way at the conversation's last completed
turn is the same construction. What stays to be seen on her live system is her first turn after a rotation: its
request the same size, and its cache read (the closing read, §6.1). Script: `.runtime/private/claude-tools/window_seed.mjs`.

**Corrected 2026-12-02: the seed is a valid DSH log, not only the same window.** Building the rotation, the first seed
(the window's nodes, each appended) was written through DSH's persistence and failed to read back: DSH's reader checks
a stored log's structure (a request header, an assistant message, a tool call and its result each inside its turn and
step; tool calls matching the message that announced them; turns numbered from 1; a system prompt replacing the
session's first head; a compaction's records naming a range it holds). The fold comparison above could not see that.
The seed is now:

1. the opening (the events before the first turn), without a marker inherited from another session;
2. a tail of whole turns, from the turn of the window's first node, or earlier, from the turn where a compaction's
   hidden region begins when that region reaches into the tail (so the region is held whole); its turns renumbered
   from 1, every sequence number inside mapped;
3. placed first inside the tail's first step, with that turn's and step's numbers: the system prompt in force when the
   tail begins (the session's first head, which a later reset replaces), then any summary whose hidden region lies
   wholly before the tail (as an append; its compaction's records go);
4. a replacement whose range begins before the tail and ends in it keeps what of the range the seed holds; any other
   replacement of something the seed does not hold becomes an append.

Proved the strict way on eight of her sessions (`.runtime/private/claude-tools/window_seed2.mjs`): each seed written as
a session file in DSH's layout and read back by DSH's own reader (`readStoredLog`), then folded with the projections
her Host loads (image offload) and compared with the whole log. All eight read back and give identical messages and an
identical request header: ranks 1-6, 8 and 9, seeds of 0.33-2.89 MB raw (379 to 2,081 events) for logs of 26,340 to
201,634 events.

## 10. Built: her conversations continue from their window (2026-12-02)

- **Where.** `packages/cognition-core/src/window-seed.js` builds the corrected seed (§8) from the live session and
  checks it before use: the same messages and the same request header as the session gives now. `index.js`
  `rotateIfLong`, at each turn end of her conversations after the turn-end compaction: when nothing of the conversation
  runs or waits (`idle`) and its file on disk is at `ROTATE_BYTES`, 40 MB (about 100 MB raw at her 2.5-2.6
  compression; the owner's 100 MB line), it builds and checks the seed, then asks the worker (`session.rotate`).
  The worker (`native_worker.carry_session`, `why` `size`) binds the successor, its carry marked delivered at once (no
  block, no notice: the seed holds what she reads), and asks the Host for it with the window seed (`seed: 'window'`).
  `navigation.js` makes the session from that seed and reads it back through DSH before it is used; `carry.js`
  archives the old session and now also closes its agent (for every carry), which frees what it held.
- **When it does not happen.** A window that does not check out, a worker or Host that refuses, or a seed that does
  not read back: the conversation stays where it was (the worker restores the old binding and the scene's context,
  `native.context.carry_undone`), the Host log says why once, and it is tried again at the next start.
- **Errand copies** take the same seed at the conversation's last completed turn instead of DSH's fork of its whole
  history, read back the same way; a copy that does not read back is retired and the errand starts empty, as when no
  copy is made.
- **Checked.** The shipped `windowSeed` on copies of eight of her sessions
  (`.runtime/private/claude-tools/window_seed_shipped.mjs`): its own check agrees, the seed reads back through DSH's
  reader, the messages and the request header are identical, in 17-59 ms. The build's first run found a field left
  undefined where a position was not kept (DSH's constructor refuses an event that is not lossless JSON; the file
  write had dropped it, so read-back passed while the check failed): such a field is now dropped. Tests:
  `packages/cognition-core/test/rotate.test.js` (below the line nothing happens; past it the new session is on disk,
  gives the same messages, holds none of the old history, and the old one is archived and closed),
  `test/errand.test.js`, `tests/test_rotate_session.py` (the worker's binding; a Host that makes no session leaves the
  conversation where it was).
- **At the install** her conversations past the line continue at their first idle turn end: five files are over 40 MB
  today (ranks 1-5); a dormant one (rank 3, last written 11-11) on its next use.

## 11. Read on her live system (2026-12-04), and the meter's price of a seeded summary

- **The rotation ran.** Four of her conversations continued from their window on 12-02 (261, 47, 51 and 188 MB on
  disk, at 16:38, 16:39, 19:55 and 23:01), none refused, none whose window did not check out. The old files have not
  been written since. No file over 40 MB is being written now (the largest written in the last day is 36 MB).
- **A meter that went negative.** From 20:07 to 20:16 on 12-02, twelve minutes after the 19:55 rotation, the Host
  logged twelve schema refusals of DSH's context meter (`contextPressure`: `surfaceTokens` and
  `sampledSurfaceTokens` below 0). The meter keeps a running total of the window: each message joining adds its price,
  and a summary replacing a region takes off the price its compaction record carries (`shadowedTokenCount`). The seed
  copied those prices from the old log, priced for regions the seed does not wholly hold (a region begun before the
  tail and clamped to what it holds, and a region in which the seed now places the system prompt, which a summary
  never replaces and the meter never counted). On copies of her sessions, folding DSH's own `contextPressure`
  projection over the seed: five of seven went below 0 (lowest -47,601 tokens; up to 1,768 states its schema refuses),
  among them the very conversation that warned. The request was not affected (the turn-end compaction measures the
  surface directly, `meter.measure`); what refused was the meter's own view while the total stayed below 0.
- **Fixed.** Every compaction record in the seed is priced by what its summary replaces of the seed, the messages of
  its region without the system prompt, by DSH's meter (`windowSeed(session, price)`, `price` from
  `ctx.tokenMeter.estimateMessage`; a Host without the meter refuses to seed). On the same seven copies the total never
  goes below 0, no state is refused, and it ends within 1,100 tokens of pricing the window directly, the same residual
  an unseeded log shows (`.runtime/private/claude-tools/window_seed_meter.mjs`, `window_seed_claims.mjs`); the seed
  still reads back with the same messages and request header on all seven (`window_seed_shipped.mjs`).
- **The heap, not yet freed.** Major collections logged a heap of 2,792-2,832 MB through 12-03, against 400 MB after
  the 12-02 15:29 start: about what the two largest old logs cost when loaded (rank 1 and 2 of §2), though DSH drops a
  rotated session from its store (the rotation test now checks `ctx.sessions` too). What holds it cannot be told from
  the log. The Host now says what DSH keeps in memory, its live sessions and their records with the heap
  (`gc-pauses.js` `heldLine`), every six hours and after each carry; read at the next start and the next rotation.
- **Seen once, open.** At the 16:38 rotation a channel line for the new session arrived while the Host was making it:
  the line's own path tried to make the session too and failed (`SessionAlreadyExistsError`), so that line was not
  acknowledged then. The worker binds the successor before the Host has made it; a line in that gap is not yet
  ordered behind the making. Whether the worker sent it again is not yet read.
- **The install found what the old seed had written (2026-12-04 09:26-09:32, her worker down six minutes).** The fix
  prices new seeds; the sessions already made from old ones kept their copied prices. A start checkpoints every
  conversation cold (`organizeNativeWorkspaces`, `checkpointCold`), folding DSH's meter over the whole stored log, and
  two of the four rotated sessions ended below 0 (-4,648 and -19,075 tokens): DSH refused their checkpoint and the
  worker's start failed on it, three times. Repaired with the Host stopped (`land.py --restart-only --between`,
  `.runtime/private/claude-tools/repair_seed_prices.sh` and `.mjs`): in each seeded session, the seed's compaction
  records re-priced by rule 5, every other line kept byte for byte (five records in three sessions), each checked
  before it replaced the file (DSH's reader reads it, the same messages and request header, the meter never below 0),
  and their projection cache entries moved aside so DSH folds them again. The originals are in
  `.runtime/private/evidence/adr122/repair-1204/backup/` (three session files and three cache entries, about 3 MB),
  deleted on 12-04 once her 11:17 start had passed (the folder keeps the list of sessions repaired). After the start: all four seeded sessions fold with no refused
  state; the six lines of 12-02 20:07-20:16, found in her conversation, were acknowledged by the start's walk (no
  line of 12-02 to 12-04 left unwritten).
- **The line seen once** at the 16:38 rotation was not lost: all 51 lines of 16:30-16:50 were written.

## 12. Built (2026-12-04, owner's choice): nothing of a conversation reaches the Host while it is carried

**The gap.** A carry (`native_worker.carry_session`, every kind: a size rotation, an overflow, a change of her
thoughts' source) switches the scene to the new session id, binds it and links the old binding to it
(`successor_id`), and only then asks the Host to make it. In between:

- a channel line is routed by the scene's new context (`channel_input`) to a session the Host has not made: the
  line's own path makes it (`recordChannelInput`, unseeded) and the carry's making fails (seen 12-02 16:38, the other
  way round: the carry won, the line's write failed and was sent again). Had the line won, the carry is undone and
  the line sits in a session nothing names any more;
- a stage follows `successor_id` (`continued_session`) the same way: the Host's `ensureAgent` would make an empty
  session for her turn;
- and before the switch, a line or stage still routed to the old session lands after the Host took its window
  (`rotateIfLong` builds the seed before asking the worker): the new session never holds it.

**Proposed.** While a conversation is carried the worker sends nothing of its scene: `carry_session` closes a gate on
the scene before it changes anything; `project_input` and the stage's choice of session wait at it; the gate opens
when the carry ends or is undone, and what waited picks its session then (the new one, or the old one again). The
Host builds the seed when it makes the new session, inside the carry's call, after the old conversation's writes
already handed to it have landed (`channelWrites`) and only if nothing of it runs or waits; otherwise it refuses and
the carry is undone, tried again at the next turn end. `rotateIfLong` keeps its quick check before asking.

- Cost: that scene's lines and turns wait for the carry (about a second; the seed and its read-back).
- Alternative: a Host-only registry of sessions being made, rerouting what arrives for a session just carried away.
  It leaves the worker's records naming the old session for work done in the new one; more places to get wrong.
- Tests: a line projected during a carry goes to the new session once it is made, and to the old one when the carry
  is undone; a stage the same.

**Built.** `native_worker.py`: `carrying_scene` closes the scene once the stages already choosing their session have
been sent, `carry_session` holds it closed for its whole carry (`_carry`), and opens it again in every outcome; a
stage takes `scene_pass` once its episode is known and gives it back once it is sent (overflow and thought-mode carries
run after their stage gave it back, so a carry never waits for itself); `project_input`, called under the ingress
lock, sets a line aside while its scene is carried, and the lines set aside are sent when it opens. `index.js`
`windowAtMaking`, called by `navigation.js` when it makes the new session: after the conversation's channel writes,
refused unless nothing of it runs, waits or is starting (`ASUNA_CONVERSATION_BUSY`), and unless the seed gives the
same request (`ASUNA_WINDOW_DIFFERS`); `rotateIfLong` keeps its look before asking, and the hand-over map
(`windowSeeds`) is gone. Tests (`tests/test_rotate_session.py`): a line during a carry goes to the new session once it
is made and to the old one when the carry is undone; a stage waits and then picks the new session; a carry waits for a
stage being sent. With the scene never closed, the stage and the undone-line tests fail.

## 13. A conversation carried away is never opened again (2026-12-04, owner's choice)

- **Found.** The owner saw two identical conversations of the agent line `claude-code` and archived one. Its old
  session (188 MB on disk, rotated 12-02 23:01) had been written to after its rotation: `asuna/collab` entries at
  23:06 and 23:08 from an action-brain task begun before it. A task keeps the parent it began under, and its entries
  reached that parent through `collab.role`, which resumed the parent's agent when it was not loaded: the rotated
  conversation came back into the list (`openAgent` unarchives a monitored conversation) and its whole log back into
  memory, held until the next start. Part of the 2.8 GB of §11. `children.js` did the same for a task's later stage
  (its parent agent, for the child's id and depth and its catalog entry). The other three rotated sessions had
  nothing written after their rotation. The conversation was opened once more on 12-04 at 09:54 by something that
  left only DSH's resume marker; most likely the Web page showing it.
- **Decided** (owner, of three: write to the old log cold; follow the move; no rotation while a task is open): what
  a task adds to a conversation carried away to a new session (its binding names a successor) is written to its
  stored log without loading it or unarchiving it (`navigation.js` `appendCold`, as a cold channel line is written).
  `collab.js` `write` and `children.js` (the stored header stands in for the parent; the catalog entry written cold).
  Her results reach her where the conversation continues, as before (the worker routes them). A cold write decodes the
  stored log once (DSH's reader has no slice that does not read the whole file): about a second at the 40 MB line,
  transient, and only for a task that outlives its conversation's move.
- **Checked.** `test/rotate.test.js`: after the rotation, a task's entry for the old session is in its stored log,
  its agent and session are not loaded again, and it stays archived; with the cold path removed the test fails. The
  children path is the same mechanism and is not tested on its own.

## 14. Built (2026-12-04, owner's choice): the scheduler session continues in a new one after 3,000 firings

- **Decided** (owner, 2026-12-04): by turn count. Each
  firing is a turn in the scheduler session; at about 400 a day the line of 3,000 is about a week, which keeps its
  log near what the Web view and her diagnosis read (§9) and its linked-session view small to open.
- **How.** The Host counts the session's turns as it reads its log (`schedule.js` `index`). When a delivery finds the
  current session past the line, it waits for the turn to end and asks the worker (`scheduler.rotate`). The worker
  holds its scheduler lane (no business operation goes meanwhile), names the next session (`<first>-<n>`) and asks the
  Host back (`schedule_rotate` → `moveTo`): the Host makes the new session, moves every task delivering to the old
  one there with DSH's own edit (a task keeps its id, history and timing), logs them in the new one and answers; only
  then is the old one archived (DSH's archive stops every task still delivering to it) and its agent closed. A move
  that fails part way puts back what moved and is refused; the Host says so once and tries again after its next
  start. The worker then stores the new name with every one named before (`native-scheduler-session`), so a start
  finds it, and audits `schedule.session_rotated`; a reminder the new session delivers meanwhile waits for that (the
  worker reads the names under the lane's lock), and one the old session fired before the move is still taken.
- **A plan's dispatch number is per session.** A new session numbers its log from the start again, so each plan keeps
  the session of its last dispatch (`last_dispatch_session`; a plan stored before is the first session's). A number
  from another session does not hold a firing back. The occurrence id already names its session.
- **Noted.** A worker that dies between the Host's move and storing the new name starts on the old session; its tasks
  are in the new one, which the next rotation names again (the same `<first>-<n>`) and moves anything new into. The
  window is the time of one database write.
- **Checked.** `test/schedule.test.js`: past the line the tasks move before the archive, one of another session
  stays, the new session logs them, the old one is closed; with the archive first the test fails.
  `tests/test_plan_handoff.py`: a plan fired at 900 in the old session fires at 3 in the new one, once; with the
  numbers not kept per session it fails.
- **Read on her live system (2026-12-04).** Installed 11:17 (`f99c72398`); the first reminder after the start
  (11:18) found the session past the line and it continued at 11:19:06: 24,594 firings in the old session, all 18
  tasks active and delivering to the new one, none stopped by the archive, the old one archived, the worker's pointer
  naming both and one `schedule.session_rotated` audit. The next reminder (11:23:01) was delivered in the new session
  and taken by the worker as its dispatch 44 (`last_dispatch_session` the new one). The old session is 30 MB on disk,
  the new 16 KB. The new one sits in the data root's workspace (the Host makes it with that folder), the old in the
  checkout's. Script: `.runtime/private/claude-tools/sched_rotation_check.py` (ids cut, counts).
- **The linked-session view, on a copy** (plain DSH Web on a scratch home holding only the two scheduler sessions,
  `schedule.json` with every task paused and `workspace.json`; no model; hidden browser pane, so directional, as the
  8.4 s of §2): a plan's "open linked session" to its first content, timed in the page. Before (the tasks pointed
  back at the old session, unarchived in the copy): 12.0 s, 662 KB of page text (8.4 s and 638 KB on 12-02). After:
  26 ms, 317 characters. The copy was removed after the reading. **§6.2 is met.**
- **Her first start after the move failed (2026-12-04 21:20-21:48, after the owner rebooted the machine; she was
  down 28 minutes).** The worker's scheduler lane read the stored name in its constructor, which runs before the
  worker has its database, so every start named the first session again. The reading after the install had not
  crossed a restart: the name was stored after that start. Two starts (21:20 and 21:30) each stopped after
  `host.integration.ready` and before `host.schedule.ready`, and the supervisor gave each up after ten minutes; which call held
  them is not read. The Host resumed the archived first session for them and logged in it 18 `delete` rows (21:21)
  and DSH's resume marker (21:30); DSH's 18 tasks were untouched, all active and delivering to the new session. Four
  rhythm plans stored the first session as their scheduler session and their last dispatch as made there; their next
  firing in the new one is taken, as the numbers are per session. Fixed by `dd88e6b68` (the lane reads the stored name
  at its first use; `tests/test_native_worker.py`, a lane made before its worker has a store uses the name stored
  before the restart, fails on the code before) and installed 21:48 (`f677d336b`): the start reached the scheduler and
  the worker named the new session; the first session's file has not been written since 21:30.

## 15. Read after a day, and closed (2026-12-05)

**§6.1, her Host's memory.** Her Host started 2026-12-04 21:48 (the install above). The plugin's own line
(`gc-pauses.js` `heldLine`, every six hours), from the Host log:

| After the start | Sessions in memory | Records | Largest | Heap used |
|---|---|---|---|---|
| 6 h (12-05 03:48) | 18 | 188,499 | 30,190 | 630 MB |
| 12 h (09:48) | 20 | 200,959 | 30,225 | 649 MB |
| 18 h (15:48) | 20 | 202,603 | 30,241 | 633 MB |
| 24 h (21:48) | 20 | 204,788 | 30,319 | 645 MB |

- Against 2.9 GB (12-02 11:49) and 3.7-3.9 GB (12-02 10:52): about a fifth. The process itself (Windows' count, read
  12-05 21:35): 808 MB now, at most 2,269 MB since its start (when is not recorded; most likely the start's walk over
  her stored conversations, §11). No major collection over 100 ms has been logged since 12-03 13:40.
- The large sessions continued in successors (§11), and none came back: the largest session in memory holds 30,319
  records, against 200,885 for her largest conversation on 12-02. So DSH's memo of recently read logs (§5) holds no
  retired conversation either.
- **One session that did not leave.** At 17:17 on 12-04 the Host of 11:17 held 20 sessions, 338,611 records, the
  largest 154,584: the scheduler's first session, moved away from at 11:19 (its file holds 154,645 records, 60 of them
  written after 17:17: the same count to one record). It was in memory from 11:53 at the latest until the reboot: DSH put 59 of its `[SCHEDULE
  CHANGE]` notices into it from 11:53 to 21:00, and DSH tells only a session that is loaded (`dsh-schedule`
  `notify`). These are notices that a task changed, not deliveries; none was read, no reminder was lost. The close of
  §14 had run (the session was archived, no warning logged), so the plugin opened it again; which call is not read
  (`NativeSchedules.request` resumes any session the worker names, the one moved from included). Its cost: 60 MB this
  time; at the next moves a session of 3,000 firings, about 8 MB by §2's ratio, held until the next start. It is the
  fault of §13 in the scheduler. Left to ADR-138 (the owner, 12-05: close this one, fix it as a follow-up).

**§6.3, the 8 GB limit.** Kept as headroom (the owner, 12-05). Her heap runs at 630-810 MB, but the process reached
2.27 GB since its start, about half of Node's default limit (about 4.1 GB), and a start that runs out leaves her down
(12-02). It costs nothing measured (no long collections since 12-03), and the line every six hours now shows any
growth, so it no longer hides one.

**Closed.** §6.1 by the readings above, §6.2 in §14, §6.3 by the owner's choice.
