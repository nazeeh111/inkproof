"""Conditional source-only checks. Challenge the original support, never auto-edit it."""

import base64
import itertools
import json
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from inkproof import refit
from inkproof.cli import main
from inkproof.guard import verify_guarded
from inkproof.marks import at_margin, mark_certificate
from inkproof.webapp import _api
from inkproof.wells import DATA
from tools.check_mark import check, views
from tools.wells import MARK, MISSED, TARGET, cut, inputs, variations

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/wells"


@pytest.mark.parametrize(
    "samples",
    [
        [[57, 73], [31, 65]],
        [[255, 255], [255, 0]],
        [[250, 252], [253, 251]],
        [[0, 0], [0, 0]],
    ],
)
def test_bound_by_enumeration(samples):
    # Enumerate every erasure subset in this four-pixel mark at each exposure endpoint.
    image = np.full((4, 4), 255, np.uint8)
    image[1:3, 1:3] = samples
    c = mark_certificate(image, [1, 1, 3, 3])
    reported = check(c, crop=image.tobytes())["minimum_erased"]
    t = np.array(
        [x for face in c["stamps"] for x in views(base64.b64decode(face["ink"]), 4, 4)], dtype=float
    )
    candidates = np.vstack([t * value / 1020 for value in c["exposure_times_four"]])
    ink = (255.0 - image).ravel()
    for n in range(5):
        tie = False
        for subset in itertools.combinations([5, 6, 9, 10], n):
            victim = ink.copy()
            victim[list(subset)] = 0
            # The mark loses its strict preference only if its error reaches
            # or exceeds the loss of the blank alternative.
            if (((victim - candidates) ** 2).sum(axis=1) >= victim @ victim - 1e-8).any():
                tie = True
        assert tie == (n >= reported)


def test_real_faint_copies_and_erasure(tmp_path):
    images, _, _, rows = inputs()
    box = rows[TARGET]["box"]
    for level, page, _ in variations(images[0], box):
        d = at_margin(page, box, "4")
        if level not in (40, 20):
            assert d is None
            continue
        assert d["white_pixels"] == 112 and d["alternative"] == ".4"
        proof = d["test"]
        assert proof["mark_box"] == MARK
        assert check(proof, crop=cut(page, proof["box"]).tobytes())["minimum_erased"] >= 2
        assert at_margin(page, box, ".4") is None
        page[box[1] - 1, box[0]] = 254
        assert at_margin(page, box, "4") is None
    output = tmp_path / "mark.json"
    assert main(["mark", str(DATA / "wells.tif"), "--box", *map(str, MARK), "-o", str(output)]) == 0
    proof = json.loads(output.read_bytes())
    assert check(proof)["minimum_erased"] > 0
    for mutate in [
        lambda p: p.update(minimum_erased=0),
        lambda p: p["reversal"]["erase"].pop(),
        lambda p: p["stamps"].pop(),
        lambda p: p["exposure_times_four"].reverse(),
        lambda p: p.update(source_sha256="0" * 64),
    ]:
        broken = deepcopy(proof)
        mutate(broken)
        with pytest.raises(ValueError):
            check(broken)
    with pytest.raises(ValueError):
        check(proof, crop=b"bad")


def test_boundaries_and_malformed():
    for a, box, c in [
        (np.zeros((4, 4), np.uint8), [1, 1, 3, 3], "."),
        (np.full((4, 4), 255, np.uint8), [1, 1, 3, 3], "."),
        (np.zeros((5, 5), np.uint8), [0, 1, 4, 4], "."),
        (np.zeros((5, 5), np.uint8), [1, 1, 4, 4], "hello"),
        (np.zeros((5, 5), np.uint8), [1, 1, False, 4], "."),
        (np.zeros((5, 5), float), [1, 1, 3, 3], "."),
    ]:
        with pytest.raises(ValueError):
            mark_certificate(a, box, c)


def test_guarded_number_keeps_original_pair_and_source():
    with Image.open(EXAMPLE / "contrast/crop-3.png") as f:
        gray = np.pad(np.asarray(f), 1, constant_values=255)
    claim = [dict(id="digit", box=[1, 1, 31, 25], text="4")]
    r = verify_guarded(gray, claim, check_edges=False)
    item = r.findings[0]
    assert item["status"] == "flag" and item["suggestion"] is None
    assert item["evidence"]["challenge"]["original_status"] == "supported"
    assert refit(r, gray)["refitted"]
    c = verify_guarded(gray, claim, check_edges=False, embed=False, detail=False)
    assert c["summary"] == r["summary"]
    assert refit(c, gray)["refitted"]
    assert "source" not in c.findings[0]["evidence"]["challenge"]["test"]
    item["evidence"]["challenge"]["test"]["minimum_erased"] = 0
    with pytest.raises(ValueError, match="differ"):
        refit(r, gray)


def test_real_guarded_pair_and_http():
    case = json.loads((DATA / "wells.json").read_bytes())
    r = verify_guarded(DATA / "wells.tif", case["claims"], check_edges=False, pages=[1, 2])
    missed = next(f for f in r.findings if f["ids"] == [MISSED])
    assert missed["status"] == "abstain"
    assert missed["suggestion"] is None
    assert missed["evidence"]["challenge"]["kind"] == "opening"
    assert missed["evidence"]["challenge"]["original_status"] == "supported"
    assert r.replay(DATA / "wells.tif")["pages"] == 2
    raw = (EXAMPLE / "contrast/crop-0.png").read_bytes()
    out = _api(
        {
            "source": base64.b64encode(raw).decode(),
            "profile": "guarded",
            "claims": [{"text": "4", "id": "x", "box": [0, 0, 30, 24]}],
        }
    )
    assert out["settings"]["profile"] == "guarded/1"


def test_shared_ink_is_not_independent_evidence():
    gray = np.full((60, 160), 255, dtype=np.uint8)
    # The word boxes have the intended order, but one mark is double-claimed.
    gray[20:35, 14:28] = 0
    gray[20:35, 63:72] = 0
    regions = [
        {"id": k, "box": [x, 15, x + 30, 40], "text": "x", "mode": "region"}
        for k, x in (("a", 6), ("b", 52), ("copy", 54))
    ]
    r = verify_guarded(
        gray,
        dict(
            words=regions,
            coverage=True,
            relations=[
                {"kind": "field", "ids": ["a"], "value": "x"},
                {"kind": "order", "ids": ["a", "b"]},
                {"kind": "order", "ids": ["b", "a"]},
            ],
        ),
    )
    obs = next(f for f in r.findings if f["ids"] == ["a", "b"])
    assert (
        obs["status"] == "abstain"
        and obs["evidence"]["ownership"]["original_status"] == "supported"
    )
    assert next(f for f in r.findings if f["kind"] == "field")["status"] == "supported"
    assert next(f for f in r.findings if f["ids"] == ["b", "a"])["status"] == "flag"
    assert refit(r, gray)["refitted"]
