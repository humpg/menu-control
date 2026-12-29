"""Image uploads. Every upload is decoded and re-encoded by Pillow, so what
is stored and served is always a plain JPEG or PNG the server made itself:
no scripts in SVGs, no polyglot files, no EXIF location data."""
import io
import os
import secrets

from fastapi import HTTPException
from PIL import Image, ImageOps

from app.db import DATA_DIR

MEDIA_DIR = os.path.join(DATA_DIR, "media")
MAX_UPLOAD_BYTES = 12 * 1024 * 1024
MAX_PIXELS = 40_000_000      # refuse decompression bombs before decoding
MAX_EDGE = 2560              # bigger than any TV needs

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def media_path(filename: str) -> str:
    return os.path.join(MEDIA_DIR, filename)


def store_image(raw: bytes) -> tuple[str, int, int, int]:
    """Validate and re-encode an uploaded image. Returns (filename, width,
    height, bytes). Raises 400 with a plain-language reason otherwise."""
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(400, "That image is too large. Use one under 12 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            if probe.format not in ("JPEG", "PNG", "WEBP", "GIF"):
                raise HTTPException(400, "Use a JPEG, PNG, WebP or GIF image.")
            w, h = probe.size
            if w * h > MAX_PIXELS:
                raise HTTPException(400, "That image has too many pixels.")
            probe.verify()
        with Image.open(io.BytesIO(raw)) as img:
            img.seek(0)
            img = ImageOps.exif_transpose(img)
            img.thumbnail((MAX_EDGE, MAX_EDGE))
            has_alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
            img = img.convert("RGBA" if has_alpha else "RGB")
            out = io.BytesIO()
            if has_alpha:
                img.save(out, "PNG", optimize=True)
                ext = "png"
            else:
                img.save(out, "JPEG", quality=85, optimize=True, progressive=True)
                ext = "jpg"
            width, height = img.size
    except HTTPException:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(400, "That image has too many pixels.")
    except Exception:
        raise HTTPException(400, "That file isn't an image we can read.")

    os.makedirs(MEDIA_DIR, exist_ok=True)
    filename = f"{secrets.token_urlsafe(16)}.{ext}"
    data = out.getvalue()
    with open(media_path(filename), "wb") as f:
        f.write(data)
    return filename, width, height, len(data)


MAX_VIDEO_BYTES = 60 * 1024 * 1024
MAX_STORE_BYTES = 500 * 1024 * 1024        # all of one shop's uploads together
_MP4_BRANDS = {b"isom", b"iso2", b"iso4", b"iso5", b"iso6", b"mp41", b"mp42", b"avc1", b"M4V ", b"dash", b"msnv"}


def store_video(raw: bytes) -> tuple[str, int]:
    """Keep an MP4 as uploaded (there's no transcoder on the server). It
    must start like an MP4 file; it's served as video/mp4 with nosniff, so
    a browser won't treat it as anything else. Returns (filename, bytes)."""
    if len(raw) > MAX_VIDEO_BYTES:
        raise HTTPException(400, "That video is too large. Use one under 60 MB, or a shorter clip.")
    if len(raw) < 12 or raw[4:8] != b"ftyp" or raw[8:12] not in _MP4_BRANDS:
        raise HTTPException(400, "Use an MP4 video (H.264). Phones, Canva and most editors can save one.")
    os.makedirs(MEDIA_DIR, exist_ok=True)
    filename = f"{secrets.token_urlsafe(16)}.mp4"
    with open(media_path(filename), "wb") as f:
        f.write(raw)
    return filename, len(raw)


def remove_file(filename: str):
    try:
        os.remove(media_path(filename))
    except FileNotFoundError:
        pass
