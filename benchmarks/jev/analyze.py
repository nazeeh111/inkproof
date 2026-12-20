"""Link a complete Jev run to the published primary ledgers. No inference."""

from __future__ import annotations

import argparse
import json
import runpy
from collections import Counter
from pathlib import Path

import assets
import ledger
import numpy as np
import project

INPUTS = {
    "study/metrics.py": "91b2531515a93e55f4d29472daf8523ec34129921572dd0fc3c567009ef64527",
    "results/primary/fields.jsonl": "acb2fee0359c2717b3e500218b48ecd102515c6ef41e488ef8c4fd676a48ecbd",
    "results/ctc/scores.jsonl": "05cc80eaa7c41cbf35480053d72e1220b3f0211cf46124eb3e751c3520bc8108",
}
TRACKS = ("controlled", "ppocr", "tesseract")
CLOSED = ("jev", "inkproof", "raw", "adjusted")


def prefer(a, b):
    return "first" if a > b else "second" if b > a else "tie"


def join(root, queries, results):
    for name, pin in INPUTS.items():
        assets.verify(root / name, pin)
    if set(results) != set(range(len(queries))):
        raise ValueError("Incomplete primary panel")
    data = project.rows(root / "results/primary/fields.jsonl")
    tracks = {
        key: {(item["page"], item["id"]): item for item in data if item["track"] == key}
        for key in TRACKS
    }
    if len(data) != 4206 or any(len(v) != 1402 for v in tracks.values()):
        raise ValueError("Invalid original study")
    ctc = [
        ((page["id"], word["id"]), word["choice"])
        for page in project.rows(root / "results/ctc/scores.jsonl")
        for word in page["words"]
    ]
    comparisons = []
    disagreements = Counter()
    for i, ((key, ctc_choices), query) in enumerate(zip(ctc, queries, strict=True)):
        trial, pp, tess = (tracks[t][key] for t in TRACKS)
        truth = trial["truth"]
        pair = [truth, trial["foil"]]
        if trial["closed_first"] == pair[1]:
            pair.reverse()
        expected = list(dict.fromkeys([*pair, pp["claim"], tess["claim"]]))
        if (
            trial["closed_first"] != pair[0]
            or expected != query["texts"]
            or any(
                row["truth"] != truth
                or row["box"] != trial["box"]
                or row["family"] != trial["family"]
                for row in (pp, tess)
            )
            or pp["other"] != tess["claim"]
            or tess["other"] != pp["claim"]
        ):
            raise ValueError(f"Field mismatch {key}")
        values = dict(zip(expected, results[i], strict=True))
        # Use only the submitted claim's own consistency for review.
        for row in (trial, pp, tess):
            row["scores"]["jev"] = -values[row["claim"]]
        answer = "first" if pair[0] == truth else "second"
        choice = prefer(values[pair[0]], values[pair[1]])
        comparisons.append(
            {
                "family": trial["family"],
                "inkproof": trial["closed_strict"],
                "jev": choice == answer,
                "tie": choice == "tie",
                "raw": ctc_choices["raw"] == answer,
                "adjusted": ctc_choices["adjusted"] == answer,
            }
        )
        if pp["claim"] == tess["claim"]:
            continue
        disagreements["n"] += 1
        p, t = pp["claim"], tess["claim"]
        winner = prefer(values[p], values[t])
        selected = {"first": p, "second": t, "tie": None}[winner]
        disagreements["neither_candidate_correct"] += int(truth not in (p, t))
        disagreements["ties"] += int(selected is None)
        disagreements["strict_correct"] += int(selected == truth)
        disagreements["strict_wrong"] += int(selected is not None and selected != truth)
        for source, original in (("ppocr", p), ("tesseract", t)):
            disagreements[source + "_correct"] += int(original == truth)
            disagreements[source + "_harmed"] += int(
                selected is not None and original == truth and selected != truth
            )
            disagreements[source + "_rescued"] += int(original != truth and selected == truth)
    if len({k for k, _ in ctc}) != 1402:
        raise ValueError("Missing or duplicated CTC rows")
    return (
        {name: list(rows.values()) for name, rows in tracks.items()},
        comparisons,
        dict(disagreements),
    )


def flag_counts(rows, flag):
    wrong = [r for r in rows if r["truth"] != r["claim"]]
    hits = sum(flag(r) for r in wrong)
    alerts = sum(flag(r) for r in rows)
    return {
        "true_alerts": hits,
        "false_alerts": alerts - hits,
        "unflagged_errors": len(wrong) - hits,
        "precision": hits / alerts if alerts else None,
        "recall": hits / len(wrong) if wrong else None,
    }


def review(rows, names, metrics, *, intervals):
    def rankings(sample):
        labels = [r["truth"] != r["claim"] for r in sample]
        return {
            method: metrics["ranking"](labels, [r["scores"][method] for r in sample])
            for method in names
        }

    out = {
        "n": len(rows),
        "wrong": sum(r["claim"] != r["truth"] for r in rows),
        "methods": rankings(rows),
        "jev_below_half": flag_counts(rows, lambda r: -r["scores"]["jev"] < 0.5),
        "inkproof_flags": flag_counts(rows, lambda r: r["status"] == "flag"),
    }
    if intervals:
        for merge in (False, True):
            sample = metrics["resample"](rows, names, merge_weather=merge)
            out["weather_merged" if merge else "by_series"] = {
                "clusters": sample["clusters"],
                "ap": sample["ap"],
                "inkproof_minus_jev_ap": sample["paired_gain"]["jev"],
            }
        out["leave_one_out_ap"] = {
            family: {
                m: s["ap"] for m, s in rankings([r for r in rows if r["family"] != family]).items()
            }
            for family in sorted({r["family"] for r in rows})
        }
    return out


def closed(rows):
    n = len(rows)
    out = {
        "n": n,
        "jev_ties": sum(r["tie"] for r in rows),
        "strict_correct": {k: sum(r[k] for r in rows) for k in CLOSED},
        "jev_minus_other": {},
    }
    for k in CLOSED[1:]:
        left = sum(r["jev"] and not r[k] for r in rows)
        right = sum(r[k] and not r["jev"] for r in rows)
        out["jev_minus_other"][k] = {
            "jev_only": left,
            "other_only": right,
            "accuracy_difference": (left - right) / n,
        }
    return out


def paired(rows, merge):
    families = [r["family"] for r in rows]
    if merge:
        families = ["weather" if f in ("quarter", "observatory") else f for f in families]
    keys = sorted(set(families))
    counts = np.zeros((len(keys), len(CLOSED)), dtype=int)
    for f, row in zip(families, rows, strict=True):
        counts[keys.index(f)] += [row[k] for k in CLOSED]
    n = len(keys)
    weights = np.random.default_rng(19387).multinomial(n, [1 / n] * n, size=4000)
    den = weights @ np.array([families.count(k) for k in keys])
    successes = weights @ counts
    return {
        name: np.percentile((successes[:, 0] - successes[:, j]) / den, [2.5, 97.5]).tolist()
        for j, name in enumerate(CLOSED)
        if j
    }


def summarize(root, tracks, comparisons, disagreements, *, intervals=True):
    assets.verify(root / "study/metrics.py", INPUTS["study/metrics.py"])
    metrics = runpy.run_path(str(root / "study/metrics.py"))
    out = {
        "inputs_sha256": INPUTS,
        "queries_sha256": ledger.PINS["primary"],
        "code_sha256": ledger.identity(),
        "analysis_sha256": assets.checksum(Path(__file__)),
        "natural_disagreements": disagreements,
        "closed": closed(comparisons),
    }
    for track in TRACKS:
        names = ["inkproof", "jev"]
        if track == "controlled":
            names.extend(["ppocr", "tesseract", "ocr_sum"])
        else:
            names.extend(["uncertainty", "other_reader", "pooled_uncertainty", "disagreement"])
        out[track] = review(tracks[track], names, metrics, intervals=intervals)
    agreements = [r for r in tracks["ppocr"] if r["claim"] and r["claim"] == r["other"]]
    high = [r for r in agreements if min(r["confidence"], r["other_confidence"]) >= 0.90]
    for name, group in (("agreement", agreements), ("high_agreement", high)):
        out[name] = review(
            group, ["inkproof", "jev", "pooled_uncertainty"], metrics, intervals=intervals
        )
    if intervals:
        out["series_bootstrap"] = {"seed": 19387, "draws": 4000, "percentiles": [2.5, 97.5]}
        out["closed"]["jev_minus_other_intervals"] = paired(comparisons, False)
        out["closed"]["weather_merged_intervals"] = paired(comparisons, True)
        out["closed"]["leave_one_out"] = {
            key: closed([r for r in comparisons if r["family"] != key])
            for key in sorted({r["family"] for r in comparisons})
        }
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("queries", type=Path)
    p.add_argument("notices", nargs="+", type=Path)
    p.add_argument("--benchmarks", type=Path, default=Path("benchmarks"))
    args = p.parse_args()
    queries = ledger.load(args.queries, "primary")
    results = ledger.recover(args.notices, queries, "primary")
    summary = summarize(args.benchmarks, *join(args.benchmarks, queries, results))
    summary["score_vector_sha256"] = ledger.sha256(
        ledger.encode([results[i] for i in range(len(queries))])
    ).hexdigest()
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
