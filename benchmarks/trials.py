"""Freeze matched controlled-error trials before running a single method."""

from __future__ import annotations

import json
import random
import re
from hashlib import sha256
from pathlib import Path

SEED = "inkproof-2026-12-17-v1"
DIGIT_NEIGHBORS = {
    "0": "86",
    "1": "79",
    "2": "37",
    "3": "85",
    "4": "79",
    "5": "63",
    "6": "80",
    "7": "12",
    "8": "630",
    "9": "48",
}
NUMERIC = re.compile(r"[-+−]?(?:[0-9]*[.,·])?[0-9]+(?:[.,·][0-9]+)*")


def read_corpus(path: Path):
    """Fail closed on missing images, duplicate identifiers or changed bytes."""
    seen = set()
    for line in path.read_text().splitlines():
        page = json.loads(line)
        if page["id"] in seen:
            raise ValueError("Repeated page")
        seen.add(page["id"])
        if len({w["id"] for w in page["words"]}) != len(page["words"]):
            raise ValueError("Repeated field")
        file = (path.parent / page["image"]).resolve()
        if (
            not file.is_relative_to(path.parent.resolve())
            or sha256(file.read_bytes()).hexdigest() != page["sha256"]
        ):
            raise ValueError(f"Image integrity failure for {page['id']}")
        yield page


def mutate(original, rng):
    digits = [i for i, d in enumerate(original) if d in DIGIT_NEIGHBORS]
    swaps = [i for i in digits if i + 1 in digits and original[i + 1] != original[i]]
    separators = [i for i, d in enumerate(original) if d in ".,·-−+"]
    draw = rng.random()
    if draw < 0.2 and swaps:
        i = rng.choice(swaps)
        return original[:i] + original[i + 1] + original[i] + original[i + 2 :], "transpose"
    if draw < 0.45:
        if separators:
            i = rng.choice(separators)
            return original[:i] + original[i + 1 :], "omitted_mark"
        if len(digits) > 1 and rng.random() < 0.65:
            i = rng.choice(digits[1:])
            return original[:i] + "." + original[i:], "extra_mark"
        return "-" + original, "extra_mark"
    i = rng.choice(digits)
    return original[:i] + rng.choice(DIGIT_NEIGHBORS[original[i]]) + original[i + 1 :], "digit"


def controlled(page):
    """Uniform sample without replacement within each page. Labels stay outside the SDK."""
    rng = random.Random(SEED + "-" + page["id"])
    eligible = [w for w in page["words"] if NUMERIC.fullmatch(w["text"])]
    selected = set(rng.sample(range(len(eligible)), round(len(eligible) / 5)))
    trials = []
    for i, word in enumerate(eligible):
        truth = word["text"]
        foil, kind = mutate(truth, rng)
        assert foil != truth
        trials.append(
            dict(
                id=word["id"],
                box=word["box"],
                truth=truth,
                foil=foil,
                claim=foil if i in selected else truth,
                kind=kind if i in selected else "clean",
            )
        )
    return trials
