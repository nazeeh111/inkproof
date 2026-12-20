"""Alternative transition kernel for a packed CTC word of at most 32 classes.

The public helper in ctc_window.py performs all request validation. Call
this function only on its _prepare output. Preserve distinct IDs even if
a tokenization table associates two IDs with identical text.
"""

from __future__ import annotations

import math

import numpy as np


def sparse_mass(prepared, left, right):
    frames, totals, indices, chosen, masks, done = prepared
    if not all(type(i) is int and 0 <= i <= len(frames) for i in (left, right)):
        raise ValueError("Cutoffs must be integers within the frame sequence")
    # dep[j] gives the local class of the j-th requested symbol, from zero.
    dep = [None] * (done.bit_length() - 1)
    for i, group in enumerate(masks, 1):
        while group:
            site = group & -group
            dep[site.bit_length() - 1] = i
            group ^= site
    head = dep[0] if dep else None
    # Exclude {0} from the ordinary map. That single state can retain
    # any of the original last classes, including non-target classes.
    z = 1.0
    residues = None
    answer = 0.0
    active = {}
    for t in range(len(frames)):
        row = chosen[t].tolist()
        # The empty target is settled at the right cut.
        if not dep and t >= right:
            return min(1.0, z)
        open_left = t < left
        next_active = {}
        if open_left:
            # First gather the empty-state inflows from non-head text
            # classes. For a foreign class, every unaccepted path works.
            still = [z] * len(indices)
            living = [z]
        if head and z and row[head]:
            # In {0}, the last raw frame cannot hold the first target
            # symbol because it would already be a viable match.
            next_active[2 | int(open_left)] = [0.0, z * row[head]]
        for bits, (blank, letter) in active.items():
            total = blank + letter
            if bits & done and t >= right:
                answer += total
                continue
            last = dep[bits.bit_length() - 2]
            a = next_active.setdefault(bits, [0.0, 0.0])
            a[0] += total * row[0]
            a[1] += letter * row[last]
            if open_left:
                living.append(total)
                for i, mask in enumerate(masks, 1):
                    if not row[i]:
                        continue
                    amt = blank if i == last else total
                    hit = bits & mask
                    if hit:
                        next_active.setdefault((hit << 1) | 1, [0.0, 0.0])[1] += amt * row[i]
                    else:
                        still[i] += amt
            else:
                # Enumerate distinct extension labels. Each matching label
                # enters a single new mask per predecessor, once only.
                todo = bits & (done - 1)
                while todo:
                    i = dep[(todo & -todo).bit_length() - 1]
                    hit = bits & masks[i - 1]
                    todo ^= hit
                    if row[i]:
                        next_active.setdefault(hit << 1, [0.0, 0.0])[1] += (
                            blank if i == last else total
                        ) * row[i]

        if open_left:
            residues = np.divide(frames[t], totals[t], dtype=np.float64)
            residues *= math.fsum(living)
            residues[indices[0]] = 0.0
            for i, label in enumerate(indices[1:], 1):
                residues[label] = row[i] * still[i] if i != head else 0.0
        elif residues is not None:
            residues *= np.divide(frames[t], totals[t], dtype=np.float64)
        z *= row[0]
        if residues is not None:
            amount = float(residues.sum())
            if not amount:
                residues = None
            z += amount
        active = {b: v for b, v in next_active.items() if v[0] or v[1]}
        if not active and not z:
            break
    if not dep:
        return min(1.0, z)
    answer += math.fsum(sum(v) for b, v in active.items() if b & done)
    if not 0 <= answer <= 1 + 1e-10:
        raise ArithmeticError("Unexpected CTC event mass")
    return min(1.0, answer)
