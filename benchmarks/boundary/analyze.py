"""Compute registered counts and page-resampling intervals from the public ledger."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from ..study.metrics import calls, ranking, ratio
from ..trials import NUMERIC
from .collect import ARMS, BASE, NATURAL, PAIRED, READERS, read


def bands(rows, pages, stats):
    """Paired percentile intervals on rates or differences of counts per denominator."""
    groups = [[r for r in rows if r["page"] == p] for p in pages]
    draws = np.random.default_rng(871).multinomial(
        len(pages), [1 / len(pages)] * len(pages), size=4000
    )
    results = {}
    for metric, fun in stats.items():
        counts = np.array(
            [[sum(t[0] for t in map(fun, g)), sum(t[1] for t in map(fun, g))] for g in groups]
        )
        num, den = (draws @ counts).T
        use = den > 0
        values = num[use] / den[use]
        results[metric] = dict(
            valid=int(use.sum()),
            percentiles=np.quantile(values, [0.025, 0.975]).tolist() if values.size else None,
        )
    return results


def withdrawn(r, correct):
    old, new = (r["methods"][m]["status"] for m in ("table", "guarded"))
    if old != "supported" and new == "supported":
        raise ValueError("Guard created support")
    eligible = old == "supported" and (r["truth"] == r["claim"]) == correct
    return int(eligible and new != "supported"), int(eligible)


def safety(rows):
    n, j = [sum(col) for col in zip(*(withdrawn(r, False) for r in rows), strict=True)]
    m, k = [sum(col) for col in zip(*(withdrawn(r, True) for r in rows), strict=True)]
    result = (
        "unevaluable" if j < 10 or k < 50 else "met" if 2 * n >= j and 50 * m <= k else "missed"
    )
    return dict(
        wrong=j,
        withdrawn_wrong=n,
        correct=k,
        retained_correct=k - m,
        wrong_withdrawal=ratio(n, j),
        correct_retention=ratio(k - m, k),
        result=result,
    )


def report(rows, pages, target=False):
    if not rows:
        return dict(n=0)
    bad = [r["truth"] != r["claim"] for r in rows]
    block = dict(n=len(rows), errors=sum(bad))
    for method in BASE:
        records = [dict(**r["methods"][method], truth=r["truth"], claim=r["claim"]) for r in rows]
        block[method] = dict(**calls(records), **ranking(bad, [z["score"] for z in records]))
    controls = {"grammar": [int(not NUMERIC.fullmatch(r["claim"])) for r in rows]}
    for e in READERS:
        controls[e] = [
            (r["confidence"][e] or 0) * (1 if r["reads"][e] != r["claim"] else -1) for r in rows
        ]
    controls["sum"] = [x + y for x, y in zip(controls["ppocr"], controls["tesseract"], strict=True)]
    controls["disagreement"] = [int(r["reads"]["ppocr"] != r["reads"]["tesseract"]) for r in rows]
    block["baselines"] = {k: ranking(bad, s) for k, s in controls.items()}
    if target:
        block["safety"] = safety(rows)
        block["sensitivity"] = bands(
            rows,
            pages,
            dict(
                wrong_withdrawal=lambda r: withdrawn(r, False),
                correct_loss=lambda r: withdrawn(r, True),
                recall=lambda r: (
                    int(r["claim"] != r["truth"] and r["methods"]["guarded"]["status"] == "flag"),
                    int(r["claim"] != r["truth"]),
                ),
            ),
        )
    return block


def marked(r, name, localized=False):
    if name not in r["methods"]:
        # Only ink heuristics explicitly search for a mark. OCR disagreement
        # on a different digit does not count as locating the missing point.
        if name in READERS and localized:
            return r["reads"][name] in ("." + r["claim"], "·" + r["claim"])
        return r["controls"][name]
    res = r["methods"][name]
    return res["status"] == "flag" and (
        not localized or res["proposal"] in ("." + r["claim"], "·" + r["claim"])
    )


def matched(points, lookup, pages, minimum=None):
    n = len(points)
    result = dict(n=n)
    for name in PAIRED:
        values = {}
        for arm in ARMS:
            records = [lookup[p["page"], p["id"], arm] for p in points]
            values[arm] = sum(marked(z, name) for z in records)
            if records and name in records[0]["methods"]:
                values[arm + "_decisions"] = calls(
                    [
                        dict(**z["methods"][name], truth=z["truth"], claim=z["claim"])
                        for z in records
                    ]
                )
        hits = sum(marked(z, name, True) for z in points)
        clean = sum(
            marked(p, name, True)
            and all(not marked(lookup[p["page"], p["id"], a], name) for a in ("halo", "dust"))
            for p in points
        )
        values.update(
            localized=hits,
            localized_recall=ratio(hits, n),
            all_three_correct=clean,
            halo_rate=ratio(values["halo"], n),
            dust_rate=ratio(values["dust"], n),
        )
        result[name] = values
    if minimum is not None:
        g = result["guarded"]
        result["result"] = (
            "unevaluable"
            if n < minimum
            else "met"
            if 10 * g["localized"] >= 7 * n and 100 * max(g["halo"], g["dust"]) <= n
            else "missed"
        )
        result["sensitivity"] = bands(
            points,
            pages,
            dict(
                localized=lambda r: (int(marked(r, "guarded", True)), 1),
                gain_vs_padded=lambda r: (
                    int(marked(r, "guarded", True)) - int(marked(r, "padded", True)),
                    1,
                ),
                gain_vs_table=lambda r: (
                    int(marked(r, "guarded", True)) - int(marked(r, "table", True)),
                    1,
                ),
                halo=lambda r: (int(marked(lookup[r["page"], r["id"], "halo"], "guarded")), 1),
                dust=lambda r: (int(marked(lookup[r["page"], r["id"], "dust"], "guarded")), 1),
            ),
        )
    return result


def agree(r, high=False, submitted=False):
    value = r["reads"]["ppocr"]
    return (
        bool(value)
        and value == r["reads"]["tesseract"]
        and (not submitted or value == r["claim"])
        and (not high or all((r["confidence"][e] or 0) >= 0.90 for e in READERS))
    )


def analyze(rows):
    lookup = {(r["page"], r["id"], r["track"]): r for r in rows}
    pages = sorted({r["page"] for r in rows})
    if len(lookup) != len(rows):
        raise ValueError("Repeated observation")
    tracks = {t: [r for r in rows if r["track"] == t] for t in (*NATURAL, *ARMS)}
    for group in (NATURAL, ARMS):
        if any(
            {(r["page"], r["id"]) for r in tracks[t]}
            != {(r["page"], r["id"]) for r in tracks[group[0]]}
            for t in group
        ):
            raise ValueError("Incomplete paired data")
    original = {t: report(tracks[t], pages, True) for t in NATURAL}
    points = tracks["point"]
    paired = {"all": matched(points, lookup, pages, 100)}
    for high, key in [(False, "agreement"), (True, "high_agreement")]:
        original[key] = report([r for r in tracks["ppocr"] if agree(r, high)], pages)
        paired[key] = matched(
            [r for r in points if agree(r, high, True)], lookup, pages, 30 if high else None
        )
    return dict(natural=original, matched=paired)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    summary = analyze(read(folder / "fields.jsonl"))
    (folder / "metrics.json").write_text(
        json.dumps(summary, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2) + "\n",
        encoding="utf8",
    )
    for name in NATURAL:
        print(name, summary["natural"][name]["safety"])
    for name, m in summary["matched"].items():
        print(
            name,
            m["n"],
            m["guarded"]["localized"],
            m["guarded"]["halo"],
            m["guarded"]["dust"],
            m.get("result"),
        )
