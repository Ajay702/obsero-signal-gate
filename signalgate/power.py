"""How much more data would resolve a move of a given size."""

from __future__ import annotations

from dataclasses import dataclass
from math import ceil
from statistics import NormalDist

_N = NormalDist()


@dataclass(frozen=True)
class RunsNeeded:
    delta: float
    runs_per_prompt_week: int
    runs_per_day: int        # per prompt, assuming 7 days
    prompts_needed: int      # alternative: more prompts at 1 run a day
    alpha: float
    power: float


def runs_needed(rates: list[float], delta: float, alpha: float, power: float = 0.8,
                days: int = 7) -> RunsNeeded:
    """Answers per prompt per week so a stratified two-week comparison detects ``delta``.

    Normal approximation to the stratified test: Var(diff) = sum_p (v_A + v_B) / (P^2 n).
    The move is applied in whichever direction stays inside [0, 1].
    """
    P = len(rates)
    m = sum(rates) / P
    sign = 1.0 if m + delta <= 1.0 else -1.0
    V = 0.0
    for r in rates:
        r2 = min(1.0, max(0.0, r + sign * delta))
        V += r * (1 - r) + r2 * (1 - r2)
    V = max(V, 1e-9) / (P * P)
    z = _N.inv_cdf(1 - alpha / 2) + _N.inv_cdf(power)
    n = max(1, ceil(V * z * z / (delta * delta)))
    per_day = max(1, ceil(n / days))
    prompts = max(P, ceil(P * n / days))
    return RunsNeeded(delta, n, per_day, prompts, alpha, power)
