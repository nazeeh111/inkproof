"""Project and verify five historical NICS development crops only.

Run prepare, the separate ctc.py CLI, then check. The check compares greedy
output to the published development captures. On the two-digit crop, it also
sums the old literal scorer over every permitted spelling on the original
extractor's frames, independently of the new forward algorithm.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from hashlib import sha256
from itertools import product
from pathlib import Path

import numpy as np
from PIL import Image

# First field at each supported digit count on the existing public dev page.
CASES = {
    "nics-01-r03c04": 2,
    "nics-01-r01c04": 3,
    "nics-01-r01c01": 4,
    "nics-01-r01c02": 5,
    "nics-01-r14c01": 6,
}
DEV_SHA = "0a7c3c9fc7e44d32ab49105d38e791969cf0025d05f78f3abbe6953bd1bfdbd9"
CAPTURE_SHA = "a486703fbf4548a5b0a8392ac61275dd616e58d6a8eca0ddae5dd46f4ff6aca2"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def pinned_first(path, expected):
    if digest(path) != expected:
        raise RuntimeError(f"Unexpected input {path}")
    with path.open(encoding="utf-8") as stream:
        row = json.loads(next(stream))
    if row["id"] != "nics-01":
        raise ValueError("Expected the public NICS development page")
    return row


def prepare(bench, work):
    corpus = bench / "corpus"
    page = pinned_first(corpus / "dev.jsonl", DEV_SHA)
    source = corpus / page["image"]
    if page["split"] != "dev" or digest(source) != page["sha256"]:
        raise ValueError("Wrong development page")
    boxes = {w["id"]: w["box"] for w in page["words"]}
    work.mkdir()
    with Image.open(source) as im, (work / "catalog.jsonl").open("x", encoding="utf-8") as stream:
        rgba = im.convert("RGBA")
        rgb = Image.new("RGB", im.size, "white")
        rgb.paste(rgba, mask=rgba.getchannel("A"))
        for key, n in CASES.items():
            name = f"{n}.png"
            rgb.crop(boxes[key]).save(work / name)
            stream.write(json.dumps({"id": key, "image": name, "n_digits": n}) + "\n")


class Tap:
    def __init__(self, net):
        self.net = net

    def run(self, *args, **kwargs):
        outputs = self.net.run(*args, **kwargs)
        self.frames = outputs[0][0]
        return outputs


def check(bench, work, models):
    reference = pinned_first(bench / "results/captures/development/ppocr.jsonl", CAPTURE_SHA)
    native = {w["id"]: w for w in reference["words"]}
    output = work / "output.jsonl"
    rows = [json.loads(line) for line in output.read_bytes().splitlines()]
    for (key, n), row in zip(CASES.items(), rows, strict=True):
        if row["id"] != key or row["n_digits"] != n or len(row["log_mass"]) != n:
            raise ValueError(f"Incorrect output schema for {key}")
        if row["image_sha256"] != digest(work / f"{n}.png"):
            raise ValueError(f"Incorrect image digest for {key}")
        if {"id": key, **row["greedy"]} != native[key]:
            raise ValueError(f"Greedy decode differs from historical capture for {key}")
        if not all(math.isfinite(x) for x in row["log_mass"]):
            raise ValueError(f"Missing slot score on the development crop {key}")
        probs = np.exp(np.array(row["log_mass"]) - max(row["log_mass"]))
        probs /= probs.sum()
        np.testing.assert_allclose(probs.max(), row["top_mass"], rtol=1e-13)
        np.testing.assert_allclose(-sum(probs * np.log(probs)), row["entropy"], atol=1e-14)
        if row["slot"] != int(np.argmax(probs)):
            raise ValueError(f"Wrong winner on development crop {key}")

    sys.path[:0] = [str(bench / "extractors"), str(bench / "ctc")]
    import fetch_models
    import likelihood
    import recognize

    fetch_models.verify(models, "ppocr")
    reader = recognize.PPRecognizer(models)
    reader.cv2.setNumThreads(1)
    reader.net = Tap(reader.net)
    try:
        with Image.open(work / "2.png") as crop:
            if reader.read(crop) != rows[0]["greedy"]:
                raise ValueError("Greedy decode differs from current canonical extractor")
        frames = reader.net.frames
        likelihood.check_frames(frames, len(reader.alphabet))
        if len(frames) != rows[0]["frames"]:
            raise ValueError("Wrong frame count")
        masses = []
        for marks in (("",), (",", ".", "·")):
            scores = []
            for a, b, mark in product("0123456789", "0123456789", marks):
                labels = [reader.alphabet.index(c) for c in a + mark + b]
                scores.append(likelihood.log_ctc(frames, labels))
            masses.append(float(np.logaddexp.reduce(scores)))
    finally:
        reader.close()
    actual = rows[0]["log_mass"]
    np.testing.assert_allclose(actual, masses, atol=1e-11, rtol=0)
    receipt = {
        "development_manifest_sha256": DEV_SHA,
        "development_capture_sha256": CAPTURE_SHA,
        "adapter_sha256": digest(Path(__file__).with_name("ctc.py")),
        "catalog_sha256": digest(work / "catalog.jsonl"),
        "output_sha256": digest(output),
        "model_sha256": rows[0]["settings"]["model_sha256"],
        "greedy_matches_including_glyph_scores": len(rows),
        "n_digits": list(CASES.values()),
        "two_digit_spellings_scored": 400,
        "two_digit_frames": len(frames),
        "max_abs_log_mass_error": float(np.max(np.abs(np.array(actual) - masses))),
    }
    with (work / "smoke.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["prepare", "check"])
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--models", type=Path)
    args = parser.parse_args()
    benchmarks = args.repo.resolve() / "benchmarks"
    if args.action == "prepare":
        prepare(benchmarks, args.work)
    elif not args.models:
        parser.error("--models is required for check")
    else:
        check(benchmarks, args.work, args.models)
