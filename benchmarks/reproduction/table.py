"""Independently check the prospective table experiment, without loading the SDK or NumPy."""

import argparse
import csv
import json
import math
import re
from collections import Counter
from pathlib import Path

from .audit import (
    READERS,
    B,
    check_confidence,
    compare,
    decisions,
    digest,
    keyed,
    rank,
    read,
    trials,
)

CATALOG = "1fc5d7a41631a47439e5053d19cfac8ea663ed396c2a5f1ef6abe37f204c0a54"
LOCK = "208d99d03abea10782c2b6b645f3c8759a5d783dc16defe09d9ef9d9a052c65e"
NUMBER = re.compile(r"[+−-]?[.,·]?[0-9]+(?:[.,·][0-9]+)*")
BASE = ("visual", "table")
ARMS = dict(
    controlled=(*BASE, "no_additional_digits", "no_points"),
    clean=BASE,
    omission=(*BASE, "row", "gap"),
    ppocr=BASE,
    tesseract=BASE,
)


def omit(text):
    """Points take priority, even in values containing an earlier sign or comma."""
    for label, symbols in (("point", ".·"), ("comma", ","), ("sign", "+-−")):
        for index, c in enumerate(text):
            if c in symbols:
                return text[:index] + text[index + 1 :], label, c
    return text, "none", None


def bind(row, trial, readings):
    """Bind the five submissions at a site to its independently generated trial and OCR captures."""
    clean = trial["truth"]
    changed, group, char = omit(clean)
    claims = dict(controlled=trial["claim"], clean=clean, omission=changed)
    for reader, word in readings.items():
        check_confidence(reader, word)
        claims[reader] = word["text"]
    assert (
        row["truth"] == clean and row["box"] == trial["box"] and row["alteration"] == trial["kind"]
    )
    assert (row["removal_type"], row["removed"], row["claims"]) == (group, char, claims)
    assert row["confidence"] == {k: w["confidence"] for k, w in readings.items()}
    assert row["weakest"] == min(readings["ppocr"]["glyph_scores"], default=0)
    results = row["results"]
    assert results.keys() == ARMS.keys()
    for track, methods in ARMS.items():
        assert results[track].keys() == set(methods)
        for method, obs in results[track].items():
            assert math.isfinite(obs["score"]) and obs["status"] in {"flag", "supported", "abstain"}
            assert obs["suggestion"] is None or obs["status"] == "flag"
            if obs["kind"] == "point":
                assert method not in {"visual", "no_points"}
                assert obs["status"] == "flag" and obs["suggestion"] is None
            if obs["masked"]:
                assert obs["kind"] == "point" and method in {"table", "no_additional_digits"}
    # Same glyphs and identical literal at an unchanged location must give the same verdict.
    if group == "none":
        assert all(results["clean"][m] == results["omission"][m] for m in BASE), row["id"]


def load(folder, captures):
    source = B / "engineering"
    meta = json.loads((folder / "runtime.json").read_bytes())
    assert meta["code"] == LOCK == digest(B / "followup-lock.json")
    assert meta["catalog"] == CATALOG == digest(source / "pages.jsonl")
    assert meta["exploratory"] is False and not meta["exclusions"]
    assert digest(folder / "fields.jsonl") == meta["field_sha256"]
    fields = read(folder / "fields.jsonl")
    index = {(r["page"], r["id"]): r for r in fields}
    assert len(index) == len(fields) == meta["fields"] == 741
    pages = keyed(read(source / "pages.jsonl"))
    assert Counter(p["family"] for p in pages.values()) == {"usgs-wsp": 6, "naca-tn": 3}
    assert meta["timings"].keys() == pages.keys()
    with (source / "annotations.tsv").open(encoding="utf8", newline="") as f:
        annotations = keyed(list(csv.DictReader(f, delimiter="\t")))
    assert Counter(a["status"] for a in annotations.values()) == {
        "keep": 741,
        "flagged": 51,
        "disagree": 3,
    }
    readers = {}
    for engine in READERS:
        file = captures / (engine + ".jsonl")
        assert digest(file) == meta["captures"][engine]
        readers[engine] = keyed(read(file))
        assert readers[engine].keys() == pages.keys()
    keys = {f"{t}/{m}" for t, methods in ARMS.items() for m in methods}
    for pid, page in pages.items():
        assert page["sha256"] == digest(source / page["image"])
        entries = keyed(page["words"])
        timing = meta["timings"][pid]
        assert timing.keys() == keys
        for item in timing.values():
            assert item["fields"] == len(entries)
            assert all(math.isfinite(item[k]) and item[k] >= 0 for k in ("cpu_s", "wall_s"))
        by_id = {}
        for engine, book in readers.items():
            record = book[pid]
            assert record["engine"] == engine and record["sha256"] == page["sha256"]
            by_id[engine] = keyed(record["words"])
            assert by_id[engine].keys() == entries.keys()
        for trial in trials(page):
            key = trial["id"]
            a = annotations.pop(key)
            assert a["status"] == "keep" and a["first"] == a["second"] == trial["truth"]
            assert trial["box"] == json.loads(a["box"])
            row = index.pop((pid, key))
            assert row["family"] == page["family"]
            bind(row, trial, {k: v[key] for k, v in by_id.items()})
    assert not index and all(a["status"] != "keep" for a in annotations.values())
    costs = {
        k: {
            stat: sum(t[k][stat] for t in meta["timings"].values())
            for stat in ("fields", "wall_s", "cpu_s")
        }
        for k in keys
    }
    return fields, costs


def observation(row, track):
    claims = row["claims"]
    claim = claims[track]
    scores = {k: v["score"] for k, v in row["results"][track].items()}
    conf = {k: c or 0 for k, c in row["confidence"].items()}
    signed = {k: (-conf[k] if claims[k] == claim else conf[k]) for k in READERS}
    if track == "controlled":
        scores.update(signed, sum=sum(signed.values()))
    if track in READERS:
        other = next(k for k in READERS if k != track)
        scores.update(
            uncertainty=1 - conf[track],
            disagree=int(claim != claims[other]),
            grammar=int(not NUMBER.fullmatch(claim)),
            weakest=1 - row["weakest"],
            other_reader=signed[other],
        )
    return dict(claim=claim, truth=row["truth"], scores=scores)


def summarize(rows, track):
    if not rows:
        return {"n": 0}
    items = [observation(r, track) for r in rows]
    report = dict(n=len(items), errors=sum(r["claim"] != r["truth"] for r in items))
    for method in items[0]["scores"]:
        report[method] = rank(items, method)
        if method not in ARMS[track]:
            continue
        observations = [
            dict(item, **row["results"][track][method])
            for item, row in zip(items, rows, strict=True)
        ]
        points = [x for x in observations if x["kind"] == "point" and x["status"] == "flag"]
        report[method].update(
            decisions(observations),
            point_flags=len(points),
            point_true_flags=sum(x["claim"] != x["truth"] for x in points),
            point_exact=sum(x["proposal"] == x["truth"] for x in points),
            withheld_cell_flags=sum(x["masked"] for x in observations),
        )
    return report


def section(rows):
    summary = {k: summarize(rows, k) for k in ("controlled", "clean", *READERS)}
    agreement = [r for r in rows if r["claims"]["ppocr"] == r["claims"]["tesseract"] != ""]
    high = [r for r in agreement if all((v or 0) >= 0.9 for v in r["confidence"].values())]
    for name, subset in (("agreement", agreement), ("high", high)):
        summary[name] = summarize(subset, "ppocr")
        valid = [r for r in subset if NUMBER.fullmatch(r["claims"]["ppocr"])]
        summary["valid" if name == "agreement" else "high_valid"] = summarize(valid, "ppocr")
    pairs = summary["paired"] = {}
    for mark in ("point", ".", "·", "comma", "sign"):
        sites = [r for r in rows if mark in (r["removal_type"], r["removed"])]
        pairs[mark] = dict(intact=summarize(sites, "clean"), omitted=summarize(sites, "omission"))
    return summary


def verdicts(overall, series):
    base = overall["controlled"]["table"]
    pairs = overall["paired"]["point"]
    intact, removed = pairs["intact"], pairs["omitted"]
    shared = overall["agreement"]
    gains = [
        s["controlled"]["table"]["ap"] - s["controlled"]["visual"]["ap"] for s in series.values()
    ]
    assert len(gains) == 2 and intact["n"] == removed["n"]
    return dict(
        ranking=base["ap"] >= 0.90 and min(gains) > 0,
        alert=(base["precision"] or 0) >= 0.98
        and base["recall"] >= 0.70
        and base["false_correction_rate"] <= 0.005,
        selective=base["coverage"] >= 0.5 and (base["selective_accuracy"] or 0) >= 0.99,
        punctuation=None
        if removed["n"] < 50
        else removed["table"]["recall"] >= 0.6
        and intact["table"]["false_flags"] * 100 <= intact["n"],
        agreement=None
        if shared.get("errors", 0) < 30
        else shared["table"]["recall"] >= 0.5 and (shared["table"]["precision"] or 0) >= 0.95,
    )


def point_locations(rows):
    """Detect a point alert elsewhere in a field with an omission. Leave the registered endpoint intact."""
    counts = Counter()
    for row in rows:
        if row["removal_type"] != "point":
            continue
        truth = row["truth"]
        slot = next(i for i, c in enumerate(truth) if c in ".·")
        obs = row["results"]["omission"]["table"]
        if obs["kind"] == "point":
            options = {truth[:slot] + c + truth[slot + 1 :] for c in ".·"}
            counts["tested_gap" if obs["proposal"] in options else "other_gap"] += 1
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=B / "results/engineering")
    parser.add_argument("--captures", type=Path, default=B / "results/captures/engineering")
    parser.add_argument(
        "--pr", nargs=2, metavar=("TRACK", "METHOD"), help="Include every distinct score threshold"
    )
    args = parser.parse_args()
    rows, costs = load(args.folder, args.captures)
    reported = json.loads((args.folder / "metrics.json").read_bytes())
    # Page bootstrap requires a separate RNG. Only its declared design is checked here.
    page = reported["all"].pop("page_sensitivity")
    assert (
        page["draws"] == 4000
        and page["seed"] == 19387
        and page["clusters"] == sorted({r["page"] for r in rows})
    )
    overall = section(rows)
    series = {
        f: section([r for r in rows if r["family"] == f]) for f in {r["family"] for r in rows}
    }
    targets = verdicts(overall, series)
    result = dict(all=overall, by_series=series, criteria=targets, time=costs, exploratory=False)
    outcome = dict(
        checked_values=compare(result, reported),
        criteria=targets,
        field_sha256=digest(args.folder / "fields.jsonl"),
        point_alerts=point_locations(rows),
    )
    if args.pr:
        track, model = args.pr
        values = [observation(r, track) for r in rows]
        curve = outcome["pr"] = []
        rank(values, model, curve)
    print(json.dumps(outcome, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
