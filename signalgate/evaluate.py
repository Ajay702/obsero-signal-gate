"""Seeded evaluation on the real 10-run data.

Scenarios (each N week pairs, fixed seed):
  aa        both weeks drawn from the same truth: every alert is false.
  d10/20/30 K tracked cells get an injected true change of 10/20/30 points in week B.
Every metric is reported with a 95% percentile bootstrap interval over week pairs.
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass

from . import estimate as est
from .data import load_corpus, tracked_cells, truth_rates
from .gate import analyse, analyse_positions
from .simulate import Injection, inject, plan_injection, sample_week

SEED = 20261218
METHODS = ("naive", "wilson", "strat_unadj", "gate_exact", "gate")
METHOD_LABELS = {
    "naive": "Naive rule: |change| >= 10 pts",
    "wilson": "Unadjusted Wilson test (pooled, 95%)",
    "strat_unadj": "Stratified exact test, no FDR control (p < 0.05)",
    "gate_exact": "Gate, exact p (no mid-p)",
    "gate": "Gate: stratified mid-p test + filter + BH (q = 0.10)",
}


def band(theta: float) -> str:
    return "under 10%" if theta < 0.10 else ("10-30%" if theta < 0.30 else "30% and up")


def boot_ci(values: list[float], rng: random.Random, reps: int = 1000) -> list[float]:
    n = len(values)
    if n == 0:
        return [0.0, 0.0]
    means = []
    for _ in range(reps):
        means.append(sum(values[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    return [means[int(0.025 * reps)], means[int(0.975 * reps) - 1]]


def boot_ratio_ci(num: list[float], den: list[float], rng: random.Random, reps: int = 1000) -> list[float]:
    n = len(num)
    vals = []
    for _ in range(reps):
        idx = [rng.randrange(n) for _ in range(n)]
        d = sum(den[i] for i in idx)
        vals.append(sum(num[i] for i in idx) / d if d else 0.0)
    vals.sort()
    return [vals[int(0.025 * reps)], vals[int(0.975 * reps) - 1]]


def summary(num: list[float], den: list[float], rng: random.Random) -> dict:
    d = sum(den)
    return {"value": sum(num) / d if d else 0.0, "ci": boot_ratio_ci(num, den, rng)}


@dataclass
class Flags:
    def __init__(self, r, gate_exact_sig: bool):
        self.naive = r.naive_flag
        self.wilson = r.wilson_flag
        self.strat_unadj = r.p < 0.05
        self.gate_exact = gate_exact_sig
        self.gate = r.significant

    def get(self, m: str) -> bool:
        return getattr(self, m)


def _sign_ok(r, delta: float) -> bool:
    return (r.week_b.est - r.week_a.est) * delta > 0


def run_pair(corpus, cells, truth, rng, scenario_delta: float | None, k_inject: int, positions: bool,
             runs_per_day: int = 1):
    a = sample_week(corpus, rng, "A", runs_per_day=runs_per_day)
    b = sample_week(corpus, rng, "B", runs_per_day=runs_per_day)
    injected: dict = {}
    if scenario_delta:
        order = cells[:]
        rng.shuffle(order)
        for c in order:
            if len(injected) == k_inject:
                break
            signs = [s for s in (-1, 1) if plan_injection(truth[c], s * scenario_delta) is not None]
            if not signs:
                continue
            d = rng.choice(signs) * scenario_delta
            inj = Injection(c[0], c[1], c[2], d, plan_injection(truth[c], d))
            inject(b, inj, rng)
            injected[c] = d
    g = analyse(a, b, cells, mid=True)
    gx = analyse(a, b, cells, mid=False)
    exact_sig = {r.cell: r.significant for r in gx.results}

    rec = {m: {"R": 0, "V": 0, "TP": 0} for m in METHODS}
    cov = []  # (cell band, which week, method, covered)
    dcov = []
    for r in g.results:
        f = Flags(r, exact_sig[r.cell])
        true_d = injected.get(r.cell)
        for m in METHODS:
            if f.get(m):
                rec[m]["R"] += 1
                if true_d is not None and _sign_ok(r, true_d):
                    rec[m]["TP"] += 1
                else:
                    rec[m]["V"] += 1
        th = sum(truth[r.cell]) / len(truth[r.cell])
        bd = band(th)
        if not injected or r.cell not in injected:
            for wk, ys, ns, iv in (("A", r.ys_a, r.ns_a, r.week_a), ("B", r.ys_b, r.ns_b, r.week_b)):
                if wk == "B" and injected:
                    continue
                cov.append((bd, "eb", iv.covers(th)))
                cov.append((bd, "wilson", est.wilson_pooled(ys, ns).covers(th)))
                cov.append((bd, "bootstrap", est.bootstrap_interval(ys, ns).covers(th)))
        if true_d is not None:
            wd = est.mover_diff(est.wilson_pooled(r.ys_a, r.ns_a), est.wilson_pooled(r.ys_b, r.ns_b))
            bd_iv = est.bootstrap_diff_interval(r.ys_a, r.ns_a, r.ys_b, r.ns_b)
            dcov.append(("eb", r.diff.covers(true_d)))
            dcov.append(("wilson", wd.covers(true_d)))
            dcov.append(("bootstrap", bd_iv.covers(true_d)))
    by_delta = {}
    for c, d in injected.items():
        r = next(x for x in g.results if x.cell == c)
        f = Flags(r, exact_sig[c])
        by_delta[c] = {m: bool(f.get(m) and _sign_ok(r, d)) for m in METHODS}
    pos = None
    if positions:
        pr = analyse_positions(a, b, cells, rng)
        pos = {"naive": sum(x.naive_flag for x in pr), "gate": sum(x.significant for x in pr),
               "naive_cells": sum(x.avg_a is not None and x.avg_b is not None for x in pr),
               "gate_cells": sum(x.testable for x in pr)}
    return {"rec": rec, "cov": cov, "dcov": dcov, "hits": by_delta, "n_injected": len(injected),
            "tested": g.tested, "cells": len(g.results), "pos": pos}


def run_scenario(corpus, cells, truth, name, delta, pairs, k_inject, seed, positions=False, runs_per_day=1):
    rng = random.Random(f"{seed}-{name}")
    return [run_pair(corpus, cells, truth, rng, delta, k_inject, positions, runs_per_day) for _ in range(pairs)]


def aggregate(scen: dict[str, list[dict]], n_cells: int, seed: int) -> dict:
    rng = random.Random(seed + 1)
    out: dict = {"cells": n_cells, "scenarios": {}}
    for name, runs in scen.items():
        s: dict = {"pairs": len(runs), "methods": {}}
        s["tested_mean"] = sum(r["tested"] for r in runs) / len(runs)
        for m in METHODS:
            R = [r["rec"][m]["R"] for r in runs]
            V = [r["rec"][m]["V"] for r in runs]
            fdp = [v / r if r else 0.0 for v, r in zip(V, R)]
            any_false = [1.0 if v > 0 else 0.0 for v in V]
            ent = {
                "false_per_week": {"value": sum(V) / len(V), "ci": boot_ci(V, rng)},
                "false_per_100": {"value": 100 * sum(V) / (len(V) * n_cells),
                                  "ci": [100 * x / n_cells for x in boot_ci(V, rng)]},
                "fdr": {"value": sum(fdp) / len(fdp), "ci": boot_ci(fdp, rng)},
                "weeks_with_false": {"value": sum(any_false) / len(any_false), "ci": boot_ci(any_false, rng)},
                "alerts_per_week": sum(R) / len(R),
            }
            if name != "aa":
                hits = [sum(h[m] for h in r["hits"].values()) for r in runs]
                inj = [r["n_injected"] for r in runs]
                ent["recall"] = summary(hits, inj, rng)
                TP = [r["rec"][m]["TP"] for r in runs]
                ent["precision"] = summary(TP, R, rng)
            s["methods"][m] = ent
        if name == "aa":
            cov: dict = {}
            for r in runs:
                for bd, meth, ok in r["cov"]:
                    cov.setdefault(meth, {}).setdefault(bd, [0, 0])
                    cov[meth][bd][0] += ok
                    cov[meth][bd][1] += 1
            # bootstrap over week pairs for the overall coverage
            covs = {}
            for meth in cov:
                num = [sum(ok for _, mm, ok in r["cov"] if mm == meth) for r in runs]
                den = [sum(1 for _, mm, _ in r["cov"] if mm == meth) for r in runs]
                covs[meth] = {"overall": summary(num, den, rng),
                              "bands": {bd: v[0] / v[1] for bd, v in cov[meth].items()},
                              "band_n": {bd: v[1] for bd, v in cov[meth].items()}}
            s["coverage"] = covs
            if runs[0]["pos"]:
                pn = [r["pos"]["naive"] for r in runs]
                pg = [r["pos"]["gate"] for r in runs]
                s["position"] = {
                    "naive_per_week": {"value": sum(pn) / len(pn), "ci": boot_ci(pn, rng)},
                    "gate_per_week": {"value": sum(pg) / len(pg), "ci": boot_ci(pg, rng)},
                    "naive_cells": sum(r["pos"]["naive_cells"] for r in runs) / len(runs),
                    "gate_cells": sum(r["pos"]["gate_cells"] for r in runs) / len(runs),
                    "gate_weeks_with_false": sum(1 for x in pg if x) / len(pg),
                }
        else:
            dc = {}
            for meth in ("eb", "wilson", "bootstrap"):
                num = [sum(ok for mm, ok in r["dcov"] if mm == meth) for r in runs]
                den = [sum(1 for mm, _ in r["dcov"] if mm == meth) for r in runs]
                dc[meth] = summary(num, den, rng)
            s["diff_coverage"] = dc
        out["scenarios"][name] = s
    return out


def validate_power(corpus, truth, cells, seed: int, pairs: int = 300, delta: float = 0.20,
                   alpha: float = 0.05) -> list[dict]:
    """Does the runs-needed calculator deliver the promised ~80% power?"""
    from .change import vis_test
    from .power import runs_needed
    from .simulate import counts

    rng = random.Random(f"{seed}-power")
    picks = []
    for lo, hi in ((0.10, 0.20), (0.20, 0.35), (0.35, 0.6)):
        cand = [c for c in cells if lo <= sum(truth[c]) / 5 < hi and plan_injection(truth[c], -delta)]
        cand.sort()
        picks += cand[:2]
    out = []
    for c in picks:
        rates = truth[c]
        need = runs_needed(rates, delta, alpha)
        sign = -1 if plan_injection(rates, -delta) else 1
        hits = 0
        for _ in range(pairs):
            a = sample_week(corpus, rng, "A", runs_per_day=need.runs_per_day, keys=[c[:2]])
            b = sample_week(corpus, rng, "B", runs_per_day=need.runs_per_day, keys=[c[:2]])
            inject(b, Injection(c[0], c[1], c[2], sign * delta, plan_injection(rates, sign * delta)), rng)
            _, ca, na = counts(a, c[:2])
            _, cb, nb = counts(b, c[:2])
            z = [0] * len(na)
            t = vis_test(ca.get(c[2], z), na, cb.get(c[2], z), nb)
            hits += t.p <= alpha
        out.append({"cell": list(c), "theta": sum(rates) / 5, "runs_per_day": need.runs_per_day,
                    "predicted": 0.8, "measured": hits / pairs, "pairs": pairs})
    return out


def main(pairs: int = 500, k_inject: int = 10, out_path: str | None = None, quick: bool = False) -> dict:
    t0 = time.time()
    corpus = load_corpus()
    truth = truth_rates(corpus)
    cells = tracked_cells(corpus)
    scen = {
        "aa": run_scenario(corpus, cells, truth, "aa", None, pairs, 0, SEED, positions=True),
    }
    for d in (0.10, 0.20, 0.30):
        scen[f"d{int(d * 100)}"] = run_scenario(corpus, cells, truth, f"d{int(d * 100)}", d, pairs, k_inject, SEED)
    extra = max(20, pairs // 5)
    for rpd in (2, 3):
        scen[f"d20_r{rpd}"] = run_scenario(corpus, cells, truth, f"d20_r{rpd}", 0.20, extra, k_inject, SEED,
                                           runs_per_day=rpd)
    res = aggregate(scen, len(cells), SEED)
    res["seed"] = SEED
    res["pairs"] = pairs
    res["k_inject"] = k_inject
    res["method_labels"] = METHOD_LABELS
    res["power_check"] = validate_power(corpus, truth, cells, SEED, pairs=60 if quick else 300)
    res["seconds"] = round(time.time() - t0, 1)
    if out_path:
        with open(out_path, "w") as fh:
            json.dump(res, fh, indent=1)
    return res


def print_table(res: dict) -> None:
    aa = res["scenarios"]["aa"]
    print(f"\n{res['cells']} tracked cells, {res['pairs']} week pairs per scenario, seed {res['seed']}")
    print("\nA/A (nothing changed)                          false alerts/week   weeks with any false alert")
    for m in METHODS:
        e = aa["methods"][m]
        f, w = e["false_per_week"], e["weeks_with_false"]
        print(f"  {METHOD_LABELS[m][:46]:46s} {f['value']:7.2f} [{f['ci'][0]:.2f}, {f['ci'][1]:.2f}]"
              f"   {100 * w['value']:5.1f}%")
    print("\nInjected moves                                  recall           precision        FDR")
    for name in ("d10", "d20", "d30", "d20_r2", "d20_r3"):
        print(f" {name} ({res['scenarios'][name]['pairs']} pairs), {res['k_inject']} moves per week")
        for m in METHODS:
            e = res["scenarios"][name]["methods"][m]
            print(f"  {METHOD_LABELS[m][:46]:46s} {100 * e['recall']['value']:5.1f}%"
                  f"  {100 * e['precision']['value']:6.1f}%   {100 * e['fdr']['value']:5.1f}%")
    print("\n95% interval coverage of the 10-run truth (target 95%)")
    for meth, v in aa["coverage"].items():
        o = v["overall"]
        bands = "  ".join(f"{k}: {100 * x:.1f}%" for k, x in sorted(v["bands"].items()))
        print(f"  {meth:10s} {100 * o['value']:5.1f}% [{100 * o['ci'][0]:.1f}, {100 * o['ci'][1]:.1f}]   {bands}")
    p = aa.get("position")
    if p:
        print(f"\nAverage position, A/A: naive 'moved >= 1 place' {p['naive_per_week']['value']:.1f}/week;"
              f" gate {p['gate_per_week']['value']:.2f}/week")
    print("\nRuns-needed calculator check (20-pt move, alpha 0.05, promised 80% power)")
    for x in res["power_check"]:
        print(f"  theta {100 * x['theta']:4.0f}%  {x['runs_per_day']} runs/day  measured power {100 * x['measured']:.0f}%")
