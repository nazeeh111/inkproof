"""Replay two frozen first-run disclosures and four diagnostic constructions.

This measures observation counts given the original decisions. It does not
rescore OCR, use reference labels, or open a new evaluation panel.
"""

from __future__ import annotations

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from benchmarks.matched.edge import collapse, summarize
from benchmarks.matched.predict import aperture
from benchmarks.separator.ctc import load_crop
from inkproof.compact import optimize_first
from inkproof.leading import first_run

from .verify import verify

ROOT = Path(__file__).resolve().parents[2]
PINS = {
    "results/separator/edge.jsonl": "7b6e05aee1a9aa5244a058d4c882a24e85e4753a63f7843b35153f1add1219a0",
    "results/matched/edge.jsonl": "894928b46af79b8c760eb05cca8fe52b824ca5093852407e2e8540e6285cc575",
    "birr-pairs/VIEWS.sha256": "dce205c87785f2606136917f3299ddcb26cece4e2fae6c21921c43eb1b0016dc",
}


def checked(path, pin):
    data = path.read_bytes()
    if sha256(data).hexdigest() != pin:
        raise ValueError(f"Changed input {path.name}")
    return data


def lines(name):
    return checked(ROOT / name, PINS[name]).decode().splitlines()


def fields():
    hashes = {p: h for h, p in (s.split("  ") for s in lines("birr-pairs/VIEWS.sha256"))}
    for item in map(json.loads, lines("results/matched/edge.jsonl")):
        key = item["id"]
        name = f"views/{key}.png"
        path = ROOT / "birr-pairs" / name
        checked(path, hashes[name])
        with Image.open(path) as im:
            a = aperture(im)
        yield "stored", key, a, item["stored"], 2
        yield "collapsed", key, collapse(a), item["collapsed"], 1
    for item in map(json.loads, lines("results/separator/edge.jsonl")):
        key = item.pop("id")
        data = checked(ROOT / f"gazette/blind/images/{key}.png", item.pop("sha256"))
        yield "gazette", key, np.asarray(load_crop(data).convert("L")), item, 2


def replay():
    tables = {}
    for group, key, gray, record, k in fields():
        kw = dict(body=record["body"], levels=record["levels"], budget=k)
        prior = first_run(gray, **kw)
        assert summarize(prior) == record
        out = optimize_first(gray, **kw)
        receipt = out["receipt"]
        assert all(
            receipt[name] == prior[name]
            for name in prior
            if name not in {"observations", "samples"}
        )
        chk = verify(receipt, gray.tobytes())
        counts = tables.setdefault(group, Counter())
        counts["fields"] += 1
        if chk["forced"]:
            counts["forced"] += 1
            counts["old_checked"] += int(chk["minimum_checked"])
            counts["new_checked"] += int(chk["arithmetic_minimum_checked"])
            counts["original"] += out["initial_observations"]
            counts["optimized"] += out["observations"]
            assert chk["arithmetic_bound"] == out["arithmetic_bound"]
            if receipt != prior:
                print(group, key, prior["observations"], out["lower_bound"], out["observations"])
    for group, counts in tables.items():
        print(group, dict(counts))
    return tables


def construction(h, d, m):
    """A family with incompatible paper rows before and after many empty columns."""
    w = m + d + 2
    assert h >= 2 * d and m >= d
    crop = np.full((h, w), 255, dtype=np.uint8)
    crop[d:, 0] = 127
    crop[:d, m + 1] = 0
    crop[2 * d :, m + 1] = 127
    return crop


def compare():
    for h, d, m in ((2, 1, 1), (4, 2, 2), (9, 3, 12), (128, 1, 253)):
        crop = construction(h, d, m)
        result = optimize_first(crop, body=[0, h], budget=d - 1)
        r = result["receipt"]
        assert r["status"] == "forced" and r["distance"] == d
        assert r["lower_bound"] == d * (crop.shape[1] + 1)
        assert result["initial_observations"] == 3 * d + h * (m + d)
        assert result["minimum_proved"] and not r["minimum_proved"]
        assert result["observations"] == d * (m + 3 + h)
        assert verify(r, crop.tobytes())["arithmetic_minimum_checked"]
        print(
            h,
            crop.shape[1],
            d,
            r["lower_bound"],
            result["initial_observations"],
            result["observations"],
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    compare()
    replay()
