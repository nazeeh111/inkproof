"""Make the sealed anonymous crops, registrations and redistribution notice."""

import argparse
import json
from pathlib import Path
from xml.etree import ElementTree as ET

from PIL import Image

from choose import select
from fetch import ROOT, digest, license_url, require, verify
from windows import image_part, split_guard, trim_hash


def read(path):
    return json.loads(Path(path).read_bytes())


def lines(rows):
    return "".join(
        json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n"
        for r in rows
    )


def compact(e):
    return " ".join("".join(e.itertext()).split())


def authors(art):
    credit = []
    for c in art.findall("contrib-group/contrib[@contrib-type='author']"):
        tag = c.find("name")
        if tag is not None:
            parts = [
                tag.findtext(k) for k in ("prefix", "given-names", "surname", "suffix")
            ]
            credit.append(" ".join(x for x in parts if x))
        elif c.find("collab") is not None:
            credit.append(compact(c.find("collab")))
        else:
            raise ValueError("Unknown byline")
    require(credit and all(credit), "missing credit")
    return ", ".join(credit)


def attribution(rows):
    parts = [
        """# Attribution for the published page excerpts

The source is the **U.S. National Library of Medicine (NLM)**, through the
[NIH NLM NCBI PubMed Central article datasets on AWS](https://registry.opendata.aws/ncbi-pmc/),
accessed on 20 December 2026. This fixed archive snapshot may differ from
the most current or accurate data available from NLM. Neither the original
authors, their publishers, NLM, NIH nor HHS endorse this panel.

The images are small rectangular portions of published article body text,
rendered in grayscale at 150 dpi. The page text has not been edited or
recomposed. The excerpts and their associated source text retain the
[Creative Commons Attribution 4.0 International license](https://creativecommons.org/licenses/by/4.0/).
The software is licensed separately. Retain this notice when redistributing
the crops. Each image stem maps to the document and PDF page in
`reference.jsonl`. The exact archive URLs and file hashes are in
`../sources.json`. All document identifiers below include the archive
version.

## Articles

"""
    ]
    for name in sorted({r["document"] for r in rows}):
        art = ET.parse(ROOT / (name + ".xml")).find("front/article-meta")
        data = read(ROOT / (name + ".json"))
        title = " ".join(data["title"].split())
        doi = data["doi"]
        notice = art.findtext("permissions/copyright-statement", "")
        cite = data["citation"].split(" doi:")[0].strip()
        license = license_url(art)
        require(license == "https://creativecommons.org/licenses/by/4.0/", name)
        require(notice and title and cite, name)
        parts.append(
            f"### {name}\n\n{authors(art)}. [{title}](https://doi.org/{doi}). "
            f"{cite} {notice} [CC BY 4.0]({license}).\n\n"
        )
    return "".join(parts).rstrip() + "\n"


def build(target):
    verify()
    require(not target.exists(), "Use a new directory")
    refs = select(read("tmp/views.json"), read("review.json"))
    require(refs == read("tmp/chosen.json"), "selection changed")
    refs.sort(key=lambda r: r["uid"])
    ids = {r["uid"] for r in refs}
    require(len(ids) == len(refs), "duplicate IDs")
    cross = read("tmp/crosscheck.json")
    require(
        [r["id"] for r in cross] == sorted(ids)
        and not read("tmp/crosscheck-failures.json"),
        "missing independent check",
    )
    geometry = {}
    with Path("tmp/geometry.jsonl").open() as f:
        for line in f:
            r = json.loads(line)
            if r["uid"] in ids:
                geometry[r["uid"]] = r
    notice = attribution(refs)
    images = target / "images"
    images.mkdir(parents=True, exist_ok=False)
    blind, native, reference, hashes = [], [], [], []
    cores = set()
    for item in refs:
        uid = item["uid"]
        src = geometry[uid]
        raw = image_part(src, item["crop"])
        core = trim_hash(raw)
        require(
            core == item["core"] and core not in cores,
            (uid, "duplicate or inconsistent ink"),
        )
        cores.add(core)
        x0, y0, _, _ = item["crop"]
        h, w = raw.shape
        split = item["split"]
        coords = [[0, 0, split, h], [split, 0, w, h]]
        secondary = [[a - x0, b - y0, c - x0, d - y0] for a, b, c, d in item["native"]]
        dst = images / (uid + ".png")
        Image.fromarray(raw).save(dst)
        blind.append({"id": uid, "boxes": coords})
        native.append({"id": uid, "boxes": secondary})
        reference.append(
            dict(
                id=uid,
                split_guard=split_guard(raw, split),
                **{k: v for k, v in item.items() if k != "uid"},
            )
        )
        hashes.append(
            {
                "id": uid,
                "png": digest(dst.read_bytes()),
                "pixels": digest(raw.tobytes()),
            }
        )
    for stem, rows in (
        ("blind", blind),
        ("native", native),
        ("reference", reference),
        ("images", hashes),
    ):
        (target / (stem + ".jsonl")).write_text(lines(rows))
    (target / "crosscheck.json").write_text(
        json.dumps(cross, sort_keys=True, indent=1, ensure_ascii=False) + "\n"
    )
    (target / "ATTRIBUTION.md").write_text(notice)
    print("Sealed", len(blind), "crops")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    build(cli.parse_args().output)
