"""User-supplied sets of readings, with genuine close ties and render mismatches."""

from __future__ import annotations

import json

import numpy as np
import pytest

from benchmarks.decimal.analyze import analyze
from benchmarks.decimal.run import component, job, parse
from inkproof.archive import FOLDER
from inkproof.ranking import rank_numeric
from tools.check_samples import check

SOURCE = FOLDER / "relay.png"
BOX = [730, 465, 806, 501]


def test_complete_tournament_and_proofs():
    readings = ["147", ".147", "1.47", "14.7"]
    first = rank_numeric(SOURCE, BOX, readings)
    assert first["status"] == "preferred" and first["decision"] == ".147"
    assert first["minimum_changes"] == dict(lower=3, upper=3)
    assert first == rank_numeric(SOURCE, BOX, list(reversed(readings)))
    assert {r["rival"] for r in first["comparisons"]} == set(readings) - {".147"}
    for r in first["comparisons"]:
        c = r["certificate"]
        assert c["witness"]["labels"] == [".147", r["rival"]]
        assert c["preference"] == -1
        assert check(c)["lower"] >= 2
    compact = rank_numeric(SOURCE, BOX, readings, detail=False)
    assert first["decision"] == compact["decision"]
    assert all("certificate" not in r for r in compact["comparisons"])


def test_typographic_ambiguity_and_unusable_input():
    control = [730, 593, 806, 629]
    result = rank_numeric(SOURCE, control, ["147", "1 47"])
    assert result["decision"] is None and "tie" in result["blocked"]
    bad = rank_numeric(SOURCE, BOX, ["147", "14"])
    assert "digit_count" in bad["blocked"] and bad["decision"] is None
    blank = rank_numeric(np.full((30, 70), 255, np.uint8), [1, 1, 69, 29], ["08", "80"])
    assert blank["decision"] is None and not blank["ranking"]
    for alts in ([], ["147", "147"], ["1", "foo"], ["1", None], [".", ","], ["1"] * 14):
        with pytest.raises(ValueError):
            rank_numeric(SOURCE, BOX, alts)


def test_real_case_conflicts_with_held_out_gap():
    readings = ["197", ".197", "·197", "19.7"]
    r = rank_numeric(FOLDER / "quarter-18.png", [1364, 994, 1414, 1020], readings)
    # One independent font fit, not the page-specific gap estimator.
    assert r["ranking"][0]["text"] == "197"
    assert r["decision"] is None and "unstable" in r["blocked"]
    assert r["repeat"] == [2, 2]


def test_point_location_control():
    assert [
        parse(s) for s in ("12345", "123.45", "0.2345", ".12245", "1.2.3", "12345.", "123")
    ] == [-1, 3, 1, 0, None, None, None]
    img = np.full((22, 56), 255, np.uint8)
    for i in range(5):
        img[2:20, 4 + 10 * i : 8 + 10 * i] = 0
    assert component(img) == -1
    img[17:20, 29:32] = 0
    assert component(img) == 3
    # Dry-run the whole pipeline on an artificial two-row table.
    both = np.vstack([img, img])
    both[39:42, 29:32] = 255
    page = dict(
        id="demo",
        words=[
            dict(id="up", box=[0, 0, 56, 22], text="111.11"),
            dict(id="down", box=[0, 22, 56, 44], text="11111"),
        ],
    )
    ocr = {k: dict(text="11111", confidence=0.97) for k in ("up", "down")}
    rows, times, excluded = job(page, both, ocr, ocr)
    r = analyze(rows)
    assert not excluded and len(times) == 15
    assert r["result"] == "unevaluable"
    assert r["locations"]["component"]["exact"] == 2
    assert r["tracks"]["high"]["errors"] == 1
    json.dumps(r, allow_nan=False)


def test_preferred_set_verification_and_tampering():
    from copy import deepcopy
    from pathlib import Path

    from tools.check_rank import check as checked_rank

    path = Path(__file__).resolve().parents[1] / "examples"
    a = json.loads((path / "relay/rank.json").read_bytes())
    assert checked_rank(a)["preferred"] == ".147"
    for change in (
        lambda x: x["comparisons"].pop(),
        lambda x: x.update(decision="147"),
        lambda x: x["ranking"][0].update(loss=0),
        lambda x: x["comparisons"][0].update(lower=45),
    ):
        b = deepcopy(a)
        change(b)
        with pytest.raises(ValueError):
            checked_rank(b)
    with pytest.raises(ValueError):
        checked_rank(json.loads((path / "birr/rank.json").read_bytes()))
