"""Exact, replayable comparisons for *fixed* raster hypotheses.

Intensities are ordinary 8-bit luminance, black=0. A positive gap favors B.
This certificate concerns this pair of arrays, never a re-run of the detector.
"""

from __future__ import annotations

from base64 import b64decode, b64encode
from hashlib import sha256

import numpy as np

MAX_WITNESS_PIXELS = 1_000_000


def _planes(source, a, b):
    if not all(isinstance(x, np.ndarray) and x.dtype == np.uint8 for x in (source, a, b)):
        raise ValueError("Expected three uint8 arrays")
    if (
        source.ndim != 2
        or source.shape != a.shape
        or a.shape != b.shape
        or not 0 < source.size <= MAX_WITNESS_PIXELS
    ):
        raise ValueError("Witness planes must have equal, nonempty, bounded H×W dimensions")
    return (x.astype(np.int64) for x in (source, a, b))


def contributions(source: np.ndarray, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Per-pixel (source−A)² − (source−B)² in source coordinates."""
    x, left, right = _planes(source, a, b)
    return (x - left) ** 2 - (x - right) ** 2


def _patch(capacity: np.ndarray, gap: int) -> dict:
    """Smallest axis-aligned square that can erase the strict preference.

    A square may extend past a short side of the crop. Outside it contributes
    zero. Nonnegative capacity means a full overlap is always optimal.
    """
    h, w = capacity.shape
    integral = np.pad(capacity.cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def best(side):
        y, x = min(side, h), min(side, w)
        totals = integral[y:, x:] + integral[:-y, :-x] - integral[y:, :-x] - integral[:-y, x:]
        index = int(totals.argmax())
        row, col = divmod(index, totals.shape[1])
        return int(totals[row, col]), [col, row, col + x, row + y]

    lo, hi = 1, max(h, w)
    while lo < hi:
        mid = (lo + hi) // 2
        if best(mid)[0] >= gap:
            hi = mid
        else:
            lo = mid + 1
    amount, region = best(lo)
    return {"side": lo, "intersection": region, "capacity": amount}


def measure(source: np.ndarray, a: np.ndarray, b: np.ndarray) -> dict:
    """Return integer losses and exact sparse and contiguous sensitivity.

    For a strict preference, let c_i be the most an arbitrary replacement
    of x_i in [0,255] can reduce its signed gap. The gap is affine in x,
    so one endpoint attains it. The largest k capacities are jointly
    attainable. Pinning pixels has a dual: the unpinned capacity must be
    strictly smaller than the gap. Integer arithmetic also handles ties.
    """
    x, left, right = _planes(source, a, b)
    da, db = (x - left) ** 2, (x - right) ** 2
    delta = da - db
    signed = int(delta.sum())
    result = {
        "loss_a": int(da.sum()),
        "loss_b": int(db.sum()),
        "gap": signed,
        "separation": int(((left - right) ** 2).sum()),
        "favor_a": int((delta < 0).sum()),
        "favor_b": int((delta > 0).sum()),
        "flip_pixels": 0,
        "pin_pixels": 0,
        "flip_patch": None,
        "strongest": None,
    }
    if not signed:
        return result
    gap = abs(signed)
    slope = 2 * (right - left) * (1 if signed > 0 else -1)
    capacity = np.maximum(slope * x, slope * (x - 255))
    cumulative = np.sort(capacity.ravel())[::-1].cumsum()
    result["flip_pixels"] = int(np.searchsorted(cumulative, gap)) + 1
    result["pin_pixels"] = int(np.searchsorted(cumulative, cumulative[-1] - gap, side="right")) + 1
    result["flip_patch"] = _patch(capacity, gap)
    row, col = divmod(int(capacity.argmax()), x.shape[1])
    result["strongest"] = {
        "xy": [col, row],
        "observed": int(x[row, col]),
        "replacement": 0 if slope[row, col] > 0 else 255,
        "capacity": int(capacity[row, col]),
    }
    return result


def make_witness(source: np.ndarray, a: np.ndarray, b: np.ndarray, *, box, labels) -> dict:
    """Seal a small, independently checkable raster comparison."""
    stats = measure(source, a, b)
    x0, y0, x1, y1 = box
    if min(x0, y0) < 0 or source.shape != (y1 - y0, x1 - x0):
        raise ValueError("Source box and witness dimensions disagree")
    if len(labels) != 2 or not all(isinstance(label, str) for label in labels):
        raise ValueError("Two literal readings required")
    return {
        "schema": "inkproof.witness/1",
        "box": list(map(int, box)),
        "labels": list(labels),
        "source_sha256": sha256(source.tobytes()).hexdigest(),
        "planes": [b64encode(arr.tobytes()).decode("ascii") for arr in (source, a, b)],
        "metrics": stats,
    }


def replay(witness: dict, page: np.ndarray | None = None) -> dict:
    """Check the arithmetic and, when supplied, the pixels of an external page.

    Matching the receipt to a page does not authenticate the page or prove
    how the two hypotheses were built. Re-run verification to check that.
    """
    try:
        if witness["schema"] != "inkproof.witness/1":
            raise ValueError("Unknown witness version")
        box = witness["box"]
        x0, y0, x1, y1 = box
        if not all(type(t) is int for t in box) or not (0 <= x0 < x1 and 0 <= y0 < y1):
            raise ValueError("Invalid witness coordinates")
        shape = y1 - y0, x1 - x0
        size = shape[0] * shape[1]
        planes = witness["planes"]
        if (
            len(planes) != 3
            or size > MAX_WITNESS_PIXELS
            or any(not isinstance(p, str) or len(p) != 4 * ((size + 2) // 3) for p in planes)
        ):
            raise ValueError("Invalid witness dimensions")
        arrays = [
            np.frombuffer(b64decode(value, validate=True), dtype=np.uint8).reshape(shape)
            for value in planes
        ]
        if page is not None and not np.array_equal(arrays[0], page[y0:y1, x0:x1]):
            raise ValueError("Witness source differs from the supplied page")
        regenerated = make_witness(*arrays, box=box, labels=witness["labels"])
        if witness != regenerated:
            raise ValueError("Witness content or metrics do not match")
        return regenerated["metrics"]
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError("Malformed witness") from exc
