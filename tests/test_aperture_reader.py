"""Five-view invariants on real source bytes and controlled CTC outputs."""

import json
from hashlib import sha256
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from inkproof.aperture_reader import compare_views, frame_cuts, source_context, variants
from inkproof.cli import main

CASE = (
    Path(__file__).resolve().parents[1]
    / "benchmarks/results/attribution/context/images/f069ac074d9b533d7b520eaa1b251640.png"
)
BOX = [27, 0, 153, 55]


class Example:
    alphabet = ("", "1", "2", ",")

    def __init__(self):
        self.items = iter([[1], [1], [1], [1, 2], [1, 2]])

    def infer(self, im):
        assert im.mode == "RGB"
        ids = next(self.items)
        return np.eye(4)[[0] * 9 + ids + [0] * (31 - len(ids))]


def test_view_preservation():
    gray, inner, origin = source_context(CASE, BOX)
    assert inner == BOX and origin["context_box"] == [0, 0, 180, 55]
    reads = dict(variants(gray, inner))
    assert np.array_equal(reads["wide"], gray)
    assert np.array_equal(gray, np.asarray(Image.open(CASE)))
    for key in ("paper", "left", "right", "wide"):
        assert np.array_equal(reads["original"], reads[key][:, 27:153])
    assert np.all(reads["paper"][:, :27] == 255) and np.all(reads["paper"][:, 153:] == 255)
    assert np.array_equal(reads["left"][:, :153], gray[:, :153])
    assert np.array_equal(reads["right"][:, 27:], gray[:, 27:])
    assert frame_cuts(inner, 180, 40) == (3, 17)


def test_diagnostic_is_not_a_replacement():
    gray, inner, _ = source_context(CASE, BOX)
    record = compare_views(gray, inner, Example())
    assert record["claim"] == "1" and record["classes"] == [1]
    assert record["geometry"]["status"] == "inspect" and record["geometry"]["distance"] == 10
    assert record["disagreement"] and not record["changed_on_padding"]
    assert record["sufficient_margins"] == ["right"]
    new = record["views"]["wide"]
    assert new["sha256"] == sha256(gray.tobytes()).hexdigest()
    assert new["support"] == {"literal": 0, "window": 0, "substring": 1}
    other = compare_views(gray, inner, Example(), "12")
    assert (
        other["geometry"] == record["geometry"] and other["views"]["wide"]["support"]["window"] == 1
    )
    for bad in ["", "?", 23, "1" * 33]:
        with pytest.raises(ValueError):
            compare_views(gray, inner, Example(), bad)
    with pytest.raises(ValueError):
        source_context(CASE, [1, 0, 190, 55])


def test_clip_geometry_cli(tmp_path):
    file = tmp_path / "warning.json"
    args = ["aperture", str(CASE), "--box", *map(str, BOX), "-o", str(file)]
    assert main(args) == 0
    result = json.loads(file.read_bytes())
    assert result["origin"]["box"] == BOX
    assert result["geometry"]["status"] == "inspect"
    assert main(args + ["--proof", "right"]) == 0
    rec = json.loads(file.read_bytes())
    assert rec["minimum_proved"] and len(rec["samples"]) == 646
    assert rec["sha256"] == result["geometry"]["sha256"]
