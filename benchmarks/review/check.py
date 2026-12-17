"""Small exact checks for the review simulations. No OCR dependencies."""

from fractions import Fraction as F
from functools import cache
from itertools import combinations, product
from math import comb, factorial, lcm

from control import checkpoints, frontier, operating_counts

# Six equal-weight components with error multipliers c = numerators / 16.
C = (0, 4, 8, 12, 14, 15)


@cache
def factors(rule, r, e, error, h=2):
    """r and e count remaining fields and errors immediately before the draw."""
    if rule == "six":
        gaps = [F(e * (16 - c), 16) for c in C]
    elif rule == "gap_mix":
        gaps = [min(e, (h * (16 - c) + 15) // 16) for c in C]
    else:
        gaps = [min(e, h)] * len(C)
    if error:
        return tuple(F(e - a, e) for a in gaps)
    return tuple(1 + F(a, r - e) for a in gaps)


@cache
def peak(rule, n, events, u, fixed=False):
    """Events pair a random-mode bit with a label (1 error, 0 clean, None unknown)."""
    e = u + sum(x == 1 for _, x in events)
    w = (F(1),) * len(C)
    best = F(1)
    for i, (random_draw, x) in enumerate(events):
        if random_draw:
            # At an unknown field, a real error would require at least e+1.
            f = factors(rule, n - i, e + (x is None), x != 0)
            w = tuple(a * z for a, z in zip(w, f, strict=True))
            if fixed:
                w = tuple(min(120, F(int(a * 2**20), 2**20)) for a in w)
            best = max(best, sum(w) / len(w))
        e -= x == 1
    return best


def check_labels(n=5):
    """All mode, label and disclosure paths, each feasible positive candidate u."""
    count = 0
    for t in range(n):
        for path in product(product((True, False), (0, 1), (0, 1)), repeat=t):
            full = tuple((m, x) for m, x, _ in path)
            obs = tuple((m, x if reveal else None) for m, x, reveal in path)
            for rule in ("six", "gap_mix", "gap"):
                prev = F(0)
                for u in range(1, n - t + 1):
                    wd = peak(rule, n, obs, u, True)
                    wo = peak(rule, n, obs, u)
                    wf = peak(rule, n, full, u)
                    assert prev <= wd <= wo <= wf, (rule, n, obs, u)
                    prev = wd
                    count += 1
    return count


def betting_risk(n, rule, mode):
    """Exact maximum probability of a false upper count over all initial totals.

    The adversary knows all true labels and may target a clean field, target
    an error, or request a uniform draw. A retroactive mode choice is invalid.
    """

    @cache
    def scale(r, e, x):
        f = factors(rule, r, e, x)
        q = lcm(*(a.denominator for a in f))
        return q, tuple(int(a * q) for a in f)

    # Probability units are 1/r! even for strategies with targeted removals.
    # The six wealth components have shared denominator d.
    @cache
    def run(r, e, d, w):
        if e == 0:
            return 0
        if sum(w) >= 20 * len(C) * d:
            return factorial(r)
        # A perfect sequence predictor gains at most choose(r,e). If even
        # targeted labels were drawn, this path would have mass 1/choose(r,e).
        if sum(w) * comb(r, e) < 20 * len(C) * d:
            return 0

        def draw(x):
            q, f = scale(r, e, x)
            return run(r - 1, e - x, d * q, tuple(a * z for a, z in zip(w, f, strict=True)))

        if mode == "retro":
            return e * run(r - 1, e - 1, d, w) + (r - e) * draw(0)
        fair = e * draw(1) + (r - e) * draw(0)
        if mode == "fair":
            return fair
        return max(fair, r * run(r - 1, e - 1, d, w), r * run(r - 1, e, d, w))

    values = [run(n, k, 1, (1,) * len(C)) for k in range(n + 1)]
    run.cache_clear()
    return values.index(max(values)), F(max(values), factorial(n))


def peek_risk(n, k):
    """Probability that repeated nominal 95% fixed-time limits exclude truth."""

    @cache
    def hit(t, x):
        if x == k:
            return 0
        if 20 * sum(comb(k, j) * comb(n - k, t - j) for j in range(x + 1)) <= comb(n, t):
            return comb(n - t, k - x)
        return hit(t + 1, x + 1) + (hit(t + 1, x) if n - t > k - x else 0)

    return F(hit(0, 0), comb(n, k))


def switched_tolerance_risk(n, k):
    """Find the chance that at least one post hoc tolerance passes unsafely."""
    plans = [checkpoints(n, b, k) for b in range(k)]
    # Given j hits, all B < K-j are false. Pick their earliest passing look.
    cuts = [min(plans[b][j] for b in range(k - j)) for j in range(k)]

    @cache
    def crossing(t, j):
        if j == k:
            return 0
        if t >= cuts[j]:
            return comb(n - t, k - j)
        return crossing(t + 1, j + 1) + (crossing(t + 1, j) if n - t > k - j else 0)

    return F(crossing(0, 0), comb(n, k))


def adaptive_plan_risk(n, k, b, drop):
    """A reviewer may adaptively target a positive, a negative, or draw fairly.

    The safe option counts a confirmed targeted error in progress and hits.
    Concealing a label can only reduce progress or increase adverse counts.
    """
    times = checkpoints(n, b, n)

    @cache
    def count(r, e, progress, hits):
        if e <= b:
            return 0
        if progress >= times[hits]:
            return factorial(r)
        positive = count(r - 1, e - 1, progress + (not drop), hits + (not drop))
        fair = e * count(r - 1, e - 1, progress + 1, hits + 1)
        if r == e:
            return max(fair, r * positive)
        fair += (r - e) * count(r - 1, e, progress + 1, hits)
        negative = count(r - 1, e, progress, hits)
        return max(fair, r * positive, r * negative)

    result = F(count(n, k, 0, 0), factorial(n))
    count.cache_clear()
    return result


def check_plan():
    """Compare the deadline recursion, inclusion-exclusion and explicit paths."""
    count = 0
    for n in range(1, 12):
        for b in range(n + 1):
            times, counts = frontier(n, b, n)
            for k in range(n + 1):
                work = unsafe = 0
                for hits in combinations(range(1, n + 1), k):
                    t = next(t for j, t in enumerate(times) if sum(i <= t for i in hits) <= j)
                    work += t
                    unsafe += sum(i > t for i in hits) > b
                    count += 1
                expected = work, unsafe, comb(n, k)
                assert operating_counts(n, k, b, times) == expected
                assert operating_counts(n, k, b, times, counts) == expected
                assert 20 * unsafe <= comb(n, k)
                assert adaptive_plan_risk(n, k, b, False) <= F(1, 20)
    return count


def run_checks():
    if not __debug__:
        raise RuntimeError("run without -O to keep exact assertions active")
    print("Exact checkpoint paths checked", check_plan())
    print("Selective label and downward rounding checks", check_labels())
    for n in (9, 11):
        for rule in ("six", "gap_mix", "gap"):
            for mode in ("adaptive", "fair", "retro"):
                k, risk = betting_risk(n, rule, mode)
                if mode != "retro":
                    assert risk <= F(1, 20)
                if n == 9 and rule == "six" and mode == "retro":
                    assert (k, risk) == (5, F(1, 18))
                print(n, rule, mode, "worst K", k, "probability", risk, f"{float(risk):.8f}")
    k, risk = betting_risk(16, "six", "retro")
    assert (k, risk) == (10, F(5405, 8008))
    print(16, "six retro worst K", k, "probability", risk, f"{float(risk):.8f}")
    for n in (20, 50, 100):
        values = [peek_risk(n, k) for k in range(1, n)]
        risk = max(values)
        assert risk > F(1, 20)
        print(
            n,
            "repeated HG worst K",
            values.index(risk) + 1,
            "probability",
            risk,
            f"{float(risk):.8f}",
        )
    switched = switched_tolerance_risk(50, 31)
    assert switched == F(915628233797, 4343706197600)
    print("N 50 K 31 changing tolerance", switched, f"{float(switched):.8f}")
    valid = adaptive_plan_risk(40, 14, 6, False)
    ignored = adaptive_plan_risk(40, 14, 6, True)
    assert valid <= F(1, 20) < ignored == F(8059166, 161159235)
    print("N 40 K 14 B 6 adaptively targeted, coupled", valid, f"{float(valid):.10f}")
    print("N 40 K 14 B 6 adaptively targeted, ignored", ignored, f"{float(ignored):.10f}")
    # Replacing all historical denominators by the current remaining fraction
    # is an invalid shortcut. Four clean draws from (5 clean,2 errors).
    prob = F(comb(5, 4), comb(7, 4))
    plugin = F(comb(8, 4), 4**4) / F(1, 3) ** 4
    assert prob > F(1, 20) and plugin > 20
    print("N 7 K 2 first four clean", prob, "retrospective plug-in", plugin)


if __name__ == "__main__":
    run_checks()
