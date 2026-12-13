"""One-off: her chat chunks written before the fix carry no time; each gets its line's (memory.line_time).

Usage: python tools/own_words_time_backfill.py <config> --dry-run     counts only; writes nothing
       python tools/own_words_time_backfill.py <config>               set the times

For every chat chunk whose `occurred_at` is empty, the line it was cut from (its first source) gives the time a chunk
written now would carry: a person's line when it came in, her line when it was delivered (its receipt, or the local
sink's receipt). A chunk whose line is gone, or whose line carries no time, is left as it is and counted. Each write is
the chunk's revisioned save, so a chunk changed meanwhile is counted as a conflict and found again by the next run; a
second run changes nothing. Prints counts only, never an id or a text. Run it between her Host's stop and the new
worker's start. It exists only for this landing and is deleted after its install.
"""
import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from asuna import memory                                   # noqa: E402
from asuna.records import memories as memory_records       # noqa: E402
from asuna.records import messages as message_records      # noqa: E402
from asuna.state import Conflict                           # noqa: E402

BATCH = 500


def run(store, *, dry_run=False):
    started = time.monotonic()
    counts = {'untimed': 0, 'line_missing': 0, 'line_untimed': 0, 'to_set': 0, 'set': 0, 'conflicts': 0}
    untimed = [row for row in memory_records.of_kind(store, 'chat_chunk').each(fields=['occurred_at', 'source_event_ids'])
               if row.get('occurred_at') is None]
    counts['untimed'] = len(untimed)
    for start in range(0, len(untimed), BATCH):
        part = untimed[start:start + BATCH]
        wanted = [(row.get('source_event_ids') or [None])[0] for row in part]
        lines = {line['_id']: line for line in message_records.many(store, [w for w in wanted if w]).each(
            fields=memory.LINE_FIELDS)}
        sinks = memory.sink_times(store, list(lines.values()))
        for row, source in zip(part, wanted):
            line = lines.get(source)
            if not line:
                counts['line_missing'] += 1
                continue
            at = memory.line_time(line, sinks)
            if not at:
                counts['line_untimed'] += 1
                continue
            counts['to_set'] += 1
            if dry_run:
                continue
            unit = memory_records.get(store, row['_id'])
            if not unit or unit.get('occurred_at') is not None:
                continue
            try:
                memory_records.save(store, {**unit, 'occurred_at': at}, expected=unit['revision'],
                                    stream='backfill:own-words-time')
                counts['set'] += 1
            except Conflict:
                counts['conflicts'] += 1
    return {'dry_run': dry_run, **counts, 'seconds': round(time.monotonic() - started, 2)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('config', help='the deployment config (config/local.json)')
    parser.add_argument('--dry-run', action='store_true', help='count only; write nothing')
    args = parser.parse_args()
    from asuna.config import load
    from asuna.state import Store
    store = Store(load(args.config))
    try:
        report = run(store, dry_run=args.dry_run)
        print(json.dumps(report))
    finally:
        store.close()
    # Its job: every chunk it could time was timed (a dry run writes nothing by design).
    sys.exit(0 if args.dry_run or report['set'] == report['to_set'] else 1)


if __name__ == '__main__':
    main()
