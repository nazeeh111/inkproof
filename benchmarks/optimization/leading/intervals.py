"""Independent all-interval mixed integer comparison for difficult synthetic fields."""

from __future__ import annotations

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix


def price(ink, paper, h, body, d):
    """Minimize exposure over all known sites, including every ink choice.

    Each interval requires either enough whole paper columns or enough
    common body paper rows after paying for all ink to its left. Auxiliary
    bits need only be upper bounded by their constituent observations, as
    these bits have zero price and enter the disjunction with positive sign.
    """
    objective = []
    rhs = []
    rows = []
    cols = []
    values = []

    def variable(price=0):
        objective.append(price)
        return len(objective) - 1

    def constraint(line, floor):
        for col, val in line:
            rows.append(len(rhs))
            cols.append(col)
            values.append(val)
        rhs.append(floor)

    w = len(ink)
    if h * w > 240 or w > 26:
        raise ValueError("Use a small diagnostic crop")
    visible = {
        (x, y): variable(1) for x in range(w) for y in range(h) if ((ink[x] | paper[x]) >> y) & 1
    }
    dark = [[visible[x, y] for y in range(h) if ink[x] >> y & 1] for x in range(w)]
    constraint([(v, 1) for sites in dark for v in sites], d)
    walls = {}
    for x, col in enumerate(paper):
        if col == (1 << h) - 1:
            walls[x] = variable()
            for y in range(h):
                constraint([(visible[x, y], 1), (walls[x], -1)], 0)
    lost = []
    for i in range(w):
        gaps = []
        marks = {y: None for y in range(*body)}
        for j in range(i, w):
            if j in walls:
                gaps.append((walls[j], 1))
            for y, old in list(marks.items()):
                if not (paper[j] >> y) & 1:
                    del marks[y]
                elif old is None:
                    marks[y] = visible[j, y]
                else:
                    marks[y] = z = variable()
                    constraint([(old, 1), (z, -1)], 0)
                    constraint([(visible[j, y], 1), (z, -1)], 0)
            missing = [(v, 1) for v in marks.values()]
            if gaps and missing:
                select = variable()
                constraint(lost + gaps + [(select, d)], d)
                constraint(lost + missing + [(select, -d)], 0)
            else:
                constraint(lost + gaps + missing, d)
        lost.extend((v, 1) for v in dark[i])
    a = coo_matrix((values, (rows, cols)), shape=(len(rhs), len(objective))).tocsc()
    result = milp(
        objective,
        integrality=1,
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(a, rhs, np.inf),
        options={"mip_rel_gap": 0.0, "time_limit": 180},
    )
    if not result.success:
        raise ArithmeticError(result.message)
    rounded = np.rint(result.x)
    if (a @ rounded < rhs).any() or abs(result.fun - rounded @ objective) > 1e-7:
        raise ArithmeticError("Solver exposure failed an integer constraint")
    selection = [
        sum(1 << y for y in range(h) if (x, y) in visible and rounded[visible[x, y]])
        for x in range(w)
    ]
    return int(rounded @ objective), selection
