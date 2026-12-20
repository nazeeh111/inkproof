"""Recover opaque raised-point decisions without consulting any answer key.

Install beside the frozen Jev adapter. Existing primary ledgers keep their
original code digest. The optional matched projection has a separate source
commitment (VIEWS.sha256) fixed by the original blinded study.
"""

from __future__ import annotations

import argparse
import platform
from hashlib import sha256
from pathlib import Path

import assets
import engine
import ledger
import PIL
import project
import score


def registered(benchmarks, folder):
    panel = "matched" if folder else "pilot"
    fields = project.project(benchmarks, panel, folder)
    digest = sha256()
    for _, row in fields:
        ledger.unpack(row)
        if row["size"] != [56, 32] or row["texts"] != project.options(row["texts"][0][1:]):
            raise ValueError("Expected only the two permitted point positions")
        digest.update(ledger.encode(row) + b"\n")
    if panel == "matched":
        # project.matched has verified the precommitted manifest, its named
        # PNGs, the opaque order and the digit-only file, before this step.
        assets.verify(folder / "VIEWS.sha256", project.VIEWS)
        ledger.PINS.setdefault("matched", digest.hexdigest())
    if ledger.PINS[panel] != digest.hexdigest():
        raise ValueError("Changed projection")
    return panel, fields


def decision(key, row, scores):
    a, b = scores
    return {
        "id": key,
        "prob_1": [a, b],
        "decision": 0 if a > b else 2 if b > a else None,
        "query_sha256": sha256(ledger.encode(row)).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--benchmarks", type=Path, default=Path("benchmarks"))
    parser.add_argument("--matched-dir", type=Path, help="Released blinded views only")
    mode = parser.add_subparsers(dest="action", required=True)
    make = mode.add_parser("project")
    make.add_argument("queries", type=Path)
    evaluate = mode.add_parser("score")
    evaluate.add_argument("queries", type=Path)
    evaluate.add_argument("assets", type=Path)
    evaluate.add_argument("out", type=Path)
    evaluate.add_argument("--start", type=int, default=0)
    evaluate.add_argument("--count", type=int, default=240)
    evaluate.add_argument("--seconds", type=int, default=6900)
    evaluate.add_argument("--font", type=Path, default=Path("src/inkproof/assets/Tinos.ttf"))
    export = mode.add_parser("recover")
    export.add_argument("queries", type=Path)
    export.add_argument("out", type=Path)
    export.add_argument("notices", type=Path, nargs="+")
    args = parser.parse_args()
    panel, fields = registered(args.benchmarks, args.matched_dir)
    if args.action == "project":
        project.write(fields, args.queries)
        return
    queries = ledger.load(args.queries, panel)
    if args.action == "score":
        if (
            platform.system() != "Linux"
            or platform.machine() != "x86_64"
            or PIL.__version__ != "13.0.0"
        ):
            raise RuntimeError("Expected Linux x86_64 and Pillow 13.0.0")
        if not 1 <= args.count <= 240:
            raise ValueError("Use 1 to 240 fields")
        del fields
        score.run(
            panel,
            queries,
            args.assets,
            engine.font_for(args.font),
            args.out,
            args.start,
            args.count,
            args.seconds,
        )
        return
    results = ledger.recover(args.notices, queries, panel)
    if set(results) != set(range(len(fields))):
        missing = next(i for i in range(len(fields)) if i not in results)
        raise ValueError(f"Incomplete panel, first missing index {missing}")
    with args.out.open("xb") as stream:
        for i, (key, row) in enumerate(fields):
            stream.write(ledger.encode(decision(key, row, results[i])) + b"\n")


if __name__ == "__main__":
    main()
