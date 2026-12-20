"""Evaluate blind script predictions once the entire prediction ledger is fixed."""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import numpy as np

from .predict import CLASSES, HERE, check

PROPOSED = "order"
SIMPLE = ["box", "centroid", "bottom", "midpoint"]
METHODS = [PROPOSED, "layout", "thresholds", "nominal", "edits", *SIMPLE]


def require(test, msg):
    if not test:
        raise ValueError(msg)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def read(p):
    return list(map(json.loads, p.read_bytes().splitlines()))


def bind(source, results, *, replica=False):
    check()
    for name, h in json.loads((HERE / "inputs.json").read_bytes()).items():
        require(digest(source / name) == h, "Wrong source " + name)
    for line in (HERE / "PREDICTIONS.sha256").read_text().splitlines():
        h, name = line.split("  ")
        if replica and name == "runtime.json":
            continue
        require(digest(results / name) == h, "Different predictions " + name)
    truth = read(source / "reference.jsonl")
    common = {}
    for site in truth:
        k = site["id"]
        require(k not in common and site["position"] in CLASSES, "Invalid key")
        common[k] = site
    files = {r["id"]: r["png"] for r in read(source / "images.jsonl")}
    require(set(files) == set(common), "Different input panel")
    for track in ("blind", "native"):
        seen = set()
        for ref, r in zip(
            read(source / f"{track}.jsonl"), read(results / f"{track}.jsonl"), strict=True
        ):
            k = r["id"]
            require(k == ref["id"] and k not in seen and ref["boxes"] == r["boxes"], "Unbound crop")
            require(
                files[k] == r["sha256"] == digest(source / "images" / (k + ".png")), "Unbound PNG"
            )
            pred = r["predictions"]
            require(
                set(pred) == set(METHODS) and all(v in (*CLASSES, None) for v in pred.values()),
                "Missing or invalid decision",
            )
            common[k][track] = pred
            common[k][track + "_boxes"] = ref["boxes"]
            seen.add(k)
        require(seen == set(common), "Missing prediction")
    triples = defaultdict(list)
    extra = []
    for r in truth:
        if r["arm"] == "matched":
            triples[r["set"]].append(r)
        else:
            require(r["arm"] == "power10" and r["position"] == "super", "Unknown supplemental arm")
            extra.append(r)
    for triple in triples.values():
        require(len(triple) == 3 and {r["position"] for r in triple} == set(CLASSES), "Bad triple")
        for k in ("family", "operand", "blind_boxes"):
            require(all(r[k] == triple[0][k] for r in triple), "Unmatched " + k)
    return [triples[k] for k in sorted(triples)], extra


def ratio(i, n):
    return i / n if n else None


def single(rows, track, method):
    matrix = {name: Counter() for name in CLASSES}
    for r in rows:
        matrix[r["position"]][r[track][method] or "abstain"] += 1
    n = len(rows)
    exact = sum(matrix[p][p] for p in matrix)
    undecided = sum(v["abstain"] for v in matrix.values())
    bad = n - exact - undecided
    # Three distinct local claims are tested per item. A predicted position
    # supports one and conflicts with the other two. Abstention withholds all.
    return dict(
        n=n,
        correct=exact,
        wrong=bad,
        abstain=undecided,
        coverage=ratio(n - undecided, n),
        accuracy=ratio(exact, n),
        selective_accuracy=ratio(exact, n - undecided),
        matrix=matrix,
        false_support=bad,
        true_support=exact,
        false_flags=bad,
        true_flags=2 * exact + bad,
        flattened=matrix["super"]["baseline"] + matrix["sub"]["baseline"],
        invented=matrix["baseline"]["super"] + matrix["baseline"]["sub"],
        per_class={k: ratio(matrix[k][k], sum(matrix[k].values())) for k in CLASSES},
    )


def score(rows, track):
    return {name: single(rows, track, name) for name in METHODS}


def triple_results(groups, track):
    data = score([r for t in groups for r in t], track)
    for name, v in data.items():
        v["complete"] = sum(all(r[track][name] == r["position"] for r in g) for g in groups)
    return data


def sensitivity(groups, track):
    n = len(groups)
    rng = np.random.default_rng(854)
    draw = rng.multinomial(n, [1 / n] * n, 4000)
    methods = [PROPOSED, "layout", *SIMPLE]
    pts = np.array(
        [[sum(r[track][m] == r["position"] for r in g) for m in methods] for g in groups]
    )
    correct = draw @ pts
    proposed = correct[:, 0]
    return {
        key: np.quantile(value / (3 * n), [0.025, 0.975]).tolist()
        for key, value in dict(
            accuracy=proposed,
            delta_layout=proposed - correct[:, 1],
            delta_best=proposed - correct[:, 2:].max(1),
        ).items()
    }


def report(groups, powers, track):
    families = sorted({g[0]["family"] for g in groups})
    scores = triple_results(groups, track)
    s = scores[PROPOSED]
    n = len(groups)
    main = "unevaluable"
    if n >= 20 and len(families) >= 2:
        main = (
            "met"
            if (
                10 * s["correct"] >= 27 * n
                and 100 * s["correct"] >= 98 * (3 * n - s["abstain"])
                and 4 * s["complete"] >= 3 * n
                and min(s["per_class"].values()) >= 0.8
            )
            else "missed"
        )
    by_family = {
        fam: triple_results([g for g in groups if g[0]["family"] == fam], track) for fam in families
    }
    drop = {
        fam: triple_results([g for g in groups if g[0]["family"] != fam], track) for fam in families
    }
    supplemental = score(powers, track)
    m = len(powers)
    extra = (
        "unevaluable"
        if m < 15
        else "met"
        if 10 * supplemental[PROPOSED]["correct"] >= 9 * m
        else "missed"
    )
    return dict(
        triples=n,
        matched=scores,
        by_family=by_family,
        omit_family=drop,
        matched_result=main,
        supplemental=supplemental,
        supplemental_result=extra,
        sensitivity=sensitivity(groups, track) if n else None,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("results", type=Path)
    p.add_argument("--replica", action="store_true", help="Check decisions but omit timing digest")
    a = p.parse_args()
    groups, powers = bind(a.source, a.results, replica=a.replica)
    data = {track: report(groups, powers, track) for track in ("blind", "native")}
    path = a.results / "metrics.json"
    dump = json.dumps(data, allow_nan=False, sort_keys=True, indent=2) + "\n"
    if path.exists():
        require(path.read_text() == dump, "Metrics changed")
    else:
        path.write_text(dump)
    print("Common apertures", data["blind"]["matched_result"], len(groups), "sets")
    for method, v in data["blind"]["matched"].items():
        print(method, v["correct"], v["wrong"], v["abstain"], v["complete"])
    print("Power of ten", len(powers), data["blind"]["supplemental_result"])
