"""Read only the fixed boxes of a coordinate-only InkProof manifest."""

from __future__ import annotations

import argparse
import base64
import io
import json
import os
import select
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from time import perf_counter

from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
EXTRACTORS = HERE.parent
sys.path.insert(0, str(EXTRACTORS))
from recognize import read_record  # noqa: E402


def encode(crop: Image.Image) -> bytes:
    """Match the benchmark Tesseract crop preparation."""
    if crop.height < 48:
        width = round(48 * crop.width / crop.height)
        if width > 4096:
            raise ValueError("Crop aspect ratio exceeds 4096:48")
        crop = crop.resize((width, 48), Image.Resampling.BICUBIC)
    crop = ImageOps.expand(crop, 10, "white")
    buffer = io.BytesIO()
    crop.save(buffer, format="PNG", compress_level=1)
    return base64.b64encode(buffer.getvalue()) + b"\n"


def reading(reply: dict) -> dict:
    if "error" in reply:
        return {"status": "error", "text": "", "confidence": None, **reply}
    fragments = reply["observations"]
    ordered = sorted(fragments, key=lambda item: item["rect"][0])
    text = "".join(item["text"] for item in ordered)
    return {
        "status": "read" if text else "empty",
        "text": text,
        "confidence": fragments[0]["confidence"] if len(fragments) == 1 else None,
        "observations": fragments,
    }


def receive(process) -> dict:
    if not select.select([process.stdout], [], [], 300)[0]:
        raise TimeoutError("No reply from Apple Vision in 300 seconds")
    line = process.stdout.readline()
    if not line:
        raise RuntimeError(f"Vision worker stopped (status {process.wait()})")
    return json.loads(line)


@contextmanager
def worker():
    subprocess.run(["sh", HERE / "build.sh"], check=True)
    start = perf_counter()
    env = dict(os.environ, TMPDIR=str(HERE / "build/tmp"))
    with subprocess.Popen(
        [HERE / "build/vision"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env
    ) as process:
        try:
            info = receive(process)
            if "error" in info or info.get("revision") != 3:
                raise RuntimeError(f"Vision initialization failed {info}")
            metadata = {
                "engine": "vision",
                "version": f"Apple Vision {info['framework']} revision 3 ({info['system']})",
                "options": {
                    **info,
                    "language": "en-US",
                    "recognition": "accurate",
                    "language_correction": False,
                    "automatic_language_detection": False,
                    "minimum_text_height": 0,
                    "crop": "minimum 48 px height, bicubic upsample, 10 px white border",
                    "decode": "top 1 per observation, join left to right without separators",
                    "pillow": Image.__version__,
                },
                "load_seconds": round(perf_counter() - start, 6),
            }
            yield process, metadata
            process.stdin.close()
            if process.wait(timeout=30):
                raise RuntimeError("Vision worker failed")
        finally:
            if process.poll() is None:
                process.kill()


def measure(active, record: dict, root: Path) -> dict:
    process, metadata = active
    page_id, checksum, rgb, fields = read_record(record, root)
    start = perf_counter()
    words = []
    for key, box in fields:
        process.stdin.write(encode(rgb.crop(box)))
        process.stdin.flush()
        words.append({"id": key, **reading(receive(process))})
    return {
        "id": page_id,
        "sha256": checksum,
        **metadata,
        "seconds": round(perf_counter() - start, 6),
        "words": words,
    }


def run(pages: Path) -> int:
    seen = set()
    errors = 0
    with worker() as active, pages.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            if record["id"] in seen:
                raise ValueError(f"Duplicate page id {record['id']}")
            seen.add(record["id"])
            result = measure(active, record, pages.parent)
            errors += sum(word["status"] == "error" for word in result["words"])
            print(json.dumps(result, ensure_ascii=False, allow_nan=False), flush=True)
    if not seen:
        raise ValueError("No input pages")
    if errors:
        print(f"Vision failed on {errors} crops. Error records retained.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", type=Path)
    sys.exit(run(parser.parse_args().pages))
