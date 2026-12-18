"""Benjamini-Hochberg false discovery rate control."""

from __future__ import annotations


def bh(pvalues: list[float], q: float) -> tuple[list[bool], list[float]]:
    """Return (rejected, q-values) for the BH step-up procedure at level q."""
    m = len(pvalues)
    if m == 0:
        return [], []
    order = sorted(range(m), key=lambda i: pvalues[i])
    qvals = [1.0] * m
    running = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        running = min(running, pvalues[i] * m / rank)
        qvals[i] = min(1.0, running)
    rejected = [qv <= q for qv in qvals]
    return rejected, qvals
