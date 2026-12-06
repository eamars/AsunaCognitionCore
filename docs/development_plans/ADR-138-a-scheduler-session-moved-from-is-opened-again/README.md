# ADR-138: A scheduler session moved away from is opened again

Status: **Closed** 2026-12-07 on §5's staged moves (the owner's choice: stage it rather than wait about four days for
her own); installed 2026-12-07 (`61f1c49aa`). **Decided** 2026-12-05 (the
owner, on closing ADR-122: fix it as a follow-up). Found by big sis (Claude Code)
in ADR-122 §15's reading. Read from her Host log and, by structure only (record types, times, ids cut, DSH's own notice
template with titles masked), from the scheduler's first session file. Times are local.

## 1. What happened

ADR-122 step 2 moves the scheduler session to a new one after 3,000 firings (ADR-122 §14). Its first move ran
2026-12-04 11:19: the tasks moved, the old session was archived and its agent closed. It came back into memory and
stayed there until the next start (the owner's reboot, 21:18):

- at 17:17 the Host held a session of 154,584 records, the first session's count to one record;
- from 11:53 to 21:00 DSH put 59 `[SCHEDULE CHANGE]` notices into it (each `change: updated`); DSH tells only a
  session that is loaded (`dsh-schedule` `notify`: an unloaded one is skipped). None was read; they are notices, not
  deliveries, and no reminder was lost.

The broken invariant is ADR-122 §13's: a session moved away from is never opened again, and a session the plugin
moves on is closed by it.

## 2. What was read (2026-12-07)

Which call held it, read from the first session's stored log (record types and times) instead of a staged move:

- Its only resume marker (`session/end-seed`) between the 11:17 start and the reboot is at 11:18:01.971, the minute a
  reminder was due (they fire at :x3:01 and :x8:01). DSH's delivery opened it: in `dsh-schedule` only a delivery opens
  a session, through the hook `schedule/resolve-agent`, and the plugin did not answer that hook, so DSH opened it with
  its own owner.
- The plugin's `NativeSchedules.agent()` then found it loaded and used it without a handle of its own. At the move,
  `moveTo`'s close archived it, but had no handle to close (`core.handles.get(from)` was empty): it stayed loaded,
  archived, until the next start. No warning, as nothing failed.
- A second door, not taken that day: the worker reads the session it moved from once, for a reminder it delivered
  while it moved (`schedule.py` `_native_events(session=...)`), and `request()` opened whatever session it was named
  (`agent()`). Had the close worked, that read would have opened the session again.

Which of the two is met at a move depends on who opened the session first after the start: a reminder due while her
Host starts, or the worker's first read.

## 3. Built (2026-12-07)

- `schedule.js` `resolve`, bound to `schedule/resolve-agent` (`index.js`): a delivery to a session whose stored header
  names the scheduler preset (`agentPreset: asuna-scheduler`) is opened by `agent()`, which keeps its handle; any other
  session goes on to DSH. `agent()` opens a session once at a time (a delivery and the worker's read may ask together).
- `request()`: the worker's read of a session other than the current one is answered by `stored()` from its live log
  if something holds it, else from its stored log; it is never opened for that read, and `refresh()` (which writes)
  never runs on it.
- Test: `packages/cognition-core/test/schedule.test.js`, "ADR-138": a scheduler session DSH asks to open is the
  plugin's, closed when it moves on, and the worker's read of it after does not open it again; another session's
  delivery stays DSH's. With either half removed (DSH opening it itself, or the read through `agent()`), it fails.
- `packages/cognition-core/DSH_API.md` lists the hook.

## 4. Closes when

Built and installed, and at her next scheduler move after the install (about every week at her rate) the session
moved from is not in memory at the next six-hour heap line (no session there of its size) and its file has no record
written after the move.

## 5. Closed (2026-12-07): staged moves

The owner chose to close on a staged move rather than wait for hers (about 3,000 firings, near 12-11). On the demo
profile (its own DSH and database, a stub model, never her live one; the database dropped and the profile removed
after), with the installed copy of main changed for staging only: the line at 3 firings, a DSH task firing every 60
seconds into the scheduler session, and log lines saying, at each move and 60 and 180 seconds after, whether DSH still
holds the session moved from and whether the plugin had its handle. Evidence: `.runtime/private/evidence/adr138/
staged-move-1207.txt`.

- **The worker opened it first** (its read at start): at the move the plugin held its handle and closed it; not
  loaded at 60 and 180 seconds; its file last written at the moment of the move.
- **DSH's delivery opened it first** (the 12-04 path; the Host stopped 100 seconds so a firing was overdue at its
  start): DSH asked the plugin (`resolve`, the session not loaded), the plugin opened it, held its handle, and closed
  it at the move; not loaded at 60 and 180 seconds. Three more moves the same.
- **Reverse:** with the hook removed from the installed copy, the same overdue start: at the move the plugin had no
  handle and the session stayed loaded at the close, 60 and 180 seconds (the 12-04 failure); the sessions the plugin
  itself made afterwards closed.
- Not staged: the worker's read of a session it moved from (`stored()`), which needs a reminder delivered while the
  session moves; no such race came up in seven moves. It is covered by the unit test of §3.

Her own next move (near 12-11) is read as a reading, not a gate: the next heap line after it holds no session of the
old one's size.

