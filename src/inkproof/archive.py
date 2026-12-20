"""Two historical pages. Other recognizers are attached only after verification."""

from __future__ import annotations

import json
from pathlib import Path

from .audit import audit
from .lattice import predict_mark
from .window import sufficient_window

FOLDER = Path(__file__).resolve().parent / "demo"
NAME = "observatory-25"
TARGET = "observatory-25-r13c06"
BIRR = "quarter-18"
BIRR_TARGET = "quarter-18-r03c08"


def archive_demo(*, validate=False, birr=False):
    """Check PP-OCRv6's original output. No other reading or score reaches audit()."""
    name, target = (BIRR, BIRR_TARGET) if birr else (NAME, TARGET)
    page = FOLDER / (name + ".png")
    data = json.loads((FOLDER / (name + ".json")).read_text(encoding="utf8"))
    pp = data["engines"][0]["predictions"]
    words = [{**w, "text": pp[w["id"]]["text"]} for w in data["fields"]]
    title = "Birr Castle · 1873" if birr else "Aberdeen · 1922"
    report = audit(page, words, check_edges=False, title=title)
    if report["source"]["sha256"] != data["sha256"]:
        raise ValueError("Archive scan and captures differ")
    report["example"] = {
        "kind": "birr" if birr else "archive",
        "engines": data["engines"],
        "target": target,
        "source_note": (
            "Quarterly Weather Report · Birr Castle · January 1873 · page 18"
            if birr
            else "The Observatories’ Year Book, 1922 · Aberdeen · table 15 · page 25"
        ),
    }
    item = next(i for i in report.findings if i["ids"] == [target])
    evidence = item["evidence"]
    if birr:
        from .ranking import rank_numeric
        from .samples import sample_bounds
        from .source import load

        images, _, _ = load(page)
        comparison = evidence["comparison"]
        field = images[0].gray
        report["example"]["ranking"] = rank_numeric(
            page, item["box"], ["197", ".197", "·197", "19.7"]
        )
        paper = comparison["models"]["paper"]
        report["example"]["samples"] = {
            "grid": sample_bounds(comparison, page=field),
            "paper": sample_bounds(comparison, page=field, limits=(paper, paper)),
            "pixel": sample_bounds(comparison),
        }
    # Supplemental measurements from a later model comparison never reach audit().
    judge = json.loads((FOLDER / "judge.json").read_bytes())[name]
    report["example"]["judge"] = judge
    if validate:
        pair = ["197", "·197"] if birr else ["028-0", "028·0"]
        if (
            judge["id"] != target
            or judge["box"] != item["box"]
            or [judge["claim"], judge["alternative"]] != pair
        ):
            raise ValueError("The supplemental judge used a different crop or reading")
        engines = report["example"]["engines"]
        if len(engines) != 3 or any(o["predictions"][target]["text"] != pair[0] for o in engines):
            raise ValueError("This release no longer has the captured agreement")
        if item["status"] != "flag" or item["kind"] != "point":
            raise ValueError("The table profile did not detect the selected discrepancy")
        comparison = evidence["comparison"]
        fit = "held-out gap" if birr else "withheld cell"
        if comparison["models"]["fit"] != fit or comparison["labels"] != pair:
            raise ValueError("The registered gap or pair changed")
        if not birr:
            record = predict_mark(page, {w["id"]: w["box"] for w in words}, target)
            record.pop("masked_page_sha256")
            if evidence.get("forecast") != record:
                raise ValueError("Holding the cell out changed the forecast")
        if sufficient_window(comparison)["status"] != "certified":
            raise ValueError("Could not certify this pair on this runtime")
        report.replay(page)
    return report
