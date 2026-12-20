"""Exhaustive small oracles independent of flow and barrier pruning."""

from __future__ import annotations

import argparse
from collections import Counter
from functools import cache
from itertools import combinations, product
from random import Random

from inkproof._barriers import First, bits, cost

from .verify import bound


def distance(ink, paper, h, body):
    """Evaluate every nonempty possible initial span."""
    result = sum(x.bit_count() for x in ink)
    paid = 0
    all_rows = (1 << h) - 1
    eligible = ((1 << body[1]) - 1) ^ ((1 << body[0]) - 1)
    for i, dots in enumerate(ink):
        row = eligible
        gaps = 0
        for m in paper[i:]:
            row &= m
            gaps += int(m == all_rows)
            result = min(result, paid + max(gaps, row.bit_count()))
        paid += dots.bit_count()
    return result


def check_mask(first, ink, paper, body, solution):
    assert cost(solution) == sum(x.bit_count() for x in solution)
    assert all(c & (a | p) == c for a, p, c in zip(ink, paper, solution, strict=True))
    visible = [a & c for a, c in zip(ink, solution, strict=True)]
    zero = [p & c for p, c in zip(paper, solution, strict=True)]
    assert distance(visible, zero, first.h, body) >= first.d


def exhaustive_rows(ink, paper, h, body, d, active):
    """For a fixed set of wall columns, enumerate all required row choices.

    Every start is tested. The search retains distinct bit sets, suppressing
    any repeated demand whose t rows have already been supplied.
    """
    paid = 0
    base = sum(((1 << h) - 1) << (x * h) for x in bits(active))
    states = {base}
    for a, dark in enumerate(ink):
        if paid >= d:
            break
        choices = list(bits(active >> a))
        t = d - paid
        stop = choices[t - 1] + a if len(choices) >= t else len(ink)
        if stop > a:
            allowed = set(range(*body))
            mask = 0
            for x in range(a, stop):
                allowed.intersection_update(bits(paper[x]))
                mask |= 1 << (x * h)
            if len(allowed) < t:
                return None
            options = [sum(mask << y for y in z) for z in combinations(allowed, t)]
            out = set()
            for v in states:
                if any(v & m == m for m in options):
                    out.add(v)
                else:
                    out.update(v | m for m in options)
            # Drop strict supersets.
            good = set()
            for x in sorted(out, key=int.bit_count):
                if not any(x & y == y for y in good):
                    good.add(x)
            states = good
        paid += dark.bit_count()
    return d + min(z.bit_count() for z in states) if paid >= d else None


def subsets(mask):
    remaining = mask
    while True:
        yield remaining
        if not remaining:
            return
        remaining = (remaining - 1) & mask


def compare_short(case, ink, paper, band, solution):
    d, h, w = case.d, case.h, case.w
    counts = [col.bit_count() for col in ink]
    walls = [col == (1 << h) - 1 for col in paper]
    missing = [col & case.body for col in paper]
    new, chosen = case.arithmetic()
    assert bound(d, h, w, counts, walls, missing) == new
    starts = next(i for i, v in enumerate(counts) if v)
    barriers = [i for i in range(starts, w) if walls[i]]
    original = []
    if len(barriers) >= d:
        original.append(d * (h + barriers[d - 1] - d + 2))
    q = -1
    for col in missing[starts:]:
        q &= col
    if q.bit_count() >= d:
        original.append(d * (w + 1))
    old = min(original)
    assert old <= new <= solution["root"], (ink, paper, band, d, old, new, solution["root"])
    check_mask(case, ink, paper, band, chosen)
    best = cost(chosen)
    assert solution["observations"] <= best or not solution["exact"]
    if d == 1:
        assert best == new
    return old, new, best


def random_fields(n):
    rng = Random(9017)
    counts = Counter()
    example = None
    for _ in range(n):
        h = rng.randint(2, 6)
        w = rng.randint(3, 10)
        band = (rng.choice([0, 0, 1]), h)
        d = rng.choice((1, 2, 2, min(h - 1, 3)))
        full = (1 << h) - 1
        ink = []
        paper = []
        for _x in range(w):
            # Raw walls, dark and uncertain sites.
            if rng.random() < 0.38:
                ink.append(0)
                paper.append(full)
                continue
            free = 1 << rng.randrange(h)
            if rng.random() < 0.42:
                free |= 1 << rng.randrange(h)
            ink.append(free if rng.random() < 0.68 else 0)
            paper.append(full ^ free)
        if not any(ink):
            ink[0] = 1
            paper[0] &= ~1
        first = First(ink, paper, h, band, d)
        counts["fields"] += 1
        solution = first.solve(1024)
        ok = distance(ink, paper, h, band) >= d
        assert (solution is not None) == ok, (ink, paper, h, band, d)
        if not ok:
            continue
        counts["forced"] += 1
        assert solution["exact"]
        counts["root"] += int(solution["root"] == solution["observations"])
        if d == 1:
            assert solution["root"] == solution["observations"]
        check_mask(first, ink, paper, band, solution["chosen"])
        old, new, best = compare_short(first, ink, paper, band, solution)
        counts["strictly_better"] += int(new > old)
        counts["short_exact"] += int(new == best)
        prices = {}
        for active in subsets(first.all):
            value = exhaustive_rows(ink, paper, h, band, d, active)
            assert (value is not None) == (first.greedy(0, active) is not None)
            counts["fixed"] += 1
            if value is not None:
                guess, s = first.fixed(active)
                check_mask(first, ink, paper, band, s)
                assert guess == value, (ink, paper, h, band, d, active, guess, value)
                prices[active] = value
        true = min(prices.values())
        assert solution["observations"] == true
        if solution["root"] < true and example is None:
            example = (ink, paper, h, band, d, solution)
        # Check arbitrary lower-bound branches against the subset optimum.
        for _j in range(4):
            allowed = rng.choice(list(prices))
            forced = allowed & rng.randrange(1 << w)
            exact = min(
                price
                for walls, price in prices.items()
                if walls | allowed == allowed and walls & forced == forced
            )
            lb, _ = first.lower(forced, allowed)
            assert lb <= exact, (ink, paper, h, band, d, forced, allowed, lb, exact)
            counts["branches"] += 1
    print(dict(counts), flush=True)
    print("root bound gap case", example, flush=True)


@cache
def literal(h, w, body):
    """Every rival binary image, stored as one bit per image per source pixel."""
    all_rows = (1 << h) - 1
    coverage = ((1 << body[1]) - 1) ^ ((1 << body[0]) - 1)
    rivals = []
    for image in range(1 << (h * w)):
        first = 0
        for x in range(w):
            c = (image >> (x * h)) & all_rows
            if c == 0 and first:
                break
            first |= c
        if not first or first & coverage == coverage:
            rivals.append(image)
    result = []
    mask = (1 << len(rivals)) - 1
    for p in range(h * w):
        black = sum(1 << j for j, image in enumerate(rivals) if image & (1 << p))
        result.append((black, mask ^ black))
    return mask, result


def every_subset(n):
    """Small random cases. Search every smaller disclosure against all rivals."""
    rng = Random(1705)
    h, w = 3, 4
    counts = Counter()
    for _ in range(n):
        body = (rng.randrange(2), h)
        d = rng.randrange(1, 3)
        mask, rivals = literal(h, w, body)
        ink = []
        paper = []
        losses = []
        for x in range(w):
            a = p = 0
            for y in range(h):
                choice = rng.choices([0, 1, 2], [7, 2, 2])[0]
                if choice == 0:
                    p |= 1 << y
                if choice == 1:
                    a |= 1 << y
                if choice != 2:
                    losses.append(rivals[x * h + y][choice])
            ink.append(a)
            paper.append(p)

        # Each bit in frontier[j] identifies a rival with >=j conflicts.
        def valid(subset, d=d, mask=mask):
            frontier = [mask] + [0] * d
            for bad in subset:
                for j in range(d, 0, -1):
                    frontier[j] |= frontier[j - 1] & bad
            return frontier[-1] == mask

        expected = None
        if valid(losses):
            for c in range(d, len(losses) + 1):
                if any(valid(q) for q in combinations(losses, c)):
                    expected = c
                    break
        solution = First(ink, paper, h, body, d).solve()
        actual = solution["observations"] if solution else None
        assert expected == actual, (ink, paper, h, body, d, expected, actual)
        counts["literal"] += 1
        counts["forced"] += int(actual is not None)
    print(dict(counts), flush=True)


def all_fields(h, w, body):
    """All ternary rasters, every partial disclosure, every literal binary rival."""
    n = h * w
    if n > 12:
        raise ValueError("This exhaustive oracle is limited to twelve cells")
    mask, rivals = literal(h, w, body)
    # A ternary digit is 0 hidden, 1 paper, 2 ink. Hiding a disclosed
    # site strictly decreases the index. Store the smallest sufficient
    # disclosure for each lower index, with n+1 denoting infeasibility.
    power = [3 ** (n - 1 - i) for i in range(n)]
    limit = body[1] - body[0]
    best = [bytearray([n + 1]) * (3**n) for _ in range(limit)]
    counts = Counter()
    for index, labels in enumerate(product(range(3), repeat=n)):
        ink = [0] * w
        paper = [0] * w
        children = []
        flags = [mask] + [0] * limit
        for i, label in enumerate(labels):
            if not label:
                continue
            x, y = divmod(i, h)
            if label == 1:
                paper[x] |= 1 << y
            else:
                ink[x] |= 1 << y
            children.append(index - power[i] * label)
            bad = rivals[i][label - 1]
            for d in range(limit, 0, -1):
                flags[d] |= flags[d - 1] & bad
        counts["fields"] += 1
        for d, full in enumerate(flags[1:], start=1):
            problem = First(ink, paper, h, body, d)
            assert problem.possible == (full == mask), (ink, paper, body, d)
            if full != mask:
                break  # larger d are all impossible
            table = best[d - 1]
            value = min(len(children), min(table[i] for i in children))
            table[index] = value
            counts["forced"] += 1
            lower, chosen = problem.arithmetic()
            assert lower <= value <= cost(chosen)
            if lower == cost(chosen):
                counts["arithmetic"] += 1
            else:
                result = problem.solve()
                assert d > 1 and result["exact"] and result["observations"] == value
                chosen = result["chosen"]
            check_mask(problem, ink, paper, body, chosen)
            # Re-index the proposed disclosure as its own ternary image.
            # Its literal optimum is known already because hiding sites
            # decreases the index. This validates the witness separately
            # from its size without using interval costs.
            disclosed = sum(
                power[i] * label
                for i, label in enumerate(labels)
                if chosen[i // h] & (1 << (i % h))
            )
            assert table[disclosed] == value
    print(h, w, body, dict(counts), flush=True)
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cases", type=int, default=100)
    p.add_argument("--literal", type=int, default=40)
    p.add_argument("--all-grids", action="store_true", help="Exhaustive 3×4 and 4×3 comparison")
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions must be enabled")
    every_subset(args.literal)
    random_fields(args.cases)
    if args.all_grids:
        for h, w in ((3, 4), (4, 3)):
            all_fields(h, w, (0, h))
