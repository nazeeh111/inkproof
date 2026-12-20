"""All-positions tests on ordinary OCR agreements, including actual integers."""

from __future__ import annotations

import json
import re
from collections import Counter

import cv2
import numpy as np
from PIL import Image

from inkproof.contamination import border_envelope

from ..matched.disclosures import save
from ..matched.extra import PAIR, SOURCE
from ..matched.predict import aperture, baselines
from .evaluate import DATA, OUT, ROOT, bind, digest, encode, require, rows

VISION_SHA = "67e8b9f8e15bae5ee6dfff05949d6518791550423bd5d3213a92ea04899bbf91"


def observations():
    require(digest(OUT / "vision.jsonl") == VISION_SHA, "Wrong Vision ledger")
    for r, q, v in zip(
        bind(), rows(OUT / "coordinates.jsonl"), rows(OUT / "vision.jsonl"), strict=True
    ):
        require(
            q["id"] == v["id"] == r["id"]
            and q["sha256"] == v["sha256"]
            and v["engine"] == "vision"
            and v["options"]["revision"] == 3
            and len(v["words"]) == 1
            and v["words"][0]["id"] == "crop"
            and v["words"][0]["status"] in ("read", "empty"),
            "Vision record is unbound",
        )
        readers = {
            k: dict(text=text, confidence=r["confidence"][k]) for k, text in r["words"].items()
        }
        readers["vision"] = {k: v["words"][0][k] for k in ("text", "confidence")}
        yield ("gazette", r["id"], r["label"], readers, DATA / "blind" / q["image"])
    for r in rows(PAIR / "fields.jsonl"):
        yield ("birr", r["id"], r["text"], r["ocr"], SOURCE / "views" / (r["id"] + ".png"))


def predict(image, text, source):
    """Consumes a submitted string, style family, and one crop."""
    n = len(text)
    opt = dict(budget=2, rim=1, detail=False, style="raised" if source == "birr" else "baseline")
    result = border_envelope(image, n, pale=source == "birr", **opt)
    other = border_envelope(image, n, pale=True, **opt) if source != "birr" else result
    positions = result.get("full", {}).get("compatible", [])
    raw = positions[0] if len(positions) == 1 else None
    first = other.get("first", {})
    return dict(
        full=raw,
        owner=result["position"],
        first=0 if first.get("full", 0) > 2 else None,
        first_owner=0 if first.get("envelope", 0) > 2 else None,
        left=0 if baselines(image)["left"] == 0 else None,
    )


def collect():
    data = []
    for source, key, label, readers, path in observations():
        text = readers["ppocr"]["text"]
        if not (re.fullmatch(r"[0-9]{2,6}", text) and readers["vision"]["text"] == text):
            continue
        high = all((readers[k]["confidence"] or 0) >= 0.9 for k in ("ppocr", "vision"))
        with Image.open(path) as im:
            a = aperture(im) if source == "birr" else np.asarray(im.convert("L"))
        pred = predict(a, text, source)
        truth = next((i for i, c in enumerate(label) if c in ".·,"), -1)
        data.append(
            dict(
                source=source,
                id=key,
                pp=readers["ppocr"]["confidence"],
                vision=readers["vision"]["confidence"],
                tesseract=readers["tesseract"]["text"],
                third_score=readers["tesseract"]["confidence"],
                high=high,
                text=text,
                digits_right=re.sub("[.,·]", "", label) == text,
                target=truth,
                label=label,
                pred=pred,
            )
        )
    return data


def analyze(data):
    result = {}
    for high in (False, True):
        sub = [r for r in data if r["high"] or not high]
        words = []
        for marked in (True, False):
            words.append(
                {r["text"] for r in sub if r["digits_right"] and (r["target"] >= 0) == marked}
            )
        record = {"shared_strings": sorted(words[0] & words[1])}
        for source in ("birr", "gazette"):
            group = [r for r in sub if r["source"] == source]
            methods = {}
            for name in group[0]["pred"]:
                p = Counter()
                for r in group:
                    decision = r["pred"][name]
                    if decision is None:
                        p["abstain"] += 1
                    elif decision < 0:
                        p["unmarked"] += 1
                        p["bad_unmarked"] += int(r["target"] != -1 or not r["digits_right"])
                    else:
                        p["flag"] += 1
                        p["false_on_exact"] += int(r["label"] == r["text"])
                        p["position_right"] += int(decision == r["target"])
                        p["reading_right"] += int(decision == r["target"] and r["digits_right"])
                methods[name] = dict(p)
            record[source] = dict(
                n=len(group),
                true_mark=sum(r["target"] >= 0 for r in group),
                correct=sum(r["text"] == r["label"] for r in group),
                triple=sum(r["tesseract"] == r["text"] for r in group),
                triple_high=sum(
                    r["high"] and r["tesseract"] == r["text"] and (r["third_score"] or 0) >= 0.9
                    for r in group
                ),
                digits_wrong=sum(not r["digits_right"] for r in group),
                metrics=methods,
            )
        result["high" if high else "all"] = record
    return result


if __name__ == "__main__":
    cv2.setNumThreads(1)
    items = collect()
    metrics = analyze(items)
    base = ROOT / "benchmarks/results/separator"
    save(base / "agreements.jsonl", "".join(encode(r) + "\n" for r in items).encode())
    save(base / "agreements.json", (json.dumps(metrics, indent=2, sort_keys=True) + "\n").encode())
    print(metrics["high"])
