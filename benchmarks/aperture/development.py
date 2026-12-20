"""Recompute 600 exploratory edge warnings from released contexts, then score."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from fractions import Fraction as Q
from hashlib import sha256
from itertools import groupby
from pathlib import Path
from random import Random

from PIL import Image

from inkproof.aperture import aperture_test
from inkproof.aperture_proof import disclose_aperture
from tools.check_aperture import check

PINS = {
    "context/coordinates.jsonl": "934ddca7151c4c789e82a9ce5b3c4fc4fd1376bf84340eccbb8bd656bb2e026b",
    "fields.jsonl": "56d36b199274e6500589cae50955e95389e0d09302cdcdc64eadc685770d4090",
    "ctc.jsonl": "8ffc042f4161e32a60f9ef18fee9afa85f312e50347eb747130fcb117a285392",
    "wider/ctc.jsonl": "5c32445260f8a3c2ae891d61d70fa451f25c6c61146dbc102895451fa667eb95",
    "../../gazette-confirm/sealed/labels.jsonl": "d57f9c206ef55388a524f39fb2d3f44217ff6f6e3eb6937a9109038b5105b1a9",
}
OBJECTIVES = ("error", "short", "clip_error", "repair", "harm", "clip")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def lines(data, name):
    raw = (data / name).read_bytes()
    require(sha256(raw).hexdigest() == PINS[name], "Unexpected " + name)
    return [json.loads(x) for x in raw.splitlines()]


def save(path, x):
    raw = (
        x
        if type(x) is bytes
        else (json.dumps(x, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode()
    )
    if path.exists():
        require(path.read_bytes() == raw, "Different output " + path.name)
    else:
        with path.open("xb") as f:
            f.write(raw)


def geometry(gray, w, inner, out, key):
    result = aperture_test(gray, inner, width=w)
    a, _, b, h = inner
    require(
        result["distance"] is not None and None not in result["edges"].values(),
        "Implementation expects both sides on all development fields",
    )
    ink = result["levels"][0]
    columns = [sum(c <= ink for c in gray[x::w]) for x in range(a, b)]
    occupied = [i for i, n in enumerate(columns) if n]
    require(occupied, "Empty crop")
    contact = max(columns[0], columns[-1])
    seam = max(
        sum(u <= ink and v <= ink for u, v in zip(gray[x - 1 :: w], gray[x::w], strict=True))
        for x in [a, b]
    )
    scores = {
        "edge": Q(contact, h),
        "seam": Q(seam, h),
        "margin": -Q(min(occupied[0], b - a - 1 - occupied[-1]), h),
        "offset": abs(Q(sum(occupied), len(occupied)) - Q(b - a - 1, 2)) / (b - a),
        "boundary": Q(result["distance"], h),
    }
    proofs = {}
    for side, edge in result["edges"].items():
        if edge["distance"] <= result["allowance"]:
            continue
        proof = disclose_aperture(gray, inner, side, width=w)
        attest = check(proof, gray)
        proofs[side] = dict(original=edge["distance"], **attest)
        if out:
            save(out / (key + "-" + side + ".json"), proof)
            save(out / (key + ".gray"), gray)
    for name in ("rule", "sparse", "gap", "unaligned"):
        scores["drop_" + name] = max(
            Q(min(v for k, v in t["costs"].items() if k != name), h)
            for t in result["edges"].values()
        )
    require((scores["boundary"] > Q(1, 10)) == bool(proofs), "Changed alert threshold")
    return scores, proofs


def join(data, out):
    results = []
    coords = lines(data, "context/coordinates.jsonl")
    for c in coords:
        path = data / "context" / "images" / (c["id"] + ".png")
        require(sha256(path.read_bytes()).hexdigest() == c["sha256"], "Context mismatch")
        with Image.open(path) as im:
            require(im.mode == "L", "Expected grayscale")
            pixels = im.tobytes()
            scores, proofs = geometry(pixels, im.width, c["inner"], out, c["id"])
            results.append((scores, proofs, sha256(im.crop(c["inner"]).tobytes()).hexdigest()))
    rows = []
    for c, (scores, proofs, digest), f, o, n, ref in zip(
        coords, results, *(lines(data, k) for k in tuple(PINS)[1:]), strict=True
    ):
        require(c["id"] == f["id"] == o["id"] == n["id"] == ref["id"], "Different position")
        require(
            c["sha256"] == n["image_sha256"]
            and digest == ref["pixels_sha256"]
            and o["image_sha256"] == ref["png_sha256"],
            "Changed source",
        )
        old = o["greedy"]
        before, after, target = old["text"].strip(), n["greedy"]["text"].strip(), ref["label"]
        require(old["text"] == f["greedy"] and target == f["label"], "Text mismatch")
        scores["mean_pp"] = 1 - Q(str(old["confidence"]))
        scores["min_pp"] = 1 - Q(str(min(old["glyph_scores"], default=0)))
        scores["union"] = max(10 * scores["boundary"], 20 * scores["mean_pp"])
        error = target != before
        clip = "c" in ref["flags"]
        short = bool(error and before and (target.startswith(before) or target.endswith(before)))
        rows.append(
            dict(
                id=f["id"],
                scan=f["scan"],
                scores=scores,
                edges=proofs,
                error=error,
                short=short,
                clip=clip,
                clip_error=clip and error,
                repair=error and after == target,
                harm=not error and after != target,
                changed=before != after,
            )
        )
    require(len(rows) == len({r["id"] for r in rows}) == 600, "Roster changed")
    return rows


def counts(rows):
    return dict(
        n=len(rows), **{name: sum(r[name] for r in rows) for name in (*OBJECTIVES, "changed")}
    )


def summarize(rows, name, threshold):
    ranked = sorted(rows, key=lambda r: r["scores"][name], reverse=True)
    groups = [list(g) for _, g in groupby(ranked, key=lambda r: r["scores"][name])]
    ap = Counter()
    n = 0
    positives = Counter()
    for group in groups:
        n += len(group)
        for key in OBJECTIVES:
            newly = sum(r[key] for r in group)
            positives[key] += newly
            ap[key] += Q(newly * positives[key], n)
    selected = [r for r in ranked if r["scores"][name] > threshold]
    out = counts(selected)
    out["false_alarms"] = out["n"] - out["error"]
    out["ap"] = {
        k: round(float(ap[k] / positives[k]), 6) if positives[k] else None for k in OBJECTIVES
    }
    out["at_review_cost"] = {str(k): workload(groups, k) for k in (12, 30, 60)}
    return out


def workload(groups, cap):
    """Bounds from arbitrary tie choices at a fixed manual queue size."""
    low = high = 0
    for g in groups:
        k = min(cap, len(g))
        positives = sum(row["error"] for row in g)
        low += max(0, k + positives - len(g))
        high += min(k, positives)
        cap -= k
        if cap == 0:
            break
    return [low, high]


def sensitivity(rows):
    """Whole-scan resampling. Treat the repeated AP values only as sensitivity."""
    scans = sorted({r["scan"] for r in rows})
    by_scan = [scans.index(r["scan"]) for r in rows]
    warned = [i for i, r in enumerate(rows) if r["edges"]]
    seed = 20261220
    rng = Random(seed)
    groups = {}
    for name in ("boundary", "mean_pp", "union"):

        def value(i, key=name):
            return rows[i]["scores"][key]

        order = sorted(range(len(rows)), key=value, reverse=True)
        groups[name] = [list(g) for _, g in groupby(order, key=value)]

    def ap(order, weights):
        t = n = 0
        acc = 0.0
        for g in order:
            hits = 0
            for index in g:
                weight = weights[by_scan[index]]
                n += weight
                hits += weight * rows[index]["error"]
            t += hits
            if hits:
                acc += hits * t / n
        return acc / t if t else None

    delta = []
    boundary = []
    fixes = []
    trials = 2000
    for _ in range(trials):
        mult = [0] * len(scans)
        for _ in scans:
            mult[rng.randrange(len(scans))] += 1
        a, b, c = (ap(g, mult) for g in groups.values())
        if b is not None:
            delta.append(c - b)
            boundary.append(a)
        fixes.append(sum(mult[by_scan[i]] * rows[i]["repair"] for i in warned))

    def central(xs):
        order = sorted(xs)
        return [round(order[int(t * (len(xs) - 1) + 0.5)], 6) for t in (0.025, 0.975)]

    return dict(
        seed=seed,
        trials=trials,
        defined=len(delta),
        boundary_ap=central(boundary),
        union_minus_pp=central(delta),
        no_repairs=fixes.count(0),
    )


def study(data, out):
    rows = join(data, out)
    cut = {
        "edge": 0,
        "seam": 0,
        "margin": -Q(1, 20),
        "offset": Q(3, 20),
        "mean_pp": Q(1, 20),
        "min_pp": Q(1, 10),
        "union": 1,
    }
    methods = {name: summarize(rows, name, cut.get(name, Q(1, 10))) for name in rows[0]["scores"]}
    warned = [r for r in rows if r["edges"]]

    def omit(scan):
        rest = [r for r in rows if r["scan"] != scan]
        return {
            "all": counts(rest),
            "warned": counts([r for r in rest if r["edges"]]),
            "ap": {
                key: summarize(rest, key, 0)["ap"]["error"]
                for key in ("boundary", "mean_pp", "union")
            },
        }

    info = dict(
        all=counts(rows),
        methods=methods,
        warnings=[{k: v for k, v in row.items() if k != "scores"} for row in warned],
        allowance_percent={
            str(k): counts([r for r in rows if r["scores"]["boundary"] > Q(k, 100)])
            for k in [0, 5, 10, 15, 20, 25]
        },
        resample=sensitivity(rows),
        omit_scan={s: omit(s) for s in sorted({r["scan"] for r in rows})},
    )
    if out:
        save(out / "metrics.json", info)
    print("All", info["all"])
    for key, entry in methods.items():
        print(
            key,
            *(
                entry[k]
                for k in ("n", "error", "false_alarms", "short", "clip_error", "repair", "harm")
            ),
            entry["ap"]["error"],
        )
    print(
        "Net literal repairs if every proposed expansion were used",
        methods["boundary"]["repair"] - methods["boundary"]["harm"],
    )
    print("Number of independently checked disclosures", sum(len(r["edges"]) for r in warned))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("benchmarks/results/attribution"))
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    study(args.data, args.out)
