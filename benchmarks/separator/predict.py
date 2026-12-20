"""Production and baseline position decisions. Accepts no answer or pairing data."""

from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np

from inkproof.disclosure import minimum_pattern
from inkproof.exposure import choose
from inkproof.positions import position_set
from inkproof.punctuation import decide, votes
from inkproof.runs import force_runs

from .ctc import catalog, load_crop

ROOT = Path(__file__).resolve().parents[2]
INPUT_SHA = "cdfdec3c27e040812706a74a3ae2ff80627448f1b45703c5ce97581218d51d58"
K = 2


def encode(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )


def check():
    for filename, h in json.loads(Path(__file__).with_name("lock.json").read_bytes()).items():
        if sha256((ROOT / filename).read_bytes()).hexdigest() != h:
            raise ValueError("Changed study input " + filename)


def geometry(a, n):
    base = {"position": None, "nearest": None, "pattern": None}
    extra = {}
    if a.size > 32768 or a.shape[0] > 160 or a.shape[1] > 512:
        return base, dict(reason="size")
    result = position_set(a, n, budget=K, detail=False)
    joint = choose(result, [-1, *range(1, n)])
    base.update(position=joint["position"], nearest=joint["nearest"])
    extra.update(
        levels=result["levels"],
        zones=result.get("zones"),
        trials=[g["distance"] for g in result["trials"]],
    )
    if result["levels"]:
        extra["runs"] = {}
        for k in (0, 1, K):
            runs = force_runs(a, n + 1, levels=result["levels"], budget=k, detail=False)
            extra["runs"][str(k)] = runs["observations"]
    j = base["position"]
    if j is not None and j > 0:
        proof = minimum_pattern(
            a, n, j, levels=result["levels"], zone=result["zones"]["point"], budget=K, detail=False
        )
        extra["pattern_observations"] = proof["observations"]
        if proof["status"] == "forced":
            base["pattern"] = j
    return base, extra


def normalize(slot):
    return 0 if slot == -1 else slot


def crop_result(a, n):
    begin = perf_counter(), process_time()
    too_large = a.size > 32768 or a.shape[0] > 180 or a.shape[1] > 384
    records = [] if too_large else votes(a, n)
    pred = decide(records)
    split = perf_counter(), process_time()
    simple, details = geometry(a, n)
    stop = perf_counter(), process_time()
    pred.update(simple)
    return dict(
        size=[a.shape[1], a.shape[0]],
        pred={k: normalize(v) for k, v in pred.items()},
        ballots=records,
        geometry=details,
        size_limit=too_large,
        timing=dict(
            votes_wall=split[0] - begin[0],
            votes_cpu=split[1] - begin[1],
            geometry_wall=stop[0] - split[0],
            geometry_cpu=stop[1] - split[1],
        ),
    )


def run(inputs, out):
    check()
    if sha256(inputs.read_bytes()).hexdigest() != INPUT_SHA:
        raise ValueError("Not the frozen field catalog")
    jobs = catalog(inputs)
    if len(jobs) != 504:
        raise ValueError("Missing inputs")
    cv2.setNumThreads(1)
    out.mkdir(parents=True, exist_ok=False)
    with (
        (out / "geometry.jsonl").open("x") as predictions,
        (out / "coordinates.jsonl").open("x") as coordinates,
    ):
        for key, path, n in jobs:
            data = path.read_bytes()
            digest = sha256(data).hexdigest()
            a = np.asarray(load_crop(data).convert("L"))
            image = path.relative_to(inputs.parent.resolve()).as_posix()
            coord = dict(
                id=key,
                image=image,
                sha256=digest,
                words=[dict(id="crop", box=[0, 0, a.shape[1], a.shape[0]])],
            )
            row = dict(id=key, n_digits=n, image_sha256=digest, **crop_result(a, n))
            print(encode(row), file=predictions, flush=True)
            print(encode(coord), file=coordinates, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inputs", type=Path)
    ap.add_argument("out", type=Path)
    run(**vars(ap.parse_args()))
