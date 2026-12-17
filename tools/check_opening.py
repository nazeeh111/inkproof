"""Check an opening certificate with Python alone.

This checks the supplied template planes. Rebuild them with the SDK to check font
provenance. Use --comparison to bind the fitted pair and --crop to bind raw pixels.
"""

import argparse
import json
import re
from base64 import b64decode, b64encode
from hashlib import sha256
from heapq import heappop, heappush
from pathlib import Path

FIELDS = set(
    "schema box labels glyphs slot paper dark source source_sha256 witness_source_sha256 "
    "references thresholds source_max seeds paths cut k sensitivity".split()
)
NAMES = (
    "fitted",
    "Tinos",
    "Arimo",
    "Tinos-Bold",
    "Cousine",
    "IBMPlexSans",
    "IBMPlexMono",
    "SourceSerif4",
)
PROBES = ("nominal", "right", "left", "down", "up", "blur")
BANDS = ((128, 128), (115, 140), (102, 153), (89, 166))


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _array(z, n, kind=int):
    return type(z) is list and len(z) == n and all(type(v) is kind for v in z)


def _decode(s, n):
    _require(type(s) is str and len(s) == 4 * ((n + 2) // 3), "Plane size mismatch")
    b = b64decode(s, validate=True)
    _require(len(b) == n and b64encode(b).decode("ascii") == s, "Invalid base64")
    return b


def _scale(values, dark, paper):
    def ink(v):
        a = min(paper - dark, max(0, paper - v)) * 255
        q, r = divmod(a, paper - dark)
        return q + int(2 * r > paper - dark or (2 * r == paper - dark and q % 2 == 1))

    return bytes(map(ink, values))


def _views(data, w, h):
    """Independent integer reconstruction for the six discrete stamp probes."""

    def pixel(x, y):
        return data[y * w + x] if 0 <= x < w and 0 <= y < h else 0

    def avg(a, b):
        q, r = divmod(a + b, 2)
        return q + int(r and q % 2)

    rows = []
    for i, v in enumerate(data):
        y, x = divmod(i, w)
        left, r, t, b = pixel(x - 1, y), pixel(x + 1, y), pixel(x, y - 1), pixel(x, y + 1)
        corners = (
            pixel(x - 1, y - 1) + pixel(x - 1, y + 1) + pixel(x + 1, y - 1) + pixel(x + 1, y + 1)
        )
        total = 158**2 * v + 49 * 158 * (left + r + t + b) + 49**2 * corners
        rows.append((v, avg(v, left), avg(v, r), avg(v, t), avg(v, b), (total + 32768) // 65536))
    return zip(*rows, strict=True)


def _grid(w, h):
    neighbors = []
    edge = []
    for i in range(w * h):
        y, x = divmod(i, w)
        adj = []
        if x:
            adj.append(i - 1)
        if x < w - 1:
            adj.append(i + 1)
        if y:
            adj.append(i - w)
        if y < h - 1:
            adj.append(i + w)
        if len(adj) < 4:
            edge.append(i)
        neighbors.append(adj)
    return neighbors, edge


def _escape(values, grid):
    """For each start, minimize the maximum ink on a 4-connected path to any edge."""
    neighbors, edge = grid
    cost = [257] * len(values)
    queue = []
    for i in edge:
        cost[i] = values[i]
        heappush(queue, (values[i], i))
    while queue:
        u, i = heappop(queue)
        if u != cost[i]:
            continue
        for j in neighbors[i]:
            v = max(u, values[j])
            if v < cost[j]:
                cost[j] = v
                heappush(queue, (v, j))
    return cost


def _check_bounds(receipt, grid, w, h, inspect, details):
    refs = receipt["references"]
    _require(_array(refs, len(NAMES), dict), "Incomplete reference bank")
    n = w * h
    low, high = [0] * n, [255] * n
    amin, bmax = [255] * n, [0] * n
    for ref, name in zip(refs, NAMES, strict=True):
        _require(
            ref.keys() == {"name", "a", "b"} and ref["name"] == name, "Reference order mismatch"
        )
        a, b = (_views(_decode(ref[k], n), w, h) for k in ("a", "b"))
        for probe, aa, bb in zip(PROBES, a, b, strict=True):
            ar, br = _escape(aa, grid), _escape(bb, grid)
            # A is white and sealed, B is exterior. Integer ink < t means paper.
            for j, v in enumerate(aa):
                low[j] = max(low[j], v + 1, br[j] + 1)
                amin[j] = min(amin[j], v)
                bmax[j] = max(bmax[j], bb[j])
                high[j] = min(high[j], ar[j])
            if inspect is not None:
                details.append(
                    {
                        "name": name,
                        "probe": probe,
                        "ink_a": aa[inspect],
                        "exit_a": ar[inspect],
                        "exit_b": br[inspect],
                    }
                )
    return low, high, amin, bmax


def _check_link(o, comp, source):
    w = comp["witness"]
    _require(w["schema"] == "inkproof.witness/1" and _array(w["box"], 4), "Invalid witness")
    _require(
        w["box"] == comp["box"] and w["labels"] == comp["labels"] == o["labels"], "Witness mismatch"
    )
    left, top, right, bottom = w["box"]
    x, y, r, b = o["box"]
    _require(0 <= left <= x < r <= right and 0 <= top <= y < b <= bottom, "Wrong crop")
    size = (right - left) * (bottom - top)
    _require(size <= 1_000_000 and _array(w["planes"], 3, str), "Invalid witness size")
    raw = [_decode(v, size) for v in w["planes"]]
    _require(
        sha256(raw[0]).hexdigest() == o["witness_source_sha256"] == w["source_sha256"],
        "Wrong witness digest",
    )

    def crop(plane):
        return bytes(
            plane[(j - top) * (right - left) + i - left] for j in range(y, b) for i in range(x, r)
        )

    _require(crop(raw[0]) == source, "Witness source mismatch")
    models = comp["models"]
    _require(models["paper"] == o["paper"] and models["dark"] == o["dark"], "Wrong scale")
    for i, side in enumerate(("a", "b")):
        _require(_array(models[side], 1, dict), "Expected a one-slot comparison")
        op = models[side][0]
        _require(
            op["slot"] == o["slot"] and op["box"] == o["box"] and op["glyph"] == o["glyphs"][i],
            "Wrong glyph or slot",
        )
        stamp = _scale(crop(raw[i + 1]), o["dark"], o["paper"])
        _require(
            stamp == _decode(o["references"][0][side], len(source)), "Fitted template mismatch"
        )


def _proof(o, cell, grid, obs, anchors):
    """Check both primal and dual witnesses without solving a flow problem."""
    k = o["k"]
    n = len(obs)
    _require(type(k) is int and 0 <= k <= n, "Invalid cut count")
    _require(
        _array(o["paths"], k, list) and _array(o["cut"], k, list), "Path or cut count mismatch"
    )
    used = set()
    max_ink = 0
    distinct = set()
    for path in o["paths"]:
        _require(2 <= len(path) <= n, "Invalid path size")
        seq = list(map(cell, path))
        _require(seq[0] in anchors and seq[-1] in grid[1], "Missing seed or exterior endpoint")
        distinct.add(seq[0])
        max_ink = max(max_ink, max(obs[i] for i in seq))
        for i, j in zip(seq, seq[1:], strict=False):
            _require(
                j in grid[0][i] and j not in anchors and j not in used,
                "Invalid or intersecting path",
            )
            used.add(j)
    _require(max_ink <= 63, "Path traverses ink")
    barrier = set(map(cell, o["cut"]))
    _require(len(barrier) == k and barrier <= used, "Invalid cut")
    remaining = _escape([256 if i in barrier else v for i, v in enumerate(obs)], grid)
    max_cutoff = min((remaining[i] for i in anchors), default=256) - 1
    _require(max_cutoff >= 63, "Cut fails to block an exit")
    return distinct, max_ink, max_cutoff


def check(o, *, comparison=None, crop=None, inspect=None):
    """Return an audit summary. Optional inspect=[absolute_x,absolute_y] exposes all probes."""
    _require(
        type(o) is dict
        and o.keys() in (FIELDS, FIELDS | {"shared"})
        and o["schema"] == "inkproof.opening/1",
        "Unexpected opening schema",
    )
    _require(_array(o["box"], 4), "Invalid source box")
    x0, y0, x1, y1 = o["box"]
    w, h = x1 - x0, y1 - y0
    n = w * h
    _require(
        x0 >= 0 and y0 >= 0 and min(w, h) >= 3 and max(w, h) <= 256 and n <= 16384, "Invalid crop"
    )
    k = o["k"]
    _require(type(k) is int and 0 <= k <= n, "Invalid cut count")
    _require(_array(o["labels"], 2, str) and _array(o["glyphs"], 2, str), "Expected literal labels")
    a, b = o["labels"]
    u, v = o["glyphs"]
    j = o["slot"]
    _require(
        type(j) is int
        and 0 <= j < len(a)
        and u != v
        and all(len(c) == 1 and c in "0123456789" for c in (u, v))
        and a[j] == u
        and a[:j] + v + a[j + 1 :] == b,
        "Invalid digit substitution",
    )
    paper, dark = o["paper"], o["dark"]
    _require(
        type(paper) is type(dark) is int and 0 <= dark < paper <= 255,
        "Invalid paper and ink levels",
    )
    _require(
        _array(o["thresholds"], 2)
        and o["thresholds"] == [115, 140]
        and type(o["source_max"]) is int
        and o["source_max"] == 63,
        "Invalid thresholds",
    )
    source = _decode(o["source"], n)
    _require(sha256(source).hexdigest() == o["source_sha256"], "Source digest mismatch")
    link = o["witness_source_sha256"]
    _require(type(link) is str and re.fullmatch("[a-f0-9]{64}", link), "Invalid witness hash")
    if crop is not None:
        _require(crop == source, "External crop mismatch")

    def cell(p):
        _require(_array(p, 2) and x0 <= p[0] < x1 and y0 <= p[1] < y1, "Invalid source coordinate")
        return (p[1] - y0) * w + p[0] - x0

    grid = _grid(w, h)
    details = []
    pick = cell(inspect) if inspect is not None else None
    low, high, amin, bmax = _check_bounds(o, grid, w, h, pick, details)
    if comparison is not None:
        try:
            _check_link(o, comparison, source)
        except (IndexError, TypeError, KeyError) as exc:
            raise ValueError("Malformed comparison") from exc

    def seeds(lo, hi):
        return [i for i in range(n) if low[i] <= lo and high[i] >= hi]

    expected = seeds(*o["thresholds"])
    _require(
        _array(o["seeds"], len(expected), list) and list(map(cell, o["seeds"])) == expected,
        "Seed set mismatch",
    )
    anchors = set(expected)
    obs = _scale(source, dark, paper)
    distinct, max_ink, max_cutoff = _proof(o, cell, grid, obs, anchors)
    sensitivity = {
        "bands": [{"thresholds": list(t), "seed_count": len(seeds(*t))} for t in BANDS],
        "source_max_range": [max_ink, max_cutoff] if k else None,
        "fixed_seed_thresholds": [max(low[i] for i in anchors), min(high[i] for i in anchors)]
        if k
        else None,
    }
    _require(
        json.dumps(o["sensitivity"], sort_keys=True) == json.dumps(sensitivity, sort_keys=True),
        "Wrong sensitivity",
    )
    result = {
        "box": o["box"],
        "k": k,
        "seed_count": len(anchors),
        "distinct_starts": len(distinct),
        "sensitivity": sensitivity,
    }
    if "shared" in o:
        other = o["shared"]
        _require(
            type(other) is dict and other.keys() == {"k", "paths", "cut", "crossings"},
            "Wrong shared proof",
        )
        # Encode any pixel excluded by some rival as a barrier, independent of source.
        joint = [v if bmax[i] < 115 else 256 for i, v in enumerate(obs)]
        _proof(other, cell, grid, joint, anchors)
        _require(_array(other["crossings"], other["k"], dict), "Missing crossing bound")
        for path, hit in zip(other["paths"], other["crossings"], strict=True):
            _require(
                hit.keys() == {"point", "min_a", "max_b"}
                and type(hit["min_a"]) is type(hit["max_b"]) is int,
                "Invalid crossing fields",
            )
            p = list(map(cell, path))
            j = cell(hit["point"])
            _require(
                j in p
                and max(amin[i] for i in p) == amin[j] == hit["min_a"]
                and max(bmax[i] for i in p) == hit["max_b"],
                "Incorrect crossing bound",
            )
        result["shared_k"] = other["k"]
        result["crossings"] = other["crossings"]
    if pick is not None:
        result.update(pixel=inspect, thresholds=[low[pick], high[pick]], probes=details)
    return result


def _load(path):
    _require(path.stat().st_size <= 8_000_000, "File too large")
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("certificate", type=Path)
    p.add_argument("--crop", type=Path, help="row-major raw 8-bit grayscale glyph pixels")
    p.add_argument("--comparison", type=Path)
    p.add_argument("--inspect", nargs=2, type=int, metavar=("X", "Y"))
    args = p.parse_args()
    try:
        if args.crop:
            _require(args.crop.stat().st_size <= 16384, "Crop too large")
        data = check(
            _load(args.certificate),
            comparison=_load(args.comparison) if args.comparison else None,
            crop=args.crop.read_bytes() if args.crop else None,
            inspect=args.inspect,
        )
    except (OSError, ValueError, RecursionError) as exc:
        p.error(str(exc))
    print(json.dumps(data, indent=2))


if __name__ == "__main__":
    main()
