"""Count every alignment once without using a CTC recurrence."""

from itertools import product
from math import prod

import numpy as np
import pytest

from inkproof.ctc_window import window_mass, window_profile


def paths(weights, blank):
    t, k = weights.shape
    den = prod(int(sum(row)) for row in weights)
    for path in product(range(k), repeat=t):
        # Emit at a change of class. Retain the first frame of a run.
        tokens = [(x, i) for i, x in enumerate(path) if x != blank and (not i or x != path[i - 1])]
        yield (
            tuple(x for x, _ in tokens),
            [i for _, i in tokens],
            prod(int(weights[i, x]) for i, x in enumerate(path)),
            den,
        )


def allowed(word, times, target, left, right):
    for s in range(len(word) - len(target) + 1):
        e = s + len(target)
        if (
            word[s:e] == target
            and all(x < left for x in times[:s])
            and all(x >= right for x in times[e:])
        ):
            return True
    return False


@pytest.mark.parametrize("t,k,blank", [(4, 4, 0), (5, 3, 1), (3, 5, 2)])
def test_every_window_and_string(t, k, blank):
    raw = np.random.default_rng(t).integers(1, 20, size=(t, k))
    a = raw / raw.sum(1, keepdims=True)
    alphabet = [i for i in range(k) if i != blank]
    events = list(paths(raw, blank))
    for n in range(4):
        for target in product(alphabet, repeat=n):
            for u, v in product(range(t + 1), repeat=2):
                count = sum(w for seq, pos, w, _ in events if allowed(seq, pos, target, u, v))
                value = window_mass(a, target, u, v, blank=blank)
                assert abs(value - count / events[0][-1]) < 1e-13, (target, u, v)


def test_substring_matches_are_not_disjoint_paths():
    # 1 blank 1 blank 1 can contain the same two-token text in two ways.
    p = np.eye(4)[[1, 0, 1, 0, 1]]
    assert window_profile(p, [1, 1], 2, 4) == {"literal": 0.0, "window": 1.0, "substring": 1.0}
    assert window_mass(p, [1, 1], 0, 5) == 0.0
    assert window_mass(p, [1, 1], 5, 0) == 1.0


def test_non_target_plateau_crossing_the_left_cut():
    a = np.eye(5)[[3, 3, 1, 4]]
    assert window_mass(a, [1], 1, 3) == 1.0
    # Token 2 is outside the requested alphabet too, but it emits inside.
    a[1] = np.eye(5)[2]
    assert window_mass(a, [1], 1, 3) == 0.0
    assert window_mass(a, [1], 1, 4) == 0.0


def test_realistic_shape_matches_independent_exact_literal_scorer():
    from benchmarks.ctc.likelihood import log_ctc

    a = np.random.default_rng(66).dirichlet(np.ones(64), size=40)
    labels = [2, 2, 5, 2, 5]
    row = window_profile(a, labels, 3, 32)
    assert abs(np.log(row["literal"]) - log_ctc(a, labels)) < 1e-10
    assert 0 < row["literal"] < row["window"] < row["substring"] < 1


def test_invalid_request():
    good = np.eye(4)
    for f, labels, x, y in [
        (good, [0], 0, 4),
        (good, [1], -1, 4),
        (good, [True], 0, 4),
        (good, [8], 0, 4),
        (good, [1], 0, 5),
        (good, [1] * 33, 0, 4),
        (good * 0, [1], 0, 4),
        (good * np.nan, [1], 0, 4),
    ]:
        with pytest.raises(ValueError):
            window_profile(f, labels, x, y)
