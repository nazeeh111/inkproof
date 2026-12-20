"""Field study of the first run alone, without a count or list of readings."""

from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from inkproof.exposure import tonal_band
from inkproof.leading import first_run
from inkproof.positions import _contrast, _zones
from tools.check_leading import check

from ..separator.ctc import catalog, load_crop
from .disclosures import EXAMPLE, save
from .evaluate import bind, require
from .extra import CAP, PAIR, ROOT, SOURCE
from .predict import aperture, encode

GAZETTE = "cdfdec3c27e040812706a74a3ae2ff80627448f1b45703c5ce97581218d51d58"


def vote(a, k):
    if a.size > 32768 or a.shape[1] > 512:
        return dict(status="size")
    levels = tonal_band(a) or _contrast(a)
    if not levels:
        return dict(status="contrast")
    frame = _zones(a <= levels[0], "raised")
    if not frame:
        return dict(status="height")
    row = first_run(a, body=frame["body"], levels=levels, budget=k)
    check(row, a.tobytes())
    return row


def summarize(record):
    keys = (
        "status",
        "levels",
        "body",
        "distance",
        "interval",
        "observations",
        "lower_bound",
        "minimum_proved",
    )
    return {k: record[k] for k in keys if k in record}


def collapse(a):
    def unrepeat(im):
        for offset in (0, 1):
            if np.array_equal(im[offset:-1:2], im[offset + 1 :: 2]):
                return im[::2] if not offset else np.concatenate((im[:1], im[1::2]))
        return im

    return unrepeat(unrepeat(a).T).T


def gazette(inputs, out):
    require(sha256(inputs.read_bytes()).hexdigest() == GAZETTE, "Input changed")
    results = []
    for key, path, _ in catalog(inputs):
        data = path.read_bytes()
        a = np.asarray(load_crop(data).convert("L"))
        r = vote(a, 2)
        results.append(dict(id=key, sha256=sha256(data).hexdigest(), **summarize(r)))
    require(len(results) == 504, "Incomplete negative control")
    save(out, "".join(encode(r) + "\n" for r in results).encode())
    print(Counter(v["status"] for v in results))


def matched():
    items, _, _ = bind(SOURCE, PAIR, CAP)
    results = []
    e = ROOT / "examples/434"
    for item in items:
        key = item["id"]
        with Image.open(SOURCE / "views" / (key + ".png")) as im:
            a = aperture(im)
        small = collapse(a)
        high = all(
            item["ocr"][m]["text"] == item["ocr"]["ppocr"]["text"] != ""
            and (item["ocr"][m]["confidence"] or 0) >= 0.9
            for m in ("ppocr", "vision")
        )
        trials = {}
        for t, g, k in (("stored", a, 2), ("collapsed", small, 1)):
            r = vote(g, k)
            if key == EXAMPLE:
                save(e / ("edge-" + t + ".json"), (encode(r) + "\n").encode())
                save(e / ("edge-" + t + ".gray"), g.tobytes())
            trials[t] = summarize(r)
        results.append(dict(id=key, high=high, leading=item["target"] == 0, **trials))
    save(PAIR / "edge.jsonl", "".join(encode(r) + "\n" for r in results).encode())
    for t in ("stored", "collapsed"):
        print(t)
        for label in ("leading", "internal", "high"):
            use = [r[t] for r in results if (not r["leading"] if label == "internal" else r[label])]
            proof = [r for r in use if r["status"] == "forced"]
            print(
                label,
                len(use),
                len(proof),
                sum(r["minimum_proved"] for r in proof),
                np.median([r["observations"] for r in proof]) if proof else None,
            )
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--negative", type=Path)
    p.add_argument("--save", type=Path)
    args = p.parse_args()
    if args.negative and args.save:
        gazette(args.negative, args.save)
    elif not (args.negative or args.save):
        matched()
    else:
        p.error("Use both options together")
