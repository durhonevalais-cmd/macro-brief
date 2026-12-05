#!/usr/bin/env python3
"""Charts for the brief, written as PNG files and printed as base64 data URIs on request.

  python3 scripts/charts.py cot   OUT.png      COT net % OI and weekly change (latest week)
  python3 scripts/charts.py curve OUT.png      UST curve today vs 1w vs 1m (needs FRED data)
  python3 scripts/charts.py datauri FILE.png   print a data: URI for embedding in HTML
"""
import base64
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

DATA = "archive/data"
POS, NEG, MUTED, INK = "#2a7ab0", "#c8553d", "#9aa0a6", "#202124"


def style(ax, title):
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK, labelsize=8)
    ax.grid(axis="x", color="#e8eaed", linewidth=0.8)
    ax.set_axisbelow(True)


def cot(out):
    d = json.load(open(os.path.join(DATA, "cot_latest.json")))
    rows = [r for r in d["rows"] if r["group"] in ("Managed Money", "Leveraged Funds")]
    rows.sort(key=lambda r: r["net_pct_oi"])
    labels = [f"{r['market']} ({'MM' if r['group']=='Managed Money' else 'LF'})" for r in rows]
    net = [r["net_pct_oi"] for r in rows]
    chg = [r["net_pct_oi_chg_pp"] or 0 for r in rows]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(9, 0.32 * len(rows) + 1.2), sharey=True,
                                 gridspec_kw={"width_ratios": [3, 2]})
    a1.barh(labels, net, color=[POS if v >= 0 else NEG for v in net])
    style(a1, f"Spec net position, % of OI [{d['latest_report_date']}]")
    a2.barh(labels, chg, color=[POS if v >= 0 else NEG for v in chg])
    style(a2, "Weekly change (pp)")
    for a in (a1, a2):
        a.axvline(0, color=MUTED, linewidth=0.8)
    fig.tight_layout()
    fig.savefig(out, dpi=150)


def curve(out):
    import pandas as pd
    snap = json.load(open(os.path.join(DATA, "market_latest.json")))["fred"]
    tenors = [("3m", "UST 3m"), ("2y", "UST 2y"), ("10y", "UST 10y"), ("30y", "UST 30y")]
    now = [snap[n]["level"] for _, n in tenors]
    w = [snap[n]["level"] - (snap[n].get("chg_1w") or 0) for _, n in tenors]
    m = [snap[n]["level"] - (snap[n].get("chg_1m") or 0) for _, n in tenors]
    x = [t for t, _ in tenors]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    ax.plot(x, m, color=MUTED, linestyle=":", marker="o", label="1m ago")
    ax.plot(x, w, color=MUTED, marker="o", label="1w ago")
    ax.plot(x, now, color=POS, marker="o", linewidth=2.2, label=f"Now [{snap['UST 10y']['asof']}]")
    style(ax, "US Treasury curve, %")
    ax.grid(axis="y", color="#e8eaed")
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(out, dpi=150)


def datauri(path):
    print("data:image/png;base64," + base64.b64encode(open(path, "rb").read()).decode())


if __name__ == "__main__":
    {"cot": cot, "curve": curve, "datauri": datauri}[sys.argv[1]](sys.argv[2])
