import pytest

import backend.automation.meetings as meetings


class FakeAI:
    def ask_text(self, prompt, *, task='chat', temperature=None):
        assert 'Transcript:' in prompt
        return 'Summary: ship it.\n\nAction items:\n- send report'


class FakeContext:
    def __init__(self):
        self.ai = FakeAI()


def test_take_notes_from_transcript_saves_markdown(tmp_path, monkeypatch):
    monkeypatch.setattr(meetings, 'MEETINGS_DIR', tmp_path)

    result = meetings.take_notes(FakeContext(), 30, transcript='We agreed to ship on Friday.')

    assert result['seconds'] == 30
    files = list(tmp_path.glob('*.md'))
    assert files
    text = files[0].read_text(encoding='utf-8')
    assert '# Meeting notes' in text
    assert 'Summary: ship it.' in text
    assert 'We agreed to ship on Friday.' in text


def test_take_notes_reports_missing_speech(tmp_path, monkeypatch):
    monkeypatch.setattr(meetings, 'MEETINGS_DIR', tmp_path)
    monkeypatch.setattr(meetings, 'record_wav', lambda seconds: tmp_path / 'empty.wav')
    monkeypatch.setattr(meetings, 'transcribe_wav', lambda path: '')

    with pytest.raises(RuntimeError, match='No speech'):
        meetings.take_notes(FakeContext(), 5)
