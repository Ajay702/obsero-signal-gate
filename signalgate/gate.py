"""The gate: two weeks of export rows in, a verdict per cell out.

For every tracked (group, engine, brand) cell:
  1. estimate each week's visibility with the EB-stratified interval;
  2. run the prompt-stratified exact test of "no change";
  3. set aside cells whose smallest attainable p cannot reach q ("not enough
     data yet") and say how many runs would resolve a move of a given size;
  4. apply Benjamini-Hochberg across all remaining cells at level q.
Only cells that survive step 4 are passed to the digest.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import estimate as est
from .change import rank_test, vis_test
from .fdr import bh
from .power import RunsNeeded, runs_needed
from .simulate import Week, counts, positions

Cell = tuple[str, str, str]  # (group, engine, brand)

NAIVE_POINTS = 0.10       # the "+/-10 pt week over week" dashboard rule
NAIVE_POSITION = 1.0      # "average position moved by a full place"


@dataclass
class CellResult:
    cell: Cell
    ys_a: list[int]
    ns_a: list[int]
    ys_b: list[int]
    ns_b: list[int]
    week_a: est.Interval
    week_b: est.Interval
    diff: est.Interval
    p: float
    p_min: float
    testable: bool = False
    q: float = 1.0
    significant: bool = False
    naive_flag: bool = False
    wilson_flag: bool = False
    needed: RunsNeeded | None = None

    @property
    def delta(self) -> float:
        return self.week_b.est - self.week_a.est


@dataclass
class GateRun:
    results: list[CellResult]
    q_level: float
    rho: dict[tuple[str, str, str], float] = field(default_factory=dict)

    @property
    def significant(self) -> list[CellResult]:
        return [r for r in self.results if r.significant]

    @property
    def tested(self) -> int:
        return sum(r.testable for r in self.results)


def _group_cells(cells: list[Cell]) -> dict[tuple[str, str], list[str]]:
    out: dict[tuple[str, str], list[str]] = {}
    for g, e, b in cells:
        out.setdefault((g, e), []).append(b)
    return out


def tarone_k(p_mins: list[float], q: float) -> int:
    """Smallest K with #{cells whose smallest attainable p <= q/K} <= K (Tarone 1990, Gilbert 2005).

    The rule uses only the per-prompt totals, never the split between weeks,
    so testing the selected cells with BH keeps its FDR guarantee.
    """
    ps = sorted(p_mins)
    for k in range(1, len(ps) + 1):
        # count of p_min <= q/k
        lo, hi = 0, len(ps)
        while lo < hi:
            mid = (lo + hi) // 2
            if ps[mid] <= q / k:
                lo = mid + 1
            else:
                hi = mid
        if lo <= k:
            return k
    return max(1, len(ps))


def analyse(week_a: Week, week_b: Week, cells: list[Cell], q: float = 0.10, mid: bool = True,
            power_delta: float = 0.10, tarone: bool = True) -> GateRun:
    results: list[CellResult] = []
    rhos = {}
    for key, brands in sorted(_group_cells(cells).items()):
        _, ca, ns_a = counts(week_a, key)
        _, cb, ns_b = counts(week_b, key)
        P = len(ns_a)
        zero = [0] * P
        data = [(b, ca.get(b, zero), cb.get(b, zero)) for b in brands]
        rho_a = est.fit_rho([(ya, ns_a) for _, ya, _ in data])
        rho_b = est.fit_rho([(yb, ns_b) for _, _, yb in data])
        rhos[key + ("A",)] = rho_a
        rhos[key + ("B",)] = rho_b
        for b, ya, yb in data:
            ia = est.eb_interval(ya, ns_a, rho_a)
            ib = est.eb_interval(yb, ns_b, rho_b)
            t = vis_test(ya, ns_a, yb, ns_b, mid=mid)
            wa, wb = est.wilson_pooled(ya, ns_a), est.wilson_pooled(yb, ns_b)
            wd = est.mover_diff(wa, wb)
            r = CellResult(
                cell=(key[0], key[1], b), ys_a=list(ya), ns_a=list(ns_a), ys_b=list(yb),
                ns_b=list(ns_b), week_a=ia, week_b=ib, diff=est.mover_diff(ia, ib),
                p=t.p, p_min=t.p_min,
            )
            r.testable = t.p_min <= q
            r.naive_flag = abs(ib.est - ia.est) >= NAIVE_POINTS - 1e-9
            r.wilson_flag = wd.lo > 0 or wd.hi < 0
            results.append(r)

    if tarone:
        k_star = tarone_k([r.p_min for r in results], q)
        for r in results:
            r.testable = r.p_min <= q / k_star
    testable = [r for r in results if r.testable]
    rejected, qvals = bh([r.p for r in testable], q)
    for r, rej, qv in zip(testable, rejected, qvals):
        r.q, r.significant = qv, rej

    # Power guidance uses the BH threshold this run actually applied.
    m = max(1, len(testable))
    alpha_eff = q * max(1, sum(rejected)) / m
    for r in results:
        if not r.significant:
            pooled = [(ya + yb) / (na + nb) for ya, na, yb, nb in zip(r.ys_a, r.ns_a, r.ys_b, r.ns_b)]
            r.needed = runs_needed(pooled, power_delta, alpha_eff)
    return GateRun(results=results, q_level=q, rho=rhos)


# ----------------------------------------------------------------- position


@dataclass
class PositionResult:
    cell: Cell
    avg_a: float | None
    avg_b: float | None
    mentions_a: int
    mentions_b: int
    p: float = 1.0
    testable: bool = False
    significant: bool = False
    naive_flag: bool = False


def analyse_positions(week_a: Week, week_b: Week, cells: list[Cell], rng: random.Random,
                      q: float = 0.10, min_mentions: int = 3) -> list[PositionResult]:
    out = []
    for g, e, b in cells:
        pa = positions(week_a, (g, e), b)
        pb = positions(week_b, (g, e), b)
        fa = [x for s in pa for x in s]
        fb = [x for s in pb for x in s]
        r = PositionResult((g, e, b), sum(fa) / len(fa) if fa else None,
                           sum(fb) / len(fb) if fb else None, len(fa), len(fb))
        if fa and fb:
            r.naive_flag = abs(r.avg_b - r.avg_a) >= NAIVE_POSITION
        if len(fa) >= min_mentions and len(fb) >= min_mentions:
            r.testable = True
            r.p = rank_test(list(zip(pa, pb)), rng)
        out.append(r)
    tested = [r for r in out if r.testable]
    rej, _ = bh([r.p for r in tested], q)
    for r, x in zip(tested, rej):
        r.significant = x
    return out
