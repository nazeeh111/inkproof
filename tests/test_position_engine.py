"""Require byte-exact interoperability of the local point solver and independent checkers."""

import shutil
import subprocess

import numpy as np
import pytest

from tools import check_exposure, check_positions
from tools.check_position_web import ENGINE, compare, public_cases

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(not NODE, reason="Install Node 18+ to cross-check offline exports")


def test_public_crops():
    records = compare(public_cases())
    assert len(records) == 8
    assert all(r["trials"] for r in records.values())


def test_shared_cutoff_and_sparse_separation():
    # A faint dot is linked to a digit by a darker stroke outside the point zone.
    # Varying the cutoff independently can keep the dot and discard the stroke.
    a = np.full((14, 14), 240, np.uint8)
    a[1:13, 10:12] = 20
    a[9:12, 2] = 180
    a[3, 3:10] = 160
    glyphs = np.full((19, 32), 255, np.uint8)
    for x in (8, 17, 26):
        glyphs[2:17, x : x + 4] = 0
    glyphs[14:17, 1:4] = 0
    records = compare(
        [(g, a, 1, dict(drift=g, levels=[130, 211], budget=0)) for g in (None, 0, 10, 11)]
        + [("gap", glyphs, 3, {}), ("shared", glyphs, 3, dict(drift=0))]
    )
    assert records[None]["compatible"] == records[11]["compatible"] == [-1, 0]
    assert records[0]["compatible"] == records[10]["compatible"] == [-1]
    assert records["gap"]["separation"] == records["shared"]["separation"]
    records[0]["cover"][0][2][0] += 1
    with pytest.raises(ValueError, match="lower bounds"):
        check_exposure.check(records[0])
    records["gap"]["trials"][0]["mask"] = records["gap"]["trials"][1]["mask"]
    with pytest.raises(ValueError, match="mask cost"):
        check_positions.check(records["gap"])


def test_extents_trimming_and_no_fit():
    tiny = np.zeros((7, 1), np.uint8)
    flat = np.full((11, 7), 151, np.uint8)
    trimmed = np.full((21, 19), 230, np.uint8)
    trimmed[4:14, 1:11] = 0
    trimmed[0, 0] = trimmed[-1, -1] = 0
    sparse = np.full((9, 19), 255, np.uint8)
    sparse[0, 0] = sparse[-1, -1] = 0
    cases = [
        ("flat", flat, 1, {}),
        ("flat-shared", flat, 1, dict(drift=0)),
        ("no-ink", flat, 1, dict(levels=[100, 200], drift=1)),
        ("six", tiny[:6], 1, dict(levels=[0, 1])),
        ("seven", tiny, 1, dict(levels=[0, 1], drift=0)),
        ("impossible", tiny, 2, dict(levels=[0, 255], drift=127)),
        ("trim", trimmed, 4, dict(style="raised", budget=32768)),
        ("binary", sparse, 1, {}),
    ]
    records = compare(cases)
    assert records["flat"]["reason"] == records["flat-shared"]["reason"] == "low_contrast"
    assert records["six"]["reason"] == records["no-ink"]["reason"] == "short"
    assert records["seven"]["compatible"] == [-1]
    assert records["impossible"]["reason"] == "outside_model"
    assert records["trim"]["zones"]["vertical_extent"] == [4, 14]
    assert records["binary"]["levels"] == [191, 239]


def test_randomized_small_crops():
    rng = np.random.default_rng(419)
    cases = []
    for i in range(32):
        h, w = map(int, rng.integers([7, 2], [19, 24]))
        crop = rng.integers(93, 119, size=(h, w), dtype=np.uint8)
        crop[:, -1] = 20
        opts = dict(
            style=("baseline", "raised")[(i // 4) % 2],
            budget=int(rng.integers(0, 12)),
            drift=(None, 0, 3, 7)[i % 4],
            levels=[99, 115],
        )
        cases.append((i, crop, 1 + i % 5, opts))
    compare(cases)


def test_sparse_intervals_and_tied_optima():
    # Alternate empty columns with sparse runs. The dominating repair can
    # switch between missing body rows and missing columns as a span widens.
    rng = np.random.default_rng(241)
    cases = []
    for i in range(12):
        h, w = 7 + i, 29 + 2 * i
        crop = rng.choice(np.array([0, 132, 255, 255, 255], np.uint8), size=(h, w))
        crop[:, rng.random(w) < 0.52] = 255
        crop[:, 0] = 0
        opts = dict(
            levels=[100, 200], drift=(None, 0, 2)[i % 3], style=("baseline", "raised")[i % 2]
        )
        cases.append((i, crop, 1 + i, opts))
    compare(cases)


def test_commonjs_limits_and_bad_inputs():
    subprocess.run(
        [
            NODE,
            "-e",
            """
            const assert = require('node:assert/strict');
            const {solve, band} = require(process.argv[1]);
            const gray = new Uint8ClampedArray(77);
            const valid = [gray,11,7,1];
            for (const opts of [
              {style:'middle'}, {budget:-1}, {budget:true}, {budget:32769},
              {levels:[10,10]}, {levels:[0,256]}, {levels:[3.5,6]}, {levels:['1',3]},
              {drift:-1}, {drift:false}, {drift:128}, {drift:1, levels:[0,2]}
            ]) assert.throws(() => solve(...valid,opts));
            for (const n of [false,0,1.5,13]) assert.throws(() => solve(gray,11,7,n));
            assert.throws(() => solve(gray,10,7,1));
            assert.throws(() => solve(new Uint8Array(257*7),257,7,1));
            assert.throws(() => solve(new Uint8Array(129),1,129,1));
            assert.throws(() => band(new Int8Array(12)));
            assert.throws(() => band(new Uint8Array()));
            const big = [new Uint8Array(32768),256,128,12];
            assert.throws(() => solve(...big,{levels:[0,255],drift:0}), /narrower/);
            assert.equal(solve(...big,{levels:[0,1]}).trials.length,13);
            """,
            str(ENGINE),
        ],
        check=True,
        timeout=15,
    )
