"""Simulate customer weeks the way usage-metered tracking produces them.

One tracked prompt is run once per model per day. A simulated day draws one of
that prompt's 10 real runs (with replacement), keeping the whole answer so all
brands named in it stay together. A week is 7 such days for every prompt.

Effect injection gives week B a known true change for a target cell:
* thinning: each answer naming the brand drops it with probability q, so the
  true visibility moves by -q * theta;
* boosting: each answer not naming it gains it (at a random position) with
  probability q, so the true visibility moves by +q * (1 - theta).
"""

from __future__ import annotations

import random
from dataclasses import dataclass

from .data import Answer, Corpus

Week = dict[tuple[str, str], dict[str, list[Answer]]]


def sample_week(corpus: Corpus, rng: random.Random, label: str = "A", days: int = 7,
                runs_per_day: int = 1, keys=None) -> Week:
    week: Week = {}
    for key in keys or corpus.groups():
        eng = key[1][:2]
        prompts = {}
        for qid in corpus.prompts(key):
            runs = corpus.runs[key][qid]
            out = []
            for d in range(days):
                for k in range(runs_per_day):
                    src = rng.choice(runs)
                    rid = f"{label}{d + 1}-{qid}-{eng}" + (f".{k + 1}" if runs_per_day > 1 else "")
                    out.append(Answer(row_id=rid, brands=src.brands, source=src.source))
            prompts[qid] = out
        week[key] = prompts
    return week


@dataclass(frozen=True)
class Injection:
    group: str
    engine: str
    brand: str
    delta: float      # true change in visibility, -1..1 (fraction, not points)
    q: float          # per-answer removal/insertion probability


def plan_injection(truth: list[float], delta: float) -> float | None:
    """Return q giving true change ``delta`` for a cell with per-prompt truth, or None."""
    theta = sum(truth) / len(truth)
    if delta < 0:
        q = -delta / theta if theta > 0 else 2.0
    else:
        q = delta / (1 - theta) if theta < 1 else 2.0
    return q if 0 < q <= 1 else None


def inject(week: Week, inj: Injection, rng: random.Random) -> None:
    key = (inj.group, inj.engine)
    for qid, answers in week[key].items():
        new = []
        for a in answers:
            b = a.brands
            if inj.delta < 0 and inj.brand in b and rng.random() < inj.q:
                b = tuple(x for x in b if x != inj.brand)
            elif inj.delta > 0 and inj.brand not in b and rng.random() < inj.q:
                pos = rng.randint(0, len(b))
                b = b[:pos] + (inj.brand,) + b[pos:]
            new.append(Answer(a.row_id, b, a.source) if b is not a.brands else a)
        week[key][qid] = new


def counts(week: Week, key: tuple[str, str]) -> tuple[list[str], dict[str, list[int]], list[int]]:
    """Per-prompt mention counts for every brand seen in one group x engine week."""
    prompts = sorted(week[key])
    ns = [len(week[key][p]) for p in prompts]
    out: dict[str, list[int]] = {}
    for i, p in enumerate(prompts):
        for a in week[key][p]:
            for b in a.brands:
                out.setdefault(b, [0] * len(prompts))[i] += 1
    return prompts, out, ns


def positions(week: Week, key: tuple[str, str], brand: str) -> list[list[int]]:
    """1-based positions of ``brand`` per prompt (only answers that name it)."""
    res = []
    for p in sorted(week[key]):
        res.append([a.brands.index(brand) + 1 for a in week[key][p] if brand in a.brands])
    return res
