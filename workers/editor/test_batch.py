"""Mixed real-format batch on the disposable 15174 stack, never the user gallery."""
from concurrent.futures import ThreadPoolExecutor
import io
import os
from pathlib import Path
import time
import uuid

from PIL import Image
from editor_queue import Queue
from gallery_worker import Gallery, ROOT

origin = 'http://127.0.0.1:15174'
token = (Path(os.environ['LOCALAPPDATA']) / 'GalleryAuto/local.key').read_text().strip()
worker = Queue(origin, token)
owner = Gallery(origin)
owner.request('auth/login', 'POST', json={'email': 'owner@example.com', 'password': 'synthetic-long-test-password-two'})
assert worker.call('claim').status_code == 204
shoot = owner.request('shoot-sessions', 'POST', json={'title':'Mixed format batch', 'shootDate':'2026-12-24'}).json()['id']
path = 'shoot-sessions/' + shoot
samples = sorted((ROOT.parents[1] / 'frontend/public/prints').glob('*.webp'))
samples += [ROOT.parent / 'sony-12.ARW', ROOT.parent / 'sony-14.ARW']
assert len(samples) == 13


def upload(item):
    session = Gallery(origin)
    session.client.cookies.update(owner.client.cookies)
    if item.suffix == '.webp':
        buffer = io.BytesIO()
        with Image.open(item) as im:
            im.convert('RGB').save(buffer, 'JPEG', quality=94)
        data, name = buffer.getvalue(), item.stem + '.jpg'
    else:
        data, name = item.read_bytes(), item.name
    grant = session.request(path+'/uploads', 'POST', json={'requestId':str(uuid.uuid4()), 'filename':name,
                            'size':len(data), 'autoEdit':True}).json()
    photo = 'photos/' + grant['photo']['id']
    session.request(photo+'/content', 'PUT', files={'file':(name, data)})
    session.request(photo+'/complete', 'POST')
    return photo


start = time.monotonic()
try:
    with ThreadPoolExecutor(3) as pool:
        jobs = list(pool.map(upload, samples))
    deadline = time.monotonic() + 240
    count = 0
    while time.monotonic() < deadline:
        if worker.process():
            count += 1
        else:
            states = list(owner.items(path+'/photos'))
            assert not any(p['status'] == 'FAILED' or p['editState'] == 'FAILED' for p in states)
            if len(states) == len(jobs) and all(p['editState'] == 'READY' and not p['published'] for p in states):
                break
            time.sleep(1)
    assert count == len(jobs) + 2 and worker.call('claim').status_code == 204
    sizes = []
    for job in jobs:
        data = owner.request(job+'/image/edited').content
        with Image.open(io.BytesIO(data)) as im:
            assert im.format == 'JPEG' and not im.getexif() and len(data) < 40_000_000
            im.verify()
        sizes.append(len(data))
    print('PASS 13 private outputs, 15 jobs, max bytes', max(sizes), 'seconds', round(time.monotonic()-start,1))
finally:
    owner.request(path,'DELETE')
