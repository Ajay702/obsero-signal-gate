"""Render site/index.html from results/*.json. No network, no JS framework."""

from __future__ import annotations

import json
import os
from html import escape

from .data import ENGINE_LABELS, GROUP_LABELS, ROOT

RESULTS = os.path.join(ROOT, "results")
SITE = os.path.join(ROOT, "site")

INK = "#17191e"
MUTED = "#5d6370"
FAINT = "#c3c6cc"
LINE = "#e4e2dd"
ACCENT = "#0d6b62"
WARN = "#b3472f"


def _load(name: str) -> dict:
    with open(os.path.join(RESULTS, name)) as fh:
        return json.load(fh)


def _pct(x: float, d: int = 0) -> str:
    return f"{100 * x:.{d}f}%"


def _ci(e: dict, scale: float = 100, d: int = 0, unit: str = "%") -> str:
    lo, hi = e["ci"]
    return f"{scale * lo:.{d}f}–{scale * hi:.{d}f}{unit}"


def _label(cell: str) -> str:
    g, e, b = cell.split("/")
    return f"{ENGINE_LABELS[e]} · {GROUP_LABELS[g]} · {b}"


# ------------------------------------------------------------------ chart


def scatter(points: list[dict], moves: bool, w: int = 600, h: int = 330) -> str:
    left, right, top, bottom = 48, 12, 14, 36
    pw, ph = w - left - right, h - top - bottom
    xmax, ymin, ymax = 0.8, -0.5, 0.5

    def X(v):
        return left + min(v, xmax) / xmax * pw

    def Y(v):
        return top + (ymax - max(ymin, min(ymax, v))) / (ymax - ymin) * ph

    s = [f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Change against last week\'s visibility">']
    for t in (-0.4, -0.2, 0, 0.2, 0.4):
        s.append(f'<line x1="{left}" x2="{w - right}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{LINE}" '
                 f'stroke-width="{1.4 if t == 0 else 1}"/>')
        s.append(f'<text x="{left - 8}" y="{Y(t) + 4:.1f}" text-anchor="end" class="ax">'
                 f'{"+" if t > 0 else ""}{int(t * 100)}</text>')
    for t in (0, 0.2, 0.4, 0.6, 0.8):
        s.append(f'<text x="{X(t):.1f}" y="{h - 14}" text-anchor="middle" class="ax">{int(t * 100)}%</text>')
    for t in (-0.1, 0.1):
        s.append(f'<line x1="{left}" x2="{w - right}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="{WARN}" '
                 f'stroke-dasharray="4 4" stroke-width="1"/>')
    s.append(f'<text x="{w - right}" y="{Y(0.1) - 6:.1f}" text-anchor="end" class="ax" fill="{WARN}">±10 pt rule</text>')
    s.append(f'<text x="{left - 36}" y="{top + ph / 2}" class="ax" transform="rotate(-90 {left - 36} {top + ph / 2})" '
             f'text-anchor="middle">change, pts</text>')
    s.append(f'<text x="{left + pw / 2}" y="{h - 1}" class="ax" text-anchor="middle">visibility last week</text>')
    pts = sorted(points, key=lambda p: (p["gate"], p["injected"] is not None, p["naive"]))
    for p in pts:
        x, y = X(p["base"]), Y(p["delta"])
        if p["gate"]:
            s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.6" fill="{ACCENT}"/>')
        elif p["naive"]:
            s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.2" fill="{WARN}" fill-opacity=".75"/>')
        else:
            s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.6" fill="{FAINT}"/>')
        if moves and p["injected"] is not None:
            s.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="none" stroke="{INK}" stroke-width="1.3"/>')
    s.append("</svg>")
    return "".join(s)


def legend(moves: bool) -> str:
    items = [(f'<span class="dot" style="background:{FAINT}"></span>', "no alert"),
             (f'<span class="dot" style="background:{WARN}"></span>', "flagged by ±10 pt rule only"),
             (f'<span class="dot" style="background:{ACCENT}"></span>', "passed the gate")]
    if moves:
        items.append(('<span class="ring"></span>', "real injected move"))
    return '<div class="legend">' + "".join(f"<span>{a}{escape(b)}</span>" for a, b in items) + "</div>"


# ------------------------------------------------------------------ page


CSS = """
@font-face{font-family:Plex;src:url(fonts/ibm-plex-sans-latin-400-normal.woff2) format('woff2');font-weight:400}
@font-face{font-family:Plex;src:url(fonts/ibm-plex-sans-latin-500-normal.woff2) format('woff2');font-weight:500}
@font-face{font-family:Plex;src:url(fonts/ibm-plex-sans-latin-600-normal.woff2) format('woff2');font-weight:600}
@font-face{font-family:PlexMono;src:url(fonts/ibm-plex-mono-latin-400-normal.woff2) format('woff2');font-weight:400}
*{box-sizing:border-box}
html{background:#fbfaf8}
body{margin:0;font-family:Plex,system-ui,sans-serif;color:%(ink)s;font-size:15px;line-height:1.55;-webkit-font-smoothing:antialiased}
a{color:%(accent)s;text-decoration:none}a:hover{text-decoration:underline}
a:focus-visible{outline:2px solid %(accent)s;outline-offset:2px}
.wrap{max-width:1060px;margin:0 auto;padding:0 32px}
header.top{border-bottom:1px solid %(line)s;background:#fff}
header.top .wrap{display:flex;justify-content:space-between;align-items:center;height:52px;font-size:14px;color:%(muted)s}
header.top b{color:%(ink)s;font-weight:600}
section{padding:56px 0;border-bottom:1px solid %(line)s}
section:last-of-type{border-bottom:0}
h1{font-size:34px;line-height:1.2;font-weight:600;letter-spacing:-.01em;margin:0 0 16px;max-width:820px}
h2{font-size:22px;line-height:1.3;font-weight:600;margin:0 0 6px}
h3{font-size:15px;font-weight:600;margin:0 0 8px}
p{margin:0 0 12px}
.lede{font-size:17px;color:#3b3f48;max-width:760px}
.sub{color:%(muted)s;max-width:760px;margin-bottom:28px}
.step{font-size:14px;color:%(muted)s;margin-bottom:6px}
.cards{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin-top:32px}
.card{background:#fff;border:1px solid %(line)s;border-radius:8px;padding:20px 22px}
.big{font-size:34px;font-weight:600;line-height:1.1;margin-bottom:6px}
.card .note{font-size:14px;color:%(muted)s}
.grid2{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr);gap:28px;align-items:start}
.grid2e{display:grid;grid-template-columns:1fr 1fr;gap:20px;align-items:start}
.panel{background:#fff;border:1px solid %(line)s;border-radius:8px;padding:18px 20px}
.ax{font-size:11px;fill:%(muted)s;font-family:Plex,system-ui,sans-serif}
.legend{display:flex;flex-wrap:wrap;gap:16px;font-size:13px;color:%(muted)s;margin-top:8px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.dot{width:9px;height:9px;border-radius:50%%;display:inline-block}
.ring{width:12px;height:12px;border-radius:50%%;border:1.3px solid %(ink)s;display:inline-block}
.kv{display:flex;justify-content:space-between;border-top:1px solid %(line)s;padding:9px 0;font-size:14px}
.kv:first-of-type{border-top:0}
.kv b{font-weight:600}
table{width:100%%;border-collapse:collapse;font-size:14px}
th{font-size:11px;font-weight:500;text-transform:uppercase;letter-spacing:.04em;color:%(muted)s;text-align:left;padding:8px 10px;border-bottom:1px solid %(line)s}
td{padding:9px 10px;border-bottom:1px solid %(line)s;vertical-align:top}
tr:last-child td{border-bottom:0}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
tr.us td{font-weight:500}
tr.us td:first-child{box-shadow:inset 2px 0 0 %(accent)s}
.ci{color:%(muted)s;font-size:12px;display:block;font-weight:400}
.tag{font-size:12px;padding:1px 7px;border-radius:4px;border:1px solid %(line)s;color:%(muted)s;white-space:nowrap}
.tag.real{border-color:%(accent)s;color:%(accent)s}
.tag.noise{border-color:#e7c9c0;color:%(warn)s}
.list{font-size:14px}
.list .row{display:flex;justify-content:space-between;gap:12px;padding:7px 0;border-top:1px solid %(line)s}
.list .row:first-child{border-top:0}
.list .mono{font-family:PlexMono,ui-monospace,monospace;font-size:13px}
.more{font-size:13px;color:%(muted)s;padding-top:8px}
pre{font-family:PlexMono,ui-monospace,monospace;font-size:12.5px;line-height:1.55;background:#fff;border:1px solid %(line)s;border-radius:8px;padding:16px 18px;margin:0;white-space:pre-wrap;overflow:hidden}
.digest p{font-size:14px;margin:0 0 10px}
.digest .h{color:%(muted)s}
.ok{display:flex;align-items:center;gap:8px;font-size:14px;color:%(accent)s;margin-top:12px}
ol.how{padding-left:20px;margin:0}ol.how li{margin-bottom:10px}
ul.limits{padding-left:18px;margin:0}ul.limits li{margin-bottom:8px}
footer{padding:28px 0 48px;font-size:13px;color:%(muted)s}
.colhead{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:6px}
.colhead span{font-size:14px;color:%(muted)s}
""" % {"ink": INK, "muted": MUTED, "line": LINE, "accent": ACCENT, "warn": WARN}

CHECK = ('<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
         'stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/></svg>')


def _bar(real: int, total: int) -> str:
    noise = total - real
    w = 100 * real / total if total else 0
    return (f'<div style="display:flex;height:10px;border-radius:3px;overflow:hidden;background:#eee;margin:8px 0 8px">'
            f'<div style="width:{w:.1f}%;background:{ACCENT}"></div>'
            f'<div style="flex:1;background:{WARN};opacity:{0.75 if noise else 0}"></div></div>'
            f'<div style="display:flex;justify-content:space-between;font-size:14px">'
            f'<span style="color:{ACCENT}">{real} real</span>'
            f'<span style="color:{WARN if noise else MUTED}">{noise} noise</span></div>')


def _gate_rows(items: list[dict]) -> str:
    out = []
    for it in items:
        g, e, b = it["cell"].split("/")
        a, bb = round(100 * it["a"]), round(100 * it["b"])
        tr = it.get("real")
        truth = f'true {"+" if tr > 0 else ""}{round(100 * tr)}' if tr is not None else "noise"
        out.append(f'<div class="row"><span>{b} <span style="color:{MUTED}">· {ENGINE_LABELS[e]}, '
                   f'{GROUP_LABELS[g].lower()}</span></span><span class="mono">{a}→{bb}%</span>'
                   f'<span style="color:{MUTED};font-size:13px;min-width:56px;text-align:right">{truth}</span></div>')
    return "".join(out)


def _alert_list(items: list[dict], kind: str, limit: int) -> str:
    rows = []
    for it in items[:limit]:
        a, b = it["a"], it["b"]
        d = round(100 * b) - round(100 * a)
        real = it.get("real") is not None
        tag = '<span class="tag real">real move</span>' if real else '<span class="tag noise">noise</span>'
        rows.append(f'<div class="row"><span>{escape(_label(it["cell"]))}</span>'
                    f'<span class="mono">{round(100 * a)}→{round(100 * b)}% '
                    f'({"+" if d > 0 else ""}{d})</span>{tag}</div>')
    more = f'<div class="more">and {len(items) - limit} more</div>' if len(items) > limit else ""
    return f'<div class="list">{"".join(rows)}</div>{more}'


def _compact_json(obj: dict) -> str:
    inner = ",\n".join(f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in obj.items())
    return "{\n" + inner + "\n}"


def build() -> str:
    ev = _load("eval.json")
    sh = _load("showcase.json")
    dg = _load("digest.json")
    with open(os.path.join(RESULTS, "digest.txt")) as fh:
        digest_text = fh.read().strip()

    aa = ev["scenarios"]["aa"]
    M = aa["methods"]
    d10, d20, d30 = (ev["scenarios"][k]["methods"] for k in ("d10", "d20", "d30"))
    naive_week = M["naive"]["false_per_week"]["value"]
    gate_week = M["gate"]["false_per_week"]["value"]
    r30 = d30["gate"]["recall"]["value"]
    p30 = d30["gate"]["precision"]["value"]
    cells = ev["cells"]
    pairs = ev["pairs"]

    mv = sh["moves"]
    injected = {x["cell"]: x["delta"] for x in mv["injected"]}
    gate_items = []
    for c in dg["changes"]:
        cell = f'{c["cell"]["group"]}/{c["cell"]["engine"]}/{c["cell"]["brand"]}'
        gate_items.append({"cell": cell, "a": c["visibility_a"]["est"], "b": c["visibility_b"]["est"],
                           "real": injected.get(cell)})
    missed = [c for c in injected if c not in {g["cell"] for g in gate_items}]

    # ---------------- hero
    hero = f"""
<section><div class="wrap">
  <div class="step">Unofficial demo for Obsero, built from public data</div>
  <h1>Most week-over-week AI visibility moves are noise. This gate reports only the real ones.</h1>
  <p class="lede">AI answers change from run to run. With one run per prompt per day, a brand's visibility can
  swing more than 10 points in a week where nothing changed. Signal gate sits between the daily export and the
  weekly digest: it tests every brand, prompt group and model, keeps false alarms under control across all of
  them, and says plainly when there is not enough data yet.</p>
  <div class="cards">
    <div class="card"><div class="big">{naive_week:.0f}</div>
      <div class="note">false alarms a week from a “moved 10 points” rule, across {cells} tracked cells where nothing changed</div></div>
    <div class="card"><div class="big">{gate_week:.2f}</div>
      <div class="note">false alarms a week through the gate, same weeks (95% CI {_ci(M["gate"]["false_per_week"], 1, 2, "")})</div></div>
    <div class="card"><div class="big">{_pct(r30)}</div>
      <div class="note">of real 30-point moves caught, and {_pct(p30)} of its alerts are real. 20-point moves need more runs (below).</div></div>
  </div>
  <p class="sub" style="margin:18px 0 0">Measured on {pairs} simulated week pairs per scenario, drawn from 1,100 real ChatGPT and
  Perplexity answers (55 questions, each asked 10 times). Brand names are replaced with IDs.</p>
</div></section>"""

    # ---------------- A/A
    aa_s = sh["aa"]
    sec1 = f"""
<section><div class="wrap">
  <div class="step">1 · The problem</div>
  <h2>In a week where nothing changed, the 10-point rule fires {aa_s["naive"]} times</h2>
  <p class="sub">Both weeks are drawn from the same answers, so every alert is false. Each dot is one brand in one
  prompt group on one model.</p>
  <div class="grid2">
    <div class="panel">{scatter(aa_s["points"], False)}{legend(False)}</div>
    <div>
      <div class="panel">
        <div class="kv"><span>Tracked cells</span><b>{len(aa_s["points"])}</b></div>
        <div class="kv"><span>Alerts from the ±10 pt rule</span><b style="color:{WARN}">{aa_s["naive"]}</b></div>
        <div class="kv"><span>Alerts from a plain Wilson test</span><b>{aa_s["wilson"]}</b></div>
        <div class="kv"><span>Alerts through the gate</span><b style="color:{ACCENT}">{aa_s["gate"]}</b></div>
      </div>
      <p style="margin-top:16px;font-size:14px;color:{MUTED}">Why: a week is 35 answers per prompt group
      (5 prompts × 7 days). For a brand at 30% visibility, the week-over-week change has a standard error of about
      11 points from sampling alone. Over hundreds of cells, dozens cross any fixed line by chance.</p>
    </div>
  </div>
</div></section>"""

    # ---------------- injected week
    sec2 = f"""
<section><div class="wrap">
  <div class="step">2 · The fix working</div>
  <h2>With {len(injected)} real moves hidden in a week, the gate reports {mv["gate"]}, all real</h2>
  <p class="sub">Week B has {len(injected)} injected moves of known size (10 to 30 points, ringed). The gate reads only
  the export file; the answer key is kept separate.</p>
  <div class="grid2">
    <div class="panel">{scatter(mv["points"], True)}{legend(True)}</div>
    <div>
      <div class="panel" style="margin-bottom:14px">
        <div class="colhead"><h3>±10 pt rule</h3><span>{mv["naive"]} alerts</span></div>
        {_bar(mv["naive_real"], mv["naive"])}
      </div>
      <div class="panel">
        <div class="colhead"><h3>Gate</h3><span>{mv["gate"]} alerts, {mv["gate_real"]} real, {mv["gate"] - mv["gate_real"]} noise</span></div>
        <div class="list" style="margin-top:4px">{_gate_rows(gate_items)}</div>
        <div class="more">Missed {len(missed)}: moves of {", ".join(sorted({f"{abs(round(100 * injected[c]))}" for c in missed}))} points,
        too small for 35 answers a week to resolve.</div>
      </div>
    </div>
  </div>
</div></section>"""

    # ---------------- digest
    ch0 = dg["changes"][0]
    snippet = {
        "cell": ch0["cell"],
        "visibility_a": {k: round(v, 3) for k, v in ch0["visibility_a"].items()},
        "visibility_b": {k: round(v, 3) for k, v in ch0["visibility_b"].items()},
        "change": {k: round(v, 3) for k, v in ch0["change"].items()},
        "p": float(f'{ch0["p"]:.2g}'), "q": round(ch0["q"], 4),
        "rows.mentioned_a": ch0["rows"]["mentioned_a"][:3] + ["…"],
        "rows.mentioned_b": ch0["rows"]["mentioned_b"][:3] + ["…"],
    }
    lines = digest_text.splitlines()
    paras = []
    shown = 0
    n_changes = sum(1 for ln in lines if ln.startswith("- ") and "visibility" in ln)
    for ln in lines:
        if not ln.strip():
            continue
        if ln.startswith("- ") and "visibility" in ln:
            shown += 1
            if shown > 3:
                if shown == n_changes:
                    paras.append(f'<p class="h">… and {n_changes - 3} more in the same form.</p>')
                continue
        cls = ' class="h"' if not ln.startswith("- ") else ""
        paras.append(f"<p{cls}>{escape(ln[2:] if ln.startswith('- ') else ln)}</p>")
    sec3 = f"""
<section><div class="wrap">
  <div class="step">3 · The result</div>
  <h2>The digest agent gets only the changes that survived, each traced to export rows</h2>
  <p class="sub">The text is written from the JSON by a fixed template. A checker re-derives every number in it
  from the JSON, and every count in the JSON from the export rows by ID. A number with no source fails the build.</p>
  <div class="grid2e">
    <div class="panel digest">{"".join(paras)}
      <div class="ok">{CHECK}<span>Grounding check passed: {sh["export_rows"]:,} export rows, 0 unsourced numbers</span></div>
    </div>
    <div><pre>{escape(_compact_json(snippet))}</pre>
      <div class="panel" style="margin-top:14px">
        <div class="kv"><span>Numbers in the text traced to the JSON</span><b>{sh["grounding"]["numbers"]} of {sh["grounding"]["numbers"]}</b></div>
        <div class="kv"><span>Row IDs looked up in the export</span><b>{sh["grounding"]["row_ids"]:,}</b></div>
        <div class="kv"><span>Counts and rates re-derived from rows</span><b>{sh["grounding"]["cells"]} of {sh["grounding"]["cells"]} match</b></div>
      </div></div>
  </div>
</div></section>"""

    # ---------------- abstain + runs
    sc = ev["scenarios"]
    runs_rows = []
    for name, label in (("d20", "1 run a day"), ("d20_r2", "2 runs a day"), ("d20_r3", "3 runs a day")):
        g = sc[name]["methods"]["gate"]
        runs_rows.append(f'<tr><td>{label}</td><td class="n">{_pct(g["recall"]["value"])}'
                         f'<span class="ci">{_ci(g["recall"])}</span></td>'
                         f'<td class="n">{_pct(g["precision"]["value"])}</td>'
                         f'<td class="n">{sc[name]["pairs"]}</td></tr>')
    pc = sorted(ev["power_check"], key=lambda x: x["theta"])
    held = dg["not_enough_data"][0] if dg["not_enough_data"] else None
    held_html = ""
    if held:
        hd = held["display"]
        held_html = f"""<div class="panel" style="margin-bottom:14px">
      <h3>{escape(held["label"])}</h3>
      <p style="font-size:14px">{hd["a"]}% last week, {hd["b"]}% this week ({"+" if hd["delta"] > 0 else ""}{hd["delta"]} pts).
      The 10-point rule would alert. The gate says: within noise, not enough data to call.</p>
      <p style="font-size:14px;margin:0">To detect a {hd["delta_target"]}-point move here, run each prompt
      <b>{hd["runs_per_day"]} times a day</b>, or track <b>{hd["prompts_needed"]} prompts</b> in the group.</p></div>"""
    pc_rows = "".join(f'<div class="kv"><span>Brand at {round(100 * x["theta"])}%, {x["runs_per_day"]} run{"s" if x["runs_per_day"] > 1 else ""} a day</span>'
                      f'<b>{_pct(x["measured"])}</b></div>' for x in pc)
    sec4 = f"""
<section><div class="wrap">
  <div class="step">4 · When it cannot tell</div>
  <h2>Instead of guessing, it says how many runs would settle the question</h2>
  <p class="sub">Cells with too few mentions to ever reach significance are set aside before testing, so they
  cannot dilute the others. For each one the gate states the runs needed to see a move of a given size.</p>
  <div class="grid2e">
    <div>{held_html}
      <div class="panel"><h3>Does the run estimate hold up?</h3>
      <p style="font-size:13px;color:{MUTED};margin-bottom:6px">Promised 80% power for a 20-point move at p &lt; 0.05;
      measured over {pc[0]["pairs"]} simulated week pairs each.</p>{pc_rows}</div>
    </div>
    <div class="panel"><h3>Share of real 20-point moves the gate catches</h3>
      <table><thead><tr><th>Runs per prompt</th><th class="n">Caught</th><th class="n">Alerts real</th><th class="n">Week pairs</th></tr></thead>
      <tbody>{"".join(runs_rows)}</tbody></table>
      <p style="font-size:14px;color:{MUTED};margin:14px 0 0">More runs on the prompts that matter is the honest way
      to see smaller moves, and with usage pricing it is a setting the customer can choose per prompt.</p>
    </div>
  </div>
</div></section>"""

    # ---------------- evaluation table
    order = ["naive", "wilson", "strat_unadj", "gate"]
    names = {"naive": "±10 pt rule", "wilson": "Wilson test, no correction",
             "strat_unadj": "Stratified test, no correction", "gate": "Gate (q = 0.10)"}
    trs = []
    for m in order:
        a = M[m]
        cls = ' class="us"' if m == "gate" else ""
        trs.append(
            f'<tr{cls}><td>{names[m]}</td>'
            f'<td class="n">{a["false_per_week"]["value"]:.2f}<span class="ci">{_ci(a["false_per_week"], 1, 2, "")}</span></td>'
            f'<td class="n">{_pct(a["weeks_with_false"]["value"])}</td>'
            f'<td class="n">{_pct(d20[m]["recall"]["value"])}<span class="ci">{_ci(d20[m]["recall"])}</span></td>'
            f'<td class="n">{_pct(d30[m]["recall"]["value"])}<span class="ci">{_ci(d30[m]["recall"])}</span></td>'
            f'<td class="n">{_pct(d30[m]["fdr"]["value"])}<span class="ci">{_ci(d30[m]["fdr"])}</span></td></tr>')
    cov = aa["coverage"]
    cov_names = {"wilson": "Pooled Wilson (naive)", "bootstrap": "Plug-in bootstrap", "eb": "Gate: stratified, shrunk"}
    cov_rows = "".join(
        f'<tr{" class=us" if k == "eb" else ""}><td>{cov_names[k]}</td><td class="n">{_pct(cov[k]["overall"]["value"], 1)}'
        f'<span class="ci">{_ci(cov[k]["overall"], 100, 1)}</span></td></tr>' for k in ("wilson", "bootstrap", "eb"))
    pos = aa["position"]
    sec5 = f"""
<section><div class="wrap">
  <div class="step">5 · Measured</div>
  <h2>Over {pairs} week pairs, false alarms drop from {naive_week:.0f} a week to {gate_week:.2f}</h2>
  <p class="sub">Seed {ev["seed"]}. {cells} tracked cells (brands with at least 5% true visibility). Injected
  scenarios place {ev["k_inject"]} real moves per week. Brackets are 95% bootstrap intervals over week pairs.</p>
  <div class="panel" style="margin-bottom:20px">
  <table><thead><tr><th>Method</th><th class="n">False alerts / week</th><th class="n">Weeks with a false alert</th>
  <th class="n">Caught, 20-pt moves</th><th class="n">Caught, 30-pt moves</th><th class="n">False discovery rate, 30-pt</th></tr></thead>
  <tbody>{"".join(trs)}</tbody></table></div>
  <div class="grid2e">
    <div class="panel"><h3>95% interval coverage of the true rate</h3>
      <table><tbody>{cov_rows}</tbody></table>
      <p style="font-size:13px;color:{MUTED};margin:10px 0 0">The pooled interval is too wide because it ignores that
      prompts differ; the plug-in bootstrap collapses when a prompt is 0 of 7 or 7 of 7. Shrinking per-prompt rates fixes both.</p></div>
    <div class="panel"><h3>Average position, nothing changed</h3>
      <div class="kv"><span>“Moved by a full place” rule</span><b style="color:{WARN}">{pos["naive_per_week"]["value"]:.0f} alerts / week</b></div>
      <div class="kv"><span>Gate (stratified rank test + BH)</span><b style="color:{ACCENT}">{pos["gate_per_week"]["value"]:.2f} alerts / week</b></div>
      <p style="font-size:13px;color:{MUTED};margin:10px 0 0">Average position is noisier than visibility: it is computed
      only from the answers that name the brand, often 3 to 10 a week.</p></div>
  </div>
</div></section>"""

    # ---------------- how + limits
    sec6 = f"""
<section><div class="wrap">
  <div class="grid2e">
    <div><h2 style="margin-bottom:14px">How it decides</h2>
    <ol class="how">
      <li><b>Estimate</b> each week's visibility per prompt, shrink sparse prompt rates toward the cell mean
      (beta-binomial, empirical Bayes), and build the interval from the prompt-stratified variance.</li>
      <li><b>Test</b> “no change” with an exact permutation test inside each prompt, combined across prompts by
      convolution. No Monte Carlo noise in the p-value.</li>
      <li><b>Set aside</b> cells that cannot reach significance given their mention counts (Tarone's rule), and
      report the runs needed to resolve them.</li>
      <li><b>Control</b> false discoveries across all remaining cells with Benjamini–Hochberg at 10%, then hand the
      survivors, with row IDs, to the digest.</li>
    </ol></div>
    <div><h2 style="margin-bottom:14px">Limits</h2>
    <ul class="limits">
      <li>Weeks are simulated by resampling 10 real runs per question, all collected on 5 Oct 2026. Real weeks also
      drift (model and index updates), which this data cannot show.</li>
      <li>At one run a day, moves under about 20 points are mostly out of reach for any honest method.</li>
      <li>Injected moves are clean; real ones can hit several brands at once, which BH tolerates but does not model.</li>
      <li>Visibility and average position only; sentiment and citations would need their own tests.</li>
    </ul></div>
  </div>
</div></section>"""

    page = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Signal gate: real visibility changes only</title><style>{CSS}</style></head><body>
<header class="top"><div class="wrap"><span><b>Signal gate</b> &nbsp;·&nbsp; change detection for AI visibility</span>
<span>Unofficial demo for Obsero</span></div></header>
<main>{hero}{sec1}{sec2}{sec3}{sec4}{sec5}{sec6}</main>
<footer><div class="wrap">Data: <a href="https://github.com/AbhishekVulla/chatgpt-recommendations-singapore">ChatGPT and
Perplexity recommendations in Singapore</a> by rankr (Abhishek Vulla and Abel Lee), CC BY 4.0. Business names
replaced with pseudonymous IDs; weeks are simulated from the real answers. Obsero is named for context only; this is
not an Obsero product. Code: MIT.</div></footer>
</body></html>"""
    os.makedirs(SITE, exist_ok=True)
    path = os.path.join(SITE, "index.html")
    with open(path, "w") as fh:
        fh.write(page)
    return path
