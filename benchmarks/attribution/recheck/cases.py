"""Describe four counterexamples with independent interval recurrence, no fitter imports."""

import argparse
import json
from collections import deque
from pathlib import Path

from PIL import Image


def costs(im, n):
    w, h = im.size
    buf = im.tobytes()
    s = sorted(buf)
    low = s[(len(s) + 49) // 50 - 1]
    hi = s[(9 * len(s) + 9) // 10 - 1]
    black = low + (hi - low) // 2
    white = hi - (3 * (hi - low)) // 10
    dark = [sum(1 << j for j, p in enumerate(buf[i::w]) if p <= black) for i in range(w)]
    maybe = [sum(1 << j for j, p in enumerate(buf[i::w]) if p < white) for i in range(w)]
    ys = [i // w for i, p in enumerate(buf) if p <= black]
    start, end = ys[len(ys) // 100], ys[-(len(ys) // 100 + 1)] + 1
    H = end - start
    core = sum(1 << i for i in range(start + H // 5, end - H // 5))
    mark = sum(1 << i for i in range(start + 2 * H // 5, min(h, end + H // 5)))

    def paths(dark, maybe):
        # Start each column as paper, compute net change for occupying an interval.
        ink0 = [v.bit_count() for v in dark]
        base = sum(ink0)
        delta = [[[] for _ in range(w + 1)] for j in range(2)]
        for i in range(w):
            covered = blank = total = ptr = freept = 0
            for e in range(i + 1, w + 1):
                x = e - 1
                width = e - i
                covered |= maybe[x]
                blank += int(not maybe[x])
                total += ink0[x]
                delta[0][e].append((i, max(blank, (core & ~covered).bit_count()) - total))
                ptr += (dark[x] & mark).bit_count()
                freept += int(not (maybe[x] & mark))
                if width <= (2 * H + 2) // 3 and mark.bit_count() * width >= 3:
                    sites = sum((maybe[y] & mark).bit_count() for y in range(i, e))
                    delta[1][e].append((i, max(freept, 3 - sites) - ptr))

        def path(slot):
            prev = [(base, [])] * (w + 1)
            for k in range(n + (slot >= 0)):
                dp = [(1000000, [])]
                for end in range(1, w + 1):
                    options = delta[int(k == slot)][end]
                    best = dp[-1]
                    for x, c in options:
                        if x == 0 and k:
                            continue
                        cost, trace = prev[max(0, x - 1)]
                        if cost + c < best[0]:
                            best = (cost + c, trace + [(x, end)])
                    dp.append(best)
                prev = dp
            return prev[w]

        return [path(k) for k in range(-1, n)]

    todo = deque((x, y) for x in range(w) for y in range(h) if x in (0, w - 1) or y in (0, h - 1))
    blocked = [0] * w
    while todo:
        x, y = todo.popleft()
        if not (0 <= x < w and 0 <= y < h and (maybe[x] & ~blocked[x]) >> y & 1):
            continue
        blocked[x] |= 1 << y
        todo.extend((x + a, y + b) for a in (-1, 0, 1) for b in (-1, 0, 1))
    sure = [a & ~b for a, b in zip(dark, blocked, strict=True)]
    interior = [a & ~b for a, b in zip(maybe, blocked, strict=True)]
    print(
        "cutoffs",
        black,
        white,
        "dark outside",
        sum(m.bit_count() - a.bit_count() for m, a in zip(dark, sure, strict=True)),
    )
    for label, trial in [
        ("original", paths(dark, maybe)),
        ("any", paths(sure, maybe)),
        ("released", paths(sure, interior)),
    ]:
        print(
            label,
            [c for c, path in trial],
            [(i - 1, p) for i, (c, p) in enumerate(trial) if c <= 2],
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("repo", type=Path)
    data = p.parse_args().repo / "benchmarks/gazette-confirm"
    for r in map(json.loads, (data / "sealed/labels.jsonl").read_bytes().splitlines()):
        if r["id"][:6] in ("206812", "d2f4d8", "8e31c4", "f069ac"):
            print(
                r["id"],
                r["label"],
                r["observation"],
                r["flags"],
                r["box"],
                r["line_extrema"],
            )
            with Image.open(data / "blind" / r["image"]) as im:
                costs(im, r["n_digits"])
