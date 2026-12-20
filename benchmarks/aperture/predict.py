"""Read an entire aperture panel without accessing the reference key.

Use --panel development for the open 600 fields. The two new panels are
paired views. Their manifests expose only an opaque image and an inner
rectangle. Keep every observation including an empty recognition result.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import sys
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PANELS = {
    "development": (
        "results/attribution/context",
        "934ddca7151c4c789e82a9ce5b3c4fc4fd1376bf84340eccbb8bd656bb2e026b",
        None,
    ),
    "formula": (
        "gazette-census",
        "20a42c3ad099f2e62ad43e19db131dc899a4f9e1ab0cdafe61e03d99f8e5737b",
        "de05d8c4e3fc62349114805d0927458d18f91cfcfc54097394562b41b6a444c3",
    ),
    "line": (
        "gazette-lines",
        "950480b2c9230f3ed7d3f10c0f65a7a77cc1bc402e5b60f847e37c44e97da522",
        "4527cce68b85f6e7acc49e23eaffafade176d83bc62e833c08585b4ed7a93132",
    ),
}
ENGINES = ("pp", "vision", "tesseract")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(file):
    return sha256(file.read_bytes()).hexdigest()


def encode(row):
    return json.dumps(
        row, allow_nan=False, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )


def roster(panel):
    folder, pin, index = PANELS[panel]
    root = ROOT / "benchmarks" / folder
    if index:
        manifest = root / "blind/inputs.jsonl"
        listing = root / "BLIND.sha256"
        require(sha(listing) == index, "Unexpected blind inventory")
        pins = {
            p: key for key, p in (line.split("  ") for line in listing.read_text().splitlines())
        }
    else:
        manifest = root / "coordinates.jsonl"
    require(sha(manifest) == pin, "Unexpected list of crops")
    fields = list(map(json.loads, manifest.read_bytes().splitlines()))
    require(len(fields) == (3360 if index else 600), "Partial study")
    jobs = []
    for f in fields:
        key, box = f["id"], f["inner"]
        require(re.fullmatch("[a-f0-9]{32}", key), "Invalid ID")
        name = f"images/{key}.png"
        path = manifest.parent / name
        if index:
            require(set(f) == {"id", "image", "inner"} and f["image"] == name, "Unexpected field")
            checksum = pins["blind/" + name]
        else:
            checksum = f["sha256"]
        require(
            path.resolve().is_relative_to(manifest.parent.resolve()) and sha(path) == checksum,
            "Wrong input",
        )
        jobs.append((key, path, box, checksum))
    require(len({v[0] for v in jobs}) == len(fields), "Duplicated field")
    return jobs


@contextmanager
def worker(engine, models):
    if engine == "pp":
        import numpy as np

        from inkproof.aperture_reader import compare_views
        from inkproof.portable import PortablePPReader

        os.environ["ORT_DISABLE_TELEMETRY"] = "1"
        reader = PortablePPReader(models)

        def predict(im, box):
            result = compare_views(np.asarray(im), box, reader)
            return {k: result[k] for k in ("geometry", "views", "classes", "sufficient_margins")}

        yield predict, reader.settings
    elif engine == "vision":
        from benchmarks.extractors.vision.reader import encode as prepare
        from benchmarks.extractors.vision.reader import reading, receive
        from benchmarks.extractors.vision.reader import worker as mac

        with mac() as (proc, meta):

            def apple(im, box):
                proc.stdin.write(prepare(im.crop(box).convert("RGB")))
                proc.stdin.flush()
                result = reading(receive(proc))
                if result["status"] == "error":
                    raise RuntimeError(result)
                return result

            yield apple, meta
    else:
        sys.path.insert(0, str(ROOT / "benchmarks/extractors"))
        from fetch_models import verify
        from recognize import Tesseract

        verify(models, "tesseract")
        t = Tesseract(models)
        try:
            yield (
                (lambda im, box: t.read(im.crop(box).convert("RGB"))),
                dict(version=t.version, **t.options),
            )
        finally:
            t.close()


def run(panel, engine, out, models=None, parts=1, part=0):
    if engine != "vision" and models is None:
        raise ValueError("Provide a pinned local model directory")
    require(0 <= part < parts <= 8, "Invalid shard")
    out.mkdir(parents=True, exist_ok=False)
    jobs = roster(panel)[part::parts]
    target = out / "predictions.jsonl"
    start = perf_counter()
    with worker(engine, models) as (read, settings), target.open("x", encoding="utf8") as f:
        receipt = dict(
            engine=engine,
            panel=panel,
            part=part,
            parts=parts,
            python=platform.python_version(),
            system=platform.system(),
            arch=platform.machine(),
            settings=settings,
            setup=perf_counter() - start,
        )
        clock, cpu = perf_counter(), process_time()
        for i, (key, file, box, pin) in enumerate(jobs, 1):
            with Image.open(file) as image:
                require(image.mode == "L" and image.format == "PNG", "Unexpected image format")
                x, y, r, b = box
                require(0 <= x < r <= image.width and y == 0 and b == image.height, "Wrong box")
                row = dict(
                    id=key,
                    image_sha256=pin,
                    inner=box,
                    original_sha256=sha256(image.crop(box).tobytes()).hexdigest(),
                    **read(image, box),
                )
            print(encode(row), file=f)
            if i % 100 == 0 or i == len(jobs):
                f.flush()
                print(panel, engine, part, i, flush=True)
        receipt.update(elapsed=perf_counter() - clock, python_process_cpu=process_time() - cpu)
    receipt.update(input_sha256=PANELS[panel][1], ledger_sha256=sha(target), count=len(jobs))
    (out / "runtime.json").write_text(encode(receipt) + "\n", encoding="utf-8")
    print(receipt["ledger_sha256"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--panel", choices=list(PANELS), required=True)
    p.add_argument("--engine", choices=ENGINES, required=True)
    p.add_argument("--part", type=int, default=0)
    p.add_argument("--parts", type=int, default=1)
    p.add_argument("--models", type=Path)
    p.add_argument("--out", type=Path, required=True)
    run(**vars(p.parse_args()))
