"""Known synthetic geometry for the location controls. No new scans required."""

import json

import numpy as np
import pytest

from benchmarks.boundary.analyze import analyze, safety
from benchmarks.boundary.collect import heuristics, measure
from benchmarks.boundary.generate import derive


def sample():
    patch = np.full((18, 43), 255, np.uint8)
    patch[2:16, 1:5] = 0
    patch[7:10, 8:11] = 0
    patch[2:16, 16:19] = 0
    patch[2:16, 24:27] = 0
    patch[2:16, 32:35] = 0
    return patch


def test_geometry():
    patch = sample()
    data, arr = derive(patch, "1·111", "id")
    assert data["digits"] == "111" and data["gray_pixels"] == 9
    for v in arr.values():
        assert np.array_equal(np.sort(v.ravel()), np.sort(arr["halo"].ravel()))
        assert np.sum(v == 170) == 9
    assert heuristics(arr["point"]) == dict(isolated=True, central=True)
    assert heuristics(arr["dust"]) == dict(isolated=True, central=False)
    assert heuristics(arr["halo"]) == dict(isolated=False, central=False)
    assert derive(patch, "1·11", "id") == "spans"
    assert derive(patch, "111", "id") == "format"
    patch[:, 9:11] = 255
    assert derive(patch, "1·111", "id") == "point"


def test_costs():
    data, crops = derive(sample(), "1·111", "id")
    pos = crops["point"]
    claim = dict(id="id", box=[3, 3, pos.shape[1] + 3, pos.shape[0] + 3], text="111")
    result, costs = measure(np.pad(pos, 3, constant_values=255), [claim], "guarded")
    assert costs["fields"] == 1
    assert result["id"]["guard"] == "margin"
    assert result["id"]["status"] == "flag"
    json.dumps(result, allow_nan=False)
    with pytest.raises(ValueError):
        measure(pos, [{**claim, "truth": "·111"}], "guarded")


def test_accounting():
    rows = []
    for key in ("controlled", "ppocr", "tesseract", "point", "dust", "halo"):
        bad = key == "point"
        methods = {}
        for m in ("visual", "table", "guarded", "padded"):
            methods[m] = {
                "status": "flag" if m == "guarded" and bad else "supported",
                "score": 0.6,
                "proposal": "·111",
                "suggestion": None,
            }
        rows.append(
            dict(
                page="q",
                id="f",
                track=key,
                reads={"ppocr": "111", "tesseract": "111"},
                confidence={"ppocr": 0.99, "tesseract": 0.90},
                truth="·111" if bad else "111",
                claim="111",
                methods=methods,
                controls=dict.fromkeys(("ppocr", "tesseract", "central", "isolated"), False),
            )
        )
    out = analyze(rows)
    json.dumps(out, allow_nan=False)
    group = out["matched"]["high_agreement"]
    assert group["n"] == 1 and group["guarded"]["all_three_correct"] == 1
    assert group["result"] == "unevaluable"
    assert safety([rows[0]] * 50 + [rows[3]] * 10)["result"] == "met"
    with pytest.raises(ValueError):
        analyze(rows[:-1])
