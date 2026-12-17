"""Explicitly regenerate the engine findings using original, normalized claims."""

from .audit import PROFILE, audit
from .engine import verify
from .report import Report


def refit(report: Report, source) -> dict:
    """Bind raw bytes, replay the receipts and compare every regenerated finding.

    Edits, display title and supplemental metadata are outside this comparison.
    The report supplies its own settings and input claims. An audit requiring
    provenance of the submitted values must compare to a separate input record.
    """
    receipt = report.replay(source)
    pages = report["pages"]
    keys = ("page", "size", "words", "coverage", "relations", "localization")
    inputs = {"pages": [{k: p[k] for k in keys} for p in pages]}
    options = {
        k: report["settings"][k]
        for k in ("embed", "detail", "share_typography", "adapt", "check_edges")
    }
    pdf = report["source"]["type"] == "pdf" and all(p["localization"] == "pdf_layer" for p in pages)
    if pdf:
        # The implicit PDF branch reconstructs words directly, so it cannot
        # recover this option from the normalized claims passed to other inputs.
        if any(p["coverage"] != pages[0]["coverage"] for p in pages):
            raise ValueError("Embedded text extraction needs the same coverage option on all pages")
        options["coverage"] = pages[0]["coverage"]
    process = verify
    if "profile" in report["settings"]:
        from .guard import PROFILE as GUARDED
        from .guard import verify_guarded

        family = report["settings"]["profile"]
        if family not in (PROFILE, GUARDED):
            raise ValueError("Unknown report profile")
        process = verify_guarded if family == GUARDED else audit
        options.update({k: report["settings"][k] for k in ("points", "replicated")})
    fresh = process(
        source,
        None if pdf else inputs,
        pages=[p["page"] for p in pages],
        dpi=report["source"]["dpi"],
        **options,
    )
    if fresh["source"] != report["source"]:
        raise ValueError("Original source metadata changed")
    if fresh["summary"] != report["summary"]:
        raise ValueError("Summary differs from the refit")
    for a, b in zip(pages, fresh["pages"], strict=True):
        if a["claims_sha256"] != b["claims_sha256"]:
            raise ValueError("Normalized claims changed on page " + str(a["page"]))
        if a["findings"] != b["findings"]:
            raise ValueError("Findings differ from the refit on page " + str(a["page"]))
    return {
        **receipt,
        "refitted": True,
        "pdf_layer_reextracted": pdf,
        "observations": len(fresh.findings),
    }
