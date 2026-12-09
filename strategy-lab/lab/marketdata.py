"""Real daily history for ETFs (and long-lived index funds used before an ETF existed), plus the T-bill rate.

Prices: Yahoo Finance chart API, total-return (dividend-adjusted) closes. Cash: 3-month T-bill (FRED DTB3).
Everything is cached as CSV under data/cache, so later runs work offline and only fetch the new days.
No keys needed. Paper research only."""
import csv
import datetime as dt
import json
import math
import os
import time
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(HERE, "data", "cache")
UA = {"User-Agent": "Mozilla/5.0 (strategy-lab research)"}

# Before an ETF launched, its returns are taken from an older fund that tracks the same thing (spliced on returns).
PROXY = {"SPY": "VFINX", "TLT": "VUSTX", "IEF": "VFITX", "EFA": "VTMGX", "EEM": "VEIEX", "IWM": "NAESX",
         "VNQ": "VGSIX", "HYG": "VWEHX", "AGG": "VBMFX", "LQD": "VWESX", "SHY": "VFISX",
         "GLD": "GC=F"}  # gold futures before GLD (2004)


def _get(url, tries=3):
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as e:  # network hiccup or rate limit: back off and retry
            err = e
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"download failed: {url} ({err})")


def fetch_yahoo(sym):
    """[(date, open, high, low, close, adjclose, volume)] for every trading day Yahoo has."""
    now = int(time.time()) + 86400
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?period1=0&period2={now}"
           "&interval=1d&events=div%2Csplit&includeAdjustedClose=true")
    j = json.loads(_get(url))["chart"]["result"][0]
    ts = j.get("timestamp") or []
    q = j["indicators"]["quote"][0]
    adj = j["indicators"].get("adjclose", [{}])[0].get("adjclose") or q["close"]
    vol = q.get("volume") or [None] * len(ts)
    off = j["meta"].get("gmtoffset", 0)
    rows = []
    for k, t in enumerate(ts):
        vals = (q["open"][k], q["high"][k], q["low"][k], q["close"][k], adj[k])
        if any(v is None or (isinstance(v, float) and math.isnan(v)) or v <= 0 for v in vals):
            continue
        v = vol[k] if k < len(vol) else None
        v = float(v) if v is not None and not (isinstance(v, float) and math.isnan(v)) and v > 0 else 0.0
        d = dt.datetime.utcfromtimestamp(t + off).strftime("%Y-%m-%d")
        if rows and rows[-1][0] == d:
            rows[-1] = (d,) + vals + (v,)
        else:
            rows.append((d,) + vals + (v,))
    return rows


def fetch_tbill():
    """[(date, annual rate in %)] for the 3-month T-bill, from FRED."""
    raw = _get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTB3").decode()
    out = []
    for line in raw.splitlines()[1:]:
        d, _, v = line.partition(",")
        try:
            out.append((d, float(v)))
        except ValueError:
            continue
    return out


def _cache_path(name):
    return os.path.join(CACHE, f"{name}.csv")


def _fresh(path, max_age_h):
    return os.path.exists(path) and time.time() - os.path.getmtime(path) < max_age_h * 3600


def load_symbol(sym, max_age_h=20, offline=False, need_volume=False):
    """Rows (date, open, high, low, close, adjclose, volume). Caches written before volume was stored read as volume 0;
    with need_volume they are downloaded again (unless offline)."""
    p = _cache_path(sym)
    if os.path.exists(p) and (offline or _fresh(p, max_age_h)):
        with open(p) as f:
            data = list(csv.reader(f))
        has_vol = bool(data) and len(data[0]) >= 7
        if offline or has_vol or not need_volume:
            return [(r[0],) + tuple(float(x) for x in r[1:6]) + (float(r[6]) if has_vol else 0.0,) for r in data[1:]]
    if offline:
        raise FileNotFoundError(f"{sym} is not in the price cache (offline)")
    rows = fetch_yahoo(sym)
    os.makedirs(CACHE, exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "open", "high", "low", "close", "adjclose", "volume"])
        w.writerows(rows)
    os.replace(tmp, p)  # a reader never sees a half-written file
    return rows


def fetch_intraday(sym, interval="60m", rng="730d"):
    """[(local time "YYYY-MM-DD HH:MM", open, high, low, close, volume)] for regular-hours bars Yahoo has (hourly bars go back
    about 730 trading days; 5-minute bars about 60). Times are in the exchange's own time zone."""
    from zoneinfo import ZoneInfo
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval={interval}&range={rng}"
    j = json.loads(_get(url))["chart"]["result"][0]
    tz = ZoneInfo(j["meta"].get("exchangeTimezoneName") or "America/New_York")
    q = j["indicators"]["quote"][0]
    step = {"1m": 60, "5m": 300, "15m": 900, "30m": 1800, "60m": 3600}.get(interval, 0)
    rows = []
    for k, t in enumerate(j.get("timestamp") or []):
        vals = (q["open"][k], q["high"][k], q["low"][k], q["close"][k])
        if any(v is None or (isinstance(v, float) and math.isnan(v)) or v <= 0 for v in vals):
            continue
        loc = dt.datetime.fromtimestamp(t, tz)
        if loc.hour * 60 + loc.minute >= 16 * 60 and step:  # the zero-length "last price" stamp at the close
            continue
        rows.append((loc.strftime("%Y-%m-%d %H:%M"),) + tuple(float(v) for v in vals) + (float(q["volume"][k] or 0),))
    return rows


def load_intraday(sym, interval="60m", max_age_h=20, offline=False):
    """Intraday bars, cached in data/cache/intraday. New downloads are merged into the cache, so the history grows
    beyond Yahoo's window the longer the lab runs."""
    p = os.path.join(CACHE, "intraday", f"{sym}_{interval}.csv")
    old = {}
    if os.path.exists(p):
        with open(p) as f:
            old = {r[0]: (r[0],) + tuple(float(x) for x in r[1:]) for r in list(csv.reader(f))[1:]}
        if offline or _fresh(p, max_age_h):
            return [old[k] for k in sorted(old)]
    if offline:
        raise FileNotFoundError(f"{sym} {interval} bars are not in the cache (offline)")
    rng = {"60m": "730d", "30m": "60d", "15m": "60d", "5m": "60d", "1m": "7d"}.get(interval, "60d")
    new = fetch_intraday(sym, interval, rng)
    if new:  # the newest day may still be forming: drop the cached copy of any day the download covers
        days = {r[0][:10] for r in new}
        old = {k: v for k, v in old.items() if k[:10] not in days}
    old.update({r[0]: r for r in new})
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time", "open", "high", "low", "close", "volume"])
        w.writerows(old[k] for k in sorted(old))
    os.replace(tmp, p)
    return [old[k] for k in sorted(old)]


def load_tbill(max_age_h=20, offline=False):
    p = _cache_path("_TBILL")
    if offline or _fresh(p, max_age_h):
        if os.path.exists(p):
            with open(p) as f:
                return [(r[0], float(r[1])) for r in list(csv.reader(f))[1:]]
        if offline:
            raise FileNotFoundError("T-bill rates are not in the cache (offline)")
    rows = fetch_tbill()
    os.makedirs(CACHE, exist_ok=True)
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "rate"])
        w.writerows(rows)
    return rows


def spliced(sym, start=None, offline=False, proxy=True):
    """{date: total-return index} for sym, extended back with its proxy fund's returns where the ETF did not exist yet."""
    own = {r[0]: r[5] for r in load_symbol(sym, offline=offline)}
    px = PROXY.get(sym) if proxy else None
    if px:
        try:
            old = {r[0]: r[5] for r in load_symbol(px, offline=offline)}
        except Exception:
            old = {}
        first = min(own)
        early = sorted(d for d in old if d < first)
        if early and first in old:
            scale = own[first] / old[first]
            for d in early:
                own[d] = old[d] * scale
    if start:
        own = {d: v for d, v in own.items() if d >= start}
    return own


def panel(symbols, start="1990-01-01", offline=False, proxy=True, min_hist=None):
    """Aligned daily data: {"dates", "closes": {sym: [...]}, "cash": [...daily T-bill return...], "first": {sym: index}}.
    Dates are the days the first symbol (normally SPY) traded. Before a symbol has data its price is None."""
    series = {s: spliced(s, start, offline, proxy) for s in symbols}
    dates = sorted(series[symbols[0]])
    closes, first = {}, {}
    for s in symbols:
        m, last, col = series[s], None, []
        for d in dates:
            v = m.get(d, last)
            col.append(v)
            if v is not None:
                last = v
        closes[s] = col
        first[s] = next((i for i, v in enumerate(col) if v is not None), len(col))
    tb, k, rate, cash = load_tbill(offline=offline), 0, 0.0, []
    for d in dates:
        while k < len(tb) and tb[k][0] <= d:
            rate = tb[k][1]
            k += 1
        cash.append(rate / 100 / 252)
    return {"dates": dates, "closes": closes, "cash": cash, "first": first}
