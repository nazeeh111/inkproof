"""One-way screen of blind visual observations against immutable upstream labels."""
from __future__ import annotations

import re

READ = re.compile(r"(\?|[0-9]+(?:[.,·][0-9]+)?)(?:/([refcupd]+))?")
FLAGS = {
    "r": "distinct ruling at the boundary",
    "e": "distinct external ink or neighbor fragment at the boundary",
    "f": "foreign glyph or potentially confusing intruding ink",
    "c": "possibly clipped target",
    "u": "illegible or uncertain field",
    "p": "uncertain internal mark or position",
    "d": "uncertain digit or digit count",
}


def check(row, response):
    m = READ.fullmatch(response)
    if not m:
        raise ValueError(f"Invalid observation token on sheet {row['sheet']} slot {row['slot']}")
    literal, flags = m[1], m[2] or ""
    if len(flags) != len(set(flags)):
        raise ValueError("Repeated flag")
    equivalent = lambda s: s.replace(",", ".").replace("·", ".")
    matches = equivalent(literal) == equivalent(row["label"])
    concerns = bool(set(flags) - set("re")) or literal == "?"
    reason = ("flagged_disagreement" if concerns and not matches else
              "flagged" if concerns else
              "disagreement" if not matches else "retain")
    return dict(observation=literal, flags=flags, equivalent=matches,
                literal_match=literal == row["label"], screen=reason)
