"""Read the public sealed records and print the registered verdicts. Python 3.10+."""

import hashlib
import json
import re
import sys
from pathlib import Path


def records(file, sha256):
    raw = (root / file).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise ValueError(file)
    return list(map(json.loads, raw.splitlines()))


root = Path(sys.argv[1]) / "benchmarks"
labels = records(
    "gazette-confirm/sealed/labels.jsonl",
    "d57f9c206ef55388a524f39fb2d3f44217ff6f6e3eb6937a9109038b5105b1a9",
)
geom = records(
    "results/attribution/geometry.jsonl",
    "47027d53b772c5d3f98259917543e526c874b9dc689802a8bb6f991569ae28cd",
)
ctc = records(
    "results/attribution/ctc.jsonl",
    "8ffc042f4161e32a60f9ef18fee9afa85f312e50347eb747130fcb117a285392",
)
if not __debug__:
    raise RuntimeError("Disable optimizations to verify bindings")
assert len({r["id"] for r in labels}) == len(labels) == 600
for r, g, c in zip(labels, geom, ctc, strict=True):
    assert r["id"] == g["id"] == c["id"]
    assert r["png_sha256"] == g["image_sha256"] == c["image_sha256"]
    assert r["pi_num"] == 600 and r["pi_den"] == 2273
    assert r["n_digits"] == g["n_digits"] == c["n_digits"]
    pred = g["pred"]
    pred["ctc"] = -1 if c["slot"] == 0 else c["slot"]
    m = re.fullmatch(r"([0-9]+)(?:[.·,]([0-9]+))?", c["greedy"]["text"].strip())
    valid = m and len(m[1]) + len(m[2] or "") == r["n_digits"]
    pred["greedy"] = len(m[1]) if valid and m[2] else -1 if valid else None
    assert pred["ownership"] is None or pred["raw"] == pred["ownership"]
    # Geometry uses -1 for absence. Its zero is a leading point, never correct here.
    r["outcome"] = {
        k: 0 if p is None else 1 if p == (r["mark"] or -1) else -1 for k, p in pred.items()
    }

print("Inverse weights are constant at 2273/600. Raw and weighted rates coincide.")
for label, group in [
    ("all", labels),
    ("screened sensitivity", [r for r in labels if r["screened"]]),
]:
    n = len(group)
    marked = sum(r["mark"] > 0 for r in group)
    table = {}
    print(label, "total", n, "marked", marked, "unmarked", n - marked)
    for name in group[0]["outcome"]:
        z = [r["outcome"][name] for r in group]
        m = sum(r["mark"] > 0 and ok == 1 for ok, r in zip(z, group, strict=True))
        table[name] = z.count(1), z.count(-1), z.count(0), m
        print(name, table[name], "(correct, wrong, unresolved, marked correct)")
    a, e, *_ = table["raw"]
    b, f, _, bm = table["ownership"]
    c, u, _, cm = table["thin"]
    print(
        "primary",
        "unevaluable"
        if n < 300 or e < 10
        else (
            10 * b >= 7 * a
            and 5 * f <= e
            and b >= 99 * f
            and 20 * (b + f) >= 3 * n
            and min(bm, b - bm) >= 10
        ),
    )
    print(
        "challenger",
        20 * (c - table["margin"][0]) >= n
        and 10 * c >= 9 * n
        and c >= 49 * u
        and 5 * cm >= 4 * marked
        and 5 * (c - cm) >= 4 * (n - marked),
    )
