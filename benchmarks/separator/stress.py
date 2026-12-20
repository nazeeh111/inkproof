"""Post hoc attribution stress. Do not use as a new held-out test."""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from inkproof.contamination import border_envelope

from ..matched.disclosures import save
from ..matched.extra import PAIR, SOURCE
from ..matched.predict import aperture
from .evaluate import DATA, OUT, ROOT, bind, encode, require, rows

FAIL = "e1d9d1177db55f2e337e36f6f6863fb4"


def fields():
    gazette = bind()
    for r, c in zip(gazette, rows(DATA / "blind/inputs.jsonl"), strict=True):
        require(r["id"] == c["id"], "Crop mismatch")
        with Image.open(DATA / "blind" / c["image"]) as im:
            g = np.asarray(im.convert("L"))
        yield "gazette", r["id"], g, r["n"], r["mark"] or -1, r["edge"] == "forced", r["flags"]
    for r, v in zip(rows(PAIR / "fields.jsonl"), rows(PAIR / "edge.jsonl"), strict=True):
        require(r["id"] == v["id"], "Birr match error")
        with Image.open(SOURCE / "views" / (r["id"] + ".png")) as im:
            g = aperture(im)
        yield "birr", r["id"], g, 3, r["target"], v["stored"]["status"] == "forced", ""


def analyze():
    cv2.setNumThreads(1)
    records = []
    for name, key, g, n, y, expected, flags in fields():
        case = dict(source=name, id=key, target=y, flags=flags, primary_leading=expected, stress=[])
        for rim in (1, 2, 4):
            a = border_envelope(
                g,
                n,
                rim=rim,
                style="raised" if name == "birr" else "baseline",
                pale=name == "birr",
                detail=key == FAIL,
            )
            if rim == 1 and key == FAIL:
                save(ROOT / "examples/434/rule.json", (encode(a) + "\n").encode())
            # The first-run study used the 40 to 66 percent band even on
            # Gazette. The main placement test used the standard band there.
            b = (
                a
                if name == "birr"
                else border_envelope(g, 1, rim=rim, style="raised", pale=True, detail=False)
            )
            start = b.get("first", {})
            require((start.get("full", 0) > 2) == expected, "First-run replay changed")
            if "full" in a:
                fit = a["full"]["compatible"]
                unique = fit[0] if len(fit) == 1 else None
                any_owner = a["envelope"]["compatible"]
                without = a["removed"]["compatible"]
            else:
                unique = None
                any_owner = without = []
            case["stress"].append(
                dict(
                    rim=rim,
                    affected=a.get("affected_ink"),
                    raw=unique,
                    envelope=any_owner,
                    removed=without,
                    conservative=a["position"],
                    reason=a["reason"],
                    first=start,
                    short=start.get("envelope", 0) > 2,
                )
            )
        records.append(case)
    return records


def summary(data):
    groups = {}
    for name in ("gazette", "birr"):
        group = [r for r in data if r["source"] == name]
        results = {}
        for j in range(3):
            metrics = Counter()
            for r in group:
                a = r["stress"][j]
                for key in ("raw", "conservative"):
                    if a[key] is not None:
                        metrics[key + ("_right" if a[key] == r["target"] else "_wrong")] += 1
                for key, condition in [
                    ("first", r["primary_leading"]),
                    ("first_after", a["short"]),
                ]:
                    if condition:
                        metrics[key + ("_right" if r["target"] == 0 else "_wrong")] += 1
                metrics[a["reason"]] += 1
            results[a["rim"]] = dict(metrics)
        groups[name] = results
    return groups


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT)
    options = p.parse_args()
    data = analyze()
    result = summary(data)
    save(options.out / "stress.jsonl", "".join(encode(r) + "\n" for r in data).encode())
    save(options.out / "stress.json", (encode(result) + "\n").encode())
    print(result)
