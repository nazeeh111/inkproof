"""Negative controls added after a pre-inference review of the decision rules."""

import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import pytest

from benchmarks.aperture import evaluate, seal
from benchmarks.aperture.captures import manifest, signals
from benchmarks.aperture.decisions import queue_gain
from benchmarks.aperture.metrics import COMPARISONS, rank, sensitivity
from benchmarks.aperture.pairs import transitions, validate_mapping
from benchmarks.aperture.predict import sha
from benchmarks.aperture.provenance import configuration, validate_job
from inkproof.aperture import aperture_test
from inkproof.context import VIEWS

ROOT = Path(__file__).resolve().parents[1]


def test_ap_and_absolute_recall_can_conceal_regression_at_fixed_effort():
    # Three errors per scan. Original ranking includes three more at the
    # same score. Priority moves one error per scan into a low-scoring tie.
    rows = []
    for i in range(3360):
        scan = i % 37
        rank_in_scan = i // 37
        error = rank_in_scan < 3
        high = rank_in_scan < 2
        rows.append(
            dict(
                id=f"{int(error and not high)}-{i:04d}",
                scan=scan,
                wrong=error,
                scores=dict(priority=int(high), **{k: int(rank_in_scan < 6) for k in COMPARISONS}),
            )
        )
    m = {k: rank(rows, k) for k in ("priority", "mean", "weakest", "literal")}
    assert m["priority"]["ap"] == pytest.approx(2 / 3 + 37 / 3360)
    assert m["mean"]["ap"] == 0.5
    assert m["priority"]["review"][10]["recall"] >= 0.60
    assert sensitivity(rows, draws=40)["difference"]["best_original"]["boot"]["low"] > 0.17
    assert queue_gain(m) == {"proposed": 74, "best_original": 111, "gain": -37}


def test_empty_after_stripping_cannot_be_declared_low_risk():
    sample = bytes([255, 0] * 200)
    inner = [5, 0, 15, 20]
    support = dict(literal=0.999, window=0.999, substring=0.999)
    row = dict(
        id="x",
        original_sha256="t",
        inner=inner,
        geometry=aperture_test(sample, inner, width=20),
        views={
            k: dict(
                greedy=dict(text=" ", confidence=0.999, glyph_scores=[0.999]),
                support=support.copy(),
            )
            for k in VIEWS
        },
    )
    other = dict(text=" ", confidence=0.8)
    item = signals(row, other, other, sample, 20)
    assert item["unsupported"] and not item["reads"]["original"]
    assert item["scores"]["priority"] == 1


def records():
    common = dict(
        scan_sha256="source",
        page_sha256="page",
        table=0,
        cell=1,
        xml_id="id",
        cell_extrema=[0, 0, 19, 9],
        line_extrema=[3, 1, 12, 8],
    )
    a, b, c = {}, {}, []
    for i in ("1", "2"):
        original = dict(common, key=i, scan=i, label="470", id="old" + i, box=[1, 0, 18, 10])
        pair = dict(
            id="new" + i,
            primary_id=original["id"],
            key=i,
            box=[3, 0, 13, 10],
            extended=[0, 0, 18, 10],
            inner=[3, 0, 13, 10],
        )
        a[pair["id"]] = dict(original | pair, primary_box=original["box"])
        b[original["id"]] = original
        c.append(pair)
    return a, b, c


def test_bijection_and_paired_changes():
    a, b, c = records()
    pairs = validate_mapping(a, b, c, count=2, scans=2)
    with pytest.raises(ValueError, match="scan count"):
        validate_mapping(a, b, c, count=2, scans=37)
    for item in (a["new1"], c[0]):
        item["primary_id"] = "old2"
    with pytest.raises(ValueError):
        validate_mapping(a, b, c, count=2, scans=2)
    a, b, c = records()
    b["old1"]["label"] = "47"
    with pytest.raises(ValueError, match="references"):
        validate_mapping(a, b, c, count=2, scans=2)
    a, b, c = records()
    for data, wrong in ((a, "new1"), (b, "old2")):
        for k, r in data.items():
            r["wrong"] = k == wrong
            r["scores"] = {name: int(k == wrong) for name in ["priority", *COMPARISONS]}
    result = transitions({"line": list(a.values()), "formula": list(b.values())}, pairs)
    assert result["correctness"] == {"right_to_wrong": 1, "wrong_to_right": 1}
    assert result["queues"]["priority"]["both_hits"] == 0


def test_config_mismatch_rejected(tmp_path):
    pin = tmp_path / "lock"
    pin.write_bytes(b"placeholder")
    for engine in ("vision", "tesseract", "pp"):
        path = (
            ROOT
            / f"benchmarks/results/aperture/development/captures/development-{engine}-0/runtime.json"
        )
        meta = json.loads(path.read_bytes())
        reference = {engine: configuration(engine, meta)}
        run = {
            **{k: meta[k] for k in ["panel", "engine", "part", "parts"]},
            "commit": "a" * 40,
            "run": "10",
            "attempt": "1",
            "lock": sha(pin),
            "runtime_sha256": sha(path),
        }
        with patch("benchmarks.aperture.provenance.LOCK", pin):
            validate_job(run, meta, reference, sha(path))
            edited = deepcopy(meta)
            edited["settings"]["model"] = "other"
            with pytest.raises(ValueError, match="settings"):
                validate_job(run, edited, reference, sha(path))


def fake_receipts(root):
    rows = [{"id": str(i)} for i in range(3360)]
    for panel in ("formula", "line"):
        base = root / panel
        for i in range(4):
            out = base / "captures" / f"worker-{i}"
            out.mkdir(parents=True)
            for name in ("predictions.jsonl", "runtime.json", "provenance.json"):
                (out / name).write_bytes(b"test")
        (base / "priorities.jsonl").write_text("".join(seal.encode(r) + "\n" for r in rows))
        (base / "CAPTURES.sha256").write_bytes(manifest(base))
    (root / "PREDICTIONS.json").write_text("{}")
    return rows


@pytest.mark.parametrize(
    "fault", ["missing_other", "undeclared_jev", "revision", "modified", "missing_receipt"]
)
def test_controls_fail_before_access_to_either_key(tmp_path, fault):
    rows = fake_receipts(tmp_path)
    shard = tmp_path / "formula/captures/worker-1/predictions.jsonl"
    if fault == "missing_other":
        shard.rename(shard.parent.parent.parent / "removed")
    if fault == "modified":
        shard.write_bytes(b"changed")
    if fault == "missing_receipt":
        (tmp_path / "formula/CAPTURES.sha256").rename(tmp_path / "removed")

    def check(folder, panel, settings):
        return "team", ("new" if fault == "revision" and panel == "line" else "old")

    with (
        patch.object(evaluate, "_read_ref") as ref,
        patch.object(evaluate, "verified", side_effect=lambda: seal.verified(tmp_path)),
        patch.object(seal, "verify", return_value={"settings": {}}),
        patch.object(seal, "job_checks", side_effect=check),
        patch.object(seal, "bind", return_value=rows),
    ):
        with pytest.raises((OSError, ValueError)):
            evaluate.evaluate("line")
        ref.assert_not_called()
