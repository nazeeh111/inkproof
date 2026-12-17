"""Supplemental region experiment. See docs/research/window-plan.md.

Run from the checkout root. Read unlabelled boxes and claims only while
deriving the certificates. Join to the answer file once the ledger is closed.
All counts are field counts. Each field occurs once at each tolerance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from inkproof import verify
from inkproof.window import sufficient_window
from tools.check_window import check

from .study.lock import verify_inputs
from .trials import controlled, read_corpus

CATALOG = Path("benchmarks/corpus/pages.jsonl")


def encoded(obj):
    return (
        json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        + "\n"
    )


def run(projected, out):
    """Consume the projection from benchmarks.study.prepare."""
    cv2.setNumThreads(1)
    inputs = projected / "claims.jsonl"
    with out.open("x", encoding="utf8") as log:
        for page in read_corpus(inputs):
            if set(page) != {"id", "image", "sha256", "words"} or any(
                set(w) != {"id", "box", "text"} for w in page["words"]
            ):
                raise ValueError("Provide a claims-only projection")
            with Image.open(projected / page["image"]) as im:
                source = np.array(im.convert("L"))
            report = verify(source, page["words"], check_edges=False, embed=False, detail=True)
            report.replay(source)
            for item in report.findings:
                cmp = item["evidence"].get("comparison", {})
                fields = {
                    "page": page["id"],
                    "id": item["ids"][0],
                    "box": item["box"],
                    "claim": item["text"],
                    "status": item["status"],
                    "suggestion": item["suggestion"],
                    "score": item["evidence"]["review_score"],
                    "labels": cmp.get("labels"),
                    "gap": cmp.get("probes", {}).get("nominal"),
                }
                for t in (0, 4):
                    result = sufficient_window(cmp, tolerance=t, diagnostics=True)
                    record = result.pop("certificate", None)
                    if record:
                        validated = check(record)
                        if validated != {
                            "window": result["window"],
                            "preference": result["preference"],
                            "minimum_gap": result["minimum_gap"],
                        }:
                            raise ValueError("Different independent recheck")
                        result["certificate_sha256"] = hashlib.sha256(
                            encoded(record).encode()
                        ).hexdigest()
                    fields[str(t)] = result
                log.write(encoded(fields))
            log.flush()
            print(page["id"], len(report.findings), "compared", flush=True)


def quartiles(values):
    return np.quantile(values, [0.25, 0.5, 0.75], method="linear").tolist() if values else None


def outcome(rows, t):
    cases = [(r, r[str(t)]) for r in rows]
    eligible = [
        (r, item)
        for r, item in cases
        if item["reason"] not in ("missing_pair", "frame_limit", "tie")
    ]
    stable = [(r, i) for r, i in eligible if i.get("vertices")]
    issued = [(r, i) for r, i in stable if i["status"] == "certified"]

    def control(items, name):
        regions = [(r, i, i["controls"][name]) for r, i in items if i["controls"][name] is not None]
        return {
            "tested": len(regions),
            "unavailable": len(items) - len(regions),
            "vertex_failure": sum(m["vertex_min"] <= 0 for _, _, m in regions),
            "inconclusive_blend": sum(
                m["vertex_min"] > 0 and m["blend_bound"] <= 0 for _, _, m in regions
            ),
            "relative_to_frame": quartiles([m["area"] / i["frame_area"] for _, i, m in regions]),
        }

    def controls(items):
        return {k: control(items, k) for k in ("frame", "nominal", "heatmap")}

    def ratio(num, den):
        return num / den if den else None

    failures = Counter(i["reason"] for _, i in cases if i["status"] != "certified")
    optimum = sum(i["optimal"] for _, i in issued)
    exact = ratio(optimum, len(issued))
    rate = ratio(len(issued), len(stable))
    crop = quartiles([i["upper_area"] / i["frame_area"] for _, i in issued])

    def size(box):
        x, y, r, b = box
        return (r - x) * (b - y)

    relative = quartiles([i["upper_area"] / size(r["box"]) for r, i in issued])
    bounds = quartiles([i["lower_area"] / i["frame_area"] for _, i in stable])
    hits = controls(stable)
    heat_failure = ratio(hits["heatmap"]["vertex_failure"], hits["heatmap"]["tested"])

    def wrong_votes(items):
        return sum(r["labels"][1 if i["preference"] > 0 else 0] != r["truth"] for r, i in items)

    clean = [(r, i) for r, i in issued if r["claim"] == r["truth"]]
    flagged = [(r, i) for r, i in issued if r["status"] == "flag"]
    return {
        "n": len(rows),
        "eligible_untied": len(eligible),
        "stable_eligible": len(stable),
        "certified": len(issued),
        "failure_counts": dict(failures),
        "optimal": optimum,
        "certificate_rate": rate,
        "optimal_among_certified": exact,
        "finite_area_over_frame_quartiles": bounds,
        "area_over_witness_quartiles": crop,
        "area_over_field_quartiles": relative,
        "controls_untied": controls(eligible),
        "controls_stable": hits,
        "heatmap_fails_vertex_on_stable": heat_failure,
        "vertices_inconclusive_blend": sum(i["vertices"]["blend_bound"] <= 0 for _, i in stable),
        "incorrect_preferred": wrong_votes(issued),
        "both_wrong": sum(r["truth"] not in r["labels"] for r, _ in issued),
        "on_flagged": {"n": len(flagged), "incorrect_preferred": wrong_votes(flagged)},
        "on_clean": {
            "n": len(clean),
            "incorrect_preferred": wrong_votes(clean),
            "incorrect_suggestion": sum(
                r["suggestion"] is not None and r["suggestion"] != r["truth"] for r, _ in clean
            ),
        },
        "by_decision": {
            name: {"certified": len(x), "incorrect_preferred": wrong_votes(x)}
            for name in ("flag", "abstain", "supported")
            for x in [[(r, i) for r, i in issued if r["status"] == name]]
        },
        "targets": None
        if t
        else {
            "certificate_rate": None if rate is None else rate >= 0.8,
            "optimality": None if exact is None else exact >= 0.5,
            "area": None if crop is None else crop[1] <= 0.5,
            "heatmap_warning": None if heat_failure is None else heat_failure >= 0.10,
        },
    }


def analyze(path, reference):
    runtime = json.loads((reference / "runtime.json").read_text())
    original = (reference / "fields.jsonl").read_bytes()
    if runtime["field_sha256"] != hashlib.sha256(original).hexdigest():
        raise ValueError("Invalid reference ledger digest")
    old = {
        (i["page"], i["id"]): i
        for i in map(json.loads, original.splitlines())
        if i["track"] == "controlled"
    }
    raw = path.read_bytes()
    trials = {
        (p["id"], w["id"]): (p["family"], w) for p in read_corpus(CATALOG) for w in controlled(p)
    }
    entries = list(map(json.loads, raw.splitlines()))
    for r in entries:
        key = (r["page"], r["id"])
        family, trial = trials.pop(key)
        if any(trial[k] != r[k] for k in ("claim", "box")):
            raise ValueError(f"Trial mismatch at {key}")
        saved = old.pop(key)
        if any(saved[k] != r[k] for k in ("status", "suggestion", "score", "gap")):
            raise ValueError(f"Detailed replay differs at {key}")
        r.update(family=family, truth=trial["truth"])
    if trials or old or len(entries) != 1402:
        raise ValueError("Expected the exact primary controlled cohort")
    families = sorted({r["family"] for r in entries})
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "field_sha256": runtime["field_sha256"],
        "tolerances": {
            t: {
                "all": outcome(entries, t),
                "family": {
                    f: outcome([r for r in entries if r["family"] == f], t) for f in families
                },
            }
            for t in (0, 4)
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    execute = sub.add_parser("run")
    execute.add_argument("projection", type=Path)
    execute.add_argument("out", type=Path)
    summary = sub.add_parser("analyze")
    summary.add_argument("ledger", type=Path)
    summary.add_argument("output", type=Path)
    summary.add_argument("--reference", type=Path, default=Path("benchmarks/results/primary"))
    args = parser.parse_args()
    verify_inputs()
    if args.mode == "run":
        run(args.projection, args.out)
    else:
        result = analyze(args.ledger, args.reference)
        args.output.write_text(json.dumps(result, sort_keys=True, allow_nan=False, indent=2) + "\n")
