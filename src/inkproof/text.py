"""Conservative comparisons beyond digit fields.

Short Latin words and simple inline symbols can compete under an explicit
font library. This path is neither a language model nor full equation OCR.
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache

import numpy as np

from .comparison import Pair, compare, gray_ink
from .raster import FACES, bounds, font, normalize, render_word
from .segments import PH

# Shape, not lexical frequency, generates the closed comparison set.
CONFUSIONS = (
    ("rn", "m"),
    ("cl", "d"),
    ("vv", "w"),
    ("O", "0"),
    ("l", "1"),
    ("I", "l"),
    ("B", "8"),
    ("S", "5"),
    ("Z", "2"),
    ("G", "6"),
    ("c", "e"),
    ("−", "+"),
    ("-", "+"),
    ("<", ">"),
    ("≤", "<"),
    ("≥", ">"),
    ("×", "x"),
    ("μ", "u"),
    ("-", "="),
    ("°", "o"),
    (". ", ", "),
    (". ", " "),
    ("h", "b"),
)


def variants(text, cap=12):
    out = []
    for pair in CONFUSIONS:
        for a, b in (pair, pair[::-1]):
            pos = text.find(a)
            while pos >= 0:
                out.append(text[:pos] + b + text[pos + len(a) :])
                if len(out) >= cap:
                    return out
                pos = text.find(a, pos + len(a))
    return out


def equivalence_key(text):
    return unicodedata.normalize("NFC", text).translate(
        str.maketrans(
            {
                "‐": "-",
                "‑": "-",
                "−": "-",
                "ﬁ": "fi",
                "ﬂ": "fl",
                " ": " ",
                "Α": "A",
                "Β": "B",
                "Ε": "E",
                "Η": "H",
                "Ι": "I",
                "Κ": "K",
                "Μ": "M",
                "Ν": "N",
                "Ο": "O",
                "Ρ": "P",
                "Τ": "T",
                "Υ": "Y",
                "Χ": "X",
                "ο": "o",
                "А": "A",
                "В": "B",
                "Е": "E",
                "К": "K",
                "М": "M",
                "Н": "H",
                "О": "O",
                "Р": "P",
                "С": "C",
                "Т": "T",
                "Х": "X",
                "а": "a",
                "е": "e",
                "о": "o",
                "р": "p",
                "с": "c",
                "х": "x",
            }
        )
    )


@lru_cache(maxsize=2048)
def _available(face, character):
    f = font(face)
    glyph = f.getmask(character)
    missing = f.getmask(chr(0x10FFFF))
    return bool(glyph.getbbox()) and (glyph.size != missing.size or bytes(glyph) != bytes(missing))


def analyze_text(source, word, *, detail=True):
    text = word["text"]
    explicit = word.get("alternatives", [])
    # Explicit comparisons are symmetric, with stable tie-breaking.
    others = explicit or variants(text)
    literals = sorted({text, *others})
    result = {
        "kind": "text",
        "status": "abstain",
        "box": word["box"],
        "ids": [word["id"]],
        "text": text,
        "suggestion": None,
        "reason": "No distinct competing reading was available.",
        "evidence": {"basis": "pixels", "review_score": 0.0, "ranking": [], "warnings": []},
    }
    ev = result["evidence"]
    ink, paper, dark = normalize(source)
    rect = bounds(ink > 0.47)
    if not rect or paper - dark < 32:
        result["reason"] = "Too little contrast for a reliable text comparison."
        return result, None, None
    symbols = set("".join(literals)) - {" "}
    suitable = [name for name in FACES if all(_available(name, c) for c in symbols)]
    if not suitable or not symbols:
        result["reason"] = "The bundled typefaces cannot represent all candidate symbols."
        return result, None, None
    h = rect[3] - rect[1]
    if len(literals) > 1 and (len({equivalence_key(t) for t in literals}) != len(literals)):
        ev["warnings"].append("equivalent")
    if h < 10:
        ev["warnings"].append("small_type")

    def render(t, face):
        return render_word(t, face, ink.shape, rect, sigma=min(0.82, h / PH * 0.55))

    energy = max(1, float((ink**2).sum()))
    costs = []
    for name in suitable:
        costs.append([float(((ink - render(t, name)) ** 2).sum()) / energy for t in literals])
    matrix = np.array(costs)
    # Compare across a COMMON set of plausible faces. Each face is evaluated
    # for every candidate. The submitted text cannot choose a better fit.
    residual = matrix.min(1)
    best = int(residual.argmin())
    plausible = residual <= residual[best] + 0.045
    face = suitable[best]
    aggregate = np.median(matrix[plausible], axis=0)
    order = np.argsort(aggregate, kind="stable")
    ev["ranking"] = [{"text": literals[i], "cost": round(float(aggregate[i]), 6)} for i in order]
    ev["face"] = face
    ev["face_count"] = int(plausible.sum())
    ev["scope"] = "offered" if explicit else "shape neighbors"
    left = gray_ink(render(text, face), paper, dark)
    if len(literals) == 1:
        return result, left, None
    ci = literals.index(text)
    ri = next(i for i in order if i != ci)
    rival = literals[ri]
    right = gray_ink(render(rival, face), paper, dark)
    pair = Pair(
        text,
        rival,
        left,
        right,
        {"face": face, "fit": "common source support", "paper": paper, "dark": dark},
    )
    cmp = compare(source, word["box"], pair, paper, detail=detail)
    ev["comparison"] = cmp
    differences = matrix[plausible, ci] - matrix[plausible, ri]
    gap = float(aggregate[ci] - aggregate[ri])
    ev["review_score"] = round(float(np.clip(gap / 0.18, -1, 1)), 6)
    ev["proposal"] = literals[order[0]]
    if "equivalent" in ev["warnings"] or not cmp["visible_difference"]:
        result["reason"] = "Visible marks cannot settle this encoding distinction."
    elif residual[best] > 0.31 or h < 10:
        result["reason"] = "The best reconstruction fits too poorly or is too small to trust."
    elif not cmp["stable"] or cmp["flip_pixels"] < 3 or np.min(np.sign(gap) * differences) < 0.012:
        result["reason"] = "The reading changes under plausible type or registration choices."
    elif gap > 0.035 and cmp["preference"] > 0:
        result["status"] = "flag"
        result["reason"] = "A competing spelling fits better across the plausible typefaces."
        if aggregate[order[1]] - aggregate[order[0]] > 0.06 and residual[best] < 0.19:
            result["suggestion"] = rival
    elif gap < -0.035 and cmp["preference"] < 0 and residual[best] < 0.20:
        result["status"] = "supported"
        result["reason"] = "The supplied text fits better than the tested alternatives."
    else:
        result["reason"] = "Differences between plausible spellings are too small."
    return result, left, right
