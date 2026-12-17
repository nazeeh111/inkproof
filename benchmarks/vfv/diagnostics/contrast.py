"""Post hoc VFV sensitivity. Preserve the source geometry but expose faint ink."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np

from inkproof.raster import normalize

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run  # noqa: E402


def adjustment(crop):
    ink, paper, dark = normalize(crop)
    if paper == dark:
        return crop
    return np.uint8(np.rint(255 * (1 - ink)))


def process(record, processor, images, mode):
    run.validate(record)
    image = run.read(record, images)
    words = []
    start = perf_counter(), process_time()
    for word in record["words"]:
        raw = np.asarray(image.crop(word["box"]))
        target = adjustment(raw) if mode == "contrast" else raw
        data = np.repeat(target[:, :, None], 3, axis=2)
        try:
            out = run.score(processor, data, word["text"], False)
        except (ValueError, TypeError, ZeroDivisionError, RuntimeError, cv2.error) as exc:
            out = {"anomaly": None, "export_anomaly": None, "error": type(exc).__name__}
        words.append({**word, "input_sha256": hashlib.sha256(target.tobytes()).hexdigest(), **out})
    return {
        "engine": "VFV",
        "upstream": run.REV,
        "mode": "pruned",
        "sensitivity": mode,
        "denoise": False,
        "id": record["id"],
        "sha256": record["sha256"],
        "words": words,
        "seconds": perf_counter() - start[0],
        "cpu_seconds": process_time() - start[1],
    }


def execute(source, manifest, directory, mode):
    cv2.setNumThreads(1)
    processor = run.accelerate(run.publisher(source, run.DEFAULT_FONTS))
    directory.mkdir(exist_ok=True, parents=True)
    lines = []
    for row in map(json.loads, manifest.read_text().splitlines()):
        if not row["id"].replace("-", "").isalnum():
            raise ValueError("Expected published corpus IDs")
        output = directory / (row["id"] + ".json")
        if output.exists():
            saved = json.loads(output.read_text())
            if (
                saved["sensitivity"] != mode
                or saved["sha256"] != row["sha256"]
                or saved["id"] != row["id"]
                or row["words"]
                != [{k: w[k] for k in ("id", "box", "text")} for w in saved["words"]]
            ):
                raise ValueError("Incompatible partial run")
        else:
            page = process(row, processor, manifest.parent, mode)
            line = json.dumps(page, ensure_ascii=False, allow_nan=False, sort_keys=True) + "\n"
            tmp = output.with_suffix(".part")
            tmp.write_text(line)
            tmp.rename(output)
            print(row["id"], len(page["words"]), round(page["seconds"], 2), "seconds", flush=True)
        lines.append(output.read_text())
    (directory / "capture.jsonl").write_text("".join(lines))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("manifest", type=Path)
    ap.add_argument("directory", type=Path)
    ap.add_argument("--mode", choices=["contrast", "raw"], default="contrast")
    execute(**vars(ap.parse_args()))
