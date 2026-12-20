"""Score a sealed census and its development panel. Run after prediction lock."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from fractions import Fraction
from pathlib import Path

from .captures import RESULTS, keep, manifest, read
from .decisions import by_scan, decide
from .metrics import (
    CALIBRATED,
    PRIMARY,
    calibration,
    calibration_fit,
    decisions,
    rank,
    rounded,
    sensitivity,
)
from .pairs import transitions, validate_mapping
from .predict import PANELS, ROOT, encode, require, sha
from .seal import verified

DEV = "39a80cbaff8b16e7b7cd5c0f5d59399bb96dd92750eb962a66b0b6e795f1c6b0"
KEY = "d57f9c206ef55388a524f39fb2d3f44217ff6f6e3eb6937a9109038b5105b1a9"
PACKS = {
    "formula": "70e9cbc48981f04672db35067ece927c8ec7d009f59dff0c145142b58ba727dc",
    "line": "552509da18286394d6b357fbe7ad45b68c7b5a228fc52c0692b413f8e1f94a24",
}
HERE = Path(__file__).parent
CURVES = HERE / "curves.json"


def development_scores():
    folder = RESULTS / "development"
    path = folder / "CAPTURES.sha256"
    require(
        sha(path) == DEV and path.read_bytes() == manifest(folder), "Changed development capture"
    )
    return read(folder / "priorities.jsonl")


def checked_label_path(panel, name):
    root = ROOT / "benchmarks" / PANELS[panel][0]
    inventory = root / "INVENTORY.sha256"
    require(sha(inventory) == PACKS[panel], "Different package inventory")
    path = root / "sealed" / name
    require(
        sha(path) + "  sealed/" + name in inventory.read_text().splitlines(),
        "Changed label material",
    )
    return path


def _read_ref(panel):
    if panel == "development":
        p = ROOT / "benchmarks/gazette-confirm/sealed/labels.jsonl"
        require(sha(p) == KEY, "Wrong development labels")
    else:
        p = checked_label_path(panel, "labels.jsonl")
    refs = read(p)
    out = {r["id"]: r for r in refs}
    require(len(out) == len(refs) == (600 if panel == "development" else 3360), "Incomplete key")
    return out


def value(s):
    if not re.fullmatch(r"[0-9]+(?:[.,·][0-9]+)?", s):
        return None
    return Fraction(s.replace(",", ".").replace("·", "."))


def characterize(text, label):
    a, b = value(text), value(label)
    if b is None:
        raise ValueError("Unexpected label")
    wrong = text != label
    short = 0 < len(text) < len(label) and (label.startswith(text) or label.endswith(text))
    return dict(
        wrong=wrong,
        short=short,
        numeric_change=a is not None and a != b,
        tenfold=a is not None and a != b and max(a, b) >= 10 * min(a, b) and min(a, b) > 0,
        zero_change=a is not None and a != b and min(a, b) == 0,
        altered_or_missing=a != b,
        unsupported_text=a is None,
        mark_only=wrong and re.sub("[.,·]", "", text) == re.sub("[.,·]", "", label),
    )


def _merge(panel, records, ref):
    require(len(records) == len(ref), "Wrong denominator")
    cases = []
    for r in records:
        old = ref.pop(r["id"])
        name = "pixels_sha256" if panel == "development" else "original_pixels_sha256"
        require(r["original_sha256"] == old[name], "Wrong matching pixels")
        label = old["label"]
        s = r["reads"]
        text = s["original"]
        pair = bool(text and s["vision"] == text)
        triple = pair and s["tesseract"] == text
        high = pair and r["pp"] >= 0.90 and (r["vision"] or 0) >= 0.90
        case = dict(
            **r,
            scan=old["scan"],
            box=old["box"],
            label=label,
            pair=pair,
            triple=triple,
            high=high,
            high_three=high and triple and (r["tesseract"] or 0) >= 0.90,
            **characterize(text, label),
        )
        cases.append(case)
    require(not ref, "Missing labels")
    return cases


def paired():
    # Nothing below this line reads a key unless both complete sets of raw
    # captures, the frozen priority tables and the Jev status are certified.
    observations, jev = verified()
    refs = {k: _read_ref(k) for k in PACKS}
    mapping = read(checked_label_path("line", "assignment.jsonl"))
    pairs = validate_mapping(refs["line"], refs["formula"], mapping)
    panels = {k: _merge(k, observations[k], refs[k]) for k in PACKS}
    if jev:
        for r in panels["line"]:
            row = jev[r["id"]]
            r["jev_status"] = row["status"]
            r["jev_placeholder"] = row["placeholder"]
            r["scores"]["jev"] = 1.0 if row["prob_1"] is None else 1.0 - row["prob_1"]
    return panels, transitions(panels, pairs)


def agreement(rows):
    result = {}
    for key in ("pair", "triple", "high", "high_three"):
        group = [r for r in rows if r[key]]
        result[key] = dict(
            total=len(group),
            errors=sum(r["wrong"] for r in group),
            mistakes=[r["id"] for r in group if r["wrong"]],
            boundary_alerts=sum(r["scores"]["warning"] for r in group),
            caught_by_boundary=sum(r["scores"]["warning"] * r["wrong"] for r in group),
            extensions=sum(r["scores"]["repeat"] for r in group),
            caught_by_extension=sum(r["scores"]["repeat"] * r["wrong"] for r in group),
        )
    return result


def panel_metrics(rows, curves, *, extra=()):
    readings = {
        k: dict(
            exact=sum(r["reads"][k] == r["label"] for r in rows),
            empty=sum(not r["reads"][k] for r in rows),
        )
        for k in rows[0]["reads"]
    }
    counts = {
        k: sum(r[k] for r in rows)
        for k in (
            "wrong",
            "short",
            "unsupported",
            "numeric_change",
            "tenfold",
            "zero_change",
            "altered_or_missing",
            "mark_only",
            "unsupported_text",
        )
    }
    counts["geometry"] = dict(Counter(r["edge_status"] for r in rows))
    ranks = {k: rank(rows, k) for k in rows[0]["scores"]}
    secondary = {
        outcome: {
            name: rank(rows, name, outcome)
            for name in (
                "priority",
                "mean",
                "weakest",
                "literal",
                "substring_best",
                "boundary",
                "extension",
                "repeat",
                *extra,
            )
        }
        for outcome in ("short", "tenfold", "numeric_change", "altered_or_missing")
    }
    cals = {
        k: dict(raw=calibration(rows, k), frozen=calibration(rows, k, curves[k]))
        for k in CALIBRATED
    }
    return dict(
        n=len(rows),
        counts=counts,
        readings=readings,
        agreement=agreement(rows),
        methods=ranks,
        outcomes=secondary,
        calibration=cals,
        replacements=decisions(rows),
        sensitivity=sensitivity(rows, extra),
    )


def serialize(data):
    return (
        json.dumps(data, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2) + "\n"
    ).encode()


def faces(rows):
    changes = Counter()
    for r in rows:
        m = r["reads"]
        if m["original"] == m["wide"]:
            continue
        if m["paper"] == m["wide"]:
            label = "paper"
        elif m["left"] == m["wide"]:
            label = "either_side" if m["right"] == m["wide"] else "left"
        elif m["right"] == m["wide"]:
            label = "right"
        else:
            label = "both"
        changes[
            (
                label,
                "fixed" if m["wide"] == r["label"] else "other_error" if r["wrong"] else "damaged",
            )
        ] += 1
    return {
        k: {outcome: changes[k, outcome] for outcome in ("fixed", "other_error", "damaged")}
        for k in ("paper", "left", "right", "either_side", "both")
    }


def _report(panel, rows):
    if panel == "development":
        curves = {k: calibration_fit(rows, k) for k in CALIBRATED}
        keep(CURVES, serialize(curves))
    else:
        curves = json.loads(CURVES.read_bytes())
    have_jev = "jev" in rows[0]["scores"]
    summary = panel_metrics(rows, curves, extra=("jev",) if have_jev else ())
    if have_jev:
        common = [r for r in rows if r["jev_status"] == "scored" and not r["jev_placeholder"]]
        summary["jev"] = dict(
            n=len(common),
            empty=sum(r["jev_status"] == "empty" for r in rows),
            placeholder=sum(r["jev_placeholder"] for r in rows),
            common={
                name: rank(common, name)
                for name in ["jev", PRIMARY, "literal", "mean", "substring_paper"]
            },
        )
    summary.update(panel=panel, factorial=faces(rows), curves_sha256=sha(CURVES))
    folder = RESULTS / panel
    if panel != "development":
        summary["decision"] = decide(rows, summary)
        summary["by_scan"] = by_scan(rows)
    keep(folder / "metrics.json", serialize(rounded(summary)))
    fields = []
    for row in rows:
        d = {k: v for k, v in row.items() if k != "scores"}
        d["priority"] = row["scores"][PRIMARY]
        d["extension_alert"] = bool(row["scores"]["repeat"])
        if have_jev:
            d["jev_risk"] = row["scores"]["jev"]
        fields.append(encode(d))
    keep(folder / "fields.jsonl", ("\n".join(fields) + "\n").encode())
    print(panel, summary["n"], summary["counts"])
    for key in [
        PRIMARY,
        "substring_best",
        "mean",
        "weakest",
        "literal",
        "literal_best",
        "window_best",
        "substring_paper",
        "boundary",
    ]:
        item = summary["methods"][key]
        print(
            key,
            round(item["ap"], 5) if item["ap"] is not None else None,
            item["review"][5]["caught"],
            item["review"][10]["caught"],
        )
    print("Delta versus best original", summary["sensitivity"]["difference"]["best_original"])
    print("Extensions", summary["replacements"]["geometric_extension"])


def evaluate(panel):
    if panel == "development":
        return _report(panel, _merge(panel, development_scores(), _read_ref(panel)))
    rows, comparison = paired()
    keep(RESULTS / "paired.json", serialize(comparison))
    for name in PACKS:
        if panel in ("both", name):
            _report(name, rows[name])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("panel", choices=[*PANELS, "both"])
    evaluate(p.parse_args().panel)
