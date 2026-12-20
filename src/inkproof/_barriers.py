"""Exact row strips for fixed barriers and global bounds for first-run evidence.

Inputs are sequences of Python integer bit masks (bit y = row y) for each
column of certain ink and certain paper. A raw wall is all certainly paper.
This module uses only the Python standard library. See the proof in
``docs/research/compact.md``. The public input constraints are enforced
by ``inkproof.compact.optimize_first``.
"""

from __future__ import annotations

from bisect import bisect_left
from heapq import heappop, heappush


def bits(mask):
    while mask:
        k = mask & -mask
        yield k.bit_length() - 1
        mask -= k


def take(mask, k):
    """First k set bits. Bound shifts on tall crops by binary search."""
    if not k:
        return 0
    if mask.bit_count() <= k:
        return mask
    if k == 1:
        return mask & -mask
    lo, hi = k - 1, mask.bit_length()
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if (mask & ((1 << mid) - 1)).bit_count() < k:
            lo = mid
        else:
            hi = mid
    return mask & ((1 << hi) - 1)


MAX_NODES = 1024
MAX_PAIRS = 4096
MAX_WORK = 500_000


class _Limit(Exception):
    """Stop before constructing the next network or evaluating a new case."""


class _Work:
    """Deterministic resource guards independent of system load."""

    def __init__(self):
        self.remaining = MAX_WORK

    def charge(self, amount):
        if amount > self.remaining:
            raise _Limit
        self.remaining -= amount


class Network:
    """Integral min-cost flow with nonnegative initial edge prices."""

    def __init__(self, n):
        self.g = [[] for _ in range(n)]

    def node(self):
        self.g.append([])
        return len(self.g) - 1

    def edge(self, u, v, cap, fee):
        a = [v, len(self.g[v]), cap, fee]
        b = [u, len(self.g[u]), 0, -fee]
        self.g[u].append(a)
        self.g[v].append(b)
        return a

    def send(self, s, t, need):
        n = len(self.g)
        phi = [0] * n
        total = 0
        inf = 10**18
        while need:
            dist = [inf] * n
            dist[s] = 0
            q = [(0, s)]
            path = [None] * n
            while q:
                price, u = heappop(q)
                if price != dist[u]:
                    continue
                for edge in self.g[u]:
                    v, _, cap, fee = edge
                    if cap:
                        reduced = fee + phi[u] - phi[v]
                        if reduced < 0:
                            raise ArithmeticError("Negative residual arc")
                        z = price + reduced
                        if z < dist[v]:
                            dist[v] = z
                            path[v] = (u, edge)
                            heappush(q, (z, v))
            if dist[t] == inf:
                raise ValueError("Infeasible row demand")
            for i, a in enumerate(dist):
                phi[i] += min(a, dist[t])
            v = t
            while v != s:
                u, e = path[v]
                e[2] -= 1
                self.g[v][e[1]][2] += 1
                total += e[3]
                v = u
            need -= 1
        if any(
            fee + phi[u] < phi[v] for u, row in enumerate(self.g) for v, _, cap, fee in row if cap
        ):
            raise ArithmeticError("Residual optimality check failed")
        return total


def strips(windows, work):
    """Each item gives physical and wall-compressed endpoints, quota and row mask."""
    if not windows:
        return 0, []
    # The cost of a whole connected strip over consecutive windows i to j
    # is B_j - A_i. A path pays A_(r+1)-A_r on continuations and B_j-A_j
    # on departure. The crossed demands are counted by one-unit vertices.
    n = len(windows)
    need = windows[0][4]
    pairs = sum(rows.bit_count() for *_, rows in windows)
    if pairs > MAX_PAIRS:
        raise _Limit
    work.charge((n + pairs) * need)
    network = Network(n + 2)
    prior = {}
    cells = []
    for i, (left, right, a, b, q, rows) in enumerate(windows):
        following = windows[i + 1][4] if i + 1 < n else 0
        if q > following:
            network.edge(i + 1, n + 1, q - following, 0)
        network.edge(i + 1, i, need, 0)
        current = {}
        for row in bits(rows):
            u = network.node()
            v = network.node()
            network.edge(i, u, 1, 0)
            e = network.edge(u, v, 1, 0)
            network.edge(v, i + 1, 1, b - a)
            if row in prior and windows[i - 1][3] > a:
                network.edge(prior[row], u, 1, a - windows[i - 1][2])
            cells.append((left, right, row, e))
            current[row] = v
        prior = current
    price = network.send(0, n + 1, need)
    return price, [(left, right, row) for left, right, row, e in cells if e[2] == 0]


def cost(planes):
    return sum(col.bit_count() for col in planes)


class First:
    """One source, one fixed body band, d = K+1 mismatches required."""

    def __init__(self, ink, paper, h, body, d):
        self.h = h
        self.full = (1 << h) - 1
        self.body = ((1 << body[1]) - 1) ^ ((1 << body[0]) - 1)
        self.d = d
        self.w = len(ink)
        self.paper = tuple(paper)
        self.all = sum(1 << x for x, p in enumerate(paper) if p == self.full)
        self.chosen = [0] * self.w
        self.t = []
        self.demands = []
        self.possible = True
        rem = d
        for x, mask in enumerate(ink):
            if not rem:
                break
            self.t.append(rem)
            self.chosen[x] = take(mask, rem)
            rem -= self.chosen[x].bit_count()
        if rem:
            self.possible = False
            return
        for i, t in enumerate(self.t):
            rows = self.body
            for j in range(i, self.w):
                rows &= paper[j]
                if rows.bit_count() < t:
                    # A short interval with too few paper rows requires
                    # t full walls at or before this first failure.
                    self.demands.append((i, j, t))
                    break
        self.possible = self.greedy(0, self.all) is not None

    def greedy(self, forced, allowed, extra=None):
        """Cheapest nondecreasing-price interval multicover by reverse sweep."""
        selected = forced
        constraints = self.demands
        if extra:
            constraints = sorted([*constraints, *extra])
        for a, b, t in reversed(constraints):
            mask = ((1 << (b + 1)) - 1) ^ ((1 << a) - 1)
            k = t - (mask & selected).bit_count()
            if k > 0:
                options = allowed & mask & ~selected
                if options.bit_count() < k:
                    return None
                selected |= take(options, k)
        return selected

    def cases(self, forced, allowed, work=None):
        """Partition by the first level lacking enough designated walls.

        A level's last start is at least as demanding on its suffix as every
        earlier start with the same quota. Yield a greedy designated set,
        failing start (W for success throughout), and two price vectors.
        The tighter prices assume the minimum number of walls.
        """
        walls = list(bits(allowed))
        anchors = [
            (i, t) for i, t in enumerate(self.t) if i + 1 == len(self.t) or self.t[i + 1] != t
        ]
        extra = []
        prices = []
        through = []
        for i, t in [*anchors, (self.w, 0)]:
            if work is not None:
                work.charge(self.w + len(self.demands) + len(extra))
            selected = self.greedy(forced, allowed, extra)
            if selected is None:
                break
            if not t or (selected >> i).bit_count() < t:
                # For the same number of walls, order statistics of any
                # feasible set lie weakly to the right of the greedy ones.
                # Its q-th wall after a start lies no earlier than its q-th
                # wall overall. This couples the suffix quotas across starts.
                ordered = list(bits(selected))
                ranked = []
                for j, q in through:
                    earliest = max(j, ordered[q - 1])
                    ranked.extend([q] * (earliest + 1 - len(ranked)))
                ranked.extend([t] * (self.w - len(ranked)))
                yield selected, i, prices + [t] * (self.w - len(prices)), ranked
            if not t:
                break
            extra.append((i, self.w - 1, t))
            j = bisect_left(walls, i) + t - 1
            if j >= len(walls):
                break
            prices.extend([t] * (walls[j] + 1 - len(prices)))
            through.append((walls[j], t))

    def windows(self, active, tail=None, work=None):
        """Keep intervals whose ends advance, dropping dominated quotas.

        Each item is (left, right, compressed left, compressed right,
        demand, eligible rows). Physical and compressed spans are half-open.
        """
        walls = list(bits(active))
        last = -1
        windows = []
        for start, t in enumerate(self.t):
            j = bisect_left(walls, start)
            end = walls[j + t - 1] if j + t <= len(walls) else self.w
            if start == tail:
                end = self.w
            if end <= last:
                continue
            last = end
            a = start - j
            b = end - bisect_left(walls, end)
            if b == a:
                continue
            if work is not None:
                work.charge(end - start)
            rows = self.body
            for x in range(start, end):
                rows &= self.paper[x]
            if rows.bit_count() < t:
                raise ArithmeticError("Infeasible row quota")
            windows.append((start, end, a, b, t, rows))
            if end == self.w:
                break
        return windows

    def _base(self, active):
        selected = self.chosen.copy()
        for x in bits(active):
            selected[x] = self.full
        return selected

    def rows_for(self, active):
        """Extend previously disclosed rows where available. Exact for d=1."""
        selected = self._base(active)
        history = []
        for left, right, a, b, t, eligible in self.windows(active):
            used = 0
            for stop, mask in reversed(history):
                if stop <= a:
                    break
                used |= take(eligible & mask & ~used, t - used.bit_count())
                if used.bit_count() == t:
                    break
            used |= take(eligible & ~used, t - used.bit_count())
            history.append((b, used))
            for x in range(left, right):
                selected[x] |= used
        return selected

    def arithmetic(self):
        """Lower bound plus a feasible disclosure using no flow or branching."""
        lower = self.h * self.w + 1
        guesses = {}
        for active, _, prices, ranked in self.cases(0, self.all):
            # Any surplus wall costs at least H-d in premiums. Equal
            # cardinality activates the rank constraints instead.
            base = self.d + sum(prices) + sum(self.h - prices[x] for x in bits(active))
            tied = self.d + sum(ranked) + sum(self.h - ranked[x] for x in bits(active))
            bound = min(base + self.h - self.d, tied)
            lower = min(lower, bound)
            guesses[active] = bound
        best = None
        for mask in sorted(guesses, key=guesses.get):
            witness = self.rows_for(mask)
            value = cost(witness)
            if best is None or value < best[0]:
                best = value, witness
            if value == lower:
                break
        if best is None or lower > best[0] or (self.d == 1 and lower != best[0]):
            raise ArithmeticError("Disclosure cost contradicts arithmetic bound")
        return lower, best[1]

    def fixed(self, active, work=None):
        """Exact price and witness for one designated wall set."""
        work = work or _Work()
        work.charge(self.w)
        row_cost, uses = strips(self.windows(active, work=work), work)
        work.charge(sum(b - a for a, b, _ in uses))
        selected = self._base(active)
        for a, b, y in uses:
            for x in range(a, b):
                selected[x] |= 1 << y
        value = self.d + self.h * active.bit_count() + row_cost
        if value != cost(selected):
            raise ArithmeticError("Flow price differs from the disclosure")
        return value, selected

    def lower(self, forced, allowed, work=None):
        """Strengthen prices on columns outside the allowed set by flow."""
        work = work or _Work()
        bound = None
        guesses = set()
        for chosen, tail, prices, ranked in self.cases(forced, allowed, work):
            rows, _ = strips(self.windows(allowed, tail, work), work)
            base = (
                self.d + rows + sum(self.h if chosen >> j & 1 else prices[j] for j in bits(allowed))
            )
            nonwall = sum(ranked) - sum(ranked[x] for x in bits(allowed))
            tied = (
                self.d
                + max(rows, nonwall)
                + sum(self.h if chosen >> j & 1 else ranked[j] for j in bits(allowed))
            )
            estimate = min(base + self.h - self.d, tied)
            bound = estimate if bound is None else min(bound, estimate)
            guesses.add(chosen)
        return bound, guesses

    def solve(self, limit=40):
        """Bounded search with a complete lower-bound partition.

        Each unvisited child inherits its parent's lower bound. If a work
        guard interrupts a node, keep that node's previous bound alive.
        """
        if not self.possible:
            return None
        if type(limit) is not int or not 1 <= limit <= MAX_NODES:
            raise ValueError("Invalid branch limit")
        best = None
        done = 0
        seen = set()
        work = _Work()

        def cover(s):
            nonlocal best
            if s not in seen:
                val, selected = self.fixed(s, work)
                seen.add(s)
                if best is None or val < best[0]:
                    best = (val, s, selected)

        q = [(0, self.all, 0)]
        initial = None
        interrupted = False
        while q and done < limit:
            previous, allowed, forced = heappop(q)
            if best and previous >= best[0]:
                continue
            try:
                bound, guesses = self.lower(forced, allowed, work)
                if bound is None:
                    continue
                bound = max(bound, previous)
                if initial is None:
                    initial = bound
                cover(allowed)
                for g in sorted(guesses):
                    if best[0] <= bound:
                        break
                    cover(g)
                if best[0] > bound:
                    # Once every start reaches its quota among the forced
                    # walls, walls beyond all such endpoints are redundant.
                    optional = allowed & ~forced
                    end = max(self.endpoints(forced), default=0)
                    if end < self.w:
                        optional &= (1 << (end + 1)) - 1
                    if optional:
                        chosen = min(guesses, key=lambda m: (m.bit_count(), m))
                        preferred = (optional & chosen) or (optional & best[1]) or optional
                        wall = preferred & -preferred
                        heappush(q, (bound, allowed - wall, forced))
                        heappush(q, (bound, allowed, forced | wall))
                    else:
                        cover(forced)
                done += 1
            except _Limit:
                heappush(q, (previous, allowed, forced))
                interrupted = True
                break

        if best is None:
            if not interrupted:
                raise ArithmeticError("No solution found for feasible source")
            low, selected = self.arithmetic()
            best = cost(selected), 0, selected
            initial = max(low, initial or 0)
        value, _, selected = best
        bound = max(initial, min(value, q[0][0] if q else value))
        if bound > value:
            raise ArithmeticError("Search lower bound exceeds attainable price")
        return dict(
            observations=value,
            lower=bound,
            root=initial,
            exact=(bound == value),
            chosen=selected,
            nodes=done,
            interrupted=interrupted,
        )

    def endpoints(self, active):
        walls = list(bits(active))
        for start, t in enumerate(self.t):
            j = bisect_left(walls, start)
            end = walls[j + t - 1] if j + t <= len(walls) else self.w
            yield end
