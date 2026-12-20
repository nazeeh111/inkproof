"""Independent audit of the locked Gazette attribution comparison.

Run with assertions enabled and Python 3.10+, Pillow and NumPy:
python -B independent.py /absolute/path/to/inkproof [--originals /path/to/cache]
No application, scorer or sampling code is imported.
"""

import argparse
import csv
import gzip
import hashlib
import hmac
import json
import re
from collections import Counter
from fractions import Fraction as Q
from pathlib import Path

import numpy as np
from PIL import Image


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def rows(p):
    return list(map(json.loads, p.read_bytes().splitlines()))


def parse(s, n):
    m = re.fullmatch(r"([0-9]+)(?:[,.·]([0-9]+))?", s.strip())
    if m and len(m[1]) + len(m[2] or "") == n:
        return len(m[1]) if m[2] else -1
    return None


def bind(repo, originals=None):
    root = repo / "benchmarks"
    panel = root / "gazette-confirm"
    seal = panel / "sealed"
    results = root / "results/attribution"
    reg = root / "attribution"

    def check(p, digest):
        assert sha(p) == digest, p

    check(
        results / "PREDICTIONS.sha256",
        "c3d25bd4870dee45c5b730da2da17e807b12eb34ce8631e048535bfa55777b72",
    )
    check(
        reg / "lock.json",
        "033678a5ab78113cdb56952fef37045f5a617105ce8cb3b4ea0521aa45cf4b49",
    )
    check(
        panel / "INVENTORY.sha256",
        "cbe7b51f136b2cd66cc852dc3969c29bb0851e63a2c51bdc64a55c3e47fcfbe6",
    )
    check(
        seal / "labels.jsonl",
        "d57f9c206ef55388a524f39fb2d3f44217ff6f6e3eb6937a9109038b5105b1a9",
    )
    check(
        panel / "blind/inputs.jsonl",
        "03eafd365459d8e8646507ca8a0161062895934096a023d249ff8bc24c8ec614",
    )
    for f, h in json.loads((reg / "lock.json").read_text()).items():
        check(repo / f, h)
    for f, h in json.loads((seal / "prior_digests.json").read_text()).items():
        check(root / "gazette" / f, h)
    for f in ("BEFORE_SAMPLE.sha256", "PROTOCOL.md"):
        assert (reg / f).read_bytes() == (panel / f).read_bytes()
    for p in [results / "PREDICTIONS.sha256", *panel.glob("*.sha256")]:
        for line in p.read_text().splitlines():
            h, f = line.split("  ")
            check(p.parent / f, h)

    # Reconstruct the eligible set directly from the earlier human-labeled census.
    primary = rows(root / "gazette/source_audit/draw.jsonl")
    old = {r["key"] for r in primary}
    available = {r["scan"]: r for r in json.loads((seal / "originals.json").read_bytes())["scans"]}
    seen = {r["scan"] for r in primary}
    assert len(old) == 600 and seen == set(available)
    labels = rows(seal / "labels.jsonl")
    indexed = {r["key"]: r for r in labels}
    assert len(indexed) == len(labels) == 600
    with gzip.open(seal / "frame.tsv.gz", "rt") as f:
        frame = {r["key"]: r for r in csv.DictReader(f, delimiter="\t")}
    cells = {
        r["key"]: r
        for r in rows(root / "gazette/source_audit/cells.jsonl")
        if r["reason"] in ("cap", "drawn")
    }
    assert set(frame) == set(cells) and len(cells) == 6554
    pool = []
    for k, cell in cells.items():
        scan = cell["scan"]
        assert scan != "1914_145_0673"
        x, y, r, b = cell["box"]
        assert list(map(int, frame[k]["box"].split(","))) == [x, y, r, b]
        hit = any(
            v["scan"] == scan
            and x < v["box"][2]
            and v["box"][0] < r
            and y < v["box"][3]
            and v["box"][1] < b
            for v in primary
        )
        status = (
            "earlier_draw"
            if k in old
            else "earlier_intersection"
            if hit
            else "scan_unavailable"
            if scan not in available
            else None
        )
        if status is None:
            pool.append(k)
            assert frame[k]["status"] in {"not_drawn", "sample"} and frame[k]["stratum"] == "seen"
            assert Q(int(frame[k]["pi_num"]), int(frame[k]["pi_den"])) == Q(600, 2273)
        else:
            assert frame[k]["status"] == status and int(frame[k]["pi_num"]) == 0
    assert len(pool) == 2273
    seed = bytes.fromhex((seal / "seed.hex").read_text())

    def tag(message):
        return hmac.digest(seed, message.encode("ascii"), "sha256")

    original_pool = pool.copy()
    pool.sort()
    for ix in range(600):
        size = len(pool) - ix
        nb = 0
        while True:
            d = int.from_bytes(tag(f"selection:seen|{ix}:{nb}"), "big")
            if d < (2**256 // size) * size:
                break
            nb += 1
        j = ix + d % size
        pool[ix], pool[j] = pool[j], pool[ix]
    assert (
        set(pool[:600]) == set(indexed) == {k for k, r in frame.items() if r["status"] == "sample"}
    )
    readings = [
        word for p in sorted((seal / "readings").glob("*.txt")) for word in p.read_text().split()
    ]
    for ix, (k, word) in enumerate(
        zip(sorted(indexed, key=lambda k: tag("visual|" + k)), readings, strict=True)
    ):
        r = indexed[k]
        assert (r["sheet"], r["slot"]) == (1 + ix // 30, 1 + ix % 30)
        assert (r["observation"], r["flags"]) == (
            word.partition("/")[0],
            word.partition("/")[2],
        )
        clean = not (set(r["flags"]) - set("re")) and re.sub(
            "[,·]", ".", r["observation"]
        ) == re.sub("[,·]", ".", r["label"])
        assert clean == r["screened"]
        assert tag("anonymous|" + k).hex()[:32] == frame[k]["id"] == r["id"]
        assert r["weight_num"] == r["pi_den"] == len(pool)
        assert r["weight_den"] == r["pi_num"] == 600
        assert all(
            r[f] == cells[k][f]
            for f in (
                "label",
                "digits",
                "n_digits",
                "mark",
                "box",
                "scan",
                "line_extrema",
            )
        )
        assert available[r["scan"]]["sha256"] == r["scan_sha256"]
        assert (
            r["label"].replace(r["symbol"], "") == r["digits"] and len(r["digits"]) == r["n_digits"]
        )
        assert parse(r["label"], r["n_digits"]) == (r["mark"] or -1)

    # Use -1 for absence, 0 for leading (always wrong here), positive internal slots otherwise.
    def lookup(p):
        z = rows(p)
        assert len(z) == len({r["id"] for r in z}) == 600
        return z

    sources = lookup(panel / "blind/inputs.jsonl")
    geom = lookup(results / "geometry.jsonl")
    ctc = lookup(results / "ctc.jsonl")
    for r, b, g, v in zip(labels, sources, geom, ctc, strict=True):
        assert set(b) == {"id", "image", "n_digits"}
        assert r["id"] == b["id"] == g["id"] == v["id"]
        n = r["n_digits"]
        assert n == b["n_digits"] == g["n_digits"] == v["n_digits"]
        assert b["image"] == r["image"] == "images/" + r["id"] + ".png"
        p = panel / "blind" / b["image"]
        assert sha(p) == r["png_sha256"] == g["image_sha256"] == v["image_sha256"]
        with Image.open(p) as im:
            assert im.mode == "L" and list(im.size) == g["size"] == [
                r["width"],
                r["height"],
            ]
            assert hashlib.sha256(im.tobytes()).hexdigest() == r["pixels_sha256"]
        pred = g["pred"].copy()
        full = g.get("compatible", [])
        possible = g.get("possible", [])
        clear = g.get("released", [])
        assert set(clear) | set(full) <= set(possible)
        assert pred["raw"] == (full[0] if len(full) == 1 else None)
        assert pred["ownership"] == (full[0] if full and clear and len(possible) == 1 else None)
        for method, choice in pred.items():
            assert choice is None or (type(choice) is int and -1 <= choice < n)
            assert method in {"raw", "ownership"} or choice != 0
            if method in {"margin", "thin", "clip", "outer"}:
                row = g.get("heuristic", {}).get("fit", {}).get(method)
                assert (choice is None) == (row is None or row[1] < 2)
        scores = v["log_mass"]
        assert len(scores) == n
        if None not in scores and scores.count(max(scores)) == 1:
            assert v["slot"] == scores.index(max(scores))
        pred["ctc"] = -1 if v["slot"] == 0 else v["slot"]
        pred["greedy"] = parse(v["greedy"]["text"], n)
        r.update(
            pred=pred,
            truth=r["mark"] or -1,
            top=v["top_mass"],
            native=v["greedy"]["text"],
        )
    if originals:
        for scan in sorted(seen):
            p = originals / (scan + ".jpg")
            assert sha(p) == available[scan]["sha256"]
            with Image.open(p) as image:
                for r in labels:
                    if r["scan"] == scan:
                        assert (
                            hashlib.sha256(image.crop(r["box"]).convert("L").tobytes()).hexdigest()
                            == r["pixels_sha256"]
                        )
    print(
        "Frame",
        dict(Counter(r["status"] for r in frame.values())),
        "covered slots",
        dict(Counter(cells[k]["mark"] for k in original_pool)),
    )
    print(
        "Single stratum, identical weighted rates. Pi and joint Pi:",
        Q(600, 2273),
        Q(600 * 599, 2273 * 2272),
    )
    return labels


def metrics(data):
    names = list(data[0]["pred"])
    scores = {}
    for name in names:
        c = Counter()
        for r in data:
            p = r["pred"][name]
            z = r["truth"]
            key = "marked" if z > 0 else "plain"
            c[key] += 1
            if p is None:
                c["unresolved"] += 1
            elif z == p:
                c["right_" + key] += 1
                c["right"] += 1
            else:
                c["invented" if z == -1 else "omitted" if p == -1 else "moved"] += 1
                c["leading"] += int(p == 0)
                c["wrong"] += 1
        assert c["right"] + c["wrong"] + c["unresolved"] == len(data)
        scores[name] = c
    return scores


def gates(data, s):
    a, b, t, m = s["raw"], s["ownership"], s["thin"], s["margin"]
    tests = {
        "primary_evaluable": len(data) >= 300 and a["wrong"] >= 10,
        "retain": 10 * b["right"] >= 7 * a["right"],
        "remove": 5 * b["wrong"] <= a["wrong"],
        "selective": b["right"] >= 99 * b["wrong"] and b["right"] > 0,
        "coverage": 20 * (b["right"] + b["wrong"]) >= 3 * len(data),
        "ten_each": min(b["right_plain"], b["right_marked"]) >= 10,
    }
    heur = {
        "gain": 20 * (t["right"] - m["right"]) >= len(data),
        "exact": 10 * t["right"] >= 9 * len(data),
        "selective": t["right"] >= 49 * t["wrong"] and t["right"] > 0,
        "classes": all(5 * t["right_" + k] >= 4 * t[k] for k in ["marked", "plain"]),
    }
    return [tests, heur]


def print_summary(data):
    print("Fields", len(data), "scan counts", Counter(r["scan"] for r in data))
    s = metrics(data)
    for k, v in s.items():
        print(k, dict(v))
    for tests in gates(data, s):
        print("PASS" if all(tests.values()) else "FAIL", tests)
    for r in data:
        if r["pred"]["ownership"] not in (r["truth"], None):
            print(
                "Bad owner",
                r["id"],
                r["label"],
                r["observation"],
                r["flags"],
                r["pred"],
                r["scan"],
            )
    return s


def sensitivity(data):
    # Every unit has the same inclusion probability. Resample whole scans.
    scans = sorted({r["scan"] for r in data})
    n = len(scans)
    z = []
    for name in scans:
        group = [r for r in data if r["scan"] == name]
        s = metrics(group)
        r, o, b, m, c = (s[k] for k in ("raw", "ownership", "thin", "margin", "ctc"))
        z.append(
            [
                len(group),
                r["right"],
                r["wrong"],
                o["right"],
                o["wrong"],
                o["right_marked"],
                o["right_plain"],
                b["right"],
                b["wrong"],
                m["right"],
                c["right"],
                b["marked"],
                b["right_marked"],
                b["right_plain"],
            ]
        )
    z = np.asarray(z, dtype=float)
    draws = np.random.default_rng(5781).integers(n, size=(4000, n))
    for label, t in (
        ("LOO", np.sum(z, axis=0) - z),
        ("bootstrap", z[draws].sum(axis=1)),
    ):
        size, rr, rw, good, bad, marks, ints, thin, tw, base, pp, marked, tm, ti = t.T
        with np.errstate(divide="ignore", invalid="ignore"):
            stats = {
                "retention": good / rr,
                "removal": (rw - bad) / rw,
                "selective": good / (good + bad),
                "coverage": (good + bad) / size,
                "marked": marks,
                "plain": ints,
                "gain": (thin - base) / size,
                "thin": thin / size,
                "thin_sel": thin / (thin + tw),
                "thin_mark": tm / marked,
                "thin_plain": ti / (size - marked),
                "pp": pp / size,
                "thin_minus_pp": (thin - pp) / size,
            }
        for name, y in stats.items():
            x = y[np.isfinite(y)]
            low, high = np.quantile(x, [0, 1] if label == "LOO" else [0.025, 0.975])
            print(f"{label:9s} {name:15s} {len(x):4d}: {low:.6f} {high:.6f}")


def diagnose(data):
    groups = ("scan", "n_digits", "mark", "flags", "screen")
    for key in groups:
        print(key, "N raw+ raw- kept+ kept- marked+ thin+ thin- ctc+ ctc-")
        for value in sorted({r[key] for r in data}):
            subset = [r for r in data if r[key] == value]
            s = metrics(subset)
            print(
                repr(value),
                len(subset),
                *(
                    s[k][j]
                    for k, j in (
                        ("raw", "right"),
                        ("raw", "wrong"),
                        ("ownership", "right"),
                        ("ownership", "wrong"),
                        ("ownership", "right_marked"),
                        ("thin", "right"),
                        ("thin", "wrong"),
                        ("ctc", "right"),
                        ("ctc", "wrong"),
                    )
                ),
            )
    for k in ("ownership", "thin", "raw", "ctc"):
        rejected_pp = [
            r
            for r in data
            if r["pred"][k] not in (None, r["truth"]) and r["pred"]["ctc"] == r["truth"]
        ]
        saved_pp = [
            r
            for r in data
            if r["pred"][k] == r["truth"] and r["pred"]["ctc"] not in (None, r["truth"])
        ]
        print(
            k,
            "wrong where CTC right",
            len(rejected_pp),
            "right where CTC wrong",
            len(saved_pp),
        )


def additional(data):
    misplaced = []
    for r in data:
        z = r["native"].strip()
        if r["pred"]["greedy"] == r["truth"] and r["digits"] != re.sub("[.,·]", "", z):
            misplaced.append((r["id"], r["label"], z, r["flags"], r["pred"]["ownership"]))
    print("Greedy exact string", sum(r["native"].strip() == r["label"] for r in data))
    print(
        "Greedy after folding marks",
        sum(
            re.sub("[.,·]", ".", r["native"].strip()) == re.sub("[.,·]", ".", r["label"])
            for r in data
        ),
    )
    print(
        "Greedy right site but wrong digits",
        len(misplaced),
        "of which owner decided",
        len([r for r in misplaced if r[-1] is not None]),
    )
    for r in misplaced:
        if r[-1] is not None:
            print("Owner and greedy agree on position but not reference digits", r)

    clip = [r for r in data if "c" in r["flags"]]
    print(
        "Clip flags",
        len(clip),
        "of which thin incorrect",
        metrics(clip)["thin"]["wrong"],
    )
    print("Unique raw crops", len({r["pixels_sha256"] for r in data}))

    def overlap(a, b):
        return (
            a["scan"] == b["scan"]
            and max(a["box"][0], b["box"][0]) < min(a["box"][2], b["box"][2])
            and max(a["box"][1], b["box"][1]) < min(a["box"][3], b["box"][3])
        )

    pairs = [(a["id"], b["id"]) for i, a in enumerate(data) for b in data[:i] if overlap(a, b)]
    print(
        "New positive-area intersections",
        len(pairs),
        "touching",
        len({key for pair in pairs for key in pair}),
    )
    for r in data:
        if r["pred"]["ctc"] != r["truth"]:
            print(
                "Conditional PP wrong",
                r["id"],
                r["label"],
                r["native"],
                r["observation"],
                r["top"],
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("repo", type=Path)
    p.add_argument("--originals", type=Path)
    args = p.parse_args()
    if not __debug__:
        raise RuntimeError("Assertions required")
    all_data = bind(args.repo, args.originals)
    print("Full")
    print_summary(all_data)
    print("Screened only")
    print_summary([r for r in all_data if r["screened"]])

    sensitivity(all_data)
    diagnose(all_data)

    additional(all_data)
