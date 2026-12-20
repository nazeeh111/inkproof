"""Construct distinguishable cut states and exact rank witnesses.

This program only queries the direct CTC predicate. It uses no probability
engine, numerical linear algebra, real images, language model or OCR data.
"""

from __future__ import annotations

from functools import lru_cache
from itertools import product

A = 1
B = 2
GAP = 0


def raw(word, n):
    """One blank after each intended emission, padded with blank frames."""
    data = tuple(value for c in word for value in (c, GAP))
    assert len(data) <= n
    return data + (GAP,) * (n - len(data))


def dimensions(m):
    return 2 * m + 2, 2 * m + 2, 2 * m + 4, 2 * m + 2


@lru_cache(maxsize=10000)
def chunk(piece, split, prior):
    emissions = [
        (t, z) for t, z in enumerate(piece) if z != GAP and z != (piece[t - 1] if t else prior)
    ]
    return bytes(z for _, z in emissions), sum(t < split for t, _ in emissions)


def accepted(word, first, second):
    left, mid1, mid2, tail = dimensions(len(word))
    assert len(first) == left + mid1 and len(second) == mid2 + tail
    front, before = chunk(first, left, GAP)
    back, after = chunk(second, mid2, first[-1])
    # After concatenation, the occurrence must start by 'before'
    # and finish on or beyond the last required symbol.
    start = max(0, len(front) + after - len(word))
    end = before + len(word)
    return int((front + back).find(bytes(word), start, end) >= 0)


def unary(m, c=5):
    """All possible masks and last raw classes including a rejection state."""
    assert m >= 1 and c >= 2
    left, first, second, tail = dimensions(m)
    word = (A,) * m
    probes = []
    for j in range(m + 1):
        # Is upper >= j?
        probes.append((GAP,) * second + raw((A,) * (m - j), tail))
        # Is lower <= j?
        probes.append((GAP,) + raw((A,) * (m - j), second - 1) + raw(word, tail))
        # With lower equal to j, was the previous raw symbol A?
        probes.append(raw((A,) * (m - j + 1), second) + (GAP,) * tail)
    for f in range(2, c):
        probes.append((f, GAP) + raw(word, second - 2) + (GAP,) * tail)
    states = []
    for upper in range(m + 1):
        for lower in range(upper + 1):
            prefix = raw((A,) * (upper - lower), left)
            states.append(prefix + raw((A,) * lower, first))
            if lower:
                states.append(prefix + raw((A,) * (lower - 1), first - 1) + (A,))
            elif upper:
                states.append(raw((A,) * (upper - 1), left - 1) + (A,) * (first + 1))
    for f in range(2, c):
        states.append((f,) * (left + first))
    states.append((GAP,) * left + raw((A,) * (m + 1), first))
    signatures = {bytes(accepted(word, pre, post) for post in probes) for pre in states}
    assert len(signatures) == len(states) == (m + 1) * (m + 2) + c - 2
    return len(states)


def rank(m, c=7):
    """Verify an integral triangular block after row differences."""
    assert m >= 3 and c >= 3
    k = (m - 1) // 2
    block = (B,) * (m - 2 * k)
    word = (A,) * k + block + (A,) * k
    left, first, second, tail = dimensions(len(word))
    labels = [(i, x) for i in range(k) for x in range(i + 1, k + 1)]
    prefixes = {}
    suffixes = {}
    for i, x in labels:
        for j in (i, i + 1):
            before = (A,) * k + block + (A,) * (x - j)
            prefixes[0, j, x] = raw(before, left) + raw((A,) * j, first)
            if j:
                end = raw(before, left) + raw((A,) * (j - 1), first - 1) + (A,)
            else:
                end = raw(before[:-1], left - 1) + (A,) * (first + 1)
            prefixes[1, j, x] = end
        q = k + 1 - x
        after = raw((A,) * (k - i - q) + block + (A,) * k, tail)
        suffixes[0, i, x] = (GAP,) + raw((A,) * q, second - 1) + after
        suffixes[1, i, x] = raw((A,) * q, second) + after

    # For each pair (i,x), subtract row (i+1,x) from row (i,x).
    # The two diagonal blocks are equal, before accounting for a repeated
    # A across the cut. Subtracting the top block from the lower one then
    # gives a zero lower-left block and a negative unit triangular block.
    for (i, x), (p, z) in product(labels, repeat=2):
        for prev, nxt in product((0, 1), repeat=2):
            post = suffixes[nxt, p, z]
            pos = accepted(word, prefixes[prev, i, x], post)
            neg = accepted(word, prefixes[prev, i + 1, x], post)
            d = prev * nxt
            assert pos == int(p + d <= x and (x < z + d or i <= p + d))
            assert pos - neg == int(p + d == i and z + d <= x)

    # A foreign letter must repeat the last raw class across the cut.
    # The upper-right block is zero and lower-right block is the identity.
    for f in range(3, c):
        post = (f, GAP) + raw(word, second - 2) + (GAP,) * tail
        assert all(not accepted(word, pre, post) for pre in prefixes.values())
        for g in range(3, c):
            assert accepted(word, (g,) * (left + first), post) == int(f == g)
    return 2 * len(labels) + c - 3


def census(nmax=11):
    count = 0
    for n in range(nmax + 1):
        for word in product((A, B), repeat=n):
            count += 1
            for j in range(n + 1):
                chain = [u for u in range(j + 1) if word[:u] == word[j - u : j]]
                cost = sum(len({word[q] for q in chain if cut <= q < n}) for cut in chain)
                assert cost <= 5 * j + 1
                assert len({word[q] for q in chain if j < 2 * q < 2 * j}) <= 1
    return count


if __name__ == "__main__":
    print("Binary targets", census(), flush=True)
    for m in (1, 2, 3, 4, 8, 16, 32):
        print(
            "Unary target",
            m,
            "classes",
            5,
            "distinguishable states",
            unary(m),
            flush=True,
        )
    for k in (3, 4, 5, 9, 16, 25, 31, 32):
        print(
            "Compound target",
            k,
            "classes",
            7,
            "rank at least",
            rank(k),
            flush=True,
        )
