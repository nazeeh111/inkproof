"""Sparse frontier and lower bounds for an alternating disclosure pattern.

Only a sequence of unit events is required. Event P costs the crop height.
A and T cost one sample. T also serves A. Roles must alternate between ink
(A or T) and P. See docs/research/frontier.md for the bounds. No external libraries.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import groupby


@dataclass(frozen=True)
class Block:
    paper: bool
    tall: int
    ids: tuple[int, ...]


def blocks(events, d):
    # Events from a run cannot match successive pattern positions.
    # Adjacent tall and wildcard ink tokens can be reordered in either
    # direction. Place tall ink first and discard the surplus.
    for paper, group in groupby(enumerate(events), key=lambda item: item[1] == "P"):
        high, low = [], []
        for i, c in group:
            if c == "T":
                if len(high) < d:
                    high.append(i)
            elif len(low) < d:
                low.append(i)
        yield Block(paper, len(high), tuple(high + low[: d - len(high)]))


def advance(x, w, d, b, q):
    """Capped distance to avoid each prefix after using q tokens."""
    if not q:
        return x
    y = list(x)
    for i, c in enumerate(w):
        if b.paper == (c == "P"):
            limit = x[i - 1] if i else d
            y[i] = min(limit, x[i] + (min(q, b.tall) if c == "T" else q))
    return tuple(y)


def greedy(bs, w, d, reverse=False):
    x = (0,) * len(w)
    if reverse:
        w = w[::-1]
    chosen = []
    for b in reversed(bs) if reverse else bs:
        y = advance(x, w, d, b, len(b.ids))
        # Each selected token advances at least one role. The union of
        # these increments realizes the first d role-disjoint copies.
        use = max(j - i for i, j in zip(x, y, strict=True))
        chosen.extend(b.ids[:use])
        x = y
    return sorted(chosen) if x[-1] == d else None


def canonical(bs, w, d, s):
    """Try the canonical untyped optimum with mandatory tall events."""
    assert w[0] != "P" and w[-1] != "P"
    n = len(w) // 2
    need = d + n * s
    start = [0] * (need + 1)
    for i, c in enumerate(w[::2]):
        if c == "T":
            start[i * s] += 1
            start[i * s + d] -= 1
    chosen = []
    a = p = run = 0
    for b in bs:
        if b.paper:
            take = min(a - p, need - s - p, len(b.ids))
            p += take
            chosen.extend(b.ids[:take])
        else:
            # No P within the block. Flexible A roles take short ink
            # first. Distinct marks in one copy cannot share this block.
            hi, lo = 0, b.tall
            for _ in b.ids:
                if a == need or a - p == s:
                    break
                nxt = run + start[a]
                if nxt == 0 and lo < len(b.ids):
                    chosen.append(b.ids[lo])
                    lo += 1
                elif hi < b.tall:
                    chosen.append(b.ids[hi])
                    hi += 1
                else:
                    break
                run = nxt
                a += 1
    if (a, p) == (need, need - s):
        return sorted(chosen)


def shape(w, tall):
    """Return the largest alternating subpattern with one kind of ink.

    Preserve the last role type for suffix-capacity queries. P-only
    projections use one paper token and no ink.
    """
    ink = [i for i, c in enumerate(w) if c == "T" or (not tall and c == "A")]
    if not ink:
        return (0, 1, True) if "P" in w else (0, 0, True)
    left = int("P" in w[: ink[0]])
    right = int("P" in w[ink[-1] + 1 :])
    return len(ink), len(ink) - 1 + left + right, bool(right)


class Capacities:
    """Scan the suffix in reverse. For each capacity record the maximal
    number of consumptions (odd target) and restorations (even target).
    """

    def __init__(self, d):
        self.d = d
        self.states = {
            (t, last): ([0] * (d + 1), [0] * (d + 1))
            for t in (True, False)
            for last in (True, False)
        }

    def include(self, b):
        for (tall, last), (used, count) in self.states.items():
            size = b.tall if tall and not b.paper else len(b.ids)
            if not size:
                continue
            if b.paper == last:
                for s in range(1, self.d + 1):
                    take = min(size, s - used[s])
                    used[s] += take
                    count[s] += take
            else:
                for s in range(1, self.d + 1):
                    used[s] = max(0, used[s] - size)

    def quota(self, tall, request, form):
        a, p, last = form
        if request == 0 or a + p == 0:
            return 0, 0, 0
        used, count = self.states[tall, last]
        for s in range(1, request + 1):
            maximum = count[s] if a != p else count[s] - used[s]
            if maximum >= request + (max(a, p) - 1) * s:
                return (
                    request + (a - 1) * s if a else 0,
                    request + (p - 1) * s if p else 0,
                    s,
                )
        raise ArithmeticError("Projected alternating pattern was not feasible")


def solve(events, pattern, d, height, *, stats=None, limit=1000000):
    """Return (min cost, original token indices), or None if infeasible."""
    w = pattern
    if not (
        type(w) is str
        and w
        and w[0] != "P"
        and w[-1] != "P"
        and all((i % 2 == 1) == (c == "P") and c in "ATP" for i, c in enumerate(w))
    ):
        raise ValueError("Pattern must start and end with ink and alternate with P")
    if (
        type(events) is not str
        or any(c not in "ATP" for c in events)
        or any(type(v) is not int or v < 1 for v in (d, height, limit))
    ):
        raise ValueError("Check tokens and positive request and height")
    if stats is None:
        stats = {}
    bs = tuple(blocks(events, d))
    stats.update(route="preparing", transitions=0, peak=0)
    if len(bs) * (d + len(w)) > max(limit, 1_000_000):
        stats.update(route="limit")
        raise ValueError("Preparation work limit")
    witness = greedy(bs, w, d)
    if witness is None:
        stats.update(route="infeasible")
        return None

    def price(chosen):
        return sum(height if events[j] == "P" else 1 for j in chosen)

    witness = min((witness, greedy(bs, w, d, True)), key=price)
    ub = price(witness)
    caps = Capacities(d)
    x = (0,) * len(w)
    thresholds = [(d,) * len(w)]
    for b in reversed(bs):
        x = advance(x, w[::-1], d, b, len(b.ids))
        thresholds.append(tuple(d - v for v in reversed(x)))
        caps.include(b)
    low_i, low_p, s = caps.quota(False, d, shape(w, False))
    projected = caps.quota(True, d, shape(w, True))
    lower_bound = max(low_i, projected[0]) + height * max(low_p, projected[1])
    stats.update(base=low_i + height * low_p, projected=lower_bound, upper=ub)
    if ub == lower_bound:
        stats.update(route="greedy")
        return ub, witness
    # Larger capacities may offer cheaper upper bounds if the canonical
    # optimum fails. This heuristic never removes feasible optima.
    for p in range(s, min(s + 3, d) + 1):
        alt = canonical(bs, w, d, p)
        if alt and price(alt) < ub:
            ub = price(alt)
            witness = alt
    if ub == lower_bound:
        stats.update(route="canonical")
        return ub, witness
    # Each state records a disclosure of prefix blocks. For efficiency
    # store its trace as nested pairs of (previous trace, emitted indices).
    stats.update(route="sparse")
    origin = (0,) * len(w)
    target = (d,) * len(w)
    active = {origin: (0, ())}
    for b, required in zip(bs, thresholds[-2::-1], strict=True):
        price_unit = height if b.paper else 1
        out = {}
        for state, (cost, trace) in active.items():
            # Demand from the remaining source after this block.
            lo = max(t - u for t, u in zip(required, state, strict=True))
            # Select no more than needed to maximize role progress.
            end = advance(state, w, d, b, len(b.ids))
            hi = max(t - u for t, u in zip(end, state, strict=True))
            for q in range(max(0, lo), hi + 1):
                stats["transitions"] += 1
                if stats["transitions"] > limit:
                    stats.update(route="limit")
                    raise ValueError("Frontier work limit")
                paid = cost + q * price_unit
                if paid >= ub:
                    break
                y = advance(state, w, d, b, q)
                if any(a < t for a, t in zip(y, required, strict=True)):
                    continue
                if y in out and out[y][0] <= paid:
                    continue

                # Longest remaining chains of comparable role/rank pairs.
                # Such ordered cells cannot share any observation.
                def chain(start, y=y):
                    return max(
                        (
                            d - y[i] + (len(w) - 1 - i) // 2
                            for i in range(start, len(w), 2)
                            if y[i] < d
                        ),
                        default=0,
                    )

                if paid + chain(0) + height * chain(1) >= ub:
                    continue
                ext = (trace, b.ids[:q]) if q else trace
                if y == target:
                    ub = paid
                    witness = []
                    while ext:
                        ext, ids = ext
                        witness.extend(ids)
                    witness.sort()
                    if ub == lower_bound:
                        return ub, witness
                else:
                    out[y] = paid, ext
        active = out
        stats["peak"] = max(stats["peak"], len(out))
        if not active:
            break
    return ub, witness


def minimum(pattern, tokens, height, d, detail):
    """Adapter for the existing private _minimum call."""
    events = "".join(token[0] for token in tokens)
    out = solve(events, pattern, d, height)
    if out is None:
        return None, []
    value, indices = out
    return value, [tokens[i] for i in indices] if detail else []


def ordered_pattern(gray, digits, slot, *, zone, levels, budget=1):
    """Solve without allocating the complete combinatorial state space.

    The result follows the same disclosure schema as minimum_pattern.
    A resource-limit error is distinct from mathematical infeasibility.
    """
    from hashlib import sha256

    import numpy as np

    from .disclosure import VERSION, _distance, _pattern, _tokens

    if (
        not isinstance(gray, np.ndarray)
        or np.ma.isMaskedArray(gray)
        or gray.ndim != 2
        or gray.dtype != np.uint8
        or not 0 < gray.size <= 32768
    ):
        raise ValueError("Use up to 32,768 8-bit samples")
    if (
        type(digits) is not int
        or not 1 <= digits <= 20
        or type(slot) is not int
        or not 0 <= slot < digits
        or type(budget) is not int
        or not 0 <= budget <= 32768
    ):
        raise ValueError("Invalid digit count, slot or budget")
    for pair in (zone, levels):
        if (
            not isinstance(pair, (tuple, list))
            or len(pair) != 2
            or not all(type(v) is int for v in pair)
        ):
            raise ValueError("Expected a pair of integer endpoints")
    h, w = gray.shape
    if not 0 <= zone[0] < zone[1] <= h or not 0 <= levels[0] < levels[1] <= 255:
        raise ValueError("Invalid observation zone or cutoffs")
    d = budget + 1
    pattern = _pattern(digits, slot)
    tokens = list(_tokens(gray, levels, zone, d))
    count, chosen = minimum(pattern, tokens, h, d, True)
    record = dict(
        schema=VERSION,
        sha256=sha256(gray.tobytes()).hexdigest(),
        size=[w, h],
        zone=list(zone),
        levels=list(levels),
        digits=digits,
        slot=slot,
        budget=budget,
        pattern=pattern,
        status="forced" if count is not None else "insufficient",
        observations=count,
    )
    if count is None:
        if _distance(pattern, tokens) >= d:
            raise ArithmeticError("Solver missed a feasible pattern")
        return record
    ink = [[x, y, int(gray[y, x])] for kind, x, y in chosen if kind != "P"]
    paper = [[x, gray[:, x].tolist()] for kind, x, _ in chosen if kind == "P"]
    if len(ink) + h * len(paper) != count or _distance(pattern, chosen) < d:
        raise ArithmeticError("Inconsistent ordered disclosure")
    return dict(record, ink=ink, paper=paper)
