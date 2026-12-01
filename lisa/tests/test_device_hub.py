import json
import urllib.error
import urllib.request

from backend.devices import DeviceHub


def _request(url, *, method='GET', body=None, token=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method)
    request.add_header('Content-Type', 'application/json')
    if token:
        request.add_header('Authorization', f'Bearer {token}')
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode() or '{}')


def test_health_without_auth(tmp_path):
    hub = DeviceHub(state_path=tmp_path / 'devices.json', port=0)
    ok, detail = hub.start()
    assert ok, detail
    try:
        status, payload = _request(f'http://127.0.0.1:{hub.port}/health')
        assert status == 200 and payload['ok'] is True
    finally:
        hub.stop()


def test_pairing_and_message_flow(tmp_path):
    hub = DeviceHub(state_path=tmp_path / 'devices.json', port=0, poll_timeout=0.2)
    ok, _detail = hub.start()
    assert ok
    try:
        base = f'http://127.0.0.1:{hub.port}'
        assert _request(f'{base}/pair', method='POST', body={'code': '000000', 'name': 'Pixel'})[0] == 403

        code = hub.pairing_code()
        status, payload = _request(f'{base}/pair', method='POST', body={'code': code, 'name': 'Pixel'})
        assert status == 200
        token = payload['token']
        assert payload['device_id']

        assert _request(f'{base}/messages?wait=0', token='bad-token')[0] == 401

        hub.notify('Build finished', title='Lisa')
        status, messages = _request(f'{base}/messages?since=0&wait=0', token=token)
        assert status == 200
        assert messages['messages'][0]['text'] == 'Build finished'

        status, _payload = _request(f'{base}/revoke', method='POST', token=token)
        assert status == 200
        assert _request(f'{base}/messages?wait=0', token=token)[0] == 401
    finally:
        hub.stop()


def test_queue_survives_restart(tmp_path):
    state = tmp_path / 'devices.json'
    first = DeviceHub(state_path=state, port=0)
    first.start()
    code = first.pairing_code()
    registered = first.register(code, 'Phone')
    first.notify('queued while offline')
    first.stop()

    second = DeviceHub(state_path=state, port=0)
    pending = second.wait_messages(registered['device_id'], 0)
    assert pending and pending[0]['text'] == 'queued while offline'
    second.stop()


def test_pairing_codes_are_single_use(tmp_path):
    hub = DeviceHub(state_path=tmp_path / 'devices.json', port=0)
    code = hub.pairing_code()
    assert hub.register(code, 'A') is not None
    assert hub.register(code, 'B') is None
    hub.stop()
