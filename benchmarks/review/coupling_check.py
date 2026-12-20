"""Exact, small checks of the interleaved checkpoint rule. Python 3.10+."""

from fractions import Fraction
from functools import cache
from itertools import combinations, product
from math import comb

from control import checkpoints

# Uniform clean, error or unknown. Targeted clean, error or unknown.
SYMBOLS = "CX?LTU"
RESOLVE = {"?": "CX", "U": "LT"}


def crossed(cuts, history):
    """Surviving hit counts when labels currently known are replayed in order."""
    clean = 0
    alive = {0}
    for item in history:
        if item == "C":
            clean += 1
        elif item in "X?T":
            alive = {k + 1 for k in alive}
        elif item == "U":
            alive |= {k + 1 for k in alive}
        elif item != "L":
            raise ValueError(item)
        alive = {k for k in alive if clean + k < cuts[k]}
    return not alive


def terminal(cuts, history):
    """Check every possible targeted unknown count at the current endpoint."""
    p = sum(symbol in "CX?T" for symbol in history)
    a = sum(symbol in "X?T" for symbol in history)
    return all(p + x >= cuts[a + x] for x in range(history.count("U") + 1))


def front(cuts, history):
    """Try every prefix after moving all possible targeted hits to the front."""
    random = "".join(symbol for symbol in history if symbol in "CX?")
    for x in range(history.count("U") + 1):
        hits = 0
        for i, item in enumerate("T" * (history.count("T") + x) + random, 1):
            hits += item != "C"
            if i >= cuts[hits]:
                break
        else:
            return False
    return True


def oracle(n, b, cuts):
    """Exhaust possible truths and compatible permutations by subset recursion.

    Removed identities are indexed in their actual removal order. All unseen
    identities have larger indices. A uniform removal i is possible iff i
    precedes every larger index in the hidden order. Thus when building that
    permutation from the left, try all available identities through the first
    still-available uniform index. This oracle never compresses the history.
    """

    @cache
    def forced(word):
        for i, item in enumerate(word):
            if item in RESOLVE:
                return all(forced(word[:i] + v + word[i + 1 :]) for v in RESOLVE[item])
        draws = sum(1 << i for i, v in enumerate(word) if v in "CX")
        observed = sum(1 << i for i, v in enumerate(word) if v in "XT")
        # Unseen identities are interchangeable. Test each unsafe count.
        for residual in range(b + 1, n - len(word) + 1):
            errors = observed | (((1 << residual) - 1) << len(word))

            @cache
            def visit(pool, errors):
                left = (errors & pool).bit_count()
                if left <= b:
                    return False
                if n - pool.bit_count() >= cuts[errors.bit_count() - left]:
                    return True
                choices = pool
                while choices:
                    bit = choices & -choices
                    if not visit(pool ^ bit, errors):
                        return False
                    if draws & bit:
                        break
                    choices ^= bit
                return True

            success = visit((1 << n) - 1, errors)
            visit.cache_clear()
            if not success:
                return False
        return True

    return forced


def check_design(n, b):
    cuts = checkpoints(n, b, n)
    forced = oracle(n, b, cuts)
    cases = updates = 0
    for t in range(n - b):
        for path in product(SYMBOLS, repeat=t):
            word = "".join(path)
            accepted = crossed(cuts, word)
            assert accepted == forced(word), (n, b, word)
            assert terminal(cuts, word) <= front(cuts, word) <= accepted
            for i, item in enumerate(word):
                for new in RESOLVE.get(item, ""):
                    updated = word[:i] + new + word[i + 1 :]
                    assert accepted <= crossed(cuts, updated)
                    updates += 1
            cases += 1
    forced.cache_clear()
    return cases, updates


def counterexamples():
    cuts = checkpoints(9, 4, 9)
    assert terminal(cuts, "UCCC") and 3 < cuts[1]
    cuts = checkpoints(11, 4, 11)
    assert cuts[:4] == [4, 6, 6, 7]
    eleven = oracle(11, 4, cuts)
    for word, weaker in [("UCCCCX", terminal), ("UCCCCT", front)]:
        assert crossed(cuts, word) and eleven(word)
        assert not any(weaker(cuts, word[:i]) for i in range(len(word) + 1))
    assert front(cuts, "UCCCCX")
    assert not crossed(cuts, "UCCCC") and not eleven("UCCCC")
    assert crossed(cuts, "LCCCC") and eleven("LCCCC")
    assert not crossed(cuts, "TCCCC") and not eleven("TCCCC")
    # Crediting a targeted unknown as if known adverse. If first five fail
    # and the first six contain one error, target the last clean as unknown.
    cuts = checkpoints(11, 3, 11)
    assert cuts[:4] == [5, 7, 7, 8]
    near_miss = oracle(11, 3, cuts)
    failures = 0
    for errors in combinations(range(11), 5):
        first = sum(i < 5 for i in errors)
        six = sum(i < 6 for i in errors)
        if first == 0:
            failures += 1
        elif six == 1:
            word = "".join("X" if j in errors else "C" for j in range(6)) + "U"
            assert not crossed(cuts, word) and not near_miss(word)
            assert 7 >= cuts[six + 1]
            failures += 1
    wrong = Fraction(failures, comb(11, 5))
    assert wrong == Fraction(31, 462) > Fraction(1, 20)
    six = checkpoints(6, 2, 6)
    assert six[:2] == [3, 4]
    assert crossed(six, "CCC") and not crossed(six, "C?C")
    assert not crossed(six, "LLL")
    skipped = Fraction(comb(4, 1) * comb(2, 2), comb(6, 3))
    redrawn = (1 - Fraction(3, 6) ** 2) * Fraction(2, 5) * Fraction(1, 4)
    assert skipped == Fraction(1, 5) > redrawn == Fraction(3, 40) > Fraction(1, 20)
    print(
        "Unsafe variants",
        "targeted unknown",
        wrong,
        "random unknown",
        skipped,
        "selective reroll",
        redrawn,
    )


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    cases = updates = 0
    for n in range(1, 8):
        for b in range(n):
            histories, resolutions = check_design(n, b)
            cases += histories
            updates += resolutions
    print(
        "Exact compatible-order checks",
        cases,
        "histories,",
        updates,
        "resolution edges",
    )
    counterexamples()


if __name__ == "__main__":
    main()
