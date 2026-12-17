"""Write local IIIF Presentation 3 review comments for one upright, full-page scan.

The caller supplies an explicit mapping from one InkProof page to one IIIF
Canvas with the same orientation and extent. No requests are made or sent.
Use an annotation page identifier unique to this report and Canvas.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from inkproof import Report


def _http_id(uri: str) -> str:
    parsed = urlsplit(uri)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username is not None
        or "#" in uri
        or "?" in uri
        or any(ch.isspace() for ch in uri)
    ):
        raise ValueError("Use an HTTP(S) identifier without credentials, query or fragment")
    return uri


def _xywh(box, image_size, canvas_size):
    """Round boundaries outward. The last two numbers are extents."""
    x0, y0, x1, y1 = box
    width, height = image_size
    cw, ch = canvas_size
    if not all(type(v) is int for v in (*box, *image_size, *canvas_size)):
        raise ValueError("Expected integer coordinates and dimensions")
    if not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError("Finding outside the image")
    if cw <= 0 or ch <= 0 or cw * height != ch * width:
        raise ValueError("This example supports proportional, full-page scaling only")
    left, top = x0 * cw // width, y0 * ch // height
    right = (x1 * cw + width - 1) // width
    bottom = (y1 * ch + height - 1) // height
    return f"xywh={left},{top},{right - left},{bottom - top}"


def comments(report: Report, source, page: int, canvas_id: str, canvas_size, annotation_id: str):
    """Map original flags to review comments, never to replacement OCR text."""
    report.replay(source)
    canvas_id = _http_id(canvas_id)
    annotation_id = _http_id(annotation_id)
    if annotation_id == canvas_id:
        raise ValueError("Provide a separate annotation page identifier")
    matches = [p for p in report["pages"] if p["page"] == page]
    if len(matches) != 1:
        raise ValueError("Provide one existing report page number")
    record = matches[0]
    # Also fail on incompatible dimensions when there are no flags.
    _xywh([0, 0, *record["size"]], record["size"], canvas_size)
    items = []
    for finding in record["findings"]:
        if finding["status"] != "flag":
            continue
        if not re.fullmatch(rf"{page}\.[1-9][0-9]*", finding["key"]):
            raise ValueError("Expected a numeric InkProof observation key")
        selector = _xywh(finding["box"], record["size"], canvas_size)
        items.append(
            {
                "id": f"{annotation_id.rstrip('/')}/item/{len(items) + 1}",
                "type": "Annotation",
                "motivation": "commenting",
                "body": {
                    "type": "TextualBody",
                    "format": "text/plain",
                    "language": "en",
                    "value": (
                        f"InkProof observation {finding['key']} was flagged. "
                        "Check the original page and reviewer decisions before editing."
                    ),
                },
                "target": {
                    "type": "SpecificResource",
                    "source": canvas_id,
                    "selector": {"type": "FragmentSelector", "value": selector},
                },
            }
        )
    return {
        "@context": "http://iiif.io/api/presentation/3/context.json",
        "id": annotation_id,
        "type": "AnnotationPage",
        "items": items,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("--page", type=int, required=True)
    p.add_argument("--canvas", required=True, help="Existing Canvas URI")
    p.add_argument("--size", type=int, nargs=2, metavar=("WIDTH", "HEIGHT"), required=True)
    p.add_argument("--annotations", required=True, help="New annotation page URI")
    args = p.parse_args()
    try:
        result = comments(
            Report.read(args.report),
            args.source,
            args.page,
            args.canvas,
            args.size,
            args.annotations,
        )
    except (OSError, KeyError, ValueError, TypeError) as exc:
        p.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
