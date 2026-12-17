"""Download optional OCR baselines explicitly and check immutable SHA-256 pins."""

from __future__ import annotations

import argparse
import hashlib
import os
import tempfile
import urllib.request
from pathlib import Path

CORE = (
    "https://raw.githubusercontent.com/naptha/tesseract.js-core/"
    "acffef2b66eb44a31df297e11d905f4b39001068/"
)
BEST = (
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/"
    "e12c65a915945e4c28e237a9b52bc4a8f39a0cec/"
)
RAPID = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/PP-OCRv6/"
FILES = {
    "tesseract": [
        (
            "tesseract-core-simd-lstm.js",
            CORE,
            "e48e2f02ddae3716c8dd24bf41cd290d4efa96892d689cdc4013c2545d63f469",
        ),
        (
            "tesseract-core-simd-lstm.wasm",
            CORE,
            "34e8d50cac216427d86bf397d610fdd9f49492539bbcdfbfccc4eda20c810bea",
        ),
        (
            "eng.traineddata",
            BEST,
            "8280aed0782fe27257a68ea10fe7ef324ca0f8d85bd2fd145d1c2b560bcb66ba",
        ),
    ],
    "ppocr": [
        (
            "PP-OCRv6_rec_small.onnx",
            RAPID + "rec/",
            "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884",
        ),
    ],
}


def digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as reader:
        while chunk := reader.read(256 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify(directory: Path, engine: str) -> None:
    for name, _, expected in FILES[engine]:
        path = directory / name
        if not path.is_file() or digest(path) != expected:
            raise RuntimeError(f"Missing or unverified {name}. Run fetch_models.py first.")


def download(directory: Path, engine: str) -> None:
    directory.mkdir(exist_ok=True, parents=True)
    for name, prefix, expected in FILES[engine]:
        path = directory / name
        if path.exists():
            if digest(path) != expected:
                raise RuntimeError(f"Refusing to overwrite unrecognized file {path}")
            continue
        temp = None
        try:
            print(f"Fetching {name} from {prefix}", flush=True)
            with tempfile.NamedTemporaryFile(dir=directory, delete=False) as out:
                temp = Path(out.name)
                with urllib.request.urlopen(prefix + name, timeout=120) as src:
                    total = 0
                    while chunk := src.read(256 * 1024):
                        total += len(chunk)
                        if total > 32 * 1024**2:
                            raise ValueError(f"Oversized download for {name}")
                        out.write(chunk)
            if digest(temp) != expected:
                raise ValueError(f"Digest mismatch for {name}")
            os.replace(temp, path)
        finally:
            if temp:
                temp.unlink(missing_ok=True)
    verify(directory, engine)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("--engine", choices=[*FILES, "all"], default="all")
    args = parser.parse_args()
    for key in FILES if args.engine == "all" else [args.engine]:
        download(args.models, key)
