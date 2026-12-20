# SPDX-License-Identifier: Apache-2.0
"""Replay the joins and decisions without importing Scribe.js or running OCR."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from hashlib import sha256
from pathlib import Path

import numpy as np
from PIL import Image

from benchmarks.ctc.analyze import DRAWS, SEED, align, study_rows
from benchmarks.ctc.project import cohort, projection
from benchmarks.ctc.shared import canonical, digest, validate_page

from .cases import CATALOG, PRIMARY_SHA, STUDY, B, check, real_cases, relay_cases

HERE = Path(__file__).resolve().parent
CTC = B / "results/ctc/scores.jsonl"
FONTS = [
    "NimbusRoman",
    "NimbusSans",
    "Century",
    "Garamond",
    "Palatino",
    "Carlito",
    "Gothic",
    "NimbusMono",
]
THRESHOLDS = [128, 160, 192, 224, 240]
METHODS = ["scribe", "page_font", "font_only", "fit", "full_width"]
ALL = ["inkproof", "raw", "adjusted", *METHODS]
CONTRASTS = [("inkproof", m) for m in METHODS] + [
    ("raw", "fit"),
    ("adjusted", "fit"),
    ("fit", "scribe"),
]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def is_digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def is_metric(value):
    return type(value) in (int, float) and 0 <= value <= 1


def validate_scores(row, box):
    require(is_digest(row["binary"]), "Bad pixel digest")
    g = row["geometry"]
    if row.get("reason"):
        require(
            row["reason"] == "no measurable ink" and (not g or g["asc"] < 2),
            "Unexpected unavailable field",
        )
        return
    width, height = box[2] - box[0], box[3] - box[1]
    left, top, right, bottom = g["ink"]
    require(
        0 <= left < right <= width
        and 0 <= top < bottom <= height
        and 2 <= g["asc"] <= bottom - top
        and top < g["baseline"] <= bottom,
        "Invalid geometry",
    )
    require(is_digest(row["grid_sha256"]), "Bad registration digest")
    require(len(row["nominal"]) == len(FONTS) and len(row["best"]) == 2, "Missing scores")
    for pair in [row["width"], *row["nominal"]]:
        require(len(pair) == 2 and all(map(is_metric, pair)), "Invalid score pair")
    for k, (value, index, dy, dh) in enumerate(row["best"]):
        require(
            is_metric(value)
            and value <= min(p[k] for p in row["nominal"])
            and type(index) is int
            and 0 <= index < len(FONTS)
            and dy in (0, -1, 1)
            and dh in (0, -1, 1)
            and (dy or dh or value == row["nominal"][index][k]),
            "Invalid minimum or registration",
        )


def verify(directory, queries, controls=False):
    runtime = json.loads((directory / "runtime.json").read_bytes())
    data = directory / "scores.jsonl"
    lines = [canonical(q).encode() for q in queries]
    require(runtime["queries_sha256"] == sha256(b"".join(lines)).hexdigest(), "Changed queries")
    require(
        runtime["source_sha256"]
        == {name: digest(HERE / name) for name in ("adapter.mjs", "score.mjs", "pins.json")},
        "Changed implementation",
    )
    require(
        runtime["fonts"] == FONTS and runtime["thresholds"] == (THRESHOLDS if controls else []),
        "Changed configuration",
    )
    pins = json.loads((HERE / "pins.json").read_bytes())
    require(runtime["canvas_asset"] in pins["assets"], "Unpinned renderer")
    check(data, runtime["scores_sha256"])
    pages = list(map(json.loads, data.read_bytes().splitlines()))
    for query, line, page in zip(queries, lines, pages, strict=True):
        require(
            page["id"] == query["id"]
            and page["query_sha256"] == sha256(line).hexdigest()
            and is_digest(page["binary_sha256"]),
            "Changed query or page",
        )
        for word, row in zip(query["words"], page["words"], strict=True):
            require(row["id"] == word["id"], "Changed field order")
            validate_scores(row, word["box"])
            probes = row.get("thresholds", [])
            require(len(probes) == len(runtime["thresholds"]), "Missing probe")
            for probe in probes:
                validate_scores(probe, word["box"])
    require(sum(len(p["words"]) for p in pages) == runtime["fields"], "Wrong field count")
    return pages


def page_font(rows):
    # No reference index. The same font must explain every pair on the page.
    return min(
        range(len(FONTS)),
        key=lambda i: sum(min(r["nominal"][i]) for r in rows if not r.get("reason")),
    )


def decisions(row, font):
    if row.get("reason"):
        return dict.fromkeys(METHODS, "unavailable")
    scores = {
        "scribe": row["nominal"][0],
        "page_font": row["nominal"][font],
        "font_only": [min(p[k] for p in row["nominal"]) for k in (0, 1)],
        "fit": [p[0] for p in row["best"]],
        "full_width": row["width"],
    }
    return {
        key: "tie" if a == b else "first" if a < b else "second" for key, (a, b) in scores.items()
    }


def mark_insert(pair):
    """One literal can be obtained by adding one punctuation mark to the other."""
    short, long = sorted(pair, key=len)
    return len(long) == len(short) + 1 and any(
        c in ".,·-+−" and long[:i] + long[i + 1 :] == short for i, c in enumerate(long)
    )


def classify(original, foil):
    if len(original) != len(foil):
        return "omitted_mark" if len(foil) < len(original) else "extra_mark"
    return "digit" if sum(a != b for a, b in zip(original, foil, strict=True)) == 1 else "transpose"


def primary_rows(directory):
    check(STUDY / "fields.jsonl", PRIMARY_SHA)
    check(CTC, "05cc80eaa7c41cbf35480053d72e1220b3f0211cf46124eb3e751c3520bc8108")
    data = list(cohort(CATALOG, False))
    queries = [projection(page, cases) for page, cases in data]
    pages = verify(directory, queries)
    ctc = map(json.loads, CTC.read_bytes().splitlines())
    frozen = study_rows(STUDY, CATALOG, False)
    rows, selected = [], {}
    for (page, cases), q, scores, pp in zip(data, queries, pages, ctc, strict=True):
        validate_page(q, pp)
        font = page_font(scores["words"])
        selected[page["id"]] = FONTS[font]
        parts = zip(cases, q["words"], scores["words"], pp["words"], strict=True)
        for trial, word, result, pp_row in parts:
            old = frozen.pop((page["id"], trial["id"]))
            if trial["kind"] != "clean":
                require(trial["kind"] == classify(trial["truth"], trial["foil"]), "Wrong edit")
            choices = {**pp_row["choice"], **decisions(result, font)}
            mark = mark_insert(word["pair"])
            if mark:
                choices["longer"] = (
                    "first" if len(word["pair"][0]) > len(word["pair"][1]) else "second"
                )
            row = align(page, trial, word, {"reason": result.get("reason"), "choice": choices}, old)
            row["mark"] = mark
            row["edit"] = classify(trial["truth"], trial["foil"])
            rows.append(row)
    require(not frozen and len(rows) == 1402, "Incomplete original ledger")
    return rows, selected


def summary(rows, methods, paired=False):
    n = len(rows)
    out = {"n": n}
    for name in methods:
        c = Counter(r[name] for r in rows)
        out[name] = dict(
            correct=c["correct"],
            strict_accuracy=c["correct"] / n,
            wrong=c["wrong"] + c["miss"],
            ties=c["tie"],
            unavailable=c["unavailable"],
        )
        require(
            sum(c[k] for k in ("correct", "wrong", "miss", "tie", "unavailable")) == n,
            "Unrecognized decision",
        )
    if paired:
        out["paired"] = {}
        for a, b in CONTRASTS:
            counts = Counter((r[a] == "correct", r[b] == "correct") for r in rows)
            left, right = counts[True, False], counts[False, True]
            out["paired"][f"{a}_minus_{b}"] = dict(
                both=counts[True, True],
                neither=counts[False, False],
                left_only=left,
                right_only=right,
                strict_difference=(left - right) / n,
            )
    return out


def intervals(rows, merge_weather):
    # Same six-series design, seed and number of draws as the CTC supplement.
    names = [r["family"] for r in rows]
    if merge_weather:
        names = ["weather" if fam in {"observatory", "quarter"} else fam for fam in names]
    groups = sorted(set(names))
    n = len(groups)
    weights = np.random.default_rng(SEED).multinomial(n, [1 / n] * n, size=DRAWS)
    sizes = np.array([names.count(g) for g in groups])
    hits = np.zeros((n, len(ALL)), dtype=int)
    for name, row in zip(names, rows, strict=True):
        hits[groups.index(name)] += [row[k] == "correct" for k in ALL]
    totals = dict(zip(ALL, (weights @ hits).T, strict=True))
    return dict(
        clusters=groups,
        draws=DRAWS,
        seed=SEED,
        paired={
            f"{a}_minus_{b}": np.percentile(
                (totals[a] - totals[b]) / (weights @ sizes), [2.5, 97.5]
            ).tolist()
            for a, b in CONTRASTS
        },
    )


def posthoc(rows, series):
    """Developed after seeing the breakdown by edit. This is a descriptive fit."""
    marked = [r for r in rows if r["mark"]]
    others = [r for r in rows if not r["mark"]]

    def switched(method, group):
        counts = Counter(
            (r["raw"] == "correct", r[method if r["mark"] else "raw"] == "correct") for r in group
        )
        return dict(
            n=len(group),
            correct=counts[True, True] + counts[False, True],
            gains=counts[False, True],
            losses=counts[True, False],
        )

    return dict(
        scope="Selected after viewing these outcomes. Use raw PP CTC unless the pair differs by a single mark.",
        single_mark=summary(marked, [*ALL, "longer"]),
        other=summary(others, ALL),
        using_on_marks={
            k: dict(
                overall=switched(k, rows),
                by_series={g: switched(k, [r for r in rows if r["family"] == g]) for g in series},
            )
            for k in ["longer", "inkproof", *METHODS]
        },
    )


def primary(directory):
    rows, selected = primary_rows(directory)
    series = sorted({r["family"] for r in rows})
    edits = sorted({r["edit"] for r in rows})
    return dict(
        scope="Exploratory controlled forced choice after inspecting InkProof results",
        catalog_sha256=digest(CATALOG),
        study_sha256=PRIMARY_SHA,
        ctc_sha256=digest(CTC),
        scores_sha256=digest(directory / "scores.jsonl"),
        page_fonts=selected,
        overall=summary(rows, ALL, True),
        by_series={g: summary([r for r in rows if r["family"] == g], ALL) for g in series},
        by_edit={g: summary([r for r in rows if r["edit"] == g], ALL) for g in edits},
        leave_one_out={g: summary([r for r in rows if r["family"] != g], ALL) for g in series},
        posthoc=posthoc(rows, series),
        paired_intervals=intervals(rows, False),
        merged_weather_intervals=intervals(rows, True),
    )


def readback(word, row, font):
    choices = decisions(row, font)
    return {
        m: word["pair"][0 if v == "first" else 1] if v in ("first", "second") else v
        for m, v in choices.items()
    }


def secondary(directory):
    jobs = list(real_cases())
    pages = verify(directory, [q for _, q, _ in jobs])
    records, shared = {}, []
    for (_, q, cases), scores in zip(jobs, pages, strict=True):
        font = page_font(scores["words"])
        for case, word, result in zip(cases, q["words"], scores["words"], strict=True):
            picks = readback(word, result, font)
            records[case["id"]] = dict(
                case, offered=word["pair"], page_font=FONTS[font], picks=picks
            )
            if "high" in case:
                row = {
                    m: "correct" if v == case["truth"] else "wrong" if v == case["foil"] else v
                    for m, v in picks.items()
                }
                row["high"] = case["high"]
                row["spacing"] = case["foil"].replace(" ", "") == case["truth"]
                shared.append(row)
    require(len(shared) == 32 and len(records) == 34, "Incomplete case set")
    return dict(
        scope="32 shared literal discrepancies plus two separate, selected well measurements",
        scores_sha256=digest(directory / "scores.jsonl"),
        shared=summary(shared, METHODS),
        high_shared=summary([r for r in shared if r["high"]], METHODS),
        spacing_only=summary([r for r in shared if r["spacing"]], METHODS),
        other=summary([r for r in shared if not r["spacing"]], METHODS),
        cases=records,
    )


def relay(directory):
    ((image, q, cases),) = relay_cases()
    (page,) = verify(directory, [q], True)
    with Image.open(image) as im:
        left, right = [np.array(im.crop(c["box"]).convert("L")) for c in cases]
    different = left != right
    outputs = {}
    for i, title in enumerate(["upstream", *map(str, THRESHOLDS)]):
        rows = [r if i == 0 else r["thresholds"][i - 1] for r in page["words"]]
        font = page_font(rows)
        equality = rows[0]["binary"] == rows[1]["binary"]
        if i:
            for data, row in zip([left, right], rows, strict=True):
                gray = np.where(data < int(title), 0, 255).astype(np.uint8)
                require(sha256(gray.tobytes()).hexdigest() == row["binary"], "Probe mismatch")
        outputs[title] = dict(
            equal_binary=equality,
            predictions=[readback(w, r, font) for w, r in zip(q["words"], rows, strict=True)],
        )
    return dict(
        scope="Selected relay A3 and B1, in that order",
        scores_sha256=digest(directory / "scores.jsonl"),
        changed_pixels=int(different.sum()),
        darkest_changed_pixel=int(left[different].min()),
        rows=outputs,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["primary", "cases", "relay"])
    parser.add_argument("scores", type=Path)
    args = parser.parse_args()
    func = {"primary": primary, "cases": secondary, "relay": relay}[args.mode]
    print(
        json.dumps(func(args.scores), allow_nan=False, ensure_ascii=False, indent=2, sort_keys=True)
    )
