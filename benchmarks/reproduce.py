"""Run from the repository root. Write a new result tree without editing the record.

The default uses captured recognizer predictions and VFV scores. To rerun
those separately first, see benchmarks/REPRODUCE.md. No network requests.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import sys
from collections import Counter
from pathlib import Path

from .study.lock import ROOT, verify_inputs

BASE = ROOT / "benchmarks"
RESULTS = BASE / "results"
CATALOG = {"primary": "corpus", "receipts": "receipts", "sheets": "sheets/test"}
DECISIONS = (
    "status",
    "suggestion",
    "shifted_status",
    "shifted_suggestion",
    "unadapted_status",
    "unadapted_suggestion",
    "closed_tie",
    "closed_decision",
    "closed_strict",
)
PR_FILES = ("controlled-pr.json", "ppocr-pr.json", "tesseract-pr.json", "metrics.json")


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def check_manifest():
    f = RESULTS / "SHA256SUMS"
    entries = f.read_text().splitlines()
    for line in entries:
        value, name = line.split("  ", 1)
        path = RESULTS / name
        if not path.resolve().is_relative_to(RESULTS.resolve()) or digest(path) != value:
            raise ValueError("Changed study record: " + name)
    print(f"Verified {len(entries)} result digests")


def matching(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(matching(val, b[k]) for k, val in a.items())
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(matching(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, float) and isinstance(b, float):
        return math.isclose(a, b, abs_tol=1e-10, rel_tol=1e-10)
    return type(a) is type(b) and a == b


def keyed(file):
    rows = list(map(json.loads, file.read_bytes().splitlines()))
    mapping = {(r["page"], r["id"], r["track"]): r for r in rows}
    if len(mapping) != len(rows):
        raise ValueError("Duplicate field key")
    return mapping


def compare(reference, new):
    left = reference / "fields.jsonl"
    right = new / "fields.jsonl"
    old = keyed(left)
    actual = keyed(right)
    if old.keys() != actual.keys():
        raise ValueError("Different field keys")
    changes = []
    compared = Counter()
    different = Counter()
    for key, row in old.items():
        second = actual[key]
        for col in ("page", "id", "family", "box", "claim", "truth", "track", "condition"):
            if row[col] != second[col]:
                raise ValueError(f"Changed input at {key}/{col}")
        if row.keys() != second.keys():
            raise ValueError(f"Different output fields at {key}")
        for col in row:
            if col in DECISIONS:
                compared[col] += 1
            if row[col] != second[col]:
                different[col] += 1
        if any(row[k] != second[k] for k in DECISIONS if k in row):
            changes.append(list(key))
    return {
        "n": len(old),
        "byte_identical": left.read_bytes() == right.read_bytes(),
        "ref_sha256": digest(left),
        "sha256": digest(right),
        "checked": dict(compared),
        "changed_columns": dict(different),
        "discrete_differences": len(changes),
        "decision_keys": changes,
    }


def launch(output, names, metrics_only):
    if output.exists():
        raise ValueError("Use a new directory. Existing results will not be overwritten.")
    verify_inputs()
    check_manifest()
    from .study.analyze import analyze
    from .study.run import run

    output.mkdir(parents=True)
    evidence = {
        "os": platform.system(),
        "arch": platform.machine(),
        "python": platform.python_version(),
        "metrics_only": metrics_only,
        "cohorts": {},
    }
    status = 0
    for key in names:
        here = output / key
        here.mkdir()
        ref = RESULTS / key
        upstream = RESULTS / "captures" / key
        if metrics_only:
            for f in ("runtime.json", "fields.jsonl"):
                shutil.copyfile(ref / f, here / f)
        else:
            run(
                BASE / CATALOG[key] / "pages.jsonl",
                upstream / "ppocr.jsonl",
                upstream / "tesseract.jsonl",
                here,
            )
        if key == "primary":
            shutil.copyfile(ref / "vfv.jsonl", here / "vfv.jsonl")
        summary = analyze(here, BASE / "calibration.json", primary=key == "primary")
        info = {"ap": summary["controlled"]["ranking"]["ap"], "rate": summary["throughput"]}
        if metrics_only:
            checks = {
                f: matching(json.loads((here / f).read_bytes()), json.loads((ref / f).read_bytes()))
                for f in PR_FILES
            }
            info["recomputed"] = checks
            if not all(checks.values()):
                status = 1
        else:
            info["inference"] = compare(ref, here)
        evidence["cohorts"][key] = info
        print(key, json.dumps(info, sort_keys=True), flush=True)
    (output / "replay.json").write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n")
    return status, evidence


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--cohort", choices=list(CATALOG), action="append")
    parser.add_argument(
        "--metrics-only",
        action="store_true",
        help="Recompute metrics and every saved curve from the raw scored records.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Stop with exit 2 for any discrete decision difference.",
    )
    arg = parser.parse_args()
    for thread in (
        "VECLIB_MAXIMUM_THREADS",
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "MKL_NUM_THREADS",
    ):
        os.environ[thread] = "1"
    rc, comparison = launch(arg.output, arg.cohort or list(CATALOG), arg.metrics_only)
    if arg.strict and any(
        d.get("inference", {}).get("discrete_differences") for d in comparison["cohorts"].values()
    ):
        print(
            "Discrete decisions changed. Inspect replay.json for the exact records.",
            file=sys.stderr,
        )
        rc = 2
    raise SystemExit(rc)
