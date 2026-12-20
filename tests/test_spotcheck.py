"""Check trust boundaries, pending draws and all tiny populations."""

import json
from copy import deepcopy
from fractions import Fraction
from functools import cache
from itertools import combinations
from math import comb
from pathlib import Path

import pytest

from benchmarks.review.control import checkpoints
from inkproof import Report, verify
from inkproof.cli import main
from inkproof.spotcheck import Checkpoints, SpotCheck, _transition, check_review

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src/inkproof/demo/relay.png"
CLAIMS = SRC.with_name("claims.json")


def roster(n=24):
    return {
        "source": {"sha256": "s"},
        "pages": [
            dict(
                page=1,
                sha256="p",
                claims_sha256="c",
                words=[dict(id=str(i), mode="number", text=str(i)) for i in range(n)],
            )
        ],
        "reviews": [],
    }


def test_lazy_deadlines_and_cap():
    for n in (1, 2, 5, 7, 11, 52, 120, 719):
        for b in sorted({0, n // 5, n - 1}):
            policy = Checkpoints(n, b)
            assert [policy[j] for j in range(n + 1)] == checkpoints(n, b, n)
    assert Checkpoints(1402, 14)[0] == 253
    assert Checkpoints(200_000, 991)[42] == 200_000 - 991


def test_interleaved_and_delayed():
    # If the targeted unknown was correct the first four draws suffice.
    # If it was wrong the last targeted error supplies the second hit.
    s = SpotCheck.start(roster(11), 4)

    def choose(label, mode="random"):
        step = s.draw() if mode == "random" else s.target(*s.queue[0])
        s.judge(step["page"], step["id"], label)
        assert SpotCheck(s.report).status() == s.status()
        return step["id"]

    k = choose("unclear", "target")
    for _ in range(4):
        choose("match")
    assert not s.passed
    choose("error", "target")
    assert s.passed == dict(after=6, basis="random_sample")
    assert s.status()["unclear"] == 1
    assert s.status()["unseen"] == 5
    s.resolve(1, k, "match")
    assert s.status()["unclear"] == 0 and s.status()["errors"] == 1
    assert len(list(s.issues())) == 1
    with pytest.raises(ValueError):
        s.draw()
    with pytest.raises(ValueError):
        s.resolve(1, k, "error")


def test_pending_and_duplicate():
    rep = roster()
    q = SpotCheck.start(rep, 0)
    e = q.draw()
    assert len(rep["spotcheck"]["events"]) == 1
    assert q.draw() == e == SpotCheck(rep).draw()
    assert q.status()["unseen"] == 24
    for event in (
        dict(e, index=24),
        dict(e, index=True),
        dict(e, action="pick"),
        dict(e, id="t"),
        dict(e, mode="match"),
    ):
        broken = deepcopy(rep)
        broken["spotcheck"]["events"] = [event]
        with pytest.raises(ValueError):
            SpotCheck(broken)
    duplicate = SpotCheck(rep)
    with pytest.raises(ValueError):
        q.judge(1, "t", "match")
    with pytest.raises(ValueError):
        q.target(*q.queue[0])
    q.judge(1, e["id"], "unclear")
    with pytest.raises(ValueError):
        duplicate.judge(1, e["id"], "match")
    with pytest.raises(ValueError):
        q.target(1, e["id"])
    assert q.status()["reviewed"] == q.status()["unclear"] == 1
    q.resolve(1, e["id"], "error")
    assert q.status()["errors"] == 1
    with pytest.raises(ValueError):
        SpotCheck.start(rep, 4)


def test_real_report_edit_and_cli(tmp_path, capsys):
    rep = verify(SRC, CLAIMS)
    rep.review(1, "r3c2", ".147")
    before = rep.save(tmp_path / "input.json")
    s = SpotCheck.start(rep, 2, exclude_reviewed=True)
    rep.undo()
    assert s.status()["size"] == 23 and check_review(rep, SRC) == s.status()
    with pytest.raises(ValueError):
        s.target(1, "r3c2")
    rep.review(1, "r1c1")
    s.target(1, "r1c1")
    assert s.status()["reviewed"] == 0
    bad = deepcopy(rep)
    bad["pages"][0]["words"][0]["text"] = "changed"
    with pytest.raises(ValueError):
        check_review(bad, SRC)
    args = ["spotcheck", str(before), "--journal", str(tmp_path / "queue.jsonl")]

    def call(*extra):
        assert main([*args, *extra]) == 0
        return json.loads(capsys.readouterr().out)

    assert call("--start", "2", "--exclude-reviewed")["size"] == 23
    assert main([*args, "--start", "2"]) == 1
    picked = call("--draw")
    assert picked == call("--draw")
    row = picked["field"]
    check = call("--judge", "unclear", "--id", row["id"], "--issues")
    assert check["issues"] == [dict(page=1, id=row["id"], mode="random", label="unclear")]
    after = tmp_path / "active.json"
    call("--resolve", "match", "--id", row["id"], "-o", str(after))
    assert check_review(Report.read(after), SRC) == call()
    assert "spotcheck" not in Report.read(before)
    path = tmp_path / "queue.jsonl"
    path.write_bytes(path.read_bytes()[:-1])
    assert main(args) == 1


def worst_case(size, b):
    # A clairvoyant adversary can target a true match or an error,
    # or take a fresh uniform draw. It may conceal either label.
    d = Checkpoints(size, b)

    @cache
    def risk(n, k, states, c):
        if k <= b:
            return Fraction()
        if not states:
            return Fraction(1)

        def move(error, mode, label):
            trial, x = _transition(set(states), c, mode, label, d)
            return risk(n - 1, k - error, tuple(sorted(trial)), x)

        def worst(error, mode):
            return max(
                move(error, mode, "unclear"), move(error, mode, "error" if error else "match")
            )

        random = Fraction(k, n) * worst(1, "random")
        targeted = worst(1, "target")
        if n > k:
            random += Fraction(n - k, n) * worst(0, "random")
            targeted = max(targeted, worst(0, "target"))
        return max(random, targeted)

    for k in range(b + 1, size + 1):
        p = risk(size, k, (0,), 0)
        assert p <= Fraction(1, 20)
        ways = 0
        for bad in combinations(range(size), k):
            j = 0
            for i in range(size):
                j += i in bad
                if i + 1 >= d[j]:
                    ways += k - j > b
                    break
        assert p == Fraction(ways, comb(size, k))


@pytest.mark.parametrize("size", range(1, 10))
def test_all_tiny_review_strategies(size):
    for b in range(size):
        worst_case(size, b)
