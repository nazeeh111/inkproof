"""Sequential spot checks of a fixed set of original word claims.

The 5% bound is on ever stopping with more than B *unseen* errors. It
requires honest labels, no rerolls and genuinely uniform random removals.
Hashes and replay check consistency. They do not attest to those conditions.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable
from copy import deepcopy
from itertools import accumulate, chain, repeat
from math import comb

from .report import _journal, canonical

VERSION = "inkproof.spotcheck/1"
LABELS = ("match", "error", "unclear")
RISK = 20


def _require(condition, message):
    if not condition:
        raise ValueError(message)


class Checkpoints:
    """Lazy, exact, nondecreasing sample deadlines for one fixed (N,B).

    The capped tail falls back to the deterministic N-B rule. It can
    remove opportunities to stop early but cannot add a false pass.
    """

    def __init__(self, size: int, tolerance: int):
        _require(
            type(size) is int and type(tolerance) is int and 0 <= tolerance < size <= 200_000,
            "Use a whole-number tolerance from zero to one less than the queue size",
        )
        self.size, self.tolerance = size, tolerance
        self.last = size - tolerance
        self.times: list[int] = []
        self.counts: list[int] = []
        self.ways = [1]
        # Bound work in large queues while retaining all 500 adverse
        # stages of the largest 10,000-field workload experiment.
        self.limit = min(1024, 6_000_000 // size)

    def __getitem__(self, adverse: int) -> int:
        _require(type(adverse) is int and 0 <= adverse <= self.size, "Invalid adverse count")
        if adverse > self.limit or adverse >= self.last:
            return self.last
        while len(self.times) <= adverse:
            j = len(self.times)
            floor = self.times[-1] if j else 0
            if floor == self.last:
                return self.last
            if j:
                # Append the j-th hit, which must arrive by the old deadline.
                prev = self.ways
                self.ways = list(
                    accumulate(
                        chain(prev[:floor], repeat(prev[-1], max(0, floor - len(prev)))), initial=0
                    )
                )
            h = self.tolerance + 1
            total = h + j
            for i, t in enumerate(self.times):
                # Rebase earlier disjoint first-stop counts at K=h+j.
                k = total - i
                self.counts[i] = self.counts[i] * max(0, self.size - t - k + 1) // k
            allowance = comb(self.size, total) // RISK - sum(self.counts)
            if allowance < 0:
                raise ArithmeticError("Negative risk budget")
            left, right = floor - 1, self.last
            while right - left > 1:
                mid = (left + right) // 2
                if self.ways[-1] * comb(self.size - mid, h) <= allowance:
                    right = mid
                else:
                    left = mid
            self.times.append(right)
            self.counts.append(self.ways[-1] * comb(self.size - right, h))
        return self.times[adverse]


def _header(report, tolerance, scope, count):
    _require(scope in ("all", "unreviewed"), "Unknown review scope")
    _require(
        type(count) is int and 0 <= count <= len(report.get("reviews", [])),
        "Initial review history changed",
    )
    prefix = {"pages": report["pages"], "reviews": report.get("reviews", [])[:count]}
    seen = _journal(prefix)[0] if scope == "unreviewed" else {}
    roster = []
    ids = set()
    for p in report["pages"]:
        for word in p["words"]:
            key = p["page"], word["id"]
            _require(
                type(key[0]) is int and isinstance(key[1], str) and key not in ids,
                "Invalid or repeated field ID",
            )
            ids.add(key)
            if word["mode"] != "region" and key not in seen:
                roster.append(key)
    _require(roster, "No eligible word claims in this queue")
    # Retain explicit exclusions even if a later edit is undone.
    header = dict(
        schema=VERSION,
        source=report["source"]["sha256"],
        pages=[[p["page"], p["sha256"], p["claims_sha256"]] for p in report["pages"]],
        scope=scope,
        review_count=count,
        excluded=[list(k) for k in seen],
        tolerance=tolerance,
        size=len(roster),
    )
    return header, roster


def _transition(states, clean, mode, label, deadlines):
    """Pessimistic error prefixes under an implicit uniform permutation.

    A surviving state is the number of errors on an order still capable
    of avoiding every prior checkpoint. A targeted unreadable item can
    either be an error occupying one position or a clean item we skip.
    A random unknown is pessimistically treated as a hit.
    """
    if mode == "random":
        if label == "match":
            clean += 1
        else:
            states = {v + 1 for v in states}
    elif label == "error":
        states = {v + 1 for v in states}
    elif label == "unclear":
        states = states | {v + 1 for v in states}
    if any(v > deadlines.limit for v in states):
        return {deadlines.limit + 1}, clean
    return {v for v in states if clean + v < deadlines[v]}, clean


class SpotCheck:
    """Attach a single, explicitly initialized random audit to a report.

    Call start once and save the report after each action. To resume,
    construct SpotCheck(report). Draws reserve an ID immediately. A second
    draw returns that same identity until judged. Ordinary edits never
    resolve random checks automatically.
    """

    @classmethod
    def start(cls, report, tolerance: int, *, exclude_reviewed: bool = False) -> SpotCheck:
        _require("spotcheck" not in report, "A spot check is already attached")
        _require(type(exclude_reviewed) is bool, "Use a Boolean scope option")
        scope = "unreviewed" if exclude_reviewed else "all"
        header, _ = _header(report, tolerance, scope, len(report.get("reviews", [])))
        Checkpoints(header["size"], tolerance)
        report["spotcheck"] = {**header, "events": []}
        return cls(report)

    def __init__(self, report):
        self.report = report
        plan = report.get("spotcheck")
        _require(isinstance(plan, dict) and plan.get("schema") == VERSION, "No valid spot check")
        header, roster = _header(
            report, plan.get("tolerance"), plan.get("scope"), plan.get("review_count")
        )
        _require(
            canonical({k: v for k, v in plan.items() if k != "events"}) == canonical(header),
            "Review plan and submitted fields differ",
        )
        self.queue = roster
        self.positions = {q: i for i, q in enumerate(roster)}
        self.header = header
        self.deadlines = Checkpoints(len(roster), header["tolerance"])
        self._events = plan.get("events")
        _require(
            type(self._events) is list and len(self._events) <= len(roster) * 3,
            "Unexpected spot check history",
        )
        self.pending = None
        self.reviewed = {}
        self.passed = None
        self._states = {0}
        self._clean = 0
        self._length = 0
        for record in self._events:
            self._apply(record)

    def _acceptance(self):
        if self.passed is None:
            if len(self.queue) <= self.header["tolerance"]:
                self.passed = dict(after=len(self.reviewed), basis="count")
            elif not self._states:
                self.passed = dict(after=len(self.reviewed), basis="random_sample")

    def _apply(self, event):
        _require(type(event) is dict, "Invalid spot check event")
        mode = event.get("action")
        key = event.get("page"), event.get("id")
        _require(type(key[0]) is int and type(key[1]) is str, "Invalid field identity")
        base = {"page", "id", "action"}
        if mode in ("random", "target"):
            _require(set(event) == base | {"index"}, "Unexpected selection data")
            _require(
                self.pending is None and not self.passed, "Finish the previous draw or end the plan"
            )
            j = event["index"]
            _require(
                type(j) is int and 0 <= j < len(self.queue) and self.queue[j] == key,
                "Reused or inconsistent draw",
            )
            last = self.queue.pop()
            self.positions.pop(key)
            if j < len(self.queue):
                self.queue[j] = last
                self.positions[last] = j
            self.pending = (key, mode)
        else:
            label = event.get("label")
            _require(
                mode in ("label", "resolve") and set(event) == base | {"label"} and label in LABELS,
                "Use match, error or unclear for a label",
            )
            if mode == "label":
                _require(
                    self.pending is not None and self.pending[0] == key,
                    "This selection is not pending",
                )
                choice = self.pending[1]
                self.reviewed[key] = (choice, label)
                self.pending = None
                self._states, self._clean = _transition(
                    self._states, self._clean, choice, label, self.deadlines
                )
            else:
                _require(
                    self.pending is None
                    and key in self.reviewed
                    and self.reviewed[key][1] == "unclear"
                    and label != "unclear",
                    "Only an unclear field can be resolved",
                )
                self.reviewed[key] = (self.reviewed[key][0], label)
                if not self.passed:
                    self._states, self._clean = {0}, 0
                    for choice, answer in self.reviewed.values():
                        self._states, self._clean = _transition(
                            self._states, self._clean, choice, answer, self.deadlines
                        )
                        if not self._states:
                            break
            self._acceptance()
        self._length += 1

    def _record(self, action, key, **data):
        _require(
            self._length == len(self._events)
            and self.report.get("spotcheck", {}).get("events") is self._events,
            "History changed. Reload the plan.",
        )
        event = dict(action=action, page=key[0], id=key[1], **data)
        self._apply(event)
        self._events.append(event)
        return deepcopy(event)

    def draw(self) -> dict:
        if self.pending:
            return deepcopy(self._events[-1])
        _require(self.queue and self.passed is None, "This plan has finished")
        i = secrets.randbelow(len(self.queue))
        return self._record("random", self.queue[i], index=i)

    def target(self, page: int, word_id: str) -> dict:
        key = page, word_id
        _require(key in self.positions, "Field outside remaining queue")
        return self._record("target", key, index=self.positions[key])

    def judge(self, page: int, word_id: str, label: str) -> dict:
        return self._record("label", (page, word_id), label=label)

    def resolve(self, page: int, word_id: str, label: str) -> dict:
        return self._record("resolve", (page, word_id), label=label)

    def status(self) -> dict:
        pending = self._events[-1] if self.pending else None
        reviewed = list(self.reviewed.values())
        unknown = sum(answer == "unclear" for _, answer in reviewed)
        errors = sum(answer == "error" for _, answer in reviewed)
        draws = sum(mode == "random" for mode, _ in reviewed)
        unseen = len(self.queue) + int(bool(pending))
        budget = self.header["tolerance"]
        if self.passed:
            needed = 0
        elif any(v > self.deadlines.limit for v in self._states):
            needed = max(0, unseen - budget)
        else:
            needed = min(
                max(0, unseen - budget),
                max(self.deadlines[v] - v - self._clean for v in self._states),
            )
        return dict(
            size=self.header["size"],
            tolerance=budget,
            reviewed=len(reviewed),
            random=draws,
            targeted=len(reviewed) - draws,
            errors=errors,
            unclear=unknown,
            unseen=unseen,
            pending=deepcopy(pending),
            passed=deepcopy(self.passed),
            additional_if_random_matches=None if pending else needed,
            unseen_limit=min(unseen, budget) if self.passed else unseen,
            risk_limit="1/20",
        )

    def issues(self) -> Iterable[dict]:
        for (page, key), (mode, answer) in self.reviewed.items():
            if answer != "match":
                yield dict(page=page, id=key, mode=mode, label=answer)


def check_review(report, source=None):
    """Validate submitted pixels, original claim hashes and review events."""
    report.replay(source)
    return SpotCheck(report).status()
