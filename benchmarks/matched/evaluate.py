"""Audit and score sealed predictions against disjoint same-digit pairs."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from itertools import combinations
from pathlib import Path

import numpy as np

from .predict import check, digest, encode, inputs, manifest

SIMPLE = ("otsu", "projection", "left", "neighbor", "border")
PRIMARY = "free"
READERS = ("ppocr", "tesseract", "vision")
PROFILES = ("free", "global", "binary", "default", "replicas")
LOCKED = "726872cae95683478ba03e1da10d2357290f7f69dfb37d8b04caf2ec14db14c1"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def rows(p):
    return list(map(json.loads, p.read_bytes().splitlines()))


def seals(p, expected):
    require(digest(p) == expected, "Prediction or capture seal changed")
    for line in p.read_text().splitlines():
        sha, name = line.split("  ")
        require(Path(name).name == name and digest(p.parent / name) == sha, "Changed " + name)


def slot(text):
    if re.fullmatch(r"[0-9]{3}", text):
        return -1
    if re.fullmatch(r"[0-9]*[.·][0-9]+", text) and len(text) == 4:
        return text.replace("·", ".").index(".")
    return None


def bind(source, results, captures, *, replay=False):
    check()
    root = source / "sealed"
    order = inputs(source)
    if not replay:
        seals(results / "PREDICTIONS.sha256", LOCKED)
    seals(
        captures / "CAPTURES.sha256",
        (Path(__file__).with_name("capture.sha256")).read_text().strip(),
    )
    roster = rows(results / "coordinates.jsonl")
    require(roster == list(manifest(source, order)), "Incorrect image manifest")
    truth = rows(root / "key.jsonl")
    fields = {v["id"]: v for v in truth}
    require(len(fields) == len(truth) and set(fields) == set(order), "Unmatched fields")
    pairs = rows(root / "pairs.jsonl")
    check_pairs(fields, pairs)
    for r in truth:
        r.update(target=slot(r["text"]), pred={}, ocr={})
    for ref, skeleton, raw, comp in zip(
        roster,
        rows(source / "digits.jsonl"),
        rows(results / "blind.jsonl"),
        rows(results / "render.jsonl"),
        strict=True,
    ):
        key = ref["id"]
        r = fields[key]
        require(
            key == skeleton["id"] == raw["id"] == comp["id"]
            and raw["sha256"] == ref["sha256"]
            and skeleton["digits"] == r["text"].replace("·", ""),
            "Mismatched prediction",
        )
        pred = r["pred"]
        require(
            set(raw["controls"]) == set(SIMPLE) and set(raw["models"]) == set(PROFILES),
            "Wrong methods",
        )
        pred.update(raw["controls"])
        pred["render"] = comp["rank"]
        pred["render_nominal"] = comp["nominal"]
        for name, record in raw["models"].items():
            pred[name] = record["decision"]
            pred[name + "_nearest"] = record["nearest"]
            pred[name + "_all"] = record["free"]
            if name == PRIMARY:
                r["abstention"] = record["abstention"]
                r["compatible"] = record["compatible"]
                r["costs"] = record["costs"]
        for k in (0, 1, 3, 4):
            fit = [
                i - 1 for i, v in enumerate(r["costs"]) if i in (1, 3) and v is not None and v <= k
            ]
            pred["budget_" + str(k)] = fit[0] if len(fit) == 1 else None
    seconds = {}
    for reader in READERS:
        tally = 0.0
        for ref, cap in zip(roster, rows(captures / (reader + ".jsonl")), strict=True):
            require(
                (cap["id"], cap["sha256"], cap["engine"]) == (ref["id"], ref["sha256"], reader),
                "Capture did not bind",
            )
            r = fields[ref["id"]]
            require([w["id"] for w in cap["words"]] == ["inner", "outer"], "Wrong aperture")
            for w in cap["words"]:
                name = reader + ("_padded" if w["id"] == "outer" else "")
                r["ocr"][name] = {k: w[k] for k in ("text", "confidence")}
                r["pred"][name] = slot(w["text"])
            tally += cap["seconds"]
        seconds[reader] = tally
    return [fields[k] for k in order], pairs, seconds


def check_pairs(fields, pairs):
    ids = []
    for pair in pairs:
        digits = pair["digits"]
        require(bool(re.fullmatch("[0-9]{3}", digits)), "Bad digits")
        ids.extend([pair["leading"], pair["internal"]])
        a, b = map(fields.__getitem__, ids[-2:])
        require(
            a["text"] == "·" + digits and b["text"] == digits[:2] + "·" + digits[-1],
            "Incorrect pair",
        )
        require(
            pair["same_width"] == (a["width"] == b["width"])
            and pair["same_page"] == (a["page"] == b["page"])
            and pair["width_difference"] == abs(a["width"] - b["width"])
            and pair["height_difference"] == abs(a["height"] - b["height"]),
            "Incorrect match metadata",
        )
    require(
        len(ids) == len(set(ids)) == len(fields) and set(ids) == set(fields),
        "Missing or reused fields",
    )


def score(site, method):
    p = site["pred"][method]
    return 0 if p is None else 1 if p == site["target"] else -1


def ratio(n, d):
    return n / d if d else None


def metrics(group, method):
    a = [[score(r, method) for r in pair] for pair in group]
    total = 2 * len(a)
    good = sum(v == 1 for pair in a for v in pair)
    bad = sum(v == -1 for pair in a for v in pair)
    return dict(
        correct=good,
        wrong=bad,
        abstain=total - good - bad,
        coverage=ratio(good + bad, total),
        accuracy=ratio(good, total),
        selective_accuracy=ratio(good, good + bad),
        paired_correct=a.count([1, 1]),
        paired_wrong=a.count([-1, -1]),
        paired_decided=sum(0 not in pair for pair in a),
        paired_accuracy=ratio(a.count([1, 1]), len(a)),
        correct_leading=sum(x[0] == 1 for x in a),
        correct_internal=sum(x[1] == 1 for x in a),
    )


def verdict(m, n, minimum):
    if n < minimum:
        return "unevaluable"
    return (
        "met"
        if (
            10 * m["correct"] >= 18 * n
            and 100 * m["wrong"] <= m["correct"] + m["wrong"]
            and 10 * (m["correct"] + m["wrong"]) >= 18 * n
            and 100 * m["paired_correct"] >= 85 * n
            and 10 * min(m["correct_leading"], m["correct_internal"]) >= 8 * n
        )
        else "missed"
    )


def quantile(x):
    return np.quantile(x, [0.025, 0.975]).tolist()


def sensitivity(group):
    # A cluster is all matched occurrences of the same string of digits.
    counts = {}
    for a, b in group:
        label = a["text"][1:]
        v = [int(a["pred"][m] == 0) + int(b["pred"][m] == 2) for m in (PRIMARY, *SIMPLE)]
        w = np.array(
            [
                1,
                *v,
                int(v[0] == 2),
                int(a["pred"][PRIMARY] is not None) + int(b["pred"][PRIMARY] is not None),
            ]
        )
        counts[label] = counts.get(label, 0) + w
    n = len(counts)
    draw = np.random.default_rng(8713).multinomial(n, [1 / n] * n, size=4000)
    totals = draw @ np.stack([counts[k] for k in sorted(counts)])
    N = totals[:, 0]
    good = totals[:, 1]
    selected = totals[:, -1]
    best = totals[:, 2:-2].max(axis=1)
    use = selected > 0
    out = dict(
        clusters=n,
        accuracy=quantile(0.5 * good / N),
        paired_accuracy=quantile(totals[:, -2] / N),
        coverage=quantile(0.5 * selected / N),
        selective_draws=int(use.sum()),
        selective_accuracy=quantile(good[use] / selected[use]) if use.any() else None,
        gain_vs_best=quantile(0.5 * (good - best) / N),
        gain_vs={m: quantile(0.5 * (good - totals[:, i + 2]) / N) for i, m in enumerate(SIMPLE)},
    )
    drops = {}
    for page in sorted({r["page"] for pair in group for r in pair}):
        keep = [p for p in group if all(r["page"] != page for r in p)]
        result = metrics(keep, PRIMARY)
        drops[str(page)] = dict(
            pairs=len(keep),
            **result,
            best_simple_correct=max(metrics(keep, m)["correct"] for m in SIMPLE),
        )
    out["omit_page"] = drops
    return out


def summarize(group, minimum):
    n = len(group)
    if not n:
        return dict(pairs=0, result="unevaluable")
    stats = {k: metrics(group, k) for k in group[0][0]["pred"]}
    m = stats[PRIMARY]
    result = verdict(m, n, minimum) if minimum else "descriptive"
    advantage = m["correct"] - max(stats[k]["correct"] for k in SIMPLE)
    bands = sensitivity(group)
    require(m["correct"] <= 2 * n, "Wrong denominator")
    return dict(
        pairs=n,
        fields=2 * n,
        result=result,
        by_method=stats,
        missed_reasons=dict(
            Counter(r["abstention"] for pair in group for r in pair if r["abstention"])
        ),
        free_all_overlap=sum(
            r["pred"]["free"] is not None and len(r["compatible"]) > 1
            for pair in group
            for r in pair
        ),
        excluded_truth=sum(r["target"] not in r["compatible"] for pair in group for r in pair),
        correct_gain_vs_best_simple=advantage,
        advantage_met=result == "met" and advantage * 10 >= n and bands["gain_vs_best"][0] > 0,
        sensitivity=bands,
    )


def readers(items):
    out = {}
    for name in items[0]["ocr"]:
        text = [r["ocr"][name]["text"] for r in items]
        out[name] = dict(
            literal=sum(t == r["text"] for t, r in zip(text, items, strict=True)),
            normalized=sum(
                t.replace(".", "·") == r["text"] for t, r in zip(text, items, strict=True)
            ),
            empty=text.count(""),
        )
    return out


def agreements(items, padded):
    reader_keys = [s + ("_padded" if padded else "") for s in READERS]
    result = {}
    for k in (2, 3):
        for group in combinations(reader_keys, k):
            for high in (False, True):
                shared = []
                for r in items:
                    words = [r["ocr"][g] for g in group]
                    if not words[0]["text"] or any(
                        w["text"] != words[0]["text"] for w in words[1:]
                    ):
                        continue
                    if high and any((w["confidence"] or 0) < 0.90 for w in words):
                        continue
                    shared.append(r)
                wrong = [r for r in shared if r["ocr"][group[0]]["text"] != r["text"]]
                mistake = [r for r in wrong if score(r, group[0]) == -1]
                only = [
                    r
                    for r in mistake
                    if re.sub(r"[·.]", "", r["ocr"][group[0]]["text"]) == r["text"].replace("·", "")
                ]

                def tally(rows):
                    return dict(
                        n=len(rows),
                        correct=sum(score(r, PRIMARY) == 1 for r in rows),
                        wrong=sum(score(r, PRIMARY) == -1 for r in rows),
                    )

                result["+".join(group) + ("_high" if high else "")] = dict(
                    shared=len(shared),
                    literal_errors=len(wrong),
                    invalid=sum(score(r, group[0]) == 0 for r in wrong),
                    wrong_position=tally(mistake),
                    wrong_position_same_digits=tally(only),
                    same_position_wrong_text=sum(score(r, group[0]) == 1 for r in wrong),
                    same_position=tally([r for r in shared if score(r, group[0]) == 1]),
                )
    return result


def report(items, pairs):
    lookup = {r["id"]: r for r in items}

    def blocks(eligible):
        return [[lookup[p["leading"]], lookup[p["internal"]]] for p in pairs if eligible(p)]

    return dict(
        all=summarize(blocks(lambda p: True), 30),
        same_width=summarize(blocks(lambda p: p["same_width"]), 10),
        same_width_page=summarize(blocks(lambda p: p["same_width"] and p["same_page"]), None),
        ocr=readers(items),
        agreements=agreements(items, False),
        padded=agreements(items, True),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "results", "captures", "output"):
        p.add_argument(name, type=Path)
    p.add_argument("--replay", action="store_true", help="Permit a new, unsigned fit")
    args = p.parse_args()
    items, pairs, seconds = bind(args.source, args.results, args.captures, replay=args.replay)
    data = report(items, pairs)
    args.output.mkdir(exist_ok=True, parents=True)
    for file, value in [
        ("fields.jsonl", "".join(encode(r) + "\n" for r in items)),
        ("metrics.json", json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n"),
    ]:
        path = args.output / file
        if path.exists():
            require(path.read_bytes() == value.encode(), "Existing result differs: " + file)
        else:
            path.write_bytes(value.encode())
    print("Two apertures, recognition wall seconds", seconds)
    for panel in ("all", "same_width", "same_width_page"):
        print(panel, data[panel]["pairs"], data[panel]["result"])
    for name, stat in data["all"]["by_method"].items():
        print(
            name,
            stat["correct"],
            "correct",
            stat["wrong"],
            "wrong",
            stat["abstain"],
            "unresolved",
            stat["paired_correct"],
            "both right",
        )
