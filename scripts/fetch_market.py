#!/usr/bin/env python3
"""Market snapshot: prices (yfinance) and rates/credit/macro series (FRED).

FRED: uses FRED_API_KEY from the environment if set; never hard-code it.

Outputs:
  archive/data/market_latest.json   level, 1d/1w/1m change and timestamp per item
  archive/data/snapshots.csv        one row appended per run (date, mode, item, level)
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import pandas as pd
import requests
import yfinance as yf

YF = {
    # US equities
    "S&P 500": "^GSPC", "Nasdaq 100": "^NDX", "Russell 2000": "^RUT", "S&P 500 fut": "ES=F",
    "XLK": "XLK", "XLF": "XLF", "XLE": "XLE", "XLI": "XLI", "XLV": "XLV", "XLY": "XLY",
    "XLP": "XLP", "XLU": "XLU", "XLB": "XLB", "XLRE": "XLRE", "XLC": "XLC",
    # Europe, UK, China
    "Euro Stoxx 50": "^STOXX50E", "DAX": "^GDAXI", "FTSE 100": "^FTSE",
    "CSI 300": "000300.SS", "Hang Seng": "^HSI",
    # Vol
    "VIX": "^VIX", "VIX3M": "^VIX3M", "MOVE": "^MOVE",
    # FX
    "DXY": "DX-Y.NYB", "EUR/USD": "EURUSD=X", "GBP/USD": "GBPUSD=X", "USD/JPY": "JPY=X",
    "USD/CNH": "CNH=X", "AUD/USD": "AUDUSD=X",
    # Commodities
    "WTI": "CL=F", "Brent": "BZ=F", "Nat gas": "NG=F", "Copper": "HG=F", "Gold": "GC=F",
    # Rate futures (implied rate = 100 - price)
    "Fed funds fut (front)": "ZQ=F", "SOFR 3M fut (front)": "SR3=F",
}

FRED = {
    "UST 2y": "DGS2", "UST 10y": "DGS10", "UST 30y": "DGS30", "UST 3m": "DGS3MO",
    "2s10s": "T10Y2Y", "3m10y": "T10Y3M", "10y real": "DFII10", "10y breakeven": "T10YIE",
    "Fed funds eff": "DFF", "SOFR": "SOFR",
    "US HY OAS": "BAMLH0A0HYM2", "US IG OAS": "BAMLC0A0CM", "Euro HY OAS": "BAMLHE00EHYIOAS",
    "NFCI": "NFCI", "Initial claims": "ICSA", "Continuing claims": "CCSA",
}


def chg(s, days):
    s = s.dropna()
    if s.empty:
        return None
    cutoff = s.index[-1] - pd.Timedelta(days=days)
    prev = s[s.index <= cutoff]
    if prev.empty:
        return None
    return float(s.iloc[-1] - prev.iloc[-1]), float(prev.iloc[-1])


def yf_block():
    out = {}
    data = yf.download(list(YF.values()), period="3mo", interval="1d", auto_adjust=False,
                       progress=False, group_by="ticker", threads=True)
    for name, t in YF.items():
        try:
            s = data[t]["Close"].dropna()
        except Exception:
            out[name] = {"error": "no data"}
            continue
        if s.empty:
            out[name] = {"error": "no data"}
            continue
        last = float(s.iloc[-1])
        rec = {"ticker": t, "level": round(last, 4), "asof": str(s.index[-1].date())}
        for k, d in (("1d", 1), ("1w", 7), ("1m", 30)):
            c = chg(s, d)
            rec[f"chg_{k}_pct"] = None if c is None else round(100 * c[0] / c[1], 2)
        out[name] = rec
    return out


def fred_series(sid, key):
    start = (datetime.now(timezone.utc) - timedelta(days=120)).date().isoformat()
    if key:
        r = requests.get("https://api.stlouisfed.org/fred/series/observations", timeout=30, params={
            "series_id": sid, "api_key": key, "file_type": "json", "observation_start": start})
        r.raise_for_status()
        obs = r.json()["observations"]
        s = pd.Series({pd.Timestamp(o["date"]): o["value"] for o in obs})
    else:  # keyless CSV fallback (needs fred.stlouisfed.org allowed)
        df = pd.read_csv(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}")
        s = pd.Series(df.iloc[:, 1].values, index=pd.to_datetime(df.iloc[:, 0]))
    return pd.to_numeric(s.replace(".", None), errors="coerce").dropna()


def fred_block():
    key = os.environ.get("FRED_API_KEY")
    out = {}
    for name, sid in FRED.items():
        try:
            s = fred_series(sid, key)
        except Exception as e:  # report, keep going
            out[name] = {"series": sid, "error": str(e)[:120]}
            continue
        if s.empty:
            out[name] = {"series": sid, "error": "no data"}
            continue
        rec = {"series": sid, "level": round(float(s.iloc[-1]), 3), "asof": str(s.index[-1].date())}
        for k, d in (("1d", 1), ("1w", 7), ("1m", 30)):
            c = chg(s, d)
            rec[f"chg_{k}"] = None if c is None else round(c[0], 3)
        out[name] = rec
    return out


def main(mode="daily", out_dir="archive/data"):
    os.makedirs(out_dir, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    snap = {"retrieved": now, "markets": yf_block(), "fred": fred_block()}
    for k in ("Fed funds fut (front)", "SOFR 3M fut (front)"):
        m = snap["markets"].get(k, {})
        if "level" in m:
            m["implied_rate"] = round(100 - m["level"], 3)
    with open(os.path.join(out_dir, "market_latest.json"), "w") as f:
        json.dump(snap, f, indent=1)

    rows = []
    for block in ("markets", "fred"):
        for name, rec in snap[block].items():
            if "level" in rec:
                rows.append({"run_utc": now, "mode": mode, "item": name, "level": rec["level"], "asof": rec["asof"]})
    path = os.path.join(out_dir, "snapshots.csv")
    pd.DataFrame(rows).to_csv(path, mode="a", header=not os.path.exists(path), index=False)
    errs = [n for b in ("markets", "fred") for n, r in snap[b].items() if "error" in r]
    print(f"Snapshot {now}: {len(rows)} items; errors: {errs or 'none'}")


if __name__ == "__main__":
    main(*sys.argv[1:])
