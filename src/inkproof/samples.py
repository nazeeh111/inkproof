"""Sensitivity of a registered comparison to replacing *source samples*.

An exact replication grid binds the displayed copies of a sample together.
The lower bound holds simultaneously over shared blends of six renderings.
The upper bound always comes with an attainable, finite attack on those
fixed renderings. Neither number implies that a transcription is true.
"""

from __future__ import annotations

import math
from fractions import Fraction
from itertools import combinations

import numpy as np

from .window import DIAGONAL, PAIRS, VIEWS, _prepare
from .witness import replay


def repetition(gray: np.ndarray) -> tuple[int, int]:
    """Largest exact rectangular replication anchored at the page origin.

    A boundary where even one row changes must be a multiple of the
    horizontal repeat. Take the gcd with the width, similarly for height.
    A constant axis has no identifiable period and defaults to one.
    """
    if not (
        isinstance(gray, np.ndarray) and gray.ndim == 2 and gray.size and gray.dtype == np.uint8
    ):
        raise ValueError("Use a nonempty 8-bit grayscale page")

    def axis(a):
        edges = np.flatnonzero((a[:, 1:] != a[:, :-1]).any(0)) + 1
        return math.gcd(a.shape[1], int(np.gcd.reduce(edges))) if edges.size else 1

    return axis(gray), axis(gray.T)


def _solve(rows):
    """Exact Gauss-Jordan solution of a small augmented integer system."""
    a = [list(map(Fraction, row)) for row in rows]
    for i in range(len(a)):
        pivot = next((k for k in range(i, len(a)) if a[k][i]), None)
        if pivot is None:
            return None
        a[pivot], a[i] = a[i], a[pivot]
        div = a[i][i]
        a[i] = [t / div for t in a[i]]
        for k in range(len(a)):
            mult = a[k][i]
            if k != i and mult:
                a[k] = [v - mult * u for v, u in zip(a[k], a[i], strict=True)]
    return [r[-1] for r in a]


def _counterexample(matrix):
    """Return a nonnegative integer ray with q <= 0, or prove strict positivity.

    A minimizer of smallest support is a stationary point in the relative
    interior of that face. Its restricted KKT system must be nonsingular.
    Otherwise a nonzero tangent null vector gives a constant line to a
    smaller face. Only 63 nonempty faces for the six-render family.
    """
    n = len(matrix)
    for i in range(n):
        if matrix[i][i] <= 0:
            return [int(i == j) for j in range(n)]
    if all(min(row) >= 0 for row in matrix):
        return None
    for k in range(2, n + 1):
        for face in combinations(range(n), k):
            if not any(matrix[i][j] < 0 for i, j in combinations(face, 2)):
                continue
            rows = [[matrix[i][j] for j in face] + [-1, 0] for i in face]
            point = _solve([*rows, [1] * k + [0, 1]])
            if point is None or point[-1] > 0 or min(point[:-1]) <= 0:
                continue
            scale = math.lcm(*(t.denominator for t in point[:-1]))
            ray = [0] * n
            for i, v in zip(face, point[:-1], strict=True):
                ray[i] = int(scale * v)
            return ray
    return None


def _matrix(upper):
    m = [[0] * len(VIEWS) for _ in VIEWS]
    for (i, j), v in zip(PAIRS, upper, strict=True):
        m[i][j] = m[j][i] = int(v)
    return m


def _group(data, repeat):
    if (
        not isinstance(repeat, (list, tuple))
        or len(repeat) != 2
        or any(type(n) is not int or not 1 <= n <= 100_000 for n in repeat)
    ):
        raise ValueError("Use two positive integer repeat dimensions")
    sx, sy = repeat
    left, top = data.offset[:2]
    h, w = data.x.shape
    # Only the part of each block intersecting the comparison contributes.
    cols = (left + np.arange(w)) // sx - left // sx
    rows = (top + np.arange(h)) // sy - top // sy
    stride = int(cols[-1]) + 1
    grid = rows[:, None] * stride + cols
    _, idx = np.unique(grid, return_index=True)
    vals = data.x.ravel()[idx]
    if not np.array_equal(vals[grid], data.x):
        raise ValueError("The input is not constant on the specified sample grid")
    # A block slope is the sum of slopes BEFORE taking the worst endpoint.
    coeff = np.zeros((len(PAIRS), len(vals)), dtype=np.int64)
    for dst, src in zip(coeff, data.slope, strict=True):
        np.add.at(dst, grid, src)
    xy = [(left // sx + i % stride, top // sy + i // stride) for i in range(len(vals))]
    return vals, coeff, xy


def _reverse(weights, initial, slopes, vals, xy, limits):
    n = sum(weights)
    before = sum(
        weights[i] * weights[j] * initial[i][j]
        for i in range(len(weights))
        for j in range(len(weights))
    )
    # Slopes are affine in the normalized blend. Multiply by n^2.
    possible = []
    for g, value in enumerate(vals):
        slope = n * sum(w * int(slopes[i, g]) for i, w in enumerate(weights))
        new = limits[0] if slope > 0 else limits[1]
        amount = slope * (int(value) - new)
        if amount > 0:
            possible.append((-amount, g, new))
    after = before
    edits = []
    for negative, g, new in sorted(possible):
        if after <= 0:
            break
        after += negative
        edits.append([*xy[g], new])
    if after > 0:
        return None
    return dict(
        weights=list(map(str, weights)),
        changes=edits,
        before=str(before),
        after=str(after),
        denominator=str(n * n),
    )


def sample_bounds(comparison, *, page=None, repeat=None, limits=(0, 255)):
    """Bound the smallest number of tied sample changes that can force a tie or loss.

    With page=, bind the original source crop and infer exact full-page
    replication unless explicitly overridden. Without a page, a specified
    replication is a conditional assumption checked on the crop only. No
    repeat defaults to one variable per displayed pixel in that case.
    limits=(low,high) restricts replacements, leaving untouched values free.
    All reported (x,y) edits are indices in the *reduced* grid.
    """
    if (
        not isinstance(limits, (tuple, list))
        or len(limits) != 2
        or any(type(v) is not int for v in limits)
        or not 0 <= limits[0] <= limits[1] <= 255
    ):
        raise ValueError("Use two ordered byte limits")
    data, err = _prepare(comparison, 0)
    if err:
        raise ValueError("Cannot analyze this comparison: " + err)
    witness = comparison["witness"]
    if page is not None:
        inferred = repetition(page)
        replay(witness, page)
        if repeat is None:
            repeat = inferred
    if repeat is None:
        repeat = (1, 1)
    vals, slopes, xy = _group(data, repeat)
    if page is not None and (inferred[0] % repeat[0] or inferred[1] % repeat[1]):
        raise ValueError("Specified replication is unsupported on the whole page")
    start = np.asarray(data.gaps((0, 0, data.x.shape[1], data.x.shape[0])), dtype=np.int64)
    losses = np.maximum(0, np.maximum(slopes * (vals - limits[0]), slopes * (vals - limits[1])))
    table = np.pad(np.sort(losses, axis=1)[:, ::-1].cumsum(axis=1), ((0, 0), (1, 0)))
    gaps = start[:, None] - table
    initial = _matrix(start)
    vertex = slopes[list(DIAGONAL)]
    successes = np.argwhere(gaps[list(DIAGONAL)] <= 0)
    attack = None
    if successes.size:
        k, j = min((int(k), int(j)) for j, k in successes)
        weights = [int(i == j) for i in range(len(VIEWS))]
        attack = _reverse(weights, initial, vertex, vals, xy, limits)
        if attack is None or len(attack["changes"]) != k:
            raise ArithmeticError("Inconsistent vertex bound")
    # For k edits each quadratic coefficient has a separate worst case.
    # The simultaneous lower bound never requires joint attainability.
    low = -1
    high = len(attack["changes"]) if attack is not None else len(vals) + 1
    while high - low > 1:
        mid = (low + high) // 2
        weights = _counterexample(_matrix(gaps[:, mid]))
        if weights is None:
            low = mid
        else:
            high = mid
            possible = _reverse(weights, initial, vertex, vals, xy, limits)
            if possible is not None and (
                attack is None or len(possible["changes"]) < len(attack["changes"])
            ):
                attack = possible
    upper = len(attack["changes"]) if attack is not None else None
    if upper is not None and upper <= low:
        raise ArithmeticError("Lower bound contradicted by the explicit counterexample")
    return {
        "schema": "inkproof.samples/1",
        "witness": witness,
        "paper": comparison["models"]["paper"],
        "rounding": data.rounding,
        "preference": data.direction,
        "repeat": list(repeat),
        "limits": list(limits),
        "sample_count": len(vals),
        "lower": low + 1,
        "upper": upper,
        "bounds": gaps[:, low].tolist() if low >= 0 else None,
        "reversal": attack,
    }
