# ADR-122: A session that never ends: her busiest conversations fill the Host's heap, the scheduler slows its page

Status: **Proposed** 2026-11-09 for the slow plans page (laid down, not measured, not built); **widened 2026-12-02** at
the owner's word to fold in the Host's heap, the same cause with another symptom. Not built. Everything in §2 was read
2026-12-02 10:50-11:40 (local time) from her live data folder, read-only: file sizes, record counts by type, and the
heap a file takes when parsed in a separate Node process; no content.

## 1. What happened

- **The plans page (2026-11-05):** the Web UI's reminder and Automation page was very slow to load. `schedule.json` was
  271 KB (28 plans, `deliveryHistory` up to about 50 KB each); the scheduler session, a single session since
  2026-10-02, was 14.7 MB compressed with every firing a turn in it. Never measured.
- **The heap (2026-12-02):** at 10:46 a start of her Host (the ADR-037 R1-R5 landing, `b99001fc2801`) died 22 s in of a
  JavaScript heap out-of-memory abort (exit 134, Mark-Compact at 4083 MB). The supervisor's fallback came back, then the
  supervisor itself exited (an unwritten `last.json`, fixed in `42e47946dd19`) and she was down 6 minutes. Once started
  on the known-good code her Host held 3.7-3.9 GB, against Node 26's default limit of about 4.1 GB: any start could tip
  it. The Host now starts with `--max-old-space-size=8192` (owner, 2026-12-02), as headroom while this page is decided.
  R1-R5 were reverted (`6975c8912005`); whether they added to the heap is not known.

## 2. What was measured (2026-12-02)

Her DSH home holds 2,568 session files, 1.45 GB compressed. By preset:

| Preset | Files | Compressed | Largest |
|---|---|---|---|
| `asuna-xiaoman` (her conversations) | 65 | 834.5 MB | 259.8 MB |
| `asuna-action` (action-brain tasks) | 2,258 | 581.1 MB | 2.4 MB |
| `asuna-scheduler` | 1 | 28.7 MB | 28.7 MB |
| `asuna-summary`, `asuna-attend`, `asuna-classify` | 243 | 1.7 MB | under 0.1 MB |

The two largest files, both her conversations, both written that day:

| | Since | Compressed | Raw | Records | Heap when parsed | Growth |
|---|---|---|---|---|---|---|
| #1 | 2026-10-05 | 259.8 MB | 668.9 MB | 200,859 | 1,115 MB | 4.5 MB/day compressed |
| #2 | 2026-10-10 | 187.8 MB | 486.5 MB | 112,991 | 840 MB | 3.5 MB/day compressed |

- By bytes, most of each is her own replies (`assistant/message` 292.0 and 230.6 MB raw), then `user/message`,
  `agent/inbox/spliced` and `request/header`. `compaction/summary` is 22.5 and 16.9 MB: compaction adds a summary and
  removes nothing.
- Parsed, a file takes about 1.7 times its raw size (both files). The two together are about 1.95 GB of the 3.7-3.9 GB
  her Host held. The rest is not measured; most likely her other open conversations and DSH itself.
- The scheduler session: 28.7 MB compressed, 42.9 MB raw, 148,881 records: 23,685 turns (one per firing), 52,452
  `asuna/schedule` records, 48,600 `agent/inbox/spliced`. Parsed, 66 MB of heap. `schedule.json`: 280 KB.

**How DSH keeps a session:** a loaded session holds its whole event log in memory (`dsh-session`, `this.log`), and
`snapshotEvents()` copies all of it. DSH marks `snapshotEvents()` deprecated ("new calls are prohibited"). This plugin
calls `snapshotEvents()` 35 times across 9 files; `schedule.js` reads the scheduler session's whole log to find its
`asuna/schedule` rows.

## 3. The broken invariant

Every persistent state has a full lifecycle (create, use, discard). Her conversation sessions and the scheduler session
have no end: each keeps every event since it began, on disk and, once loaded, in the Host's memory. Compaction shortens
what the model reads (ADR-094), not the log. The symptoms differ by what the session is:

- **Her busiest conversations:** heap. Two of them hold about half the Host's heap and grow about 35 MB of heap a day
  together: at that pace the 4.3 GB of headroom under 8 GB lasts about four months for these two alone (an estimate,
  if her pace holds; her other conversations grow too).
- **The scheduler:** time, not heap. Every read of its rows scans about 150,000 records, about 2,400 more each day. It
  is the first suspect for the slow page; the page's open time is still not measured.

Action-brain sessions do not share the fault: each task has its own session, which ends; they are many but small and
loaded only while in use.

## 4. Options

1. **A session ends at a size and its place continues in a new one (recommended).**
   - Her conversation: at a turn end, right after the compaction ADR-094 runs there, a session whose log is past the
     line continues through the existing carry path: `carry_session` (`native_worker.py`) binds a successor that
     carries the old session's last summary, marks the old one retired with `successor_id`, and the Host archives it.
     It runs today for overflow (ADR-028) and for the thoughts setting (ADR-099); this adds one `why`: `size`.
   - The scheduler: a successor scheduler session carrying the reminders as they stand (the `asuna/schedule` rows
     folded to their current state), the old one archived.
   - Cost: in the Web UI, a busy conversation and the plans page continue in a new session after each rotation; the old
     session stays on disk as history and is no longer loaded. Her memory loses nothing: her history and recall live
     in the database, not in these files.
2. **DSH loads only recent events.** The cleaner fix for the heap, and in line with DSH's deprecation of synchronous
   whole-log reads. It is a DSH change: the owner's, raised upstream; this plugin's 35 whole-log reads would move to
   DSH's replacement either way. It does not change the scheduler's scan unless the reads move too.
3. **Keep the 8 GB and watch the Host's size.** Postpones the failure; ends nothing.

## 5. To settle before building (option 1)

- The line: a size of the session's log. Measured: heap is about 1.7 times raw log bytes. A line of 100 MB raw
  (about 170 MB of heap) would have rotated #1 about six times by now. To be set with the owner.
- Whether the two large sessions rotate at the install (their first turn end past the line) or only as they grow.
- The scheduler's rotation: DSH's schedule rows name the scheduler session as their actor (`actorSessionId`,
  `schedule.js`). Whether a successor can take them over, or they must be made again under it, is read in DSH's
  scheduler before any design of this part.
- `deliveryHistory` (up to about 50 KB per plan on 11-05): whether it needs a bound (open since 11-05).

## 6. Closes when

1. Built for her conversations; after the install her Host's heap after a start is measured against the 3.7-3.9 GB of
   2026-12-02, and the two large sessions have continued in successors.
2. Built for the scheduler; the plans page's open time is measured on copies in an isolated review profile (never her
   live one) before and after, as this page asked since 2026-11-09.
3. The 8 GB heap flag is reviewed with the owner: kept, or removed with its reason.
