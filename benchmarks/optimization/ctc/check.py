"""Run from any directory with Python and NumPy. No inference or network."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from itertools import product
from math import isclose
from pathlib import Path
from random import Random
from time import process_time

import numpy as np

from exact import direct, oracle
from sparse import sparse_mass

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("source", type=Path)
args = parser.parse_args()
spec = spec_from_file_location("target", args.source)
target = module_from_spec(spec)
spec.loader.exec_module(target)
print(
    "Pinned",
    sha256(args.source.read_bytes()).hexdigest(),
    "NumPy",
    np.__version__,
    flush=True,
)

tested = Counter()
largest = Counter()
rng = Random(658727)


def compare(raw, labels, lft, right, blank, category, exhaustive=False):
    answer = oracle(raw, labels, lft, right, blank)
    if exhaustive:
        other = direct(raw, labels, lft, right, blank)
        assert other == answer, (other, answer)
        tested["all_raws"] += len(raw[0]) ** len(raw)
    weights = np.array(raw, dtype=np.float64)
    matrix = weights / weights.sum(1, keepdims=True)
    a = target._prepare(matrix, labels, blank)
    for name, func in (("current", target._mass), ("sparse", sparse_mass)):
        result = func(a, lft, right)
        diff = abs(result - float(answer))
        largest[name] = max(largest[name], diff)
        assert isclose(result, float(answer), rel_tol=1e-12, abs_tol=2e-323), (
            name,
            raw,
            labels,
            lft,
            right,
            blank,
            answer,
            result,
        )
    if tested[category] % 11 == 0:
        profile = target.window_profile(matrix, labels, lft, right, blank=blank)
        assert abs(profile["window"] - float(answer)) < 1e-12
        for name, x, y in (("literal", 0, len(raw)), ("substring", len(raw), 0)):
            exact = oracle(raw, labels, x, y, blank)
            assert abs(profile[name] - float(exact)) < 1e-12
            tested["profile_endpoints"] += 1
    tested[category] += 1


# A blank, foreign class and a repeated symbol can all cross the left edge.
# Exercise all cutoffs including overlapping wildcard allowances.
for top in (0, 2):
    raw = [[1, 5, 3, 2], [4, 2, 2, 6], [1, 8, 4, 1], [2, 0, 1, 6]]
    ab = [v for v in range(4) if v != top]
    for s in ((), (ab[0],), (ab[1], ab[1]), (ab[2], ab[1], ab[2])):
        for x, y in product(range(5), repeat=2):
            compare(raw, s, x, y, top, "direct", True)
print("Independent raw enumeration", tested, flush=True)

for _ in range(300):
    c = rng.randint(3, 10)
    t = rng.randint(1, 48)
    b = rng.randrange(c)
    symbols = [i for i in range(c) if i != b]
    motif = rng.choices(symbols, k=rng.randint(1, min(5, c - 1)))
    pattern = (motif * 32)[: rng.randint(0, min(t, 32))]
    raw = []
    for _j in range(t):
        row = [rng.choice([0, 0, 1, 2, 4, 6, 7, 101]) for _ in range(c)]
        if not sum(row):
            row[b] = 1
        raw.append(row)
    lft, right = rng.randint(0, t), rng.randint(0, t)
    compare(raw, pattern, lft, right, b, "random")

print("Integer reference", tested, largest, flush=True)

for p in ([1] * 32, [1, 2] * 16, [1, 2, 1, 2, 1, 3, 1, 2] * 4, list(range(1, 33))):
    c = max(p) + 3
    for t in (60, 130):
        raw = [[97 if v == 0 else 1 for v in range(c)] for _ in range(t)]
        for lft, right in [(0, t), (t, 0), (t // 2, 3 * t // 4)]:
            compare(raw, p, lft, right, 0, "long")
print("Integer reference", tested, largest, flush=True)
print("Precision regression")
for d, p in ((np.float16, 1e-4), (np.float32, 3e-8), (np.float64, 1e-10)):
    a = np.array([[0, 0, 1], [p, 0, 1], [0, 1, 0]], dtype=d)
    for name, func in [("current", target._mass), ("sparse", sparse_mass)]:
        m = func(target._prepare(a, [1]), 1, 3)
        print(name, d, m)
        assert abs(m - 1.0) < 1e-13

# A tail can round to zero even if at least one valid raw path exists.
rare = np.tile([0.9, 0.1], (1024, 1))
assert target.window_mass(rare, [1], 0, 1024) > 0
improbable = np.tile([0.1, 0.45, 0.45], (1024, 1))
assert target.window_mass(improbable, [1], 0, 1024) == 0
print("Float64 limitation reproduced on a nonempty event", flush=True)

print(
    "Synthetic CPU milliseconds per call. Current kernel, sparse kernel. Excludes validation.",
    flush=True,
)
for p, c, t, cut in [
    ([1, 2, 3, 2], 18138, 40, (3, 18)),
    ([1, 2, 3, 2], 18138, 40, (40, 0)),
    ([1] * 32, 10, 160, (64, 145)),
    (list(range(1, 33)), 48, 120, (64, 100)),
    ([1] * 16 + list(range(2, 18)), 36, 120, (64, 100)),
]:
    r = np.ones((t, c))
    r[:, 0] = c
    a = target._prepare(r / r.sum(1, keepdims=True), p)
    n = 3
    durations = []
    for func in (target._mass, sparse_mass):
        start = process_time()
        for _ in range(n):
            func(a, *cut)
        durations.append(round((process_time() - start) / n * 1000, 4))
    print(len(set(p)), len(p), c, t, cut, durations, flush=True)
