"""Score a saved Vision primary.jsonl against released boxes using only the standard library."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from itertools import combinations
from pathlib import Path

BENCHMARKS = Path(__file__).resolve().parents[2]
ENGINES = ("vision", "ppocr", "tesseract")
RELEASE = {
    "corpus": (
        "corpus/pages.jsonl",
        "0fb04909e46d97b859d0e1048af1a73f1e08786160dea27a4bfd6974ceb8d056",
    ),
    "ppocr": (
        "results/captures/primary/ppocr.jsonl",
        "47e3c31ef6e8151933aca6b47e7849fa4202ebb3303c1e9cb54d2fc056c09a40",
    ),
    "tesseract": (
        "results/captures/primary/tesseract.jsonl",
        "854af3c6bd91e71896adab2d79f3efd949bbb6062b7fefddf7b07c00f97fbfab",
    ),
}
SETTINGS = {
    "revision": 3,
    "recognition": "accurate",
    "language": "en-US",
    "language_correction": False,
    "automatic_language_detection": False,
    "minimum_text_height": 0,
    "crop": "minimum 48 px height, bicubic upsample, 10 px white border",
    "decode": "top 1 per observation, join left to right without separators",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def load(path, expected=None):
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    require(expected is None or digest == expected, f"SHA-256 mismatch for {path.name}")
    pages = [json.loads(line) for line in raw.splitlines()]
    require(pages, f"No pages in {path.name}")
    return pages, digest


def check_images(pages, root):
    for page in pages:
        image = (root / page["image"]).resolve()
        require(image.is_relative_to(root.resolve()), "Image outside corpus")
        require(
            hashlib.sha256(image.read_bytes()).hexdigest() == page["sha256"], "Image hash mismatch"
        )


def check_native(word):
    """Confirm each exported literal and score follow from the original observations."""
    if word["status"] == "error":
        require(
            word.get("error")
            and word["text"] == ""
            and word["confidence"] is None
            and "observations" not in word,
            "Invalid request error",
        )
        return
    require("error" not in word, "Conflicting error and observation")
    parts = word["observations"]
    for part in parts:
        rect = part["rect"]
        require(len(rect) == 4 and all(math.isfinite(x) for x in rect), "Bad observation rectangle")
        score = part["confidence"]
        require(
            (score is None and not part["text"])
            or (type(score) in (int, float) and 0 <= score <= 1),
            "Bad candidate confidence",
        )
    text = "".join(part["text"] for part in sorted(parts, key=lambda part: part["rect"][0]))
    require(word["text"] == text, "Vision literal differs from the observations")
    require(word["status"] == ("read" if text else "empty"), "Inconsistent Vision status")
    confidence = parts[0]["confidence"] if len(parts) == 1 else None
    require(word["confidence"] == confidence, "Field confidence differs from native score")


def check_capture(pages, capture, engine):
    """Check the entire ordered binding before pairing any string with a reference."""
    page_ids = [page["id"] for page in pages]
    require(page_ids and len(page_ids) == len(set(page_ids)), "Missing or duplicate page IDs")
    require(page_ids == [p["id"] for p in capture], f"Wrong page IDs or order for {engine}")
    for page, result in zip(pages, capture, strict=True):
        require(result["engine"] == engine, f"Wrong engine for {engine}")
        require(result["sha256"] == page["sha256"], f"Image hash mismatch for {engine}")
        ids = [word["id"] for word in page["words"]]
        require(ids and len(ids) == len(set(ids)), "Missing or duplicate field IDs")
        require(ids == [w["id"] for w in result["words"]], f"Wrong fields or order for {engine}")
        if engine == "vision":
            options = result["options"]
            require(
                options.get("cpu_stages") and SETTINGS.items() <= options.items(),
                "Wrong Vision options",
            )
            require(
                options == capture[0]["options"] and result["version"] == capture[0]["version"],
                "Vision configuration changed",
            )
        for word in result["words"]:
            require(isinstance(word["text"], str), "Missing literal")
            if engine == "vision":
                check_native(word)


def summarize(rows):
    """The denominator includes every box. Whitespace-only reads are counted as empty."""
    readers = {key: {"exact": 0, "empty": 0, "errors": 0, "alone_exact": 0} for key in ENGINES}
    pairs = {
        f"{a}_vs_{b}": {"wins": 0, "losses": 0, "both_exact": 0, "both_missed": 0}
        for a, b in combinations(ENGINES, 2)
    }
    for truth, readings in rows:
        require(isinstance(truth, str), "Reference is not a literal")
        correct = {}
        for engine in ENGINES:
            word = readings[engine]
            error = word.get("status") == "error"
            empty = not error and not word["text"].strip()
            correct[engine] = not error and not empty and word["text"] == truth
            readers[engine]["errors"] += error
            readers[engine]["empty"] += empty
            readers[engine]["exact"] += correct[engine]
        if sum(correct.values()) == 1:
            winner = next(key for key in ENGINES if correct[key])
            readers[winner]["alone_exact"] += 1
        for a, b in combinations(ENGINES, 2):
            if correct[a] == correct[b]:
                key = "both_exact" if correct[a] else "both_missed"
            else:
                key = "wins" if correct[a] else "losses"
            pairs[f"{a}_vs_{b}"][key] += 1
    for stats in readers.values():
        stats["accuracy"] = stats["exact"] / len(rows)
    return {"fields": len(rows), "readers": readers, "paired": pairs}


def compare(pages, captures):
    for engine in ENGINES:
        check_capture(pages, captures[engine], engine)
    pooled = []
    per_page = {}
    for i, page in enumerate(pages):
        rows = [
            (word["text"], {name: captures[name][i]["words"][j] for name in ENGINES})
            for j, word in enumerate(page["words"])
        ]
        per_page[page["id"]] = summarize(rows)
        pooled.extend(rows)
    return {"pooled": summarize(pooled), "pages": per_page}


def check_dev(benchmarks, dev, primary):
    pages = []
    for name in ("extractors/relay/pages.jsonl", "corpus/dev.jsonl"):
        path = benchmarks / name
        source, _ = load(path)
        check_images(source, path.parent)
        pages.extend(source)
    check_capture(pages, dev, "vision")
    require(
        [(p["id"], len(p["words"])) for p in dev] == [("relay", 24), ("nics-01", 125)],
        "Wrong development pages",
    )
    require(
        all(dev[0][key] == primary[0][key] for key in ("options", "version")),
        "Different development and primary configurations",
    )
    require(all(w["status"] != "error" for p in dev for w in p["words"]), "Development error")
    count = sum(bool(w["text"].strip()) for w in dev[1]["words"])
    require(count >= 94, "NICS coverage gate failed")
    return {"relay_fields": 24, "nics_fields": 125, "nics_nonempty": count, "errors": 0}


def evaluate(primary, *, dev=None, benchmarks=BENCHMARKS, expected_sha256=None):
    # Bind the raw candidate bytes before opening the released references.
    vision, digest = load(primary, expected_sha256)
    captures = {"vision": vision}
    hashes = {"vision": digest}
    gate = None
    if dev is not None:
        development, hashes["dev"] = load(dev)
        gate = check_dev(benchmarks, development, vision)
    for key, (name, expected) in RELEASE.items():
        captures[key], hashes[key] = load(benchmarks / name, expected)
    pages = captures.pop("corpus")
    check_images(pages, benchmarks / "corpus")
    result = compare(pages, captures)
    return {
        "metric": "literal whole-field accuracy",
        "sha256": hashes,
        "development": gate,
        "vision_version": vision[0]["version"],
        **result,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("primary", type=Path)
    parser.add_argument("--dev", type=Path, help="Recheck development coverage and configuration")
    parser.add_argument("--expected-sha256", help="Verify the runner's raw primary.jsonl digest")
    parser.add_argument("--benchmarks", type=Path, default=BENCHMARKS)
    print(json.dumps(evaluate(**vars(parser.parse_args())), indent=2, allow_nan=False))
