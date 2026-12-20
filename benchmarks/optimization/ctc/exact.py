"""Independent integer-weight CTC window oracle.

The state stores only a literal tuple (longest still available suffix),
the number of emissions since the left cut, and the previous raw class.
Do not collapse different nonmatching classes. A state that has already
won can forget even that last class because every continuation succeeds.
"""

from collections import defaultdict
from fractions import Fraction
from functools import cache
from itertools import product
from math import prod


def event(raw, text, left, right, blank=0):
    """Direct definition, including an empty word or crossing cuts."""
    symbols = [(c, t) for t, c in enumerate(raw) if c != blank and (t == 0 or c != raw[t - 1])]
    emitted = tuple(c for c, t in symbols)
    early = sum(t < left for c, t in symbols)
    required = sum(t < right for c, t in symbols)
    for i in range(0, early + 1):
        end = i + len(text)
        if required <= end <= len(emitted) and emitted[i:end] == tuple(text):
            return True
    return False


def direct(weights, text, left, right, blank=0):
    """Reference enumeration. Slow for sequences over eight frames."""
    c = len(weights[0])
    den = prod(map(sum, weights))
    result = 0
    for raw in product(range(c), repeat=len(weights)):
        if event(raw, text, left, right, blank):
            result += prod(row[s] for row, s in zip(weights, raw, strict=True))
    return Fraction(result, den)


def oracle(weights, text, left, right, blank=0):
    """All weights are nonnegative Python integers. Work without float operations."""
    text = tuple(text)
    prefixes = {text[:k] for k in range(len(text) + 1)}

    @cache
    def shift(suffix, raw):
        candidate = suffix + (raw,)
        while candidate not in prefixes:
            candidate = candidate[1:]
        return candidate

    live = {((), 0, blank): 1}
    won = 0
    denominator = 1
    for t, frame in enumerate(weights):
        row = [(i, p) for i, p in enumerate(frame) if p]
        if not row or any(type(n) is not int or n < 0 for n in frame):
            raise ValueError("Supply rows of nonnegative integers with positive sum")
        total = sum(frame)
        denominator *= total
        won *= total
        next_live = defaultdict(int)
        for (suffix, count, last), mass in live.items():
            if suffix == text and t >= right:
                won += total * mass
                continue
            for raw, weight in row:
                new_suffix, req = suffix, count
                if raw not in (blank, last):
                    new_suffix = shift(suffix, raw)
                    req += int(t >= left)
                if len(new_suffix) >= req:
                    next_live[new_suffix, req, raw] += weight * mass
        live = next_live
    won += sum(mass for (s, _, _), mass in live.items() if s == text)
    return Fraction(won, denominator)
