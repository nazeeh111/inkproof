"""Exhaust all partial observations for a two-row, five-column count-only problem.

A ternary raster has states free, sure ink and sure paper. For each complete
column-occupancy pattern, independently minimize how many observations must
change to allow that pattern. Consider every possible subset of observations
by deleting one observation at a time. No positional checker or SDK imports.
"""

from itertools import groupby, product


def enumerate_subsets(height=2, width=5):
    patterns = [
        (cols, sum(occupied for occupied, _ in groupby(cols)))
        for cols in product((0, 1), repeat=width)
    ]
    candidates = [(n, k) for n in (1, 2) for k in (0, 1)]
    best = {key: {} for key in candidates}
    successes, impossible = (dict.fromkeys(candidates, 0) for _ in range(2))
    for cells in product((0, 1, 2), repeat=height * width):
        cols = [cells[x * height : (x + 1) * height] for x in range(width)]
        cost = [(col.count(1), int(all(v == 2 for v in col))) for col in cols]
        rivals = [
            (sum(pair[c] for pair, c in zip(cost, pattern, strict=True)), runs)
            for pattern, runs in patterns
        ]
        subset = [cells[:i] + (0,) + cells[i + 1 :] for i, val in enumerate(cells) if val]
        groups = [(free, list(g)) for free, g in groupby(cost, lambda pair: pair[1] == 0)]
        anchors = [sum(d for d, _ in entries) for occupied, entries in groups if occupied]
        gaps = [len(entries) for occupied, entries in groups[1:-1] if not occupied]
        for n, k in candidates:
            sizes = best[n, k]
            if any(distance <= k and runs <= n for distance, runs in rivals):
                sizes[cells] = float("inf")
            else:
                sizes[cells] = min([len(subset), *(sizes[child] for child in subset)])
            if len(anchors) != n + 1 or min(anchors) == 0:
                continue
            if min(anchors + gaps) >= k + 1:
                expected = (k + 1) * (n * height + n + 1)
                successes[n, k] += 1
            else:
                expected = float("inf")
                impossible[n, k] += 1
            if sizes[cells] != expected:
                raise ValueError((n, k, cells, sizes[cells], expected))
    return successes, impossible


if __name__ == "__main__":
    finite, infinite = enumerate_subsets()
    print("Exact minimum attained", finite)
    print("Insufficient observations", infinite)
