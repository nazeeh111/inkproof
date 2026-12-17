"""Run with python -m benchmarks.structure.run. See PLAN.md for the registered design."""

from __future__ import annotations

import argparse
import json
import platform
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from statistics import mean

from .cases import HERE, encode, prepare, sha
from .observations import METHODS, PAIRS, STATUS, measure


def by_excerpt(records):
    return [r["table"].split("/")[0] for r in records]


def counts(success, excerpts):
    totals = Counter(excerpts)
    good = Counter(e for e, ok in zip(excerpts, success, strict=True) if ok)
    return {
        "successes": sum(success),
        "per_excerpt": {e: good[e] for e in sorted(totals)},
        "excerpt_macro": round(mean(good[e] / totals[e] for e in totals), 8),
    }


def contrast(outcomes, comparison, excerpts):
    paired = list(zip(outcomes, comparison, strict=True))
    delta = [int(a) - int(b) for a, b in paired]
    return {
        "ink_only": delta.count(1),
        "control_only": delta.count(-1),
        "both": sum(a and b for a, b in paired),
        "neither": sum(not a and not b for a, b in paired),
        "pooled_difference": round(mean(delta), 8),
        "excerpt_macro_difference": round(
            mean(
                mean(d for d, key in zip(delta, excerpts, strict=True) if key == e)
                for e in sorted(set(excerpts))
            ),
            8,
        ),
    }


def summarize_relations(claims, condition):
    excerpts = by_excerpt(claims)
    tasks = {}
    for name, (true, false) in PAIRS.items():
        successes, summary = {}, {}
        for method in METHODS:
            codes = [row[condition][method] for row in claims]
            ok = [s[true] == "s" and s[false] == "f" for s in codes]
            successes[method] = ok
            summary[method] = {
                **counts(ok, excerpts),
                "true": {k: sum(s[true] == v for s in codes) for k, v in STATUS.items()},
                "false": {k: sum(s[false] == v for s in codes) for k, v in STATUS.items()},
            }
        summary["ink_vs"] = {
            m: contrast(successes["ink"], successes[m], excerpts) for m in METHODS if m != "ink"
        }
        n_ink = sum(successes["ink"])
        if condition == "source":
            summary["target_met"] = 100 * n_ink >= 95 * len(claims)
        else:
            summary["target_met"] = n_ink > max(sum(successes[m]) for m in ("boxes", "simple"))
        tasks[name] = summary
    return tasks


def summarize_omissions(omissions):
    excerpts = by_excerpt(omissions)
    successes, summary = {}, {}
    for method in ("ink", "gaps"):
        pairs = [(row["complete"][method], row["deleted"][method]) for row in omissions]
        ok = [before["localized"] == 0 and after["localized"] > 0 for before, after in pairs]
        successes[method] = ok
        summary[method] = {
            **counts(ok, excerpts),
            "complete_tables_with_flags": sum(a["flags"] > 0 for a, _ in pairs),
            "complete_flags": sum(a["flags"] for a, _ in pairs),
            "complete_localized_tables": sum(a["localized"] > 0 for a, _ in pairs),
            "complete_abstentions": sum(a["abstained"] for a, _ in pairs),
            "deleted_localized_tables": sum(b["localized"] > 0 for _, b in pairs),
            "deleted_unmatched_flags": sum(b["flags"] - b["localized"] for _, b in pairs),
            "deleted_abstentions": sum(b["abstained"] for _, b in pairs),
        }
    summary["ink_vs_gaps"] = contrast(successes["ink"], successes["gaps"], excerpts)
    summary["localization_target_met"] = 100 * summary["ink"]["successes"] >= 80 * len(omissions)
    summary["control_target_met"] = 100 * summary["ink"]["complete_tables_with_flags"] <= 5 * len(
        omissions
    )
    return summary


def summarize(claims, omissions):
    return {
        "centers": len(claims),
        "centers_per_excerpt": dict(Counter(by_excerpt(claims))),
        "omission_trials": len(omissions),
        "omissions_per_excerpt": dict(Counter(by_excerpt(omissions))),
        "source": summarize_relations(claims, "source"),
        "padded": summarize_relations(claims, "padded"),
        "omissions": summarize_omissions(omissions),
    }


def verify_lock():
    import inkproof.layout as layout

    lock = json.loads((HERE / "lock.json").read_text())
    for name, expected in lock["files"].items():
        if sha((HERE / name).read_bytes()) != expected:
            raise ValueError(f"Changed protocol file: {name}")
    if sha(Path(layout.__file__).read_bytes()) != lock["layout_sha256"]:
        raise ValueError("The loaded layout implementation has changed")
    return layout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Local source directory")
    parser.add_argument("--fetch", action="store_true", help="Download missing locked files")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Check inputs and eligibility only")
    mode.add_argument("--output", type=Path, help="New results directory")
    args = parser.parse_args()
    if args.output is not None and args.output.exists():
        parser.error("Use a new output directory")
    import cv2
    import pypdfium2 as pdf

    cv2.setNumThreads(1)
    layout = verify_lock()
    inventory, regions = prepare(args.data, args.fetch)
    if encode(inventory) != (HERE / "eligibility.json").read_bytes():
        raise ValueError(
            "Eligibility differs from the locked set. Check the files and PDFium build."
        )
    print(json.dumps(inventory["counts"], sort_keys=True), flush=True)
    if args.check:
        return

    claims, omissions = measure(layout, regions)
    if len(claims) != inventory["counts"]["eligible"] or len(omissions) != len(regions):
        raise RuntimeError("Trial accounting failed")
    result = summarize(claims, omissions)
    runtime = {
        "lock_sha256": sha((HERE / "lock.json").read_bytes()),
        "python": platform.python_version(),
        "system": platform.system(),
        "machine": platform.machine(),
        "pypdfium2": str(pdf.PYPDFIUM_INFO),
        "pdfium": str(pdf.PDFIUM_INFO),
        "numpy": version("numpy"),
        "opencv": cv2.__version__,
    }
    args.output.mkdir(parents=True)
    for name, rows in (("claims", claims), ("omissions", omissions)):
        with (args.output / f"{name}.jsonl").open("x", encoding="utf8") as handle:
            for row in rows:
                print(json.dumps(row, sort_keys=True, separators=(",", ":")), file=handle)
    (args.output / "summary.json").write_bytes(encode(result))
    (args.output / "runtime.json").write_bytes(encode(runtime))


if __name__ == "__main__":
    main()
