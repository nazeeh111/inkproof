"""Replay the actual agreement, the counter-intervention and the false support."""

from __future__ import annotations

import json
from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from inkproof import audit, refit, sufficient_window
from inkproof.cli import main
from inkproof.webapp import example
from inkproof.wells import DATA
from tools.check_opening import check
from tools.wells import MARK, MISSED, TARGET, cut, inputs, lines, variations

HERE = Path(__file__).resolve().parents[1] / "examples/wells"


def test_raw_contrast_capture_and_source_binding():
    images, claims, pages, rows = inputs()
    case = json.loads((DATA / "wells.json").read_bytes())
    assert case["members"] == pages and case["claims"] == claims
    assert case["references"] == {TARGET: ".4", MISSED: "5.37"}
    assert rows[TARGET]["confidence"] == {"ppocr": 0.99934, "tesseract": 0.39}
    assert int(np.sum(cut(images[0], MARK) == 0)) == 22
    history = case["experiment"]["runs"]
    directory = HERE / "contrast"
    jobs = lines(directory / "coordinates.jsonl")
    for i, (level, gray, patch) in enumerate(variations(images[0], rows[TARGET]["box"])):
        result = history[i]
        assert result["contrast"] == level
        assert sha256(patch.tobytes()).hexdigest() == result["crop_sha256"]
        assert sha256(gray.tobytes()).hexdigest() == result["gray_sha256"]
        assert np.sum(gray != images[0]) == result["changed"] == (0 if i == 0 else 22)
        file = directory / jobs[i]["image"]
        with Image.open(file) as raw:
            assert np.array_equal(raw, patch)
        for reader in ("ppocr", "tesseract"):
            record = lines(directory / (reader + ".jsonl"))[i]
            assert record["id"] == jobs[i]["id"]
            assert sha256(file.read_bytes()).hexdigest() == record["sha256"] == jobs[i]["sha256"]
            word = record["words"][0]
            assert result["readers"][reader] == {"text": word["text"], "score": word["confidence"]}
        for pad in result["borders"]:
            larger = cut(gray, pad["box"])
            assert larger.size == patch.size + pad["added_white"]
            assert np.count_nonzero(larger != 255) == np.count_nonzero(patch != 255)


def test_white_border_can_change_the_verdict():
    images, claims, _, rows = inputs()
    case = json.loads((DATA / "wells.json").read_bytes())
    trial = case["experiment"]["runs"][3]
    assert all(v["text"] == "4" and v["score"] > 0.95 for v in trial["readers"].values())
    _, page, _ = next(v for v in variations(images[0], rows[TARGET]["box"]) if v[0] == 40)
    words = claims["pages"][0]["words"]
    for i, expected in enumerate([trial, trial["borders"][0]]):
        if i:
            next(w for w in words if w["id"] == TARGET)["box"] = expected["box"]
            assert expected["added_white"] == 112
        report = audit(page, words, detail=False, embed=False, check_edges=False)
        found = next(f for f in report.findings if f["ids"] == [TARGET])
        assert found["status"] == expected["status"] == ("flag" if i else "supported")
        assert found["suggestion"] is None


def test_pair_and_adverse_certificate(tmp_path):
    report = example("wells", validate=True)
    source = DATA / "wells.tif"
    assert report["summary"]["fields"] == 181 and refit(report, source)["refitted"]
    cases = {f["ids"][0]: f for f in report.findings}
    assert cases[TARGET]["suggestion"] == ".4"
    disputed = cases[MISSED]["evidence"]["comparison"]
    assert disputed["labels"] == ["5.87", "5.37"] and disputed["preference"] == -1
    assert sufficient_window(disputed)["status"] == "certified"
    record = report.save(tmp_path / "wells.json")
    result = tmp_path / "opening.json"
    assert main(["opening", str(record), MISSED, "--page", "2", "-o", str(result)]) == 0
    cert = json.loads(result.read_bytes())
    assert check(cert, comparison=disputed)["k"] >= 1
    assert main(["opening", str(record), TARGET]) == 2
    broken = deepcopy(cert)
    broken["cut"].pop()
    with pytest.raises(ValueError):
        check(broken, comparison=disputed)
    with pytest.raises(ValueError):
        example("absent")


def test_stored_witness_can_be_checked_without_font_libraries():
    pair = json.loads((HERE / "comparison.json").read_bytes())
    cert = json.loads((DATA / "opening.json").read_bytes())
    result = check(cert, comparison=pair)
    assert (result["k"], result["shared_k"], result["seed_count"]) == (6, 3, 39)
    assert result["sensitivity"]["bands"][2]["seed_count"] == 0
    assert min(q["min_a"] for q in result["crossings"]) == 157
    assert max(q["max_b"] for q in result["crossings"]) == 93
    bad = deepcopy(cert)
    bad["shared"]["crossings"][0]["min_a"] += 1
    with pytest.raises(ValueError):
        check(bad, comparison=pair)
