"""Word-level VFV on caller-supplied coordinates and claims, with no references."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from time import perf_counter, process_time

# Restrict common BLAS and image backends in this standalone comparison.
if __name__ == "__main__":
    for variable in (
        "OMP_NUM_THREADS",
        "OPENBLAS_NUM_THREADS",
        "VECLIB_MAXIMUM_THREADS",
        "MKL_NUM_THREADS",
    ):
        os.environ[variable] = "1"

import cv2
import numpy as np
import scipy
from fast import accelerate
from PIL import Image, features
from PIL import __version__ as PIL_VERSION
from reference import FACES, REV, publisher, score

DEFAULT_FONTS = Path(__file__).resolve().parents[2] / "src" / "inkproof" / "assets"


def validate(record):
    if not isinstance(record, dict) or set(record) != {
        "id",
        "image",
        "sha256",
        "words",
    }:
        raise ValueError("Require only image, id, sha256, words. Do not supply reference values.")
    if (
        not isinstance(record["id"], str)
        or not isinstance(record["image"], str)
        or not isinstance(record["words"], list)
    ):
        raise ValueError("Unexpected field type")
    seen = set()
    for word in record["words"]:
        if set(word) != {"id", "text", "box"}:
            raise ValueError("Require exactly id, text and box per claim")
        if not isinstance(word["text"], str) or len(word["text"]) > 128:
            raise ValueError("Require one string of at most 128 characters")
        if not isinstance(word["id"], str) or word["id"] in seen:
            raise ValueError("Field ids must be unique strings")
        seen.add(word["id"])


def read(record, directory):
    validate(record)
    path = (directory / record["image"]).resolve()
    if not path.is_relative_to(directory.resolve()):
        raise ValueError("Image path escapes the supplied image root")
    if hashlib.sha256(path.read_bytes()).hexdigest() != record["sha256"]:
        raise ValueError("Image bytes differ from their expected hash")
    with Image.open(path, formats=["PNG"]) as source:
        if source.width * source.height > 35_000_000:
            raise ValueError("Overlarge input")
        image = source.convert("L")
    for word in record["words"]:
        box = word["box"]
        if not isinstance(box, list) or len(box) != 4 or not all(type(v) is int for v in box):
            raise ValueError("Expected integer pixel coordinates")
        x, y, r, b = box
        if not (
            0 <= x < r <= image.width
            and 0 <= y < b <= image.height
            and (r - x) * (b - y) <= 1_000_000
        ):
            raise ValueError(f"Invalid source coordinates for {word['id']}")
    return image


def compare_page(record, directory, processor, *, denoise=True, reference=None):
    image = read(record, directory)
    t0 = perf_counter()
    c0 = process_time()
    words = []
    for i, claim in enumerate(record["words"]):
        region = np.array(image.crop(claim["box"]).convert("RGB"))
        try:
            result = score(processor, region, claim["text"], denoise)
        except (
            ValueError,
            TypeError,
            ZeroDivisionError,
            RuntimeError,
            cv2.error,
        ) as exc:
            if reference is not None:
                raise
            result = {
                "anomaly": None,
                "export_anomaly": None,
                "error": type(exc).__name__,
            }
        if reference is not None:
            direct = score(reference, region, claim["text"], denoise)
            if direct != result:
                raise ValueError(f"Reference mismatch for {record['id']}/{claim['id']}")
        words.append({**claim, **result})
        if (i + 1) % 25 == 0:
            print(
                f"{record['id']}: {i + 1}/{len(record['words'])}",
                file=sys.stderr,
                flush=True,
            )
    return {
        "id": record["id"],
        "sha256": record["sha256"],
        "words": words,
        "seconds": perf_counter() - t0,
        "cpu_seconds": process_time() - c0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "upstream", type=Path, help="Pinned source directory produced by download.py"
    )
    parser.add_argument("manifest", type=Path, help="Claims JSONL")
    parser.add_argument("--fonts", type=Path, default=DEFAULT_FONTS)
    parser.add_argument(
        "--images", type=Path, help="Optional base directory for manifest image paths"
    )
    parser.add_argument("--mode", choices=("reference", "pruned", "check"), default="pruned")
    parser.add_argument(
        "--no-denoise",
        action="store_true",
        help="Disable default source speck removal for sensitivity analysis",
    )
    args = parser.parse_args()
    cv2.setNumThreads(1)
    tic = perf_counter()
    vfv = publisher(args.upstream, args.fonts)
    processor = vfv.WordPairProcessor if args.mode == "reference" else accelerate(vfv)
    hasher = hashlib.sha256()
    for name in FACES:
        hasher.update((args.fonts / (name + ".ttf")).read_bytes())
    meta = {
        "engine": "VFV",
        "upstream": REV,
        "mode": args.mode,
        "denoise": not args.no_denoise,
        "fonts": list(FACES),
        "font_bank_sha256": hasher.hexdigest(),
        "versions": {
            "Pillow": PIL_VERSION,
            "freetype": features.version("freetype2"),
            "raqm": features.version("raqm"),
            "opencv": cv2.__version__,
            "numpy": np.__version__,
            "scipy": scipy.__version__,
        },
        "initialization_seconds": perf_counter() - tic,
    }
    pages = set()
    with args.manifest.open(encoding="utf-8") as infile:
        for line in infile:
            record = json.loads(line)
            if record["id"] in pages:
                raise ValueError("Duplicate page id")
            pages.add(record["id"])
            result = compare_page(
                record,
                args.images or args.manifest.parent,
                processor,
                denoise=not args.no_denoise,
                reference=vfv.WordPairProcessor if args.mode == "check" else None,
            )
            print(json.dumps({**meta, **result}, allow_nan=False), flush=True)
            print(
                f"{record['id']}: completed in {result['seconds']:.2f}s",
                file=sys.stderr,
                flush=True,
            )


if __name__ == "__main__":
    main()
