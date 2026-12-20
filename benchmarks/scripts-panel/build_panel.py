"""Build anonymous stimuli and attribution from the frozen registrations."""

import json
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image

from choose import locked
from fetch import JOSS, MATH, PHYS, ROOT, digest, verify
from geometry import unpack


def lines(rows):
    return "".join(
        json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
        for r in rows
    )


def compact(el):
    return " ".join("".join(el.itertext()).split())


def attribution(rows):
    selected = sorted({r["source"] for r in rows if r["family"] == "journal"})
    front = f"""# Sources and reuse of page excerpts

The PNGs are grayscale crops rendered at 216 dpi from existing publisher PDFs.
There is no typesetting or redrawing. Each image inherits the terms below for
its family. Identify it by matching the filename stem to the ID in the
reference manifest. Keep this notice with redistributed crops. The source
licenses are separate from the software license. No endorsement is implied.

## Physics

Ryan D. Martin, Emma Neary, Joshua Rinaldo and Olivia Woodman.
[Introductory Physics: Building Models to Describe Our World](https://github.com/OSTP/PhysicsArtofModelling/tree/{PHYS}).
The [publisher PDF](https://github.com/OSTP/PhysicsArtofModelling/blob/{PHYS}/tex/BuildingModelsToDescribeOurWorld.pdf)
on printed page ii (PDF page 3) states “This textbook is shared under the
CC-BY-SA 3.0 (Creative Commons) license.” The original grant is [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/).
The [project notice](https://github.com/OSTP/PhysicsArtofModelling/blob/{PHYS}/README.md)
lists [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).
Both source notices are preserved here. The grayscale crop adaptations are
distributed under CC BY-SA 4.0. [Section 4(b) of the 3.0 license](https://creativecommons.org/licenses/by-sa/3.0/legalcode.en)
allows adaptations under a later version with the same license elements.

## Mathematics

Peleg Bar Sapir and contributors.
[Mathematics for Science Students](https://github.com/pelegs/maths_book/tree/{MATH}).
The [repository dedication](https://github.com/pelegs/maths_book/blob/{MATH}/LICENSE)
is [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
The crops of the author's typeset text and equations retain that dedication.

## Journal articles

The following authors retain copyright in their respective *Journal of Open
Source Software* articles. The [publisher repository](https://github.com/openjournals/joss-papers/tree/{JOSS})
supplies both article PDFs and JATS XML. Each cited JATS record explicitly
specifies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The journal crops are distributed under the same license.

"""
    parts = [front]
    for name in selected:
        meta = ET.parse(ROOT / name).find("front/article-meta")
        url = meta.find("permissions/license").get("{http://www.w3.org/1999/xlink}href")
        if url != "https://creativecommons.org/licenses/by/4.0/":
            raise ValueError(name)
        doi = meta.findtext('article-id[@pub-id-type="doi"]')
        title = compact(meta.find("title-group/article-title"))
        byline = []
        for c in meta.findall('contrib-group/contrib[@contrib-type="author"]'):
            if c.find("name") is None:
                byline.append(compact(c.find("collab")))
            else:
                n = c.find("name")
                byline.append(
                    " ".join(
                        part
                        for part in [
                            n.findtext("given-names"),
                            n.findtext("surname"),
                            n.findtext("suffix"),
                        ]
                        if part
                    )
                )
        assert byline and doi
        parts.append(f"- {', '.join(byline)}. [{title}](https://doi.org/{doi}).\n")
    return "".join(parts)


def read(path):
    return json.loads(Path(path).read_text())


def build(root):
    verify()
    review = read("review.json")
    views = read("tmp/views.json")
    chosen = locked(views, review)
    if chosen != read("tmp/chosen.json"):
        raise ValueError("selection does not replay")
    chosen.sort(key=lambda r: r["uid"])
    ids = {r["uid"] for r in chosen}
    raw = {r["uid"]: r for r in read("tmp/geometry.json") if r["uid"] in ids}
    assert len(raw) == len(chosen)
    credits = attribution(chosen)
    root.mkdir(exist_ok=False, parents=True)
    images = root / "images"
    images.mkdir(exist_ok=False)
    refs = []
    inputs = []
    native = []
    hashes = []
    for item in chosen:
        ident = item["uid"]
        original = raw[ident]
        tile, (ox, oy) = unpack(original)
        x0, y0, x1, y1 = item["crop"]
        w, h = x1 - x0, y1 - y0
        pix = tile[y0 - oy : y1 - oy, x0 - ox : x1 - ox]
        assert pix.shape == (h, w)
        target = images / f"{ident}.png"
        Image.fromarray(pix).save(target)
        split = item["split"]
        boxes = [[0, 0, split, h], [split, 0, w, h]]
        inputs.append(dict(id=ident, boxes=boxes))
        native.append(
            dict(
                id=ident, boxes=[[a - x0, b - y0, c - x0, d - y0] for a, b, c, d in item["native"]]
            )
        )
        hashes.append(dict(id=ident, png=digest(target.read_bytes()), pixels=digest(pix.tobytes())))
        ref = {
            key: v for key, v in item.items() if key not in ("uid", "anchor_left", "anchor_right")
        }
        ref["id"] = ident
        support = item["anchor_left"] + item["base"] + item["operand"] + item["anchor_right"]
        ref["anchor"] = {
            "left": len(item["anchor_left"]),
            "right": len(item["anchor_right"]),
            "sha256": digest(support.encode()),
        }
        refs.append(ref)
    for stem, data in [
        ("blind", inputs),
        ("native", native),
        ("reference", refs),
        ("images", hashes),
    ]:
        (root / (stem + ".jsonl")).write_text(lines(data))
    (root / "ATTRIBUTION.md").write_text(credits)
    print("Generated", len(refs), "crops in", root)


if __name__ == "__main__":
    import argparse

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path, help="New folder for the rebuilt panel")
    build(cli.parse_args().output)
