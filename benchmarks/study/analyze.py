"""Rebuild all summary statistics from ledger rows, without importing the OCRs."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .metrics import (
    calibration,
    calls,
    closed,
    fit_calibrator,
    group,
    probability,
    ranking,
    ratio,
    resample,
)

COMPARATORS = (
    "one_font",
    "residual",
    "jaccard",
    "overlap_chamfer",
    "ppocr",
    "tesseract",
    "ocr_sum",
    "ocr_stack",
    "vfv",
    "vfv_export",
)
CONTROLLED_SIZE = 1402


def load(path):
    raw = (path / "fields.jsonl").read_bytes()
    runtime = json.loads((path / "runtime.json").read_text())
    if hashlib.sha256(raw).hexdigest() != runtime["field_sha256"]:
        raise ValueError(f"Field ledger digest mismatch in {path}")
    rows = list(map(json.loads, raw.splitlines()))
    if len(rows) != runtime["rows"] or len({(r["page"], r["id"], r["track"]) for r in rows}) != len(
        rows
    ):
        raise ValueError("Repeated or missing cases")
    return group(rows, lambda r: r["track"]), runtime


def save(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2, sort_keys=True) + "\n"
    )


def train(paths, target):
    pools = [load(p)[0]["controlled"] for p in paths]
    rows = [r for pool in pools for r in pool]
    if any(r["condition"] not in ("print", "fax", "micro") and r["family"] != "nics" for r in rows):
        raise ValueError("Only generated development pages and NICS may calibrate the mappings")
    from ..synthetic import FONTS

    if {r["family"] for r in rows} != {"nics", *FONTS["dev"]} or len(rows) != 1475:
        raise ValueError("Expected the full development pool")
    settings = {
        "independent": ["inkproof"],
        "ocr_stack": ["ppocr", "tesseract"],
        "augmented": ["ppocr", "tesseract", "inkproof"],
    }
    fits = {key: fit_calibrator(rows, val) for key, val in settings.items()}
    fits["inputs"] = {
        p.name: hashlib.sha256((p / "fields.jsonl").read_bytes()).hexdigest() for p in paths
    }
    save(target, fits)


def _score(rows, name):
    return np.array([r["scores"][name] for r in rows])


def norm(t):
    # Only an explicitly named sensitivity check. The literal track is untouched.
    return t.replace("·", ".")


def _sensitivity(rows):
    copy = []
    for r in rows:
        item = dict(r, truth=norm(r["truth"]), claim=norm(r["claim"]))
        if item["suggestion"] is not None:
            item["suggestion"] = norm(item["suggestion"])
        copy.append(item)
    return calls(copy)


def _basic(rows):
    y = np.array([int(r["truth"] != r["claim"]) for r in rows])
    return {
        "decisions": calls(rows),
        "ranking": ranking(y, _score(rows, "inkproof")),
        "empty_claims": sum(not r["claim"] for r in rows),
    }


def _uncertainty(rows):
    def label(r):
        return r["family"]

    if (
        len({label(r) for r in rows}) == 1
        and len({r["page"] for r in rows}) > 1
        and rows[0]["page"].startswith("cord")
    ):
        return [dict(r, family=r["page"]) for r in rows]
    return rows


def summarize(rows, track, fits, out, *, bootstrap=True, aliases=False):
    if not rows:
        return {"decisions": calls([]), "reason": "Empty subset"}
    y = np.array([int(r["truth"] != r["claim"]) for r in rows])
    methods = list(rows[0]["scores"])
    if any(set(r["scores"]) != set(methods) for r in rows):
        raise ValueError("Unmatched method scores")
    prob = probability(rows, fits["independent"])
    result = {
        **_basic(rows),
        "calibration": calibration(y, prob),
        "family": {k: _basic(v) for k, v in group(rows, lambda r: r["family"]).items()},
        "condition": {k: _basic(v) for k, v in group(rows, lambda r: r["condition"]).items()},
        "warnings": dict(Counter(token for row in rows for token in row["warnings"])),
    }
    if aliases:
        result["mapping_mid_dot_to_period"] = _sensitivity(rows)
    if track == "controlled":
        for name in ("ocr_stack", "augmented"):
            pred = probability(rows, fits[name])
            result[name + "_calibration"] = calibration(y, pred)
            for row, value in zip(rows, pred, strict=True):
                row["scores"][name] = float(value)
            methods.append(name)
        result["closed_pair"] = closed(rows)
        result["ablation_no_adaptation"] = calls(rows, prefix="unadapted_")
        result["plus_one_pixel"] = calls(rows, prefix="shifted_")
        changed = [r for r in rows if r["status"] != r["shifted_status"]]
        result["plus_one_pixel"].update(
            changed=len(changed),
            decisions_flipped=sum(
                "abstain" not in (r["status"], r["shifted_status"]) for r in changed
            ),
            suggestions_changed=sum(r["suggestion"] != r["shifted_suggestion"] for r in rows),
            changes_from_abstain=sum(r["status"] == "abstain" for r in changed),
            changed_to_abstain=sum(r["shifted_status"] == "abstain" for r in changed),
        )
        result["by_error"] = {k: calls(v) for k, v in group(rows, lambda r: r["kind"]).items()}
        result["proposal_errors"] = {
            name: sum(r["truth"] != r[name] for r in rows)
            for name in ("projection", "proposal", "bounded_reading")
        }
    scores = {}
    curves = {}
    for m in methods:
        score = ranking(
            y,
            _score(rows, m),
            curve=m in ("inkproof", "ocr_sum", "ppocr", "tesseract", "augmented"),
        )
        if "pr" in score:
            curves[m] = score.pop("pr")
        scores[m] = score
    result["methods"] = scores
    if track == "controlled":
        result["strongest_comparator"] = max(
            (m for m in COMPARATORS if m in scores), key=lambda m: scores[m]["ap"]
        )
    if track in ("controlled", "ppocr", "tesseract"):
        save(out / (track + "-pr.json"), curves)
    selected = _uncertainty(rows)
    n_clusters = len({r["family"] for r in selected})
    if bootstrap and n_clusters >= 2:
        result["series_intervals"] = resample(selected, methods, competitors=COMPARATORS)
        if n_clusters <= 15:
            if "quarter" in result["series_intervals"]["clusters"]:
                result["merged_weather"] = resample(
                    rows, methods, merge_weather=True, competitors=COMPARATORS
                )
            result["leave_one_out"] = {}
            for family in result["series_intervals"]["clusters"]:
                remaining = [r for r in rows if r["family"] != family]
                hits = [r["truth"] != r["claim"] for r in remaining]
                result["leave_one_out"][family] = {
                    m: ranking(hits, _score(remaining, m))["ap"] for m in methods
                }
    return result


def join_vfv(rows, path, catalog):
    """Join verified capture records to precisely the nominated candidates."""
    from ..trials import read_corpus

    pages = {r["id"]: r["sha256"] for r in read_corpus(catalog)}
    lookup = {}
    for page in map(json.loads, path.read_text().splitlines()):
        if not (page["engine"] == "VFV" and pages[page["id"]] == page["sha256"]):
            raise ValueError("Unbound VFV image")
        for word in page["words"]:
            key = page["id"], word["id"]
            if key in lookup:
                raise ValueError("Repeated VFV region")
            lookup[key] = word
    missing = 0
    for row in rows:
        word = lookup.pop((row["page"], row["id"]))
        if word["text"] != row["claim"] or word["box"] != row["box"]:
            raise ValueError("VFV candidate or geometry drift")
        for method, k in (("vfv", "anomaly"), ("vfv_export", "export_anomaly")):
            # Never drop a failure. 0.5 is the predeclared uninformative score.
            row["scores"][method] = float(word[k]) if word[k] is not None else 0.5
        missing += int(word["anomaly"] is None or word["export_anomaly"] is None)
    if lookup:
        raise ValueError("Excess VFV fields")
    return {"failures": missing, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def assess(summary):
    main = summary["controlled"]
    d = main["decisions"]
    best = main["series_intervals"]["gain_over_max"]
    agreement = summary["agreement"]["decisions"]
    meets_scope = d["n"] >= 500 and len(main["family"]) >= 5
    return {
        "scope": meets_scope,
        "primary_ranking": main["ranking"]["ap"] >= 0.90
        and best["low"] is not None
        and best["low"] > 0,
        "safe_alerting": (d["precision"] or 0) >= 0.98
        and (d["recall"] or 0) >= 0.70
        and d["false_correction_rate"] <= 0.005,
        "selective_reliability": (d["selective_accuracy"] or 0) >= 0.99 and d["coverage"] >= 0.50,
        "review_effort": main["ranking"]["effort_at_80"] <= 0.25,
        "calibration": main["calibration"]["ece"] <= 0.05,
        "throughput": summary["throughput"]["steady_wall_fields_s"] >= 10,
        "natural_consensus": None
        if agreement["errors"] < 30
        else ((agreement["recall"] or 0) >= 0.5 and (agreement["precision"] or 0) >= 0.95),
    }


def analyze(directory, calibrators, *, bootstrap=True, primary=False):
    data, runtime = load(directory)
    fits = json.loads(calibrators.read_text())
    summary = {}
    if primary and (
        len(data["controlled"]) != CONTROLLED_SIZE
        or set(data) != {"controlled", "ppocr", "tesseract"}
    ):
        raise ValueError("Incomplete primary data")
    if primary:
        summary["vfv"] = join_vfv(
            data["controlled"],
            directory / "vfv.jsonl",
            Path(__file__).resolve().parents[1] / "corpus" / "pages.jsonl",
        )
    for track, rows in data.items():
        summary[track] = summarize(
            rows, track, fits, directory, bootstrap=bootstrap, aliases=track != "controlled"
        )
    if "ppocr" in data:
        reference = data["ppocr"]
        agreement = [r for r in reference if r["agreed"]]
        for name, chosen in [
            ("agreement", agreement),
            ("high_agreement", [r for r in agreement if r["high"]]),
        ]:
            summary[name] = summarize(
                chosen, name, fits, directory, bootstrap=bootstrap, aliases=True
            )
        if {r["page"] + ":" + r["id"] for r in agreement} != {
            r["page"] + ":" + r["id"] for r in data["tesseract"] if r["agreed"]
        }:
            raise ValueError("Unpaired consensus readers")
    times = runtime["timing"]
    first = data["controlled"][0]["page"]
    steady = [v for name, v in times.items() if name != first]
    summary["throughput"] = {
        "first_page": first,
        "first_seconds": times[first]["wall_s"],
        "all_seconds": sum(v["wall_s"] for v in times.values()),
        "steady_wall_fields_s": ratio(
            sum(t["n"] for t in steady), sum(t["wall_s"] for t in steady)
        ),
        "steady_cpu_fields_s": ratio(sum(t["n"] for t in steady), sum(t["cpu_s"] for t in steady)),
        "peak_process_mib": runtime["max_rss_mib"],
    }
    if primary:
        summary["targets"] = assess(summary)
    save(directory / "metrics.json", summary)
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--calibration", type=Path, required=True)
    p.add_argument("--train", nargs=2, type=Path, metavar=("REAL_DEV", "GENERATED_DEV"))
    p.add_argument("--primary", type=Path)
    p.add_argument("--additional", nargs="*", type=Path, default=[])
    args = p.parse_args()
    if args.train:
        train(args.train, args.calibration)
    if args.primary:
        summary = analyze(args.primary, args.calibration, primary=True)
        print(args.primary, summary["targets"])
    for path in args.additional:
        summary = analyze(path, args.calibration)
        print(path, summary["controlled"]["decisions"])


if __name__ == "__main__":
    main()
