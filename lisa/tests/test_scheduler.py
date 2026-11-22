from datetime import datetime, timedelta

import pytest

from backend.core.scheduler import parse_when


NOW = datetime(2026, 1, 1, 10, 0, 0)


def test_parse_relative_minutes_and_hours():
    ts, kind = parse_when('in 20 minutes', now=NOW)
    assert kind == 'once'
    assert datetime.fromtimestamp(ts) == NOW + timedelta(minutes=20)

    ts, _ = parse_when('2 hours', now=NOW)
    assert datetime.fromtimestamp(ts) == NOW + timedelta(hours=2)


def test_parse_daily_rolls_to_tomorrow_when_time_passed():
    ts, kind = parse_when('daily 08:00', now=NOW)
    assert kind == 'daily'
    assert datetime.fromtimestamp(ts) == datetime(2026, 1, 2, 8, 0, 0)


def test_parse_daily_keeps_today_when_time_is_ahead():
    ts, _ = parse_when('every day at 18:30', now=NOW)
    assert datetime.fromtimestamp(ts) == datetime(2026, 1, 1, 18, 30, 0)


def test_parse_clock_tomorrow_and_iso():
    ts, _ = parse_when('18:30', now=NOW)
    assert datetime.fromtimestamp(ts) == datetime(2026, 1, 1, 18, 30, 0)

    ts, _ = parse_when('tomorrow 09:00', now=NOW)
    assert datetime.fromtimestamp(ts) == datetime(2026, 1, 2, 9, 0, 0)

    ts, _ = parse_when('2026-05-01T12:30:00', now=NOW)
    assert datetime.fromtimestamp(ts) == datetime(2026, 5, 1, 12, 30, 0)


@pytest.mark.parametrize('value', ['', 'soon', '25:99', 'whenever'])
def test_parse_when_rejects_unreadable_text(value):
    with pytest.raises(ValueError):
        parse_when(value, now=NOW)


class FakeStore:
    def __init__(self):
        self.schedules = {}
        self.next_id = 1

    def add_schedule(self, when_ts, prompt, kind='once'):
        schedule_id = self.next_id
        self.next_id += 1
        self.schedules[schedule_id] = {'id': schedule_id, 'when_ts': when_ts, 'prompt': prompt, 'kind': kind, 'status': 'pending'}
        return schedule_id

    def list_schedules(self, limit=50):
        return list(self.schedules.values())

    def cancel_schedule(self, schedule_id):
        self.schedules[schedule_id]['status'] = 'cancelled'


def test_scheduler_add_list_and_cancel():
    from backend.core.scheduler import Scheduler

    store = FakeStore()
    scheduler = Scheduler(store, runner=lambda prompt: 'done')

    schedule_id = scheduler.add('drink water', 'in 15 minutes')
    rows = scheduler.list()
    assert rows[0]['prompt'] == 'drink water'
    assert rows[0]['status'] == 'pending'

    assert scheduler.cancel(schedule_id) is True
    assert scheduler.cancel(999) is False
