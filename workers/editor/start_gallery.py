"""Launch the private local stack without changing the default Compose project."""
import argparse
import msvcrt
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import webbrowser

import requests

backend = Path(__file__).resolve().parents[2]
origin = 'http://127.0.0.1:15175'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--once', action='store_true')
    args = parser.parse_args()
    key = Path(os.environ['LOCALAPPDATA']) / 'GalleryAuto/editor.key'
    key.parent.mkdir(exist_ok=True)
    if not key.exists():
        with key.open('x') as handle:
            handle.write(secrets.token_hex(32))
    if not (backend / 'api/target/api-0.0.1-SNAPSHOT.jar').is_file():
        subprocess.run(['mvnw.cmd', '-DskipTests', 'package'], cwd=backend / 'api', check=True, shell=True)
    if not (backend.parent / 'frontend/dist/index.html').is_file():
        subprocess.run(['npm.cmd', 'run', 'build'], cwd=backend.parent / 'frontend', check=True, shell=True)
    raw_lib = backend.parent / '.smoke/raw-libs'
    if not (raw_lib / 'rawpy-0.28.0.dist-info/METADATA').is_file():
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--only-binary=:all:', '--no-deps',
                        '--target', str(raw_lib), 'rawpy==0.28.0'], check=True)
    for attempt in range(4):
        try:
            subprocess.run(['docker', 'desktop', 'start'], check=True, timeout=120)
            subprocess.run(['docker', 'info', '--format', '{{.ServerVersion}}'], check=True, timeout=15)
            break
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if attempt == 3:
                raise
            time.sleep(10)
    env = dict(os.environ, EDITOR_TOKEN=key.read_text().strip())
    subprocess.run(['docker', 'compose', '-p', 'gallery-editor', '-f', 'compose.yaml', '-f', 'compose.editor-local.yaml',
                    'up', '-d', '--no-build', '--pull', 'never'], cwd=backend, env=env, check=True)
    with requests.Session() as client:
        client.trust_env = False
        for _ in range(60):
            try:
                r = client.get(origin + '/api/auth/csrf', timeout=3, allow_redirects=False)
                if r.status_code == 200 and r.json().get('headerName'):
                    break
            except (requests.RequestException, ValueError):
                pass
            time.sleep(2)
        else:
            raise RuntimeError('Gallery is not ready')
    if not args.no_browser:
        webbrowser.open(origin + '/manage')
    lock = (key.parent / 'editor.lock').open('a+b')
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        print('Gallery worker is already running.')
        return
    (key.parent / 'stop.request').unlink(missing_ok=True)
    env['GALLERY_STOP_FILE'] = str(key.parent / 'stop.request')
    cmd = [sys.executable, '-B', str(backend / 'workers/editor/editor_queue.py'), '--server', origin]
    if args.once:
        cmd.append('--once')
    subprocess.run(cmd, env=env, check=True)


if __name__ == '__main__':
    main()
