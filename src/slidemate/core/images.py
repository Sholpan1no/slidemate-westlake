"""Image validation and re-encoding for vision prompts (Pillow only)."""
import base64
import binascii
import hashlib
import io
import re
import warnings

from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .errors import InputError
from .types import ImageRef

MAX_IMAGE_BYTES = 1024 * 1024
MAX_IMAGE_PX = 2048
_DATA_URL = re.compile(r'data:(image/(?:png|jpeg|webp));base64,([A-Za-z0-9+/=]+)')
_FORMATS = {'image/png': 'PNG', 'image/jpeg': 'JPEG', 'image/webp': 'WEBP'}
_MIMES = {v: k for k, v in _FORMATS.items()}


def validate_image_data_url(data_url, *, max_bytes=MAX_IMAGE_BYTES, max_px=MAX_IMAGE_PX):
    """Accept a PNG/JPEG/WebP base64 data URL that decodes to one still image within bounds."""
    if not isinstance(data_url, str) or len(data_url) > 4 * ((max_bytes + 2) // 3) + 64:
        raise InputError('Image exceeds the size limit')
    match = _DATA_URL.fullmatch(data_url)
    if not match:
        raise InputError('Only PNG, JPEG or WebP base64 images are accepted')
    try:
        raw = base64.b64decode(match[2], validate=True)
        if not raw or len(raw) > max_bytes:
            raise InputError('Image exceeds the size limit')
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(raw)) as picture:
                if picture.format != _FORMATS[match[1]] or max(picture.size) > max_px or getattr(picture, 'n_frames', 1) != 1:
                    raise InputError('Image format mismatch, animation, or oversized dimensions')
                width, height = picture.size
                picture.verify()
            with Image.open(io.BytesIO(raw)) as picture:
                picture.load()
    except (binascii.Error, OSError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise InputError('Image is corrupt or cannot be decoded') from exc
    return ImageRef.from_bytes(raw, match[1], width, height)


def encode_jpeg(source, *, max_px=MAX_IMAGE_PX, max_bytes=MAX_IMAGE_BYTES, quality=85, fallback_quality=55):
    """Re-encode an image (path or bytes) as a bounded JPEG for a vision prompt."""
    opened = Image.open(io.BytesIO(source) if isinstance(source, (bytes, bytearray)) else source)
    with opened as picture:
        picture = picture.convert('RGB')
        picture.thumbnail((max_px, max_px))
        for q in (quality, fallback_quality):
            output = io.BytesIO()
            picture.save(output, format='JPEG', quality=q)
            if len(output.getvalue()) <= max_bytes:
                break
        return ImageRef.from_bytes(output.getvalue(), 'image/jpeg', *picture.size)


def load_image(path):
    """An ImageRef for an ingested page image on disk (bytes are read lazily)."""
    raw = Path(path).read_bytes()
    with Image.open(io.BytesIO(raw)) as picture:
        mime = _MIMES.get(picture.format, 'application/octet-stream')
        width, height = picture.size
    return ImageRef(hashlib.sha256(raw).hexdigest(), mime, width, height, str(path))
