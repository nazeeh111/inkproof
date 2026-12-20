"""Smallest pixel subset forcing an ordered pattern of visible strokes.

For each digit to count as tall we need one stroke outside the point
zone. Every mark, including a potential point, needs ink. Between marks
we require one completely empty column. The exact optimization below
covers arbitrary hidden pixels and an inclusive mismatch budget.

This certificate concerns a subsequence of columns. It identifies a gap
only in conjunction with a declared number of separated digit runs and
an optional point in the given band. It never identifies the digits.
"""

from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from itertools import combinations_with_replacement
from math import comb

import numpy as np

from .positions import position_set

VERSION = "inkproof.disclosure/1"


def _pattern(digits, slot):
    # Last run has to be a digit, since trailing punctuation is excluded.
    return "P".join("A" if i in (slot, digits) else "T" for i in range(digits + 1))


def _tokens(gray, levels, zone, d):
    """A = ink, T = ink outside zone, P = a completely paper column."""
    dark = gray <= levels[0]
    blank = (gray >= levels[1]).all(0)
    lo, hi = zone
    for x in range(gray.shape[1]):
        if blank[x]:
            yield ("P", x, None)
            continue
        # One observation outside the band covers both positive roles.
        # No more than d dark sites in a column can help.
        yy = sorted(map(int, np.flatnonzero(dark[:, x])), key=lambda y: lo <= y < hi)
        for y in yy[:d]:
            yield ("A" if lo <= y < hi else "T", x, y)


@lru_cache(maxsize=8)
def _moves(pattern, d):
    """State i stores d matched prefix lengths in increasing order.

    The j-th longest prefix needs at least j disagreements to destroy.
    Advancing every possible prefix together enforces the per-role capacity
    of one observation. Two successive roles never accept the same token.
    """
    m = len(pattern)
    count = comb(m + d, d)
    # Rank the nondecreasing tuples by the combinatorial number system.
    tables = np.array(
        [[comb(k + i, i + 1) for k in range(m + 1)] for i in range(d)], dtype=np.int64
    )
    lengths = np.asarray(list(combinations_with_replacement(range(m + 1), d)), dtype=np.int32)
    slots = np.arange(d)
    ranks = tables[slots, lengths]
    order = ranks.sum(1)
    avail = lengths < np.c_[lengths[:, 1:], np.full(count, m)]
    moves = {}
    for token in "PAT":
        allowed = np.array([r == token or (token == "T" and r == "A") for r in pattern] + [False])
        after = lengths + (avail & allowed[lengths])
        index = np.empty(count, dtype=np.int32)
        index[order] = tables[slots, after].sum(1)
        index.setflags(write=False)
        moves[token] = index
    return moves


def _distance(pattern, tokens):
    # Minimum disagreements needed to prevent each prefix from occurring.
    best = [len(tokens) + 1] + [0] * len(pattern)
    for token, _, _ in tokens:
        for i in range(len(pattern), 0, -1):
            if pattern[i - 1] == token or (token == "T" and pattern[i - 1] == "A"):
                best[i] = min(best[i] + 1, best[i - 1])
    return best[-1]


def _minimum(pattern, tokens, height, d, detail):
    if _distance(pattern, tokens) < d:
        return None, []
    states = comb(len(pattern) + d, d)
    if states > 125000 or states * len(tokens) > 65000000:
        raise ValueError("Use a shorter pattern or smaller edit budget for exact disclosure")
    steps = _moves(pattern, d)
    choice = []
    inf = 1_000_000
    remaining = np.full(states, inf, dtype=np.int32)
    remaining[-1] = 0
    for token, _, _ in reversed(tokens):
        take = remaining[steps[token]] + (height if token == "P" else 1)
        if detail:
            choice.append(np.packbits(take <= remaining))
        remaining = np.minimum(remaining, take)
    minimum = int(remaining[0])
    if minimum >= inf:
        raise ArithmeticError("All observations passed but no disclosure did")
    chosen = []
    if detail:
        state = 0
        for event, bits in zip(tokens, reversed(choice), strict=True):
            if int(bits[state // 8]) & (128 >> (state % 8)):
                state = int(steps[event[0]][state])
                chosen.append(event)
        if state != states - 1 or _distance(pattern, chosen) < d:
            raise ArithmeticError("Disclosure is incomplete")
    return minimum, chosen


def minimum_pattern(gray, digits, slot, *, zone, levels, budget=1, detail=True):
    """Minimum disclosure for one specified pattern alone.

    Supply a fixed point zone [top,bottom) and thresholds before asking
    the question. The receipt deliberately omits the undisclosed samples.
    A guarantee need not be achievable on another crop or under refitting.
    """
    if (
        not isinstance(gray, np.ndarray)
        or np.ma.isMaskedArray(gray)
        or gray.dtype != np.uint8
        or gray.ndim != 2
        or not 0 < gray.size <= 32768
    ):
        raise ValueError("Expected up to 32,768 grayscale samples")
    if (
        type(digits) is not int
        or not 1 <= digits <= 20
        or type(slot) is not int
        or not 0 <= slot < digits
        or type(budget) is not int
        or not 0 <= budget <= 32768
        or type(detail) is not bool
    ):
        raise ValueError("Check digit count, position and budget")
    for pair in (zone, levels):
        if (
            not isinstance(pair, (tuple, list))
            or len(pair) != 2
            or not all(type(v) is int for v in pair)
        ):
            raise ValueError("Expected two integer endpoints")
    h, w = gray.shape
    if not 0 <= zone[0] < zone[1] <= h or not 0 <= levels[0] < levels[1] <= 255:
        raise ValueError("Invalid observation zone or cutoffs")
    d = budget + 1
    pattern = _pattern(digits, slot)
    tokens = list(_tokens(gray, levels, zone, d))
    minimum, chosen = _minimum(pattern, tokens, h, d, detail)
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
        status="forced" if minimum is not None else "insufficient",
        observations=minimum,
    )
    if minimum is not None and detail:
        ink = [[x, y, int(gray[y, x])] for kind, x, y in chosen if kind != "P"]
        paper = [[x, gray[:, x].tolist()] for kind, x, _ in chosen if kind == "P"]
        if len(ink) + h * len(paper) != minimum:
            raise ArithmeticError("Incorrect observation count")
        record.update(ink=ink, paper=paper)
    return record


def disclose_point(gray, digits, *, style="baseline", budget=1, levels=None, detail=True):
    """Only report a position with a full fit *and* a sparse proof of location.

    The pattern is valid independently of the hidden pixels. To interpret it
    as a point we additionally need the supplied count, separated runs, no
    trailing punctuation, and the fixed vertical zone. The undisclosed source
    is needed to check provenance and compatibility of the geometric model.
    """
    if np.ma.isMaskedArray(gray) or type(detail) is not bool:
        raise ValueError("Use an unmasked source and a Boolean detail option")
    result = position_set(gray, digits, style=style, levels=levels, budget=budget, detail=False)
    chosen = result["position"]
    record = dict(
        schema="inkproof.disclosed-point/1",
        size=result["size"],
        sha256=result["sha256"],
        digits=digits,
        style=style,
        levels=result["levels"],
        budget=budget,
        status="abstain",
        position=None,
        reason=result["reason"],
        compatible=result["compatible"],
        proof=None,
    )
    if chosen is None:
        return record
    if chosen < 0:
        return dict(record, reason="no_mark")
    proof = minimum_pattern(
        gray,
        digits,
        chosen,
        levels=result["levels"],
        zone=result["zones"]["point"],
        budget=budget,
        detail=detail,
    )
    if proof["status"] != "forced":
        return dict(record, reason="no_sparse_proof", proof=proof)
    return dict(
        record, status="forced", position=chosen, reason="full_fit_and_pattern", proof=proof
    )
