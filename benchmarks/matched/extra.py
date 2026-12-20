"""Verify and score additional matched comparisons, keeping the registration intact."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from .evaluate import bind, digest, report, require, rows, seals

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "benchmarks/birr-pairs"
RESULTS = ROOT / "benchmarks/results"
CAP = RESULTS / "captures/matched"
PAIR = RESULTS / "matched"
JEV = RESULTS / "jev/matched"
CTC = RESULTS / "paired_ctc/predictions.jsonl"
PIN = "2155ae8272163f456c1fda4c695a80adab94203de8c46148202a0d9d3dcf572a"
DECODE = "92d4cd1bcf7c16e0a670940358155b16da896d4f9a0554f214a6fe0dba6b8b30"
QUERIES = "7af549e63eabfba088a92befe1455ed5306734820bdfa7aba945f4b02faa0e09"
EXTRA = (
    "raised",
    "period",
    "pooled",
    "jev",
    "jev_single",
    "ppocr_symbol",
    "vision_symbol",
    "tesseract_symbol",
)


def replay_jev(work):
    work.mkdir(parents=True, exist_ok=False)
    queries = work / "inputs.jsonl"
    results = work / "decisions.jsonl"
    cmd = [sys.executable, "-B", "benchmarks/jev/positions.py", "--matched-dir", str(SOURCE)]
    subprocess.run([*cmd, "project", str(queries)], cwd=ROOT, check=True)
    require(digest(queries) == QUERIES, "Wrong matched Jev projection")
    subprocess.run(
        [*cmd, "recover", str(queries), str(results), *sorted(JEV.glob("*.txt"))],
        cwd=ROOT,
        check=True,
    )
    require(digest(results) == digest(JEV / "decisions.jsonl"), "Jev recovery changed")


def symbol_slot(text):
    # Exploratory, far more permissive recognition diagnostic.
    match = re.fullmatch(r"([0-9]*)[^0-9]+([0-9]+)", text)
    if match and len(match[1]) + len(match[2]) == 3:
        return len(match[1])
    return -1 if re.fullmatch("[0-9]{3}", text) else None


def supplement(items, pairs):
    seals(JEV / "PREDICTIONS.sha256", PIN)
    require(digest(CTC) == DECODE, "CTC prediction file changed")
    for r, grid, ctcrow, jev in zip(
        items,
        rows(PAIR / "coordinates.jsonl"),
        rows(CTC),
        rows(JEV / "decisions.jsonl"),
        strict=True,
    ):
        require(
            grid["id"] == r["id"] == jev["id"] == ctcrow["id"]
            and ctcrow["sha256"] == grid["sha256"]
            and ctcrow["digits"] == r["text"].replace("·", ""),
            "Matched join failed",
        )
        pred = r["pred"]
        require(set(ctcrow["choice"]) == {"period", "raised", "pooled"}, "CTC alternatives")
        pred.update(ctcrow["choice"])
        pred["jev"] = jev["decision"]
        one = [i for i, q in zip((0, 2), jev["prob_1"], strict=True) if q >= 0.5]
        pred["jev_single"] = one[0] if len(one) == 1 else None
        for reader in ("ppocr", "tesseract", "vision"):
            pred[reader + "_symbol"] = symbol_slot(r["ocr"][reader]["text"])
    summary = report(items, pairs)
    out = {}
    for name in ("all", "same_width", "same_width_page"):
        sub = summary[name]
        out[name] = {k: sub["by_method"][k] for k in EXTRA}
    # A blinded direction comparison whose inputs are known to be one
    # leading and one internal point is distinct from open OCR.
    out["ppocr_vision_high"] = {}
    for name in ("free", "free_all", "left", "neighbor", *EXTRA):
        fields = [
            r
            for r in items
            if r["ocr"]["ppocr"]["text"] == r["ocr"]["vision"]["text"] != ""
            and all((r["ocr"][key]["confidence"] or 0) >= 0.9 for key in ("ppocr", "vision"))
        ]
        out["ppocr_vision_high"][name] = dict(
            total=len(fields),
            correct=sum(r["pred"][name] == r["target"] for r in fields),
            abstain=sum(r["pred"][name] is None for r in fields),
        )
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("work", type=Path, help="new directory for independent Jev recovery")
    args = ap.parse_args()
    replay_jev(args.work)
    items, pairs, times = bind(SOURCE, PAIR, CAP)
    require(
        report(items, pairs) == json.loads((PAIR / "metrics.json").read_bytes()),
        "Registered metrics changed",
    )
    require(items == rows(PAIR / "fields.jsonl"), "Published field records changed")
    extra = supplement(items, pairs)
    text = json.dumps(extra, indent=2, sort_keys=True, allow_nan=False) + "\n"
    p = PAIR / "extra.json"
    if p.exists():
        require(p.read_text() == text, "Supplement changed")
    else:
        p.write_text(text)
    for name, row in extra["all"].items():
        print(name, row["correct"], row["wrong"], row["abstain"], row["paired_correct"])
