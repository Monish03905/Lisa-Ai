import pytest

import backend.automation.mail as mail


RAW = (
    b'From: Alice <alice@example.com>\r\nTo: me@example.com\r\n'
    b'Subject: Project update\r\nDate: Thu, 01 Jan 2026 09:00:00 +0000\r\n'
    b'Content-Type: text/plain; charset="utf-8"\r\n\r\n'
    b'Hello, the report is ready.\r\n'
)


class FakeIMAP:
    def __init__(self, host, port):
        self.host = host
        self.port = port
        self.logged_in = False
        self.logged_out = False

    def login(self, user, password):
        self.logged_in = True

    def select(self, folder, readonly=False):
        return 'OK', [b'1']

    def uid(self, command, uid, *args):
        if command == 'search':
            return 'OK', [b'1']
        if command == 'fetch':
            return 'OK', [(b'1 (RFC822 {123}', RAW), b')']
        raise AssertionError(f'unexpected uid command {command}')

    def logout(self):
        self.logged_out = True


class FakeSMTP:
    sent = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, message):
        FakeSMTP.sent.append(message)

    def quit(self):
        pass


def _configure_mail(monkeypatch):
    monkeypatch.setattr(mail, 'MAIL_IMAP_HOST', 'imap.example.com')
    monkeypatch.setattr(mail, 'MAIL_IMAP_PORT', 993)
    monkeypatch.setattr(mail, 'MAIL_IMAP_SSL', True)
    monkeypatch.setattr(mail, 'MAIL_IMAP_FOLDER', 'INBOX')
    monkeypatch.setattr(mail, 'MAIL_USERNAME', 'me@example.com')
    monkeypatch.setattr(mail, 'MAIL_PASSWORD', 'app-password')
    monkeypatch.setattr(mail, 'MAIL_SMTP_HOST', 'smtp.example.com')
    monkeypatch.setattr(mail, 'MAIL_SMTP_PORT', 587)
    monkeypatch.setattr(mail, 'MAIL_SMTP_TLS', True)
    monkeypatch.setattr(mail, 'MAIL_FROM', 'me@example.com')
    monkeypatch.setattr(mail, 'MAIL_MAX_FETCH', 10)
    monkeypatch.setattr(mail.imaplib, 'IMAP4_SSL', FakeIMAP)
    monkeypatch.setattr(mail.smtplib, 'SMTP', FakeSMTP)


def test_search_and_read_email(monkeypatch):
    _configure_mail(monkeypatch)

    messages = mail.search_messages('report')
    assert messages[0]['subject'] == 'Project update'
    assert messages[0]['from'].startswith('Alice')
    assert 'report is ready' in messages[0]['snippet']

    full = mail.read_message('1')
    assert 'Hello, the report is ready.' in full['body']


def test_mail_reports_missing_configuration(monkeypatch):
    monkeypatch.setattr(mail, 'MAIL_IMAP_HOST', '')
    with pytest.raises(mail.MailError, match='not configured'):
        mail.search_messages()


def test_send_email_builds_message(monkeypatch):
    _configure_mail(monkeypatch)
    FakeSMTP.sent.clear()

    result = mail.send_message('bob@example.com', 'Status', 'All good.')

    assert 'bob@example.com' in result
    assert FakeSMTP.sent[-1]['To'] == 'bob@example.com'
    assert FakeSMTP.sent[-1]['Subject'] == 'Status'
    assert FakeSMTP.sent[-1].get_content().strip() == 'All good.'


def test_send_email_rejects_bad_address_and_header_injection(monkeypatch):
    _configure_mail(monkeypatch)
    with pytest.raises(mail.MailError, match='valid email'):
        mail.send_message('not-an-address', 'Hi', 'Body')
    with pytest.raises(mail.MailError, match='line breaks'):
        mail.send_message('bob@example.com', 'Hi\r\nBcc: evil@example.com', 'Body')
