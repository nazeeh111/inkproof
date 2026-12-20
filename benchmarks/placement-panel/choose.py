"""Select matched and challenging triples using source text and compatible windows only."""

import json
import re
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from fetch import digest, require
from windows import HEIGHTS

ROLES = ("super", "sub", "baseline")


@lru_cache(maxsize=8192)
def width_mask(lo, hi, ro, ri):
    block = (1 << (ri + 1)) - (1 << ro)
    return sum(block << (64 * i) for i in range(lo, hi + 1))


def feasible(r):
    mask = 0
    for h, _, _, lo, hi, ro, ri in r["views"]:
        mask |= width_mask(lo, hi, ro, ri) << (4096 * HEIGHTS.index(h))
    return mask


def geometry(mask, rows):
    """Choose a shared shape. Favor up to two extra horizontal pixels per edge."""
    for idx, h in enumerate(HEIGHTS):
        layer = (mask >> (idx * 4096)) & ((1 << 4096) - 1)
        if not layer:
            continue
        shapes = []
        while layer:
            bit = layer & -layer
            left, right = divmod(bit.bit_length() - 1, 64)
            margins = []
            for r in rows:
                margins.append(
                    max(
                        (
                            min(left - lo, right - ro),
                            min(left - lo, 2) + min(right - ro, 2),
                        )
                        for ht, _, _, lo, hi, ro, ri in r["views"]
                        if ht == h and lo <= left <= hi and ro <= right <= ri
                    )
                )
            shapes.append(
                (
                    min(min(p[0] for p in margins), 2),
                    sum(p[1] for p in margins),
                    -left - right,
                    -left,
                    h,
                    left,
                    right,
                )
            )
            layer -= bit
        return max(shapes)[-3:]
    raise ValueError("No shared shape")


def register(row, arm, gid, shape):
    height, left, right = shape
    options = [
        (min(left - lo, right - ro), min(left - lo, 2) + min(right - ro, 2), -idx, x, y)
        for idx, (h, x, y, lo, hi, ro, ri) in enumerate(row["views"])
        if height == h and lo <= left <= hi and ro <= right <= ri
    ]
    _, _, _, x, y = max(options)
    fields = {k: v for k, v in row.items() if k not in ("views", "mask")}
    return fields | {
        "arm": arm,
        "set": gid,
        "crop": [x - left, y, x + right, y + height],
        "split": left,
    }


def features(r):
    base = r["base"]
    op = r["operand"]
    tags = []
    if re.search(r"[+-]\d|\d[+-]", op):
        tags.append("sign and digit")
    if op in ("+", "-"):
        tags.append("isolated sign")
    if "/" in op:
        tags.append("fraction")
    if "." in op:
        tags.append("decimal")
    if base.isdigit() and len(base) > 1:
        tags.append("multi-digit base")
    if len(op) > 1 and op.isdigit():
        tags.append("multi-digit operand")
    if re.search("[gjpqy]", base):
        tags.append("descender")
    if (
        len(base) > 1
        and not base.islower()
        and not base.isupper()
        and not base.isdigit()
    ):
        tags.append("mixed case")
    if r["italic"]:
        tags.append("explicit italic")
    if r["kind"] == "mathml":
        tags.append("mathml")
    if op.isalpha() and r["position"] != "baseline":
        tags.append("letter operand")
    if r["kind"] == "alphanumeric":
        tags.append("letters and digits")
    return tags


def letterclass(text):
    if text.isdigit():
        return "digit"
    if text.islower():
        return "lower"
    if text.isupper():
        return "upper"
    return "mixed"


def page(r):
    return r["document"], r["page"]


def term(r):
    return r["position"], r["base"], r["operand"]


def identities(r):
    return {(page(r), i) for i in r["indices"]}


def union(rows):
    mask = 0
    for r in rows:
        mask |= r["mask"]
    return mask


def compatible(r, s):
    return r["core"] != s["core"] and not (
        page(r) == page(s) and identities(r) & identities(s)
    )


def select(views, excluded):
    used = set()
    cores = set()
    complete = []
    docs = Counter()
    pages = Counter()
    terms = Counter()
    symbols = Counter()
    fonts = Counter()
    contexts = Counter()
    tags = Counter()

    def fresh(r):
        return (
            r["core"] not in cores
            and terms[term(r)] < 3
            and not contexts[(term(r), tuple(r["fonts"]))]
            and not identities(r) & used
        )

    def score(r):
        return (
            terms[term(r)],
            pages[page(r)],
            docs[r["document"]],
            symbols[(r["position"], r["base"])],
            fonts[r["fonts"][0]],
            -min(28, r["anchor"]["left"] + r["anchor"]["right"]),
            r["uid"],
        )

    def challenge(r):
        priority = (
            "fraction",
            "sign and digit",
            "decimal",
            "explicit italic",
            "mixed case",
            "descender",
            "multi-digit operand",
            "mathml",
            "letter operand",
            "letters and digits",
            "isolated sign",
        )
        features = r["features"]
        penalty = min(
            (
                tags[(r["position"], t)] + i / 4
                for i, t in enumerate(priority)
                if t in features
            ),
            default=30,
        )
        return (not features, terms[term(r)], penalty, -len(features), score(r))

    def declare(rows, arm, mask):
        gid = digest("".join(sorted(r["uid"] for r in rows)).encode())[:16]
        dims = geometry(mask, rows)
        for item in rows:
            r = register(item, arm, gid, dims)
            require(fresh(r), "reused occurrence")
            used.update(identities(r))
            cores.add(r["core"])
            docs[r["document"]] += 1
            pages[page(r)] += 1
            terms[term(r)] += 1
            symbols[(r["position"], r["base"])] += 1
            fonts[r["fonts"][0]] += 1
            contexts[(term(r), tuple(r["fonts"]))] += 1
            tags.update((r["position"], t) for t in r["features"])
            complete.append(r)

    def find(group, stress):
        su, sd, flat = ([r for r in group[k] if fresh(r)] for k in ROLES)
        if not su or not sd or not flat:
            return False
        flat_mask = union(flat)
        sub_mask = union(sd)
        rank = challenge if stress else score
        su.sort(key=rank)
        sd.sort(key=rank)
        flat.sort(key=rank)
        best = None
        hits = 0
        for s in su:
            joint = s["mask"] & flat_mask
            if not (joint & sub_mask):
                continue
            cls = letterclass(s["base"])
            dop = len(s["operand"])
            if stress:
                choices = sd
            else:
                choices = sorted(
                    sd,
                    key=lambda u: (
                        s["base"] != u["base"],
                        cls != letterclass(u["base"]),
                    ),
                )
            for u in choices:
                m = joint & u["mask"]
                if not m or not compatible(s, u):
                    continue
                if stress:
                    if not (s["features"] or u["features"]):
                        continue
                    key = lambda b, dop=dop, u=u: (
                        b["kind"] != "alphanumeric",
                        abs(len(b["operand"]) - dop)
                        + abs(len(b["operand"]) - len(u["operand"])),
                    )
                else:
                    key = lambda b, s=s, u=u, cls=cls: (
                        b["base"] not in (s["base"], u["base"]),
                        cls != letterclass(b["base"]),
                        b["kind"] == "digits",
                    )
                matches = (
                    b
                    for b in flat
                    if b["mask"] & m and compatible(s, b) and compatible(u, b)
                )
                b = min(matches, key=key, default=None)
                if b is None:
                    continue
                candidates = (s, u, b)
                if stress:
                    objective = (challenge(s), challenge(u), challenge(b))
                else:
                    objective = (
                        len({r["base"] for r in candidates}),
                        sum(r["base"].isdigit() for r in candidates),
                        len({letterclass(r["base"]) for r in candidates}),
                        sum(terms[term(r)] for r in candidates),
                        score(s),
                        score(u),
                        score(b),
                    )
                if best is None or objective < best[0]:
                    best = (objective, candidates, m & b["mask"])
                hits += 1
                break
            if hits >= (1 if stress else 12):
                break
        if best is None:
            return False
        declare(best[1], "challenge" if stress else "matched", best[2])
        return True

    grouped = defaultdict(lambda: {k: [] for k in ROLES})
    everything = {k: [] for k in ROLES}
    for r in views:
        if r["uid"] in excluded:
            continue
        row = r | {"mask": feasible(r), "features": features(r)}
        grouped[r["operand"]][r["position"]].append(row)
        everything[r["position"]].append(row)
    keys = sorted(
        (op for op, v in grouped.items() if all(v.values())),
        key=lambda op: (min(map(len, grouped[op].values())), op),
    )
    n = 0
    while n < 30 and keys:
        again = []
        for op in keys:
            if n >= 30:
                break
            if find(grouped[op], False):
                n += 1
                again.append(op)
        keys = again
    for _ in range(24):
        if not find(everything, True):
            break
    return complete


def main():
    views = json.loads(Path("tmp/views.json").read_bytes())
    excluded = json.loads(Path("review.json").read_bytes())
    require(set(excluded) <= {r["uid"] for r in views}, "unknown exclusion")
    rows = select(views, excluded)
    print(Counter(r["arm"] for r in rows))
    print(
        Counter(r["kind"] for r in rows), len({r["document"] for r in rows}), "sources"
    )
    Path("tmp/chosen.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
