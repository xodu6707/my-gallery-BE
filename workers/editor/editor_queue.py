"""One worker for opt-in edits. Local ComfyUI only, no user session."""
import argparse
import os
import sys
import subprocess
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests

from gallery_worker import COMFY, HERE, render


def ensure_comfy():
    with requests.Session() as client:
        client.trust_env = False
        def ready():
            try:
                r = client.get(COMFY + '/object_info/GalleryAuto', timeout=5, allow_redirects=False)
            except requests.ConnectionError:
                return False
            if r.status_code != 200 or 'GalleryAuto' not in r.json():
                raise RuntimeError('Port 8189 is occupied by another service')
            return True

        if ready():
            return
        env = {k: v for k, v in os.environ.items() if k.upper() != 'EDITOR_TOKEN'}
        proc = subprocess.Popen(['powershell.exe', '-NoProfile', '-File', str(HERE / 'start-auto.ps1')],
                                env=env, creationflags=subprocess.CREATE_NO_WINDOW)
        for _ in range(90):
            time.sleep(2)
            if ready():
                return
            if proc.poll() is not None:
                break
        raise RuntimeError('Gallery ComfyUI failed to start')


class Queue:
    def __init__(self, server, token):
        url = urlsplit(server)
        if not url.hostname or url.username or url.password or url.path.strip('/') or url.query or url.fragment:
            raise ValueError('Expected a server origin')
        if url.scheme != 'https' and not (url.scheme == 'http' and url.hostname in ('127.0.0.1', 'localhost')):
            raise ValueError('HTTPS required outside loopback')
        if len(token) < 32:
            raise ValueError('Missing editor token')
        self.base = server.rstrip('/') + '/api/editor/'
        self.client = requests.Session()
        self.client.trust_env = False
        self.client.headers['Authorization'] = 'Bearer ' + token

    def call(self, path, method='POST', **kwargs):
        r = self.client.request(method, self.base + path, timeout=(8, 180), allow_redirects=False, **kwargs)
        if r.is_redirect:
            raise ValueError('Unexpected redirect')
        r.raise_for_status()
        return r

    def process(self):
        claim = self.call('claim')
        if claim.status_code == 204:
            return False
        job = claim.json()
        prefix = str(uuid.UUID(job['id'])) + '/'
        headers = {'X-Edit-Lease': str(uuid.UUID(job['lease']))}
        try:
            with self.call(prefix + 'source', 'GET', headers=headers, stream=True) as r:
                original = r.raw.read(52_428_801)
            if not 0 < len(original) <= 52_428_800:
                raise ValueError('Invalid source size')
            def renew():
                self.call(prefix + 'renew', headers=headers)
            if job.get('develop'):
                renew()
                jpeg = subprocess.run([sys.executable, '-I', str(HERE / 'develop_raw.py')],
                                      input=original, capture_output=True, check=True, timeout=150).stdout
                if not jpeg.startswith(b'\xff\xd8\xff') or len(jpeg) >= 40_000_000:
                    raise ValueError('Unexpected RAW decoder output')
            else:
                jpeg = render(original, renew)
            renew()
            for attempt in range(2):
                try:
                    self.call(prefix + 'result', 'PUT', headers=headers,
                              files={'file': ('edited.jpg', jpeg, 'image/jpeg')})
                    break
                except (requests.Timeout, requests.ConnectionError):
                    if attempt:
                        raise
            print('RAW complete' if job.get('develop') else 'Edit complete', len(jpeg), 'bytes', flush=True)
            return True
        except Exception:
            try:
                self.call(prefix + 'fail', headers=headers)
            except requests.RequestException:
                pass  # The server also reclaims expired leases.
            raise


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--server', default='http://127.0.0.1:15174')
    args = parser.parse_args()
    token = os.environ.pop('EDITOR_TOKEN', '')
    if not token and args.server == 'http://127.0.0.1:15174':
        token = (Path(os.environ['LOCALAPPDATA']) / 'GalleryAuto/local.key').read_text().strip()
    queue = Queue(args.server, token)
    print('Gallery worker running. Ctrl+C to stop.', flush=True)
    delay = 3
    stop = os.environ.get('GALLERY_STOP_FILE')
    while not (stop and Path(stop).exists()):
        try:
            ensure_comfy()
            worked = queue.process()
            if args.once:
                break
            delay = 3
            if not worked:
                time.sleep(5)
        except Exception as exc:
            status = exc.response.status_code if isinstance(exc, requests.HTTPError) else None
            print('Worker error', type(exc).__name__, status or '', flush=True)
            if args.once or status in (401, 403):
                raise SystemExit(1)
            time.sleep(delay)
            delay = min(60, 2 * delay)


if __name__ == '__main__':
    main()
