"""Turn a gate run into the digest an agent (or a person) reads, and check it.

The digest JSON holds only changes that survived FDR control, each with the
export row IDs behind it. The text is rendered by a fixed template, and
``check_grounding`` re-derives every number in the text from the JSON and every
JSON count from the export rows. A number with no source fails the check.
"""

from __future__ import annotations

import re

from .data import ENGINE_LABELS, GROUP_LABELS
from .gate import CellResult, GateRun
from .simulate import Week


def pct(x: float) -> int:
    return int(round(100 * x))


def _qfmt(q: float) -> str:
    return "<0.001" if q < 0.001 else f"{q:.3f}"


def _rows(week: Week, key, brand: str) -> tuple[list[str], list[str]]:
    all_ids, hit = [], []
    for qid in sorted(week[key]):
        for a in week[key][qid]:
            all_ids.append(a.row_id)
            if brand in a.brands:
                hit.append(a.row_id)
    return all_ids, hit


def _entry(r: CellResult, week_a: Week, week_b: Week) -> dict:
    g, e, b = r.cell
    all_a, hit_a = _rows(week_a, (g, e), b)
    all_b, hit_b = _rows(week_b, (g, e), b)
    d = {
        "a": pct(r.week_a.est), "b": pct(r.week_b.est), "delta": pct(r.week_b.est) - pct(r.week_a.est),
        "lo": pct(r.diff.lo), "hi": pct(r.diff.hi), "q": _qfmt(r.q),
        "mentions_a": len(hit_a), "answers_a": len(all_a), "mentions_b": len(hit_b), "answers_b": len(all_b),
    }
    return {
        "cell": {"group": g, "engine": e, "brand": b},
        "label": f"{ENGINE_LABELS[e]} · {GROUP_LABELS[g]} · {b}",
        "visibility_a": {"est": r.week_a.est, "lo": r.week_a.lo, "hi": r.week_a.hi},
        "visibility_b": {"est": r.week_b.est, "lo": r.week_b.lo, "hi": r.week_b.hi},
        "change": {"est": r.delta, "lo": r.diff.lo, "hi": r.diff.hi},
        "p": r.p, "q": r.q,
        "display": d,
        "rows": {"week_a": all_a, "week_b": all_b, "mentioned_a": hit_a, "mentioned_b": hit_b},
    }


def build_digest(run: GateRun, week_a: Week, week_b: Week, start_a: str, start_b: str,
                 watch: list[str] | None = None) -> dict:
    changes = sorted(run.significant, key=lambda r: (r.q, -abs(r.delta)))
    held = []
    for r in run.results:
        if watch and r.cell[2] in watch and not r.significant:
            n = r.needed
            held.append({
                "cell": {"group": r.cell[0], "engine": r.cell[1], "brand": r.cell[2]},
                "label": f"{ENGINE_LABELS[r.cell[1]]} · {GROUP_LABELS[r.cell[0]]} · {r.cell[2]}",
                "tested": r.testable,
                "display": {"a": pct(r.week_a.est), "b": pct(r.week_b.est),
                            "delta": pct(r.week_b.est) - pct(r.week_a.est),
                            "delta_target": pct(n.delta), "runs_per_day": n.runs_per_day,
                            "prompts_needed": n.prompts_needed},
            })
    return {
        "week_a_start": start_a, "week_b_start": start_b,
        "q_level": run.q_level,
        "display": {"changes": len(changes), "cells": len(run.results), "tested": run.tested,
                    "q_pct": pct(run.q_level)},
        "changes": [_entry(r, week_a, week_b) for r in changes],
        "not_enough_data": held,
    }


def render_text(dg: dict) -> str:
    h = dg["display"]
    lines = [
        f"Week starting {dg['week_b_start']} compared with week starting {dg['week_a_start']}.",
        f"{h['changes']} changes passed the noise check out of {h['cells']} tracked cells "
        f"({h['tested']} had enough data to test; false discovery rate held at {h['q_pct']}%).",
        "",
    ]
    for c in dg["changes"]:
        d = c["display"]
        verb = "rose" if d["delta"] > 0 else "fell"
        sign = "+" if d["delta"] > 0 else ""
        lines.append(
            f"- {c['label']}: visibility {verb} from {d['a']}% to {d['b']}% "
            f"({sign}{d['delta']} pts, 95% CI {d['lo']} to {d['hi']} pts, q {d['q']}). "
            f"Named in {d['mentions_a']} of {d['answers_a']} answers last week and "
            f"{d['mentions_b']} of {d['answers_b']} this week."
        )
    if dg["not_enough_data"]:
        lines += ["", "Watched, but not enough data to call:"]
        for w in dg["not_enough_data"]:
            d = w["display"]
            lines.append(
                f"- {w['label']}: {d['a']}% then {d['b']}% ({'+' if d['delta'] > 0 else ''}{d['delta']} pts), "
                f"within noise. To detect a {d['delta_target']}-pt move, "
                f"run each prompt {d['runs_per_day']} times a day or track {d['prompts_needed']} prompts."
            )
    return "\n".join(lines)


_NUM = re.compile(r"(?<![\w.])[-+<]?\d+(?:\.\d+)?")


def _numbers(line: str) -> list[str]:
    line = re.sub(r"brand_\d+", "", line)
    line = re.sub(r"\d{4}-\d{2}-\d{2}", "", line)
    line = line.replace("95% CI", "")
    return [m.group(0).lstrip("+") for m in _NUM.finditer(line)]


def check_grounding(dg: dict, text: str, export_rows: list[dict]) -> list[str]:
    """Return a list of problems; an empty list means every number is sourced."""
    problems: list[str] = []
    by_id = {r["row_id"]: r for r in export_rows}

    allowed_header = {str(v) for v in dg["display"].values()}
    entries = {c["label"]: c for c in dg["changes"]}
    held = {w["label"]: w for w in dg["not_enough_data"]}
    for line in text.splitlines():
        if not line.strip():
            continue
        for ds in re.findall(r"\d{4}-\d{2}-\d{2}", line):
            if ds not in (dg["week_a_start"], dg["week_b_start"]):
                problems.append(f"date {ds} not in digest: {line[:60]}")
        label = next((lb for lb in list(entries) + list(held) if line.startswith(f"- {lb}:")), None)
        if label:
            src = (entries.get(label) or held[label])["display"]
            allowed = {str(v) for v in src.values()}
        else:
            allowed = allowed_header
        for num in _numbers(line):
            if num not in allowed:
                problems.append(f"number {num} has no source: {line[:70]}")

    # Every displayed count and rate must be re-derivable from the export rows.
    for c in dg["changes"]:
        d, rows, brand = c["display"], c["rows"], c["cell"]["brand"]
        for wk in ("a", "b"):
            ids = rows[f"week_{wk}"]
            missing = [i for i in ids if i not in by_id]
            if missing:
                problems.append(f"{c['label']}: {len(missing)} row IDs not in export")
                continue
            hits = [i for i in ids if brand in by_id[i]["brands"].split("|")]
            if sorted(hits) != sorted(rows[f"mentioned_{wk}"]):
                problems.append(f"{c['label']}: mentioned rows in week {wk} do not match export")
            if len(hits) != d[f"mentions_{wk}"] or len(ids) != d[f"answers_{wk}"]:
                problems.append(f"{c['label']}: counts in week {wk} do not match export")
            # Equal runs per prompt, so pooled share = mean of per-prompt rates.
            if pct(len(hits) / len(ids)) != d[wk]:
                problems.append(f"{c['label']}: visibility in week {wk} not derivable from rows")
        if d["delta"] != d["b"] - d["a"]:
            problems.append(f"{c['label']}: change is not b - a")
    return problems
