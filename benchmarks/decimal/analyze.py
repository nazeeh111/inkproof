"""Score the decimal-vs-integer trial without excluding unsupported positions."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from ..study.metrics import calls, ranking, ratio
from .run import BASE, READERS, TRACKS, check

RATES = {
    "localization": ("exact_marked", "marked"),
    "integer_error": ("wrong_integer", "integers"),
    "integer_retention": ("exact_integer", "integers"),
    "coverage": ("decided", "n"),
    "selective_accuracy": ("exact", "decided"),
    "accuracy": ("exact", "n"),
}


def locate(rows, key):
    count = Counter()
    decisions = []
    for r in rows:
        v = r["locations"][key]
        truth = r["truth"]
        marked = "." in truth
        count["n"] += 1
        count["marked" if marked else "integers"] += 1
        count["decided"] += v is not None
        count["exact"] += v == truth
        count["exact_marked" if marked else "exact_integer"] += v == truth
        count["wrong_integer"] += not marked and v is not None and v != truth
        count["wrong_slot"] += marked and v is not None and "." in v and v != truth
        count["missed_as_integer"] += marked and v is not None and "." not in v
        decisions.append(0.5 if v is None else float("." in v))
    stats = dict(count)
    for metric, (num, den) in RATES.items():
        stats[metric] = ratio(count[num], count[den])
    stats["presence_ap"] = ranking(["." in r["truth"] for r in rows], decisions)["ap"]
    return stats


def subset(rows, track):
    if not rows:
        return {"n": 0}
    errors = [r["truth"] != r["claims"][track] for r in rows]
    block = dict(n=len(rows), errors=sum(errors))
    for m in BASE:
        records = [
            dict(**r["methods"][track][m], truth=r["truth"], claim=r["claims"][track]) for r in rows
        ]
        d = calls(records)
        d["localized"] = sum(
            v["status"] == "flag" and v["truth"] != v["claim"] and v["proposal"] == v["truth"]
            for v in records
        )
        d.update(ranking(errors, [v["score"] for v in records]))
        block[m] = d
    for e in READERS:
        signed = [
            (r["confidence"][e] or 0) * (1 if r["claims"][e] != r["claims"][track] else -1)
            for r in rows
        ]
        block[e] = ranking(errors, signed)
    block["disagreement"] = ranking(
        errors, [int(r["claims"]["ppocr"] != r["claims"]["tesseract"]) for r in rows]
    )
    return block


def bootstrap(rows):
    pages = sorted({r["page"] for r in rows})
    draws = np.random.default_rng(2341).multinomial(
        len(pages), [1 / len(pages)] * len(pages), size=4000
    )
    samples = {}
    for method in ("rank", "component", "rank_nominal"):
        by = [locate([r for r in rows if r["page"] == p], method) for p in pages]
        for label, (num, den) in RATES.items():
            a, b = (draws @ np.array([[g[num], g[den]] for g in by])).T
            samples[method + "_" + label] = np.divide(
                a, b, where=b > 0, out=np.full(len(a), np.nan)
            )
    for label in RATES:
        samples["delta_" + label] = samples["rank_" + label] - samples["component_" + label]
    out = {}
    for label, v in samples.items():
        clean = v[np.isfinite(v)]
        out[label] = dict(
            valid=len(clean),
            percentiles=np.quantile(clean, [0.025, 0.975]).tolist() if len(clean) else None,
        )
    return out


def analyze(rows):
    if not rows or len({(r["page"], r["id"]) for r in rows}) != len(rows):
        raise ValueError("Empty or repeated observations")
    methods = {n: locate(rows, n) for n in rows[0]["locations"]}
    tracks = {t: subset(rows, t) for t in TRACKS}
    common = [
        r
        for r in rows
        if r["claims"]["ppocr"].strip() and r["claims"]["ppocr"] == r["claims"]["tesseract"]
    ]
    tracks["agreement"] = subset(common, "ppocr")
    tracks["high"] = subset(
        [r for r in common if min((s or 0) for s in r["confidence"].values()) >= 0.9], "ppocr"
    )
    marks = ["." in r["truth"] for r in rows]
    widths = ranking(marks, [r["box"][2] - r["box"][0] for r in rows])
    m = methods["rank"]
    targets = dict(
        localization=m["localization"] is not None and m["localization"] >= 0.90,
        integer_error=m["integer_error"] is not None and m["integer_error"] <= 0.01,
        retention=m["integer_retention"] is not None and m["integer_retention"] >= 0.85,
        coverage=m["coverage"] >= 0.90,
        selective=m["selective_accuracy"] is not None and m["selective_accuracy"] >= 0.99,
        nominal=methods["rank_nominal"]["accuracy"] >= 0.95,
    )
    verdict = (
        "unevaluable"
        if min(m["marked"], m["integers"]) < 150
        else "met"
        if all(targets.values())
        else "missed"
    )
    rejected = [
        r for r in rows if r["rank"]["nominal"] is not None and r["rank"]["decision"] is None
    ]
    reason = Counter(k for r in rows for k in r["rank"]["blocked"])
    return dict(
        locations=methods,
        targets=targets,
        result=verdict,
        width=widths,
        tracks=tracks,
        blocked=dict(reason),
        withdrawn_correct=sum(r["rank"]["nominal"] == r["truth"] for r in rejected),
        withdrawn_errors=sum(r["rank"]["nominal"] != r["truth"] for r in rejected),
        sensitivity=bootstrap(rows),
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    out = ap.parse_args().out
    check()
    report = analyze(list(map(json.loads, (out / "fields.jsonl").read_bytes().splitlines())))
    (out / "metrics.json").write_text(
        json.dumps(report, indent=2, sort_keys=True, allow_nan=False) + "\n"
    )
    print(report["result"], report["targets"], report["locations"]["rank"])
