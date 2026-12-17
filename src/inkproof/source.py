"""Bounded local raster input, PDF render and embedded-layer claims."""

from __future__ import annotations

import hashlib
import io
import math
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

MAX_BYTES = 80 * 1024**2
MAX_PAGE_PIXELS = 35_000_000
MAX_PIXELS = 90_000_000
MAX_PAGES = 50
_PDF_LOCK = threading.RLock()


@dataclass
class Page:
    gray: np.ndarray
    index: int
    embedded: list[dict] | None = None

    @property
    def digest(self):
        return hashlib.sha256(self.gray.tobytes()).hexdigest()


def _size(w, h, used):
    if min(w, h) <= 0 or w * h > MAX_PAGE_PIXELS or max(w, h) > 25000 or used + w * h > MAX_PIXELS:
        raise ValueError("Page dimensions exceed limits. Select fewer pages or a lower render DPI.")


def _gray(image):
    image = ImageOps.exif_transpose(image)
    if image.mode in {"RGBA", "LA", "PA"} or "transparency" in image.info:
        rgba = image.convert("RGBA")
        image = Image.alpha_composite(Image.new("RGBA", rgba.size, "white"), rgba)
    return np.array(image.convert("L"), dtype=np.uint8)


def _embedded(page, bitmap):
    import pypdfium2.raw as raw

    mapping = bitmap.get_posconv(page)
    layer = page.get_textpage()
    words = []
    chars = []

    def flush():
        if not chars:
            return
        x0 = min(c[1] for c in chars)
        y0 = min(c[2] for c in chars)
        x1 = max(c[3] for c in chars)
        y1 = max(c[4] for c in chars)
        chars_text = "".join(c[0] for c in chars)
        chars.clear()
        if x1 <= 0 or x0 >= bitmap.width or y1 <= 0 or y0 >= bitmap.height or x1 <= x0 or y1 <= y0:
            return
        pad = max(1, round(0.12 * (y1 - y0)))
        words.append(
            {
                "id": f"pdf-{len(words) + 1}",
                "text": chars_text,
                "box": [
                    max(x0 - pad, 0),
                    max(y0 - pad, 0),
                    min(x1 + pad, bitmap.width),
                    min(y1 + pad, bitmap.height),
                ],
            }
        )

    try:
        count = layer.count_chars()
        if count > 250_000:
            raise ValueError("Very dense PDF layer. Supply explicit word boxes.")
        for i in range(count):
            cp = raw.FPDFText_GetUnicode(layer, i)
            c = chr(cp) if 0 < cp <= 0x10FFFF and not 0xD800 <= cp <= 0xDFFF else " "
            if c.isspace() or ord(c) < 32:
                flush()
                continue
            x_left, b, r, t = layer.get_charbox(i)
            a0, a1 = mapping.to_bitmap(x_left, b), mapping.to_bitmap(r, t)
            x0, x1 = sorted((a0[0], a1[0]))
            y0, y1 = sorted((a0[1], a1[1]))
            if chars:
                _, prev_x, prev_y, prev_r, prev_b = chars[-1]
                height = max(prev_b - prev_y, y1 - y0, 1)
                if (
                    x0 - prev_r > 0.56 * height
                    or x0 < prev_x - 0.15 * height
                    or abs((y1 + y0) - (prev_b + prev_y)) > 1.4 * height
                    or len(chars) >= 96
                ):
                    flush()
            chars.append((c, x0, y0, x1, y1))
        flush()
        return words
    finally:
        layer.close()


def _load_pdf(raw, dpi, embedded, only):
    import pypdfium2 as pdf

    scale = dpi / 72
    pages = []
    used = 0
    # PDFium is process-global and is not thread-safe.
    with _PDF_LOCK:
        with pdf.PdfDocument(raw) as doc:
            for index in _selected(len(doc), only):
                page = doc[index - 1]
                try:
                    w, h = page.get_size()
                    _size(math.ceil(w * scale), math.ceil(h * scale), used)
                    raster = page.render(scale=scale, grayscale=True)
                    try:
                        image = _gray(raster.to_pil())
                        words = _embedded(page, raster) if embedded else None
                        pages.append(Page(image, index, words))
                        used += image.size
                    finally:
                        raster.close()
                finally:
                    page.close()
    return pages


def _selected(n, only):
    if only is not None:
        if (
            not only
            or len(only) > MAX_PAGES
            or any(type(p) is not int or p < 1 or p > n for p in only)
            or len(set(only)) != len(only)
        ):
            raise ValueError("Choose distinct, one-based page numbers within the document")
        return list(only)
    if not 0 < n <= MAX_PAGES:
        raise ValueError(f"Select 1–{MAX_PAGES} pages at a time")
    return range(1, n + 1)


def load(source, *, dpi=180, embedded=False, pages=None):
    """Decode source into upright grayscale pages, raw-byte digest and type."""
    if type(dpi) is not int or not 50 <= dpi <= 600:
        raise ValueError("Render DPI must be an integer from 50 through 600")
    if isinstance(source, np.ndarray):
        if source.ndim != 2 or source.dtype != np.uint8:
            raise ValueError("Supply an H×W uint8 grayscale array")
        _size(source.shape[1], source.shape[0], 0)
        _selected(1, pages)
        im = Page(source.copy(), 1)
        return [im], im.digest, "gray8"
    if isinstance(source, Image.Image):
        _size(*source.size, 0)
        _selected(1, pages)
        im = Page(_gray(source), 1)
        return [im], im.digest, "gray8"
    if isinstance(source, (str, Path)):
        path = Path(source)
        if not path.is_file() or path.stat().st_size > MAX_BYTES:
            raise ValueError("Expected a local file up to 80 MiB")
        with path.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
    elif isinstance(source, bytes):
        raw = source
    else:
        raise TypeError("Expected file path, bytes, Pillow image or uint8 array")
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("Source must be nonempty and at most 80 MiB")
    digest = hashlib.sha256(raw).hexdigest()
    if b"%PDF-" in raw[:512]:
        return _load_pdf(raw, dpi, embedded, pages), digest, "pdf"
    images = []
    used = 0
    try:
        with Image.open(io.BytesIO(raw), formats=["PNG", "JPEG", "TIFF", "WEBP", "BMP"]) as image:
            for index in _selected(getattr(image, "n_frames", 1), pages):
                image.seek(index - 1)
                _size(*image.size, used)
                gray = _gray(image)
                images.append(Page(gray, index))
                used += gray.size
    except (OSError, Image.DecompressionBombError) as e:
        raise ValueError("Unsupported or damaged source. Try PNG, TIFF, JPEG or PDF.") from e
    return images, digest, "image"
