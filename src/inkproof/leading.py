"""Certify that the first occupied run cannot be a body-height character.

No count, glyph labels, shape templates, point zone, later run structure,
or candidate string is used. Supply a fixed half-open band of mandatory
rows. The rival is an empty field or any field whose first continuous run
of occupied columns crosses every row of this band. All later ink is free.
"""

from __future__ import annotations

from hashlib import sha256

import numpy as np

VERSION = "inkproof.leading/1"


def _best(dark, paper, body):
    """Sweep the first crossing of blank column and missing row counts."""
    top, bottom = body
    w = dark.shape[1]
    free = (~paper[top:bottom]).astype(np.int32)
    walls = paper.all(0).astype(np.int32)
    mass = dark.sum(0, dtype=np.int32)
    # Erase all known ink as an always-available empty explanation.
    score, span = int(mass.sum()), None
    if score == 0:
        return score, span
    counts = np.zeros(bottom - top, dtype=np.int32)
    end = gaps = paid = 0
    for start in range(w):
        if paid >= score:
            break
        while end < w and (end == start or gaps < np.count_nonzero(counts == 0)):
            counts += free[:, end]
            gaps += int(walls[end])
            end += 1
        cost = paid + max(gaps, int(np.count_nonzero(counts == 0)))
        if cost < score:
            score, span = cost, [start, end]
        if end > start + 1:
            before = int(np.count_nonzero(counts == free[:, end - 1]))
            earlier = paid + max(gaps - int(walls[end - 1]), before)
            if earlier < score:
                score, span = earlier, [start, end - 1]
        counts -= free[:, start]
        gaps -= int(walls[start])
        paid += int(mass[start])
    return score, span


def _completion(dark, paper, body, span):
    """Unlisted uncertain pixels may be assigned freely outside the rival."""
    a = dark.copy()
    if span is None:
        a[:] = False
    else:
        start, end = span
        a[:, :start] = False
        a[:, start:end] = ~paper[:, start:end]
        top, bottom = body
        rows = (top + np.flatnonzero(~a[top:bottom, start:end].any(1))).tolist()
        cols = (start + np.flatnonzero(~a[:, start:end].any(0))).tolist()
        for i in range(max(len(rows), len(cols))):
            a[rows[i] if i < len(rows) else top, cols[i] if i < len(cols) else start] = True
    return a


def _evidence(dark, paper, body, d):
    """Use the sharp quota when possible. Keep a sufficient fallback."""
    h, w = dark.shape
    top, bottom = body
    xs, ys = np.nonzero(dark.T)
    x0 = int(xs[0])
    ink = np.zeros_like(dark)
    ink[ys[:d], xs[:d]] = True
    walls = np.flatnonzero(paper.all(0))
    after = walls[walls >= x0]
    candidates = []
    if len(after) >= d:
        stop = int(after[d - 1])
        candidates.append((d * (h + stop - d + 2), stop, after[:d]))
    if int(paper[top:bottom, x0:].all(1).sum()) >= d:
        candidates.append((d * (w + 1), w, []))
    lower = min(t[0] for t in candidates)
    best = None
    for size, stop, bars in candidates:
        eligible = top + np.flatnonzero(paper[top:bottom, :stop].all(1))
        if len(eligible) < d:
            continue
        selected = np.zeros_like(dark)
        selected[eligible[:d], :stop] = True
        if len(bars):
            selected[:, bars] = True
        if _best(ink, selected, body)[0] >= d:
            if int(selected.sum()) + d != size:
                raise ArithmeticError("Wrong certificate cost")
            if size == lower:
                return ink | selected, lower
            best = selected

    # For each possible start, retain the first t barriers and t whole
    # rows up to the last barrier. Favor rows already paid for. This
    # constructs a sufficient proof even when there is no common row set.
    selected = np.zeros_like(dark)
    for start in range(int(xs[d - 1]) + 1):
        t = d - int(np.searchsorted(xs, start))
        bars = walls[walls >= start][:t]
        stop = int(bars[-1]) if len(bars) == t else w
        selected[:, bars] = True
        if stop <= start:
            continue
        good = top + np.flatnonzero(paper[top:bottom, start:stop].all(1))
        if len(good) < t:
            raise ArithmeticError("Missing required blank rows")
        existing = selected[good, start:stop].sum(1)
        selected[good[np.argsort(-existing, kind="stable")[:t]], start:stop] = True
    if best is not None and int(best.sum()) < int(selected.sum()):
        selected = best
    return ink | selected, lower


def first_run(gray, *, body, levels=(80, 176), budget=1, detail=True):
    """Test a full-height start, returning a sparse proof or a rival.

    The statement concerns fixed row coverage only. Interpreting a short
    first run as punctuation requires separate evidence about the field.
    A stain or broken digit can give the same result. The level pair gives
    the last certain ink value and the first certain paper value.
    """
    if (
        not isinstance(gray, np.ndarray)
        or np.ma.isMaskedArray(gray)
        or gray.dtype != np.uint8
        or gray.ndim != 2
        or not 0 < gray.size <= 32768
        or gray.shape[1] > 512
    ):
        raise ValueError("Use up to 32,768 unmasked grayscale samples, at most 512 wide")
    if type(detail) is not bool or type(budget) is not int or not 0 <= budget <= 32768:
        raise ValueError("Use an integer budget and Boolean detail")
    for pair in (levels, body):
        if (
            not isinstance(pair, (tuple, list))
            or len(pair) != 2
            or not all(type(x) is int for x in pair)
        ):
            raise ValueError("Use pairs of integer coordinates and levels")
    h, w = gray.shape
    if not 0 <= body[0] < body[1] <= h or not 0 <= levels[0] < levels[1] <= 255:
        raise ValueError("Invalid row band or cutoffs")
    gray = np.asarray(gray)
    dark = gray <= levels[0]
    paper = gray >= levels[1]
    distance, span = _best(dark, paper, body)
    result = dict(
        schema=VERSION,
        size=[w, h],
        sha256=sha256(gray.tobytes()).hexdigest(),
        body=list(body),
        levels=list(levels),
        budget=budget,
        distance=distance,
        interval=span,
        status="insufficient",
    )
    if detail:
        mask = _completion(dark, paper, body, span)
        edits = dark & ~mask | paper & mask
        if int(edits.sum()) != distance:
            raise ArithmeticError("Rival failed the distance check")
        result["edits"] = [[int(x), int(y), int(mask[y, x])] for y, x in np.argwhere(edits)]
    if distance <= budget:
        return result
    chosen, lower = _evidence(dark, paper, body, budget + 1)
    count = int(chosen.sum())
    local = _best(dark & chosen, paper & chosen, body)[0]
    if count < lower or local <= budget or np.any(chosen & ~(dark | paper)):
        raise ArithmeticError("Invalid sparse evidence")
    result.update(
        status="forced", observations=count, lower_bound=lower, minimum_proved=count == lower
    )
    if detail:
        result["samples"] = [[int(x), int(y), int(gray[y, x])] for x, y in np.argwhere(chosen.T)]
    return result
