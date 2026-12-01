"""ADR-122: the scheduler session's log is read whole once, then only what is new; a Host that sends it all (an older
plugin) gives the same reading, each row taken once."""
from asuna.schedule import ScheduleService


class Host:
    """The scheduler session's `asuna/schedule` rows, with sequence numbers, as the plugin answers `/schedule/events`."""
    scheduler_session = 'sched-1'

    def __init__(self, honours_after=True):
        self.rows, self.asked, self.honours_after = [], [], honours_after

    def add(self, data):
        self.rows.append({'seq': 10 + 2 * len(self.rows), 'type': 'asuna/schedule', 'data': data})

    def schedule(self, path, payload=None):
        assert path == '/schedule/events'
        self.asked.append(payload)
        after = (payload or {}).get('after') if self.honours_after else None
        return [row for row in self.rows if after is None or row['seq'] > after]


def service(host):
    made = object.__new__(ScheduleService)
    made.lane = host
    return made


def created(n):
    return {'operation': 'create', 'schedule': {'id': 'n%d' % n, 'prompt': 'ASUNA_PLAN:p%d' % n}}


def test_the_log_is_read_whole_once_then_only_after_the_last_row():
    host = Host()
    host.add(created(1)); host.add({'operation': 'dispatch', 'id': 'n1'})
    reader = service(host)
    first = reader._native_events()
    host.add(created(2)); host.add({'operation': 'update', 'schedule': {'id': 'n1', 'prompt': 'ASUNA_PLAN:p1', 'v': 2}})
    second = reader._native_events()
    assert host.asked == [None, {'after': 12}]
    assert [row['seq'] for row in first] == [10, 12] and [row['seq'] for row in second] == [10, 12, 14, 16]
    creates, dispatched, deleted = reader._grouped(second)
    assert creates['n1']['v'] == 2 and set(creates) == {'n1', 'n2'} and dispatched == {'n1'} and deleted == set()
    assert reader._grouped(second) == ScheduleService._grouped(reader, list(second))   # the same as a whole reading


def test_a_host_that_sends_every_row_is_read_the_same_each_row_once():
    host = Host(honours_after=False)
    host.add(created(1))
    reader = service(host)
    reader._native_events()
    host.add({'operation': 'delete', 'id': 'n1'})
    rows = reader._native_events()
    assert [row['seq'] for row in rows] == [10, 12]
    assert reader._grouped(rows)[2] == {'n1'}


def test_a_new_scheduler_session_is_read_whole():
    host = Host()
    host.add(created(1))
    reader = service(host)
    reader._native_events()
    host.scheduler_session = 'sched-2'
    reader._native_events()
    assert host.asked == [None, None]
