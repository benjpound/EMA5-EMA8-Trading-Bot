"""Entry point for the scheduled job.  python -m lab.run --mode all|research|trade [--source alpaca|synthetic]"""
import argparse
import datetime
import json
import os
import sys
import time

from . import core, data as datamod, debate, lab as labmod, llm
from .broker import Broker, plan_orders, targets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state", "state.json")


def load_json(p, default=None):
    try:
        with open(p) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save_json(p, obj):
    tmp = p + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, separators=(",", ":"))
    os.replace(tmp, p)


def get_data(cfg, source):
    if source == "synthetic":
        return datamod.synthetic(cfg["symbols"], int(os.environ.get("SYN_BARS", 1500)), 5)
    key, sec = os.environ.get("ALPACA_KEY"), os.environ.get("ALPACA_SECRET")
    if not (key and sec):
        sys.exit("ALPACA_KEY and ALPACA_SECRET must be set (as GitHub Actions secrets).")
    now = datetime.datetime.now(datetime.timezone.utc)
    end = (now.date() if now.hour >= 22 else now.date() - datetime.timedelta(days=1)).isoformat()  # never use a partial bar
    return datamod.fetch_alpaca(cfg["symbols"], cfg["history_start"], end, key, sec)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="all", choices=["all", "research", "trade"])
    ap.add_argument("--source", default="alpaca", choices=["alpaca", "synthetic"])
    ap.add_argument("--state", default=STATE)
    ap.add_argument("--claude-cli", action="store_true", help="debate through the locally installed, logged-in Claude Code CLI (no token needed)")
    ap.add_argument("--forever", action="store_true", help="keep running: one session, sleep, repeat. Ctrl+C or a PAUSE file stops it")
    ap.add_argument("--sleep-minutes", type=float, default=30, help="pause between sessions with --forever")
    ap.add_argument("--dashboard", action="store_true", help="open the live dashboard in your browser (http://127.0.0.1:8765)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--max-runs", type=int, default=0, help="stop after this many sessions (0 = no limit)")
    a = ap.parse_args()
    if a.dashboard:
        from . import serve
        serve.start(a.port, True, state_path=a.state)
    if not a.forever:
        run_once(a)
        if a.dashboard:
            print("Run finished. Dashboard stays up; press Ctrl+C to quit.")
            while True:
                time.sleep(3600)
        return
    n = 0
    while not os.path.exists(os.path.join(ROOT, "PAUSE")):
        n += 1
        print(f"=== session {n} ({datetime.datetime.now().isoformat(timespec='seconds')}) ===", flush=True)
        try:
            run_once(a)
        except SystemExit as e:  # a config problem: no point retrying
            print("stopping:", e)
            return
        except Exception as e:  # network blips etc: log and try again next session
            print(f"session failed ({type(e).__name__}: {str(e)[:150]}); will retry", flush=True)
        if a.max_runs and n >= a.max_runs:
            return
        time.sleep(a.sleep_minutes * 60)
    print("PAUSE file present: stopping.")


def run_once(a):
    cfg = load_json(os.path.join(ROOT, "config.json"), {})
    if os.path.exists(os.path.join(ROOT, "PAUSE")):
        print("PAUSE file present: doing nothing.")
        return
    d = get_data(cfg, a.source)
    S = load_json(a.state)
    if S is None:
        S = labmod.new_state(cfg["symbols"], d["dates"], cfg)
        print(f"New lab. Train ends {S['meta']['train_end']}, holdout ends {S['meta']['hold_end']}.")
    if S["meta"]["symbols"] != cfg["symbols"]:
        sys.exit("config.json symbols changed since the state was created. Delete state/state.json to start over.")
    lab = labmod.Lab(S, d, cfg, seed=int(time.time()) % 2**31)
    new_bars = d["dates"][-1] != S["meta"]["last_date"]
    S["runs"] += 1

    if a.mode in ("all", "research"):
        if new_bars or S["runs"] == 1:
            lab.forward_update()
            S["meta"]["last_date"] = d["dates"][-1]
        key, token = os.environ.get("ANTHROPIC_API_KEY"), os.environ.get("CLAUDE_CODE_OAUTH_TOKEN")
        if token or a.claude_cli or os.environ.get("USE_CLAUDE_CLI") == "1":  # prefer the subscription: no billed API usage
            chat, via = llm.make_cli_chat(cfg.get("claude_cli_model", "sonnet")), "Claude subscription"
        elif key:
            chat, via = llm.make_chat(key, cfg.get("claude_model", "claude-sonnet-5-5")), "Anthropic API key"
        else:
            chat, via = None, None
        minutes = float(os.environ.get("SESSION_MINUTES", cfg.get("session_minutes", 20)))
        t_end = time.time() + minutes * 60
        loops = 0
        while True:
            loops += 1
            lab.research(cfg.get("research_batch", 250))
            if chat and debate.run_session(lab, chat, cfg) == "LIMIT":
                chat = None
            lab.review()
            save_json(a.state, S)  # checkpoint after every loop
            if a.source == "synthetic" or not chat or time.time() >= t_end:
                break
        print(f"{loops} research loops; debates {'via ' + via if via else 'off (no CLAUDE_CODE_OAUTH_TOKEN or ANTHROPIC_API_KEY)'}"
              + ("; usage limit hit" if S["meta"].get("limit_hit") == lab.today else ""))

    if a.mode in ("all", "trade"):
        if new_bars and a.mode == "trade":
            lab.forward_update()
        do_trade(lab, cfg, S, d)

    save_json(a.state, S)
    write_report(lab, S, cfg)
    print("done:", json.dumps(summary(S)))


def do_trade(lab, cfg, S, d):
    enabled = os.environ.get("TRADE_ENABLED", "").lower() == "true"
    prom = [s for s in S["strategies"] if s["stage"] == "promoted"]
    S["meta"]["trade_note"] = f"{len(prom)} promoted strategies."
    if not prom:
        lab.log("forward", "No promoted strategies yet, so no orders.", "info")
        S["meta"]["trade_note"] += " Nothing to trade yet."
        return
    key, sec = os.environ.get("ALPACA_KEY"), os.environ.get("ALPACA_SECRET")
    if not (enabled and key and sec):
        lab.log("forward", f"{len(prom)} promoted strategies, but TRADE_ENABLED is not 'true'. Dry run only.", "info")
        S["meta"]["trade_note"] += " Dry run (TRADE_ENABLED is not true)."
        return
    b = Broker(key, sec)
    acct = b.account()
    equity = float(acct["equity"])
    prices = {s: lab.closes[s][-1] for s in lab.symbols}
    tgt = targets(prom, lab.symbols, equity, prices, cfg.get("sleeve_pct", 0.05), cfg.get("per_symbol_cap_pct", 0.25), cfg.get("gross_cap_pct", 1.0))
    orders = plan_orders(tgt, b.positions(), prices)
    b.cancel_open()
    for sym, q, side in orders:
        b.order(sym, q, side, f"lab-{lab.today}-{sym}-{side}"[:48])
    lab.log("forward", f"Paper account equity ${equity:,.0f}. Orders: " + (", ".join(f"{side} {q} {sym}" for sym, q, side in orders) or "none") + ".", "ok")
    S["meta"]["trade_note"] += f" Paper equity ${equity:,.0f}; {len(orders)} orders placed."
    with open(os.path.join(ROOT, "state", "orders.jsonl"), "a") as f:
        for sym, q, side in orders:
            f.write(json.dumps({"date": lab.today, "symbol": sym, "qty": q, "side": side, "equity": equity}) + "\n")


def summary(S):
    c = {}
    for s in S["strategies"]:
        c[s["stage"]] = c.get(s["stage"], 0) + 1
    return {"trials": S["trials"], "stages": c, "last_date": S["meta"]["last_date"]}


def write_report(lab, S, cfg):
    st = S["strategies"]
    prom = [s for s in st if s["stage"] == "promoted"]
    fwd = [s for s in st if s["stage"] == "forward"]
    dec = sum(S["decay"]) / len(S["decay"]) if S["decay"] else None
    L = [f"# Strategy Lab report, {lab.today}", "",
         f"Paper trading only. Symbols: {', '.join(lab.symbols)}. Run #{S['runs']}.", "",
         f"- Backtests run so far: **{S['trials']}**",
         f"- Promoted (trading on the paper account): **{len(prom)}**",
         f"- In forward test on real new bars (need {lab.cfg['fwd_bars']}): **{len(fwd)}**",
         f"- Live-paper book (equal-weight promoted, simulated): **{(S['book'][-1][1] - 1) if S['book'] else 0:.2%}**",
         f"- Average amount backtests overstated real Sharpe: **{dec:.2f}**" if dec is not None else "- Backtest overstatement: not measurable yet",
         f"- Trading: {S['meta'].get('trade_note', 'not run')}", "",
         "## Promoted", "", "| ID | Strategy | Train | Holdout | Fresh | Fresh bars | Next position |", "|---|---|---|---|---|---|---|"]
    for s in prom:
        L.append(f"| {s['id']} | {lab.lab_label(s)} | {s['is']['sharpe']:.2f} | {s['oos']['sharpe']:.2f} | {s['fwd']['sharpe']:.2f} | {s['fwd']['n']} | {s.get('next', 0):+d} |")
    L += ["", "## In forward test", "", "| ID | Strategy | Train | Holdout | Fresh bars so far | Fresh Sharpe |", "|---|---|---|---|---|---|"]
    for s in fwd:
        f = s.get("fwd") or {"n": 0, "sharpe": 0}
        L.append(f"| {s['id']} | {lab.lab_label(s)} | {s['is']['sharpe']:.2f} | {s['oos']['sharpe']:.2f} | {f['n']} | {f['sharpe']:.2f} |")
    L += ["", "## Family results", "", "| Family | Tried | Train ✓ | Critic ✓ | Promoted | Retired |", "|---|---|---|---|---|---|"]
    for f, x in S["fam"].items():
        L.append(f"| {core.FNAME[f]} | {x['tried']} | {x['is_pass']} | {x['crit']} | {x['prom']} | {x['ret']} |")
    L += ["", "## Latest lessons", ""] + [f"- {x['d']}: {x['text']}" for x in S["lessons"][-12:]]
    L += ["", "## Top rejection reasons", ""] + [f"- {k}: {v}" for k, v in sorted(S["reasons"].items(), key=lambda kv: -kv[1])[:6]]
    with open(os.path.join(ROOT, "reports", "latest.md"), "w") as f:
        f.write("\n".join(L) + "\n")
    with open(os.path.join(ROOT, "reports", "debates.md"), "w") as f:
        f.write(debate.render_markdown(S) + "\n")


if __name__ == "__main__":
    main()
