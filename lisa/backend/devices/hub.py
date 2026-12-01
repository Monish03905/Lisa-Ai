"""Local laptop↔phone hub.

Loopback-only HTTP JSON API with token-authenticated devices, single-use
pairing codes, long-poll message delivery and an offline queue. There is no
unauthenticated API surface: pairing codes expire quickly and tokens are
stored hashed. LAN exposure is opt-in via config.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

MAX_QUEUE = 200
PAIR_TTL = 300


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


class DeviceHub:
    def __init__(self, *, state_path, host: str = '127.0.0.1', port: int = 8765, audit=None, poll_timeout: float = 25.0) -> None:
        self.state_path = Path(state_path)
        self.host = host
        self.port = int(port)
        self.audit = audit
        self.poll_timeout = float(poll_timeout)
        self._lock = threading.RLock()
        self._condition = threading.Condition(self._lock)
        self._pair_codes: dict[str, float] = {}
        self._next_message_id = 1
        self._devices: dict[str, dict] = {}
        self._messages: dict[str, list[dict]] = {}
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._load()

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _load(self) -> None:
        try:
            data = json.loads(self.state_path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        devices = data.get('devices') or {}
        messages = data.get('messages') or {}
        if isinstance(devices, dict):
            self._devices = {str(key): value for key, value in devices.items() if isinstance(value, dict)}
        if isinstance(messages, dict):
            self._messages = {
                str(key): [item for item in value if isinstance(item, dict)][-MAX_QUEUE:]
                for key, value in messages.items() if isinstance(value, list)
            }
        self._next_message_id = int(data.get('next_message_id') or 1)

    def _save(self) -> None:
        payload = {
            'version': 1,
            'devices': self._devices,
            'messages': self._messages,
            'next_message_id': self._next_message_id,
        }
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.state_path.with_suffix('.tmp')
        temp.write_text(json.dumps(payload, indent=2), encoding='utf-8')
        temp.replace(self.state_path)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------
    def start(self) -> tuple[bool, str]:
        if self._server is not None:
            return True, f'Hub already running on {self.host}:{self._server.server_address[1]}'
        hub = self

        class Handler(_HubHandler):
            pass

        try:
            self._server = ThreadingHTTPServer((self.host, self.port), Handler)
        except OSError as exc:
            return False, f'Device hub could not bind {self.host}:{self.port}: {exc}'
        self._server.hub = hub
        self._server.daemon_threads = True
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, name='lisa-device-hub', daemon=True)
        self._thread.start()
        self._log('hub.start', host=self.host, port=self.port)
        return True, f'Device hub listening on {self.host}:{self.port}'

    def stop(self) -> None:
        server = self._server
        self._server = None
        if server is not None:
            server.shutdown()
            server.server_close()
            self._log('hub.stop')

    @property
    def running(self) -> bool:
        return self._server is not None

    # ------------------------------------------------------------------
    # Pairing
    # ------------------------------------------------------------------
    def pairing_code(self) -> str:
        code = f'{secrets.randbelow(1_000_000):06d}'
        with self._lock:
            now = time.time()
            self._pair_codes = {key: expiry for key, expiry in self._pair_codes.items() if expiry > now}
            self._pair_codes[code] = now + PAIR_TTL
        return code

    def pairing_url(self) -> str:
        code = self.pairing_code()
        return f'lisa://pair?host={self.host}&port={self.port}&code={code}'

    def register(self, code: str, name: str) -> dict | None:
        code = str(code or '').strip()
        name = str(name or 'Phone').strip()[:60] or 'Phone'
        with self._condition:
            expiry = self._pair_codes.pop(code, None)
            if expiry is None or expiry <= time.time():
                return None
            token = secrets.token_urlsafe(32)
            device_id = secrets.token_hex(6)
            self._devices[device_id] = {
                'id': device_id,
                'name': name,
                'token_hash': _hash(token),
                'created': time.time(),
                'last_seen': 0.0,
            }
            self._messages.setdefault(device_id, [])
            self._save()
            self._condition.notify_all()
        self._log('hub.pair', device=device_id, name=name)
        return {'device_id': device_id, 'name': name, 'token': token}

    def revoke(self, device_id: str) -> bool:
        with self._condition:
            removed = self._devices.pop(str(device_id), None)
            self._messages.pop(str(device_id), None)
            self._save()
            self._condition.notify_all()
        if removed:
            self._log('hub.revoke', device=device_id)
        return removed is not None

    def _device_for_token(self, token: str) -> dict | None:
        digest = _hash(str(token or ''))
        with self._lock:
            for device in self._devices.values():
                if hmac.compare_digest(str(device.get('token_hash', '')), digest):
                    return device
        return None

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------
    def notify(self, text: str, *, title: str = 'Lisa', device_id: str | None = None) -> int:
        message_text = str(text or '').strip()
        if not message_text:
            return 0
        with self._condition:
            targets = [device_id] if device_id else list(self._devices)
            delivered = 0
            for target in targets:
                if target not in self._devices:
                    continue
                message = {
                    'id': self._next_message_id,
                    'ts': time.time(),
                    'title': str(title or 'Lisa')[:120],
                    'text': message_text[:8000],
                }
                self._next_message_id += 1
                queue = self._messages.setdefault(target, [])
                queue.append(message)
                del queue[:-MAX_QUEUE]
                delivered += 1
            self._save()
            self._condition.notify_all()
        self._log('hub.notify', devices=delivered)
        return delivered

    def messages(self, device_id: str, since: int = 0) -> list[dict]:
        with self._lock:
            queue = self._messages.get(str(device_id), [])
            return [message for message in queue if int(message.get('id', 0)) > int(since)]

    def wait_messages(self, device_id: str, since: int = 0) -> list[dict]:
        deadline = time.time() + self.poll_timeout
        with self._condition:
            while True:
                queue = self._messages.get(str(device_id), [])
                pending = [message for message in queue if int(message.get('id', 0)) > int(since)]
                if pending or time.time() >= deadline:
                    device = self._devices.get(str(device_id))
                    if device is not None:
                        device['last_seen'] = time.time()
                    return pending
                self._condition.wait(timeout=max(0.5, min(5.0, deadline - time.time())))

    def latest_id(self) -> int:
        return self._next_message_id - 1

    # ------------------------------------------------------------------
    # Status
    # ------------------------------------------------------------------
    def status(self) -> dict:
        with self._lock:
            return {
                'running': self.running,
                'host': self.host,
                'port': self.port,
                'devices': [
                    {'id': device['id'], 'name': device['name'],
                     'last_seen': device.get('last_seen', 0.0), 'created': device.get('created', 0.0)}
                    for device in self._devices.values()
                ],
                'queued': {device_id: len(queue) for device_id, queue in self._messages.items() if queue},
            }

    def _log(self, event: str, **fields) -> None:
        if self.audit is None:
            return
        try:
            self.audit.log(event, **fields)
        except Exception:
            pass


class _HubHandler(BaseHTTPRequestHandler):
    server_version = 'LisaHub/1'
    protocol_version = 'HTTP/1.1'

    # -- helpers -------------------------------------------------------
    @property
    def hub(self) -> DeviceHub:
        return self.server.hub  # type: ignore[attr-defined]

    def log_message(self, fmt, *args):  # noqa: N802 - stdlib signature
        return

    def _send(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        try:
            length = int(self.headers.get('Content-Length') or 0)
            raw = self.rfile.read(length) if length else b'{}'
            data = json.loads(raw.decode('utf-8') or '{}')
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _token(self) -> str:
        header = self.headers.get('Authorization') or ''
        if header.lower().startswith('bearer '):
            return header[7:].strip()
        return ''

    def _device(self) -> dict | None:
        token = self._token()
        return self.hub._device_for_token(token) if token else None

    # -- routes --------------------------------------------------------
    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == '/health':
            self._send(200, {'ok': True, 'name': 'Lisa', 'port': self.hub.port})
            return
        if parsed.path == '/messages':
            device = self._device()
            if device is None:
                self._send(401, {'error': 'pairing required'})
                return
            query = parse_qs(parsed.query)
            try:
                since = int((query.get('since') or ['0'])[0])
            except ValueError:
                since = 0
            wait = (query.get('wait') or ['1'])[0] != '0'
            messages = self.hub.wait_messages(device['id'], since) if wait else self.hub.messages(device['id'], since)
            self._send(200, {'messages': messages, 'latest': self.hub.latest_id()})
            return
        if parsed.path == '/device':
            device = self._device()
            if device is None:
                self._send(401, {'error': 'pairing required'})
                return
            self._send(200, {'id': device['id'], 'name': device['name'], 'created': device.get('created', 0)})
            return
        self._send(404, {'error': 'not found'})

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        body = self._body()
        if parsed.path == '/pair':
            result = self.hub.register(str(body.get('code', '')), str(body.get('name', 'Phone')))
            if result is None:
                self._send(403, {'error': 'invalid or expired pairing code'})
                return
            self._send(200, result)
            return
        if parsed.path == '/notify':
            device = self._device()
            if device is None:
                self._send(401, {'error': 'pairing required'})
                return
            text = str(body.get('text', '')).strip()
            if not text:
                self._send(400, {'error': 'text is required'})
                return
            self.hub.notify(text, title=str(body.get('title', 'Lisa')), device_id=device['id'])
            self._send(200, {'ok': True})
            return
        if parsed.path == '/revoke':
            device = self._device()
            if device is None:
                self._send(401, {'error': 'pairing required'})
                return
            self.hub.revoke(device['id'])
            self._send(200, {'ok': True})
            return
        self._send(404, {'error': 'not found'})
