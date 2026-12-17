"""Retrospective digit challenges using only the shipped ledgers, images and verifier.

Run in the repository root. The official findings are inputs, never overwritten.
This is a slot diagnostic. The guarded profile has different eligibility and rules.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from benchmarks.trials import controlled, read_corpus
from inkproof import atlas, page_glyph
from inkproof.comparison import gray_ink
from inkproof.numeric import literal
from inkproof.opening import BAND, MAX_PAPER, _normalized, _solve, _views, cut, edge_reachable
from inkproof.raster import FACES, stretch, typeset
from inkproof.segments import segment

HERE = Path(__file__).resolve().parent
COHORTS = {
    "engineering": ("engineering", "table"),
    "profile-primary": ("corpus", "table"),
    "primary": ("corpus", "visual"),
    "sheets": ("sheets/test", "visual"),
    "receipts": ("receipts", "visual"),
}
TRACKS = ("clean", "controlled", "ppocr", "tesseract")
RULES = (
    "paired_holes",
    "cut",
    "shared",
    "ninth",
    "two_exits",
    "two_shared",
    "no_blank_row",
    "spanning",
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ledger(path, profile):
    data = {}
    for row in map(json.loads, path.read_text().splitlines()):
        key = row["page"], row["id"]
        if profile == "table":
            data[key] = {
                tr: (row["claims"][tr], row["results"][tr]["table"]["status"]) for tr in TRACKS
            }
        else:
            entry = data.setdefault(key, {"clean": (row["truth"], None)})
            entry[row["track"]] = (row["claim"], row["status"])
    return data


def intersect(views, claim):
    """For A retain fixed enclosed paper. For B retain exterior and common paper."""
    lo, hi = BAND
    mask = white = None
    for img in views:
        paper = img < lo
        good = paper & ~edge_reachable(img < hi) if claim else edge_reachable(paper)
        if mask is None:
            mask, white = good, paper
        else:
            mask &= good
            white &= paper
        if claim and not mask.any():
            break
    return mask, white


@lru_cache(maxsize=1024)
def fonts(digit, h, w, claim):
    def probes():
        for name in FACES:
            im = np.rint(255 * stretch(typeset(digit, name), w, h)).astype(np.uint8)
            yield from _views(im)

    return intersect(probes(), claim)


def holes(ink):
    p = np.pad((ink < 128).astype(np.uint8), 1, constant_values=1)
    return int(cv2.connectedComponents(p, connectivity=4)[0]) - 2


def challenge(paper, a, b, left, right, complete, spans):
    """Use the same masks as the receipt, skipping flow when no exit is possible."""
    h, w = paper.shape
    seeds = paper & fonts(a, h, w, True)[0]
    if not seeds.any() or not (seeds & edge_reachable(paper)).any():
        return set()
    seeds &= intersect(_views(left), True)[0]
    if not seeds.any():
        return set()
    outside, common = fonts(b, h, w, False)
    extra, white = intersect(_views(right), False)
    seeds &= outside & extra
    k = cut(paper, seeds)
    if not k:
        return set()
    passes = k >= 2 and 8 * k >= h
    flags = {"cut"} if passes else set()
    shared = paper & common & white
    if not (seeds & edge_reachable(shared)).any():
        return flags
    if passes:
        flags.add("shared")
        if complete:
            flags.add("no_blank_row")
        if spans:
            flags.add("spanning")
    if k >= 2 and 9 * k >= h:
        flags.add("ninth")
    # Unit capacities even at the starts. Origins may no longer be reused.
    if _solve(paper, seeds, distinct=True) >= 2:
        flags.add("two_exits")
    if _solve(shared, seeds, distinct=True) >= 2:
        flags.add("two_shared")
    return flags


def positions(f, gray, claims):
    """Fit happened before this function was given any strings."""
    s = f.strip
    if set(s.warnings) - {"edge_rule"}:
        return
    for i, rd in f.readings.items():
        mark = s.marks[i]
        lft, top, rgt, bot = mark.rect
        h, w = bot - top, rgt - lft
        if mark.fragile or min(h, w) < 3 or h * w > 10000:
            continue
        x, y = f.box[:2]
        observed = _normalized(gray[y + top : y + bot, x + lft : x + rgt], s.dark, s.paper)
        paper = observed <= MAX_PAPER
        mask = (s.ink[top:bot, lft:rgt] >= 0.47).astype(np.uint8)
        complete = bool(mask.any(1).all())
        stats = cv2.connectedComponentsWithStats(mask, connectivity=8)[2][1:]
        spans = bool(((stats[:, 2] == w) & (stats[:, 3] == h)).any())
        order = "".join(map(str, np.argsort(rd.costs, kind="stable")))
        stamps = {}

        def stamp(digit, rd=rd, h=h, w=w, stamps=stamps):
            if digit not in stamps:
                image = gray_ink(stretch(rd.templates[int(digit)], w, h), s.paper, s.dark)
                stamps[digit] = _normalized(image, s.dark, s.paper)
            return stamps[digit]

        result = {}
        for a in sorted({order[0], *(text[i] for text in claims.values())}):
            b = order[1] if a == order[0] else order[0]
            left, right = stamp(a), stamp(b)
            rules = challenge(paper, a, b, left, right, complete, spans)
            if holes(left) > holes(observed) == holes(right):
                rules.add("paired_holes")
            result[a] = rules
        yield i, order[:2], result, complete, spans


def field(f, gray, records, counts, tracks):
    claims = {}
    for tr, (text, _) in records.items():
        label = literal(text)
        if len(label) == len(f.strip.marks) and all(
            (c in atlas.DIGITS) == (m.kind == "digit")
            for c, m in zip(label, f.strip.marks, strict=True)
        ):
            claims[tr] = label
    triggered = {tr: set() for tr in TRACKS}
    seen = set()
    for i, pair, rules, complete, spans in positions(f, gray, claims):
        for tr, label in claims.items():
            triggered[tr] |= rules[label[i]]
        if "clean" not in claims:
            continue
        seen.add("tested")
        if complete:
            seen.add("no_blank_row")
        if spans:
            seen.add("spanning")
        true = claims["clean"][i]
        first, second = pair
        tracks["clean"]["digits"] += 1
        tracks["clean"]["winner_errors"] += int(first != true)
        effect = "harm" if first == true else "gain" if second == true else "still_wrong"
        for rule in rules[first]:
            counts[rule][effect] += 1
        if "shared" in rules[true]:
            tracks["clean"]["challenged_digits"] += 1
            tracks["clean"]["with_blank_row"] += int(not complete)
    tracks["clean"].update(seen)
    gold = records["clean"][0]
    for tr, (text, status) in records.items():
        wrong = text != gold
        t = tracks[tr]
        t["fields"] += 1
        t["errors"] += int(wrong)
        tag = "wrong" if wrong else "correct"
        if status == "supported":
            t["supported_" + tag] += 1
        if "shared" in triggered[tr]:
            t["challenged_" + tag] += 1
            if status == "supported":
                t["challenged_support_" + tag] += 1
            if wrong and status == "flag":
                t["already_flagged"] += 1
        if tr in ("clean", "controlled"):
            for rule in triggered[tr]:
                counts[rule][tr + "_" + tag] += 1


def run(name):
    corpus, profile = COHORTS[name]
    path = Path("benchmarks") / corpus / "pages.jsonl"
    prior = Path("benchmarks/results") / name / "fields.jsonl"
    data = ledger(prior, profile)
    tracks = {t: Counter() for t in TRACKS}
    counts = {m: Counter() for m in RULES}
    for page in read_corpus(path):
        with Image.open(path.parent / page["image"]) as img:
            gray = np.asarray(img.convert("L"))
        cases = controlled(page)
        fields = []
        for word in cases:
            x, y, r, b = word["box"]
            fields.append(atlas.Field(1, word["id"], (x, y, r, b), segment(gray[y:b, x:r])))
        eligible = [f for f in fields if 0 < len(f.strip.marks) <= 128]
        atlas.fit(eligible)
        if profile == "table":
            page_glyph.supplement(eligible)
        for f, word in zip(fields, cases, strict=True):
            records = data.pop((page["id"], f.key))
            if records["clean"][0] != word["truth"] or records["controlled"][0] != word["claim"]:
                raise ValueError("Catalog and ledger disagree")
            field(f, gray, records, counts, tracks)
    if data:
        raise ValueError("Unmatched ledger entries")
    return dict(
        profile=profile,
        catalog_sha256=sha(path),
        ledger_sha256=sha(prior),
        tracks=tracks,
        rules=counts,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cohorts", nargs="*", metavar="COHORT", help="default is every released cohort")
    p.add_argument(
        "--output",
        type=Path,
        help="write a new result file instead of checking the supplied counts",
    )
    args = p.parse_args()
    cv2.setNumThreads(1)
    names = args.cohorts or list(COHORTS)
    if not set(names) <= COHORTS.keys():
        p.error("Unknown cohort")
    results = {}
    for name in names:
        results[name] = run(name)
        print(name, dict(results[name]["rules"]["shared"]), flush=True)
    if args.output:
        with args.output.open("x") as out:
            json.dump(results, out, indent=2, sort_keys=True)
    else:
        expected = json.loads((HERE / "results.json").read_text())
        for name in names:
            if results[name] != expected[name]:
                raise ValueError(f"Count or input mismatch for {name}")
        print("Verified all requested counts and input hashes.")


if __name__ == "__main__":
    main()
