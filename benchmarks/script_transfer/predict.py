"""Transfer study. Jointly predict locations and test the stability of each cue."""

from __future__ import annotations

import argparse
import json
import platform
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np
from PIL import Image

from inkproof.trimmed import trimmed_position

from ..scripts.predict import check, evaluate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RULES = {
    "trim": ("budget", 2),
    "raw": ("raw", 2),
    "percent": ("2pct", 2),
    "trim4": ("budget", 4),
    "raw4": ("raw", 4),
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify():
    check()
    for name, value in json.loads((HERE / "lock.json").read_bytes()).items():
        if digest(ROOT / name) != value:
            raise ValueError("Modified implementation " + name)


def trim_two(gray, boxes):
    endpoints = []
    for x, y, r, b in boxes:
        yy = np.nonzero(gray[y:b, x:r] <= 128)[0] + y
        if len(yy) <= 4:
            return None
        endpoints.append((int(yy[2]), int(yy[-3])))
    (lo, u), (a, c) = endpoints
    gap = 25 * (lo + u - a - c)
    cutoff = 9 * (u - lo + 1)
    return "super" if gap >= cutoff else "sub" if gap <= -cutoff else "baseline"


def competitors(gray, boxes):
    calls, _ = evaluate(gray, boxes)
    if boxes[0][2] > boxes[1][0]:
        return dict(calls, trim_nominal=None, **dict.fromkeys(RULES)), None
    calls["trim_nominal"] = trim_two(gray, boxes)
    proof = None
    for name, (trim, k) in RULES.items():
        rec = trimmed_position(gray, *boxes, trim=trim, budget=k, detail=False)
        if name == "trim":
            proof = rec
        calls[name] = rec["position"]
    if calls["trim"] is not None and calls["trim"] != calls["trim_nominal"]:
        raise ValueError("Nominal position differs from the stable position")
    return calls, proof


def run(data, out):
    verify()
    cv2.setNumThreads(1)
    out.mkdir(exist_ok=False, parents=True)
    summary = dict(
        python=platform.python_version(),
        numpy=np.__version__,
        opencv=cv2.__version__,
        cpu_arch=platform.machine(),
        system=platform.system(),
        lock=digest(HERE / "lock.json"),
    )
    for track in ("blind", "native"):
        path = data / (track + ".jsonl")
        seen = set()
        wall, cpu = perf_counter(), process_time()
        with path.open() as rows, (out / (track + ".jsonl")).open("x") as dest:
            for record in map(json.loads, rows):
                key = record["id"]
                if (
                    set(record) != {"id", "boxes"}
                    or not key
                    or Path(key).name != key
                    or key in seen
                ):
                    raise ValueError("Expect one row per field, without labels")
                seen.add(key)
                png = data / "images" / (key + ".png")
                with Image.open(png) as file:
                    gray = np.asarray(file.convert("L"))
                pred, proof = competitors(gray, record["boxes"])
                answer = dict(**record, png=digest(png), predictions=pred, evidence=proof)
                print(
                    json.dumps(answer, allow_nan=False, sort_keys=True, separators=(",", ":")),
                    file=dest,
                )
        summary[track] = dict(
            calls=len(seen),
            elapsed=perf_counter() - wall,
            cpu=process_time() - cpu,
            input=digest(path),
            predictions=digest(out / (track + ".jsonl")),
        )
    (out / "runtime.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("data", type=Path)
    p.add_argument("out", type=Path)
    run(**vars(p.parse_args()))
