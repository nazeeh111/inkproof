"""Separate the effect of changing a rectangle from that of revealing its margins.

Five local PP-OCRv6 evaluations provide a sensitivity check. A separate
geometric test sees no OCR or count. Do not treat correlated readings as
independent votes or change the original claim automatically.
"""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from .aperture import aperture_test
from .conditional import greedy
from .ctc_window import window_mass, window_profile
from .portable import PortablePPReader
from .reader import _local_cpu
from .source import load


def variants(gray, inner):
    """Produce T, B, L, R, LR in a fixed order without erasing the original."""
    left, _, right, _ = inner
    yield "original", gray[:, left:right]
    for key, show_left, show_right in [
        ("paper", False, False),
        ("left", True, False),
        ("right", False, True),
        ("wide", True, True),
    ]:
        view = gray.copy()
        if not show_left:
            view[:, :left] = 255
        if not show_right:
            view[:, right:] = 255
        yield key, view


def frame_cuts(inner, width, steps):
    """Map the box edges to a uniform temporal grid over the padded tensor.

    This is a positioning hypothesis. Neither an attention mask nor a
    receptive-field boundary is known from a predicted CTC token.
    """
    x, _, r, h = inner
    scaled = (48 * width + h - 1) // h
    padded = max(320, scaled)

    def before(edge):
        return sum((2 * i + 1) * padded * width < 2 * steps * edge * scaled for i in range(steps))

    return before(x), before(r) if r < width else steps


def _target(frames):
    ids = frames.argmax(1)
    return ids[(ids != 0) & np.r_[True, ids[1:] != ids[:-1]]].tolist()


def _support(data, labels, cuts):
    if not labels or len(labels) > 32:
        return None
    if cuts is None:
        value = window_mass(data, labels, 0, len(data))
        return {"literal": value}
    return window_profile(data, labels, *cuts)


def compare_views(gray, inner, reader, claim=None):
    """Read all five crops, scoring a single frozen sequence in every view."""
    if not isinstance(gray, np.ndarray) or gray.ndim != 2 or gray.dtype != np.uint8:
        raise ValueError("Supply an upright 2-D grayscale uint8 array")
    geometry = aperture_test(gray, inner)
    if claim is not None:
        if not isinstance(claim, str) or not 1 <= len(claim) <= 32:
            raise ValueError("Supply a literal reading of 1–32 characters")
        if any(reader.alphabet.count(c) != 1 for c in set(claim)):
            raise ValueError("Use a unique model label for each character")
        labels = [reader.alphabet.index(c) for c in claim]
    views = {}
    for name, image in variants(gray, inner):
        raw = Image.fromarray(image).convert("RGB")
        data = reader.infer(raw)
        ocr = greedy(data, reader.alphabet)
        if name == "original" and claim is None:
            labels = _target(data)
            claim = ocr["text"]
        cuts = None if name == "original" else frame_cuts(inner, gray.shape[1], len(data))
        views[name] = dict(
            sha256=sha256(image.tobytes()).hexdigest(),
            size=list(raw.size),
            frames=len(data),
            cuts=list(cuts) if cuts is not None else None,
            greedy=ocr,
            support=_support(data, labels, cuts),
        )
    text = {k: v["greedy"]["text"] for k, v in views.items()}
    matches = {k: v == claim for k, v in text.items()}
    sides = []
    if text["paper"] != text["wide"]:
        sides = [s for s in ("left", "right") if text[s] == text["wide"]]
        if not sides:
            sides = ["both"]
    return dict(
        schema="inkproof.aperture-reader/1",
        claim=claim,
        classes=labels,
        geometry=geometry,
        views=views,
        matches=matches,
        changed_on_padding=text["original"] != text["paper"],
        sufficient_margins=sides,
        disagreement=len(set(text.values())) > 1,
        caveat="Five views share one reader. Geometry does not read digits. Check the source before changing the field.",
    )


def source_context(source, box, *, page=1, dpi=180):
    """Return the expanded horizontal context and provenance of both boxes."""
    if not isinstance(box, (list, tuple)) or len(box) != 4 or any(type(x) is not int for x in box):
        raise ValueError("Supply four integer coordinates")
    pages, digest, kind = load(source, pages=[page], dpi=dpi, embedded=False)
    im = pages[0]
    h, w = im.gray.shape
    left, y, right, bottom = box
    if not (0 <= left < right <= w and 0 <= y < bottom <= h):
        raise ValueError("Crop outside the selected page")
    step = (bottom - y) // 2
    start = max(0, left - step)
    end = min(w, right + step)
    gray = im.gray[y:bottom, start:end]
    inner = [left - start, 0, right - start, bottom - y]
    origin = dict(
        box=list(box),
        context_box=[start, y, end, bottom],
        page=page,
        dpi=dpi,
        file_sha256=digest,
        page_sha256=im.digest,
        kind=kind,
    )
    return gray, inner, origin


class ApertureReader:
    """Local five-view OCR diagnostic using the optional reader extra.

    Reuse an instance. The sequence defaults to the original greedy read,
    before inspecting its surroundings. A supplied claim must refer to
    unambiguous model labels. No field count is passed to the decoder.
    """

    def __init__(self, models: str | Path):
        with _local_cpu():
            try:
                self._reader = PortablePPReader(Path(models))
            except ModuleNotFoundError as exc:
                if exc.name != "onnxruntime":
                    raise
                raise RuntimeError("ApertureReader requires onnxruntime") from exc

    def read(self, source, box, *, page=1, dpi=180, claim=None):
        gray, inner, origin = source_context(source, box, page=page, dpi=dpi)
        with _local_cpu():
            result = compare_views(gray, inner, self._reader, claim)
        return {**result, "origin": origin, "settings": dict(self._reader.settings)}
