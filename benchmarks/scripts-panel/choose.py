"""Construct matched triples and the separate full-exponent challenge."""

import collections
import functools
import hashlib
import json
from pathlib import Path

CATEGORIES = ("super", "sub", "baseline")
FAMILIES = ("journal", "math", "physics")


@functools.cache
def widths(l0, l1, r0, r1):
    # A bit set for each possible pair of integer aperture widths.
    l1 = min(l1, 63)
    r1 = min(r1, 31)
    if l0 > l1 or r0 > r1:
        return 0
    right = (1 << (r1 + 1)) - (1 << r0)
    return (right * ((1 << (32 * (l1 - l0 + 1))) - 1) // ((1 << 32) - 1)) << (32 * l0)


def feasible(row):
    heights = collections.defaultdict(int)
    for h, _, _, lo, hi, ro, ri in row["views"]:
        heights[h] |= widths(lo, hi, ro, ri)
    return sum(v << ((h // 4) * 2048) for h, v in heights.items())


def shared(mask):
    least = (mask & -mask).bit_length() - 1
    height, rest = divmod(least, 2048)
    left, right = divmod(rest, 32)
    return 4 * height, left, right


def register(row, arm, group, shape):
    h, left, r = shape
    for height, x, y, lo, hi, ro, ri in row["views"]:
        if height == h and lo <= left <= hi and ro <= r <= ri:
            crop = [x - left, y, x + r, y + h]
            return {k: v for k, v in row.items() if k not in ("views", "mask")} | dict(
                arm=arm, set=group, crop=crop, split=left
            )
    raise ValueError("no registered crop")


def page(r):
    return (r["document"], r["page"])


def occupies(r):
    return {(page(r), x) for x in r["indices"]}


def locked(views, excluded):
    used = set()
    seen_pages = collections.Counter()
    seen_sections = collections.Counter()
    seen_terms = collections.Counter()
    used_rows = []

    def rank(r):
        return (
            seen_pages[page(r)],
            seen_sections[r["source"]],
            seen_terms[(r["position"], r["base"], r["operand"])],
            -min(30, len(r["anchor_left"]) + len(r["anchor_right"])),
            r["uid"],
        )

    def declare(r):
        assert not occupies(r) & used
        used.update(occupies(r))
        seen_pages[page(r)] += 1
        seen_sections[r["source"]] += 1
        seen_terms[(r["position"], r["base"], r["operand"])] += 1
        used_rows.append(r)

    for family in FAMILIES:
        family_rows = [r for r in views if r["family"] == family and r["uid"] not in excluded]
        digits = collections.defaultdict(lambda: {key: [] for key in CATEGORIES})
        for r in family_rows:
            if len(r["operand"]) != 1:
                continue
            r["mask"] = feasible(r)
            if r["mask"]:
                digits[r["operand"]][r["position"]].append(r)
        n = 0
        # Round-robin across digits, rare cohorts first. For each digit
        # search the exact intersection of feasible rectangle sets.
        order = sorted(digits, key=lambda d: (min(map(len, digits[d].values())), d))
        while order and n < 24:
            remain = []
            for d in order:
                if n >= 24:
                    break
                su, sd, flat = (
                    [r for r in digits[d][k] if not occupies(r) & used] for k in CATEGORIES
                )
                if not (su and sd and flat):
                    continue
                subsets = {r["base"] for r in sd}
                flatsets = {r["base"] for r in flat}
                maskflat = functools.reduce(int.__or__, (r["mask"] for r in flat), 0)
                su.sort(
                    key=lambda r: (
                        r["base"] not in flatsets,
                        r["base"] != "10",
                        r["base"] not in subsets,
                        rank(r),
                    )
                )
                sd.sort(key=rank)
                flat.sort(key=rank)
                found = None
                for s in su:
                    fmask = s["mask"] & maskflat
                    if not fmask:
                        continue
                    for u in sorted(sd, key=lambda r: (s["base"] != r["base"], page(r) == page(s))):
                        pair = fmask & u["mask"]
                        if not pair or occupies(s) & occupies(u):
                            continue
                        for b in sorted(
                            flat,
                            key=lambda r: (s["base"] != r["base"], page(r) in {page(s), page(u)}),
                        ):
                            feasible_set = pair & b["mask"]
                            if not feasible_set or (occupies(s) | occupies(u)) & occupies(b):
                                continue
                            found = (s, u, b), shared(feasible_set)
                            break
                        if found:
                            break
                    if found:
                        break
                if not found:
                    continue
                members, shape = found
                gid = hashlib.sha256(
                    "".join(sorted(r["uid"] for r in members)).encode()
                ).hexdigest()[:16]
                for r in members:
                    declare(register(r, "matched", gid, shape))
                n += 1
                remain.append(d)
            order = remain
        pool = [
            r
            for r in family_rows
            if r["base"] == "10" and r["position"] == "super" and not occupies(r) & used
        ]
        for _ in range(20):
            if not pool:
                break
            chosen = min(
                pool,
                key=lambda r: (
                    len(r["operand"]) < 2,
                    seen_terms[("super", "10", r["operand"])],
                    rank(r),
                ),
            )
            h, x, y, lo, hi, ro, ri = chosen["views"][0]
            declare(register(chosen, "power10", None, (h, min(lo + 1, hi), min(ro + 1, ri))))
            pool = [r for r in pool if not occupies(r) & used]
    return used_rows


if __name__ == "__main__":
    path = Path("review.json")
    excluded = json.loads(path.read_text())
    views = json.loads(Path("tmp/views.json").read_text())
    assert len({r["uid"] for r in views}) == len(views)
    rows = locked(views, excluded)
    print("Registered locations", len(rows))
    Path("tmp/chosen.json").write_text(json.dumps(rows, indent=1))
