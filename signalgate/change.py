"""Week-over-week change tests for one cell.

Visibility: a prompt-stratified exact permutation test. Inside each prompt the
answers from weeks A and B are exchangeable when nothing changed, so the
week-B mention count is hypergeometric given that prompt's total. The test
statistic is the sum over prompts; its null distribution is the convolution
of the per-prompt hypergeometrics, computed exactly (no Monte Carlo).

Because the null is conditional on the per-prompt totals, the smallest p-value
a cell can ever reach is known before looking at the split between weeks.
Cells that cannot reach the FDR level are set aside ("not enough data yet"),
which is a valid independent filter and keeps them from diluting BH.

Average position: a van Elteren (prompt-stratified Wilcoxon) test on the
positions where the brand appears, refined with a stratified Monte Carlo
permutation when the normal approximation says the cell is a candidate.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from math import sqrt
from statistics import NormalDist

from .exact import convolve_all, hypergeom_pmf

_N = NormalDist()


@dataclass(frozen=True)
class VisTest:
    stat: int          # total week-B mentions
    expected: float
    p: float           # two-sided p-value (mid-p or exact, see ``mid``)
    p_min: float       # smallest attainable p given the per-prompt totals


def null_dist(ys_a: list[int], ns_a: list[int], ys_b: list[int], ns_b: list[int]) -> list[float]:
    return convolve_all(
        hypergeom_pmf(ya + yb, na, nb) for ya, na, yb, nb in zip(ys_a, ns_a, ys_b, ns_b)
    )


def vis_test(ys_a, ns_a, ys_b, ns_b, mid: bool = True) -> VisTest:
    pmf = null_dist(ys_a, ns_a, ys_b, ns_b)
    s = sum(ys_b)
    support = [i for i, p in enumerate(pmf) if p > 0]
    lo_s, hi_s = support[0], support[-1]
    expected = sum(i * p for i, p in enumerate(pmf))
    p_le = sum(pmf[: s + 1])
    p_ge = sum(pmf[s:])
    half = 0.5 * pmf[s] if mid else 0.0
    p = min(1.0, 2 * min(p_le - half, p_ge - half))
    if lo_s == hi_s:
        p_min = 1.0
    else:
        a = pmf[lo_s] * (0.5 if mid else 1.0)
        b = pmf[hi_s] * (0.5 if mid else 1.0)
        p_min = min(1.0, 2 * min(a, b))
    return VisTest(stat=s, expected=expected, p=max(p, 0.0), p_min=p_min)


# ---------------------------------------------------------------- position


def _midranks(values: list[int]) -> tuple[list[float], float]:
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    ties = 0.0
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        r = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = r
        t = j - i + 1
        ties += t**3 - t
        i = j + 1
    return ranks, ties


def _van_elteren(strata: list[tuple[list[int], list[int]]]) -> tuple[float, float, float]:
    T = E = V = 0.0
    for pa, pb in strata:
        na, nb = len(pa), len(pb)
        if na == 0 or nb == 0:
            continue
        N = na + nb
        ranks, ties = _midranks(pa + pb)
        w = 1.0 / (N + 1)
        W = sum(ranks[na:])
        T += w * W
        E += w * nb * (N + 1) / 2
        V += w * w * na * nb / 12 * ((N + 1) - ties / (N * (N - 1)))
    return T, E, V


def rank_test(strata: list[tuple[list[int], list[int]]], rng: random.Random, perms: int = 1000,
              refine_below: float = 0.2) -> float:
    """Two-sided p for a shift in positions between weeks, stratified by prompt."""
    T, E, V = _van_elteren(strata)
    if V <= 0:
        return 1.0
    z = abs(T - E) / sqrt(V)
    p = 2 * (1 - _N.cdf(z))
    if p >= refine_below:
        return p
    obs = abs(T - E)
    pooled = [(pa + pb, len(pa)) for pa, pb in strata if pa and pb]
    hits = 0
    for _ in range(perms):
        sh = []
        for vals, na in pooled:
            v = vals[:]
            rng.shuffle(v)
            sh.append((v[:na], v[na:]))
        t, e, _ = _van_elteren(sh)
        if abs(t - e) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (perms + 1)
