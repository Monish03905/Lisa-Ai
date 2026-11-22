"""Local iCalendar file storage for real calendar events (no fake integrations)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from pathlib import Path

from config import CALENDAR_PATH


def _path(path: str | Path | None = None) -> Path:
    target = Path(path or CALENDAR_PATH).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _escape(value: str) -> str:
    return (
        str(value or '')
        .replace('\\', '\\\\')
        .replace(';', '\\;')
        .replace(',', '\\,')
        .replace('\r\n', '\\n')
        .replace('\n', '\\n')
    )


def _unescape(value: str) -> str:
    return (
        value.replace('\\n', '\n')
        .replace('\\,', ',')
        .replace('\\;', ';')
        .replace('\\\\', '\\')
    )


def _parse_start(start: str) -> datetime:
    text = str(start or '').strip()
    if not text:
        raise ValueError('An event needs a start time, for example "tomorrow 09:00".')
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        pass
    from backend.core.scheduler import parse_when

    timestamp, _ = parse_when(text)
    return datetime.fromtimestamp(timestamp)


def _format(value: datetime) -> str:
    return value.strftime('%Y%m%dT%H%M%S')


def _parse_datetime(value: str) -> datetime:
    value = value.strip()
    if value.endswith('Z'):
        value = value[:-1]
    for fmt in ('%Y%m%dT%H%M%S', '%Y%m%dT%H%M', '%Y%m%d'):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    return datetime.fromisoformat(value)


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.splitlines():
        if raw.startswith((' ', '\t')) and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _read(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    events: list[dict] = []
    current: dict | None = None
    for line in _unfold(path.read_text(encoding='utf-8')):
        if line == 'BEGIN:VEVENT':
            current = {}
            continue
        if line == 'END:VEVENT' and current is not None:
            events.append(current)
            current = None
            continue
        if current is None or ':' not in line:
            continue
        key, value = line.split(':', 1)
        key = key.split(';', 1)[0].upper()
        if key in ('UID', 'SUMMARY', 'LOCATION', 'DESCRIPTION', 'DTSTART', 'DTEND'):
            current[key] = value
    for event in events:
        event['title'] = _unescape(event.get('SUMMARY', '(untitled)'))
        event['notes'] = _unescape(event.get('DESCRIPTION', ''))
        event['location'] = _unescape(event.get('LOCATION', ''))
        event['start'] = _parse_datetime(event.get('DTSTART', ''))
        end = event.get('DTEND')
        event['end'] = _parse_datetime(end) if end else event['start'] + timedelta(hours=1)
    events.sort(key=lambda item: item['start'])
    return events


def _write(path: Path, events: list[dict]) -> None:
    lines = [
        'BEGIN:VCALENDAR',
        'VERSION:2.0',
        'PRODID:-//Lisa//Calendar//EN',
        'CALSCALE:GREGORIAN',
    ]
    for event in events:
        lines.extend(
            [
                'BEGIN:VEVENT',
                f'UID:{event["uid"]}',
                f'DTSTAMP:{_format(datetime.now())}',
                f'DTSTART:{_format(event["start"])}',
                f'DTEND:{_format(event["end"])}',
                f'SUMMARY:{_escape(event["title"])}',
            ]
        )
        if event['location']:
            lines.append(f'LOCATION:{_escape(event["location"])}')
        if event['notes']:
            lines.append(f'DESCRIPTION:{_escape(event["notes"])}')
        lines.append('END:VEVENT')
    lines.append('END:VCALENDAR')
    temp = path.with_suffix('.tmp')
    temp.write_text('\r\n'.join(lines) + '\r\n', encoding='utf-8')
    temp.replace(path)


def add_event(
    title: str,
    start: str,
    *,
    minutes: int = 60,
    notes: str = '',
    location: str = '',
    path: str | Path | None = None,
) -> dict:
    name = str(title or '').strip()
    if not name:
        raise ValueError('An event needs a title.')
    begin = _parse_start(start)
    length = max(5, min(int(minutes or 60), 24 * 60))
    event = {
        'uid': uuid.uuid4().hex,
        'title': name,
        'start': begin,
        'end': begin + timedelta(minutes=length),
        'notes': str(notes or ''),
        'location': str(location or ''),
    }
    target = _path(path)
    events = _read(target)
    events.append(event)
    events.sort(key=lambda item: item['start'])
    _write(target, events)
    return event


def list_events(days: int = 7, *, path: str | Path | None = None, now: datetime | None = None) -> list[dict]:
    current = now or datetime.now()
    horizon = current + timedelta(days=max(1, int(days or 7)))
    return [event for event in _read(_path(path)) if event['end'] >= current and event['start'] <= horizon]
