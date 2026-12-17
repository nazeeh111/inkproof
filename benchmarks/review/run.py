"""Build exact workload results and, optionally, the paired simulation."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

from control import frontier, operating_counts

HERE = Path(__file__).resolve().parent
HASHES = {
    "primary": "acb2fee0359c2717b3e500218b48ecd102515c6ef41e488ef8c4fd676a48ecbd",
    "receipts": "a625ccec088ee32cf3e30a512f7eee4c874c538053b50d3a0471bfaec1671e15",
}


def scenarios(root: Path):
    for n in (50, 250, 1000, 10000):
        for k in sorted({0, max(n // 100, 1), max(n // 20, 2)}):
            for b in sorted({0, n // 100, n // 20}):
                yield "synthetic", n, k, b, 0, 0
    for name, expected in HASHES.items():
        path = root / name / "fields.jsonl"
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"unexpected study rows in {path}")
        rows = [json.loads(line) for line in raw.splitlines()]
        rows = [r for r in rows if r["track"] == "ppocr"]
        if len({(r["page"], r["id"]) for r in rows}) != len(rows):
            raise ValueError("duplicate field")
        errors = {i for i, r in enumerate(rows) if r["claim"] != r["truth"]}
        flags = {i for i, r in enumerate(rows) if r["status"] == "flag"}
        disagree = {i for i, r in enumerate(rows) if not r["agreed"]}
        for suffix, targets in [
            ("none", set()),
            ("flags", flags),
            ("disagree", disagree),
            ("both", flags | disagree),
        ]:
            yield (
                name + "_" + suffix,
                len(rows) - len(targets),
                len(errors - targets),
                len(rows) // 100,
                len(targets),
                len(errors & targets),
            )


def build(root: Path, out: Path):
    tasks = []
    with (out / "control.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(
            (
                "scenario",
                "n",
                "k",
                "B",
                "targets",
                "target_hits",
                "first_cut",
                "planned_mean",
                "planned_risk",
                "total_mean",
                "one_look_mean",
                "one_look_risk",
            )
        )
        for name, n, k, b, targets, hits in scenarios(root):
            cuts, counts = frontier(n, b, k)
            work, bad, pop = operating_counts(n, k, b, cuts, counts)
            once, once_bad, _ = operating_counts(n, k, b, [cuts[0]] + [n - b] * k)
            if 20 * max(bad, once_bad) > pop:
                raise ArithmeticError(f"risk limit exceeded for {name}")
            writer.writerow(
                (
                    name,
                    n,
                    k,
                    b,
                    targets,
                    hits,
                    cuts[0],
                    f"{work / pop:.6f}",
                    f"{bad / pop:.10f}",
                    f"{targets + work / pop:.6f}",
                    f"{once / pop:.6f}",
                    f"{once_bad / pop:.10f}",
                )
            )
            repeats = 1 if k == 0 else (256 if n <= 2000 else 128)
            tasks.append(" ".join(map(str, (name, n, k, b + 1, repeats, *cuts))))
    return "\n".join(tasks) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=HERE.parent / "results")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--simulate", action="store_true", help="also compile and run simulate.cpp")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    tasks = build(args.results, args.out)
    if args.simulate:
        with tempfile.NamedTemporaryFile(dir=args.out, prefix="review-", delete=False) as handle:
            binary = Path(handle.name).resolve()
        try:
            subprocess.run(
                ["c++", "-std=c++17", "-O3", str(HERE / "simulate.cpp"), "-o", str(binary)],
                check=True,
            )
            result = subprocess.run(
                [str(binary)], input=tasks, capture_output=True, text=True, check=True
            )
            if len(result.stdout.splitlines()) != 1 + 7 * len(tasks.splitlines()):
                raise ValueError("incomplete simulation")
            (args.out / "simulation.csv").write_text(result.stdout, encoding="utf-8")
        finally:
            binary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
