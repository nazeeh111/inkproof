"""Find explicit JATS and MathML roles, then uniquely align article text to PDF text."""

import collections
import functools
import json
import re
import unicodedata
from itertools import pairwise
from pathlib import Path
from xml.etree import ElementTree as ET

import pypdfium2 as pdf
from pypdfium2.raw import FPDFText_GetUnicode

from fetch import ROOT, digest, require, verify

MATH = "{http://www.w3.org/1998/Math/MathML}"
BASE = re.compile(r"(?:[A-Za-zα-ωΑ-Ω]{1,3}|\d{1,2})\Z")
ARG = re.compile(
    r"(?:[+-]?\d{1,3}(?:[./]\d{1,2})?|\d{1,2}[+-]|[+-]|[A-Za-zα-ωΑ-Ω]{1,3}|[a-zA-Z]\d)\Z"
)
WORD = re.compile(r"(?<![a-zA-Z0-9])[a-zA-Z0-9]{2,6}(?![A-Za-z0-9])")
BASIC = {"italic", "bold", "roman"}
OK = re.compile(r"[a-zA-Z0-9α-ωΑ-Ω.,/+=-]")
NON_TEXT = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉]")
HYPHENS = str.maketrans({"−": "-", "–": "-", "‐": "-", "‑": "-", "⁄": "/", "∕": "/"})
K = 48


@functools.lru_cache(3000)
def normchar(s):
    return unicodedata.normalize("NFKC", s).translate(HYPHENS)


def reduced(s):
    return "".join("".join(map(normchar, s)).split())


def project(text):
    return "".join(ch for s in text for ch in normchar(s) if OK.fullmatch(ch))


def body_paragraphs(root):
    body = root.find("body")
    index = {p: i for i, p in enumerate(body.iter("p"), 1)}

    def visit(el):
        for child in el:
            if child.tag == "sec":
                yield from visit(child)
            elif child.tag == "p":
                yield (index[child], child)

    yield from visit(body)


def tag(el):
    return el.tag.removeprefix(MATH)


def project_paragraph(p):
    """Map flattened source characters back to exact XML elements and offsets."""
    chunks = []
    styles = []
    nodes = []
    offset = 0

    def append(text, path):
        nonlocal offset
        if not text:
            return
        in_text = all(t in BASIC for t in path)
        chunks.append(text)
        styles.extend(
            [("italic" if "italic" in path else "plain") if in_text else "excluded"]
            * len(text)
        )
        offset += len(text)

    def walk(node, path, indices):
        start = offset
        append(node.text, path)
        for i, c in enumerate(node):
            walk(c, path + (tag(c),), indices + (i,))
            append(c.tail, path)
        if tag(node) in ("sup", "sub", "msup", "msub"):
            nodes.append((node, path, indices, start, offset))

    walk(p, (), ())
    raw = "".join(chunks)
    require(raw == "".join(p.itertext()), "flattened JATS projection differs")
    return raw, styles, nodes


def candidate(raw, a, b, c, expr, markup, location, italic):
    base, operand = reduced(raw[a:b]), reduced(raw[b:c])
    if (
        not BASE.fullmatch(base)
        or not ARG.fullmatch(operand)
        or NON_TEXT.search(raw[a:c])
    ):
        return None
    if len(base + operand) > 8:
        return None
    return {
        "start": a,
        "split_at": b,
        "end": c,
        "base": base,
        "operand": operand,
        "position": expr,
        "kind": markup,
        "node": location,
        "italic": italic,
        "left": project(raw[max(0, a - 150) : a])[-K:],
        "right": project(raw[c : c + 150])[:K],
    }


def paragraph_tokens(p):
    raw, styles, nodes = project_paragraph(p)
    # Exclude both members of adjacent scripts, even with separating thin spaces.
    stacked = set()
    for (a, _, _, _, stop), (b, _, _, start, _) in pairwise(nodes):
        if start >= stop and not raw[stop:start].strip():
            stacked.update((a, b))
    for node, path, indices, start, end in nodes:
        if node in stacked or start == end or NON_TEXT.search(raw[start:end]):
            continue
        name = tag(node)
        role = "super" if name.endswith("sup") else "sub"
        if name in ("msub", "msup"):
            if (
                not node.tag.startswith(MATH)
                or "inline-formula" not in path
                or len(node) != 2
            ):
                continue
            if not set(path[:-1]) <= BASIC | {
                "inline-formula",
                "alternatives",
                "math",
                "mrow",
                "mstyle",
            }:
                continue
            if not all(
                tag(z) in {"mi", "mn", "mo", "mtext", "mrow", "mstyle", "mspace"}
                for c in node
                for z in c.iter()
            ):
                continue
            m = (
                len(node.text or "")
                + len("".join(node[0].itertext()))
                + len(node[0].tail or "")
            )
            if (node.text or "").strip() or any((z.tail or "").strip() for z in node):
                continue
            is_italic = any(
                tag(z) == "mi" and z.get("mathvariant") == "italic"
                for z in node[0].iter()
            )
            item = candidate(
                raw, start, start + m, end, role, "mathml", indices, is_italic
            )
        else:
            if not set(path[:-1]) <= BASIC or any(
                tag(z) not in BASIC | {name} for z in node.iter()
            ):
                continue
            if any(z != node and tag(z) == name for z in node.iter()):
                continue
            # The terminal letter or short chemical/unit group is the base.
            b = start
            while b and raw[b - 1].isspace():
                b -= 1
            m = re.search(r"([a-zA-Zα-ωΑ-Ω]+|[0-9]+)$", raw[max(0, b - 20) : b])
            if not m:
                continue
            head = m[0]
            if len(head) > 3:
                tail = re.search(r"[A-Z][a-z]?$", head)
                if not tail:
                    continue
                head = tail[0]
            a = b - len(head)
            if "excluded" in styles[a:b]:
                continue
            item = candidate(
                raw, a, b, end, role, "jats", indices, "italic" in styles[a:b]
            )
        if item:
            yield item
    # Controls use contiguous ordinary source text, including technical tokens.
    for word in WORD.finditer(raw):
        token = word[0]
        a, d = word.span()
        if "excluded" in styles[a:d]:
            continue
        if a and raw[a - 1].isalnum() or d < len(raw) and raw[d].isalnum():
            continue
        if any(a == end or d == start for _, _, _, start, end in nodes):
            continue
        splits = set()
        if token.isdigit():
            for i in range(a, d - 1):
                splits.add((i, i + 1, i + 2))
            for i in range(a, d - 2):
                splits.add((i, i + 1, i + 3))
                splits.add((i, i + 2, i + 3))
            if d - a == 4:
                splits.add((a, a + 2, d))
            kind = "digits"
        elif token.isalpha():
            if len(token) > 3 or (len(token) == 3 and token.islower()):
                continue
            splits.add((a, a + 1, d))
            if len(token) == 3:
                splits.add((a, a + 2, d))
            kind = "letters"
        else:
            for match in re.finditer(r"([A-Za-z]{1,3})(\d{1,3})", token):
                splits.add((a + match.start(), a + match.start(2), a + match.end()))
                if len(match[1]) > 1:
                    splits.add(
                        (a + match.start(2) - 1, a + match.start(2), a + match.end())
                    )
            kind = "alphanumeric"
        for start, cut, end in sorted(splits):
            item = candidate(
                raw,
                start,
                cut,
                end,
                "baseline",
                kind,
                (),
                "italic" in styles[start:cut],
            )
            if item:
                yield item


def source_tokens(name):
    tree = ET.parse(ROOT / (name + ".xml"))
    for pn, p in body_paragraphs(tree):
        for row in paragraph_tokens(p):
            key = f"{name}@{pn}.{row['start']}.{row['split_at']}.{row['end']}"
            row.update(
                document=name,
                paragraph=pn,
                uid=digest(key.encode())[:24],
                pdf=name + ".pdf",
                source=name + ".xml",
            )
            yield row


def raw_page(page):
    tp = page.get_textpage()
    try:
        return "".join(chr(FPDFText_GetUnicode(tp, i)) for i in range(tp.count_chars()))
    finally:
        tp.close()


def pdf_vector(raw):
    return [
        (ch, i) for i, s in enumerate(raw) for ch in normchar(s) if OK.fullmatch(ch)
    ]


def unique(text, span):
    at = text.find(span)
    return at != -1 and text.find(span, at + 1) == -1


def common(a, b):
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return i
    return min(len(a), len(b))


def chosen_tokens(rows):
    # Deterministic thinning of abundant controls. Keep all explicit script forms.
    by_term = collections.defaultdict(int)
    by_kind = collections.defaultdict(int)
    for r in sorted(rows, key=lambda k: k["uid"]):
        if r["position"] == "baseline":
            term = (r["base"], r["operand"])
            kind = r["kind"]
            if (
                by_term[term] >= 3
                or by_kind[kind]
                >= {"digits": 240, "letters": 150, "alphanumeric": 150}[kind]
            ):
                continue
            by_term[term] += 1
            by_kind[kind] += 1
        yield r


def assign(entry, preselected=None):
    """Maximal unique shared context, verified against both entire article strings."""
    name = entry["document"]
    xml = ET.parse(ROOT / (name + ".xml"))
    whole = project("".join(xml.getroot().itertext()))
    subset = source_tokens(name)
    if preselected is not None:
        candidates = [r for r in subset if r["uid"] in preselected]
    else:
        candidates = list(chosen_tokens(subset))
    doc = pdf.PdfDocument(ROOT / (name + ".pdf"))
    pages = []
    try:
        for i in range(len(doc)):
            page = doc[i]
            require(
                page.get_rotation() == 0 and page.get_bbox()[:2] == (0.0, 0.0), name
            )
            raw = raw_page(page)
            page.close()
            vec = pdf_vector(raw)
            pages.append((raw, vec, "".join(c for c, _ in vec)))
    finally:
        doc.close()
    book = "|".join(s for _, _, s in pages)
    require(project(entry["doi"]).lower() in book.lower(), (name, "PDF DOI missing"))
    # Index 12-character anchors. Every admissible pair has at least two target
    # characters and ten context characters, all on one page.
    hits = collections.defaultdict(list)
    for pn, (_, _, s) in enumerate(pages, 1):
        for i in range(len(s) - 11):
            hits[s[i : i + 12]].append((pn, i))
    for row in candidates:
        base, operand = row["base"], row["operand"]
        target = base + operand
        left, right = row.pop("left"), row.pop("right")
        context = left + target + right
        pool = set()
        for ln in range(min(len(left), 10) + 1):
            stem = context[len(left) - ln : len(left) - ln + 12]
            if len(stem) == 12:
                pool.update((pn, where + ln) for pn, where in hits.get(stem, ()))
        best = []
        for pn, start in sorted(pool):
            raw, vec, s = pages[pn - 1]
            end = start + len(target)
            if s[start:end] != target:
                continue
            l = common(left[::-1], s[max(0, start - K) : start][::-1])
            r = common(right, s[end : end + K])
            if l + r < 10:
                continue
            snippet = s[start - l : end + r]
            if not unique(book, snippet) or not unique(whole, snippet):
                continue
            ids = [idx for _, idx in vec[start:end]]
            if len(set(ids)) != len(target):
                continue
            true = raw[ids[0] : ids[-1] + 1]
            if reduced(true) != target or "\n" in true or "\r" in true:
                continue
            best.append((pn, ids, l, r, snippet))
        if len(best) != 1:
            continue
        pn, ids, l, r, snippet = best[0]
        row.update(
            page=pn,
            indices=ids,
            family=entry["prefix"],
            anchor={"left": l, "right": r, "sha256": digest(snippet.encode())},
        )
        yield row


def main():
    out = []
    for entry in verify():
        rows = list(assign(entry))
        print(
            entry["document"],
            dict(collections.Counter(x["position"] for x in rows)),
            flush=True,
        )
        out.extend(rows)
    require(len({r["uid"] for r in out}) == len(out), "repeated source offset")
    Path("tmp").mkdir(exist_ok=True)
    Path("tmp/anchors.json").write_text(json.dumps(out))


if __name__ == "__main__":
    main()
