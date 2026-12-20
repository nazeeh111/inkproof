"""Report position-rule development on already opened benchmark panels."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from inkproof.exposure import choose
from inkproof.positions import position_set
from inkproof.punctuation import decide, votes

ROOT = Path(__file__).resolve().parents[1]


def targets():
    for name in ("engineering", "atmosphere", "corpus", "pressure", "receipts"):
        p = ROOT / name
        for item in map(json.loads, (p / "pages.jsonl").read_bytes().splitlines()):
            g = np.asarray(Image.open(p / item["image"]).convert("L"))
            for w in item["words"]:
                s = w["text"]
                if not re.fullmatch(r"[0-9]+(?:[.,·][0-9]+)?", s):
                    continue
                mark = next((c for c in s if not c.isdigit()), "")
                n = len(s) - len(mark)
                if n < 2 or n > 6:
                    continue
                x, y, r, b = w["box"]
                loc = s.find(mark) if mark else -1
                yield (
                    dict(
                        family=item["family"],
                        page=item["id"],
                        id=w["id"],
                        text=s,
                        mark=mark,
                        location=loc,
                        n=n,
                        box=w["box"],
                    ),
                    g[y:b, x:r],
                )


def study(out, *, legacy=False):
    cv2.setNumThreads(1)
    with out.open("x") as stream:
        for i, (w, a) in enumerate(targets()):
            predictions = None
            if a.size and a.size <= 32768 and a.shape[1] <= 384 and a.shape[0] <= 160:
                n = w["n"]
                ballots = votes(a, n, legacy=legacy)
                predictions = decide(ballots)
                old = position_set(a, n, budget=2, detail=False)
                closed = choose(old, [-1, *range(1, n)])
                predictions.update(positions=closed["position"], minimum=closed["nearest"])
            record = dict(**w, predictions=predictions)
            print(
                json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
                file=stream,
            )
            if i % 100 == 0:
                stream.flush()
                print(i, w["family"], flush=True)


def compare(data):
    for label in ["*", *sorted({r["family"] for r in data})]:
        fields = [r for r in data if label in ("*", r["family"])]
        print(label, len(fields), Counter(r["mark"] for r in fields))
        methods = next(r["predictions"] for r in fields if r["predictions"] is not None)
        for m in methods:
            c = Counter()
            for r in fields:
                answer = (r["predictions"] or {}).get(m)
                c[
                    "abstain" if answer is None else "right" if answer == r["location"] else "wrong"
                ] += 1
            print(m, c["right"], c["wrong"], c["abstain"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    p.add_argument("--read", action="store_true")
    p.add_argument("--legacy", action="store_true")
    args = p.parse_args()
    if not args.read:
        study(args.path, legacy=args.legacy)
    compare(list(map(json.loads, args.path.read_bytes().splitlines())))
