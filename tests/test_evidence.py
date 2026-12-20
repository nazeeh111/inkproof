"""Source binding, ownership sensitivity and large ordered evidence."""

from __future__ import annotations

import base64
import json
from itertools import product
from pathlib import Path

import numpy as np
import pytest

from inkproof.cli import main
from inkproof.contamination import _trials, border_envelope
from inkproof.evidence import inspect_evidence
from inkproof.frontier import ordered_pattern
from inkproof.leading import _best
from inkproof.runs import force_runs
from inkproof.webapp import _evidence_api
from tools import check_disclosure, check_leading, check_runs

ROOT = Path(__file__).resolve().parents[1]
VIEW = ROOT / "benchmarks/birr-pairs/views/6d21b3e9b6415e7ab2973fbcbc5077a2.png"
RULE = ROOT / "benchmarks/gazette/blind/images/e1d9d1177db55f2e337e36f6f6863fb4.png"


@pytest.mark.parametrize(("noisy", "expected"), [(False, 4329), (True, 673)])
def test_long_pattern_without_full_state_space(noisy, expected):
    target = "P".join("A" if i in (3, 20) else "T" for i in range(21))
    word = "".join((("TPT" if c == "T" else c) if noisy else c) * 10 for c in target)
    raw = np.full((23, len(word)), 255, dtype=np.uint8)
    for i, c in enumerate(word):
        if c != "P":
            raw[0 if c == "T" else -1, i] = 0
    receipt = ordered_pattern(raw, 20, 3, zone=[16, 23], levels=[80, 176], budget=8)
    checked = check_disclosure.check(receipt, raw.tobytes())
    assert checked["distance"] >= 9
    count = force_runs(raw, 21, budget=8)
    check_runs.verify(count, raw.tobytes())
    assert checked["observations"] == expected == count["observations"]


def test_edge_assignments_equal_explicit_union():
    # Only the three marked sites in the upper-left corner can be foreign.
    a = np.full((12, 13), 255, dtype="u1")
    a[0, 1] = 0
    a[1, 2] = 0
    a[2, 1] = 140
    a[2:10, 5:7] = 0
    a[2:10, 10:12] = 0
    r = border_envelope(a, 2, levels=(80, 176), budget=1, rim=1)
    assert r["affected_possible"] == 3
    best = []
    first = []
    for bits in product([False, True], repeat=3):
        b = a.copy()
        for remove, (x, y) in zip(bits, [(1, 0), (2, 1), (1, 2)], strict=True):
            if remove:
                b[y, x] = 255
        # The frame, observations off the border and thresholds stay fixed.
        rows = _trials(b <= 80, b < 176, r["zones"], 2, 1)
        best.append([v["distance"] for v in rows["trials"]])
        first.append(_best(b <= 80, b >= 176, r["zones"]["body"])[0])
    assert [v["distance"] for v in r["envelope"]["trials"]] == np.min(best, axis=0).tolist()
    assert min(first) == r["first"]["envelope"]


def test_real_border():
    r = inspect_evidence(RULE, kind="ownership", digits=4, budget=2)
    assert r["status"] == "abstain" and r["reason"] == "depends_on_ownership"
    e = r["evidence"]
    assert e == json.loads((ROOT / "examples/434/rule.json").read_bytes())
    assert e["full"]["compatible"] == [2]
    assert e["envelope"]["compatible"] == [-1, 2, 3]
    assert e["envelope"]["trials"][4]["distance"] == 0
    assert e["removed"]["compatible"] == [-1, 3]
    assert inspect_evidence(RULE, kind="ownership", digits=4, budget=2, rim=0)["status"] == "unique"


def test_minimal_api_and_cli(tmp_path):
    loc = [12, 6, 68, 38]
    crop = (ROOT / "examples/434/crop.gray").read_bytes()
    opt = dict(box=loc, pale=True, style="raised", budget=2)
    r = inspect_evidence(VIEW, **opt)
    h = _evidence_api(dict(**opt, source=base64.b64encode(VIEW.read_bytes()).decode()))
    assert h == r
    assert r["status"] == "forced" and r["origin"]["box"] == loc
    assert check_leading.check(r["evidence"], crop)["minimum_checked"]
    assert r["evidence"]["observations"] == 126
    result = tmp_path / "raw.json"
    assert (
        main(
            [
                "evidence",
                str(VIEW),
                "--box",
                *map(str, loc),
                "--pale",
                "--budget",
                "2",
                "--style",
                "raised",
                "--bare",
                "-o",
                str(result),
            ]
        )
        == 0
    )
    assert json.loads(result.read_bytes()) == r["evidence"]
    opt["budget"] = 1
    simple = inspect_evidence(VIEW, kind="runs", runs=4, **opt)
    assert simple["status"] == "forced"
    check_runs.verify(simple["evidence"], crop)
    typed = inspect_evidence(VIEW, kind="pattern", digits=3, **opt)
    assert check_disclosure.check(typed["evidence"], crop, minimum=True)["minimum_checked"]
    opt["budget"] = 2
    assert inspect_evidence(VIEW, kind="pattern", digits=3, **opt)["status"] == "abstain"


def test_contract_rejections():
    for args in [
        dict(digits=1),
        dict(body=[1, 999]),
        dict(kind="runs"),
        dict(kind="ownership"),
        dict(kind="pattern", digits=True),
        dict(budget=True),
        dict(pale=True, levels=(1, 2)),
        dict(box=[-1, 0, 1, 2]),
        dict(kind="x"),
    ]:
        with pytest.raises(ValueError):
            inspect_evidence(VIEW, **args)
    with pytest.raises(ValueError):
        _evidence_api(dict(source="", path="unsafe"))
    with pytest.raises(ValueError):
        _evidence_api(dict(source=""))
    assert inspect_evidence(np.full((2, 3), 160, dtype="u1"))["status"] == "abstain"


def test_preserved_conditional_decoder():
    from inkproof import conditional

    assert (
        Path(conditional.__file__).read_bytes()
        == (ROOT / "benchmarks/separator/ctc.py").read_bytes()
    )
