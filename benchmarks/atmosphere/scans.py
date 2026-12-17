"""Decode only the archived page image. Never use a PDF text layer."""

from hashlib import sha256
from pathlib import Path

from PIL import Image

PAGES = tuple(range(97, 102))
SOURCE_SHA = "38dcab0b78182c13a60a115f87d6ba42ef4f5639327b1babf6bdab140e144026"


def page_id(number):
    return f"ussa-{number:03d}"


def stored_box(box):
    """Map an upright half-open rectangle back to the stored landscape image."""
    left, top, right, bottom = box
    return [top, 2544 - right, bottom, 2544 - left]


def decode(path):
    import pypdfium2 as pdf

    if sha256(Path(path).read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError("Unexpected source PDF")
    with pdf.PdfDocument(path) as doc:
        if len(doc) != 241:
            raise ValueError("Unexpected page count")
        for number in PAGES:
            page = doc[number - 1]
            (obj,) = page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE])
            if (
                page.get_rotation() != 90
                or page.get_size() != (610, 791)
                or obj.get_px_size() != (3296, 2544)
                or obj.get_bounds() != (0, 0, 791, 610)
                or tuple(obj.get_matrix().get()) != (791, 0, 0, 610, 0, 0)
            ):
                raise ValueError(f"Unexpected page geometry {number}")
            bitmap = obj.get_bitmap(render=False)
            stored = bitmap.to_pil().convert("L")
            if stored.size != (3296, 2544):
                raise ValueError(f"Unexpected image dimensions {number}")
            bitmap.close()
            page.close()
            yield number, stored, stored.transpose(Image.Transpose.ROTATE_270)
