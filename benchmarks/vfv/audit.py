"""Audit the fixed relay comparison without downloading or running upstream code."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path

from PIL import Image
from relay_input import relay


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check(folder: Path, capture: Path):
    original = relay(folder)
    data = json.loads(capture.read_text())
    require(data["id"] == original["id"] and data["sha256"] == original["sha256"], "Wrong scan")
    path = folder / "relay.png"
    require(hashlib.sha256(path.read_bytes()).hexdigest() == data["sha256"], "Changed image bytes")
    scores = {}
    for field, word in zip(original["words"], data["words"], strict=True):
        require(all(field[k] == word[k] for k in ("id", "box", "text")), "Wrong claim or box")
        metrics = word["metrics"]
        require(
            len(metrics) == 5 and all(math.isfinite(v) for v in metrics.values()), "Missing score"
        )
        require(
            word["anomaly"]
            == 1 - (metrics["jaccard_similarity"] + metrics["chamfer_similarity"]) / 2,
            "Viewer transform",
        )
        require(
            math.isclose(word["export_anomaly"], 1 - sum(metrics.values()) / 5, abs_tol=1e-12),
            "Export transform",
        )
        scores[word["id"]] = word
    require(len(scores) == 24, "Expected 24 measurements")
    a, b = scores["r3c2"], scores["r5c2"]
    require(a["text"] == b["text"] == "147", "Cited OCR text changed")
    require(a["metrics"] == b["metrics"] and a["fit"] == b["fit"], "Different fit")
    with Image.open(path) as image:
        crop_a = image.crop(a["box"]).convert("L").tobytes()
        crop_b = image.crop(b["box"]).convert("L").tobytes()
    different = [i for i, (x, y) in enumerate(zip(crop_a, crop_b, strict=True)) if x != y]
    require(len(different) == 46, "Unexpected pixel difference")
    require(
        all((crop_a[i] > 127) == (crop_b[i] > 127) for i in different),
        "Threshold retained a distinguishing pixel",
    )
    first = 1 + sum(w["anomaly"] > a["anomaly"] for w in data["words"])
    last = sum(w["anomaly"] >= a["anomaly"] for w in data["words"])
    return {
        "changed_pixels": len(different),
        "minimum_a3_changed_luminance": min(crop_a[i] for i in different),
        "changed_after_threshold": 0,
        "anomaly": a["anomaly"],
        "export_anomaly": a["export_anomaly"],
        "rank_range": [first, last],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("relay", type=Path)
    parser.add_argument("--capture", type=Path, default=Path(__file__).with_name("relay.jsonl"))
    args = parser.parse_args()
    print(json.dumps(check(args.relay, args.capture), indent=2))
