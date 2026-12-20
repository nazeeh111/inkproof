"""Minimize source samples for a fixed first-run question.

The nested receipt keeps the original leading/1 checker convention.
Only the separate optimization result uses the stronger lower bound.
"""

from __future__ import annotations

from hashlib import sha256

import numpy as np

from ._barriers import MAX_NODES, First, cost
from .leading import _best, first_run

__all__ = ["optimize_first"]


def _columns(a):
    return [
        int.from_bytes(col.tobytes(), "little")
        for col in np.packbits(a.T, axis=1, bitorder="little")
    ]


def _mask(chosen, h):
    width = (h + 7) // 8
    packed = b"".join(v.to_bytes(width, "little") for v in chosen)
    cols = np.frombuffer(packed, dtype=np.uint8).reshape(len(chosen), width)
    return np.unpackbits(cols, axis=1, count=h, bitorder="little").T.astype(bool)


def optimize_first(
    gray: np.ndarray,
    *,
    body: tuple[int, int] | list[int],
    levels: tuple[int, int] | list[int] = (80, 176),
    budget: int = 1,
    nodes: int = 0,
) -> dict:
    """Compact a short-first-run proof without changing the decision.

    gray, body, levels and budget are as in inkproof.leading.first_run.
    The default computes an arithmetic bound and a feasible disclosure.
    This finds the minimum for budget=0. Set nodes (1–1024) to request
    bounded branch search with min-cost flow if a gap remains. Independent
    work and graph-size limits apply even when nodes is large.

    Give result["receipt"] to tools/check_leading.py. That checker verifies
    sufficiency and the original lower bound. The outer lower_bound, gap
    and minimum_proved refer to the stronger optimization. An open gap
    means the provided observation count is only an upper bound.
    """
    if type(nodes) is not int or not 0 <= nodes <= MAX_NODES:
        raise ValueError(f"Use an integer node limit in 0–{MAX_NODES}")
    receipt = first_run(gray, body=body, levels=levels, budget=budget)
    initial = receipt.get("observations")
    original_bound = receipt.get("lower_bound")
    out = dict(
        schema="inkproof.compact/1",
        receipt=receipt,
        initial_observations=initial,
        observations=initial,
        lower_bound=original_bound,
        arithmetic_bound=original_bound,
        minimum_proved=receipt.get("minimum_proved", False),
        gap=None if initial is None else 0,
        nodes=0,
        node_limit=nodes,
        termination="insufficient" if initial is None else "optimal",
    )
    if initial is None or out["minimum_proved"]:
        return out

    gray = np.asarray(gray).copy()
    if sha256(gray.tobytes()).hexdigest() != receipt["sha256"]:
        raise ValueError("Source changed during optimization")
    body = receipt["body"]
    dark = gray <= receipt["levels"][0]
    paper = gray >= receipt["levels"][1]
    h = len(gray)
    problem = First(_columns(dark), _columns(paper), h, body, budget + 1)
    if not problem.possible:
        raise ArithmeticError("Wall constraints reject a verified disclosure")
    lower, witness = problem.arithmetic()
    out["arithmetic_bound"] = lower
    if nodes and lower < min(initial, cost(witness)):
        search = problem.solve(nodes)
        out["nodes"] = search["nodes"]
        out["termination"] = "work_limit" if search["interrupted"] else "node_limit"
        lower = max(lower, search["lower"])
        if search["observations"] < cost(witness):
            witness = search["chosen"]
    elif not nodes:
        out["termination"] = "node_limit"

    size = min(initial, cost(witness))
    if not original_bound <= out["arithmetic_bound"] <= lower <= size:
        raise ArithmeticError("Invalid disclosure bounds")
    if size < initial:
        mask = _mask(witness, h)
        if (
            int(mask.sum()) != size
            or np.any(mask & ~(dark | paper))
            or _best(dark & mask, paper & mask, body)[0] <= budget
        ):
            raise ArithmeticError("Optimized disclosure failed verification")
        samples = [[int(x), int(y), int(gray[y, x])] for x, y in np.argwhere(mask.T)]
        receipt.update(observations=size, samples=samples, minimum_proved=size == original_bound)
    out.update(observations=size, lower_bound=lower, gap=size - lower, minimum_proved=size == lower)
    if size == lower:
        out["termination"] = "optimal"
    return out
