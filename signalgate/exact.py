"""Exact discrete distributions used by the tests and intervals (stdlib only)."""

from __future__ import annotations

from functools import lru_cache
from math import comb


@lru_cache(maxsize=None)
def hypergeom_pmf(total: int, n_a: int, n_b: int) -> tuple[float, ...]:
    """P(k of the ``total`` mentions fall in week B), given n_a and n_b answers.

    This is the permutation distribution of the week-B count inside one prompt
    when weeks A and B are exchangeable (no change).
    """
    n = n_a + n_b
    denom = comb(n, n_b)
    lo, hi = max(0, total - n_a), min(total, n_b)
    pmf = [0.0] * (n_b + 1)
    for k in range(lo, hi + 1):
        pmf[k] = comb(total, k) * comb(n - total, n_b - k) / denom
    return tuple(pmf)


@lru_cache(maxsize=None)
def binom_pmf(n: int, p_num: int, p_den: int) -> tuple[float, ...]:
    """Binomial(n, p_num/p_den) pmf; rational p keeps the cache exact."""
    p = p_num / p_den
    return tuple(comb(n, k) * p**k * (1 - p) ** (n - k) for k in range(n + 1))


def convolve(a: list[float] | tuple[float, ...], b: list[float] | tuple[float, ...]) -> list[float]:
    out = [0.0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x == 0.0:
            continue
        for j, y in enumerate(b):
            out[i + j] += x * y
    return out


def convolve_all(pmfs) -> list[float]:
    acc: list[float] = [1.0]
    for p in pmfs:
        acc = convolve(acc, p)
    return acc


def quantile(pmf: list[float], q: float, offset: int = 0) -> int:
    """Smallest support point s with P(S <= s) >= q. Support starts at ``offset``."""
    c = 0.0
    for i, p in enumerate(pmf):
        c += p
        if c >= q - 1e-12:
            return i + offset
    return len(pmf) - 1 + offset
