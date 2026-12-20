"""Adversarial examples with changing empty body rows and delayed ink."""

import argparse
from collections import Counter
from random import Random

from inkproof._barriers import First, cost

from .check import check_mask, compare_short


def main(*, compare_milp=False):
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    rng = Random(854)
    c = Counter()
    maxgap = 0
    for _n in range(350):
        d = rng.choice([2, 2, 3])
        h = d + rng.randint(2, 5)
        full = (1 << h) - 1
        w = rng.randrange(5, 10)
        ink = []
        paper = []
        for i in range(w):
            missing = 1 << rng.randrange(h)
            if rng.random() < 0.3:
                missing |= 1 << rng.randrange(h)
            ink.append(0)
            paper.append(full ^ missing)
            if i + 1 < w:
                for _ in range(rng.choice([1, 1, 2])):
                    paper.append(full)
                    ink.append(0)
        # The first visible ink is late. Most earlier columns are uncertain.
        for _x in range(0, d):
            pos = rng.randrange(len(ink) // 3, len(ink))
            while ink[pos] or paper[pos] == full:
                pos = (pos + 1) % len(ink)
            ink[pos] = full ^ paper[pos]
        case = First(ink, paper, h, (0, h), d)
        if not case.possible:
            continue
        r = case.solve(40)
        lo, new, best = compare_short(case, ink, paper, (0, h), r)
        c["improved"] += int(new > lo)
        c["short_exact"] += int(new == best)
        gap = r["observations"] - r["root"]
        c["feasible"] += 1
        c["gap"] += int(gap > 0)
        c["exact"] += int(r["exact"])
        finished = r
        if not r["exact"]:
            stronger = case.solve(800)
            assert r["lower"] <= stronger["lower"] <= stronger["observations"] <= r["observations"]
            c["further_exact"] += int(stronger["exact"])
            finished = stronger
            print(
                "retry", stronger["lower"], stronger["observations"], stronger["nodes"], flush=True
            )
        if compare_milp and gap:
            from .intervals import price

            assert finished["exact"]
            other, chosen = price(ink, paper, h, (0, h), d)
            check_mask(case, ink, paper, (0, h), chosen)
            assert cost(chosen) == other == finished["observations"]
            c["milp"] += 1
        if gap > maxgap:
            print(h, d, ink, paper, r, flush=True)
            maxgap = gap
    print(c, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--compare-milp", action="store_true", help="Also solve the initial gap cases with SciPy"
    )
    main(**vars(p.parse_args()))
