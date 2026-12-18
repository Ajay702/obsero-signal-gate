"""Build the two example weeks the report walks through.

1. An A/A week pair: nothing changed, so every alert is false.
2. A week pair with 8 injected real moves of known size. The moves are written
   to an answer-key file the gate never reads; the gate only sees the export.
"""

from __future__ import annotations

import json
import os
import random
from datetime import date

from .data import ROOT, load_corpus, tracked_cells, truth_rates
from .digest import _numbers, build_digest, check_grounding, render_text
from .export import read_rows, weeks_from_rows, write_export
from .gate import analyse
from .simulate import Injection, inject, plan_injection, sample_week

RESULTS = os.path.join(ROOT, "results")
WEEK_A = date(2026, 11, 30)
WEEK_B = date(2026, 12, 7)
SHOW_SEED = 7
MOVES = (-0.30, 0.30, -0.30, 0.20, -0.20, 0.20, 0.10, -0.10)


def _scatter(run, truth, injected=None) -> list[dict]:
    pts = []
    for r in run.results:
        pts.append({
            "cell": "/".join(r.cell), "base": round(r.week_a.est, 4), "delta": round(r.delta, 4),
            "naive": r.naive_flag, "gate": r.significant, "tested": r.testable,
            "truth": round(sum(truth[r.cell]) / len(truth[r.cell]), 4),
            "injected": (injected or {}).get(r.cell),
        })
    return pts


def pick_watch(cells, truth, injected) -> str:
    """The 'client brand' shown in the abstention example: a mid-visibility brand, not injected."""
    for c in cells:
        th = sum(truth[c]) / 5
        if c not in injected and 0.15 <= th <= 0.35 and c[0] == "accounting":
            return c[2]
    return cells[0][2]


def build(out_dir: str = RESULTS) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    corpus = load_corpus()
    truth = truth_rates(corpus)
    cells = tracked_cells(corpus)

    rng = random.Random(f"aa-{SHOW_SEED}")
    a0, b0 = sample_week(corpus, rng, "A"), sample_week(corpus, rng, "B")
    aa = analyse(a0, b0, cells)

    rng = random.Random(f"moves-{SHOW_SEED}")
    a, b = sample_week(corpus, rng, "A"), sample_week(corpus, rng, "B")
    order = [c for c in cells if 0.15 <= sum(truth[c]) / 5 <= 0.6]
    rng.shuffle(order)
    injected = {}
    for d in MOVES:
        for c in order:
            if c in injected or any(c[:2] == k[:2] for k in injected):
                continue
            q = plan_injection(truth[c], d)
            if q is not None:
                inject(b, Injection(c[0], c[1], c[2], d, q), rng)
                injected[c] = d
                break

    export_path = os.path.join(out_dir, "sample_export.csv")
    n_rows = write_export(export_path, [(WEEK_A, a), (WEEK_B, b)])
    with open(os.path.join(out_dir, "answer_key.json"), "w") as fh:
        json.dump([{"cell": "/".join(c), "true_change": d} for c, d in injected.items()], fh, indent=1)

    # From here on, only the export file is used, exactly as in production.
    rows = read_rows(export_path)
    wa, wb = weeks_from_rows(rows, WEEK_A, WEEK_B)
    run = analyse(wa, wb, cells)
    watch = pick_watch(cells, truth, injected)
    dg = build_digest(run, wa, wb, WEEK_A.isoformat(), WEEK_B.isoformat(), watch=[watch])
    text = render_text(dg)
    problems = check_grounding(dg, text, rows)
    with open(os.path.join(out_dir, "digest.json"), "w") as fh:
        json.dump(dg, fh, indent=1)
    with open(os.path.join(out_dir, "digest.txt"), "w") as fh:
        fh.write(text + "\n")

    naive = [r for r in run.results if r.naive_flag]
    show = {
        "export_rows": n_rows, "watch": watch,
        "aa": {"points": _scatter(aa, truth), "naive": sum(r.naive_flag for r in aa.results),
               "gate": len(aa.significant), "wilson": sum(r.wilson_flag for r in aa.results),
               "tested": aa.tested},
        "moves": {
            "points": _scatter(run, truth, injected),
            "injected": [{"cell": "/".join(c), "delta": d} for c, d in injected.items()],
            "naive": len(naive), "naive_real": sum(r.cell in injected for r in naive),
            "gate": len(run.significant), "gate_real": sum(r.cell in injected for r in run.significant),
            "naive_list": [{"cell": "/".join(r.cell), "a": r.week_a.est, "b": r.week_b.est,
                            "real": injected.get(r.cell)} for r in sorted(naive, key=lambda r: -abs(r.delta))],
            "tested": run.tested,
        },
        "grounding_problems": problems,
        "grounding": {"numbers": sum(len(_numbers(ln)) for ln in text.splitlines()),
                      "row_ids": sum(len(c["rows"]["week_a"]) + len(c["rows"]["week_b"]) for c in dg["changes"]),
                      "cells": len(dg["changes"])},
    }
    with open(os.path.join(out_dir, "showcase.json"), "w") as fh:
        json.dump(show, fh, indent=1)
    return show
