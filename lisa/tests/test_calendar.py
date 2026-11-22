from datetime import datetime, timedelta

import pytest

import backend.automation.calendar_store as calendar_store


def test_add_and_list_events_round_trip(tmp_path, monkeypatch):
    path = tmp_path / 'calendar.ics'
    monkeypatch.setattr(calendar_store, 'CALENDAR_PATH', path)

    event = calendar_store.add_event(
        'Dentist; check-up, bring card',
        '2026-01-02T09:00:00',
        minutes=30,
        notes='Bring insurance',
        location='Clinic',
    )
    assert event['end'] == datetime(2026, 1, 2, 9, 30)

    events = calendar_store.list_events(days=7, now=datetime(2026, 1, 1, 10, 0))
    assert len(events) == 1
    assert events[0]['title'] == 'Dentist; check-up, bring card'
    assert events[0]['notes'] == 'Bring insurance'
    assert events[0]['location'] == 'Clinic'

    text = path.read_text(encoding='utf-8')
    assert 'BEGIN:VCALENDAR' in text and 'SUMMARY:Dentist\\; check-up\\, bring card' in text


def test_natural_language_start_time(tmp_path, monkeypatch):
    monkeypatch.setattr(calendar_store, 'CALENDAR_PATH', tmp_path / 'calendar.ics')

    event = calendar_store.add_event('Standup', 'in 30 minutes', minutes=15)

    assert event['end'] - event['start'] == timedelta(minutes=15)
    assert event['start'] > datetime.now()


def test_calendar_rejects_empty_title(tmp_path, monkeypatch):
    monkeypatch.setattr(calendar_store, 'CALENDAR_PATH', tmp_path / 'calendar.ics')
    with pytest.raises(ValueError, match='title'):
        calendar_store.add_event('   ', '18:00')
