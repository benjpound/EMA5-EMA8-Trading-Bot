"""Alpaca PAPER trading. Hard-wired to the paper endpoint; refuses to run on anything else."""
import json
import urllib.request

BASE = "https://paper-api.alpaca.markets/v2"


class Broker:
    def __init__(self, key, secret):
        self.h = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret, "content-type": "application/json"}

    def _call(self, method, path, body=None):
        req = urllib.request.Request(BASE + path, method=method, headers=self.h,
                                     data=json.dumps(body).encode() if body is not None else None)
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
        return json.loads(raw) if raw else None

    def account(self):
        a = self._call("GET", "/account")
        if not str(a.get("account_number", "")).startswith("PA"):
            raise RuntimeError("This is not a paper account (account number does not start with PA). Refusing to trade.")
        if a.get("trading_blocked") or a.get("account_blocked"):
            raise RuntimeError("Account is blocked from trading.")
        return a

    def positions(self):
        return {p["symbol"]: int(float(p["qty"])) for p in self._call("GET", "/positions")}

    def cancel_open(self):
        self._call("DELETE", "/orders")

    def order(self, symbol, qty, side, tag):
        return self._call("POST", "/orders", {"symbol": symbol, "qty": str(abs(int(qty))), "side": side, "type": "market",
                                              "time_in_force": "day", "client_order_id": tag})


def targets(strategies, symbols, equity, prices, sleeve=0.05, per_symbol_cap=0.25, gross_cap=1.0):
    """Net target share counts per symbol from promoted strategies. Pure function (unit-tested)."""
    notional = {s: 0.0 for s in symbols}
    for s in strategies:
        if s["stage"] == "promoted" and s.get("next"):
            notional[symbols[s["sym"]]] += s["next"] * sleeve * equity
    for k in notional:
        cap = per_symbol_cap * equity
        notional[k] = max(-cap, min(cap, notional[k]))
    gross = sum(abs(v) for v in notional.values())
    if gross > gross_cap * equity:
        scale = gross_cap * equity / gross
        notional = {k: v * scale for k, v in notional.items()}
    return {k: int(v / prices[k]) for k, v in notional.items()}


def plan_orders(target, current, prices, min_notional=50):
    out = []
    for sym, t in target.items():
        d = t - current.get(sym, 0)
        if abs(d) * prices[sym] >= min_notional:
            out.append((sym, abs(d), "buy" if d > 0 else "sell"))
    for sym, q in current.items():  # close anything we no longer target
        if sym not in target and q != 0 and abs(q) * prices.get(sym, 0) >= min_notional:
            out.append((sym, abs(q), "sell" if q > 0 else "buy"))
    return out
