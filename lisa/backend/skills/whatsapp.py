"""WhatsApp Web — open chats with pre-filled messages (daily messaging by voice)."""

from __future__ import annotations

import json
import re
import webbrowser
from urllib.parse import quote_plus

from config import CONTACTS_PATH, ROOT


def _load_contacts() -> dict[str, str]:
    for path in (CONTACTS_PATH, ROOT / 'contacts.json', ROOT.parent / 'contacts.json'):
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
            contacts = data.get('contacts', data)
            if isinstance(contacts, dict):
                return {k.lower().strip(): str(v).strip() for k, v in contacts.items()}
        except (json.JSONDecodeError, OSError):
            continue
    return {}


def _normalize_phone(raw: str) -> str:
    digits = re.sub(r'\D', '', raw)
    return digits


def resolve_contact(name: str) -> str | None:
    key = name.lower().strip()
    contacts = _load_contacts()
    if key in contacts:
        return _normalize_phone(contacts[key])
    for alias, number in contacts.items():
        if key in alias or alias in key:
            return _normalize_phone(number)
    if re.fullmatch(r'\+?\d{8,15}', name.strip()):
        return _normalize_phone(name)
    return None


def send_whatsapp_message(contact: str, message: str) -> str:
    phone = resolve_contact(contact)
    if not phone:
        return (
            f'I do not have a phone number for "{contact}". '
            f'Add them in lisa/contacts.json (see contacts.example.json).'
        )
    if not message.strip():
        return 'What should the message say?'
    url = f'https://web.whatsapp.com/send?phone={phone}&text={quote_plus(message.strip())}'
    webbrowser.open(url, new=2)
    return f'Opening WhatsApp to message {contact}. Confirm send in the browser.'


def whatsapp_from_command(command: str) -> str | None:
    text = command.strip()
    patterns = [
        r'^(?:please\s+)?(?:send|text)\s+(?:a\s+)?message\s+to\s+(.+?)\s+(?:saying|that says|with text|message)\s+(.+)$',
        r'^(?:please\s+)?whatsapp\s+(.+?)\s+(?:saying|that|message)\s+(.+)$',
        r'^(?:please\s+)?message\s+(.+?)\s+on\s+whatsapp\s+(?:saying|that|to say)\s+(.+)$',
    ]
    for pattern in patterns:
        match = re.match(pattern, text, re.IGNORECASE)
        if match:
            return send_whatsapp_message(match.group(1).strip(), match.group(2).strip())

    short = re.match(r'^(?:please\s+)?whatsapp\s+(\S+)\s+(.+)$', text, re.IGNORECASE)
    if short:
        return send_whatsapp_message(short.group(1).strip(), short.group(2).strip())

    return None
