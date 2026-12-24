"""Decode one bounded Sony ARW in a short-lived process. No metadata in the JPEG."""
import io
import sys
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / '.smoke/raw-libs'))
import rawpy


def develop(data):
    if not 1024 <= len(data) <= 52_428_800 or not data.startswith(b'II*\0'):
        raise ValueError('Not a Sony ARW')
    info = Image.Exif()
    info.load(data[:65536])
    if info.get(271) != 'SONY' or not info.get(272):
        raise ValueError('Expected Sony camera metadata')
    with rawpy.imread(io.BytesIO(data)) as raw:
        s = raw.sizes
        if not 0 < s.raw_width * s.raw_height <= 100_000_000:
            raise ValueError('Pixel limit exceeded')
        image = Image.fromarray(raw.postprocess(use_camera_wb=True, output_color=rawpy.ColorSpace.sRGB,
                                               output_bps=8, user_flip=0))
        x, y = s.crop_left_margin - s.left_margin, s.crop_top_margin - s.top_margin
        if (x >= 0 and y >= 0 and 0 < s.crop_width <= image.width - x and
                0 < s.crop_height <= image.height - y):
            image = image.crop((x, y, x + s.crop_width, y + s.crop_height))
        rotation = {3: Image.Transpose.ROTATE_180, 5: Image.Transpose.ROTATE_90,
                    6: Image.Transpose.ROTATE_270}.get(s.flip)
        if rotation is not None:
            image = image.transpose(rotation)
    image.thumbnail((7680, 7680), Image.Resampling.LANCZOS)
    while True:
        for quality in [95, 92, 88, 84, 80]:
            out = io.BytesIO()
            image.save(out, format='JPEG', quality=quality, optimize=True)
            if out.tell() < 40_000_000:
                return out.getvalue()
        image = image.resize((int(image.width * .9), int(image.height * .9)), Image.Resampling.LANCZOS)


if __name__ == '__main__':
    sys.stdout.buffer.write(develop(sys.stdin.buffer.read(52_428_801)))
