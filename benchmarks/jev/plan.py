"""Turn small decimal workflow inputs into bounded, disjoint half-open slices."""

from __future__ import annotations

import json
import os
import re

SIZES = {"primary": 1402, "pilot": 276}
MAX_FIELDS = 240


def integer(value, low, high):
    if not re.fullmatch(r"[0-9]{1,4}", value):
        raise ValueError("Use plain, unsigned decimal integers")
    n = int(value)
    if n < low or n > high:
        raise ValueError(f"Expected {low} to {high}")
    return n


def plan(panel, start, count, jobs):
    size = SIZES[panel]
    first = integer(start, 0, size - 1)
    step = integer(count, 1, MAX_FIELDS)
    total = integer(jobs, 1, 8)
    return [
        {"start": i, "count": min(step, size - i)}
        for i in range(first, min(size, first + step * total), step)
    ]


if __name__ == "__main__":
    matrix = plan(*(os.environ[key] for key in ("PANEL", "START", "COUNT", "JOBS")))
    print(json.dumps(matrix, separators=(",", ":")))
