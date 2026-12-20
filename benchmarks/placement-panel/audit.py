"""Produce a compact source and registration report without scoring anything."""

import argparse
import json
from collections import Counter
from pathlib import Path

from build_panel import read
from fetch import require, verify
from replay import validate


def table(heading, pairs):
    return (
        "| "
        + heading
        + " | Count |\n| --- | ---: |\n"
        + "".join(f"| {k} | {v} |\n" for k, v in pairs)
    )


def render(folder):
    entries = verify()
    refs, _ = validate(folder)
    rows = list(refs.values())
    cross = read(folder / "crosscheck.json")
    require([r["id"] for r in cross] == list(refs), "incomplete cross-check")
    glyphs = [g for r in cross for g in r["pdfminer"]]
    maxdiff = max(
        abs(v - u)
        for g in glyphs
        for v, u in zip(g["origin"], g["pdfium"], strict=True)
    )
    require(maxdiff <= 0.10001, "inconsistent text origin")
    anchors = read("tmp/anchors.json")
    geometry = Counter()
    gids = set()
    with Path("tmp/geometry.jsonl").open() as source:
        for line in source:
            r = json.loads(line)
            geometry[r.get("reject", "accepted")] += 1
            require(r["uid"] not in gids, "duplicate geometry")
            gids.add(r["uid"])
    require(gids == {r["uid"] for r in anchors}, "unprocessed anchors")
    views = read("tmp/views.json")
    exclusions = read("review.json")
    require(not set(refs) & set(exclusions), "excluded record selected")
    ledger = read("sources.json")
    loaded = [f for entry in ledger for f in entry["files"]]
    docs = {r["document"] for r in rows}
    pages = {(r["document"], r["page"]) for r in rows}
    primary = [r for r in rows if r["arm"] == "matched"]
    stress = [r for r in rows if r["arm"] == "challenge"]
    pm = {r["set"] for r in primary}
    pt = {r["set"] for r in stress}
    windows = {
        (r["crop"][2] - r["crop"][0], r["crop"][3] - r["crop"][1], r["split"])
        for r in rows
    }
    equal = sum(len({r["base"] for r in primary if r["set"] == g}) == 1 for g in pm)
    fonts = {f for r in rows for f in r["fonts"]}
    paragraphs = {(r["document"], r["paragraph"]) for r in rows}
    labels = Counter(r["kind"] for r in rows)
    support = Counter(r["split_guard"] for r in rows)
    event_counts = Counter((r["base"], r["operand"], r["position"]) for r in rows)
    require(max(event_counts.values()) <= 3, "repeated term")
    summary = f"""# Registration audit

This is a deliberately curated test of local script position. The unit of
matching is a triple. Each triple has one ordinary baseline operand, one
subscript and one superscript. The image width, image height and two
full-height windows are identical within every triple.

## Scope

| Stratum | Target triples | Retained triples | Crops | Article versions |
| --- | ---: | ---: | ---: | ---: |
| Matched operand | 30 | {len(pm)} | {len(primary)} | {len({r["document"] for r in primary})} |
| Challenge | 24 | {len(pt)} | {len(stress)} | {len({r["document"] for r in stress})} |

The {len(rows)} crops come from {len(paragraphs)} paragraphs on {len(pages)} PDF pages in
{len(docs)} articles. They use {len(windows)} distinct aperture geometries and
{len(fonts)} PDF font names. A font name can identify a subset of a typeface.
There are {len(event_counts)} distinct triples of base text, operand text
and placement. A repeated expression has at most three occurrences and no
repeated font tuple. All tightly trimmed grayscale ink arrays are distinct.

The matched stratum uses {len({r["operand"] for r in primary})} distinct normalized operands.
The base text varies within {len(pm) - equal} of the {len(pm)} matched groups.
The design does not balance base text. The challenge stratum matches apertures
and placement counts while allowing different operand strings. Shortfalls
from the targets reflect the strict joint requirements, the order of
matching and the limited range of source notation. This is a greedy
selection. More combinations might be possible with reassignment.

## Source commitments and attrition

The [frozen protocol](../SELECTION.md) covers {len(ledger)} article versions.
The [source catalog](../sources.json) pins {len(loaded)} retrieved files totaling
{sum(f["bytes"] for f in loaded):,} bytes. Of these versions, {len(entries)} supply an eligible
JATS and published PDF pair. The remaining frame entries are listed below.

"""
    for item in ledger:
        if item["status"] != "ok":
            why = item["status"].split(": ", 1)[1]
            if why == "not original research":
                why = "The archive identifies this article as a review"
            elif why.startswith("size limit"):
                why = "The PDF exceeded the size limit " + why.removeprefix(
                    "size limit "
                )
            summary += f"- {item['document']}. {why}.\n"
    summary += """
The NLM archive metadata classified the eligible pairs as open access
under CC BY, without manuscript, retraction or historical OCR flags.
Each article registered here also has a CC BY 4.0 grant in its JATS
permissions. The XML and PDF file digests matched the corresponding
archive metadata. The same DOI was present in all three files.
See the [attribution notice](ATTRIBUTION.md).

"""
    summary += table(
        "Registration stage",
        [
            ("Uniquely aligned candidate positions", len(anchors)),
            ("Valid text-layer geometry", geometry["accepted"]),
            ("At least one intact common-band crop", len(views)),
            ("Reviewed exclusions before scoring", len(exclusions)),
            ("Sealed positions", len(rows)),
        ],
    )
    summary += """
Each stage counts candidate splits. Some candidates overlap the same
source token, so these figures do not measure the incidence of mathematical
notation. Only the final positions have disjoint occurrences. The final
matching and deduplication steps also omit many valid alternatives.

## Registration procedure

The curator fixed the sampling frame and conditions before retrieving
article XML and PDF data. The program selects direct body paragraphs
under the article body or a section. It reads plain text and explicit
single-level JATS or inline MathML scripts. It omits citations, complex
or paired scripts and other nested material. The label is fixed in the
XML pass. Deterministic hash order limits common ordinary controls per
article to three per base and operand, with upper bounds of 240 numeric,
150 letter and 150 alphanumeric candidates. Explicit scripts have no such
thinning. Context matching normalizes Unicode and typography, retains
letters, numbers and common mathematical delimiters and requires an
unambiguous match in both the whole XML text and whole PDF text. At least
ten surrounding characters and the entire nominated sequence must agree.

The PDF text layer provides registration. PDFium records each character
index, font name and rectangle. Poppler renders complete original pages
at 150 dpi in grayscale. The reference carries the SHA-256 digest of
each decoded page as well as integer crop coordinates. Both full-height
windows contain their respective native PDF boxes. Each crop has at
least two blank rows above and below its visible content, plus a plain
one-pixel guard just outside all four edges. The boundary never passes
through an eight-connected component of nonwhite pixels.

"""
    summary += table("Separation at the internal boundary", sorted(support.items()))
    summary += """
Registration implementation details were resolved before the seal. Some
publishers place the license link inside the license paragraph or use the
NISO license reference next to an explicit CC BY grant. All confirmed
versions of these formats are accepted. Contiguous pages may render in
short batches. Partial geometry work was resumed by checking source
fields and consumed IDs. Natural low-resolution script gaps do not always
contain a fully blank column. The final separation rule checks every
horizontal and diagonal neighbor across the boundary on all candidates.
Both the original and the expanded checks preserve the source rectangles
and raw pixels. A common horizontal margin of up to seven extra pixels
per side is allowed where the source leaves space. These choices concerned
source registration only. There was no OCR or verifier feedback.

## Independent checks

"""
    summary += f"""Two XML readers, ElementTree and lxml, confirm the source roles and exact
strings for all {len(anchors):,} contextual matches before final selection.
The lxml record for each retained pair contains an XPath, raw base and
operand, and paragraph text digest. Two PDF readers, PDFium and pdfminer.six,
confirm {len(glyphs)} nominated characters. Their text origins agree within
0.10 PDF point on each axis. The largest recorded coordinate difference
is {maxdiff:.5f} point. This uses the actual text matrix including rise,
since different fonts' line boxes can fail to enclose a painted math
symbol. The cross-check requires a unique character of the expected
identity at the registered position.

A single AI curator inspected the selected placements and neighboring
page pixels before sealing. This review also screened ordinary text in
the candidate pool for untagged citations and supplementary references.
The [review log](../review.json) records excluded candidates, including
a composite font glyph that prevented character-by-character agreement.
No human annotation or inter-rater study took place. The marks remain
in their original relative positions.

"""
    summary += table("External source of the sealed labels", sorted(labels.items()))
    summary += """
## Coverage and limitations

"""
    keys = [
        "sign and digit",
        "fraction",
        "decimal",
        "multi-digit operand",
        "isolated sign",
        "explicit italic",
        "mathml",
        "mixed case",
        "descender",
        "letter operand",
        "letters and digits",
    ]
    tally = Counter(t for r in rows for t in r["features"])
    summary += table(
        "Source feature, overlapping counts", [(k, tally[k]) for k in keys]
    )
    summary += """
Feature names describe source text. Explicit italic counts only marked
italics in a base. Ordinary mathematical italic defaults may occur in
addition. The mixed-case and descender categories are spelling-based.
The two script labels come from markup, while baseline controls come
from ordinary runs of the same article text. Characters, visual size,
font, subject and paper can still correlate with role. A balanced design
cannot remove those differences. Cases share documents, pages and
typography. This panel evaluates nominated positions on existing printed
pages. It provides no evidence about line finding, transcription, natural
prevalence or degradation on historical scans.
"""
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--panel", type=Path, default=Path("sealed"))
    cli.add_argument("--check", action="store_true")
    opts = cli.parse_args()
    text = render(opts.panel)
    out = opts.panel / "REGISTRATION.md"
    if opts.check:
        require(text == out.read_text(), "audit differs")
    else:
        with out.open("x") as f:
            f.write(text)
