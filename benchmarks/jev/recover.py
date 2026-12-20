"""Verify notice payloads against local inputs and expose any missing ranges."""

from __future__ import annotations

import argparse
from pathlib import Path

import ledger


def ranges(missing):
    gaps = []
    for i in missing:
        if gaps and gaps[-1][1] == i:
            gaps[-1][1] += 1
        else:
            gaps.append([i, i + 1])
    return gaps


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=tuple(ledger.PINS))
    p.add_argument("queries", type=Path)
    p.add_argument("notices", nargs="+", type=Path)
    p.add_argument("--out", type=Path)
    p.add_argument("--partial", action="store_true", help="Inspect progress only")
    args = p.parse_args()
    queries = ledger.load(args.queries, args.panel)
    results = ledger.recover(args.notices, queries, args.panel)
    gaps = ranges(i for i in range(len(queries)) if i not in results)
    print(f"Verified {len(results)}/{len(queries)} fields. Missing zero-based [start, stop) {gaps}")
    if gaps and not args.partial:
        raise ValueError("Incomplete panel")
    if args.out is not None:
        if gaps:
            raise ValueError("Only complete panels may be exported")
        with args.out.open("xb") as stream:
            for i, query in enumerate(queries):
                row = {"index": i, "texts": query["texts"], "prob_1": results[i]}
                stream.write(ledger.encode(row) + b"\n")


if __name__ == "__main__":
    main()
