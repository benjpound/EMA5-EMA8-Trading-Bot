"""News as an indicator. Headlines are scraped (RSS feeds, no key) or downloaded (Alpaca's news API, with history),
scored with a small finance word list, and turned into a daily tone series that a strategy can use as a filter.

Two rules keep the backtest honest ("pretend we have not seen it yet"):
  * a headline only counts from the bar AFTER it was published (plus `delay` extra bars to model how slowly we can
    get hold of the data), so the series at bar i never uses anything published after bar i's close;
  * the z-score uses only past days.
Live scraping also records how long after publication each headline was seen, so the delay can be measured, not guessed.
"""
import datetime
import email.utils
import json
import math
import os
import re
import statistics
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

POS = set("""beat beats surge surges rally rallies gain gains rise rises rose jump jumps soar soars record strong stronger growth upgrade upgraded
optimism optimistic recovery rebound boost bullish profit profits approve approved easing outperform expands expansion improves improved
resilient exceeds tops raises raised stimulus""".split())
NEG = set("""miss misses plunge plunges fall falls fell drop drops slump slumps loss losses weak weaker recession downgrade downgraded fear fears
selloff crash crisis default bankruptcy bearish warn warns warning hike hikes tighten tightening layoffs probe lawsuit slows slowdown
contraction cuts-forecast shutdown tariffs sanctions war volatility turmoil concern concerns""".split())

FEEDS = [
    ("marketwatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
    ("cnbc", "https://www.cnbc.com/id/100003114/device/rss/rss.html"),
    ("yahoo", "https://finance.yahoo.com/news/rssindex"),
    ("fed", "https://www.federalreserve.gov/feeds/press_all.xml"),
    ("google", "https://news.google.com/rss/search?q=stock+market+when:1d&hl=en-US&gl=US&ceid=US:en"),
]
UA = {"User-Agent": "Mozilla/5.0 (compatible; trading-lab research bot)"}


def score(text):
    """Tone of a headline in [-1, 1]: (positive - negative words) / (all sentiment words + 2)."""
    toks = re.findall(r"[a-z][a-z'-]+", (text or "").lower())
    p = sum(t in POS for t in toks)
    n = sum(t in NEG for t in toks)
    return (p - n) / (p + n + 2)


# ---------- live scraping ----------
def _epoch(s):
    if not s:
        return None
    try:
        return email.utils.parsedate_to_datetime(s).timestamp()
    except Exception:
        try:
            return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except Exception:
            return None


def parse_feed(xml_bytes):
    """RSS or Atom -> [{id, title, pub}] (pub is epoch seconds or None)."""
    out = []
    root = ET.fromstring(xml_bytes)
    for it in root.iter():
        tag = it.tag.split("}")[-1]
        if tag not in ("item", "entry"):
            continue
        g = {c.tag.split("}")[-1]: (c.text or "").strip() for c in it}
        link = g.get("link") or next((c.get("href") for c in it if c.tag.split("}")[-1] == "link" and c.get("href")), "")
        out.append({"id": g.get("guid") or g.get("id") or link or g.get("title", ""), "title": g.get("title", ""),
                    "pub": _epoch(g.get("pubDate") or g.get("published") or g.get("updated") or g.get("date"))})
    return out


def collect(archive_path, feeds=FEEDS, fetch=None):
    """Scrape every feed once and append new headlines to the archive (JSON lines) with the time we saw them.
    Returns {"new": n, "median_delay_s": x, "p90_delay_s": y, "errors": [...]}."""
    fetch = fetch or (lambda url: urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read())
    known = set()
    if os.path.exists(archive_path):
        with open(archive_path) as f:
            for line in f:
                try:
                    known.add(json.loads(line)["id"])
                except Exception:
                    pass
    new, delays, errs = [], [], []
    now = time.time()
    for name, url in feeds:
        try:
            items = parse_feed(fetch(url))
        except Exception as e:
            errs.append(f"{name}: {type(e).__name__}")
            continue
        for it in items:
            if it["id"] in known or not it["title"]:
                continue
            known.add(it["id"])
            rec = {"id": it["id"], "src": name, "title": it["title"], "pub": it["pub"], "seen": round(now, 1), "score": round(score(it["title"]), 3)}
            new.append(rec)
            if it["pub"] and 0 <= now - it["pub"] < 3 * 86400:
                delays.append(now - it["pub"])
    if new:
        os.makedirs(os.path.dirname(archive_path) or ".", exist_ok=True)
        with open(archive_path, "a") as f:
            for r in new:
                f.write(json.dumps(r) + "\n")
    d = sorted(delays)
    return {"new": len(new), "median_delay_s": round(statistics.median(d)) if d else None,
            "p90_delay_s": round(d[int(len(d) * 0.9) - 1]) if len(d) >= 10 else None, "errors": errs}


def load_archive(path):
    out = []
    if os.path.exists(path):
        with open(path) as f:
            for line in f:
                try:
                    r = json.loads(line)
                    if r.get("pub"):
                        out.append({"pub": r["pub"], "score": r["score"], "symbols": []})
                except Exception:
                    pass
    return out


# ---------- history from Alpaca's news API ----------
def fetch_alpaca_news(symbols, start, end, key, secret, max_pages=400, cache=None):
    """Headlines with exact timestamps, back to about 2015. Returns [{pub, score, symbols}] sorted by time."""
    hdr = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret, "accept": "application/json"}
    items, seen = [], set()
    if cache and os.path.exists(cache):
        with open(cache) as f:
            for line in f:
                r = json.loads(line)
                seen.add(r["id"])
                items.append(r)
        if items:
            start = max(start, datetime.datetime.fromtimestamp(max(r["pub"] for r in items), datetime.timezone.utc).strftime("%Y-%m-%d"))
    token, pages, fresh = None, 0, []
    while pages < max_pages:
        q = {"symbols": ",".join(symbols), "start": start, "end": end, "limit": 50, "sort": "asc", "include_content": "false"}
        if token:
            q["page_token"] = token
        req = urllib.request.Request("https://data.alpaca.markets/v1beta1/news?" + urllib.parse.urlencode(q), headers=hdr)
        d = None
        for k in range(3):
            try:
                d = json.loads(urllib.request.urlopen(req, timeout=30).read())
                break
            except Exception:
                time.sleep(2 * (k + 1))
        if d is None:
            break
        for a in d.get("news", []):
            if a["id"] in seen:
                continue
            seen.add(a["id"])
            pub = _epoch(a.get("created_at"))
            if pub:
                fresh.append({"id": a["id"], "pub": pub, "score": round(score((a.get("headline") or "") + " " + (a.get("summary") or "")), 3),
                              "symbols": a.get("symbols", [])})
        token = d.get("next_page_token")
        pages += 1
        if not token:
            break
    if cache and fresh:
        os.makedirs(os.path.dirname(cache) or ".", exist_ok=True)
        with open(cache, "a") as f:
            for r in fresh:
                f.write(json.dumps(r) + "\n")
    items += fresh
    items.sort(key=lambda r: r["pub"])
    return items


# ---------- from headlines to a tradable, honest series ----------
def daily_series(items, dates, delay=1, symbol=None, smooth=5, lookback=60, cutoff_hour_utc=21):
    """z-score of the smoothed daily tone for each trading date, or None while there is too little history.
    A headline published after `cutoff_hour_utc` (about the US close) belongs to the next calendar day.
    `delay` extra bars are added on top, to model slow access to the data. Strictly causal."""
    per = {}
    for r in items:
        if symbol and r.get("symbols") and symbol not in r["symbols"]:
            continue
        t = datetime.datetime.fromtimestamp(r["pub"], datetime.timezone.utc)
        d = (t + datetime.timedelta(hours=24 - cutoff_hour_utc)).date().isoformat()  # after the cutoff rolls to tomorrow
        s = per.setdefault(d, [0.0, 0])
        s[0] += r["score"]
        s[1] += 1
    raw = []
    for d in dates:
        s = per.get(d)
        raw.append(s[0] / s[1] if s and s[1] >= 1 else None)
    sm = []
    for i in range(len(dates)):
        w = [x for x in raw[max(0, i - smooth + 1):i + 1] if x is not None]
        sm.append(sum(w) / len(w) if len(w) >= 2 else None)
    z = [None] * len(dates)
    for i in range(len(dates)):
        h = [x for x in sm[max(0, i - lookback):i] if x is not None]  # past only: excludes today
        if len(h) >= 20 and sm[i] is not None:
            sd = statistics.pstdev(h)
            if sd > 1e-9:
                z[i] = (sm[i] - statistics.fmean(h)) / sd
    if delay > 0:
        z = [None] * delay + z[:-delay]
    return z


def load_csv(path):
    """date,score rows (one tone number per day, e.g. exported from GDELT) -> items usable by daily_series."""
    out = []
    with open(path) as f:
        for line in f:
            p = line.strip().split(",")
            try:
                t = datetime.datetime.fromisoformat(p[0]).replace(hour=12, tzinfo=datetime.timezone.utc).timestamp()
                out.append({"pub": t, "score": float(p[1]), "symbols": []})
            except Exception:
                continue
    return out


def synthetic(dates, closes, rng, informative=0.35, per_day=6):
    """TEST DATA ONLY: headlines whose tone partly anticipates the next day's move, so tests can check that the
    pipeline can exploit real information, and cannot when the data arrives late."""
    items = []
    for i, d in enumerate(dates[:-1]):
        nxt = closes[i + 1] / closes[i] - 1
        base = datetime.datetime.fromisoformat(d).replace(tzinfo=datetime.timezone.utc)
        for _ in range(per_day):
            tone = informative * math.tanh(nxt * 60) + rng.gauss(0, 0.5)
            t = base + datetime.timedelta(hours=rng.uniform(1, 20))
            items.append({"pub": t.timestamp(), "score": max(-1, min(1, tone)), "symbols": []})
    return items


def build(items, dates, symbols, delay=1):
    """{symbol: z-series} for the lab. Uses symbol-tagged headlines where they exist, else the market-wide tone."""
    out = {}
    for s in symbols:
        tagged = any(s in (r.get("symbols") or []) for r in items)
        out[s] = daily_series(items, dates, delay, symbol=s if tagged else None)
    return out
