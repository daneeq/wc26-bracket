# WC26 interactive bracket

An interactive FIFA World Cup 2026 bracket built on Opta's published prediction
numbers — but it goes further than their version: it propagates the knockout
stage, so you can see who could play whom at every round, each team's routes to
the title, and pin a champion to recompute everyone's odds live.

It's a single self-contained `index.html` (data baked in, only the flag CSS
loads from a CDN), so it hosts anywhere static.

## Views
- **Groups** — each team faded by its chance to reach the knockouts, with its most likely first knockout opponent.
- **Bracket** — every slot filled with its most likely occupant (faded by occupancy); click a match to reveal each slot's candidates, click a candidate to **pin** them as champion and recompute the rest.
- **Paths** — pick a team, see its likely routes to the trophy (the full R32 → Final chain), faded by probability.

## How it works
The numbers come from Opta's `seasonandtournamentsimulations` feed. The pipeline:

1. `fetch_data.py` — snapshot the feed → `data/sim.json`
2. `compute_opponents.py` — Monte Carlo over group outcomes (calibrated to Opta's published marginals) → R32 slot occupancy + first-opponent odds. Uses the FIFA Annex C third-place allocation in `data/bracket_map.json` (committed; verified row-for-row against the official regulations).
3. `engine.py` — fits one strength rating per team so the knockout propagation reproduces Opta's reach-round numbers → `data/engine.json`
4. `build_view.py` — bakes it all into `index.html`; a client-side engine does the bracket propagation, paths, and pinning in the browser.

Pure Python standard library — no dependencies.

```bash
python3 fetch_data.py
python3 compute_opponents.py 100000
python3 engine.py 8000 25
python3 build_view.py
open index.html
```

## Auto-refresh
`.github/workflows/refresh.yml` re-runs the pipeline every 30 minutes (or on demand)
and deploys to GitHub Pages. Enable it under **Settings → Pages → Source: GitHub Actions**.

## Notes
Prediction data © Opta / The Analyst — this is a personal hobby project, not affiliated with or endorsed by them.
