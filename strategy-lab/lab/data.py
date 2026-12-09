"""Daily price data. Sources: Alpaca market data (real), or a synthetic generator for tests."""
import json
import math
import os
import random
import time
import urllib.parse
import urllib.request

DATA_URL = "https://data.alpaca.markets/v2/stocks/bars"


def _get(url, headers, tries=3):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read())
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2 * (k + 1))


def fetch_alpaca(symbols, start, end, key, secret):
    """Adjusted daily closes from the free IEX feed, aligned to dates present for every symbol."""
    hdr = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret, "accept": "application/json"}
    raw = {s: {} for s in symbols}
    token = None
    while True:
        q = {"symbols": ",".join(symbols), "timeframe": "1Day", "start": start, "end": end,
             "limit": 10000, "adjustment": "all", "feed": "iex"}
        if token:
            q["page_token"] = token
        d = _get(DATA_URL + "?" + urllib.parse.urlencode(q), hdr)
        for sym, bars in (d.get("bars") or {}).items():
            for b in bars:
                raw[sym][b["t"][:10]] = float(b["c"])
        token = d.get("next_page_token")
        if not token:
            break
    return align(raw, symbols)


def align(raw, symbols):
    common = set.intersection(*(set(raw[s]) for s in symbols)) if symbols else set()
    dates = sorted(common)
    if len(dates) < 600:
        raise RuntimeError(f"only {len(dates)} common daily bars across {symbols}; need at least 600")
    return {"dates": dates, "closes": {s: [raw[s][d] for d in dates] for s in symbols}}


def synthetic(symbols, n, seed, end_date="2026-01-01"):
    """Regime-switching synthetic prices (same process as the web demo). For tests only."""
    import datetime
    r = random.Random(seed)
    regs = [(0.0008, 0.2, 0.008), (-0.0008, 0.2, 0.011), (0.0, -0.25, 0.007), (0.0, 0.0, 0.013)]
    state = {s: [r.randrange(4), 0.0, [100.0]] for s in symbols}
    for _ in range(n - 1):
        f = r.gauss(0, 1) * 0.004
        for s in symbols:
            st = state[s]
            if r.random() < 0.03:
                st[0] = r.randrange(4)
            mu, phi, sd = regs[st[0]]
            ret = max(-0.08, min(0.08, mu + phi * st[1] + sd * r.gauss(0, 1) + f * 0.5))
            st[1] = ret
            st[2].append(st[2][-1] * (1 + ret))
    d = datetime.date.fromisoformat(end_date)
    dates = []
    while len(dates) < n:
        if d.weekday() < 5:
            dates.append(d.isoformat())
        d -= datetime.timedelta(days=1)
    dates.reverse()
    return {"dates": dates, "closes": {s: state[s][2] for s in symbols}}


def extend_synthetic(symbols, n_more, seed, base):
    """Append n_more synthetic bars to an existing synthetic dataset (to simulate days passing)."""
    import datetime
    full = synthetic(symbols, len(base["dates"]) + n_more, seed, end_date=datetime.date.fromisoformat(base["dates"][-1]).isoformat())
    return full


def history(upto=None):
    """Real old daily prices for S&P 500, Nasdaq and WTI crude (1999-2018). No account or key needed.
    Needs:  pip install arch   (the package ships the price files). `upto` limits to the first N bars."""
    try:
        from arch.data import nasdaq, sp500, wti
    except ImportError:
        raise SystemExit("History mode needs one extra package:  python -m pip install arch")
    raw = {"SP500": sp500.load()["Adj Close"], "NASDAQ": nasdaq.load()["Adj Close"]}
    c = wti.load()["DCOILWTICO"]
    raw["WTI"] = c[c > 0]
    series = {k: {t.date().isoformat(): float(v) for t, v in x.dropna().items()} for k, x in raw.items()}
    common = sorted(set.intersection(*(set(v) for v in series.values())))
    full = {"dates": common, "closes": {k: [series[k][d] for d in common] for k in series}}
    return full if upto is None else view(full, upto)


def etf_history(symbols, start="2000-09-01"):
    """Real daily ETF prices (dividend-adjusted) from Yahoo Finance up to yesterday, extended back with older index funds
    before an ETF existed (see marketdata.PROXY). Downloads once, then reads data/cache. No account or key needed."""
    from . import marketdata
    p = marketdata.panel(list(symbols), start=start)
    keep = [i for i in range(len(p["dates"])) if all(p["closes"][s][i] is not None for s in symbols)]
    return {"dates": [p["dates"][i] for i in keep], "closes": {s: [float(p["closes"][s][i]) for i in keep] for s in symbols}}


def view(full, k):
    """The first k bars of a dataset: all the lab is allowed to see at that point in a replay."""
    out = {"dates": full["dates"][:k], "closes": {s: c[:k] for s, c in full["closes"].items()}}
    if full.get("news"):
        out["news"] = {s: z[:k] for s, z in full["news"].items()}
    return out
