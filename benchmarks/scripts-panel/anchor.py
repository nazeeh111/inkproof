"""Generate candidate locations by aligning only normalized *text* and source markup."""

import collections
import functools
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import pypdfium2 as pdf
from pypdfium2.raw import FPDFText_GetUnicode

from fetch import ROOT, verify

PAGES = Path("tmp/text")
DISALLOWED = re.compile(r"[^a-zA-Z0-9.,+=-]")
TEX = re.compile(
    r"(?<![\\^_A-Za-z0-9])(?P<base>[a-zA-Z]|[0-9]{1,2})\s*"
    r"(?P<op>[_^])(?:\{\s*(?P<num>[+-]?[0-9]{1,3})\s*\}|(?P<one>[0-9]))(?![\^_0-9])"
)
EXP = re.compile(
    r"\\(?:num|SI)\{(?P<mantissa>[-+]?[0-9]+(?:\.[0-9]+)?)"
    r"(?P<sig>[Ee])(?P<exp>[-+]?[0-9]{1,3})\}"
)
INLINE = re.compile(r"([A-Za-z]|10)(?:</italic>)?<(su[bp])>([0-9])</\2>")
PLAIN = re.compile(r"(?<![\\_^\da-zA-Z])\d{2,}(?![_^\d])")


def mask(text, rx, flags=0):
    return re.sub(rx, lambda m: " " * len(m[0]), text, flags=flags)


def cleaned(src, journal):
    if journal:
        if "https://creativecommons.org/licenses/by/4.0/" not in src:
            raise ValueError("No CC BY 4.0 license")
        src = mask(src, r"\A.*?<body>|</body>.*\Z|<mml:math\b.*?</mml:math>|<fig\b.*?</fig>", re.S)
        src = mask(src, r"<!\[CDATA\[|\]\]>|<(?!/?(?:sub|sup|italic)>)[A-Za-z/][^>]*>")
        src = mask(src, r"&[a-z]+;")
    else:
        src = mask(src, r"(?<!\\)%[^\n]*")
        src = mask(
            src, r"\\begin\{(figure\*?|tikzpicture|axis|lstlisting|verbatim)\}.*?\\end\{\1\}", re.S
        )
    src = mask(
        src,
        r"\\(?:label|ref|begin|end|cite|includegraphics|pageref|eqref|hspace|vspace|url)\{[^{}]*\}",
    )
    return src


@functools.cache
def letter(ch):
    norm = unicodedata.normalize("NFKC", ch).replace("−", "-").replace("–", "-").replace("‐", "-")
    return DISALLOWED.sub("", norm)


def projection(text):
    mapped = re.sub(r"</?(?:sup|sub|italic)>", "", text)
    mapped = EXP.sub(lambda m: m["mantissa"] + "10" + m["exp"], mapped)
    mapped = re.sub(r"\\(sin|cos|exp|log|tan|arctan|ln|lim|arccos|arcsin)\b", r"\1", mapped)
    mapped = re.sub(r"\\[a-zA-Z]+", "", mapped)
    return "".join(map(letter, mapped))


def protected(source):
    """Omit numbers nested in script arguments, footnotes or SI exponents."""
    skip = set()
    for m in re.finditer(r"(?:[_^]|\\footnote)\s*\{", source):
        depth = 1
        for idx in range(m.end(), len(source)):
            depth += (source[idx] == "{") - (source[idx] == "}")
            if depth == 0:
                break
        skip.update(range(m.start(), idx + 1))
    for m in re.finditer(r"<(?:sub|sup)>[^<]*</(?:sub|sup)>|\^\s*[+-]?[0-9]+", source):
        skip.update(range(m.start(), m.end()))
    for m in EXP.finditer(source):
        skip.update(range(m.start("exp"), m.end("exp")))
    return skip


def tokens(src, journal):
    skip = protected(src)
    for m in TEX.finditer(src):
        if m.start() not in skip:
            yield (
                m.start(),
                m.end(),
                m["base"],
                m["one"] or m["num"],
                ("super" if m["op"] == "^" else "sub"),
                "tex",
            )
    for m in EXP.finditer(src):
        if m.start() not in skip:
            yield m.start("sig"), m.end("exp"), "10", m["exp"], "super", "siunitx"
    if journal:
        for m in INLINE.finditer(src):
            yield m.start(), m.end(), m[1], m[3], ("super" if m[2] == "sup" else "sub"), "jats"
    for m in PLAIN.finditer(src):
        if m.start() not in skip:
            for idx in range(m.start(), m.end() - 1):
                yield idx, idx + 2, src[idx], src[idx + 1], "baseline", "digits"
                if idx + 3 <= m.end() and src[idx : idx + 2] == "10":
                    yield idx, idx + 3, "10", src[idx + 2], "baseline", "digits"


def markup(file):
    raw = file.read_text(encoding="utf-8")
    rel = file.relative_to(ROOT).as_posix()
    source = cleaned(raw, file.suffix == ".jats")
    assert len(source) == len(raw)
    for start, end, base, operand, position, kind in tokens(source, file.suffix == ".jats"):
        if len(operand) > 1 and (position != "super" or base != "10"):
            continue
        left = projection(source[max(0, start - 350) : start])[-48:]
        right = projection(source[end : end + 350])[:48]
        line = raw.count("\n", 0, start) + 1
        col = start - raw.rfind("\n", 0, start)
        yield dict(
            source=rel,
            start=start,
            end=end,
            line=line,
            column=col,
            base=base,
            operand=operand,
            position=position,
            kind=kind,
            left=left,
            right=right,
        )


def collapse(ch, second):
    if 0xD800 <= ord(ch) <= 0xDBFF and second and 0xDC00 <= ord(second) <= 0xDFFF:
        return chr(0x10000 + (ord(ch) - 0xD800) * 1024 + ord(second) - 0xDC00)
    return ch


def glyph(tp, idx):
    ch = chr(FPDFText_GetUnicode(tp, idx))
    if 0xD800 <= ord(ch) <= 0xDBFF:
        return collapse(ch, chr(FPDFText_GetUnicode(tp, idx + 1)))
    return ch


def vector(text):
    # PDFium character indices count UTF-16 surrogate halves separately, while
    # JSON readers combine them. Refer to the first half of a combined glyph.
    text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")
    vec = []
    idx = 0
    for ch in text:
        for y in letter(ch):
            vec.append((y, idx))
        idx += 1 + int(ord(ch) > 0xFFFF)
    return vec


def raw_page(page):
    tp = page.get_textpage()
    try:
        return "".join(chr(FPDFText_GetUnicode(tp, i)) for i in range(tp.count_chars()))
    finally:
        tp.close()


def raw_text(doc):
    key = PAGES / (doc.stem + ".json")
    if key.exists():
        return json.loads(key.read_text())
    PAGES.mkdir(exist_ok=True, parents=True)
    pdfdoc = pdf.PdfDocument(doc)
    lines = []
    for i in range(len(pdfdoc)):
        page = pdfdoc[i]
        assert page.get_rotation() == 0 and page.get_bbox()[:2] == (0, 0)
        lines.append(raw_page(page))
        page.close()
    pdfdoc.close()
    key.write_text(json.dumps(lines, ensure_ascii=True))
    return lines


def assign(doc, files):
    choices = [row for f in files for row in markup(f)]
    target_strings = {r["base"] + r["operand"] for r in choices}
    if not target_strings:
        return
    bystr = collections.defaultdict(list)
    totvec = []
    for pn, text in enumerate(raw_text(doc), 1):
        vec = vector(text)
        s = "".join(y for y, x in vec)
        totvec.append(vec)
        for hit in re.finditer(r"(?=([a-zA-Z0-9](?:[+-]?\d|\d[+-]?\d)))", s):
            pos = hit.start()
            for n in [2, 3, 4, 5, 6]:
                t = s[pos : pos + n]
                if len(t) == n and t in target_strings:
                    bystr[t].append((pn, pos, s[max(0, pos - 48) : pos], s[pos + n : pos + n + 48]))

    def length(x, y):
        for n, (a, b) in enumerate(zip(x, y, strict=False)):
            if a != b:
                return n
        return min(len(x), len(y))

    for r in choices:
        target = r["base"] + r["operand"]
        left, right = r.pop("left"), r.pop("right")
        pool = []
        for pn, pos, before, after in bystr[target]:
            ll = length(left[::-1], before[::-1])
            rr = length(right, after)
            if ll + rr < 10:
                continue
            pool.append((ll + rr, ll, rr, pn, pos))
        if not pool:
            continue
        _, ll, rr, pn, pos = max(pool)
        if sum(x >= ll and y >= rr for _, x, y, _, _ in pool) != 1:
            continue
        if r["kind"] == "siunitx":
            raw = (ROOT / r["source"]).read_text()
            mantissa = re.search(r"\\(?:num|SI)\{([-+]?\d+(?:\.\d+)?)$", raw[: r["start"]])[1]
            if ll < len(mantissa):
                continue
            r["mantissa"] = mantissa
        pdfpath = doc.relative_to(ROOT).as_posix()
        chars = [x for y, x in totvec[pn - 1][pos : pos + len(target)]]
        key = f"{r['source']}#{r['start']}-{r['end']}/{pdfpath}/{pn}/{chars[0]}"
        yield r | dict(
            document=doc.stem,
            family=pdfpath.split("/")[0],
            pdf=pdfpath,
            page=pn,
            indices=chars,
            anchor_left=left[len(left) - ll :],
            anchor_right=right[:rr],
            uid=hashlib.sha256(key.encode()).hexdigest()[:24],
        )


def iterate():
    paths = [(ROOT / r["path"]) for r in verify() if r["status"] == "ok"]
    for doc in sorted(p for p in paths if p.suffix == ".pdf"):
        family = doc.relative_to(ROOT).parts[0]
        if family == "journal":
            files = [doc.with_suffix(".jats")]
        elif family == "physics":
            files = [
                p
                for p in paths
                if p.suffix == ".tex"
                and p.parent == doc.parent
                and p.stem not in ("BuildingModelsToDescribeOurWorld", "TextbookPreamble")
            ]
        else:
            files = [p for p in paths if p.suffix == ".tex" and "chapters" in p.parts]
        rows = list(assign(doc, files))
        print(doc.stem, len(rows), flush=True)
        yield from rows


if __name__ == "__main__":
    result = list(iterate())
    assert len({r["uid"] for r in result}) == len(result)
    Path("tmp/anchors.json").write_text(json.dumps(result, indent=1))
