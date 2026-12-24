"""Only for the isolated gallery-auto-local stack after auth-flow.spec.ts."""
import os
import subprocess
import time
import uuid
from pathlib import Path

import requests
from editor_queue import Queue
from gallery_worker import Gallery, ROOT

url = 'http://127.0.0.1:15174'
owner = Gallery(url)
owner.request('auth/login', 'POST', json={'email': 'owner@example.com', 'password': 'synthetic-long-test-password-two'})
key = (Path(os.environ['LOCALAPPDATA']) / 'GalleryAuto/local.key').read_text().strip()
worker = Queue(url, key)
assert requests.post(url + '/api/editor/claim', headers={'Authorization': 'Bearer wrong'}, timeout=5).status_code in (401, 403)
assert worker.call('claim').status_code == 204
shoot = owner.request('shoot-sessions', 'POST', json={'title': 'Editor isolated test', 'shootDate': '2026-12-23'}).json()['id']
data = (ROOT / 'input/gallery-chart.jpg').read_bytes()
grant = owner.request(f'shoot-sessions/{shoot}/uploads', 'POST', json={
    'requestId': str(uuid.uuid4()), 'filename': 'chart.jpg', 'size': len(data)
}).json()
photo = str(uuid.UUID(grant['photo']['id']))
path = 'photos/' + photo
owner.request(path + '/content', 'PUT', files={'file': ('chart.jpg', data, 'image/jpeg')})
owner.request(path + '/complete', 'POST')
for _ in range(60):
    state = owner.request(path).json()
    if state['status'] == 'READY':
        break
    time.sleep(.5)
assert state['status'] == 'READY' and state['editState'] == 'NONE'
assert worker.call('claim').status_code == 204
for _ in range(2):
    assert owner.request(path + '/edit', 'POST').json()['editState'] == 'QUEUED'


def claim():
    job = worker.call('claim').json()
    assert job['id'] == photo
    return {'X-Edit-Lease': job['lease']}


def miss(action):
    try:
        action()
    except requests.HTTPError as exc:
        assert exc.response.status_code == 404
    else:
        raise AssertionError('Expected stale lease rejection')


def advance(field):
    assert field in ('edit_next', 'edit_until')
    subprocess.run(['docker', 'exec', 'gallery-auto-local-postgres-1', 'psql', '-U', 'gallery', '-v', 'ON_ERROR_STOP=1',
                    '-c', f"UPDATE photos SET {field}=now()-interval '1 second' WHERE id='{photo}'"], check=True)


first = claim()
assert worker.call('claim').status_code == 204
worker.call(photo + '/renew', headers=first)
advance('edit_until')
second = claim()
assert first != second
miss(lambda: worker.call(photo + '/source', 'GET', headers=first))
assert worker.call(photo + '/source', 'GET', headers=second).content == data
worker.call(photo + '/fail', headers=second)
advance('edit_next')
third = claim()
worker.call(photo + '/fail', headers=third)
assert owner.request(path).json()['editState'] == 'FAILED'
assert owner.request(path + '/edit', 'POST').json()['editState'] == 'QUEUED'
fourth = claim()
try:
    worker.call(photo + '/result', 'PUT', headers=fourth, files={'file': ('x.jpg', b'not a JPEG')})
except requests.HTTPError as exc:
    assert exc.response.status_code == 422
else:
    raise AssertionError('Invalid image accepted')
owner.request('shoot-sessions/' + shoot, 'DELETE')
miss(lambda: worker.call(photo + '/result', 'PUT', headers=fourth, files={'file': ('x.jpg', data)}))
miss(lambda: worker.call(photo + '/source', 'GET', headers=fourth))
assert worker.call('claim').status_code == 204
print('PASS opt-in, authorization, renewal, expiry, retry limit, manual retry, JPEG validation, late deletion')
