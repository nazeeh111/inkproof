"""Frozen sampling and visual-screen rules. No image content is used."""
from collections import Counter, defaultdict
from hashlib import sha256
import hmac
import re

PILOT = "1914_145_0673"
MAX_DRAW = 600
SLOTS = 30
TOKENS = re.compile(r"(\?|[0-9]+(?:[,.\u00b7][0-9]+)?)(?:/([refcupd]+))?")
FLAGS = {
    "r": "distinct boundary rule",
    "e": "separate peripheral ink or neighbor fragment",
    "f": "foreign glyph or potentially confusing intrusion",
    "c": "possible target clipping",
    "u": "field uncertain or illegible",
    "p": "internal mark or position uncertain",
    "d": "digit or count uncertain",
}


def require(test, message):
    if not test:
        raise ValueError(message)


def overlap(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def apportion(seen, new, cap=MAX_DRAW):
    """Allocate inclusively. Unexposed scans have twice the target sampling rate."""
    n = min(cap, seen + new)
    if seen and new:
        total = seen + 2 * new
        desired = (4 * n * new + total) // (2 * total)
        m = min(new, n-1, max(1, n-seen, desired))
    else:
        m = min(n, new)
    return {"new": m, "seen": n - m}


def tag(seed, purpose, name):
    return hmac.new(seed, (purpose + "|" + name).encode("ascii"), "sha256").digest()


def draw_keys(seed, stratum, keys, n):
    """Partial Fisher-Yates with rejection to remove integer-reduction bias."""
    order = sorted(keys)
    for i in range(n):
        gap = len(order) - i
        limit = 2**256 - (2**256 % gap)
        counter = 0
        while True:
            block = tag(seed, "selection:" + stratum, f"{i}:{counter}")
            value = int.from_bytes(block, "big")
            if value < limit:
                break
            counter += 1
        j = i + value % gap
        order[i], order[j] = order[j], order[i]
    return order[:n]


def sample(eligible, earlier, cache, seed):
    """Eligibility, overlap and status precede the sample. Input rows stay unchanged."""
    rows = {r["key"]: r.copy() for r in eligible}
    require(len(rows) == len(eligible), "Duplicate position")
    require(set(earlier) <= set(rows), "Earlier draw outside reference frame")
    used = defaultdict(dict)
    for k, old in earlier.items():
        r = rows[k]
        require(old["box"] == r["box"], "Prior geometry differs")
        used[r["scan"]][k] = r["box"]
    buckets = {"seen": [], "new": []}
    for k, r in rows.items():
        s, b = r["scan"], r["box"]
        require(s != PILOT, "Pilot in released eligible frame")
        hits = sorted(k0 for k0, rect in used.get(s, {}).items() if overlap(b, rect))
        r.update(hits=hits, pi_num=0, pi_den=1, stratum="none")
        if k in earlier:
            r["status"] = "earlier_draw"
        elif hits:
            r["status"] = "earlier_intersection"
        elif s not in cache:
            r["status"] = "scan_unavailable"
        else:
            r["stratum"] = "seen" if s in used else "new"
            buckets[r["stratum"]].append(k)
    counts = {k: len(g) for k, g in buckets.items()}
    allocation = apportion(**counts)
    selected = []
    for s, keys in buckets.items():
        n = allocation[s]
        take = set(draw_keys(seed, s, keys, n))
        require(len(take) == n and (not keys or n > 0), "Invalid sample size")
        for k in keys:
            r = rows[k]
            r.update(pi_num=n, pi_den=len(keys), status="sample" if k in take else "not_drawn")
            if k in take:
                r["id"] = tag(seed, "anonymous", k).hex()[:32]
                selected.append(r)
    selected.sort(key=lambda r: tag(seed, "visual", r["key"]))
    for i, r in enumerate(selected):
        r.update(sheet=1+i//SLOTS, slot=1+i%SLOTS)
    require(len({r["id"] for r in selected}) == len(selected), "Duplicate anonymous ID")
    stats = dict(population=counts, allocation=allocation,
                 dispositions=Counter(r["status"] for r in rows.values()))
    return rows, selected, stats


def visual_decision(reference, token):
    m = TOKENS.fullmatch(token)
    require(m is not None, "Bad observation token")
    visual, flags = m[1], m[2] or ""
    require(len(flags) == len(set(flags)), "Repeated flag")
    agree = re.sub(r"[.,·]", ".", reference) == re.sub(r"[.,·]", ".", visual)
    uncertain = visual == "?" or bool(set(flags) - set("re"))
    category = ("flagged_disagreement" if uncertain and not agree else
                "flagged" if uncertain else "disagreement" if not agree else "retain")
    return {"observation":visual, "flags":flags, "equivalent":agree,
            "literal_match":reference == visual, "screen":category,
            "screened":category == "retain"}
