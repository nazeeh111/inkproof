"""Field-level metrics. A threshold always takes the entire tie group."""

from __future__ import annotations

from itertools import groupby

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit


def ratio(n, d):
    return float(n / d) if d else None


def ranking(labels, values, *, curve=False):
    """Non-interpolated threshold AP, expected effort within score ties.

    Review budgets may split a tie group uniformly. AP always takes full
    groups. A task with no positives has undefined AP and recall.
    """
    y = np.asarray(labels, dtype=int)
    s = np.asarray(values, dtype=float)
    if len(y) != len(s) or not len(y) or not np.isin(y, [0, 1]).all() or not np.isfinite(s).all():
        raise ValueError("Expected binary labels and finite scores")
    ix = np.argsort(-s, kind="stable")
    change = np.r_[s[ix][1:] != s[ix][:-1], True]
    n = np.arange(1, len(y) + 1)[change]
    hits = np.cumsum(y[ix])[change]
    added = np.diff(np.r_[0, hits])
    precision = hits / n
    total = hits[-1]
    result = dict(
        ap=ratio(added @ precision, total),
        prevalence=ratio(total, len(y)),
        recall_at_10=None,
        effort_at_80=None,
    )
    if total:
        hits_at_10 = np.interp(len(y) * 0.1, np.r_[0, n], np.r_[0, hits])
        target = 0.80 * total
        k = int(np.searchsorted(hits, target))
        before = n[k - 1] if k else 0
        found = hits[k - 1] if k else 0
        expected = before + (n[k] - before) * (target - found) / (hits[k] - found)
        result.update(recall_at_10=ratio(hits_at_10, total), effort_at_80=ratio(expected, len(y)))
    if curve:
        result["pr"] = [
            {
                "threshold": float(v),
                "reviewed": int(c),
                "found": int(t),
                "precision": float(t / c),
                "recall": ratio(t, total),
            }
            for v, c, t in zip(s[ix][change], n, hits, strict=True)
        ]
    return result


def calls(rows, *, prefix=""):
    small = dict(flag=0, supported=0, abstain=0)
    real = dict(small)
    edits = correct = wrong_clean = wrong_to_wrong = 0
    for r in rows:
        bad = r["truth"] != r["claim"]
        status = r[prefix + "status"]
        (real if bad else small)[status] += 1
        replacement = r[prefix + "suggestion"]
        if replacement is not None:
            if status != "flag":
                raise ValueError("Non-flag changes are forbidden")
            edits += 1
            correct += int(replacement == r["truth"])
            wrong_clean += int(not bad and replacement != r["truth"])
            wrong_to_wrong += int(bad and replacement != r["truth"])
    detected = real["flag"]
    total = sum(real.values())
    clean = sum(small.values())
    alerts = small["flag"] + real["flag"]
    supported = small["supported"] + real["supported"]
    return {
        "n": len(rows),
        "errors": total,
        "clean": clean,
        "flagged": alerts,
        "undecided": len(rows) - alerts - supported,
        "supported": supported,
        "true_flags": detected,
        "false_flags": small["flag"],
        "false_support": real["supported"],
        "undecided_errors": real["abstain"],
        "precision": ratio(detected, alerts),
        "recall": ratio(detected, total),
        "coverage": ratio(alerts + supported, len(rows)),
        "selective_accuracy": ratio(detected + small["supported"], alerts + supported),
        "support_error_rate": ratio(real["supported"], supported),
        "suggestions": edits,
        "exact_repairs": correct,
        "suggestion_precision": ratio(correct, edits),
        "wrong_on_clean": wrong_clean,
        "wrong_on_error": wrong_to_wrong,
        "false_correction_rate": ratio(wrong_clean, clean),
    }


def closed(rows):
    decided = [r for r in rows if r["closed_decision"]]
    return dict(
        n=len(rows),
        ties=sum(r["closed_tie"] for r in rows),
        strict_correct=sum(r["closed_strict"] for r in rows),
        strict_accuracy=ratio(sum(r["closed_strict"] for r in rows), len(rows)),
        decisions=len(decided),
        coverage=ratio(len(decided), len(rows)),
        selective_accuracy=ratio(sum(r["closed_strict"] for r in decided), len(decided)),
    )


def group(rows, key):
    return {k: list(g) for k, g in groupby(sorted(rows, key=key), key=key)}


def fit_calibrator(rows, keys):
    """Positive-slope logistic mapping on the development rows only."""
    x = np.array([[r["scores"][k] for k in keys] for r in rows], float)
    y = np.array([r["truth"] != r["claim"] for r in rows], float)
    if not np.all(np.isfinite(x)) or not 0 < sum(y) < len(y):
        raise ValueError("Bad training split")

    def loss(beta):
        z = x @ beta[1:] + beta[0]
        residual = expit(z) - y
        # L2 penalty 0.5*||weights||², unpenalized intercept.
        value = np.logaddexp(0, z).sum() - z @ y + 0.5 * (beta[1:] @ beta[1:])
        return value, np.r_[residual.sum(), x.T @ residual + beta[1:]]

    result = minimize(
        loss,
        np.zeros(len(keys) + 1),
        jac=True,
        method="L-BFGS-B",
        bounds=[(None, None)] + [(0, None)] * len(keys),
    )
    if not result.success:
        raise ValueError("Logistic fit failed")
    return {
        "keys": list(keys),
        "coefficients": result.x.round(10).tolist(),
        "support": len(y),
        "errors": int(y.sum()),
        "development_only": True,
    }


def probability(rows, calibrator):
    b = calibrator["coefficients"]
    keys = calibrator["keys"]
    x = np.array([[r["scores"][k] for k in keys] for r in rows], float)
    return expit(b[0] + x @ b[1:])


def calibration(labels, probabilities):
    y = np.array(labels, dtype=float)
    p = np.array(probabilities, dtype=float)
    if len(y) != len(p) or not len(y) or not np.isfinite(p).all() or min(p) < 0 or max(p) > 1:
        raise ValueError("Calibration requires a probability for every case")
    buckets = np.minimum(9, np.floor(10 * p).astype(int))
    bins = []
    ece = 0.0
    for i in range(10):
        locations = buckets == i
        count = int(locations.sum())
        hits = int(y[locations].sum())
        avg = float(p[locations].mean()) if count else None
        bins.append(
            dict(
                lo=i / 10,
                hi=(i + 1) / 10,
                n=count,
                observed=hits,
                mean_p=avg,
                error_rate=ratio(hits, count),
            )
        )
        if count:
            ece += abs(avg * count - hits)
    return {"ece": ece / len(p), "brier": float(np.mean((p - y) ** 2)), "bins": bins}


def _multiplicities(keys, draws, seed):
    # Reusing distinct count vectors makes pairwise resampling inexpensive.
    families = sorted(set(keys))
    m = len(families)
    sampled = np.random.default_rng(seed).multinomial(m, [1 / m] * m, size=draws)
    counts, weights = np.unique(sampled, axis=0, return_inverse=True)
    return np.array([families.index(k) for k in keys]), counts, weights.ravel()


def _resample_ap(labels, scores, cluster_index, counts):
    idx = np.argsort(-scores, kind="stable")
    change = np.r_[scores[idx][1:] != scores[idx][:-1], True]
    result = []
    for start in range(0, len(counts), 64):
        w = counts[start : start + 64, cluster_index[idx]]
        hits = (w * labels[idx]).cumsum(axis=1)[:, change]
        seen = w.cumsum(axis=1)[:, change]
        added = np.diff(hits, axis=1, prepend=0)
        precision = np.divide(hits, seen, out=np.zeros_like(hits, dtype=float), where=seen > 0)
        total = hits[:, -1]
        result.append(
            np.divide(
                (added * precision).sum(1), total, out=np.full(len(total), np.nan), where=total > 0
            )
        )
    return np.concatenate(result)


def _interval(a):
    finite = a[np.isfinite(a)]
    return {
        "low": float(np.percentile(finite, 2.5)) if len(finite) else None,
        "high": float(np.percentile(finite, 97.5)) if len(finite) else None,
        "valid": len(finite),
        "draws": len(a),
    }


def resample(rows, names, *, seed=19387, draws=4000, merge_weather=False, competitors=()):
    """Paired series bootstrap. Omit and count undefined draws explicitly."""

    def key(r):
        if merge_weather and r["family"] in {"observatory", "quarter"}:
            return "weather"
        return r["family"]

    families = [key(r) for r in rows]
    ci, counts, weights = _multiplicities(families, draws, seed)
    labels = np.array([r["claim"] != r["truth"] for r in rows])
    columns = {}
    for name in names:
        scores = np.array([r["scores"][name] for r in rows], dtype=float)
        columns[name] = _resample_ap(labels, scores, ci, counts)[weights]
    out = {
        "seed": seed,
        "clusters": sorted(set(families)),
        "draws": draws,
        "ap": {k: _interval(v) for k, v in columns.items()},
        "paired_gain": {
            k: _interval(columns["inkproof"] - v) for k, v in columns.items() if k != "inkproof"
        },
    }

    included = [columns[m] for m in competitors if m in columns]
    if included:
        out["gain_over_max"] = _interval(columns["inkproof"] - np.maximum.reduce(included))

    def sample(status):
        return counts @ np.bincount(
            ci, weights=np.array([int(status(r)) for r in rows]), minlength=counts.shape[1]
        )

    def sample_rate(a, b):
        return _interval(np.divide(a, b, out=np.full_like(a, np.nan), where=b != 0)[weights])

    n = sample(lambda r: True)
    errors = sample(lambda r: r["truth"] != r["claim"])
    found = sample(lambda r: r["status"] == "flag" and r["truth"] != r["claim"])
    flags = sample(lambda r: r["status"] == "flag")
    supported = sample(lambda r: r["status"] == "supported")
    correct = sample(lambda r: r["status"] == "supported" and r["truth"] == r["claim"])
    out.update(
        precision=sample_rate(found, flags),
        recall=sample_rate(found, errors),
        coverage=sample_rate(flags + supported, n),
        selective_accuracy=sample_rate(found + correct, flags + supported),
    )
    return out
