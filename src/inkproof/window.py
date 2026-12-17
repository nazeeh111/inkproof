"""Sufficient rectangles for a *fixed* comparison, including shared blends.

The engine is never rerun here. A certificate bounds the difference of
squared pixel losses, not transcription correctness. See docs/research/window.md.
"""

from __future__ import annotations

import base64
import hashlib
from itertools import combinations_with_replacement

import numpy as np

from .witness import replay

VIEWS = ("nominal", "shift(0.5,0)", "shift(-0.5,0)", "shift(0,0.5)", "shift(0,-0.5)", "blur(0.65)")
PAIRS = tuple(combinations_with_replacement(range(len(VIEWS)), 2))
DIAGONAL = tuple(k for k, (j, t) in enumerate(PAIRS) if j == t)
MAX_SIDE = 512
MAX_AREA = 16384


def _views(raw, paper, rounding):
    """Match the byte-valued half-shifts and fixed 3x3 blur of comparison.py."""
    im = raw.astype(np.int64)
    pad = np.pad(im, 1, constant_values=paper)
    around = (pad[1:-1, :-2], pad[1:-1, 2:], pad[:-2, 1:-1], pad[2:, 1:-1])
    edge = np.pad(im, 1, mode="reflect")
    row = 49 * (edge[:, 2:] + edge[:, :-2]) + 158 * edge[:, 1:-1]
    blur = (49 * (row[2:] + row[:-2]) + 158 * row[1:-1] + 32768) // 65536

    def midpoint(adj):
        total = im + adj
        if rounding == "half_even":
            return (total + (total // 2) % 2) // 2
        if rounding == "half_up":
            return (total + 1) // 2
        raise ValueError("Unknown rounding convention")

    return np.stack([im, *(midpoint(adj) for adj in around), blur])


def _minimum(table, limits):
    """Search a monotone staircase of dimensions using summed-area tables.

    table[j,y,x] is the extra guaranteed gap in row j if pixel (x,y) is
    revealed. Values are nonnegative. At any height, increasing width cannot
    hurt. The least feasible width never increases with height. Thus at most
    H+W successful shrinks and unsuccessful height probes are required,
    plus one feasibility check per new height. Each check tests all origins.
    """
    _, h, w = table.shape
    summed = np.pad(table.cumsum(1, dtype=np.int64).cumsum(2), ((0, 0), (1, 0), (1, 0)))
    target = limits[:, None, None]

    def first(rows, cols):
        values = summed[:, rows:, cols:] - summed[:, :-rows, cols:]
        values += summed[:, :-rows, :-cols] - summed[:, rows:, :-cols]
        possible = np.all(values > target, axis=0)
        if not possible.any():
            return None
        return divmod(int(np.argmax(possible)), possible.shape[1])

    if np.any(summed[:, -1, -1] <= limits):
        return None
    best = None
    width = w
    for height in range(1, h + 1):
        if best and height > best[0]:
            break
        place = first(height, width)
        if place is None:
            continue
        while width > 1:
            narrower = first(height, width - 1)
            if narrower is None:
                break
            place = narrower
            width -= 1
        y, x = place
        candidate = (width * height, y, x, height, width)
        if best is None or candidate < best:
            best = candidate
    if best is None:
        return None
    _, y, x, height, width = best
    return (x, y, x + width, y + height)


def _encode(plane):
    return base64.b64encode(plane.astype(np.uint8).tobytes()).decode("ascii")


def _area(box):
    return (box[2] - box[0]) * (box[3] - box[1]) if box else None


class _Bounds:
    """The 21 affine coefficient tests for an ordered pair of render banks."""

    def __init__(self, receipt, paper, direction, tolerance, rounding="half_even"):
        x0, y0, r, b = receipt["box"]
        self.offset = (x0, y0, x0, y0)
        self.x, a, b_plane = (
            np.frombuffer(base64.b64decode(s, validate=True), dtype=np.uint8)
            .reshape((b - y0, r - x0))
            .astype(np.int64)
            for s in receipt["planes"]
        )
        self.rounding = rounding
        self.a = _views(a, paper, rounding)
        self.b = _views(b_plane, paper, rounding)
        self.direction = direction
        j, k = np.asarray(PAIRS).T
        # sign * ((z-Aj)(z-Ak) - (z-Bj)(z-Bk)) = intercept + slope*z.
        self.slope = direction * (self.b[j] + self.b[k] - self.a[j] - self.a[k])
        intercept = direction * (self.a[j] * self.a[k] - self.b[j] * self.b[k])
        endpoint = np.minimum(0, 255 * self.slope)
        self.limits = -(intercept + endpoint).sum((1, 2))
        self.low = np.maximum(0, self.x - tolerance)
        self.high = np.minimum(255, self.x + tolerance)
        inside = np.where(self.slope >= 0, self.low, self.high)
        self.gain = self.slope * inside - endpoint
        self.raw = intercept[0] + self.slope[0] * self.x

    def verify_views(self, gaps):
        actual = ((self.x - self.a) ** 2 - (self.x - self.b) ** 2).sum((1, 2))
        return dict(zip(VIEWS, actual.tolist(), strict=True)) == gaps

    def minimum(self, rows=None):
        if rows is None:
            return _minimum(self.gain, self.limits)
        return _minimum(self.gain[list(rows)], self.limits[list(rows)])

    def gaps(self, region):
        x, y, r, b = region
        return (self.gain[:, y:b, x:r].sum((1, 2)) - self.limits).tolist()

    def absolute(self, rect):
        if rect is None:
            return None
        return [v + shift for v, shift in zip(rect, self.offset, strict=True)]

    def heatmap(self):
        # Cover the first 90% of absolute nominal contributions.
        strength = np.abs(self.raw.ravel())
        order = np.argsort(-strength, kind="stable")
        goal = (9 * strength.sum() + 9) // 10
        count = np.searchsorted(strength[order].cumsum(), goal) + 1
        y, x = np.unravel_index(order[:count], self.x.shape)
        return int(x.min()), int(y.min()), int(x.max() + 1), int(y.max() + 1)

    def describe(self, rect):
        if rect is None:
            return None
        scores = self.gaps(rect)
        return {
            "window": self.absolute(rect),
            "area": _area(rect),
            "vertex_min": min(scores[j] for j in DIAGONAL),
            "blend_bound": min(scores),
        }

    def completion(self, region, probe):
        """Produce an attainable worst image for one vertex, in local coordinates."""
        x, y, r, b = region
        signs = self.slope[DIAGONAL[probe]]
        plane = np.where(signs < 0, 255, 0)
        corner = np.where(signs < 0, self.high, self.low)
        plane[y:b, x:r] = corner[y:b, x:r]
        return plane.astype(np.uint8)


def _prepare(comparison, tolerance):
    if type(tolerance) is not int or not 0 <= tolerance <= 255:
        raise ValueError("Use an integer tolerance from 0 through 255")
    if not comparison or "witness" not in comparison:
        return None, "missing_pair"
    w = comparison["witness"]
    stats = replay(w)
    if comparison["labels"] != w["labels"] or comparison["box"] != w["box"]:
        raise ValueError("Render labels or frame disagree with the recorded witness")
    x, y, r, b = w["box"]
    if max(r - x, b - y) > MAX_SIDE or _area(w["box"]) > MAX_AREA:
        return None, "frame_limit"
    direction = int(np.sign(stats["gap"]))
    if direction != comparison["preference"]:
        raise ValueError("Preference differs from the recorded witness")
    if not direction:
        return None, "tie"
    paper = comparison["models"]["paper"]
    if type(paper) is not int or not 0 <= paper <= 255:
        raise ValueError("Invalid paper value")
    # Choose only a rounding convention that reproduces every reported
    # probe. Full replay with the originating library is a separate check.
    for rounding in ("half_even", "half_up"):
        data = _Bounds(w, paper, direction, tolerance, rounding)
        if data.verify_views(comparison["probes"]):
            return data, None
    raise ValueError("The stored perturbations differ from the defined byte filters")


def _certificate(data, comparison, window, tolerance):
    w = comparison["witness"]
    x, y, r, b = window
    crop = data.x[y:b, x:r].astype(np.uint8)
    return {
        "schema": "inkproof.window/1",
        "box": w["box"],
        "window": data.absolute(window),
        "labels": w["labels"],
        "templates": w["planes"][1:],
        "paper": comparison["models"]["paper"],
        "rounding": data.rounding,
        "pixels": _encode(crop),
        "crop_sha256": hashlib.sha256(crop.tobytes()).hexdigest(),
        "witness_source_sha256": w["source_sha256"],
        "tolerance": tolerance,
        "preference": data.direction,
        "lower_bounds": data.gaps(window),
    }


def sufficient_window(comparison, *, tolerance=0, diagnostics=False):
    """Derive a sufficient source rectangle for a report comparison or duel.

    The lower area solves the finite, shared six-probe problem exactly. The
    upper area solves a sufficient coefficient test for any shared convex
    blend of the six pairs. Equal areas prove optimal area over the blends.
    The exported certificate attests only to sufficiency. It does not contain
    the source pixels needed to replay the optimality search.
    """
    data, reason = _prepare(comparison, tolerance)
    result = {"status": "abstain", "reason": reason, "tolerance": tolerance}
    if data is None:
        return result
    h, w = data.x.shape
    frame = (0, 0, w, h)
    result.update(preference=data.direction, frame_area=w * h)
    if diagnostics:
        result["controls"] = {
            "frame": data.describe(frame),
            "heatmap": data.describe(data.heatmap()),
            "nominal": data.describe(data.minimum((0,))),
        }
    finite = data.minimum(DIAGONAL)
    if finite is None:
        result["reason"] = "vertex_failure"
        return result
    result["vertices"] = data.describe(finite)
    result["lower_area"] = _area(finite)
    if result["vertices"]["blend_bound"] > 0:
        selected = finite
    else:
        selected = data.minimum()
    if selected is None:
        result["reason"] = "inconclusive_bound"
        return result
    result.update(
        status="certified",
        reason=None,
        window=data.absolute(selected),
        upper_area=_area(selected),
        optimal=_area(finite) == _area(selected),
        minimum_gap=min(data.gaps(selected)),
        certificate=_certificate(data, comparison, selected, tolerance),
    )
    return result


def inspect_window(comparison, window, *, tolerance=0):
    """Evaluate any proposed rectangle in absolute page coordinates.

    If a vertex fails, return an actual completion that destroys the strict
    preference. A negative mixed coefficient alone is inconclusive.
    """
    data, reason = _prepare(comparison, tolerance)
    if data is None:
        return {"status": "abstain", "reason": reason}
    if (
        not isinstance(window, (list, tuple))
        or len(window) != 4
        or not all(type(value) is int for value in window)
    ):
        raise ValueError("Use four integer source coordinates")
    region = tuple(v - shift for v, shift in zip(window, data.offset, strict=True))
    x, y, r, b = region
    if not (0 <= x < r <= data.x.shape[1] and 0 <= y < b <= data.x.shape[0]):
        raise ValueError("Choose a nonempty rectangle inside the witness frame")
    item = data.describe(region)
    if item["vertex_min"] <= 0:
        scores = data.gaps(region)
        j = min(range(len(VIEWS)), key=lambda i: scores[DIAGONAL[i]])
        item.update(
            status="counterexample",
            probe=VIEWS[j],
            completion=_encode(data.completion(region, j)),
        )
    elif item["blend_bound"] <= 0:
        item["status"] = "inconclusive"
    else:
        item.update(
            status="certified", certificate=_certificate(data, comparison, region, tolerance)
        )
    return item
