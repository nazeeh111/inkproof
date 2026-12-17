"""A closed two-reading test, separate from open-ended discrepancy discovery."""

from __future__ import annotations

from .atlas import Field, fit
from .claims import normalize_page
from .comparison import Pair, compare
from .numeric import ALPHABET, raster, reading
from .segments import segment
from .source import load


def compare_field(f: Field, source, a: str, b: str, *, detail=True):
    """Render exactly two nominated readings, in the supplied order.

    A third reading may be more plausible. It never displaces either entry
    in this test. The caller decides whether abstentions count as errors.
    """
    if not all(isinstance(s, str) and len(s) <= 128 and set(s) <= set(ALPHABET) for s in (a, b)):
        raise ValueError("Closed comparison requires two literal numeric readings")
    if not f.readings or len(f.strip.marks) > 128:
        return {
            "labels": [a, b],
            "status": "abstain",
            "preference": 0,
            "stable": False,
            "reason": "No dependable digit alignment",
        }
    obs = reading(f)
    left, ops_a = raster(f, a, obs, trace=detail)
    right, ops_b = raster(f, b, obs, trace=detail)
    model = {
        "face": f.face,
        "fold": f.fold,
        "paper": f.strip.paper,
        "dark": f.strip.dark,
        "fit": "closed pair",
        "a": ops_a,
        "b": ops_b,
    }
    outcome = compare(source, f.box, Pair(a, b, left, right, model), f.strip.paper, detail=detail)
    enough = (
        outcome["stable"]
        and outcome.get("flip_pixels", 0) >= 2
        and f.strip.height >= 9
        and not set(f.strip.warnings) - {"edge_rule"}
        and "?" not in obs
    )
    outcome["status"] = ("a" if outcome["preference"] < 0 else "b") if enough else "abstain"
    return outcome


def duel(source, box, a: str, b: str, *, context_boxes=(), page=1, dpi=180):
    """Compare only A against B within an exact source box. Positive gaps favor B.

    Optional context boxes locate other numbers on the same page. No target
    or donor strings are passed to the typography fitter.
    """
    images, _, _ = load(source, dpi=dpi, pages=[page])
    image = images[0]
    words = [{"box": region, "text": ""} for region in [box, *context_boxes]]
    normalized = normalize_page(image, {"words": words})
    fields = []
    for word in normalized["words"]:
        x, y, r, bottom = word["box"]
        patch = image.gray[y:bottom, x:r]
        fields.append(Field(page, word["id"], tuple(word["box"]), segment(patch)))
    fit(fields)
    x, y, r, bottom = fields[0].box
    return compare_field(fields[0], image.gray[y:bottom, x:r], a, b)
