"""A selected historical failure. A local reprojection from the two original captures."""

from __future__ import annotations

import json
from pathlib import Path

from .audit import audit
from .lattice import predict_mark
from .window import sufficient_window

FOLDER = Path(__file__).resolve().parent / "demo"
NAME = "observatory-25"
TARGET = "observatory-25-r13c06"


def archive_demo(*, validate=False):
    """Verify the actual PP-OCRv6 output. Tesseract is attached after scoring."""
    page = FOLDER / (NAME + ".png")
    data = json.loads((FOLDER / (NAME + ".json")).read_text(encoding="utf8"))
    pp = data["engines"][0]["predictions"]
    words = [{**w, "text": pp[w["id"]]["text"]} for w in data["fields"]]
    report = audit(page, words, check_edges=False, title="Aberdeen · 1922")
    if report["source"]["sha256"] != data["sha256"]:
        raise ValueError("Archive scan and captures differ")
    report["example"] = {
        "kind": "archive",
        "engines": data["engines"],
        "target": TARGET,
        "source_note": "The Observatories’ Year Book, 1922 · Aberdeen · table 15 · page 25",
    }
    if validate:
        target = next(f for f in report.findings if f["ids"] == [TARGET])
        engines = report["example"]["engines"]
        if any(o["predictions"][TARGET]["text"] != "028-0" for o in engines):
            raise ValueError("This release no longer has the captured agreement")
        if target["status"] != "flag" or target["kind"] != "point":
            raise ValueError("The supplemental profile did not detect the selected discrepancy")
        evidence = target["evidence"]
        record = predict_mark(page, {w["id"]: w["box"] for w in words}, TARGET)
        record.pop("masked_page_sha256")
        if evidence.get("forecast") != record:
            raise ValueError("Holding the cell out changed the forecast")
        if sufficient_window(evidence["comparison"])["status"] != "certified":
            raise ValueError("Could not certify this pair on this runtime")
        report.replay(page)
    return report
