"""Independent audit of the review checkpoint benchmark at 0a949c30957df84bb9cda22f12baa0820af2cfdb.

From the project root run python3 -B benchmarks/review/audit.py
No third-party dependencies, network, randomness, artifact writes or fixture edits.
"""

import sys
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from math import comb, factorial
from pathlib import Path

REVIEW = Path(__file__).resolve().parent
DIGEST = "5101d921da663fe704108545f20b92594c864e52754573f87c3d9aa6562fed98"
if sha256((REVIEW / "control.py").read_bytes()).hexdigest() != DIGEST:
    raise RuntimeError("The benchmark changed. Use the pinned control.py for this audit.")
sys.path.insert(0, str(REVIEW))
import control  # noqa: E402


def forward(n, b):
    """Grow all still-live binary prefixes by a single bit at each step.

    At a given time, close each currently admissible hit count in ascending
    order. Count all completions with each possible total K. This uses neither
    a last-hit recurrence, inclusion-exclusion nor checkpoint binary search.
    """
    h = b + 1
    ways = [comb(n, k) for k in range(n + 1)]
    seen = [0] * (n + 1)
    unsafe = [0] * (n + 1)
    work = [0] * (n + 1)
    live = [1]
    cuts = []
    for t in range(n - b + 1):
        for s in range(len(cuts), t + 1):
            k = h + s
            if k <= n and 20 * (unsafe[k] + live[s] * comb(n - t, h)) > ways[k]:
                break
            cuts.append(t)
            if live[s]:
                for u in range(n - t + 1):
                    paths = live[s] * comb(n - t, u)
                    seen[s + u] += paths
                    work[s + u] += t * paths
                    if u >= h:
                        unsafe[s + u] += paths
            live[s] = 0
        live = [x + y for x, y in zip([0] + live, live + [0], strict=True)]
    assert seen == ways and not any(live)
    assert all(20 * x <= w for x, w in zip(unsafe, ways, strict=True))
    return cuts + [n - b] * (n + 1 - len(cuts)), list(zip(work, unsafe, ways, strict=True))


def subsets(mask):
    part = mask
    while True:
        yield part
        if not part:
            break
        part = (part - 1) & mask


def pathwise(limit):
    """Enumerate each truth order, reviewed set, legal modes and disclosure mask.

    Bits describe identities in permutation order, first item at the low bit.
    No random removal can pass an identity still available. Conversely, any
    subset of the fully removed initial run can be random if other removals
    are targeted first. Disclosure masks include all possible resolutions
    and all possible orderings of previously concealed truths.
    """
    count = 0
    for n in range(limit + 1):
        for removals in range(1 << n):
            prefix = (removals ^ (removals + 1)) >> 1
            assert prefix & ~removals == 0
            for random_mask in subsets(prefix):
                targets = removals ^ random_mask
                for unknown in subsets(removals):
                    for truth in range(1 << n):
                        physical = (truth & removals).bit_count()
                        d = random_mask.bit_count() + (truth & targets & ~unknown).bit_count()
                        s = ((truth | unknown) & removals).bit_count()
                        permutation_errors = (truth & ((1 << d) - 1)).bit_count()
                        assert permutation_errors <= physical <= s
                        count += 1
    return count


def worst(n, k, b, change="normal"):
    times = control.checkpoints(n, b, n)
    fact = [factorial(i) for i in range(n + 1)]

    @lru_cache(None)
    def value(r, e, d, s):
        if e <= b:
            return 0
        if d >= times[s]:
            return fact[r]
        if d + r - (b + 1) < times[s]:
            return 0
        # A targeted error can be identified before selection by an oracle.
        te = value(r - 1, e - 1, d + (change != "drop"), s + (change != "drop"))
        # Uniform selection. Concealment is useful only under the flawed rules.
        rd = value(r - 1, e - 1, d + 1, s + (change != "hide_error"))
        rc = value(r - 1, e, d + 1, s) if r > e else 0
        fair = e * rd + (r - e) * rc
        best = max(fair, r * te)
        if r > e:
            # Target a known clean item, either confirming or concealing its label.
            tc = value(r - 1, e, d + (change == "credit_clean"), s)
            best = max(best, r * tc)
            if change == "credit_unknown":
                tu = value(r - 1, e, d + 1, s + 1)
                best = max(best, r * tu)
        return best

    result = Fraction(value(n, k, 0, 0), fact[n])
    value.cache_clear()
    return result


def first(change, nmax=28):
    for n in range(1, nmax + 1):
        for b in range(n):
            for k in range(b + 1, n + 1):
                f = worst(n, k, b, change)
                if 20 * f > 1:
                    return n, k, b, f, control.checkpoints(n, b, n)
    return "none"


def main():
    if not __debug__:
        raise RuntimeError("Do not disable assertions")
    plans = rows = adaptive = 0
    for n in (*range(41), 50, 64):
        for b in range(n + 1):
            cuts, table = forward(n, b)
            benchmark, counts = control.frontier(n, b, n)
            assert cuts == benchmark
            plans += 1
            for k, row in enumerate(table):
                assert control.operating_counts(n, k, b, cuts, counts) == row
                assert control.operating_counts(n, k, b, cuts) == row
                assert control.checkpoints(n, b, k) == cuts[: k + 1]
                if n <= 20:
                    assert worst(n, k, b) == Fraction(row[1], row[2])
                    adaptive += 1
                rows += 1
    print("Independent forward checks", plans, "plans,", rows, "(N,B,K) cases")
    print("Adaptive adversary exactly equals the uniform risk", adaptive, "cases")
    print("Permutation, identity, mode and disclosure states", pathwise(7))
    expected = {
        "hide_error": (6, 4, 2, Fraction(1, 5)),
        "credit_clean": (6, 3, 2, Fraction(1)),
        "credit_unknown": (11, 5, 3, Fraction(31, 462)),
    }
    for change, witness in expected.items():
        example = first(change, witness[0])
        assert example[:4] == witness
        print("Minimum N for", change, example[:4])
    ignored = worst(40, 14, 6, "drop")
    valid = worst(40, 14, 6)
    assert ignored == Fraction(8059166, 161159235) > Fraction(1, 20) >= valid
    print("N=40 K=14 B=6 coupled", valid, "ignored", ignored)
    redraw = (1 - Fraction(3, 6) ** 2) * Fraction(2, 5) * Fraction(1, 4)
    assert redraw == Fraction(3, 40) > Fraction(1, 20)
    print("One selective reroll, N=6 K=3 B=2", redraw)


if __name__ == "__main__":
    main()
