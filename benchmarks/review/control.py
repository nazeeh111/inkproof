"""Exact 5% risk control for a frozen review queue, using integer path counts.

N independent of the random draw order. B is an absolute tolerance for unseen
errors. h = B+1 is the first unacceptable number. Review without replacement.
"""

from itertools import accumulate, chain, repeat
from math import comb


def frontier(n: int, tolerance: int, through: int) -> tuple[list[int], list[int]]:
    """Return the earliest admissible look for j=0,...,through observed errors.

    Earlier decisions are held fixed when choosing each new look. The input
    through only limits work. It need not be chosen in advance.
    """
    if not (0 <= tolerance <= n and 0 <= through <= n):
        raise ValueError("expected 0 <= tolerance, through <= n")
    h = tolerance + 1
    fallback = n - tolerance
    # The last fallback reviews enough items to leave exactly B unseen.
    if fallback == 0:
        return [0] * (through + 1), []

    times = []
    counts = []
    earlier = []
    ways = [1]
    for j in range(through + 1):
        prev = times[-1] if times else 0
        if prev == fallback:
            return times + [fallback] * (through + 1 - j), counts

        # ways[r] counts ways to place j errors within r draws while
        # reaching stage j. The i-th error must arrive by time m[i-1].
        # Append the j-th hit at s by placing its j-1 predecessors in s-1
        # positions. The preceding deadline caps how far those can range.
        if j:
            padded = chain(ways[:prev], repeat(ways[-1], max(0, prev - len(ways))))
            ways = list(accumulate(padded, initial=0))
        prefixes = ways[-1]
        if prefixes == 0:
            raise ArithmeticError("unreachable checkpoint")

        # Recount previous stopping paths at the new boundary K=h+j.
        # earlier[i] = prefixes_i * choose(n-m[i], K-i).
        for i, t in enumerate(times):
            k = h + j - i
            earlier[i] = earlier[i] * max(0, n - t - k + 1) // k
        budget = comb(n, h + j) // 20 - sum(earlier)
        if budget < 0:
            raise ArithmeticError("earlier stops exhausted the risk budget")

        # The remaining h errors must all occur after this checkpoint.
        left, right = prev - 1, fallback
        while right - left > 1:
            mid = (left + right) // 2
            if prefixes * comb(n - mid, h) <= budget:
                right = mid
            else:
                left = mid
        times.append(right)
        counts.append(prefixes)
        earlier.append(prefixes * comb(n - right, h))
    return times, counts


def checkpoints(n: int, tolerance: int, through: int) -> list[int]:
    return frontier(n, tolerance, through)[0]


def operating_counts(
    n: int, k: int, tolerance: int, times: list[int], counts: list[int] | None = None
) -> tuple[int, int, int]:
    """Return sums of work, unsafe stops and paths across all choose(n,k) orders.

    Works for any nondecreasing checkpoint plan terminated by n-B. This
    inclusion-exclusion calculation is independent of the deadline recursion
    in checkpoints(). Supply the returned prefix counts for faster replay.
    """
    if not (0 <= tolerance <= n and 0 <= k <= n and len(times) > k):
        raise ValueError("invalid counts or insufficient checkpoints")
    fallback = n - tolerance
    total = comb(n, k)
    left = total
    work = unsafe = prev = 0
    prefixes = []
    for j, t in enumerate(times[: k + 1]):
        if not (prev <= t <= fallback):
            raise ValueError("checkpoints must increase through n-B")
        if t == fallback:
            break
        # Exclude every path already stopped in an earlier prefix.
        a = (
            counts[j]
            if counts is not None
            else comb(t, j) - sum(v * comb(t - times[i], j - i) for i, v in enumerate(prefixes))
        )
        prefixes.append(a)
        paths = a * comb(n - t, k - j)
        left -= paths
        work += paths * t
        if k - j > tolerance:
            unsafe += paths
        prev = t
    if left < 0:
        raise ArithmeticError("overlapping stops")
    return work + fallback * left, unsafe, total
