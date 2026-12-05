# ADR-138: A scheduler session moved away from is opened again

Status: **Decided** 2026-12-05 (the owner, on closing ADR-122: fix it as a follow-up). Found by big sis (Claude Code)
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

The close had run (the session was archived; no `stays open` warning), so the plugin opened it again. The invariant
broken is ADR-122 §13's: a session moved away from is never opened again.

## 2. To read first

Which call opened it. `NativeSchedules.request` (`packages/cognition-core/src/schedule.js`) loads whatever session the
worker names (`agent()`: resume when stored), the one moved from included, and the worker names it once by design: the
reminder that set the move off is read from the session that fired it (`schedule.py` `_native_events(session=...)`).
If that read lands after the close, it resumes the archived session and nothing closes it again. Read on a staged
move (the demo profile, a low line) before building.

## 3. Proposed

The Host answers a read of a session other than the current one from its stored log, without loading it (DSH's
persistence reader, as `navigation.js` `appendCold` reads); it never runs `refresh()` (which writes) or `agent()` on
it. Writes to it are refused. A test: after a move, the worker's read of the old session returns its rows, and the old
session is not in `ctx.agents` or `ctx.sessions`; it fails on the code before.

## 4. Closes when

Built and installed, and at her next scheduler move after the install (about every week at her rate) the session
moved from is not in memory at the next six-hour heap line (no session there of its size) and its file has no record
written after the move.
