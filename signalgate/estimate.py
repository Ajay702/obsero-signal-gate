"""Visibility estimates with intervals for one cell-week.

A cell is (brand, prompt group, engine). In one week each of the P prompts in
the group is run n times (7 days x runs per day), so the data are P counts
y_p out of n_p. The quantity a dashboard reports is the mean of the per-prompt
mention rates. Three intervals are implemented:

* ``wilson_pooled``    - what a naive dashboard would do: pool all answers and
                         treat them as independent coin flips.
* ``eb_interval``      - the gate's interval: per-prompt rates are shrunk with
                         an empirical-Bayes beta-binomial prior, which gives a
                         prompt-stratified variance that does not collapse to 0
                         when a prompt is 0/7 or 7/7; a Wilson score interval is
                         then built on the effective sample size.
* ``bootstrap_interval`` - prompt-stratified bootstrap of whole answers,
                         computed exactly by convolution (B -> infinity).
"""

from __future__ import annotations

from dataclasses import dataclass
from math import sqrt
from statistics import NormalDist

from .exact import binom_pmf, convolve, convolve_all, quantile

Z95 = NormalDist().inv_cdf(0.975)

RHO_MIN, RHO_MAX = 0.02, 0.90


@dataclass(frozen=True)
class Interval:
    est: float
    lo: float
    hi: float

    def covers(self, x: float) -> bool:
        return self.lo - 1e-12 <= x <= self.hi + 1e-12


def wilson(k: float, n: float, z: float = Z95) -> tuple[float, float]:
    if n <= 0:
        return 0.0, 1.0
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, centre - half), min(1.0, centre + half)


def wilson_pooled(ys: list[int], ns: list[int]) -> Interval:
    k, n = sum(ys), sum(ns)
    lo, hi = wilson(k, n)
    return Interval(k / n if n else 0.0, lo, hi)


def point(ys: list[int], ns: list[int]) -> float:
    """Mean of per-prompt rates (equals pooled k/n when every prompt has equal n)."""
    return sum(y / n for y, n in zip(ys, ns)) / len(ys)


def fit_rho(cells: list[tuple[list[int], list[int]]]) -> float:
    """Method-of-moments intra-prompt correlation for a beta-binomial, pooled over cells.

    Under y_p ~ BetaBinomial(n, m, rho):  Var(y_p/n) = m(1-m)(1 + (n-1) rho)/n.
    We pool the between-prompt variance across all cells of one group x engine
    (the prompts are shared, so heterogeneity is a property of the prompt set).
    """
    num = 0.0
    den = 0.0
    for ys, ns in cells:
        P = len(ys)
        if P < 2:
            continue
        n = sum(ns) / P
        rates = [y / k for y, k in zip(ys, ns)]
        m = sum(rates) / P
        if m <= 0 or m >= 1:
            continue
        s2 = sum((r - m) ** 2 for r in rates) / (P - 1)
        num += s2 - m * (1 - m) / n
        den += m * (1 - m) * (1 - 1 / n)
    if den <= 0:
        return RHO_MIN
    return min(RHO_MAX, max(RHO_MIN, num / den))


def shrunk_rates(ys: list[int], ns: list[int], rho: float) -> list[float]:
    """Posterior means of per-prompt rates under a Beta(mM, (1-m)M) prior, M = 1/rho - 1.

    m is the cell mean with a Jeffreys half-count so an all-zero week is not
    treated as a certain zero.
    """
    M = 1.0 / rho - 1.0
    m = (sum(ys) + 0.5) / (sum(ns) + 1.0)
    return [(m * M + y) / (M + n) for y, n in zip(ys, ns)]


def eb_variance(ys: list[int], ns: list[int], rho: float) -> float:
    P = len(ys)
    th = shrunk_rates(ys, ns, rho)
    return sum(t * (1 - t) / n for t, n in zip(th, ns)) / (P * P)


def eb_interval(ys: list[int], ns: list[int], rho: float, z: float = Z95) -> Interval:
    est = point(ys, ns)
    v = eb_variance(ys, ns, rho)
    th = shrunk_rates(ys, ns, rho)
    tbar = sum(th) / len(th)
    n_eff = tbar * (1 - tbar) / v if v > 0 else float(sum(ns))
    lo, hi = wilson(est * n_eff, n_eff, z)
    return Interval(est, lo, hi)


def bootstrap_dist(ys: list[int], ns: list[int]) -> list[float]:
    """Exact distribution of the resampled total count (whole answers resampled within prompt)."""
    return convolve_all(binom_pmf(n, y, n) for y, n in zip(ys, ns))


def bootstrap_interval(ys: list[int], ns: list[int]) -> Interval:
    N = sum(ns)
    pmf = bootstrap_dist(ys, ns)
    lo = quantile(pmf, 0.025) / N
    hi = quantile(pmf, 0.975) / N
    return Interval(point(ys, ns), lo, hi)


def bootstrap_diff_interval(ys_a, ns_a, ys_b, ns_b) -> Interval:
    """Exact stratified-bootstrap percentile interval for the week-over-week change."""
    pa, pb = bootstrap_dist(ys_a, ns_a), bootstrap_dist(ys_b, ns_b)
    Na, Nb = sum(ns_a), sum(ns_b)
    if Na != Nb:
        raise ValueError("bootstrap_diff_interval assumes equal week sizes")
    # distribution of S_B - S_A, support -Na..Nb
    d = convolve(pb, list(reversed(pa)))
    lo = quantile(d, 0.025, offset=-Na) / Na
    hi = quantile(d, 0.975, offset=-Na) / Na
    return Interval(point(ys_b, ns_b) - point(ys_a, ns_a), lo, hi)


def mover_diff(a: Interval, b: Interval) -> Interval:
    """Newcombe's MOVER interval for b.est - a.est from the two single-week intervals."""
    d = b.est - a.est
    lo = d - sqrt((b.est - b.lo) ** 2 + (a.hi - a.est) ** 2)
    hi = d + sqrt((b.hi - b.est) ** 2 + (a.est - a.lo) ** 2)
    return Interval(d, max(-1.0, lo), min(1.0, hi))
