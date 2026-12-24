"""Poll a designated private shoot and upload to a separate private shoot."""
import argparse
import getpass
import io
import json
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2] / ".smoke/comfy"
COMFY = "http://127.0.0.1:8189"


def render(data, renew=None):
    graph = json.loads((HERE.parents[1] / "workflows/comfyui/Gallery-Auto.api.json").read_text())
    source = ROOT / "input" / (uuid.uuid4().hex + ".jpg")
    client = requests.Session()
    client.trust_env = False
    try:
        source.write_bytes(data)
        graph["1"]["inputs"]["image"] = source.name
        response = client.post(COMFY + "/prompt", json={"prompt": graph}, timeout=20)
        response.raise_for_status()
        job = str(uuid.UUID(response.json()["prompt_id"]))
        next_renew = time.monotonic() + 60
        for _ in range(600):
            if renew and time.monotonic() >= next_renew:
                renew()
                next_renew = time.monotonic() + 60
            time.sleep(1)
            history = client.get(COMFY + "/history/" + job, timeout=10).json().get(job)
            if history is None:
                continue
            if history["status"]["status_str"] != "success":
                raise RuntimeError("Render failed")
            name = history["outputs"]["2"]["images"][0]["filename"]
            if uuid.UUID(name[:-4]).hex + ".jpg" != name:
                raise ValueError("Invalid output")
            result = ROOT / "output/GalleryAuto" / name
            try:
                jpeg = result.read_bytes()
                if not 0 < len(jpeg) < 40_000_000:
                    raise ValueError("Output size")
                with Image.open(io.BytesIO(jpeg), formats=["JPEG"]) as im:
                    if im.getexif() or max(im.size) > 7680:
                        raise ValueError("Unexpected metadata or dimensions")
                    im.verify()
                return jpeg
            finally:
                result.unlink(missing_ok=True)
        raise TimeoutError()
    finally:
        client.close()
        source.unlink(missing_ok=True)


class Gallery:
    def __init__(self, url):
        p = urlsplit(url)
        if (p.scheme != "https" and not (p.scheme == "http" and p.hostname in ("localhost", "127.0.0.1"))) or not p.hostname or p.username or p.password or p.path.strip("/") or p.query or p.fragment:
            raise ValueError("Use an HTTPS origin or loopback HTTP")
        self.base = url.rstrip("/") + "/api/"
        self.client = requests.Session()
        self.client.trust_env = False

    def request(self, path, method="GET", **kw):
        headers = {}
        if method != "GET":
            csrf = self.request("auth/csrf").json()
            headers[csrf["headerName"]] = csrf["token"]
        r = self.client.request(method, self.base + path, headers=headers, allow_redirects=False, timeout=180, **kw)
        if r.is_redirect:
            raise ValueError("Unexpected redirect")
        r.raise_for_status()
        return r

    def items(self, path):
        cursor = None
        while True:
            page = self.request(path, params={"cursor": cursor}).json()
            yield from page["items"]
            cursor = page.get("nextCursor")
            if not cursor:
                break

    def process(self, src, dst):
        if src == dst:
            raise ValueError("Select separate sessions")
        outputs = {p["filename"]: p["status"] for p in self.items(f"shoot-sessions/{dst}/photos")}
        for photo in self.items(f"shoot-sessions/{src}/photos"):
            if photo["status"] != "READY":
                continue
            key = uuid.UUID(photo["id"])
            name = f"auto-{key}.jpg"
            if outputs.get(name) == "FAILED":
                print("결과 등록 실패. 갤러리에서 재시도하세요.")
            if outputs.get(name) not in (None, "UPLOADING"):
                continue
            try:
                original = self.request(f"photos/{key}/image/original", stream=True)
                with original:
                    data = original.raw.read(52_428_801)
                if not 0 < len(data) <= 52_428_800:
                    raise ValueError("Input size")
                jpeg = render(data)
                current = self.request(f"photos/{key}").json()
                if current["status"] != "READY" or current["sessionId"] != str(src):
                    continue
                token = str(uuid.uuid5(dst, name))
                grant = self.request(f"shoot-sessions/{dst}/uploads", "POST",
                    json={"filename": name, "requestId": token, "size": len(jpeg)}).json()
                if grant["photo"]["status"] != "UPLOADING":
                    continue
                target = uuid.UUID(grant["photo"]["id"])
                self.request(f"photos/{target}/content", "PUT", files={"file": (name, jpeg, "image/jpeg")})
                self.request(f"photos/{target}/complete", "POST")
                print(f"보정본 전송 완료 · {len(jpeg):,} bytes", flush=True)
            except requests.HTTPError as e:
                if e.response.status_code in (401, 403):
                    raise
                print("사진 처리 오류 HTTP", e.response.status_code)
            except (OSError, ValueError, RuntimeError, KeyError) as e:
                print("사진 처리 오류", type(e).__name__)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("server")
    parser.add_argument("--once", action="store_true")
    args = parser.parse_args()
    gallery = Gallery(args.server)
    gallery.request("auth/login", "POST", json={"email": input("이메일 > "), "password": getpass.getpass("비밀번호 > ")})
    shoots = list(gallery.items("shoot-sessions"))
    for i, s in enumerate(shoots, 1):
        print(i, s["shootDate"], s["title"], s["photoCount"])
    def choose(label):
        idx = int(input(label))
        if not 1 <= idx <= len(shoots):
            raise ValueError("Choose a listed session")
        return uuid.UUID(shoots[idx-1]["id"])
    src = choose("보정 요청함 번호 (이 세션의 기존 사진도 처리) > ")
    dst = choose("별도 보정 결과함 번호 > ")
    if src == dst:
        raise SystemExit("서로 다른 세션을 선택하세요.")
    while True:
        try:
            gallery.process(src, dst)
        except requests.HTTPError as e:
            if e.response.status_code < 500 or args.once:
                raise SystemExit(f"갤러리 접근 실패 HTTP {e.response.status_code}. 세션과 로그인을 확인하세요.")
        except requests.ConnectionError:
            if args.once:
                raise
            print("연결 재시도 중")
        if args.once:
            break
        time.sleep(30)


if __name__ == "__main__":
    main()
