"""Optional, local PP-OCRv6 separator reader. Independent of the audit engine."""

from __future__ import annotations

import math
import os
import threading
from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import cv2
from PIL import Image

from . import conditional
from .source import load

_NATIVE_LOCK = threading.RLock()
_CAVEAT = (
    "Mass is conditional on the supplied digit count and allowed punctuation. "
    "It is uncalibrated. Agreement with another PP-OCRv6 reading is circular evidence. "
    "Check the source pixels before accepting a reading."
)


@contextmanager
def _local_cpu():
    # OpenCV's thread count is process-wide. Serialize reader calls and restore
    # the host's setting even when model initialization or inference fails.
    with _NATIVE_LOCK:
        threads = cv2.getNumThreads()
        previous = os.environ.get("ORT_DISABLE_TELEMETRY")
        try:
            # Set before the optional native runtime is imported. The frozen
            # PPReader also disables events and sets both ONNX thread pools to 1.
            os.environ["ORT_DISABLE_TELEMETRY"] = "1"
            # Disable parallel regions. On the macOS GCD build, asking for
            # one thread still reports all logical cores.
            cv2.setNumThreads(0)
            yield
        finally:
            if previous is None:
                os.environ.pop("ORT_DISABLE_TELEMETRY", None)
            else:
                os.environ["ORT_DISABLE_TELEMETRY"] = previous
            cv2.setNumThreads(0 if threads == 1 else threads)


def _floor(value, name):
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be a number between 0 and 1")
    return float(value)


def _distribution(log_mass):
    observed = [x for x in log_mass if x is not None]
    if not observed:
        return None, None
    peak = max(observed)
    weights = [0.0 if x is None else math.exp(x - peak) for x in log_mass]
    total = math.fsum(weights)
    return [v / total for v in weights], peak + math.log(total)


class SeparatorReader:
    """Reuse one pinned PP-OCRv6 small model for numeric fields of known length.

    Pass the local model directory or its PP-OCRv6_rec_small.onnx file.
    The native resizer matches the original studies. Pass resize="portable"
    for integer bilinear resampling independent of the OpenCV build.
    The optional mass floors are caller policies, with no fitted defaults.
    The model's strict winner remains available as top_slot on abstention.
    """

    def __init__(
        self,
        models: str | Path,
        *,
        min_top_mass: float = 0.0,
        min_grammar_mass: float = 0.0,
        resize: str = "native",
    ):
        if resize not in ("native", "portable"):
            raise ValueError("resize must be native or portable")
        self._top = _floor(min_top_mass, "min_top_mass")
        self._grammar = _floor(min_grammar_mass, "min_grammar_mass")
        path = Path(models)
        if path.is_file():
            if path.name != conditional.MODEL:
                raise ValueError(f"Expected a directory or {conditional.MODEL}")
            path = path.parent
        # The frozen constructor checks the model's SHA-256 before asking
        # ONNX Runtime to load it. No downloads, fallback models or caches.
        with _local_cpu():
            try:
                if resize == "portable":
                    from .portable import PortablePPReader

                    self._reader = PortablePPReader(path)
                else:
                    self._reader = conditional.PPReader(path)
            except ModuleNotFoundError as exc:
                if exc.name != "onnxruntime":
                    raise
                raise RuntimeError(
                    "SeparatorReader requires the optional onnxruntime package"
                ) from exc

    def read(self, source, n_digits: int, *, box=None, page: int = 1, dpi: int = 180) -> dict:
        """Read a crop or a half-open box on a one-based upright grayscale page.

        Supply 2–6 ASCII digits, counting leading zeros. Slot 0 is unmarked.
        Slot k places one mark after digit k. A null slot withholds a suggestion.
        Greedy text never influences the decision. No transcription is supplied.
        """
        if type(n_digits) is not int or not 2 <= n_digits <= 6:
            raise ValueError("Supply an integer count of 2–6 digits")
        pages, digest, kind = load(source, pages=[page], dpi=dpi, embedded=False)
        image = pages[0]
        height, width = image.gray.shape
        if box is None:
            box = (0, 0, width, height)
        if (
            not isinstance(box, (tuple, list))
            or len(box) != 4
            or any(type(x) is not int for x in box)
        ):
            raise ValueError("Specify four integer coordinates")
        x, y, right, bottom = box
        if not (0 <= x < right <= width and 0 <= y < bottom <= height):
            raise ValueError("Crop is outside this page")
        gray = image.gray[y:bottom, x:right]
        crop = Image.fromarray(gray).convert("RGB")
        with _local_cpu():
            raw = self._reader.read(crop, n_digits)

        masses, evidence = _distribution(raw["log_mass"])
        reason = "unique_top"
        if evidence is None:
            reason = "zero_grammar_mass"
        elif raw["slot"] is None:
            reason = "tie"
        elif gray.min() == gray.max():
            reason = "no_contrast"
        elif self._grammar and evidence < math.log(self._grammar):
            reason = "below_grammar_mass"
        elif raw["top_mass"] < self._top:
            reason = "below_top_mass"
        enough = reason == "unique_top"
        return {
            **raw,
            "schema": "inkproof.reader/1",
            "n_digits": n_digits,
            "status": "suggested" if enough else "insufficient",
            "reason": reason,
            "slot": raw["slot"] if enough else None,
            "top_slot": raw["slot"],
            "slot_mass": masses,
            "grammar_log_mass": evidence,
            "min_top_mass": self._top,
            "min_grammar_mass": self._grammar,
            "caveat": _CAVEAT,
            "settings": deepcopy(raw["settings"]),
            "size": list(crop.size),
            "sha256": sha256(gray.tobytes()).hexdigest(),
            "origin": {
                "box": list(box),
                "page": page,
                "dpi": dpi,
                "kind": kind,
                "file_sha256": digest,
                "page_sha256": image.digest,
            },
        }
