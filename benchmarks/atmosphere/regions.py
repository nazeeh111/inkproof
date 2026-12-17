"""Reconstruct four adjacent fields per row in original upright pixels."""

from itertools import groupby

from PIL import ImageOps

# One-based PDF page, x centers of the four columns, first and last y anchors.
ANCHORS = {
    97: ((478, 651, 795, 948), 463, 1023),
    98: ((493, 661, 817, 967), 474, 1042),
    99: ((479, 645, 798, 948), 455, 1015),
    100: ((471, 643, 787, 943), 493, 1060),
    101: ((482, 645, 798, 953), 458, 1018),
}


def boxes(page, center, first, last):
    x, y = center - 65, first - 20
    area = ImageOps.invert(page.crop((x, y, center + 65, last + 20)))
    spans = []
    for present, group in groupby(
        enumerate(area.getprojection()[1]), key=lambda v: v[1]
    ):
        if not present:
            continue
        ys = [row for row, _ in group]
        if spans and ys[0] - spans[-1][1] <= 1:
            spans[-1][1] = ys[-1] + 1
        else:
            spans.append([ys[0], ys[-1] + 1])
    if len(spans) != 20:
        raise ValueError("Column does not have twenty rows")
    for index, (top, bottom) in enumerate(spans):
        left, _, right, _ = area.crop((0, top, area.width, bottom)).getbbox()
        if left < 4 or right + 4 > area.width:
            raise ValueError("Field too close to column edge")
        if index:
            upper = max(top - 2, (spans[index - 1][1] + top) // 2)
        else:
            upper = top - 2
        if index + 1 < len(spans):
            lower = min(bottom + 2, (bottom + spans[index + 1][0]) // 2)
        else:
            lower = bottom + 2
        yield [x + left - 4, y + upper, x + right + 4, y + lower]


def locate(images):
    for number, (centers, first, last) in ANCHORS.items():
        name = f"ussa-{number:03d}"
        page = images[name]
        groups = [list(boxes(page, cx, first, last)) for cx in centers]
        for row in range(20):
            for col, fields in enumerate(groups, 1):
                yield {"page": name, "row": row + 1, "column": col, "box": fields[row]}
