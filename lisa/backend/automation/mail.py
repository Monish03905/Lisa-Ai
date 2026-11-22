"""IMAP/SMTP email access using only the standard library."""

from __future__ import annotations

import email
import imaplib
import re
import smtplib
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parsedate_to_datetime

from config import (
    MAIL_FROM,
    MAIL_IMAP_FOLDER,
    MAIL_IMAP_HOST,
    MAIL_IMAP_PORT,
    MAIL_IMAP_SSL,
    MAIL_MAX_FETCH,
    MAIL_PASSWORD,
    MAIL_SMTP_HOST,
    MAIL_SMTP_PORT,
    MAIL_SMTP_TLS,
    MAIL_USERNAME,
)

_ADDRESS = re.compile(r'^[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+$')
_HTML_TAGS = re.compile(r'<[^>]+>')


class MailError(RuntimeError):
    pass


def configured() -> dict:
    return {
        'read': bool(MAIL_IMAP_HOST and MAIL_USERNAME),
        'send': bool(MAIL_SMTP_HOST and MAIL_FROM),
        'from': MAIL_FROM,
    }


def _decode(value: str | None) -> str:
    if not value:
        return ''
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return str(value)


def _clean_header(value: str) -> str:
    text = str(value or '')
    if '\r' in text or '\n' in text:
        raise MailError('Email headers cannot contain line breaks.')
    return text.strip()


def _imap() -> imaplib.IMAP4:
    if not configured()['read']:
        raise MailError(
            'Email reading is not configured. Set MAIL_IMAP_HOST, MAIL_USERNAME '
            'and MAIL_PASSWORD in lisa/.env.'
        )
    conn = imaplib.IMAP4_SSL(MAIL_IMAP_HOST, MAIL_IMAP_PORT) if MAIL_IMAP_SSL else imaplib.IMAP4(MAIL_IMAP_HOST, MAIL_IMAP_PORT)
    try:
        conn.login(MAIL_USERNAME, MAIL_PASSWORD)
        status, _ = conn.select(f'"{MAIL_IMAP_FOLDER}"', readonly=True)
        if status != 'OK':
            raise MailError(f'Could not open mailbox folder {MAIL_IMAP_FOLDER}.')
        return conn
    except Exception:
        try:
            conn.logout()
        except Exception:
            pass
        raise


def _text_body(message: email.message.Message) -> str:
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() == 'text/plain' and 'attachment' not in str(part.get('Content-Disposition', '')):
                return part.get_payload(decode=True).decode(part.get_content_charset() or 'utf-8', 'replace')
        for part in message.walk():
            if part.get_content_type() == 'text/html':
                return _HTML_TAGS.sub(' ', part.get_payload(decode=True).decode(part.get_content_charset() or 'utf-8', 'replace'))
        return ''
    if message.get_content_type() == 'text/html':
        return _HTML_TAGS.sub(' ', message.get_payload(decode=True).decode(message.get_content_charset() or 'utf-8', 'replace'))
    payload = message.get_payload(decode=True)
    if payload is None:
        return str(message.get_payload() or '')
    return payload.decode(message.get_content_charset() or 'utf-8', 'replace')


def _summary(uid: str, raw: bytes) -> dict:
    message = email.message_from_bytes(raw)
    sent = ''
    try:
        sent = parsedate_to_datetime(message.get('Date')).strftime('%Y-%m-%d %H:%M')
    except Exception:
        sent = _decode(message.get('Date'))
    body = re.sub(r'\s+', ' ', _text_body(message)).strip()
    return {
        'uid': uid,
        'from': _decode(message.get('From')),
        'subject': _decode(message.get('Subject')) or '(no subject)',
        'date': sent,
        'snippet': body[:280],
    }


def search_messages(query: str = '', limit: int | None = None) -> list[dict]:
    limit = max(1, min(int(limit or MAIL_MAX_FETCH), 50))
    conn = _imap()
    try:
        if query:
            escaped = str(query).replace('\\', '\\\\').replace('"', '\\"')
            status, data = conn.uid('search', None, 'TEXT', f'"{escaped}"')
        else:
            status, data = conn.uid('search', None, 'ALL')
        if status != 'OK':
            raise MailError('The mail server rejected the search.')
        uids = (data[0] or b'').split()
        results = []
        for uid in reversed(uids[-limit:]):
            status, fetched = conn.uid('fetch', uid, '(RFC822)')
            if status != 'OK' or not fetched or not isinstance(fetched[0], tuple):
                continue
            results.append(_summary(uid.decode('ascii', 'ignore'), fetched[0][1]))
        return results
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def read_message(uid: str | int) -> dict:
    conn = _imap()
    try:
        status, fetched = conn.uid('fetch', str(uid).encode('ascii'), '(RFC822)')
        if status != 'OK' or not fetched or not isinstance(fetched[0], tuple):
            raise MailError(f'Email {uid} was not found.')
        message = email.message_from_bytes(fetched[0][1])
        body = re.sub(r'\r\n', '\n', _text_body(message)).strip()
        return {
            'uid': str(uid),
            'from': _decode(message.get('From')),
            'to': _decode(message.get('To')),
            'subject': _decode(message.get('Subject')) or '(no subject)',
            'date': _decode(message.get('Date')),
            'body': body[:12000],
        }
    finally:
        try:
            conn.logout()
        except Exception:
            pass


def send_message(to: str, subject: str, body: str, cc: str = '') -> str:
    if not configured()['send']:
        raise MailError(
            'Email sending is not configured. Set MAIL_SMTP_HOST, MAIL_FROM and '
            'MAIL_USERNAME/MAIL_PASSWORD in lisa/.env.'
        )
    recipient = _clean_header(to)
    if not _ADDRESS.match(recipient):
        raise MailError(f'"{recipient}" is not a valid email address.')
    message = EmailMessage()
    message['From'] = MAIL_FROM
    message['To'] = recipient
    message['Subject'] = _clean_header(subject) or '(no subject)'
    if cc:
        message['Cc'] = _clean_header(cc)
    message.set_content(str(body))

    if MAIL_SMTP_PORT == 465:
        client = smtplib.SMTP_SSL(MAIL_SMTP_HOST, MAIL_SMTP_PORT, timeout=30)
    else:
        client = smtplib.SMTP(MAIL_SMTP_HOST, MAIL_SMTP_PORT, timeout=30)
    try:
        if MAIL_SMTP_TLS and MAIL_SMTP_PORT != 465:
            client.starttls()
        if MAIL_USERNAME:
            client.login(MAIL_USERNAME, MAIL_PASSWORD)
        client.send_message(message)
    finally:
        try:
            client.quit()
        except Exception:
            pass
    return f'Email sent to {recipient}: {message["Subject"]}'
