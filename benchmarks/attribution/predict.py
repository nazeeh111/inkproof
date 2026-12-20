"""Unlabeled predictions for a separate probability sample of Gazette positions."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np

from inkproof.contamination import _depths, border_envelope
from inkproof.punctuation import _component, _projection, _ranks, _trim

from ..separator.ctc import catalog, load_crop
from ..separator.predict import encode

ROOT = Path(__file__).resolve().parents[2]
METHODS = ("raw", "ownership", "projection", "connected", "margin", "clip", "outer", "thin")


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def check():
    for name, h in json.loads(Path(__file__).with_name("lock.json").read_bytes()).items():
        if sha(ROOT / name) != h:
            raise ValueError("Changed input " + name)


def heuristic(a, n):
    tau = int(cv2.threshold(a, 0, 255, cv2.THRESH_OTSU | cv2.THRESH_BINARY)[0])
    h, w = a.shape
    v = a <= tau
    dep = _depths(v)
    _, lab, stats, _ = cv2.connectedComponentsWithStats(v.astype(np.uint8), connectivity=8)
    x, y, ww, hh, _ = stats.T
    short = np.minimum(x + ww, w - x)
    horizontal = np.minimum(y + hh, h - y)
    peripheral = (short < min(h * 0.24, w * 0.11)) | (horizontal < h * 0.18)
    core = v & ~peripheral[lab]
    views = dict(
        margin=v,
        clip=v & (dep > 0),
        outer=core,
        thin=core & ~((dep <= 1) & (short[lab] <= 0.39 * h)),
    )
    unique = {}
    pred = dict(projection=_projection(v, n), connected=_component(_trim(v), n))
    fits = {}
    for name, mask in views.items():
        key = mask.tobytes()
        if key not in unique:
            unique[key] = _ranks(_trim(mask), n)
        value = unique[key]
        pred[name] = value["position"] if value and value["margin"] >= 2 else None
        fits[name] = [value["cost"], value["margin"]] if value else None
    return pred, dict(cutoff=tau, fit=fits)


def evaluate(a, n):
    h, w = a.shape
    record = dict(pred=dict.fromkeys(METHODS), size=[w, h])
    if a.size > 32768:
        return record
    if h <= 160 and w <= 512:
        result = border_envelope(a, n, budget=2, rim=1, detail=False)
        raw = result.get("full", {}).get("compatible", [])
        record["pred"]["raw"] = raw[0] if len(raw) == 1 else None
        record["pred"]["ownership"] = result["position"]
        record["reason"] = result["reason"]
        record["compatible"] = raw
        record["possible"] = result.get("envelope", {}).get("compatible", [])
        record["released"] = result.get("removed", {}).get("compatible", [])
    if h <= 180 and w <= 384 and int(a.max()) - int(a.min()) >= 36:
        pred, detail = heuristic(a, n)
        record["pred"].update(pred)
        record["heuristic"] = detail
    return record


def run(inputs, out, pin):
    check()
    if sha(inputs) != pin:
        raise ValueError("Catalog digest differs")
    cv2.setNumThreads(1)
    jobs = catalog(inputs)
    out.mkdir(exist_ok=False, parents=True)
    start, cpu = perf_counter(), process_time()
    ledger = out / "geometry.jsonl"
    with ledger.open("x") as stream:
        for key, path, n in jobs:
            b = path.read_bytes()
            g = np.asarray(load_crop(b).convert("L"))
            row = dict(id=key, n_digits=n, image_sha256=sha256(b).hexdigest(), **evaluate(g, n))
            print(encode(row), file=stream, flush=True)
    runtime = dict(
        seconds=perf_counter() - start,
        cpu=process_time() - cpu,
        inputs=pin,
        ledger=sha(ledger),
        count=len(jobs),
        numpy=np.__version__,
        opencv=cv2.__version__,
    )
    (out / "runtime.json").write_text(encode(runtime) + "\n")
    print(sha(ledger))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("pin", help="Preparer's SHA-256 of anonymous input list")
    run(**vars(p.parse_args()))
