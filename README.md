# Signal gate: real AI visibility changes only

A statistics engine that sits between a daily AI-answer export and a weekly digest, and only lets through week-over-week visibility changes that aren't noise. This is an unofficial demo for Obsero, built from public information and public data. It isn't an Obsero product.

**The problem.** AI answers vary from run to run, so a single before-and-after reading [can't separate a real change from ordinary noise](https://www.searchenginejournal.com/ai-visibility-rankings-arent-stable-new-research-shows-its-mostly-statistical-noise/581905/). Obsero meters [one run per prompt per model per day](https://obsero.ai/pricing), which works out to 35 answers per prompt group per week. At that sample size, a "moved 10 points" alert fires about 39 times a week across 572 brand × group × model cells even when nothing changed. The agent that writes "what changed and what to do" needs a gate in front of it.

**What the demo shows** (`site/index.html`):
1. A week where nothing changed: the ±10 pt rule raises 36 alerts and the gate raises none.
2. A week with 8 hidden real moves: the ±10 pt rule raises 41 alerts, 7 of them real. The gate raises 5, all real.
3. The digest JSON and text the agent receives. Every number in it is traced back to export row IDs by a checker.
4. Abstention: "not enough data", with the extra runs per day needed to resolve a move.

## Run it
```
npm install && npm run dev        # rebuilds the report and serves it at http://localhost:5173
make check                        # unit tests + report + gate run on the sample export
make eval                         # full evaluation, 500 seeded week pairs per scenario (~5 min)
```
Python 3.10+ standard library only, no keys, works offline. Results are committed in `results/`.

## Measured (seed 20261218, 572 cells, 500 week pairs per scenario)
| | False alerts / week, A/A | Caught: 20-pt | Caught: 30-pt | FDR at 30-pt |
|---|---|---|---|---|
| ±10 pt rule | 39.1 (38.5–39.8) | 90% | 99% | 79% |
| Wilson test, unadjusted | 3.6 (3.4–3.8) | 55% | 87% | 27% |
| **Gate, q = 0.10** | **0.06 (0.03–0.08)** | **23%** | **68%** | **4.7%** |

Under A/A, the gate raised a false alert in 5.2% of weeks (realised FDR, target ≤ 10%). At 3 runs a day, it catches 90% of 20-pt moves with 93% precision. The gate's 95% intervals cover the 10-run truth 94.1% of the time. The pooled Wilson interval covers 98.4% (too wide, because it ignores that prompts differ), and the plug-in bootstrap covers 87.2% (it collapses when a prompt is 0/7 or 7/7). For average position, a "moved a full place" rule fires 125 times per A/A week and the gate fires 0. Brackets are 95% bootstrap intervals over week pairs. The misses are listed in `results/eval.json` and in the report.

## How it works (`signalgate/`)
- `data.py` loads the 1,100 answers (55 questions × 2 engines × 10 runs) and replaces every business name with a salted-hash ID.
- `simulate.py` builds a week the way metering does: for each prompt and day, one whole answer is drawn from that question's 10 real runs. It can also inject a known move by thinning or adding one brand.
- `estimate.py` shrinks per-prompt rates with an empirical-Bayes beta-binomial (method-of-moments ρ, pooled per group × model), then puts a Wilson interval on the prompt-stratified effective sample size. It also has an exact stratified bootstrap (computed by convolution) and pooled Wilson as baselines.
- `change.py` runs an exact permutation test of "no change" inside each prompt (hypergeometric) and combines the prompts by convolution, using a mid-p value. Average position gets a van Elteren stratified rank test, refined by permutation.
- `gate.py` applies Tarone's rule to set aside cells whose smallest attainable p can't reach q (that uses margins only, so it's a valid filter). It then runs Benjamini–Hochberg on the rest and works out runs needed with `power.py`.
- `digest.py` produces JSON with only the surviving changes plus their row IDs, renders it with a fixed template, and runs `check_grounding`, which fails on any number it can't source.

## Plugging into Obsero
```
python3 -m signalgate digest --export export.csv --week-a 2026-11-30 --week-b 2026-12-07 --json out.json
```
The export needs one row per answer: `row_id, date, model, prompt_group, prompt_id, brands` (brands in answer order). The full-data export or API could feed this as a nightly job. The digest agent would then read `out.json` instead of raw deltas, the alerts would use the same gate, and the runs-needed output could become an in-app suggestion ("run these 5 prompts 3× a day").

## Limits
- Weeks are simulated by resampling 10 real runs per question, all collected on 5 Oct 2026. Real weeks also drift (model and index updates), and this data can't show that.
- At one run a day, moves under about 20 points are mostly out of reach for any honest method. The runs-needed check promised 80% power and measured 72–100%.
- The injected moves are clean, single-brand changes. The truth comes from 10 runs per question, and the 572 tracked cells are brands with ≥ 5% true visibility.

## Data
"ChatGPT and Perplexity recommendations in Singapore" by rankr (Abhishek Vulla and Abel Lee), [github.com/AbhishekVulla/chatgpt-recommendations-singapore](https://github.com/AbhishekVulla/chatgpt-recommendations-singapore), CC BY 4.0. It's used unmodified, with names pseudonymised at load. See `data/ATTRIBUTION.md`. Code: MIT. Fonts: IBM Plex, under the OFL.
