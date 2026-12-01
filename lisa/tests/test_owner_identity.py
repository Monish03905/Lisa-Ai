import pytest

from backend.security import owner as owner_module
from backend.security.owner import OwnerIdentityService


class FakeAudio:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload

    def get_raw_data(self, **_kwargs) -> bytes:
        return self.payload


@pytest.fixture()
def owner(tmp_path, monkeypatch):
    profile = tmp_path / 'voiceprint.npz'
    profile.write_bytes(b'profile')
    scores = {'value': 0.80}

    def fake_score(audio, profile_path=None):
        return scores['value']

    monkeypatch.setattr(owner_module.speaker_auth, 'score_audio', fake_score)
    service = OwnerIdentityService(
        state_path=tmp_path / 'owner.json',
        profile_path=profile,
        threshold=0.5,
        session_seconds=60,
        max_failures=3,
        lock_seconds=120,
        replay_window=60,
    )
    service.scores = scores
    return service


def test_enrolled_reads_profile(owner):
    assert owner.enrolled() is True
    assert owner.status()['enrolled'] is True


def test_valid_voice_starts_session(owner):
    ok, score, reason = owner.verify_audio(FakeAudio(b'voice-1'))
    assert (ok, reason) == (True, 'ok')
    assert score == 0.80
    assert owner.session_valid()
    assert owner.status()['session_active'] is True


def test_unknown_speaker_is_rejected_and_counted(owner):
    owner.scores['value'] = 0.10
    ok, _score, reason = owner.verify_audio(FakeAudio(b'stranger'))
    assert ok is False
    assert reason == 'voice mismatch'
    assert owner.session_valid() is False
    assert owner.status()['failures'] == 1


def test_lockout_after_repeated_failures(owner):
    owner.scores['value'] = 0.0
    for index in range(3):
        owner.verify_audio(FakeAudio(f'bad-{index}'.encode()))
    assert owner.status()['locked'] is True
    owner.scores['value'] = 0.99
    ok, _score, reason = owner.verify_audio(FakeAudio(b'good-after-lock'))
    assert ok is False and reason == 'locked'


def test_replayed_audio_is_rejected(owner):
    audio = FakeAudio(b'replay-me')
    assert owner.verify_audio(audio)[0] is True
    owner.end_session()
    ok, _score, reason = owner.verify_audio(audio)
    assert ok is False
    assert reason == 'replayed audio'


def test_session_expires(owner):
    now = {'t': 1000.0}
    service = OwnerIdentityService(
        state_path=owner.state_path.parent / 'owner2.json',
        profile_path=owner.profile,
        threshold=0.5,
        session_seconds=30,
        clock=lambda: now['t'],
    )
    service.verify_audio(FakeAudio(b'session-audio'))
    assert service.session_valid()
    now['t'] += 31
    assert service.session_valid() is False


def test_pin_unlock_and_recovery(owner):
    owner.set_pin('4321')
    assert owner.verify_pin('0000') is False
    assert owner.verify_pin('4321') is True
    assert owner.session_valid()

    owner.end_session()
    owner.set_recovery_code('rescue-code')
    assert owner.unlock_with_recovery('wrong') is False
    assert owner.unlock_with_recovery('rescue-code') is True
    assert owner.session_valid()


def test_pin_input_is_sanitised(owner):
    owner.set_pin('12-34')
    assert owner.verify_pin('12 34') is True


def test_lock_ends_session(owner):
    owner.verify_audio(FakeAudio(b'voice-lock'))
    assert owner.session_valid()
    owner.lock()
    assert owner.session_valid() is False
    assert owner.status()['locked'] is True


def test_not_enrolled_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(owner_module.speaker_auth, 'score_audio', lambda audio, profile_path=None: 0.99)
    service = OwnerIdentityService(
        state_path=tmp_path / 'owner.json',
        profile_path=tmp_path / 'missing.npz',
    )
    ok, score, reason = service.verify_audio(FakeAudio(b'x'))
    assert ok is False and score is None and reason == 'not enrolled'
