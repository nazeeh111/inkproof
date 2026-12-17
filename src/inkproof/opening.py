"""Counterexample to a fixed glyph's predicted enclosure, separate from the visual score.

Inputs are one already registered comparison and its saved witness. This checks topology
on a full mark with zero ink beyond its crop. It never fits labels or modifies a finding.
"""

from __future__ import annotations

from base64 import b64decode, b64encode
from hashlib import sha256

import cv2
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import breadth_first_order, maximum_flow

from inkproof.raster import FACES, stretch, typeset
from inkproof.witness import replay

# Exploratory choices made after observing the engineering failure. All thresholds below
# operate on normalized ink bytes, where higher values mean darker pixels.
BAND = (115, 140)
MAX_PAPER = 63
BANDS = ((128, 128), BAND, (102, 153), (89, 166))
MAX_AREA = 16384
MAX_SIDE = 256


def edge_reachable(paper):
    """4-connected paper pixels reaching any crop edge. Exterior is a one-cell halo."""
    p = np.pad(np.asarray(paper, np.uint8), 1, constant_values=1)
    cv2.floodFill(p, None, (0, 0), 2, flags=4)
    return p[1:-1, 1:-1] == 2


def _solve(paper, seed, *, witness=False, distinct=False):
    """Return exact cut size, optionally paths and cut. Seeds are fixed, *paper* pixels.

    Restrict the graph to currently exterior paper, excluding seeds. A path is taken from
    its last seed only. The super-source arcs start on exposed neighbors of seed pixels.
    """
    if (
        paper.ndim != 2
        or not 0 < paper.size <= MAX_AREA
        or paper.shape != seed.shape
        or paper.dtype != bool
        or seed.dtype != bool
    ):
        raise ValueError("Need two matching binary planes")
    if (seed & ~paper).any() or seed[[0, -1]].any() or seed[:, [0, -1]].any():
        raise ValueError("Seeds must be visible paper strictly inside the crop")
    h, w = paper.shape
    if not seed.any():
        return (0, [], []) if witness else 0
    ext = edge_reachable(paper)
    if not (ext & seed).any():
        return (0, [], []) if witness else 0
    active = ext if distinct else ext & ~seed
    locs = np.flatnonzero(active)
    n = len(locs)
    s, t = n * 2, n * 2 + 1
    pos = np.full((h, w), -1, np.int32)
    pos.flat[locs] = np.arange(n, dtype=np.int32)
    # Vertices 0:n are inputs, n:2*n outputs. Capacity 1 exactly on in→out.
    near = cv2.dilate(seed.astype("uint8"), cv2.getStructuringElement(cv2.MORPH_CROSS, (3, 3))) > 0
    edge = np.ones_like(seed)
    edge[1:-1, 1:-1] = False
    src = pos[active & (seed if distinct else near)]
    dst = pos[active & edge]
    right = active[:, :-1] & active[:, 1:]
    down = active[:-1] & active[1:]
    u = np.concatenate((pos[:, :-1][right], pos[:-1][down]))
    v = np.concatenate((pos[:, 1:][right], pos[1:][down]))
    z = np.arange(n, dtype=np.int32)
    x = np.concatenate((z, n + u, n + v, n + dst, np.full_like(src, s)))
    y = np.concatenate((n + z, v, u, np.full_like(dst, t), src))
    cap = np.full_like(x, n + 1)
    cap[:n] = 1
    graph = csr_matrix((cap, (x, y)), shape=(t + 1, t + 1))
    res = maximum_flow(graph, s, t)
    k = int(res.flow_value)
    if not witness:
        return k
    flow = res.flow.tocsr()
    residual = graph - flow
    residual.eliminate_zeros()
    seen = np.zeros(t + 1, bool)
    seen[breadth_first_order(residual, s, return_predecessors=False)] = True

    def point(i):
        y, x = divmod(int(locs[i]), w)
        return [x, y]

    cuts = [point(i) for i in np.flatnonzero(seen[:n] & ~seen[n : 2 * n])]

    def outgoing(i):
        p, q = flow.indptr[i : i + 2]
        return flow.indices[p:q][flow.data[p:q] > 0]

    paths = []
    for u in outgoing(s):
        x, y = point(u)
        path = []
        if not distinct:
            path.append(
                next(
                    [x + i, y + j]
                    for i, j in ((-1, 0), (1, 0), (0, -1), (0, 1))
                    if 0 <= x + i < w and 0 <= y + j < h and seed[y + j, x + i]
                )
            )
        while u != t:
            path.append(point(u))
            (u,) = outgoing(n + u)
        start = max(i for i, (x, y) in enumerate(path) if seed[y, x])
        paths.append(path[start:])
    if len(cuts) != k or len(paths) != k:
        raise RuntimeError("Unable to extract optimum")
    return k, paths, cuts


def cut(paper, seed, *, witness=False):
    """Compute minimum separator. Prefer distinct starts when that keeps the bound."""
    result = _solve(paper, seed, witness=witness)
    if not witness:
        return result
    k, paths, barrier = result
    if len({tuple(p[0]) for p in paths}) < k:
        m, others, _ = _solve(paper, seed, witness=True, distinct=True)
        if m == k:
            return k, others, barrier
    return result


def _integer(value):
    return type(value) is int


def _normalized(raw, dark, paper):
    """Nearest even integer to clipped (paper - sample) * 255 / (paper - dark)."""
    x = (paper - raw.astype(np.int32)).clip(0, paper - dark) * 255
    v, r = np.divmod(x, paper - dark)
    up = (r * 2 > paper - dark) | ((r * 2 == paper - dark) & (v % 2 == 1))
    return (v + up).astype(np.uint8)


def _views(img):
    """Exact half-even interpolation. Zero outside. Blur with [49,158,49]/256 twice."""
    yield img
    p = np.pad(img.astype(np.int32), 1)
    for neighbor in (p[1:-1, :-2], p[1:-1, 2:], p[:-2, 1:-1], p[2:, 1:-1]):
        s = p[1:-1, 1:-1] + neighbor
        yield ((s >> 1) + ((s & 3) == 3)).astype(np.uint8)
    u = 49 * (p[:, :-2] + p[:, 2:]) + 158 * p[:, 1:-1]
    yield ((49 * (u[:-2] + u[2:]) + 158 * u[1:-1] + 32768) // 65536).astype(np.uint8)


def _enclosure(views, lo, hi):
    # At the low endpoint paper is hardest to retain, at the high endpoint sealing
    # is hardest. Monotonicity certifies every intermediate threshold as well.
    seed = np.ones_like(views[0][0], bool)
    for a, b in views:
        seed &= (a < lo) & ~edge_reachable(a < hi) & edge_reachable(b < lo)
        if not seed.any():
            break
    return seed


def _first(lo, hi, ok):
    """First true for a monotone predicate on a known ordered integer bracket."""
    while lo < hi:
        m = (lo + hi) // 2
        if ok(m):
            hi = m
        else:
            lo = m + 1
    return lo


def _sensitivity(obs, views, seed, paths, barrier):
    counts = [
        {"thresholds": list(band), "seed_count": int(_enclosure(views, *band).sum())}
        for band in BANDS
    ]
    if not paths:
        return {"bands": counts, "source_max_range": None, "fixed_seed_thresholds": None}
    ymin = max(int(obs[y, x]) for path in paths for x, y in path)
    blocked = np.zeros_like(seed)
    for x, y in barrier:
        blocked[y, x] = True

    def escapes(t):
        return np.any(seed & edge_reachable((obs <= t) & ~blocked))

    ymax = _first(MAX_PAPER, 256, escapes) - 1

    def paper(t):
        return all(not np.any(seed & ((a >= t) | ~edge_reachable(b < t))) for a, b in views)

    def leak(t):
        return any(np.any(seed & edge_reachable(a < t)) for a, _ in views)

    tmin = _first(1, BAND[0], paper)
    tmax = _first(BAND[1], 256, leak) - 1
    return {
        "bands": counts,
        "source_max_range": [ymin, ymax],
        "fixed_seed_thresholds": [tmin, tmax],
    }


def _aligned(comp, page):
    """Require a single literal substitution and the exact common mark rectangle."""
    w = comp["witness"]
    replay(w, page)
    x, y, r, b = w["box"]
    models = comp["models"]
    a, beta = models["a"], models["b"]
    labels = w["labels"]
    if (
        type(comp["labels"]) is not list
        or comp["labels"] != labels
        or comp["box"] != w["box"]
        or type(a) is not list
        or type(beta) is not list
        or len(a) != 1
        or len(beta) != 1
    ):
        raise ValueError("Expected a saved one-slot comparison")
    u, v = a[0], beta[0]
    slot = u["slot"]
    box = u["box"]
    chars = [u["glyph"], v["glyph"]]
    if (
        not _integer(slot)
        or not _integer(v["slot"])
        or slot != v["slot"]
        or len(labels[0]) != len(labels[1])
        or not 0 <= slot < len(labels[0])
        or chars[0] == chars[1]
        or not all(type(c) is str and len(c) == 1 and c in "0123456789" for c in chars)
        or not all(label[slot] == c for label, c in zip(labels, chars, strict=True))
        or labels[0][:slot] + chars[1] + labels[0][slot + 1 :] != labels[1]
    ):
        raise ValueError("A single aligned digit substitution is required")
    if (
        not all(
            type(z) is list and len(z) == 4 and all(_integer(q) for q in z) for z in (box, v["box"])
        )
        or box != v["box"]
    ):
        raise ValueError("Glyphs must have a common integer box")
    left, t, q, d = box
    width, height = q - left, d - t
    if (
        not (x <= left < q <= r and y <= t < d <= b)
        or min(width, height) < 3
        or max(width, height) > MAX_SIDE
        or width * height > MAX_AREA
    ):
        raise ValueError("Need a complete, bounded mark inside the comparison")
    paper, dark = models["paper"], models["dark"]
    if not (_integer(paper) and _integer(dark) and 0 <= dark < paper <= 255):
        raise ValueError("Invalid paper and ink levels")
    shape = (b - y, r - x)
    data = [
        np.frombuffer(b64decode(p, validate=True), np.uint8).reshape(shape)[
            t - y : d - y, left - x : q - x
        ]
        for p in w["planes"]
    ]
    return data, box, chars, slot, paper, dark


def opening_certificate(
    comparison: dict, *, page: np.ndarray | None = None, shared: bool = True
) -> dict:
    """Build an auditable source constraint for the claimed left digit and its rival.

    A zero k is inconclusive. Positive k counts necessary pixel changes to seal the
    observed paths while retaining the predicted white seeds. This does not decide the text.
    If shared, compute a second separator for paths predicted white by all rival views.
    Their crossing records give direct pointwise bounds even when mixing the views.
    """
    try:
        data, box, glyphs, slot, paper, dark = _aligned(comparison, page)
    except (KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError("Malformed comparison") from exc
    src, a, b = data
    h, w = src.shape
    obs = _normalized(src, dark, paper)
    stamps = [("fitted", _normalized(a, dark, paper), _normalized(b, dark, paper))]
    for name in FACES:
        pair = [np.rint(stretch(typeset(c, name), w, h) * 255).astype(np.uint8) for c in glyphs]
        stamps.append((name, *pair))

    def encode(z):
        return b64encode(z.tobytes()).decode("ascii")

    references = [{"name": name, "a": encode(a), "b": encode(b)} for name, a, b in stamps]
    views = [pair for _, a, b in stamps for pair in zip(_views(a), _views(b), strict=True)]
    seed = _enclosure(views, *BAND)
    visible = obs <= MAX_PAPER
    k, paths, barrier = cut(visible, seed & visible, witness=True)

    def absolute(xy):
        return [[int(x) + box[0], int(y) + box[1]] for x, y in xy]

    result = {
        "schema": "inkproof.opening/1",
        "box": box.copy(),
        "labels": comparison["labels"].copy(),
        "glyphs": glyphs,
        "slot": slot,
        "paper": paper,
        "dark": dark,
        "source": encode(src),
        "source_sha256": sha256(src.tobytes()).hexdigest(),
        "witness_source_sha256": comparison["witness"]["source_sha256"],
        "references": references,
        "thresholds": list(BAND),
        "source_max": MAX_PAPER,
        "seeds": absolute(np.argwhere(seed)[:, ::-1]),
        "paths": [absolute(p) for p in paths],
        "cut": absolute(barrier),
        "k": k,
        "sensitivity": _sensitivity(obs, views, seed, paths, barrier),
    }

    if shared:
        amin = np.minimum.reduce([left for left, _ in views])
        bmax = np.maximum.reduce([right for _, right in views])
        common = visible & (bmax < BAND[0])
        q, routes, block = cut(common, seed & common, witness=True)
        hits = []
        for route in routes:
            x, y = max(route, key=lambda p: int(amin[p[1], p[0]]))
            hits.append(
                {
                    "point": [x + box[0], y + box[1]],
                    "min_a": int(amin[y, x]),
                    "max_b": max(int(bmax[v, u]) for u, v in route),
                }
            )
        result["shared"] = {
            "k": q,
            "paths": [absolute(p) for p in routes],
            "cut": absolute(block),
            "crossings": hits,
        }
    return result
