"""Recheck independent XML positions and PDF character locations with other parsers."""

import ctypes
import json
from collections import defaultdict
from pathlib import Path

import pypdfium2 as pdf
from lxml import etree
from pdfminer.pdfdevice import PDFTextDevice
from pdfminer.pdffont import PDFUnicodeNotDefined
from pdfminer.pdfinterp import PDFPageInterpreter, PDFResourceManager
from pdfminer.pdfpage import PDFPage

from anchor import reduced
from fetch import ROOT, digest, require


def xml_checks(path, rows):
    parser = etree.XMLParser(
        no_network=True,
        load_dtd=False,
        resolve_entities=False,
        remove_comments=True,
        remove_pis=True,
    )
    tree = etree.parse(str(path), parser=parser)
    paras = tree.xpath("/article/body//p")
    out = {}
    for r in rows:
        uid = r["uid"]
        p = paras[r["paragraph"] - 1]
        require(
            all(k.tag in ("article", "body", "sec") for k in p.iterancestors()),
            ("excluded block", uid),
        )
        chars = []
        parents = []
        for chunk in p.xpath(".//text()"):
            parent = chunk.getparent()
            if chunk.is_tail:
                parent = parent.getparent()
            chars.extend(str(chunk))
            parents.extend([parent] * len(chunk))
        a, b, c = r["start"], r["split_at"], r["end"]
        require(0 <= a < b < c <= len(chars), uid)
        base = "".join(chars[a:b])
        op = "".join(chars[b:c])
        require(
            (reduced(base), reduced(op)) == (r["base"], r["operand"]),
            (uid, "different XML string"),
        )
        plain = {"article", "body", "sec", "p", "italic", "bold", "roman"}
        if not r["node"]:
            require(
                r["kind"] in ("digits", "letters", "alphanumeric")
                and all(
                    parent.tag in plain
                    and all(k.tag in plain for k in parent.iterancestors())
                    for parent in parents[a:c]
                ),
                (uid, "non-plain control"),
            )
            position = "baseline"
            origin = p
        else:
            origin = p
            for i in r["node"]:
                origin = origin[i]
            name = etree.QName(origin).localname
            position = {"sub": "sub", "sup": "super", "msub": "sub", "msup": "super"}[
                name
            ]
            if name.startswith("m"):
                require(
                    r["kind"] == "mathml"
                    and len(origin) == 2
                    and reduced("".join(origin[0].itertext())) == r["base"]
                    and reduced("".join(origin[1].itertext())) == r["operand"],
                    (uid, "MathML"),
                )
                start = a
            else:
                require(
                    r["kind"] == "jats"
                    and reduced("".join(origin.itertext())) == r["operand"],
                    (uid, "JATS"),
                )
                require(
                    all(
                        parent.tag in plain
                        and all(k.tag in plain for k in parent.iterancestors())
                        for parent in parents[a:b]
                    ),
                    (uid, "base not plain"),
                )
                start = b
                while start < c and chars[start].isspace():
                    start += 1
            for char, parent in zip(chars[start:c], parents[start:c]):
                if not char.isspace():
                    require(
                        parent is origin or origin in parent.iterancestors(),
                        (uid, "node address"),
                    )
        require(position == r["position"], (uid, "source position"))
        out[uid] = {
            "xpath": tree.getpath(origin),
            "tag": etree.QName(origin).localname,
            "raw_base": base,
            "raw_operand": op,
            "paragraph_text": digest("".join(chars).encode()),
        }
    return out


class TextOrigins(PDFTextDevice):
    """Use each glyph's actual text origin with rise, independent of font descent."""

    def begin_page(self, page, ctm):
        self.letters = []

    def render_char(
        self, matrix, font, fontsize, scaling, rise, cid, ncs, graphicstate
    ):
        try:
            ch = font.to_unichr(cid)
        except PDFUnicodeNotDefined:
            ch = None
        if ch is not None:
            _, _, c, d, x, y = matrix
            self.letters.append((ch, x + c * rise, y + d * rise))
        return font.char_width(cid) * fontsize * scaling


def text_origin(tp, idx):
    x, y = ctypes.c_double(), ctypes.c_double()
    require(
        pdf.raw.FPDFText_GetCharOrigin(tp, idx, ctypes.byref(x), ctypes.byref(y)),
        "no text origin",
    )
    return x.value, y.value


def check_pdf(path, rows):
    per_page = defaultdict(list)
    for row in rows:
        per_page[row["page"]].append(row)
    ok = {}
    failures = {}
    manager = PDFResourceManager()
    device = TextOrigins(manager)
    interpreter = PDFPageInterpreter(manager, device)
    source = pdf.PdfDocument(path)
    with path.open("rb") as stream:
        chosen = PDFPage.get_pages(stream, pagenos={n - 1 for n in per_page})
        for pn, page in zip(sorted(per_page), chosen, strict=True):
            interpreter.process_page(page)
            sheet = source[pn - 1]
            tp = sheet.get_textpage()
            for row in per_page[pn]:
                uid = row["uid"]
                matches = []
                for letter, idx in zip(
                    row["base"] + row["operand"], row["indices"], strict=True
                ):
                    x, y = text_origin(tp, idx)
                    near = [
                        (ch, u, v)
                        for ch, u, v in device.letters
                        if abs(u - x) <= 0.10 and abs(v - y) <= 0.10
                    ]
                    accepted = [
                        (ch, u, v) for ch, u, v in near if reduced(ch) == letter
                    ]
                    if len(accepted) != 1:
                        failures[uid] = {
                            "expected": letter,
                            "pdfium": [x, y],
                            "nearby": near,
                            "closest": sorted(
                                device.letters,
                                key=lambda t, x=x, y=y: (
                                    (x - t[1]) ** 2 + (y - t[2]) ** 2
                                ),
                            )[:2],
                        }
                        break
                    ch, u, v = accepted[0]
                    matches.append(
                        {
                            "text": ch,
                            "origin": [round(u, 5), round(v, 5)],
                            "pdfium": [round(x, 5), round(y, 5)],
                        }
                    )
                if uid not in failures:
                    ok[uid] = matches
            tp.close()
            sheet.close()
    source.close()
    device.close()
    return ok, failures


def inspect(rows, reuse=None):
    grouped = defaultdict(list)
    records = {}
    for row in rows:
        item = reuse and reuse.get(row["uid"])
        if item:
            records[row["uid"]] = item
        else:
            grouped[row["document"]].append(row)
    errors = {}
    for name, parts in sorted(grouped.items()):
        print("Independent check", name, len(parts), flush=True)
        scripts = xml_checks(ROOT / (name + ".xml"), parts)
        pdf, bad = check_pdf(ROOT / (name + ".pdf"), parts)
        errors.update(bad)
        for uid, matches in pdf.items():
            records[uid] = {"id": uid, "xml": scripts[uid], "pdfminer": matches}
    require(
        set(records) | set(errors) == {r["uid"] for r in rows},
        "new parser missed a location",
    )
    return [records[k] for k in sorted(records)], errors


def main():
    import argparse

    cli = argparse.ArgumentParser()
    cli.add_argument(
        "--resume",
        action="store_true",
        help="Reuse earlier successful scratch records by stable ID",
    )
    cli.add_argument(
        "--all-xml",
        action="store_true",
        help="Check XML labels for every contextual match",
    )
    args = cli.parse_args()
    if args.all_xml:
        groups = defaultdict(list)
        for row in json.loads(Path("tmp/anchors.json").read_bytes()):
            groups[row["source"]].append(row)
        total = 0
        for name, items in sorted(groups.items()):
            evidence = xml_checks(ROOT / name, items)
            require(len(evidence) == len(items), ("missing anchor", name))
            total += len(evidence)
        print("Confirmed all XML candidates", total)
        return
    rows = json.loads(Path("tmp/chosen.json").read_bytes())
    dest = Path("tmp/crosscheck.json")
    reuse = (
        {r["id"]: r for r in json.loads(dest.read_bytes())}
        if args.resume and dest.exists()
        else None
    )
    records, bad = inspect(rows, reuse)
    dest.write_text(json.dumps(records))
    Path("tmp/crosscheck-failures.json").write_text(json.dumps(bad, indent=2))
    print("Confirmed", len(records), "need review", len(bad))
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
