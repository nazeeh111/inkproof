"""Join completed score ledgers to the original study, then compare strict accuracy."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from .project import cohort, projection
from .shared import FONT, PACKAGE, canonical, digest, validate_page

METHODS = ("inkproof", "raw", "adjusted")
CONTRASTS = (("inkproof", "raw"), ("inkproof", "adjusted"), ("adjusted", "raw"))
SEED, DRAWS = 19387, 4000


def study_rows(study: Path, catalog: Path, smoke: bool):
    runtime = json.loads((study / "runtime.json").read_bytes())
    path = study / "fields.jsonl"
    records = path.read_bytes().splitlines()
    if (
        digest(catalog) != runtime["catalog_sha256"]
        or digest(path) != runtime["field_sha256"]
        or len(records) != runtime["rows"]
    ):
        raise ValueError("Study ledger or catalog digest mismatch")
    rows = {}
    for record in records:
        row = json.loads(record)
        if row["track"] != "controlled":
            continue
        key = row["page"], row["id"]
        if key in rows:
            raise ValueError("Repeated controlled field")
        rows[key] = row
        if smoke and len(rows) == 6:
            break
    return rows


def align(page, trial, word, result, original):
    if (
        page["family"] != original["family"]
        or any(original[k] != v for k, v in trial.items())
        or word["pair"][0] != original["closed_first"]
        or type(original["closed_strict"]) is not bool
        or type(original["closed_tie"]) is not bool
        or (original["closed_tie"] and original["closed_strict"])
    ):
        raise ValueError("Original study and candidate assignment disagree")
    answer = "first" if word["pair"][0] == trial["truth"] else "second"
    row = dict(
        family=page["family"],
        reason=result["reason"],
        inkproof="correct"
        if original["closed_strict"]
        else "tie"
        if original["closed_tie"]
        else "miss",
    )
    for name, chosen in result["choice"].items():
        if chosen in ("first", "second"):
            row[name] = "correct" if chosen == answer else "wrong"
        else:
            row[name] = chosen
    return row


def observations(catalog, queries, scores, study, smoke):
    qpath = queries / "queries.jsonl"
    path = scores / "scores.jsonl"
    runtime = json.loads((scores / "runtime.json").read_bytes())
    if (
        runtime["scores_sha256"] != digest(path)
        or runtime["queries_sha256"] != digest(qpath)
        or runtime["font_sha256"] != digest(FONT)
        or runtime["model_sha256"]
        != "6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884"
        or runtime["source_sha256"]
        != {
            name: digest(PACKAGE / name)
            for name in ("likelihood.py", "shared.py", "score.py", "PREREGISTRATION.md")
        }
    ):
        raise ValueError("CTC score ledger, input or implementation changed")
    originals = study_rows(study, catalog, smoke)
    rows = []
    records = zip(
        cohort(catalog, smoke),
        qpath.read_text(encoding="utf-8").splitlines(keepends=True),
        map(json.loads, path.read_bytes().splitlines()),
        strict=True,
    )
    for (page, cases), line, output in records:
        query = projection(page, cases)
        if line != canonical(query) or digest(queries / query["image"]) != query["sha256"]:
            raise ValueError("Projection changed or does not match the frozen trial")
        validate_page(query, output)
        for trial, word, result in zip(cases, query["words"], output["words"], strict=True):
            key = page["id"], trial["id"]
            if key not in originals:
                raise ValueError("No matching study field")
            rows.append(align(page, trial, word, result, originals.pop(key)))
    if originals or runtime["fields"] != len(rows):
        raise ValueError("Unmatched study fields or incomplete scores")
    return rows


def summarize(rows):
    n = len(rows)
    out = {
        "n": n,
        "unavailable_reasons": dict(Counter(r["reason"] for r in rows if r["reason"])),
        "paired": {},
    }
    for name in METHODS:
        counts = Counter(r[name] for r in rows)
        values = dict(
            strict_correct=counts["correct"],
            strict_accuracy=counts["correct"] / n,
            ties=counts["tie"],
        )
        if name == "inkproof":
            values.update(other_misses=counts["miss"])
        else:
            values.update(wrong=counts["wrong"], unavailable=counts["unavailable"])
        out[name] = values
    for a, b in CONTRASTS:
        pairs = Counter((r[a] == "correct", r[b] == "correct") for r in rows)
        left, right = pairs[True, False], pairs[False, True]
        out["paired"][f"{a}_minus_{b}"] = dict(
            both=pairs[True, True],
            neither=pairs[False, False],
            left_only=left,
            right_only=right,
            strict_difference=(left - right) / n,
        )
    return out


def bootstrap(rows, *, merge_weather=False):
    """Same multinomial series weights for every method within a draw."""
    family = [r["family"] for r in rows]
    if merge_weather:
        family = ["weather" if k in {"observatory", "quarter"} else k for k in family]
    keys = sorted(set(family))
    sizes = np.array([family.count(k) for k in keys])
    counts = np.zeros((len(keys), len(METHODS)), dtype=int)
    for key, row in zip(family, rows, strict=True):
        counts[keys.index(key)] += [row[name] == "correct" for name in METHODS]
    m = len(keys)
    weights = np.random.default_rng(SEED).multinomial(m, [1 / m] * m, size=DRAWS)
    denominator = weights @ sizes
    hits = dict(zip(METHODS, (weights @ counts).T, strict=True))

    def interval(numerator):
        low, high = np.percentile(numerator / denominator, [2.5, 97.5])
        return {"low": float(low), "high": float(high)}

    return dict(
        clusters=keys,
        seed=SEED,
        draws=DRAWS,
        strict_accuracy={k: interval(v) for k, v in hits.items()},
        paired={f"{a}_minus_{b}": interval(hits[a] - hits[b]) for a, b in CONTRASTS},
    )


def analyze(catalog, queries, scores, study, smoke):
    rows = observations(catalog, queries, scores, study, smoke)
    out = {
        "scope": "development smoke test" if smoke else "exploratory real forced choice",
        "catalog_sha256": digest(catalog),
        "queries_sha256": digest(queries / "queries.jsonl"),
        "study_sha256": digest(study / "fields.jsonl"),
        "scores_sha256": digest(scores / "scores.jsonl"),
        "overall": summarize(rows),
    }
    if not smoke:
        keys = sorted({r["family"] for r in rows})
        out.update(
            by_series={k: summarize([r for r in rows if r["family"] == k]) for k in keys},
            leave_one_out={k: summarize([r for r in rows if r["family"] != k]) for k in keys},
            paired_intervals=bootstrap(rows),
            merged_weather_intervals=bootstrap(rows, merge_weather=True),
        )
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("catalog", "queries", "scores", "study"):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--smoke", dest="smoke", action="store_true")
    mode.add_argument("--primary", dest="smoke", action="store_false")
    print(
        json.dumps(analyze(**vars(parser.parse_args())), indent=2, allow_nan=False, sort_keys=True)
    )
