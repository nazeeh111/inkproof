"""Literal number verification with a candidate-independent source proposal.

The candidate is aligned only after extraction of ink features. None of
the labels, confidence values or alternatives can alter the fitted atlas.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .atlas import DIGITS, Field
from .comparison import Pair, compare, gray_ink
from .raster import stretch, typeset

PUNCT = ".,·+-−"
ALPHABET = DIGITS + PUNCT + " "


def literal(text):
    # Dash length is genuinely ambiguous at low resolution. Keep the original
    # in the report and abstain on a requested Unicode-only distinction.
    return text.replace("−", "-").replace(" ", "")


def reading(f: Field, *, generic=False):
    return "".join(
        str(f.readings[k].anchor if generic else f.readings[k].digit)
        if mark.kind == "digit"
        else mark.kind
        for k, mark in enumerate(f.strip.marks)
    )


def quality(f: Field, index: int):
    """Score in [0,1] for ranking only, with explicit sensitivity to weak ink."""
    m = f.strip.marks[index]
    height = f.strip.height
    size = min(1.0, max(0.0, (height - 5) / 10))
    if m.faint:
        return 0.78 * size
    if m.kind == "?":
        return 0.0
    if m.kind != "digit":
        x_left, t, r, b = m.rect
        return size * (0.55 if (b - t) * (r - x_left) < 4 else 0.98) * (0.66 if m.fragile else 1.0)
    rd = f.readings[index]
    margin = np.clip(rd.margin / 0.062, 0.0, 1.0)
    fit = np.clip((0.23 - float(rd.costs.min())) / 0.135, 0.0, 1.0)
    votes = float(np.mean(rd.voters == rd.digit))
    consensus = 0.62 + 0.38 * votes
    return float(size * consensus * fit * (0.33 + 0.67 * margin) * (0.68 if m.fragile else 1.0))


def _cost(f: Field, i: int, c: str):
    mark = f.strip.marks[i]
    if mark.kind == "digit" and c in DIGITS:
        cst = f.readings[i].costs
        return float(cst[int(c)] - cst.min())
    if mark.kind == c:
        return 0.0
    if mark.kind in ".,·" and c in ".,·":
        return 0.085
    if mark.kind == "?":
        return 0.08
    return 0.23


@dataclass(frozen=True)
class Step:
    index: int
    shape: str
    claim: str
    cost: float


def align(f: Field, text: str, observed: str | None = None):
    """Minimum cost monotone alignment. A gap can remove either side."""
    text = literal(text)
    obs = observed if observed is not None else reading(f)
    n, m = len(obs), len(text)
    # The common same-group case needs neither a matrix nor a length prior.
    if n == m and all((a in DIGITS) == (b in DIGITS) for a, b in zip(obs, text, strict=True)):
        return [
            Step(i, a, b, _cost(f, i, b)) for i, (a, b) in enumerate(zip(obs, text, strict=True))
        ]
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    route = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        for j in range(m + 1):
            if not (i or j):
                continue
            match = dp[i - 1][j - 1] + _cost(f, i - 1, text[j - 1]) if i * j else math.inf
            drop = dp[i - 1][j] + (0.16 if obs[i - 1] in PUNCT else 0.26) if i else math.inf
            extra = dp[i][j - 1] + (0.16 if text[j - 1] in PUNCT else 0.26) if j else math.inf
            dp[i][j] = v = min(match, drop, extra)
            route[i][j] = 0 if v == match else (1 if v == drop else 2)
    out = []
    i, j = n, m
    while i or j:
        action = route[i][j]
        prev_i = i - (action != 2)
        prev_j = j - (action != 1)
        out.append(
            Step(
                prev_i,
                obs[i - 1] if prev_i != i else "",
                text[j - 1] if prev_j != j else "",
                dp[i][j] - dp[prev_i][prev_j],
            )
        )
        i, j = prev_i, prev_j
    return out[::-1]


def _extra_bbox(f: Field, i, c):
    """Place excess type into the intervening space, without moving neighbors."""
    s = f.strip
    n = len(s.marks)
    height = s.height
    y = int(np.median([m.rect[3] for m in s.marks if m.kind == "digit"] or [s.ink.shape[0] - 1]))
    left = 0 if i == 0 else s.marks[i - 1].rect[2]
    right = s.ink.shape[1] if i == n else s.marks[i].rect[0]
    if c in ".,·":
        w = max(2, round(height * 0.155))
        h = w * (2 if c == "," else 1)
        top = y - w if c != "·" else y - round(0.52 * height)
    elif c in "+-":
        w = max(3, round(height * 0.5))
        h = w if c == "+" else max(1, round(height * 0.10))
        top = round(y - 0.43 * height - h / 2)
    else:
        h = height
        w = max(2, round(0.62 * height))
        top = y - h
    x = max(0, round((left + right - w) / 2))
    return (x, max(0, top), min(x + w, s.ink.shape[1]), min(top + h, s.ink.shape[0])), (
        right - left
    ) / w


def raster(f: Field, text: str, observed=None, *, trace=False):
    """Paint every candidate with the same independent device coordinates."""
    s = f.strip
    layer = np.zeros(s.ink.shape, np.float32)
    ops = []
    for action in align(f, text, observed):
        k, c, shape = action.index, action.claim, action.shape
        space = None
        if not c:
            if trace:
                ops.append({"slot": k, "glyph": "", "method": "blank"})
            continue
        m = s.marks[k] if shape else None
        if m:
            rect = m.rect
        else:
            rect, space = _extra_bbox(f, k, c)
        left, top, right, bottom = rect
        w = right - left
        h = bottom - top
        if w < 1 or h < 1:
            continue
        references = []
        if m and m.kind == "digit" and c in DIGITS:
            rd = f.readings[k]
            glyph = rd.templates[int(c)]
            method = rd.sources[int(c)]
            references = rd.references.get(int(c), [])
        else:
            glyph = typeset(c, f.face)
            method = f.face
            # A dot, comma and mid-dot occupy different parts of a line.
            if m and c != m.kind and c in ".,·":
                (_, y0, _, y1), _ = _extra_bbox(f, k, c)
                if y1 > y0:
                    top, bottom = y0, y1
                    h = bottom - top
        alpha = 1.0
        if m and m.faint:
            # Fixed low-contrast alternatives. The nearest exposure stratum
            # is selected from peak *source* intensity before typesetting.
            peak = float(s.ink[m.rect[1] : m.rect[3], m.rect[0] : m.rect[2]].max())
            alpha = min((0.15, 0.24, 0.36, 0.45), key=lambda v: abs(peak - v))
        stamp = stretch(glyph, w, h) * alpha
        region = layer[top:bottom, left:right]
        np.maximum(region, stamp, out=region)
        if trace:
            record = {
                "slot": k,
                "glyph": c,
                "method": method,
                "opacity": alpha,
                "box": [left + f.box[0], top + f.box[1], right + f.box[0], bottom + f.box[1]],
            }
            if space is not None:
                record["space_ratio"] = round(space, 3)
            if references:
                record["donors"] = references
            ops.append(record)
    return gray_ink(layer, s.paper, s.dark), ops


def _rivals(f, claim, obs, alternatives):
    # The source proposal and its single-slot runners-up are generated even
    # in the absence of a competing extractor. Never add the gold answer.
    choices = {claim, *alternatives}
    if literal(claim) != obs:
        choices.add(obs)
    substitutions = []
    for k, rd in f.readings.items():
        order = np.argsort(rd.costs, kind="stable")
        for d in order[1:3]:
            substitutions.append(
                (float(rd.costs[d] - rd.costs[order[0]]), obs[:k] + str(d) + obs[k + 1 :])
            )
    choices.update(t for _, t in sorted(substitutions)[:3])
    # This floor allows a runner-up on an isolated punctuation claim.
    if len(choices) == 1:
        choices.add("")
    options = []
    for text in sorted(choices):
        steps = align(f, text, obs)
        options.append((sum(e.cost for e in steps), text, steps))
    return sorted(options, key=lambda item: (item[0], item[1]))


def _reliability(f, steps, obs):
    q = [quality(f, i) for i in range(len(obs))]
    conflicts = []
    for e in steps:
        if e.shape == e.claim:
            continue
        if e.shape:
            certainty = q[e.index]
            # A bad submitted digit can be contradicted independently of
            # whether two good alternatives are separable from each other.
            if e.index in f.readings and e.claim in DIGITS:
                rd = f.readings[e.index]
                separation = float(np.clip(e.cost / 0.14, 0, 1))
                diagnostic = float(np.clip((0.20 - rd.costs.min()) / 0.13, 0, 1))
                certainty = max(
                    certainty, 0.9 * separation * diagnostic * min(1, f.strip.height / 16)
                )
            if e.shape in ".,·" and e.claim and e.claim in ".,·":
                certainty *= 0.6
        else:
            _, space = _extra_bbox(f, e.index, e.claim)
            certainty = (
                min(1, f.strip.height / 15) * min(1, 0.75 + 0.25 * space) * (0.5 + 0.5 * min(q))
            )
            if e.claim not in PUNCT:
                certainty *= 0.80
        conflicts.append((float(certainty), e))
    return q, conflicts


def analyze(f: Field, source: np.ndarray, text: str, alternatives=(), *, detail=True):
    """Return a visual observation. Caller validates the numeric alphabet."""
    obs = reading(f)
    s = f.strip
    choices = _rivals(f, text, obs, alternatives)
    submitted = next(row for row in choices if row[1] == text)
    rival = next(row for row in choices if row[1] != text)
    offered = literal(text)
    same = offered == obs
    q, conflicts = _reliability(f, submitted[2], obs)
    left, trace_a = raster(f, text, obs, trace=detail)
    right, trace_b = raster(f, rival[1], obs, trace=detail)
    disputed = {e.index for e in submitted[2] + rival[2] if e.claim != e.shape}
    meta = {
        "face": f.face,
        "fold": f.fold,
        "fit": "disjoint source marks",
        "paper": s.paper,
        "dark": s.dark,
    }
    if detail:
        meta["a"] = [a for a in trace_a if a["slot"] in disputed]
        meta["b"] = [b for b in trace_b if b["slot"] in disputed]
    cmp = compare(source, f.box, Pair(text, rival[1], left, right, meta), s.paper, detail=detail)
    change = max((v for v, _ in conflicts), default=0.0)
    floor = min(q, default=0.0)
    warning = set(s.warnings) - {"edge_rule"}
    # Absence is weak evidence if there is residual ink in an inter-glyph
    # gap, or if a leading/trailing mark may lie just outside a tight box.
    for _, op in conflicts:
        if op.shape:
            continue
        k = op.index
        x_left = s.marks[k - 1].rect[2] + 1 if k > 0 else 0
        r = s.marks[k].rect[0] - 1 if k < len(s.marks) else source.shape[1]
        (ax, ay, ar, ab), _ = _extra_bbox(f, k, op.claim)
        margin = round(0.14 * s.height)
        residual = s.ink[
            max(0, ay - margin) : ab + margin, max(x_left, ax - margin) : min(r, ar + margin)
        ]
        if (k == 0 or k == len(s.marks)) and r - x_left < 0.32 * s.height:
            warning.add("tight_edge")
        if np.count_nonzero(residual >= 0.12) >= 3:
            warning.add("residual_ink")
    if " " in text:
        warning.add("spacing")
    if "?" in obs:
        warning.add("unknown_mark")
    if s.height < 9:
        warning.add("small_type")
    if any(m.faint for m in s.marks):
        warning.add("faint")
    if any(m.fragile for m in s.marks):
        warning.add("touching")
    if any(d < 0.28 for d in q):
        warning.add("ambiguous")
    if any(literal(t) == offered and t != text for t in alternatives):
        warning.add("equivalent")
    reliable = cmp["stable"] and cmp.get("flip_pixels", 0) >= 2
    if not same and cmp["preference"] <= 0:
        warning.add("conflicting_fit")
    if same and cmp["preference"] >= 0:
        warning.add("conflicting_fit")
    severity = change if not same else -floor
    if not same:
        severity *= 0.54 + 0.26 * bool(reliable) + 0.2 * (cmp["preference"] > 0)
        if "touching" in warning:
            severity *= 0.80
        if not conflicts:
            severity = 0.0
    severe = bool(
        warning
        & {
            "small_type",
            "unknown_mark",
            "equivalent",
            "wide",
            "multiline",
            "conflicting_fit",
            "residual_ink",
        }
    )
    ambiguous = not reliable or severe or floor < 0.38
    status = "abstain"
    decision = None
    if not same and not severe and reliable and severity >= 0.64:
        status = "flag"
        if (
            not ambiguous
            and not (warning & {"faint", "touching", "tight_edge"})
            and "spacing" not in warning
            and floor >= 0.58
            and s.height >= 13
        ):
            decision = rival[1]
        reason = "A competing reading explains the disputed ink more closely."
        if "faint" in warning:
            reason = "A low-contrast mark is missing or misplaced. Check the original at high magnification."
        elif any(not e.shape for _, e in conflicts):
            reason = "Extra type would occupy space where the scan provides little supporting ink."
        elif any(not e.claim for _, e in conflicts):
            reason = "The claimed number leaves a visible mark unexplained."
    elif same and not ambiguous and not warning:
        status = "supported"
        reason = "The independent digit fit agrees within the numeric alphabet tested."
    elif "faint" in warning:
        reason = "A faint component could be punctuation or damage. Inspect it before deciding."
    elif "equivalent" in warning or not cmp["visible_difference"]:
        reason = "The offered alternatives have indistinguishable reconstructions."
    elif "residual_ink" in warning:
        reason = "Faint ink in the gap could support the submitted mark. Check the original."
    elif "touching" in warning:
        reason = "Touching strokes make the proposed character boundaries uncertain."
    elif "conflicting_fit" in warning or not reliable:
        reason = "The source-sized comparison does not reliably separate the readings."
    else:
        reason = "The shape or scale of at least one mark prevents a reliable decision."
    info = {
        "basis": "pixels",
        "proposal": obs,
        "generic": reading(f, generic=True),
        "review_score": round(severity, 6),
        "minimum_quality": round(floor, 6),
        "changes": len(conflicts),
        "height": s.height,
        "warnings": sorted(warning),
        "comparison": cmp,
        "ranking": [{"text": c, "cost": round(float(score), 6)} for score, c, _ in choices],
    }
    return (
        {
            "kind": "number",
            "status": status,
            "ids": [f.key],
            "box": list(f.box),
            "text": text,
            "suggestion": decision,
            "reason": reason,
            "evidence": info,
        },
        left,
        right,
    )
