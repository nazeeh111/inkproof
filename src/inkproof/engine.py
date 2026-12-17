"""Top-level visual claim verification, with optional independent layout checks."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from . import __version__, atlas
from .borders import inspect_edges
from .claims import locate, normalize_page, read_claims
from .layout import inspect_layout
from .numeric import ALPHABET, DIGITS, analyze
from .report import Report, digest, image_url
from .segments import segment
from .source import load
from .text import analyze_text


def _basic(word, status, reason, kind="text"):
    return (
        {
            "kind": kind,
            "ids": [word["id"]],
            "box": word["box"],
            "text": word["text"],
            "status": status,
            "reason": reason,
            "suggestion": None,
            "evidence": {
                "basis": "pixels",
                "review_score": 1.0 if status == "flag" else 0.0,
                "warnings": [],
                "ranking": [],
            },
        },
        None,
        None,
    )


def _is_number(word):
    if word["mode"] not in ("auto", "number"):
        return False
    chars = set(word["text"] + "".join(word["alternatives"]))
    return chars <= set(ALPHABET) and bool(chars & set(DIGITS))


def _crop(gray, word):
    x, y, r, b = word["box"]
    return gray[y:b, x:r]


def _decide(word, source, field, detail):
    if word["mode"] == "region":
        return _basic(word, "abstain", "Region provided only as a layout anchor.", "region")
    if not word["text"].strip():
        if source.max() - int(source.min()) >= 64 and (source < int(source.max()) - 52).sum() >= 5:
            return _basic(
                word, "flag", "Visible ink is present in a field submitted as empty.", "omission"
            )
        return _basic(
            word,
            "abstain",
            "An empty claim does not establish what the source originally contained.",
            "empty",
        )
    if int(source.min()) > 231 and int(source.max()) - int(source.min()) < 8:
        return _basic(
            word, "flag", "This claimed text sits on an almost uniform light region.", "blank"
        )
    if field:
        s = field.strip
        if not s.marks or len(s.marks) > 128 or s.height < 5:
            return _basic(
                word, "abstain", "The region has no dependable digit boundaries.", "number"
            )
        if not field.readings:
            return _basic(word, "abstain", "No numeral could be isolated from the marks.", "number")
        return analyze(field, source, word["text"], word["alternatives"], detail=detail)
    if word["mode"] == "number":
        return _basic(
            word, "abstain", "The numeric comparison does not cover this alphabet.", "number"
        )
    return analyze_text(source, word, detail=detail)


def _inputs(images, claims, coverage):
    if isinstance(claims, Path):
        claims = read_claims(claims)
    if isinstance(claims, list):
        claims = {"words": claims}
    if claims is None:
        if any(p.embedded is None for p in images):
            raise ValueError("An image needs a transcription. Supply text or localized claims.")
        claims = {
            "pages": [
                {"page": p.index, "words": p.embedded, "localization": "pdf_layer"} for p in images
            ]
        }
    if isinstance(claims, str):
        sections = claims.split("\f")
        if len(sections) != len(images):
            raise ValueError("Separate plain-text pages with a form feed")
        claims = {
            "pages": [
                {"page": p.index, **locate(p.gray, t)}
                for p, t in zip(images, sections, strict=True)
            ]
        }
    if not isinstance(claims, dict):
        raise ValueError("Expected a word list or document object")
    records = claims.get("pages", [claims])
    if not isinstance(records, list) or len(records) != len(images):
        raise ValueError("Provide one claim record for every selected page")
    out = []
    for p, record in zip(images, records, strict=True):
        if not isinstance(record, dict) or record.get("page", p.index) != p.index:
            raise ValueError("Claim records must match selected page numbers in order")
        record = dict(record)
        if coverage is not None:
            record["coverage"] = coverage
        out.append(normalize_page(p, record))
    return out


def verify(
    source,
    claims=None,
    *,
    dpi=180,
    pages=None,
    coverage=None,
    adapt=True,
    share_typography=False,
    embed=True,
    detail=True,
    title=None,
    check_edges=True,
):
    """Verify word and relation claims against a PDF, image or grayscale array.

    Plain str claims are text, never a remote URL or path. Pass a Path for a
    file. None reads an existing PDF text layer as untrusted claims. Source
    page indices start at one. The returned Report never changes the input.
    """
    images, file_sha, kind = load(source, dpi=dpi, pages=pages, embedded=claims is None)
    records = _inputs(images, claims, coverage)
    name = title or (Path(source).name if isinstance(source, (str, Path)) else "Document")
    if not isinstance(name, str) or len(name) > 256:
        raise ValueError("Use a short document title")
    report = Report(
        schema="inkproof.report/1",
        version=__version__,
        title=name,
        source={"sha256": file_sha, "type": kind, "dpi": dpi},
        settings={
            "adapt": bool(adapt),
            "share_typography": bool(share_typography),
            "detail": bool(detail),
            "envelope": bool(detail),
            "embed": bool(embed),
            "check_edges": bool(check_edges),
        },
        pages=[],
        reviews=[],
    )
    fields = {}
    outside = {}
    groups = {}
    # Identical page rasters share a fold identity. This prevents passing the
    # same page twice to obtain donors at the very same coordinates.
    identities = {}
    for image, record in zip(images, records, strict=True):
        identity = identities.setdefault(image.digest, image.index)
        for word in record["words"]:
            # Build the adaptation pool from source regions before selecting
            # a verifier. Changing an OCR digit into a letter must not change
            # which regions contribute to another field's fitted templates.
            if word["mode"] in ("auto", "number"):
                inside = segment(_crop(image.gray, word))
                edge = (
                    inspect_edges(image.gray, word, record["words"], inside)
                    if check_edges
                    else None
                )
                if edge:
                    rect, inside, extra = edge
                    if _is_number(word):
                        outside[(image.index, word["id"])] = extra
                else:
                    rect = tuple(word["box"])
                f = atlas.Field(image.index, word["id"], rect, inside, identity=identity)
                if _is_number(word):
                    fields[(image.index, word["id"])] = f
                if 0 < len(f.strip.marks) <= 128:
                    groups.setdefault(0 if share_typography else image.index, []).append(f)
    for group in groups.values():
        atlas.fit(group, adapt=adapt)
    counts = Counter()
    for image, record in zip(images, records, strict=True):
        page = dict(record)
        page["claims_sha256"] = digest(
            {k: page[k] for k in ("page", "size", "words", "relations", "coverage")}
        )
        page["sha256"] = image.digest
        if embed:
            page["image"] = image_url(image.gray)
        found = []
        for word in record["words"]:
            key = (image.index, word["id"])
            rect = fields[key].box if key in outside else word["box"]
            x_left, t, r, d = rect
            item, a, b = _decide(word, image.gray[t:d, x_left:r], fields.get(key), detail)
            if key in outside:
                item["input_box"] = word["box"]
                item["box"] = list(rect)
                item["evidence"]["outside"] = outside[key]
                item["evidence"]["warnings"].append("outside_box")
                item["suggestion"] = None
                item["reason"] = (
                    "There is a possible sign or separator just beyond the supplied box. Check which field owns it."
                )
                if item["status"] == "supported":
                    item["status"] = "abstain"
            if detail and a is not None:
                item["evidence"]["rasters"] = [
                    image_url(a),
                    image_url(b) if b is not None else None,
                ]
            if record["localization"] == "estimated":
                item["evidence"]["warnings"].append("estimated_box")
                item["suggestion"] = None
            found.append(item)
        if record["relations"] or record["coverage"]:
            other = inspect_layout(
                image.gray, record["words"], record["relations"], coverage=record["coverage"]
            )
            named = {(r["kind"], tuple(r["ids"])) for r in found}
            found.extend(r for r in other if (r["kind"], tuple(r["ids"])) not in named)
        for i, item in enumerate(found):
            item["key"] = f"{image.index}.{i + 1}"
            item["page"] = image.index
            counts[item["status"]] += 1
        page["findings"] = sorted(
            found,
            key=lambda r: (
                {"flag": 0, "abstain": 1, "supported": 2}[r["status"]],
                -r["evidence"].get("review_score", 0.0),
            ),
        )
        report["pages"].append(page)
    report["summary"] = {
        "fields": sum(len(p["words"]) for p in records),
        "observations": sum(counts.values()),
        **{k: counts[k] for k in ("flag", "abstain", "supported")},
    }
    return report
