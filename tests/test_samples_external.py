"""Adversarial and direct arithmetic checks for the standalone sample verifier."""

import json
import subprocess
import sys
from base64 import b64encode
from hashlib import sha256
from itertools import combinations_with_replacement, product
from pathlib import Path
from runpy import run_path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "check_samples.py"
EXAMPLES = ROOT / "examples" / "birr"
CHECKER = run_path(str(SCRIPT))
check = CHECKER["check"]


def _example(name="grid"):
    return json.loads((EXAMPLES / f"samples-{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("name", "count", "radius"), [("grid", 91, 1), ("paper", 91, 2), ("pixel", 364, 4)]
)
def test_isolated_checker_against_witness(tmp_path, name, count, radius):
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            str(SCRIPT),
            str(EXAMPLES / f"samples-{name}.json"),
            "--witness",
            str(EXAMPLES / "witness.json"),
        ],
        check=True,
        capture_output=True,
        cwd=tmp_path,
    )
    assert json.loads(result.stdout) == {
        "sample_count": count,
        "lower": radius,
        "upper": radius,
        "preference": 1,
    }


def _tiny(src, a, b, paper, peak, cap, pin):
    # Each tiny fixture has a one-row crop, every pixel favors B and a
    # one-pixel reversal. Compute the ordinary witness independently.
    width = len(src)
    loss_a = sum((v - x) ** 2 for v, x in zip(src, a, strict=True))
    loss_b = sum((v - y) ** 2 for v, y in zip(src, b, strict=True))
    witness = {
        "box": [1, 3, 1 + width, 4],
        "schema": "inkproof.witness/1",
        "labels": ["", "X"],
        "source_sha256": sha256(bytes(src)).hexdigest(),
        "planes": [b64encode(bytes(t)).decode("ascii") for t in (src, a, b)],
        "metrics": {
            "loss_a": loss_a,
            "loss_b": loss_b,
            "gap": loss_a - loss_b,
            "favor_a": 0,
            "favor_b": width,
            "separation": sum((x - y) ** 2 for x, y in zip(a, b, strict=True)),
            "flip_pixels": 1,
            "pin_pixels": pin,
            "flip_patch": {"side": 1, "intersection": [peak, 0, peak + 1, 1], "capacity": cap},
            "strongest": {
                "xy": [peak, 0],
                "observed": src[peak],
                "replacement": 255,
                "capacity": cap,
            },
        },
    }
    return {
        "schema": "inkproof.samples/1",
        "witness": witness,
        "paper": paper,
        "rounding": "half_up",
        "preference": 1,
        "repeat": [1, 1],
        "limits": [0, 255],
        "sample_count": width,
        "lower": 0,
        "bounds": None,
        "upper": None,
        "reversal": None,
    }


def test_negative_cross_term_can_prove_a_strict_gap_and_rational_reversal():
    record = _tiny([12, 10], [15, 1], [14, 8], paper=13, peak=0, cap=486, pin=2)
    # The sole negative coefficient belongs to a positive definite 2x2
    # block with determinant 3*23 - 1 = 68. Two other views coincide.
    record.update(
        lower=1,
        bounds=[82, 22, 19, 31, 31, 30, 3, -1, 5, 5, 4, 23, 2, 2, 20, 8, 8, 8, 8, 8, 20],
        upper=1,
        limits=[9, 9],
        reversal={
            "weights": ["0", "2", "1", "0", "0", "0"],
            "changes": [[2, 3, 9]],
            "before": "31",
            "after": "-29",
            "denominator": "9",
        },
    )
    assert check(record)["lower"] == 1
    record["reversal"]["denominator"] = "3"
    with pytest.raises(ValueError, match="denominator"):
        check(record)


def test_strictly_positive_views_can_tie_in_a_mixture():
    record = _tiny([10, 7], [6, 14], [9, 12], paper=8, peak=1, cap=992, pin=2)
    record.update(
        lower=1,
        bounds=[39, 12, 14, 24, 24, 12, 1, 1, 8, 8, -1, 6, 8, 8, 4, 15, 15, 7, 15, 7, 1],
    )
    with pytest.raises(ValueError, match="positivity"):
        check(record)
    record.update(
        lower=0,
        bounds=None,
        upper=0,
        reversal={
            "weights": ["0", "1", "0", "0", "0", "1"],
            "changes": [],
            "before": "0",
            "after": "0",
            "denominator": "4",
        },
    )
    assert check(record)["upper"] == 0


def test_full_support_minimum_requires_all_six_views():
    # 6 I - 11' is positive on every proper face and vanishes at the center.
    q = [5 if i == j else -1 for i, j in combinations_with_replacement(range(6), 2)]
    assert not CHECKER["_positive"](q)
    q[-1] += 1
    assert CHECKER["_positive"](q)
    q[-1] -= 2
    assert not CHECKER["_positive"](q)


def test_global_grid_clipped_at_both_edges_and_opposite_slopes_in_one_tile():
    record = _tiny([10] * 4, [20, 0, 20, 20], [10] * 4, paper=10, peak=0, cap=4900, pin=3)
    # x=1..4 intersects three source samples. The two middle pixels share
    # a byte, so their opposite nominal slopes cancel for every fill.
    record.update(rounding="half_even", repeat=[2, 2], sample_count=3, limits=[9, 11], lower=4)
    a = [
        (20, 15, 10, 15, 15, 12),
        (0, 10, 10, 5, 5, 8),
        (20, 10, 20, 15, 15, 16),
        (20, 20, 15, 15, 15, 20),
    ]
    fills = [(x, y, y, z) for x, y, z in product(range(9, 12), repeat=3)]
    record["bounds"] = [
        min(
            sum((v - t[i]) * (v - t[j]) - (v - 10) ** 2 for v, t in zip(src, a, strict=True))
            for src in fills
        )
        for i, j in combinations_with_replacement(range(6), 2)
    ]
    assert record["bounds"][0] == 360
    assert check(record)["lower"] == 4
    record["bounds"][0] = 320  # Allowing the middle two bytes to move separately.
    with pytest.raises(ValueError, match="bounds"):
        check(record)


def test_swap_pair_and_bind_external_witness():
    record = _example()
    external = _example()["witness"]
    witness = record["witness"]
    witness["labels"].reverse()
    witness["planes"][1:] = witness["planes"][:0:-1]
    metrics = witness["metrics"]
    for a, b in (("loss_a", "loss_b"), ("favor_a", "favor_b")):
        metrics[a], metrics[b] = metrics[b], metrics[a]
    metrics["gap"] *= -1
    record["preference"] = -1
    assert check(record)["preference"] == -1
    with pytest.raises(ValueError, match="Witness mismatch"):
        check(record, external)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("schema", "inkproof.samples/2"),
        ("witness.source_sha256", "0" * 64),
        ("witness.box", [0, 0, 513, 1]),
        ("witness.box", [0, 0, 256, 256]),
        ("witness.planes.2", "invalid"),
        ("witness.metrics.gap", 50064),
        ("witness.metrics.flip_patch.capacity", 0),
        ("paper", True),
        ("preference", True),
        ("preference", -1),
        ("rounding", "half_down"),
        ("sample_count", 92),
        ("repeat", [0, 1]),
        ("repeat", [2, 100001]),
        ("repeat", [3, 2]),
        ("limits", [216, 215]),
        ("lower", 0),
        ("lower", 93),
        ("upper", None),
        ("upper", 1),
        ("bounds.4", 23122),
        ("reversal.changes.0", [683, 499, 216]),
        ("reversal.changes.0", [1368, 998, 216]),
        ("reversal.changes.0", [684, 499, 215]),
        ("reversal.changes.1.2", True),
        ("reversal.weights.0", "0"),
        ("reversal.weights.0", "01"),
        ("reversal.weights.0", "1" * 129),
        ("reversal.weights.1", "-1"),
        ("reversal.weights.1", 0),
        ("reversal.before", "0"),
        ("reversal.after", "-2288"),
        ("reversal.denominator", "2"),
    ],
)
def test_forged_certificates_fail(path, value):
    record = _example("paper")
    target = record
    *parents, key = [int(p) if p.isdigit() else p for p in path.split(".")]
    for name in parents:
        target = target[name]
    target[key] = value
    with pytest.raises(ValueError):
        check(record)


def test_correct_arithmetic_without_a_reversal_fails():
    record = _example("paper")
    record.update(lower=1, bounds=_example()["bounds"], upper=1)
    record["reversal"].update(changes=[[684, 499, 216]], after="18097")
    with pytest.raises(ValueError, match="No reversal"):
        check(record)


@pytest.mark.parametrize(
    "payload",
    [b'{"x":1,"x":2}', b"1.0", b"NaN", b"9" * 21, b" " * (2**21) + b"1"],
    ids=["duplicate", "float", "nan", "huge-integer", "oversize-file"],
)
def test_parser_rejects_ambiguous_or_large_json(tmp_path, payload):
    path = tmp_path / "bad.json"
    path.write_bytes(payload)
    with pytest.raises(ValueError):
        CHECKER["_read"](path)
