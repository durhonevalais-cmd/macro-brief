# Macro Brief repo

Holds the macro brief skill (`.claude/skills/macro-brief/SKILL.md`), data scripts, and the archive of every brief. The skill is the source of truth for method and templates.

## Running a brief (daily or weekly)

1. Read `.claude/skills/macro-brief/SKILL.md` in full.
2. Load memory: latest file in `archive/daily/` and `archive/weekly/`, open rows of `archive/hypotheses.csv`, last 8 weeks of `archive/regime_log.csv`, all of `archive/lessons.md`.
3. Pull data (run from the repo root):
   - `python3 scripts/fetch_market.py <daily|weekly>`  -> `archive/data/market_latest.json`, appends `snapshots.csv`
   - `python3 scripts/fetch_cot.py`                      -> `archive/data/cot_latest.json`, `cot.csv`
   - Charts: `python3 scripts/charts.py cot /tmp/cot.png`, `python3 scripts/charts.py curve /tmp/curve.png`, embed with `python3 scripts/charts.py datauri FILE`.
   If a script fails, continue with web search for that block and flag the section as degraded.
4. Use web search only for: consensus, calendar, central bank speeches, ECB/BoE/China data not in the scripts, and tier-one news context.
5. Write the brief as one self-contained HTML page (inline `templates/brief.css`, charts as data URIs) following the template in the skill.
6. Save it to `archive/daily/YYYY/YYYY-MM-DD.html` (weekly: `archive/weekly/YYYY/YYYY-Www.html`) plus a short `.md` twin with the headlines, views table and regime lines (used as memory by later runs).
7. Update `archive/hypotheses.csv` (new views, status of open ones) and `archive/regime_log.csv`. Weekly runs also update `archive/lessons.md`.
8. Publish: publish the HTML as a private claude.ai Artifact if the artifact tools are available; update the "Macro Brief" index Artifact (latest brief on top, links to past ones). Report the link and the headline bullets as your final message.
9. Commit and push the archive to `main` with message `brief: <daily|weekly> YYYY-MM-DD`.

## Rules
- Never write API keys into any file. `FRED_API_KEY` comes from the environment.
- Do not edit `scripts/` or the skill during a scheduled run; note problems in the final message instead.
- All times in GMT.
