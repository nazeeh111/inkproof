"""Score the frozen Gazette comparison without modifying any source labels."""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np

from .predict import INPUT_SHA, ROOT, check, encode

DATA = ROOT / "benchmarks/gazette"
OUT = ROOT / "benchmarks/results/separator"
REF = "89b84b6451f4b7af68007fe2551ab63708d1abaa7fee1e88c6ddf9ea2fafb4c0"
PRED = "3497eb4ed31028bfd81dc198e04cc6ce9eb6a5194565cf5aba37c5b6caf1ab66"
BASE = ("projection", "clean", "connected")
PRIMARY = "margin"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def rows(path):
    return list(map(json.loads, path.read_bytes().splitlines()))


def slot(value, n):
    value = value.strip()
    if re.fullmatch(r"[0-9]+", value) and len(value) == n:
        return 0
    hit = re.fullmatch(r"([0-9]+)[.,·]([0-9]+)", value)
    return len(hit[1]) if hit and len(value) == n + 1 else None


def bind(out=OUT, *, geometry=None):
    check()
    path = out / "PREDICTIONS.sha256"
    require(digest(path) == PRED, "Changed prediction seal")
    for line in path.read_text().splitlines():
        fingerprint, f = line.split("  ")
        require(digest(out / f) == fingerprint, "Changed " + f)
    source = DATA / "blind/inputs.jsonl"
    reference = DATA / "sealed/labels.jsonl"
    require(digest(source) == INPUT_SHA and digest(reference) == REF, "Changed input or reference")
    truth = rows(reference)
    keys = {r["id"]: r for r in truth}
    require(len(keys) == len(truth) == 504, "Missing references")
    result = []
    orders = [
        rows(f)
        for f in (
            source,
            out / "coordinates.jsonl",
            out / "geometry.jsonl",
            out / "ctc.jsonl",
            out / "tesseract.jsonl",
            out / "edge.jsonl",
        )
    ]
    live = rows(geometry) if geometry else orders[2]
    for rec, coord, geo, ctc, tess, edge, rep in zip(*orders, live, strict=True):
        key = rec["id"]
        r = keys.pop(key)
        n = r["n_digits"]
        image = DATA / "blind" / rec["image"]
        require(
            all(d["id"] == key for d in (coord, geo, ctc, tess, edge, rep)), "Mismatched record"
        )
        require(
            digest(image)
            == r["blind_png_sha256"]
            == coord["sha256"]
            == geo["image_sha256"]
            == ctc["image_sha256"]
            == tess["sha256"]
            == edge["sha256"],
            "Mismatched crop digest",
        )
        require(
            n == rec["n_digits"] == geo["n_digits"] == ctc["n_digits"]
            and slot(r["label"], n) == r["mark"]
            and r["screen"] == "retain",
            "Changed reference",
        )
        require(
            coord["image"] == rec["image"]
            and geo["size"] == [r["width"], r["height"]]
            and coord["words"] == [dict(id="crop", box=[0, 0, *geo["size"]])],
            "Different OCR pixels",
        )
        for record in (rep, geo):
            record.pop("timing", None)
        require(rep == geo, "Geometry replay changed for " + key)
        require(
            len(tess["words"]) == 1
            and tess["words"][0]["id"] == "crop"
            and tess["engine"] == "tesseract",
            "Reader or crop missing",
        )
        words = dict(ppocr=ctc["greedy"]["text"], tesseract=tess["words"][0]["text"])
        pred = {**geo["pred"], "ctc": ctc["slot"], **{k: slot(v, n) for k, v in words.items()}}
        require(all(v is None or type(v) is int and 0 <= v < n for v in pred.values()), "Bad slot")
        result.append(
            dict(
                id=key,
                mark=r["mark"],
                flags=r["flags"],
                scan=r["scan"],
                n=n,
                digits=r["digits"],
                label=r["label"],
                shape=geo["size"],
                box=r["box"],
                pair=r["pair_id"],
                pred=pred,
                runs=geo["geometry"].get("runs", {}),
                edge=edge["status"],
                size_abstain=geo["size_limit"],
                words=words,
                top=ctc["top_mass"],
                log_mass=ctc["log_mass"],
                confidence=dict(
                    ppocr=ctc["greedy"]["confidence"], tesseract=tess["words"][0]["confidence"]
                ),
            )
        )
    require(not keys, "Unmatched labels")
    return result


def counts(group, name):
    good = bad = extra = lost = shift = 0
    for r in group:
        pred = r["pred"][name]
        if pred is not None:
            if pred == r["mark"]:
                good += 1
            else:
                bad += 1
                extra += int(not r["mark"])
                lost += int(not pred)
                shift += int(pred > 0 and r["mark"] > 0)
    return dict(
        total=len(group),
        right=good,
        wrong=bad,
        unresolved=len(group) - good - bad,
        invented=extra,
        omitted=lost,
        misplaced=shift,
        coverage=(good + bad) / len(group) if group else None,
        accuracy=good / len(group) if group else None,
        selective=good / (good + bad) if good + bad else None,
    )


def split(rows, key):
    groups = defaultdict(list)
    for row in rows:
        groups[key(row)].append(row)
    return {k: groups[k] for k in sorted(groups)}


def pair_groups(data):
    pairs = [p for p in split(data, lambda x: x["pair"]).values() if len(p) == 2]
    for a, b in pairs:
        require(
            a["scan"] == b["scan"]
            and a["n"] == b["n"]
            and a["shape"] == b["shape"]
            and bool(a["mark"]) != bool(b["mark"]),
            "Broken pair",
        )
    same = [p for p in pairs if p[0]["digits"] == p[1]["digits"]]
    require((len(pairs), len(same)) == (213, 87), "Pair count changed")
    return {"paired": pairs, "same_digits": same}


def pair_score(group, name):
    total = len(group)
    right = wrong = resolved = 0
    for a, b in group:
        if a["pred"][name] is not None and b["pred"][name] is not None:
            resolved += 1
            x, y = [v["pred"][name] == v["mark"] for v in (a, b)]
            right += int(x and y)
            wrong += int(not (x or y))
    return dict(
        pairs=total,
        both_right=right,
        both_wrong=wrong,
        both_decided=resolved,
        accuracy=right / total if total else None,
    )


def calibration(data):
    bins = [[] for _ in range(10)]
    scores = []
    certain = []
    for r in data:
        name = r["pred"]["ctc"]
        if name is None:
            continue
        top = r["top"]
        logs = r["log_mass"]
        hi = max(v for v in logs if v is not None)
        values = [math.exp(v - hi) if v is not None else 0.0 for v in logs]
        total = math.fsum(values)
        p = [v / total for v in values]
        require(
            len(p) == r["n"] and math.isclose(max(p), top, abs_tol=1e-12) and p[name] == max(p),
            "Inconsistent CTC scores",
        )
        scores.append(math.fsum((q - int(i == r["mark"])) ** 2 for i, q in enumerate(p)))
        bins[min(9, int(top * 10))].append((top, int(r["mark"] == name)))
        if top >= 0.95:
            certain.append(r)
    table = []
    error = 0.0
    for i, group in enumerate(bins):
        n = len(group)
        good = sum(a[1] for a in group)
        conf = math.fsum(a[0] for a in group)
        error += abs(good - conf)
        table.append(
            dict(
                low=i / 10,
                n=n,
                correct=good,
                mean_top=conf / n if n else None,
                accuracy=good / n if n else None,
            )
        )
    return dict(
        n=len(scores),
        abstain=len(data) - len(scores),
        brier=math.fsum(scores) / len(scores),
        ece=error / len(scores),
        bins=table,
        high=counts(certain, "ctc"),
    )


def uncertainty(data, pairs):
    by_scan = split(data, lambda x: x["scan"])
    n = len(by_scan)
    draw = np.random.default_rng(8893).integers(n, size=(4000, n))
    weights = np.stack([(draw == i).sum(1) for i in range(n)], axis=1)
    denom = weights @ np.array(list(map(len, by_scan.values())))
    good = {}
    intervals = {}

    def band(x):
        return np.quantile(x, [0.025, 0.975]).tolist()

    for name in data[0]["pred"]:
        totals = np.array(
            [[m["right"], m["wrong"]] for s in by_scan.values() if (m := counts(s, name))]
        )
        right, wrong = (weights @ totals).T
        use = right + wrong > 0
        good[name] = right / denom
        intervals[name] = dict(
            accuracy=band(good[name]),
            coverage=band((right + wrong) / denom),
            selective_draws=int(use.sum()),
            selective=band(right[use] / (right + wrong)[use]) if use.any() else None,
        )
    simple = np.maximum.reduce([good[k] for k in BASE])
    omit = {}
    for key in by_scan:
        keep = [r for r in data if r["scan"] != key]
        omit[key] = dict(
            fields={m: counts(keep, m) for m in (PRIMARY, "ctc", *BASE)},
            **{
                k: {
                    m: pair_score([p for p in g if not any(i["scan"] == key for i in p)], m)
                    for m in (PRIMARY, "ctc")
                }
                for k, g in pairs.items()
            },
        )
    return dict(
        clusters=n,
        intervals=intervals,
        omitting=omit,
        difference_ctc=band(good[PRIMARY] - good["ctc"]),
        difference_simple=band(good[PRIMARY] - simple),
    )


def describe(data):
    methods = sorted(data[0]["pred"])
    all_methods = {k: counts(data, k) for k in methods}
    diagnostics = {}
    for axis in ("flags", "scan", "n", "mark", "presence"):
        diagnostics[axis] = {}
        groups = split(
            data, lambda v, axis=axis: int(bool(v["mark"])) if axis == "presence" else v[axis]
        )
        for key, sample in groups.items():
            diagnostics[axis][str(key)] = dict(
                fields=len(sample),
                edge=sum(r["edge"] == "forced" for r in sample),
                runs=[sum(r["runs"].get(str(i)) is not None for r in sample) for i in range(3)],
                methods={
                    k: [(m := counts(sample, k))["right"], m["wrong"], m["unresolved"]]
                    for k in methods
                },
            )
    pairs = pair_groups(data)
    comparison = {}
    for key, group in pairs.items():
        sample = [v for p in group for v in p]
        by_method = {m: pair_score(group, m) for m in methods}
        comparison[key] = dict(
            pairs=len(group),
            distinct_strings=len({r["digits"] for r in sample}),
            same_spread=sum(a["scan"] == b["scan"] for a, b in group),
            scans=len({r["scan"] for r in sample}),
            both=by_method,
            fields={m: counts(sample, m) for m in methods},
        )
    intervals = uncertainty(data, pairs)
    shapes = split(data, lambda r: (*r["shape"], r["n"]))
    ceiling = sum(max(Counter(r["mark"] for r in rows).values()) for rows in shapes.values())
    m = all_methods[PRIMARY]
    targets = dict(
        total=m["accuracy"] >= 0.90,
        selective=m["selective"] >= 0.98,
        classes=all(
            t["methods"][PRIMARY][0] >= 0.8 * t["fields"] for t in diagnostics["presence"].values()
        ),
        **{k: sub["both"][PRIMARY]["accuracy"] >= 0.75 for k, sub in comparison.items()},
    )
    readers = {}
    for reader in ("ppocr", "tesseract"):
        valid = sum(r["words"][reader].strip() == r["label"] for r in data)
        norm = sum(
            re.sub("[.,·]", "·", r["words"][reader].strip()) == re.sub("[.,·]", "·", r["label"])
            for r in data
        )
        readers[reader] = dict(exact=valid, normalized=norm)
    return dict(
        methods=all_methods,
        subsets=diagnostics,
        comparison=comparison,
        uncertainty=intervals,
        tests=targets,
        passed=all(targets.values()),
        readers=readers,
        calibration=calibration(data),
        advantage_ctc=(
            m["accuracy"] - all_methods["ctc"]["accuracy"] >= 0.05
            and intervals["difference_ctc"][0] > 0
        ),
        size_abstain=sum(r["size_abstain"] for r in data),
        shape_ceiling=ceiling,
        shapes=len(shapes),
        edge=dict(
            forced=sum(r["edge"] == "forced" for r in data),
            outcomes=dict(Counter(r["edge"] for r in data)),
        ),
    )


def publish(name, text):
    path = OUT / name
    if path.exists():
        require(path.read_text() == text, "Different output " + name)
    else:
        path.write_text(text)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--geometry", type=Path, help="Check a fresh blind geometry ledger")
    p = ap.parse_args()
    data = bind(geometry=p.geometry)
    metrics = describe(data)
    publish("metrics.json", json.dumps(metrics, sort_keys=True, indent=2, allow_nan=False) + "\n")
    publish("fields.jsonl", "".join(encode(r) + "\n" for r in data))
    print("Targets", metrics["tests"])
    for k in (PRIMARY, "ctc", "ppocr", "tesseract", *BASE):
        print(k, metrics["methods"][k])
    for k in ("ctc", "pattern"):
        print(k, "disagreements", [r["id"] for r in data if r["pred"][k] not in (None, r["mark"])])


if __name__ == "__main__":
    main()
