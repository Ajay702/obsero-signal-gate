"""Command line: python3 -m signalgate {eval,digest,showcase,report}."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date

from .data import ROOT


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="signalgate", description="Calibrated change detection for AI visibility.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("eval", help="seeded evaluation on the 10-run dataset")
    e.add_argument("--pairs", type=int, default=500)
    e.add_argument("--quick", action="store_true", help="40 pairs, for a fast smoke run")
    e.add_argument("--out", default=os.path.join(ROOT, "results", "eval.json"))

    d = sub.add_parser("digest", help="run the gate on an answer export")
    d.add_argument("--export", required=True)
    d.add_argument("--week-a", required=True, help="start date of the earlier week, YYYY-MM-DD")
    d.add_argument("--week-b", required=True, help="start date of the later week, YYYY-MM-DD")
    d.add_argument("--q", type=float, default=0.10, help="false discovery rate level")
    d.add_argument("--min-visibility", type=float, default=0.05,
                   help="track cells whose two-week visibility is at least this")
    d.add_argument("--watch", action="append", default=[], help="brand ID to report even when not called")
    d.add_argument("--json", help="write digest JSON here")

    sub.add_parser("showcase", help="rebuild the example weeks used by the report")
    sub.add_parser("report", help="rebuild site/index.html from results/")

    a = ap.parse_args(argv)
    if a.cmd == "eval":
        from .evaluate import main as run, print_table
        out = a.out
        if a.quick:
            out = os.path.join(ROOT, "results", "eval_quick.json")
        res = run(pairs=40 if a.quick else a.pairs, out_path=out, quick=a.quick)
        print_table(res)
        print(f"\nwrote {out} in {res['seconds']} s")
    elif a.cmd == "digest":
        from .digest import build_digest, check_grounding, render_text
        from .export import read_rows, weeks_from_rows
        from .gate import analyse
        from .simulate import counts

        rows = read_rows(a.export)
        wa, wb = weeks_from_rows(rows, date.fromisoformat(a.week_a), date.fromisoformat(a.week_b))
        cells = []
        for key in sorted(set(wa) & set(wb)):
            _, ca, na = counts(wa, key)
            _, cb, nb = counts(wb, key)
            for brand in sorted(set(ca) | set(cb)):
                k = sum(ca.get(brand, [])) + sum(cb.get(brand, []))
                if k / (sum(na) + sum(nb)) >= a.min_visibility or brand in a.watch:
                    cells.append((key[0], key[1], brand))
        run = analyse(wa, wb, cells, q=a.q)
        dg = build_digest(run, wa, wb, a.week_a, a.week_b, watch=a.watch)
        text = render_text(dg)
        problems = check_grounding(dg, text, rows)
        print(text)
        print("\nGrounding check:", "passed" if not problems else f"FAILED ({len(problems)})")
        for p in problems:
            print("  ", p)
        if a.json:
            with open(a.json, "w") as fh:
                json.dump(dg, fh, indent=1)
        return 1 if problems else 0
    elif a.cmd == "showcase":
        from .showcase import build
        s = build()
        m = s["moves"]
        print(f"A/A week: naive rule {s['aa']['naive']} alerts, gate {s['aa']['gate']}")
        print(f"Week with {len(m['injected'])} real moves: naive {m['naive']} alerts ({m['naive_real']} real), "
              f"gate {m['gate']} ({m['gate_real']} real)")
        print("grounding problems:", s["grounding_problems"] or "none")
    elif a.cmd == "report":
        from .report import build as build_report
        path = build_report()
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
