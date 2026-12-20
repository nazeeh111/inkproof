"""Write only blinded predictions. The key and pairs are absent by design."""

from __future__ import annotations

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from time import perf_counter, process_time

import cv2
import numpy as np
from PIL import Image

from inkproof.exposure import choose, exposure_set, tonal_band
from inkproof.positions import position_set
from inkproof.ranking import _fit_fields, _rank_field
from inkproof.samples import repetition

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
INNER = [12, 6, 68, 38]
SLOTS = [0, 2]
K = 2


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def check():
    for filename, d in json.loads((HERE / "lock.json").read_bytes()).items():
        if digest(ROOT / filename) != d:
            raise ValueError("Registered input changed " + filename)


def encode(record):
    return json.dumps(
        record, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":")
    )


def aperture(src):
    if src.size != (80, 44) or src.mode != "RGBA" or src.getchannel("A").getextrema() != (255, 255):
        raise ValueError("Expected one opaque 80 by 44 source")
    blank = src.copy()
    blank.paste("white", tuple(INNER))
    if blank.getextrema() != ((255, 255),) * 4:
        raise ValueError("Unexpected outer marks")
    return np.asarray(src.crop(INNER).convert("L"))


def pilot():
    path = ROOT / "benchmarks/corpus/pages.jsonl"
    for p in map(json.loads, path.read_bytes().splitlines()):
        if p["family"] != "quarter":
            continue
        with Image.open(path.parent / p["image"]) as im:
            src = im.convert("L")
        for word in p["words"]:
            lit = word["text"]
            if not re.fullmatch(r"(?:·[0-9]{3}|[0-9]{2}·[0-9])", lit):
                continue
            x, y, r, b = word["box"]
            cx, cy = (x + r) // 2, (y + b) // 2
            crop = src.crop((cx - 28, cy - 16, cx + 28, cy + 16))
            yield word["id"], np.asarray(crop), lit.index("·")


def contrast(a):
    levels = np.bincount(a.ravel(), minlength=256).cumsum()
    lo = int(levels.searchsorted((a.size + 49) // 50))
    hi = int(levels.searchsorted((9 * a.size + 9) // 10))
    return lo, hi


def shortest(mask):
    cuts = np.flatnonzero(np.diff(np.pad(mask.any(0).astype(np.int8), 1))).reshape(-1, 2)
    lengths = [int(mask[:, lft:r].any(1).sum()) for lft, r in cuts]
    if len(lengths) != 4 or lengths.count(min(lengths)) > 1:
        return None
    return lengths.index(min(lengths))


def baselines(a):
    # A strong location prior for this two-slot contest.
    lo, hi = contrast(a)
    fg = a <= (lo + hi) // 2
    y, x = np.nonzero(fg)
    left = None
    if len(x):
        cut = x.min() + (x.max() - x.min() + 5) // 5
        short = 2 * fg[:, :cut].any(1).sum() <= fg.any(1).sum()
        left = 0 if short else 2
    split = float(cv2.threshold(a, 0, 255, cv2.THRESH_OTSU + cv2.THRESH_BINARY)[0])
    return dict(otsu=shortest(a <= split), projection=shortest(fg), left=left)


def features(a, blank=False):
    if blank:
        # Use only pixels in the four outermost rows and columns.
        mask = np.ones(a.shape, dtype=bool)
        mask[4:-4, 4:-4] = False
        a = a[mask]
    a = a.astype(float).ravel()
    vec = a - a.mean()
    return vec / max(1.0, np.linalg.norm(vec))


def gallery():
    refs = list(pilot())
    return (
        np.array([r[2] for r in refs]),
        [np.stack([features(a, b) for _, a, _ in refs]) for b in (False, True)],
    )


def nearest(a, bank):
    out = {}
    for name, background, vecs in zip(("neighbor", "border"), (False, True), bank[1], strict=True):
        # A 5-member majority under normalized correlation. Stable ties.
        corr = vecs @ features(a, background)
        members = bank[0][np.argsort(-corr, kind="stable")[:5]]
        out[name] = 2 if members.sum() >= 6 else 0
    return out


def rendering(a, digits):
    options = ["·" + digits, digits[:2] + "·" + digits[-1]]
    box = [0, 0, a.shape[1], a.shape[0]]
    single = _fit_fields(a, {"slot": box}, adapt=False)["slot"]
    r = _rank_field(single, a, options, repetition(a), detail=False)
    result = dict(margin=r.get("nominal_margin"), blocked=r["blocked"], nominal=None, rank=None)
    if r.get("nominal_margin", 0) > 0:
        result["nominal"] = r["ranking"][0]["text"].index("·")
    if r["decision"] is not None:
        result["rank"] = r["decision"].index("·")
    return result


def evaluate_patch(a, name):
    band = tonal_band(a)
    common = dict(digits=3, style="raised", levels=band, budget=K, detail=False)
    if name == "free":
        result = position_set(a, **common)
    elif name == "global":
        result = exposure_set(a, drift=(band[1] - band[0]) // 8 if band else 0, **common)
    elif name == "binary":
        result = exposure_set(a, drift=0, **common)
    elif name == "default":
        result = position_set(a, 3, style="raised", budget=K, detail=False)
    elif name == "replicas":
        # Each source value is represented by its top-left stored copy.
        # Keep partial boundary tiles even on a crop with odd phase.
        def unrepeat(im):
            for offset in (0, 1):
                if np.array_equal(im[offset:-1:2], im[offset + 1 :: 2]):
                    return im[::2] if offset == 0 else np.concatenate((im[:1], im[1::2]))
            return im

        sub = unrepeat(unrepeat(a).T).T
        result = position_set(
            sub, 3, style="raised", budget=1, levels=tonal_band(sub), detail=False
        )
    else:
        raise ValueError("Unknown method")
    closed = choose(result, SLOTS)
    return dict(
        levels=result["levels"],
        size=result["size"],
        costs=[v["distance"] for v in result["trials"]],
        free=result["position"],
        compatible=result["compatible"],
        decision=closed["position"],
        nearest=closed["nearest"],
        abstention=None if closed["position"] is not None else closed["reason"],
    )


def inputs(folder):
    blind = (folder / "order.txt").read_text().splitlines()
    if (
        not blind
        or len(set(blind)) != len(blind)
        or not all(re.fullmatch("[a-f0-9]{32}", key) for key in blind)
    ):
        raise ValueError("Missing or duplicated blind fields")
    return blind


def manifest(root, order):
    # Two captures per reader, both on exactly the disclosed source
    # aperture. The padding control receives the submitted white frame.
    for key in order:
        image = "views/" + key + ".png"
        yield dict(
            id=key,
            image=image,
            sha256=digest(root / image),
            words=[dict(id="inner", box=INNER), dict(id="outer", box=[0, 0, 80, 44])],
        )


def run(root, out):
    check()
    order = inputs(root)
    cv2.setNumThreads(1)
    out.mkdir(exist_ok=False, parents=True)

    def store(path, rows):
        with path.open("x") as stream:
            for row in rows:
                print(encode(row), file=stream, flush=True)

    fields = list(manifest(root, order))
    store(out / "coordinates.jsonl", fields)
    clock = {}

    def time_one(name, fn, *args):
        wall, cpu = perf_counter(), process_time()
        ans = fn(*args)
        row = clock.setdefault(name, dict(elapsed=0.0, cpu=0.0, calls=0))
        row["elapsed"] += perf_counter() - wall
        row["cpu"] += process_time() - cpu
        row["calls"] += 1
        return ans

    bank = time_one("gallery", gallery)

    def observations(f):
        path = root / f["image"]
        if digest(path) != f["sha256"]:
            raise ValueError("Input changed")
        with Image.open(path) as im:
            return aperture(im)

    def blind():
        for f in fields:
            a = observations(f)
            calls = time_one("baselines", baselines, a)
            calls.update(time_one("neighbors", nearest, a, bank))
            rows = {
                m: time_one(m, evaluate_patch, a, m)
                for m in ("free", "global", "binary", "default", "replicas")
            }
            yield dict(
                id=f["id"],
                sha256=f["sha256"],
                pixels=sha256(a.tobytes()).hexdigest(),
                controls=calls,
                models=rows,
            )

    store(out / "blind.jsonl", blind())

    def render():
        # Do not even load this manifest until count-only predictions close.
        with (root / "digits.jsonl").open() as stream:
            for f, r in zip(fields, map(json.loads, stream), strict=True):
                if (
                    set(r) != {"id", "digits"}
                    or r["id"] != f["id"]
                    or not re.fullmatch("[0-9]{3}", r["digits"])
                ):
                    raise ValueError("Unblinded input")
                yield dict(
                    id=f["id"], **time_one("render", rendering, observations(f), r["digits"])
                )

    store(out / "render.jsonl", render())
    store(out / "runtime.json", [clock])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    run(**vars(p.parse_args()))
