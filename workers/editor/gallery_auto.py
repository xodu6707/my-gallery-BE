"""Gallery-only ComfyUI nodes. No remote inference or executable model code."""
import io
import uuid
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageCms, ImageFilter, ImageOps
from scipy.ndimage import gaussian_filter
import folder_paths
import nodes


class GalleryJPEG(nodes.LoadImage):
    CATEGORY = "Gallery"
    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "read"

    def read(self, image):
        with Image.open(folder_paths.get_annotated_filepath(image), formats=["JPEG"]) as src:
            if src.width * src.height > 100_000_000:
                raise ValueError("Pixel limit")
            im = ImageOps.exif_transpose(src)
            if profile := im.info.get("icc_profile"):
                im = ImageCms.profileToProfile(im, io.BytesIO(profile), "sRGB", outputMode="RGB")
            im = im.convert("RGB")
            im.thumbnail((7680, 7680), Image.Resampling.LANCZOS)
            return (torch.from_numpy(np.asarray(im, dtype=np.float32) / 255)[None],)


@lru_cache(maxsize=1)
def model():
    from transformers import AutoModelForDepthEstimation
    path = Path(folder_paths.models_dir) / "gallery-depth"
    return AutoModelForDepthEstimation.from_pretrained(
        path, local_files_only=True, use_safetensors=True
    ).eval().to("cuda" if torch.cuda.is_available() else "cpu")


@torch.inference_mode()
def depth(im):
    net = model()
    scale = min(518 / min(im.size), 896 / max(im.size))
    size = tuple(max(56, round(d * scale / 14) * 14) for d in im.size)
    x = np.asarray(im.resize(size, Image.Resampling.BICUBIC), dtype=np.float32) / 255
    x = (x - np.float32([.485, .456, .406])) / np.float32([.229, .224, .225])
    return net(pixel_values=torch.from_numpy(x).permute(2, 0, 1)[None].to(net.device)).predicted_depth[0].cpu().numpy()


def develop(im, intensity):
    sample = im.copy()
    sample.thumbnail((512, 512))
    rgb = np.asarray(sample, dtype=np.float32) / 255
    lum = rgb @ np.float32([.213, .715, .072])
    low, mid, high = np.percentile(lum, [2, 50, 98])
    ev = np.clip(2.2 * np.log2(.46 / max(.04, mid)), -.38, .62)
    ev *= intensity * (0.55 if high > .96 and ev > 0 else 1)
    neutral = rgb[(np.ptp(rgb, axis=2) < .075) & (lum > .25) & (lum < .85)]
    gain = np.ones(3)
    if len(neutral) > lum.size * .03:
        avg = neutral.mean(axis=0)
        gain += intensity * np.clip((avg.mean() / avg - 1) * .45, -.035, .035)
    contrast = 1 + intensity * np.clip((.84 - high + low) * .17, -.02, .09)
    ramp = np.arange(256) / 255
    linear = np.where(ramp <= .04045, ramp / 12.92, ((ramp + .055) / 1.055)**2.4)
    tables = []
    for g in gain:
        factor = 2**ev * g
        y = linear * factor / (1 + linear * (factor - 1))
        y = np.where(y <= .0031308, 12.92*y, 1.055*y**(1/2.4)-.055)
        y += (contrast - 1) * (y - .45) * 4*y*(1-y)
        tables.extend(np.rint(y.clip(0, 1)*255).astype(int).tolist())
    from PIL import ImageEnhance
    out = ImageEnhance.Color(im.point(tables)).enhance(1 + .035 * intensity)
    return out.filter(ImageFilter.UnsharpMask(1.2, round(35 * intensity), 4))


def defocus(im, strength):
    if not strength:
        return im
    small = im.copy()
    small.thumbnail((1600, 1600))
    d = depth(small)
    lo, hi = np.percentile(d, [3, 97])
    if hi - lo < max(1e-5, hi * .18):
        return im
    d = np.clip((d-lo)/(hi-lo), 0, 1)
    h, w = d.shape
    focus = np.percentile(d[h//5:4*h//5, w//5:4*w//5], 72)
    if focus < .5:
        return im
    # Use only background samples in the blur to avoid bleeding foreground colours.
    mask = np.clip((focus - d - .16) / .36, 0, 1).astype(np.float32)
    mask = np.asarray(Image.fromarray(mask).resize(small.size, Image.Resampling.BILINEAR))
    sigma = max(.6, max(small.size) * strength / 200)
    weights = gaussian_filter(mask, sigma)
    pixels = np.asarray(small, dtype=np.float32)
    bg = np.stack([gaussian_filter(channel * mask, sigma) / np.maximum(weights, 1e-6)
                   for channel in pixels.transpose(2, 0, 1)], axis=-1)
    blend = mask**2 * (3-2*mask) * np.minimum(weights*5, 1) * min(1, strength*1.6)
    alpha = Image.fromarray(np.uint8(255*blend)).resize(im.size, Image.Resampling.BILINEAR)
    return Image.composite(Image.fromarray(np.uint8(bg.clip(0,255))).resize(im.size), im, alpha)


def encode(im, limit=40_000_000):
    im.info.clear()
    while True:
        for quality in (93, 90, 87, 84, 80):
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=quality, subsampling=2, optimize=True)
            if buf.tell() < limit:
                return buf.getvalue()
        if min(im.size) <= 1:
            raise ValueError("Size limit")
        im = im.resize(tuple(max(1, int(v*.9)) for v in im.size), Image.Resampling.LANCZOS)


class GalleryAuto:
    CATEGORY = "Gallery"
    OUTPUT_NODE = True
    RETURN_TYPES = ()
    FUNCTION = "render"

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"image": ("IMAGE",),
            "correction": ("FLOAT", {"default": 1., "min": 0., "max": 1.5, "step": .05}),
            "bokeh": ("FLOAT", {"default": .7, "min": 0., "max": 1.5, "step": .05})}}

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def render(self, image, correction, bokeh):
        im = Image.fromarray(np.uint8(np.rint(image[0].cpu().numpy()*255).clip(0,255)))
        data = encode(defocus(develop(im, correction), bokeh))
        folder = Path(folder_paths.get_output_directory()) / "GalleryAuto"
        folder.mkdir(exist_ok=True)
        name = uuid.uuid4().hex + ".jpg"
        (folder / name).write_bytes(data)
        return {"ui": {"images": [{"filename": name, "subfolder": "GalleryAuto", "type": "output"}]}}


NODE_CLASS_MAPPINGS = {"GalleryJPEG": GalleryJPEG, "GalleryAuto": GalleryAuto}
NODE_DISPLAY_NAME_MAPPINGS = {"GalleryJPEG": "Gallery · JPEG → sRGB", "GalleryAuto": "Gallery · Auto Tone + AI Bokeh → JPEG"}
