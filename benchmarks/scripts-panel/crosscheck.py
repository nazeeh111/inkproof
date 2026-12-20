"""Independent second extraction of registered PDF glyphs using pdfminer.six."""

import unicodedata
from collections import defaultdict

from pdfminer.converter import PDFPageAggregator
from pdfminer.layout import LTChar
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage


def glyphs(obj):
    if isinstance(obj, LTChar):
        yield obj
    elif hasattr(obj, "__iter__"):
        for c in obj:
            yield from glyphs(c)


def norm(text):
    return unicodedata.normalize("NFKC", text).replace("−", "-").replace("–", "-").replace("‐", "-")


def extract(root, records):
    groups = defaultdict(lambda: defaultdict(list))
    for row in records:
        groups[row["pdf"]][row["page"]].append(row)
    matches = []
    defects = []
    for file, pages in sorted(groups.items()):
        print("Cross-check", file, len(pages), flush=True)
        manager = PDFResourceManager()
        device = PDFPageAggregator(manager, laparams=None)
        interpreter = PDFPageInterpreter(manager, device)
        with (root / file).open("rb") as stream:
            found = PDFPage.get_pages(stream, pagenos={p - 1 for p in pages}, maxpages=0)
            for pn, page in zip(sorted(pages), found, strict=True):
                interpreter.process_page(page)
                chars = [(norm(c.get_text()), c.bbox) for c in glyphs(device.get_result())]
                for row in pages[pn]:
                    boxes = []
                    for ch, (left, b, r, t) in zip(
                        row["base"] + row["operand"], row["char_bounds"], strict=True
                    ):
                        x = (left + r) / 2
                        y = (b + t) / 2
                        hits = [
                            (z, box)
                            for z, box in chars
                            if box[0] <= x <= box[2] and box[1] <= y <= box[3]
                        ]
                        agree = [box for z, box in hits if z == ch]
                        if len(agree) != 1:
                            defects.append(
                                dict(
                                    uid=row["uid"],
                                    wanted=ch,
                                    nearby=hits,
                                    nearest=sorted(
                                        chars,
                                        key=lambda a: (a[1][0] - left) ** 2 + (a[1][1] - b) ** 2,
                                    )[:3],
                                )
                            )
                        else:
                            boxes.append([round(c, 5) for c in agree[0]])
                    matches.append(dict(uid=row["uid"], boxes=boxes))
        device.close()
    return sorted(matches, key=lambda r: r["uid"]), defects
