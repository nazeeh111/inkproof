"""CTC probability that exterior emissions can explain an extra prefix or suffix.

Collapse a path normally, retaining the frame of each *new* emitted token.
A path is compatible if it contains the entire requested token sequence
contiguously, with every preceding emission strictly before left and every
following emission at or after right. Count each path once even when several
splits work. The two cutoffs refer to output frames, not source pixels.
"""

from __future__ import annotations

import math

import numpy as np


def _prepare(frames, labels, blank=0):
    a = np.asarray(frames)
    if (
        a.ndim != 2
        or not 1 <= a.shape[0] <= 1024
        or not 2 <= a.shape[1] <= 100000
        or a.size > 20_000_000
        or a.dtype.kind not in "iuf"
    ):
        raise ValueError("Expected a bounded frame-by-class array of probabilities")
    if type(blank) is not int or not 0 <= blank < a.shape[1]:
        raise ValueError("Invalid blank index")
    if (
        not isinstance(labels, (list, tuple))
        or len(labels) > 32
        or any(type(j) is not int or j == blank or j < 0 or j >= a.shape[1] for j in labels)
    ):
        raise ValueError("Use at most 32 nonblank class indices")
    if not np.isfinite(a).all() or a.min() < 0 or a.max() > 1:
        raise ValueError("Expected probabilities")
    totals = a.sum(axis=1, dtype=np.float64)
    if np.max(np.abs(totals - 1)) > 2e-4:
        raise ValueError("Frame mass must sum to one up to model rounding")
    # In the automaton, bit k indicates that k labels have been matched.
    matches = {}
    for i, label in enumerate(labels):
        matches[label] = matches.get(label, 0) | (1 << i)
    indices = [blank, *matches]
    data = a[:, indices] / totals[:, None]
    return (a, totals, indices, data, [*matches.values()], 1 << len(labels))


def _mass(prepared, left, right):
    frames, totals, indices, chosen, masks, done = prepared
    steps, classes = frames.shape
    if not all(type(x) is int and 0 <= x <= steps for x in (left, right)):
        raise ValueError("Cutoffs must be integers within the frame sequence")
    # One row for every set of still possible prefix lengths. Index zero
    # holds paths ending on blank. The rest remember the actual class to
    # suppress an immediate repetition. Classes outside the target require
    # their own vector only for the set {0}. Never merge all such classes
    # into a new single character: on crossing a boundary they can repeat.
    k = len(indices)
    active = {1: [1.0] + [0.0] * (k - 1)}
    foreign = None
    tail = success = 0.0
    for t, row in enumerate(chosen.tolist()):
        start = t < left
        result = {}
        alive = []
        for bits, weights in active.items():
            other = tail if bits == 1 else 0.0
            all_paths = math.fsum(weights) + other
            if bits & done and t >= right:
                success += all_paths
                if bits == 1:
                    foreign = None
                continue
            alive.append(all_paths)
            target = result.setdefault(bits, [0.0] * k)
            target[0] += row[0] * all_paths
            for i, mask in enumerate(masks, 1):
                if not row[i]:
                    continue
                # Same raw label repeats without emitting a second symbol.
                target[i] += weights[i] * row[i]
                advanced = ((bits & mask) << 1) | int(start)
                if advanced:
                    dest = result.setdefault(advanced, [0.0] * k)
                    from_other = math.fsum(weights[:i] + weights[i + 1 :]) + other
                    dest[i] += from_other * row[i]
        tail = 0.0
        if start and alive:
            # Any symbol not present in the target leaves only the empty
            # prefix viable, even when it is itself a repeat of the last.
            foreign = frames[t].astype(np.float64) * (math.fsum(alive) / totals[t])
            foreign[indices] = 0
        elif foreign is not None:
            # After the left edge, an unrelated emission kills that match.
            # The same raw class can still cross the cut without emitting.
            # NumPy 1.x may otherwise demote a scalar denominator to float32.
            foreign *= np.divide(frames[t], totals[t], dtype=np.float64)
        if foreign is not None:
            tail = float(foreign.sum())
            if tail:
                result.setdefault(1, [0.0] * k)
            else:
                foreign = None
        active = {b: v for b, v in result.items() if any(v) or (b == 1 and tail)}
        if not active:
            break
    for bits, weights in active.items():
        if bits & done:
            success += math.fsum(weights) + (tail if bits == 1 else 0.0)
    if not 0 <= success <= 1 + 1e-10:
        raise ArithmeticError("Unexpected CTC event mass")
    return min(1.0, success)


def window_mass(frames, labels, left, right, *, blank=0):
    """Return the mass of a literal with bounded extra emissions on either side.

    Inputs are probability rows from one CTC model, normalized separately
    after checking their sums. A cut uses zero-based, half-open frames.
    (0,T) requires the exact string. (T,0) allows it anywhere. A match can
    straddle either cut. The algorithm uses float64, including its limits
    on representing extremely small path masses.
    """
    return _mass(_prepare(frames, labels, blank), left, right)


def window_profile(frames, labels, left, right, *, blank=0):
    """Compare nested literal, bounded and unrestricted substring events."""
    a = _prepare(frames, labels, blank)
    n = len(a[0])
    full = _mass(a, 0, n)
    bounded = _mass(a, left, right)
    anywhere = _mass(a, n, 0)
    if full > bounded + 1e-10 or bounded > anywhere + 1e-10:
        raise ArithmeticError("Non-nested CTC results")
    return dict(literal=full, window=bounded, substring=anywhere)
