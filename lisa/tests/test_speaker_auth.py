from backend import speaker_auth


def test_unenrolled_voice_fails_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(speaker_auth, "PROFILE", tmp_path / "voiceprint.npz")
    assert speaker_auth.verify_audio(None) == (False, None)
