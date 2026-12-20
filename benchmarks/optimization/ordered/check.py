"""Independent role and subset checks, optional random comparisons."""

from __future__ import annotations

import argparse
from collections import Counter
from itertools import product
from math import comb
from random import Random

from inkproof.frontier import Capacities, blocks, greedy, shape, solve


def contains(t, w):
    j = 0
    for c in t:
        if c == w[j] or (c == "T" and w[j] == "A"):
            j += 1
            if j == len(w):
                return True
    return False


def exhaustive(w, length, height):
    # No progress states, copy search, projections or event ordering.
    # Compute all subword optima by deleting each token in turn. The
    # reported pair of minima may come from different feasible subsets.
    binary = "T" not in w
    words = [{} for _ in range(length + 1)]
    dmax = length - len(w) + 1
    words[0][""] = (0, [None] * (dmax + 1))
    checks = Counter()
    for n in range(1, length + 1):
        for raw in product("AP" if binary else "TAP", repeat=n):
            t = "".join(raw)
            children = [words[n - 1][t[:i] + t[i + 1 :]] for i in range(n)]
            k = 1 + min(v[0] for v in children) if contains(t, w) else 0
            if not k:
                words[n][t] = words[0][""]
                continue
            paper = t.count("P")
            ink = n - paper
            value = ink + height * paper
            opt = [None] * (dmax + 1)
            for d in range(1, k + 1):
                smaller = [v[1][d] for v in children if v[0] >= d]
                opt[d] = tuple(map(min, zip(*smaller, (value, ink, paper), strict=True)))
                if binary:
                    caps = Capacities(d)
                    for b in reversed(tuple(blocks(t, d))):
                        caps.include(b)
                    i, p, _ = caps.quota(False, d, shape(w, False))
                    assert (i + height * p, i, p) == opt[d], (t, w, d, opt[d], i, p)
                    checks["binary"] += 1
                if w[0] != "P" and w[-1] != "P":
                    stats = {}
                    val, chosen = solve(t, w, d, height, stats=stats)
                    assert val == opt[d][0], (t, w, d, val, opt[d], stats)
                    assert chosen == sorted(set(chosen))
                    u = "".join(t[i] for i in chosen)
                    assert words[len(u)][u][0] >= d if u != t else k >= d
                    assert val == len(u) + (height - 1) * u.count("P")
                    checks[stats["route"]] += 1
            if w[0] != "P" and w[-1] != "P":
                assert solve(t, w, k + 1, height) is None
                checks["insufficient"] += 1
            words[n][t] = k, opt
    return checks


def literal(t, w, d, height):
    # Direct DP over all transitions of each unit event. Uses no clipping
    # by suffix, no projection, no merge or sharing argument.
    states = {(0,) * len(w): 0}
    for c in t:
        out = states.copy()
        cost = height if c == "P" else 1
        for x, p in states.items():
            y = tuple(
                min(a + int(c == r or (c == "T" and r == "A")), b)
                for r, a, b in zip(w, x, (d,) + x, strict=False)
            )
            out[y] = min(out.get(y, 10**9), p + cost)
        states = out
    return states.get((d,) * len(w))


def random_checks(samples):
    rng = Random(3902)
    counts = Counter()
    examples = {}
    for _ in range(samples):
        n = rng.randint(1, 4)
        w = "P".join(rng.choices("AT", k=n + 1))
        d = rng.randint(1, 4)
        t = "".join(rng.choices("TAP", weights=[4, 2, 5], k=rng.randint(2 * n + 1, 4 * (d + n))))
        height = rng.choice([1, 2, 7])
        stats = {}
        result = solve(t, w, d, height, stats=stats)
        expected = literal(t, w, d, height)
        assert (result[0] if result else None) == expected, (
            t,
            w,
            d,
            expected,
            result,
            stats,
        )
        counts[stats["route"]] += 1
        if result:
            u = "".join(t[i] for i in result[1])
            assert greedy(tuple(blocks(u, d)), w, d)
            assert result[0] == len(u) + (height - 1) * u.count("P")
            if stats["route"] != "greedy" and stats["route"] not in examples:
                examples[stats["route"]] = (t, w, d, height, stats)
    return counts, examples


def stress():
    # Twenty digits, one raised mark and up to eight contradictions.
    # The full prefix-state approach would allocate comb(50,9) states.
    w = "P".join("A" if i in (3, 20) else "T" for i in range(21))
    for noise in (False, True):
        t = "".join((("TPT" if c == "T" else c) if noise else c) * 10 for c in w)
        stats = {}
        result = solve(t, w, 9, 23, stats=stats)
        print("stress", comb(50, 9), len(t), result[0], stats, flush=True)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--length", default=7, type=int)
    args.add_argument("--random", default=50, type=int)
    ns = args.parse_args()
    total = Counter()
    for word in (
        "A",
        "AP",
        "PA",
        "APA",
        "PAP",
        "APAP",
        "PAPA",
        "APAPA",
        "PAPAP",
        "TPA",
        "APT",
        "TPAPA",
        "APTPA",
        "TPTPA",
    ):
        ans = exhaustive(word, ns.length + int("T" not in word) * 2, 3)
        print(word, dict(ans), flush=True)
        total.update(ans)
    print("all", dict(total), flush=True)
    print(random_checks(ns.random), flush=True)
    stress()
