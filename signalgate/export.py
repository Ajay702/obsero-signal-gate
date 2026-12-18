"""Read and write a daily answer export (one row per AI answer).

Columns: row_id, date, market, model, prompt_group, prompt_id, brands, source_run
``brands`` is the ordered, pipe-separated list of brand IDs named in the answer.
This mirrors what a full-data export from a tracking tool contains; the gate
only needs these fields.
"""

from __future__ import annotations

import csv
from datetime import date, timedelta

from .data import Answer
from .simulate import Week

FIELDS = ["row_id", "date", "market", "model", "prompt_group", "prompt_id", "brands", "source_run"]


def write_export(path: str, weeks: list[tuple[date, Week]], market: str = "SG") -> int:
    n = 0
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=FIELDS)
        w.writeheader()
        for start, week in weeks:
            for (group, engine), prompts in sorted(week.items()):
                for qid, answers in sorted(prompts.items()):
                    for a in answers:
                        day = int(a.row_id.split("-", 1)[0][1:]) - 1
                        w.writerow({
                            "row_id": a.row_id, "date": (start + timedelta(days=day)).isoformat(),
                            "market": market, "model": engine, "prompt_group": group,
                            "prompt_id": qid, "brands": "|".join(a.brands), "source_run": a.source,
                        })
                        n += 1
    return n


def read_rows(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def weeks_from_rows(rows: list[dict], start_a: date, start_b: date, days: int = 7) -> tuple[Week, Week]:
    def in_week(d: date, s: date) -> bool:
        return s <= d < s + timedelta(days=days)

    wa: Week = {}
    wb: Week = {}
    for r in rows:
        d = date.fromisoformat(r["date"])
        target = wa if in_week(d, start_a) else wb if in_week(d, start_b) else None
        if target is None:
            continue
        key = (r["prompt_group"], r["model"])
        brands = tuple(x for x in r["brands"].split("|") if x)
        target.setdefault(key, {}).setdefault(r["prompt_id"], []).append(
            Answer(r["row_id"], brands, r.get("source_run", "")))
    return wa, wb
