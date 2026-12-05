#!/usr/bin/env python3
"""Pull CFTC Commitments of Traders data and compute positioning metrics.

Commodities: Disaggregated report, Managed Money.
Financials:  Traders in Financial Futures (TFF), Leveraged Funds and Asset Managers.

For each market and participant group:
  net contracts, WoW change, net % OI, change in net % OI (pp),
  3-year percentile of net % OI, price-free (price is joined by the brief).

Outputs:
  archive/data/cot.csv          full history pulled (overwritten each run)
  archive/data/cot_latest.json  latest week table, used to write the brief
"""
import json
import os
import sys
from datetime import date, timedelta

import pandas as pd
import requests

BASE = "https://publicreporting.cftc.gov/resource/{}.json"
DISAGG = "72hh-3qpy"   # Disaggregated, futures only
TFF = "gpe5-46if"      # Traders in Financial Futures, futures only

# (label, CFTC contract market code, report, name fallback substring)
MARKETS = [
    ("WTI crude (NYMEX)", "067651", "disagg", "CRUDE OIL, LIGHT SWEET-WTI - NEW YORK MERCANTILE"),
    ("Brent (NYMEX last day)", "06765T", "disagg", "BRENT LAST DAY"),
    ("Nat gas Henry Hub (NYMEX)", "023651", "disagg", "NAT GAS NYME"),
    ("RBOB gasoline", "111659", "disagg", "GASOLINE RBOB"),
    ("Heating oil / ULSD", "022651", "disagg", "NY HARBOR ULSD"),
    ("Copper (COMEX)", "085692", "disagg", "COPPER- #1"),
    ("Gold (COMEX)", "088691", "disagg", "GOLD - COMMODITY EXCHANGE"),
    ("Silver (COMEX)", "084691", "disagg", "SILVER - COMMODITY EXCHANGE"),
    ("S&P 500 E-mini", "13874A", "tff", "E-MINI S&P 500 -"),
    ("Nasdaq 100 E-mini", "209742", "tff", "NASDAQ MINI"),
    ("Russell 2000 E-mini", "239742", "tff", "RUSSELL E-MINI"),
    ("MSCI EM", "244042", "tff", "MSCI EM INDEX"),
    ("UST 2y", "042601", "tff", "UST 2Y NOTE"),
    ("UST 10y", "043602", "tff", "UST 10Y NOTE"),
    ("UST Ultra bond", "020604", "tff", "ULTRA UST BOND"),
    ("SOFR 3M", "134741", "tff", "SOFR-3M"),
    ("USD Index", "098662", "tff", "USD INDEX"),
    ("EUR", "099741", "tff", "EURO FX - CHICAGO"),
    ("JPY", "097741", "tff", "JAPANESE YEN"),
    ("GBP", "096742", "tff", "BRITISH POUND"),
    ("VIX futures", "1170E1", "tff", "VIX FUTURES"),
]

GROUPS = {
    "disagg": [("Managed Money", "m_money_positions_long_all", "m_money_positions_short_all")],
    "tff": [
        ("Leveraged Funds", "lev_money_positions_long", "lev_money_positions_short"),
        ("Asset Managers", "asset_mgr_positions_long", "asset_mgr_positions_short"),
    ],
}


def pull(dataset, codes, since):
    code_list = ",".join(f"'{c}'" for c in codes)
    params = {
        "$where": f"cftc_contract_market_code in ({code_list}) AND report_date_as_yyyy_mm_dd >= '{since}'",
        "$limit": 50000,
        "$order": "report_date_as_yyyy_mm_dd",
    }
    r = requests.get(BASE.format(dataset), params=params, timeout=60)
    r.raise_for_status()
    return pd.DataFrame(r.json())


def col(df, name):
    """Return a column by exact name, or the first column that starts with it."""
    if name in df.columns:
        return name
    for c in df.columns:
        if c.startswith(name):
            return c
    raise KeyError(f"column {name} not found; have {sorted(df.columns)[:60]}")


def percentile(series, value):
    s = series.dropna()
    if len(s) < 10:
        return None
    return round(100.0 * (s < value).sum() / len(s), 0)


def main(out_dir="archive/data"):
    os.makedirs(out_dir, exist_ok=True)
    since = (date.today() - timedelta(days=3 * 365 + 14)).isoformat()
    frames = []
    missing = []
    for report, dataset in (("disagg", DISAGG), ("tff", TFF)):
        mk = [m for m in MARKETS if m[2] == report]
        df = pull(dataset, [m[1] for m in mk], since)
        if df.empty:
            missing += [m[0] for m in mk]
            continue
        df["date"] = pd.to_datetime(df["report_date_as_yyyy_mm_dd"]).dt.date
        oi = col(df, "open_interest_all")
        for label, code, _, _ in mk:
            d = df[df["cftc_contract_market_code"] == code].sort_values("date")
            if d.empty:
                missing.append(label)
                continue
            for group, lcol, scol in GROUPS[report]:
                L = d[col(d, lcol)].astype(float)
                S = d[col(d, scol)].astype(float)
                OI = d[oi].astype(float)
                g = pd.DataFrame({
                    "date": d["date"].values,
                    "market": label,
                    "code": code,
                    "group": group,
                    "open_interest": OI.values,
                    "long": L.values,
                    "short": S.values,
                })
                g["net"] = g["long"] - g["short"]
                g["net_chg_wow"] = g["net"].diff()
                g["net_pct_oi"] = 100.0 * g["net"] / g["open_interest"]
                g["net_pct_oi_chg_pp"] = g["net_pct_oi"].diff()
                frames.append(g)

    if not frames:
        print("ERROR: no COT data returned", file=sys.stderr)
        sys.exit(1)

    hist = pd.concat(frames, ignore_index=True)
    hist.to_csv(os.path.join(out_dir, "cot.csv"), index=False)

    rows = []
    for (market, group), g in hist.groupby(["market", "group"], sort=False):
        g = g.sort_values("date")
        last = g.iloc[-1]
        streak = 0
        signs = g["net_pct_oi_chg_pp"].dropna().apply(lambda x: 1 if x > 0 else -1 if x < 0 else 0).tolist()
        if signs:
            s0 = signs[-1]
            for s in reversed(signs):
                if s == s0 and s != 0:
                    streak += 1
                else:
                    break
            streak *= s0
        pct = percentile(g["net_pct_oi"], last["net_pct_oi"])
        rows.append({
            "market": market,
            "group": group,
            "report_date": str(last["date"]),
            "net": int(last["net"]),
            "net_chg_wow": None if pd.isna(last["net_chg_wow"]) else int(last["net_chg_wow"]),
            "net_pct_oi": round(float(last["net_pct_oi"]), 1),
            "net_pct_oi_chg_pp": None if pd.isna(last["net_pct_oi_chg_pp"]) else round(float(last["net_pct_oi_chg_pp"]), 1),
            "pct_3y": pct,
            "crowded": None if pct is None else ("crowded long" if pct >= 90 else "crowded short" if pct <= 10 else ""),
            "streak_weeks": streak,
            "open_interest": int(last["open_interest"]),
        })

    latest = max(r["report_date"] for r in rows)
    out = {"latest_report_date": latest, "missing_markets": missing, "rows": rows}
    with open(os.path.join(out_dir, "cot_latest.json"), "w") as f:
        json.dump(out, f, indent=1)
    print(f"COT report date {latest}: {len(rows)} rows; missing: {missing or 'none'}")


if __name__ == "__main__":
    main(*sys.argv[1:])
