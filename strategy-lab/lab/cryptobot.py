"""Paper-trades the crypto edge (lab/cryptotrend.py) on Alpaca. PAPER ONLY: hard-wired to paper-api.alpaca.markets,
and it refuses any account whose number does not start with PA.

Once a day, after the 00:00 UTC daily close:
  1. Read the 28-day trend signal for each coin from the last COMPLETE daily bar (Yahoo closes, as in the research).
  2. Leave out coins Alpaca does not list as tradable right now.
  3. Sell coins that turned off. Buy coins that turned on, each with an equal share of the crypto budget's current value.
     Coins already held that are still on are left alone (no daily rebalancing, as in the research).
Optional, off by default: "crypto_vol_target" in config.json (0.6 is the tested value; 0 = off). Each coin that is on
then gets its share x min(1, target / its volatility over the last 30 days), so wild coins get smaller positions, and a
held coin is topped up or trimmed when it is more than 5% of its share away from that. In round 4
(reports/optimise_crypto.md) this kept the same Sharpe and cut the worst drop from 65% to 42%, for about 10 points a
year less return. A smoother ride, not a better edge.
Everything is written to state/cryptobot.json: each run, each order with its fill, and a daily value of the crypto
sleeve, which the Crypto edge panel shows next to the backtest.

Run once:     python -m lab.cryptobot --once [--dry-run]
Run forever:  python -m lab.cryptobot          (start-crypto-bot.bat does this)
Keys come from the ALPACA_KEY and ALPACA_SECRET environment variables (set-alpaca-keys.bat saves them on this PC)."""
import argparse
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from . import cryptotrend as ct

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state", "cryptobot.json")
BASE = "https://paper-api.alpaca.markets/v2"
RUN_AFTER_MIN = 10  # minutes after 00:00 UTC, so the daily bar has closed and Yahoo has it
MIN_ORDER = 10.0  # USD
REBAL = 0.05  # with a vol target: resize a held coin only when it is this far (share of its allocation) from target


class Alpaca:
    """The few Alpaca paper endpoints the bot needs. Never talks to the live endpoint."""

    def __init__(self, key, secret):
        if not BASE.startswith("https://paper-api."):
            raise RuntimeError("Refusing: the bot only talks to Alpaca's paper endpoint.")
        self.h = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret, "content-type": "application/json"}

    def _call(self, method, path, body=None):
        req = urllib.request.Request(BASE + path, method=method, headers=self.h,
                                     data=json.dumps(body).encode() if body is not None else None)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Alpaca {method} {path}: HTTP {e.code} {e.read()[:200].decode(errors='replace')}")
        return json.loads(raw) if raw else None

    def account(self):
        a = self._call("GET", "/account")
        if not str(a.get("account_number", "")).startswith("PA"):
            raise RuntimeError("This is not a paper account (its number does not start with PA). Refusing to trade.")
        if a.get("trading_blocked") or a.get("account_blocked"):
            raise RuntimeError("The paper account is blocked from trading.")
        if a.get("crypto_status") not in (None, "ACTIVE"):
            raise RuntimeError(f"Crypto trading is not active on this paper account (status {a.get('crypto_status')}).")
        return a

    def tradable(self):
        return {x["symbol"] for x in self._call("GET", "/assets?asset_class=crypto&status=active") if x.get("tradable")}

    def positions(self):
        """{"BTC/USD": {"qty": float, "value": float}} for crypto positions."""
        out = {}
        for p in self._call("GET", "/positions"):
            if p.get("asset_class") != "crypto":
                continue
            sym = p["symbol"] if "/" in p["symbol"] else p["symbol"][:-3] + "/USD"
            out[sym] = {"qty": float(p["qty"]), "value": float(p["market_value"])}
        return out

    def buy(self, symbol, notional, tag):
        return self._call("POST", "/orders", {"symbol": symbol, "notional": f"{notional:.2f}", "side": "buy",
                                              "type": "market", "time_in_force": "gtc", "client_order_id": tag})

    def sell(self, symbol, qty, tag):
        return self._call("POST", "/orders", {"symbol": symbol, "qty": f"{qty:.9f}".rstrip("0").rstrip("."), "side": "sell",
                                              "type": "market", "time_in_force": "gtc", "client_order_id": tag})

    def close(self, symbol):
        return self._call("DELETE", "/positions/" + urllib.parse.quote(symbol.replace("/", ""), safe=""))

    def order(self, oid):
        return self._call("GET", "/orders/" + oid)


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return None


def save_state(S):
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(S, f, indent=1)
    os.replace(tmp, STATE)


def now_utc():
    return dt.datetime.now(dt.timezone.utc)


def latest_signals(today=None, panel=None):
    """(signal date, {alpaca symbol: (hold?, 28-day return, 30-day volatility a year)}) from the last complete UTC bar."""
    today = today or now_utc().date()
    P, _ = panel() if panel else ct.panel(max_age_h=0)
    P = P[P.index < str(today)]  # today's bar is still forming: never use it
    sig = ct.signals(P)
    vol = P.pct_change().rolling(30, min_periods=30).std() * 365 ** 0.5
    d = P.index[-1]
    out = {}
    for t, sym in ct.COINS.items():
        if t in P and P[t].notna().iloc[-1] and P[t].shift(ct.LOOKBACK).notna().iloc[-1]:
            v = vol[t].iloc[-1]
            out[sym] = (bool(sig[t].iloc[-1] > 0), float(P[t].iloc[-1] / P[t].iloc[-1 - ct.LOOKBACK] - 1),
                        float(v) if v == v else None)
    return str(d.date()), out


def size(sig, vt):
    """Fraction of a coin's equal share to hold: 1 when on (0 when off); with a vol target, min(1, target / volatility)."""
    if not sig[0]:
        return 0.0
    if not vt or vt <= 0:
        return 1.0
    v = sig[2] if len(sig) > 2 else None
    return 1.0 if not v or v <= 0 else min(1.0, vt / v)


def plan(signals, tradable, held, nav, vt=0.0):
    """Orders for one day: (sells, buys, universe, trims). Sell what turned off, buy what turned on (an equal share of the
    sleeve's value each). With a vol target, buy share x size, and top up or trim held coins more than REBAL off target.
    trims: [(coin, fraction of the holding to sell)]."""
    universe = [s for s in signals if s in tradable]
    share = nav / max(len(universe), 1)
    sells = [s for s in held if s in signals and not signals[s][0]]
    buys, trims = [], []
    for s in universe:
        f = size(signals[s], vt)
        if f <= 0:
            continue
        if s not in held:
            buys.append((s, share * f))
        elif vt and vt > 0:
            diff = share * f - held[s]["value"]
            if diff > REBAL * share:
                buys.append((s, diff))
            elif diff < -REBAL * share and held[s]["value"] > 0:
                trims.append((s, min(1.0, -diff / held[s]["value"])))
    return sells, buys, universe, trims


def _settle(api, S):
    """Fill in pending orders and move the sleeve's cash by what actually traded."""
    for o in S["orders"]:
        if o.get("settled") or not o.get("id"):
            continue
        try:
            x = api.order(o["id"])
        except Exception:
            continue
        o["status"] = x.get("status")
        if x.get("status") in ("filled", "canceled", "expired", "rejected", "done_for_day") or \
                (x.get("status") == "partially_filled" and o.get("checks", 0) > 20):
            q, px = float(x.get("filled_qty") or 0), float(x.get("filled_avg_price") or 0)
            o.update(filled_qty=q, filled_price=px, settled=True)
            S["cash"] += (-1 if o["side"] == "buy" else 1) * q * px
        else:
            o["checks"] = o.get("checks", 0) + 1


def run_once(api, budget, dry=False, today=None, panel=None, log=print, vt=0.0):
    S = load_state() or {"budget": budget, "cash": float(budget), "started": now_utc().isoformat(timespec="seconds"),
                         "last_signal_date": None, "runs": [], "orders": [], "snapshots": []}
    acct = api.account() if api else {"account_number": "dry run", "cash": str(budget)}
    if api:
        _settle(api, S)
    held = api.positions() if api else {}
    d, signals = latest_signals(today, panel)
    if S["last_signal_date"] == d and not dry:
        log(f"Already traded the {d} close. Next check after 00:{RUN_AFTER_MIN:02d} UTC.")
        return S, []
    tradable = api.tradable() if api else set(signals)
    mine = {s: v for s, v in held.items() if s in signals}
    nav = S["cash"] + sum(v["value"] for v in mine.values())
    sells, buys, universe, trims = plan(signals, tradable, mine, nav, vt)
    skipped = [s for s in signals if s not in tradable]
    cash_free = float(acct.get("non_marginable_buying_power") or acct.get("cash") or 0)
    sold = sum(mine[s]["value"] for s in sells) + sum(mine[s]["value"] * f for s, f in trims)  # sells go first
    sleeve_cash, cash_free = S["cash"] + sold, cash_free + sold
    orders = []
    vol = lambda s: f", 30-day volatility {signals[s][2]:.0%}" if vt and len(signals[s]) > 2 and signals[s][2] else ""
    for s in sells:
        log(f"SELL all {s} (28-day return {signals[s][1]:+.1%})")
        orders.append({"t": now_utc().isoformat(timespec="seconds"), "date": d, "coin": s, "side": "sell", "qty": mine[s]["qty"]})
    for s, f in trims:
        q = mine[s]["qty"] * f
        log(f"TRIM {s}: sell {f:.0%} of it, about ${mine[s]['value'] * f:,.2f}{vol(s)}")
        orders.append({"t": now_utc().isoformat(timespec="seconds"), "date": d, "coin": s, "side": "sell", "qty": q, "trim": True})
    for s, amt in buys:
        amt = min(amt, sleeve_cash, cash_free if api else amt)
        if amt < MIN_ORDER:
            log(f"skip BUY {s}: only ${amt:,.2f} free in the crypto budget")
            continue
        sleeve_cash -= amt
        cash_free -= amt
        log(f"BUY ${amt:,.2f} of {s} (28-day return {signals[s][1]:+.1%}{vol(s)})")
        orders.append({"t": now_utc().isoformat(timespec="seconds"), "date": d, "coin": s, "side": "buy", "notional": round(amt, 2)})
    if dry:
        log(f"Dry run: {len(orders)} orders planned for the {d} close, none sent.")
        return S, orders
    for o in orders:
        try:
            if o.get("trim"):
                x = api.sell(o["coin"], o["qty"], f"ct-{d}-{o['coin'].replace('/', '')}-trim")
            elif o["side"] == "sell":
                x = api.close(o["coin"])
            else:
                x = api.buy(o["coin"], o["notional"], f"ct-{d}-{o['coin'].replace('/', '')}-buy")
            o["id"], o["status"] = (x or {}).get("id"), (x or {}).get("status")
        except Exception as e:
            o["error"] = str(e)[:200]
            log(f"order failed: {o['coin']} {o['side']}: {o['error']}")
    S["orders"] = (S["orders"] + orders)[-500:]
    time.sleep(3 if orders else 0)
    _settle(api, S)
    held = api.positions()
    mine = {s: v for s, v in held.items() if s in signals}
    nav = S["cash"] + sum(v["value"] for v in mine.values())
    S["last_signal_date"] = d
    S["holdings"] = {s: round(v["value"], 2) for s, v in mine.items()}
    S["signals"] = {s: {"hold": v[0], "ret28": round(v[1], 4), "tradable": s in tradable,
                        "vol30": round(v[2], 4) if len(v) > 2 and v[2] else None, "size": round(size(v, vt), 4)}
                    for s, v in signals.items()}
    S["vol_target"] = vt or 0
    S["snapshots"] = (S["snapshots"] + [{"date": d, "nav": round(nav, 2), "cash": round(S["cash"], 2)}])[-2000:]
    S["runs"] = (S["runs"] + [{"t": now_utc().isoformat(timespec="seconds"), "date": d, "orders": len(orders),
                               "errors": sum(1 for o in orders if o.get("error")), "nav": round(nav, 2),
                               "skipped": skipped}])[-400:]
    S["account"] = acct.get("account_number")
    save_state(S)
    log(f"Done for the {d} close: {len(orders)} orders, crypto sleeve worth ${nav:,.2f} "
        f"({nav / S['budget'] - 1:+.1%} since {S['started'][:10]}). Holding: {', '.join(S['holdings']) or 'nothing (all cash)'}.")
    return S, orders


def next_run(after=None):
    t = after or now_utc()
    nxt = t.replace(hour=0, minute=RUN_AFTER_MIN, second=0, microsecond=0)
    return nxt if nxt > t else nxt + dt.timedelta(days=1)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--once", action="store_true", help="trade the latest close once, then stop")
    ap.add_argument("--dry-run", action="store_true", help="show the orders without sending them (works without keys)")
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(ROOT, "config.json")))
    budget = float(cfg.get("crypto_budget_usd", 10000))
    vt = float(cfg.get("crypto_vol_target", 0) or 0)
    key, sec = os.environ.get("ALPACA_KEY"), os.environ.get("ALPACA_SECRET")
    if not (key and sec) and not a.dry_run:
        sys.exit("No Alpaca paper keys on this PC yet. Double-click set-alpaca-keys.bat once, then start this again.")
    api = Alpaca(key, sec) if key and sec else None
    print(f"Crypto edge paper bot. Budget ${budget:,.0f} (config.json: crypto_budget_usd). Paper account only.", flush=True)
    print(f"Smaller positions in wild coins: " + (f"ON, volatility target {vt:.0%} (config.json: crypto_vol_target)" if vt > 0
          else "off (set crypto_vol_target to 0.6 in config.json to turn on)"), flush=True)
    while True:
        try:
            run_once(api, budget, dry=a.dry_run, log=lambda m: print(m, flush=True), vt=vt)
        except RuntimeError as e:
            if "Refusing" in str(e) or "not a paper account" in str(e) or "HTTP 401" in str(e) or "HTTP 403" in str(e):
                sys.exit(f"stopping: {e}")
            print(f"run failed ({e}); trying again in 15 minutes", flush=True)
            time.sleep(900)
            continue
        except Exception as e:
            print(f"run failed ({type(e).__name__}: {e}); trying again in 15 minutes", flush=True)
            time.sleep(900)
            continue
        if a.once or a.dry_run:
            return
        nxt = next_run()
        print(f"Next check {nxt:%Y-%m-%d %H:%M} UTC. Leave this window open.", flush=True)
        while now_utc() < nxt:
            time.sleep(min(300, max(5, (nxt - now_utc()).total_seconds())))


if __name__ == "__main__":
    main()
