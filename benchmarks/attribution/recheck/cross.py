"""Compare independent results to reported fields, gates and interval endpoints."""

import json
import runpy
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from scipy.stats import hypergeom

here = Path(__file__).resolve().parent
with redirect_stdout(StringIO()):
    raw = runpy.run_path(str(here / "score.py"))
root = raw["root"] / "results/attribution"
labels, geom = raw["labels"], raw["geom"]
for original, geometric, published in zip(
    labels,
    geom,
    map(json.loads, (root / "fields.jsonl").read_bytes().splitlines()),
    strict=True,
):
    pred = geometric["pred"].copy()
    pred["conditional"] = pred.pop("ctc")
    assert pred == published["pred"]
    assert original["id"] == published["id"] and original["screen"] == published["screen"]
    assert (original["mark"] or -1) == published["target"]
print("All 6000 decisions, targets and screen tags matched")
m = json.loads((root / "metrics.json").read_bytes())
for name, group in (
    ("full", labels),
    ("screened", [r for r in labels if r["screened"]]),
):
    for key, out in m[name]["methods"].items():
        v = [r["outcome"]["ctc" if key == "conditional" else key] for r in group]
        for x, k in [(1, "right"), (-1, "wrong"), (0, "withheld")]:
            assert out[k] == v.count(x)
            if name == "full":
                assert abs(m["weighted"]["methods"][key][k] - out[k] * 2273 / 600) < 1e-10
                lo, hi = m["population_intervals"][key][k]
                assert hypergeom.sf(out[k] - 1, 2273, lo, 600) >= 0.025
                assert hypergeom.cdf(out[k], 2273, hi, 600) >= 0.025
                if lo > 0:
                    assert hypergeom.sf(out[k] - 1, 2273, lo - 1, 600) < 0.025
                if hi < 2273:
                    assert hypergeom.cdf(out[k], 2273, hi + 1, 600) < 0.025
print("All count cells and 30 exact population endpoints pairs matched")
assert m["verdict"]["primary"] == "missed" and m["verdict"]["heuristic"] == "missed"
for line in (here / "validate.log").read_text().splitlines():
    if not line.startswith(("LOO", "bootstrap")):
        continue
    mode, key, n, low, high = line.split()
    target = {
        "retention": "keep",
        "removal": "remove",
        "selective": "methods ownership selective",
        "coverage": "methods ownership coverage",
        "gain": "gain",
        "thin": "methods thin accuracy",
        "thin_sel": "methods thin selective",
        "thin_mark": "methods thin marked",
        "thin_plain": "methods thin plain",
        "pp": "methods conditional accuracy",
        "thin_minus_pp": "vs_pp thin",
    }
    if key not in target:
        continue
    for thread in ("uncertainty", "weighted_uncertainty"):
        block = m[thread]
        for path in target[key].split():
            block = block[path]
        pair = block["percentile" if mode == "bootstrap" else "range"]
        assert int(n[:-1]) == block["valid" if mode == "bootstrap" else "valid_omissions"]
        assert max(abs(float(low) - pair[0]), abs(float(high) - pair[1])) <= 0.000000501, (
            line,
            pair,
        )
print("Raw and weighted sensitivity results agree at six decimal places")
