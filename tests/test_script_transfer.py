"""Checks for the locked transfer analysis, including the published article crops."""

from __future__ import annotations

import json
from collections import Counter

import numpy as np
import pytest

from benchmarks.script_transfer import analyze as a


@pytest.fixture
def archive(pytestconfig):
    base = pytestconfig.rootpath / "benchmarks"
    return base / "placement-panel" / "sealed", base / "results" / "script_transfer"


def triple(gid, arm="matched"):
    return [
        {
            "id": f"{gid}_{k}",
            "document": f"paper_{gid}",
            "arm": arm,
            "set": gid,
            "operand": "1",
            "position": k,
            "blind_boxes": [[0, 0, 8, 20], [8, 0, 16, 20]],
            "blind": {m: k for m in a.METHODS},
        }
        for k in a.POSITIONS
    ]


def test_archive_is_bound_and_reports_the_registered_failure(archive):
    arms = a.bind(*archive)
    result = a.report(arms)
    assert not result["success"]
    assert result["statuses"] == {"matched": "unevaluable", "challenge": "missed"}
    assert result["articles"] == 23 and result["records_per_track"] == 105
    for arm, expected in (("matched", (25, 1, 7, 7)), ("challenge", (48, 1, 23, 8))):
        for track in a.TRACKS:
            metrics = result[track][arm]["methods"]
            trim = metrics["trim"]
            assert tuple(trim[k] for k in ("correct", "wrong", "abstain", "complete")) == expected
            assert set(metrics) == set(a.METHODS)
            for stats in metrics.values():
                assert stats["correct"] + stats["wrong"] + stats["abstain"] == stats["records"]
                for counts in stats["claims"].values():
                    assert sum(counts.values()) == stats["records"]
                for name in ("false_support", "false_flags"):
                    assert sum(x[name] for x in stats["claims"].values()) == stats["wrong"]
        methods = result["blind"][arm]["methods"]
        assert methods["raw"]["coverage"] == 0
        assert methods["raw"]["selective_accuracy"] is None
        assert methods["box"]["correct"] == len(arms[arm])
        assert result["track_changes"][arm]["trim"] == 0
    challenge = result["blind"]["challenge"]
    assert not challenge["criteria_if_primary"]["checks"]["selective_98"]
    assert challenge["methods"]["trim"]["selective_accuracy"] == 48 / 49
    assert all(x["status_if_primary"] == "missed" for x in challenge["omit_article"].values())
    misses = {(r["track"], r["id"]): r for r in a.missed_targets(arms)}
    for groups in arms.values():
        for group in groups:
            for r in group:
                for track in a.TRACKS:
                    wrong = misses.get((track, r["id"]), {}).get("misses", {})
                    assert {m: wrong.get(m, r["position"]) for m in a.METHODS} == r[track]


def test_replica_may_change_the_clock_only_with_bound_streams(archive, tmp_path):
    _, results = archive
    for name in a.PREDICTIONS:
        (tmp_path / name).write_bytes((results / name).read_bytes())
    path = tmp_path / "runtime.json"
    env = json.loads(path.read_bytes())
    env["native"]["elapsed"] += 0.25
    path.write_text(json.dumps(env))
    with pytest.raises(ValueError, match="runtime"):
        a.predictions(tmp_path, False)
    assert a.predictions(tmp_path, True) == a.predictions(results, False)
    env["blind"]["input"] = "0" * 64
    path.write_text(json.dumps(env))
    with pytest.raises(ValueError, match="Inconsistent"):
        a.predictions(tmp_path, True)
    (tmp_path / "native.jsonl").write_bytes(b"")
    with pytest.raises(ValueError, match="native.jsonl"):
        a.predictions(tmp_path, True)


def test_disjoint_triples_and_matched_operand():
    g = triple("x")
    g[1]["operand"] = "2"
    with pytest.raises(ValueError, match="operands"):
        a.group_records(g)
    for r in g:
        r["arm"] = "challenge"
    assert a.group_records(g)["challenge"] == [g]
    g[1]["blind_boxes"][0][2] += 1
    with pytest.raises(ValueError, match="unequal"):
        a.group_records(g)
    with pytest.raises(ValueError, match="balance"):
        a.group_records(g[:2])
    with pytest.raises(ValueError, match="Duplicate"):
        a.keyed([g[0], g[0]])


def test_one_wrong_call_and_one_abstention_have_distinct_claim_costs():
    g = triple("x")
    g[0]["blind"]["trim"] = "sub"
    g[2]["blind"]["trim"] = None
    stats = a.measure([g], "blind", "trim")
    assert stats["accuracy"] == 1 / 3 and stats["selective_accuracy"] == 1 / 2
    assert stats["complete"] == 0
    p = stats["claims"]
    assert p["super"]["false_flags"] == p["sub"]["false_support"] == 1
    assert p["baseline"]["withheld_true"] == 1
    assert p["baseline"]["true_flags"] == 2
    assert p["baseline"]["false_flags"] == p["baseline"]["false_support"] == 0


def test_exact_gates_include_thresholds_and_keep_small_arms_unevaluable():
    groups = [triple(str(i)) for i in range(20)]
    for i, j in ((0, 0), (1, 0), (2, 0), (3, 0), (4, 1), (4, 2)):
        groups[i][j]["blind"]["trim"] = None
    trim = a.measure(groups, "blind", "trim")
    assert (trim["correct"], trim["complete"], trim["recovery"]["super"]) == (54, 15, 0.8)
    assert a.decision("matched", trim, {"correct": 45})["status"] == "met"
    assert a.decision("matched", trim, {"correct": 46})["status"] == "missed"
    small = a.measure(groups[5:16], "blind", "trim")
    assert a.decision("matched", small, {"correct": 0})["status"] == "unevaluable"
    assert a.decision("challenge", small, {"correct": 0})["status"] == "met"
    empty = a.measure([], "blind", "trim")
    assert empty["accuracy"] is None
    assert a.decision("challenge", empty, {"correct": 0})["status"] == "unevaluable"


def test_article_omission_removes_entire_cross_article_groups():
    groups = [triple(k) for k in ("a", "b", "c")]
    groups[0][0]["document"] = groups[0][2]["document"] = groups[1][1]["document"] = "mixed"
    rec = a.omit_article(groups, "mixed", "blind", "matched")
    assert rec["removed_sets"] == ["a", "b"] and rec["triples_left"] == 1
    assert rec["trim"]["correct"] == 3


def test_resampling_uses_the_best_cue_in_each_draw():
    groups = [triple("a"), triple("b")]
    for i, g in enumerate(groups):
        for r in g:
            for m in a.SIMPLE:
                if m != a.SIMPLE[i]:
                    r["blind"][m] = None
    samples = a.paired(groups, "blind")["samples"]
    # Picking one simple cue once would admit a six-record gap.
    draws = np.random.default_rng(854).multinomial(2, [0.5, 0.5], 4000)
    expected = Counter(str(int(6 - 3 * max(d))) for d in draws)
    assert samples["delta_best_simple"]["histogram"] == dict(expected)
    assert set(expected) == {"0", "3"}
    assert samples["delta_raw"]["histogram"] == {"0": 4000}


def test_witness_uses_one_joint_budget_and_checks_edit_polarity():
    gray = np.zeros((7, 2), dtype="uint8")
    boxes = [[0, 0, 1, 7], [1, 0, 2, 7]]
    event = {
        "threshold": 80,
        "first": {"insert": [], "remove": [[0, 0]], "ink": 6, "t": 2, "interval": [3, 4]},
        "second": {"insert": [], "remove": [[1, 6]], "ink": 6, "t": 2, "interval": [2, 3]},
    }
    assert a.check_witness(event, gray, boxes) == {"minus": 32, "plus": 68}
    event["second"].update(remove=[[1, 6], [1, 5]], ink=5, interval=[2, 2])
    with pytest.raises(ValueError, match="More than two"):
        a.check_witness(event, gray, boxes)
    gray[0, 0] = 255
    with pytest.raises(ValueError, match="polarity"):
        a.check_witness(event, gray, boxes)


def test_results_are_write_once(tmp_path):
    a.write_outputs(tmp_path, {"version": 1}, [])
    a.write_outputs(tmp_path, {"version": 1}, [])
    with pytest.raises(ValueError, match="Refusing"):
        a.write_outputs(tmp_path, {"version": 2}, [])
    assert json.loads((tmp_path / "metrics.json").read_bytes()) == {"version": 1}


def _sorted_limits(pixels, threshold, budget):
    """Literal row lists at each fixed deletion/insertion count, without prefix histograms."""
    ink = [y for y, v in pixels if v <= threshold]
    paper = [y for y, v in pixels if v > threshold]
    limits = []
    for cost in range(budget + 1):
        for delete in range(cost + 1):
            add = cost - delete
            if delete > len(ink) or add > len(paper):
                continue
            # Removing the latest ink and inserting the earliest paper minimizes
            # every order statistic simultaneously. Reverse this for the maximum.
            lower = sorted(ink[: len(ink) - delete] + paper[:add])
            upper = sorted(ink[delete:] + paper[len(paper) - add :])
            limits.append((cost, lower, upper))
    return limits


def _mark_bounds(choices, budget, rule, base):
    by_cost = {}
    for cost, low, high in choices:
        if cost > budget:
            continue
        t = len(low) // 50 if rule == "percent" else budget if rule.startswith("trim") else 0
        if len(low) <= 2 * t:
            return None
        top, bottom = low[t], low[-1 - t]
        x, y = high[t], high[-1 - t]
        # Both margins have positive base coefficients and negative operand
        # coefficients. Negating the upper margins turns all four into minima.
        if base:
            scores = [
                34 * top + 16 * bottom - 9,
                16 * top + 34 * bottom + 9,
                -34 * x - 16 * y + 9,
                -16 * x - 34 * y - 9,
            ]
        else:
            scores = [-25 * (x + y)] * 2 + [25 * (top + bottom)] * 2
        if cost in by_cost:
            scores = [min(m, n) for m, n in zip(by_cost[cost], scores, strict=True)]
        by_cost[cost] = scores
    return by_cost


def _audit_bound(row, gray):
    patches = [
        [(y, int(gray[y, x])) for y in range(t, b) for x in range(left, r)]
        for left, t, r, b in row["boxes"]
    ]
    cuts = {80} | {v for patch in patches for _, v in patch if 80 < v <= 176}
    budgets = {"trim": 2, "raw": 2, "percent": 2, "trim4": 4, "raw4": 4}
    limits = {name: [float("inf")] * 4 for name in budgets}
    for t in sorted(cuts):
        choices = [_sorted_limits(patch, t, 4) for patch in patches]
        for rule, budget in budgets.items():
            values = limits[rule]
            if values is None:
                continue
            left = _mark_bounds(choices[0], budget, rule, True)
            right = _mark_bounds(choices[1], budget, rule, False)
            if left is None or right is None:
                limits[rule] = None
                continue
            for i, first in left.items():
                for j, second in right.items():
                    if i + j <= budget:
                        for k in range(4):
                            values[k] = min(values[k], first[k] + second[k])
    for rule, values in limits.items():
        answer = None
        if values is not None:
            if values[0] >= 0:
                answer = "super"
            elif values[3] >= 0:
                answer = "sub"
            elif values[2] > 0 and values[1] > 0:
                answer = "baseline"
            if rule == "trim":
                margins = row["evidence"]["margins"]
                assert values == [
                    margins["minus"]["lower"]["value"],
                    margins["plus"]["lower"]["value"],
                    -margins["minus"]["upper"]["value"],
                    -margins["plus"]["upper"]["value"],
                ]
        assert row["predictions"][rule] == answer, (row["id"], rule)
    return len(cuts)


def test_independent_bounds_by_sorted_pixels_on_both_tracks(archive):
    from PIL import Image

    panel, results = archive
    states = {}
    for track, stream in a.predictions(results, False).items():
        states[track] = 0
        for key, row in stream.items():
            with Image.open(panel / "images" / (key + ".png")) as img:
                states[track] += _audit_bound(row, np.asarray(img))
    assert states == {"blind": 3958, "native": 3888}
