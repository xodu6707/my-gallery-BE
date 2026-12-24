"""Local HTTP fixture + live gallery ComfyUI. No real gallery credentials."""
import io
import json
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from email.parser import BytesParser
from email.policy import default

from PIL import Image
from gallery_worker import Gallery

src, dst, photo, result = [uuid.uuid4() for _ in range(4)]
input_image = Image.open(sys.argv[1]).convert("RGB").resize((6000,4000))
buf = io.BytesIO()
exif = Image.Exif()
exif[274] = 6
exif[315] = "private"
input_image.save(buf, "JPEG", quality=96, exif=exif)
row = {"id": str(photo), "status": "READY", "sessionId": str(src)}
uploads = []
finished = []


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data):
        payload = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/api/auth/csrf":
            return self.reply({"headerName": "X-CSRF-TOKEN", "token": "ok"})
        if self.path == f"/api/shoot-sessions/{src}/photos":
            return self.reply({"items": [row]})
        if self.path == f"/api/shoot-sessions/{dst}/photos":
            return self.reply({"items": finished})
        if self.path == f"/api/photos/{photo}/image/original":
            return self.reply(buf.getvalue())
        if self.path == f"/api/photos/{photo}":
            return self.reply(row)
        self.send_error(404)

    def do_POST(self):
        assert self.headers["X-CSRF-TOKEN"] == "ok"
        if self.path == f"/api/shoot-sessions/{dst}/uploads":
            grant = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            assert grant["size"] < 40_000_000
            return self.reply({"photo": {"status": "UPLOADING", "id": str(result)}})
        assert self.path == f"/api/photos/{result}/complete"
        finished.append({"status":"READY", "filename":f"auto-{photo}.jpg"})
        self.reply({})

    def do_PUT(self):
        assert self.path == f"/api/photos/{result}/content"
        assert self.headers["X-CSRF-TOKEN"] == "ok"
        data = self.rfile.read(int(self.headers["Content-Length"]))
        msg = BytesParser(policy=default).parsebytes(b"Content-Type: " + self.headers["Content-Type"].encode() + b"\r\n\r\n" + data)
        uploads.append(msg.get_payload(0).get_payload(decode=True))
        self.reply({})


with HTTPServer(("127.0.0.1", 0), Fixture) as server:
    threading.Thread(target=server.serve_forever, daemon=True).start()
    client = Gallery(f"http://127.0.0.1:{server.server_port}")
    client.process(src, dst)
    client.process(src, dst)
    server.shutdown()
assert len(uploads) == len(finished) == 1
im = Image.open(io.BytesIO(uploads[0]))
im.load()
assert im.format == "JPEG" and im.size == (4000,6000) and not im.getexif()
assert len(uploads[0]) < 40_000_000
print("PASS", im.size, len(uploads[0]), "bytes, no EXIF, one upload in two polls")
