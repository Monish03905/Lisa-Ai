"""Owner identity: voice verification, sessions, lockout and replay checks.

Speaker verification estimates *who* spoke; speech recognition only says what
was said. Voice checks are a convenience biometric, not cryptographic proof.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

from backend import speaker_auth

_DEFAULT_STATE = {
    'version': 1,
    'failures': 0,
    'locked_until': 0.0,
    'last_failure': '',
    'last_success': 0.0,
    'session_hash': '',
    'session_expires': 0.0,
    'pin_salt': '',
    'pin_hash': '',
    'recovery_salt': '',
    'recovery_hash': '',
    'created_at': 0.0,
}


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def _salted(salt: str, value: str) -> str:
    return _hash(f'{salt}:{value}')


class OwnerIdentityService:
    def __init__(
        self,
        *,
        state_path,
        profile_path=None,
        threshold: float | None = None,
        session_seconds: int = 900,
        max_failures: int = 5,
        lock_seconds: int = 300,
        replay_window: int = 120,
        audit=None,
        clock=time.time,
    ) -> None:
        self.state_path = Path(state_path)
        self.profile = Path(profile_path) if profile_path else speaker_auth.PROFILE
        self.threshold = float(speaker_auth.THRESHOLD if threshold is None else threshold)
        self.session_seconds = max(30, int(session_seconds))
        self.max_failures = max(1, int(max_failures))
        self.lock_seconds = max(30, int(lock_seconds))
        self.replay_window = max(1, int(replay_window))
        self.audit = audit
        self._clock = clock
        self._lock = threading.RLock()
        self._state = self._load()
        self._session_token = ''
        self._recent: dict[str, float] = {}

    # ------------------------------------------------------------------
    # State
    # ------------------------------------------------------------------
    def _load(self) -> dict:
        data = dict(_DEFAULT_STATE)
        try:
            raw = json.loads(self.state_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            return data
        if isinstance(raw, dict):
            for key in data:
                if key in raw and isinstance(raw[key], type(data[key])):
                    data[key] = raw[key]
        return data

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.state_path.with_suffix('.tmp')
        temp.write_text(json.dumps(self._state, indent=2), encoding='utf-8')
        os.replace(temp, self.state_path)

    def _log(self, event: str, **fields) -> None:
        if self.audit is None:
            return
        try:
            self.audit.log(event, **fields)
        except Exception:
            pass

    def enrolled(self) -> bool:
        return self.profile.is_file()

    @property
    def session_token(self) -> str:
        return self._session_token

    def locked(self, now: float | None = None) -> bool:
        now = self._clock() if now is None else now
        with self._lock:
            return float(self._state['locked_until']) > now

    def session_valid(self, token: str | None = None, now: float | None = None) -> bool:
        now = self._clock() if now is None else now
        with self._lock:
            stored = str(self._state['session_hash'] or '')
            expires = float(self._state['session_expires'] or 0)
            candidate = self._session_token if token is None else str(token or '')
            if not stored or not candidate or expires <= now:
                return False
            return hmac.compare_digest(stored, _hash(candidate))

    def status(self, now: float | None = None) -> dict:
        now = self._clock() if now is None else now
        with self._lock:
            return {
                'enrolled': self.enrolled(),
                'locked': float(self._state['locked_until']) > now,
                'failures': int(self._state['failures']),
                'locked_until': float(self._state['locked_until']),
                'session_active': self.session_valid(now=now),
                'session_expires': float(self._state['session_expires']),
                'pin_set': bool(self._state['pin_hash']),
                'recovery_set': bool(self._state['recovery_hash']),
                'last_failure': self._state['last_failure'],
                'last_success': float(self._state['last_success']),
                'threshold': self.threshold,
                'spoof_detection': 'replay-hash heuristic only',
            }

    # ------------------------------------------------------------------
    # Enrollment and replacement
    # ------------------------------------------------------------------
    def enroll_from_microphone(self, samples: int = 4) -> str:
        message = speaker_auth.enroll_from_microphone(samples=samples, profile_path=self.profile)
        with self._lock:
            self._state.update(failures=0, locked_until=0.0, created_at=self._clock())
            self._save()
        self._log('owner.enroll', profile=str(self.profile))
        return message

    def replace_profile(self, profile_path) -> None:
        source = Path(profile_path)
        if not source.is_file():
            raise ValueError('The replacement voice profile does not exist.')
        self.profile.parent.mkdir(parents=True, exist_ok=True)
        self.profile.write_bytes(source.read_bytes())
        self._log('owner.profile.replace')

    # ------------------------------------------------------------------
    # Sessions
    # ------------------------------------------------------------------
    def start_session(self, *, source: str = 'voice', score: float | None = None, now=None) -> str:
        now = self._clock() if now is None else now
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._state.update(
                session_hash=_hash(token),
                session_expires=now + self.session_seconds,
                failures=0,
                locked_until=0.0,
                last_success=now,
            )
            self._save()
            self._session_token = token
        self._log('owner.session.start', source=source, score=score)
        return token

    def end_session(self) -> None:
        with self._lock:
            self._session_token = ''
            self._state.update(session_hash='', session_expires=0.0)
            self._save()
        self._log('owner.session.end')

    def lock(self) -> dict:
        self.end_session()
        with self._lock:
            self._state['locked_until'] = self._clock() + self.lock_seconds
            self._save()
        self._log('owner.lock')
        return self.status()

    # ------------------------------------------------------------------
    # Verification
    # ------------------------------------------------------------------
    def _audio_digest(self, audio, raw_bytes: bytes | None) -> str | None:
        try:
            data = raw_bytes if raw_bytes is not None else audio.get_raw_data(convert_rate=16000, convert_width=2)
        except Exception:
            return None
        if not data:
            return None
        return hashlib.sha256(bytes(data)).hexdigest()

    def record_failure(self, reason: str = 'verification failed', now=None) -> None:
        now = self._clock() if now is None else now
        locked = False
        with self._lock:
            self._state['failures'] = int(self._state['failures']) + 1
            self._state['last_failure'] = str(reason)[:200]
            if self._state['failures'] >= self.max_failures:
                self._state['locked_until'] = now + self.lock_seconds
                self._state['failures'] = 0
                self._state['session_hash'] = ''
                self._state['session_expires'] = 0.0
                self._session_token = ''
                locked = True
            self._save()
        self._log('owner.verify.fail', reason=reason, locked=locked)

    def verify_audio(self, audio, *, raw_bytes: bytes | None = None, now=None):
        """Return (ok, score, reason). Fails closed and never logs audio."""
        now = self._clock() if now is None else now
        if not self.enrolled():
            return False, None, 'not enrolled'
        if self.locked(now):
            return False, None, 'locked'
        digest = self._audio_digest(audio, raw_bytes)
        if digest is not None:
            seen = self._recent.get(digest)
            if seen is not None and now - seen <= self.replay_window:
                self.record_failure('replayed audio', now=now)
                return False, None, 'replayed audio'
        score = speaker_auth.score_audio(audio, self.profile)
        if score is None:
            self.record_failure('voice verification unavailable', now=now)
            return False, None, 'unavailable'
        if score < self.threshold:
            self.record_failure('voice mismatch', now=now)
            return False, score, 'voice mismatch'
        if digest is not None:
            self._recent = {key: ts for key, ts in self._recent.items() if now - ts <= self.replay_window}
            self._recent[digest] = now
        self.start_session(source='voice', score=score, now=now)
        return True, score, 'ok'

    # ------------------------------------------------------------------
    # PIN and recovery fallback
    # ------------------------------------------------------------------
    def set_pin(self, pin: str) -> None:
        value = ''.join(ch for ch in str(pin or '') if ch.isdigit())
        if len(value) < 4:
            raise ValueError('Use a PIN of at least 4 digits.')
        salt = secrets.token_hex(8)
        with self._lock:
            self._state['pin_salt'] = salt
            self._state['pin_hash'] = _salted(salt, value)
            self._save()
        self._log('owner.pin.set')

    def verify_pin(self, pin: str, now=None) -> bool:
        now = self._clock() if now is None else now
        with self._lock:
            salt = str(self._state['pin_salt'] or '')
            stored = str(self._state['pin_hash'] or '')
        if not stored:
            return False
        if hmac.compare_digest(stored, _salted(salt, ''.join(ch for ch in str(pin or '') if ch.isdigit()))):
            with self._lock:
                self._state.update(failures=0, locked_until=0.0)
                self._save()
            self.start_session(source='pin', now=now)
            return True
        self.record_failure('pin mismatch', now=now)
        return False

    def set_recovery_code(self, code: str) -> None:
        value = str(code or '').strip()
        if len(value) < 6:
            raise ValueError('Use a recovery code of at least 6 characters.')
        salt = secrets.token_hex(8)
        with self._lock:
            self._state['recovery_salt'] = salt
            self._state['recovery_hash'] = _salted(salt, value)
            self._save()
        self._log('owner.recovery.set')

    def unlock_with_recovery(self, code: str, now=None) -> bool:
        now = self._clock() if now is None else now
        with self._lock:
            salt = str(self._state['recovery_salt'] or '')
            stored = str(self._state['recovery_hash'] or '')
        if not stored or not hmac.compare_digest(stored, _salted(salt, str(code or '').strip())):
            self.record_failure('recovery code mismatch', now=now)
            return False
        with self._lock:
            self._state.update(failures=0, locked_until=0.0)
            self._save()
        self.start_session(source='recovery', now=now)
        return True
