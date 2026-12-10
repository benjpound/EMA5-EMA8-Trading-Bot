# Strategy Lab (live paper)

A scheduled job that runs an agent desk on real daily ETF prices, with no device of yours switched on:
Hunter and Evolver propose strategies, an optional Researcher (Claude) adds hypotheses, the Backtester tests them,
the Critic attacks them (hidden holdout, parameter jitter, 3x costs), the Risk Officer vets them, and the Forward Tester
paper-trades survivors on genuinely new bars. Strategies that hold up are **promoted** and their positions are sent to an
**Alpaca paper account**. The Archivist writes what worked and what did not to `reports/latest.md`.

**Paper money only.** The broker client is hard-wired to Alpaca's paper endpoint and refuses any account whose number
does not start with `PA`.

## Setup (about 10 minutes)

1. Create an empty private GitHub repo and push this folder to it.
2. Create a free Alpaca account, switch to **Paper Trading**, and generate a paper API key and secret.
3. In the repo: **Settings > Secrets and variables > Actions**, add secrets `ALPACA_KEY` and `ALPACA_SECRET`.
   Optional: `ANTHROPIC_API_KEY` to switch on the Researcher (this costs a few cents per call, about every 3 days).
4. Run **Actions > strategy-lab > Run workflow** once. It creates `state/state.json` and `reports/latest.md`.
5. Orders stay OFF until you add a repository **variable** `TRADE_ENABLED` = `true` (Settings > Secrets and variables > Actions > Variables).

## Schedule

- Weekdays 21:40 UTC (after the US close): update forward tests with the new bar, research, promote/retire, then trade.
- Every 6 hours: research only.
- Kill switch: add a file named `PAUSE` to the repo root, or set `TRADE_ENABLED` to anything but `true`.
- GitHub may pause scheduled workflows in a repo with no activity for 60 days. The bot's commits normally count, but check
  the Actions tab if it goes quiet.

## What to expect

- **Nothing trades for the first ~8 weeks.** A strategy must first pass the holdout and then survive 40 real trading days
  of new data (`fwd_bars` in `config.json`). This is deliberate: replaying old bars as "forward" would reuse data the
  search has already seen.
- **Most ideas die.** Expect many hundreds of backtests per promotion, and many promotions to be retired later.
- **A promotion is not proof of an edge.** With enough tries something passes by luck. The hurdle rises with trials and
  the average "backtest overstatement" in the report shows how much the backtests flatter reality.
- Positions: each promoted strategy gets a sleeve of `sleeve_pct` of equity; net exposure is capped per symbol and in total.
  Whole shares, market orders for the next session, shorts only on symbols Alpaca lets you short.

## Local use

    python3 -m unittest discover -s tests        # logic tests, no network
    python3 -m lab.run --mode all --source synthetic --state /tmp/s.json   # try the pipeline on fake data

Files: `lab/core.py` (strategies and backtest), `lab/lab.py` (agents), `lab/broker.py` (paper trading),
`lab/data.py` (prices), `lab/llm.py` (optional Researcher), `lab/run.py` (job entry), `.github/workflows/lab.yml`.

## Historical replay (no API needed)

`tools/historical_run.py` replays the whole lab over S&P 500, Nasdaq and WTI crude daily history (1999-2018, from the
`arch` package: `pip install arch`), feeding bars one day at a time so the lab only ever sees the past.

    python3 tools/historical_run.py --seed 1 --evolve 1 --out /tmp/run.json    # evolve=0 is the random-only control
    python3 tools/analyze.py /tmp                                              # summary tables (expects s*_e*.json)

Result of 3 seeds each way (about 36,000 backtests per run): evolution gave about 2x the promotions per backtest, but
promoted strategies returned about 0.8% a year (Sharpe 0.2) against 10.7% (Sharpe 0.70) for buying and holding the S&P 500,
and backtests overstated real out-of-sample Sharpe by about 1.15 in both arms.

## The debate desk (always evolving)

With `CLAUDE_CODE_OAUTH_TOKEN` (or `ANTHROPIC_API_KEY`) set, every run loops for `SESSION_MINUTES` (default 20): a research batch, then a **debate**, then
repeat. The agents are Claude personas with their own skills (edit `agents/*.md` to change how they behave):

| Agent | Job |
|---|---|
| Quant Researcher | proposes 4-5 hypotheses with a stated mechanism, defends and revises them |
| Trader | attacks execution: turnover, costs, whipsaw, regime dependence |
| Skeptic | assumes overfit; names the exact weakness and the test that would expose it |
| Risk Manager | drawdown, concentration, correlation with promoted strategies |
| Portfolio Manager (chair) | rules on each idea, rejects duplicates of the graveyard, sets the next research agenda |
| Coach | after promotions and retirements, turns each agent's reflection into short heuristics |

Debate flow: propose, critique (three critics), revise or drop, chair rules. Approved ideas are queued like any other
idea and still face the Backtester, Critic, Risk Officer and 40 real days of forward test. An LLM can steer the search
but cannot bypass the gates. The heuristics the Coach writes are stored in the state and appended to each agent's prompt,
so the desk's judgment changes as outcomes arrive. Transcripts and playbooks are in `reports/debates.md`.

**Powered by your Claude subscription (no API key).** On a computer with Claude Code installed, run `claude setup-token`
once, copy the long-lived token it prints, and add it as the repository secret `CLAUDE_CODE_OAUTH_TOKEN`. The workflow then
installs the Claude Code CLI and the debates draw on your subscription usage (and extra usage, if you have it switched on).
If the subscription's usage limit is hit, the desk logs it, skips debates for the rest of that run, and tries again next run;
backtesting, forward tests and trading carry on. `ANTHROPIC_API_KEY` still works as a fallback but is billed per use, and the
token wins when both are set.

**Heads up.** Subscription limits are shared with everything else you do on Claude, so the desk can use up your allowance and
leave less for normal chats until the window resets. Lower `SESSION_MINUTES` (repository variable) if that bites. GitHub
Actions gives private repos 2,000 free minutes a month; the default schedule uses about 2,400, so expect a few dollars of overage.

**Honest limit.** More debate does not create an edge that is not in the data. In the historical replay, evolution made the
search more efficient but did not beat buy and hold. The desk will iterate forever; the forward test decides what survives.

## Run it on your own computer instead of GitHub Actions

You need Python 3.10+ and, for debates, Claude Code installed and logged in (`npm install -g @anthropic-ai/claude-code`, then `claude`).

    git clone https://github.com/benjpound/EMA5-EMA8-Trading-Bot && cd EMA5-EMA8-Trading-Bot/strategy-lab
    export ALPACA_KEY=...  ALPACA_SECRET=...        # Alpaca PAPER keys (Windows PowerShell: $env:ALPACA_KEY="...")
    python3 -m lab.run --claude-cli --forever       # debates on your Claude login, repeats until you stop it

- `--claude-cli` uses the `claude` command on your machine with your normal login, so no `setup-token` is needed.
  If that sign-in expires, the lab stops with exit code 3 and `start-lab.bat` signs you in again (`py -m lab.login` does the same by hand), then restarts.
- `--forever` runs a session, sleeps `--sleep-minutes` (default 30), and repeats. Press Ctrl+C or create a file named `PAUSE` in this folder to stop.
- State is saved to `state/state.json` after every research loop, so stopping and restarting resumes where it left off. Reports are in `reports/`.
- Orders go to the paper account only when `TRADE_ENABLED=true` is set in the environment.
- Try it with no keys first: `python3 -m lab.run --source synthetic --forever --max-runs 2`.
- Do not run the local copy and the GitHub Actions copy at the same time; they would keep separate states.

## Dashboard: watch the agents talk

    python -m lab.run --claude-cli --forever --dashboard

opens http://127.0.0.1:8765 in your browser (only visible on your own computer). It refreshes every 3 seconds and shows:

- **The desk, talking:** every agent's messages as a chat, with filters for the debaters (Quant, Trader, Skeptic, Risk Manager,
  Portfolio Manager, Coach) and the pipeline agents (Hunter, Evolver, Backtester, Critic, Risk Officer, Forward Tester, Archivist).
- **Strategies:** who proposed each one, its generation, training / holdout / fresh Sharpe, fresh-bar return, win rate and trade
  count, and stage. Click one for its equity curve and its own journal.
- The promoted book, the desk's agenda, lessons and playbooks, and results by family and by who proposed the idea.

To view an existing state without running the lab: `python -m lab.serve`. The dashboard reads `state/state.json`, which is
saved after every research loop, so messages appear in batches rather than word by word.

## Run on past data (no Alpaca keys)

```
python -m pip install arch
python -m lab.run --source history --claude-cli --forever --dashboard
```

Replays real S&P 500 / Nasdaq / WTI daily prices (1999-2018). The lab starts knowing only the first 2500 bars
(`--replay-start`) and reveals 5 new bars after every research loop (`--replay-step`), so strategies get
forward-tested on bars they never saw. Debates run if Claude is available. Nothing is traded. It stops when the
history runs out. Use a separate `--state` file, or delete `state/state.json`, when switching data source.

## Strategy City and the launcher

The dashboard at http://127.0.0.1:8765/ is now a 3D "Strategy City": nine stations in a ring (Ideas, Backtest,
Out-of-sample, Walk-forward, Monte Carlo, Neighbours, Higher costs, Portfolio check, Paper trading) with a gold vault
in the middle for promoted strategies. Agents walk between stations and talk in speech bubbles. Drag to rotate,
scroll to zoom, right-drag or Shift-drag to pan, click a tower for its record. `/classic` has the old tables.

Double-click `start-lab.bat` to start everything. `install-shortcuts.ps1` adds a Desktop shortcut and (optionally)
starts the lab at every Windows login. The Critic now also runs a walk-forward check and a Monte Carlo drawdown check.

## News indicator

`lab/news.py` scrapes live headlines (MarketWatch, CNBC, Yahoo Finance, the Fed, Google News: no key needed) into
`state/news_archive.jsonl`, recording when each was published and when we saw it so the access delay is measured. With
Alpaca keys it also downloads Alpaca's news history (about 2015 on). Headlines are scored with a finance word list and
turned into a daily tone z-score. A strategy can carry a news filter (`nf`): trade only when tone is up, or only when
down. The series is causal: a headline only counts from the bar after it was published, plus `news_delay_bars` extra
bars (config.json), and the z-score uses past days only. The lab's Critic gates apply to news strategies exactly as to
any other. Try it on your own data with `python tools/news_backtest.py --csv your_daily_tone.csv`; without a file it runs
a synthetic self-test that shows the delay effect (it proves the plumbing, not that news works).

## Regimes, real edges and the strategy tester

- `lab/regime.py`: a two-state Markov-switching model (calm vs stormy volatility). Parameters are fitted on the training
  years only and the storm probability is the *filtered* one (no future data). New family **Regime switch** (`reg`):
  long in calm regimes; in storms go to cash, buy RSI(2) dips, or hold only above the 200-day average.
- `lab/edge.py`: Probabilistic and Deflated Sharpe Ratio and minimum track record length. They answer "is this edge
  distinguishable from luck after N tries?", which is why most backtested edges (stat-arb included) vanish live.
- City button **Test a strategy**: pick a preset or set any family and settings, and see training / holdout / 2009-2018
  results against buy and hold, every gate, and the luck-adjusted verdict.

## Strategy Studio (EMA, VWAP, heat maps, Monte Carlo)

Click **✦ Strategy Studio** in the city's top bar, or open http://127.0.0.1:8765/studio while the lab is running.
To open it on its own, run `python -m lab.serve`, then go to `/studio`.

- **Backtest** any Yahoo symbol (SPY, QQQ, GLD, BTC-USD, ^GSPC, AAPL and so on) with four rules:
  - EMA cross;
  - price vs VWAP, with a band;
  - EMA vs VWAP;
  - VWAP snap-back, which buys a stretch below the VWAP.

  Each rule runs long-or-cash or long-or-short, and orders fill at the next open or the next close. The page shows candles with the indicators and buy/sell marks, growth of $10,000 against buy & hold, and every trade.
- **Walk-forward optimiser** (in the heat-map tab): every January it re-picks the best square using only the years before, then trades it for that year. It compares the result with your settings and with buy & hold. This shows what optimising would really have earned.
- **Heat map**: every pair of settings is tested twice, on the training years (where you would pick) and on the unseen years after. The colours compare each setting with buy & hold in the same years. A real edge stays blue on the right-hand map. The luck check estimates how much the best of all those tries would stand out by chance alone, allowing for how alike neighbouring settings are. It then says whether the best training setting held up, faded, or could be luck.
- **Monte Carlo** reshuffles the strategy's history in blocks of days, or reshuffles its trades. It shows:
  - the spread of outcomes over the next years (a fan chart);
  - the chance of a loss;
  - bad-case and good-case values;
  - worst-drop odds;
  - how often it beats buy & hold given the same stretches of market.

How the backtests are kept honest:
- Signals only use closes up to the day they are made, and a browser test checks that changing future prices never changes past results.
- Costs default to 5 bp per side for ETFs and stocks, and 30 bp for crypto.
- Idle cash earns 0% and shorting has no borrow fee.

VWAP on daily bars is a rolling volume-weighted average of the typical price ((high + low + close) / 3). Volume is now stored in the price cache, and older cache files are downloaded again the first time the Studio needs volume.

## The core portfolio (what to paper trade first)

`tools/edge_research.py` tests ten well-known strategy families on real ETF prices (Yahoo total-return closes, older
index funds before each ETF launched, T-bill rate from FRED). Everything is chosen on 1991-2012, then judged once on
2013-today. Costs are 5 bp per side, trades happen at the next close, and idle cash earns T-bills. Full results are in
`reports/edge_research.md`.

What it found on the unseen years:

* Several families made money reliably above cash: vol-managed S&P, risk parity with trend, and sector momentum.
* None beat simply holding the S&P 500 after costs. That includes multi-asset trend, dual momentum, turn of month,
  RSI(2) dips, option selling (the CBOE PutWrite index) and the overnight drift. Each family's edge over the S&P was
  strong on 1991-2012 and faded afterwards.
* Statistical arbitrage (sector pairs picked for cointegration on 1999-2012) made about 0%, and lost money at higher costs.

The **core portfolio** (`lab/coreport.py`) mixes the six families that passed the 1991-2012 rules. On 2013-today it made
+6.0% a year with a 12% worst drop (S&P: +14.3%, 34% worst drop), and the chance its profit over cash is luck is about
1%. It is a steadier way to own markets, not an edge over them. The **Core portfolio** button in the city shows:

* its record in each period;
* what it would hold today;
* its forward record from the day you first opened it, which is the only fully clean test.

`start-lab.bat` now replays **real ETF prices** (`--source etf`: SPY, QQQ, IWM, TLT, GLD, XLE, 2000 to yesterday) instead
of the 1999-2018 indexes. The replay starts at 2013, so the lab's own search sees those years fresh. That run keeps its
own state file (`state/etf_state.json`). Prices download once into `data/cache/` and refresh daily.

## The crypto edge (the one strategy that passed)

After the ETF study found nothing better than holding the S&P, `tools/edge_hunt.py` ran a second, **pre-registered**
round. The rules, the pass test and the candidates were written down before anything ran. The test had four parts:

* an edge over buy-and-hold with t of at least 2;
* above the multiple-testing bar for every idea tried on the same years;
* the same result on other markets;
* still positive at double costs.

The candidates were crypto trend, crypto momentum ranking, VIX roll-down (SVXY), pension-fund month-end rebalancing,
pre-holiday days, sell-in-May, and leveraged trend. All seven failed. Crypto trend came closest on BTC (+21% a year
over holding it, t 1.8).

`tools/edge_hunt3.py` then took that rule **unchanged** to 22 coins it had never seen. It passed every part of the test:

* about +51% a year over holding the same coins, t 3.8 (bar 2.39);
* better on 21 of the 22 coins;
* still passed at double costs;
* positive in both halves of the period.

The robustness checks in `reports/edge_hunt3_robustness.md` were positive in every universe and for every lookback.

**Rule** (`lab/cryptotrend.py`, **Crypto edge** button in the city): split the crypto money equally across the 19 coins
Alpaca can trade. Hold a coin while its price is above where it was 28 days ago, otherwise cash. Check daily.

**The catch:** the edge is mostly sidestepping crashes.

| | 2020 to today | 2023 to today |
|---|---|---|
| Trend rule, per year | +61% | +22% |
| Holding the same coins, per year | +38% | +6.5% |
| Worst drop, trend rule | 56% | 55% |
| Worst drop, holding | 83% | 80% |
| Edge (t) | 2.4 | 1.0, not yet statistically sure |

Paper trade it before anything else.

### Round 4: can tuning improve it? (No, so the rule stays as it is)

`tools/optimise_crypto.py` was pre-registered (committed before it was run) and writes `reports/optimise_crypto.md`.

It tried 56 settings:
- momentum lookbacks from 7 to 112 days;
- price above EMA;
- EMA crosses;
- price above VWAP;
- two blends;
- each of the above with and without volatility targeting.

Five candidates were tested on 2018 to today and had to beat the frozen 28-day rule.

Results on the 19 Alpaca coins, 2018 to today:

| | Return/yr | Sharpe | Worst drop | Alpha over frozen rule |
|---|---|---|---|---|
| Frozen 28-day rule (the bot) | +33.2% | 0.77 | 65% | – |
| Walk-forward, re-picked every January | +18.0% | 0.62 | 54% | -0.5% (t -0.1) |
| Walk-forward, picked on the last 3 years | +26.5% | 0.77 | 58% | +5.1% (t 0.7) |
| 28-day + volatility target | +23.5% | 0.76 | 42% | +1.1% (t 0.3) |
| Best of all 56 in hindsight (not a real option) | +27.8% | 0.88 | 40% | +5.5% (t 1.3) |
| Buy and hold | +10.5% | 0.50 | 87% | |

- **Nothing passed** (bar: t 2.33).
  - Re-optimising every year did no better than the fixed rule, and was worse on the other 28 cached coins.
  - Even perfect hindsight only adds about 0.1 of Sharpe.
  - So the 28-day rule is already about as good as this family gets, and the bot keeps it unchanged.
- **Volatility targeting is a risk dial, not an edge.** It cuts each coin's position when the coin is unusually wild, which changes the trade-off but not the risk-adjusted return:
  - same Sharpe;
  - worst drop 65% → 42% (61% → 39% on the other coins);
  - return about 10 points a year lower.
- **The test's simulator** matches `cryptotrend.pooled` exactly, on every day since 2014.

## Round 5: day trading (no edge found)

`tools/daytrade_research.py` was pre-registered (committed before it was run) and writes `reports/daytrade_research.md`.

It tested five well-known day-trading rules on 13 ETFs (SPY, QQQ, IWM, DIA and 9 sector funds). Every rule is flat by the close and pays 0.03% per side.

| Rule | Data | After costs, per day | Before costs | ETFs positive |
|---|---|---|---|---|
| Gap fade (open to close) | daily, 2013 to today | -2.2 bp (t -2.7) | -0.3 bp | 0/13 |
| Yesterday's big move reverses | daily, 2013 to today | -0.6 bp (t -0.8) | +1.2 bp | 4/13 |
| Intraday momentum, last half hour (Gao et al.) | hourly, 2024 to today | -6.2 bp (t -10.9) | -0.2 bp | 0/13 |
| Opening-range breakout | hourly, 2024 to today | -3.9 bp (t -3.0) | +0.5 bp | 0/13 |
| Session VWAP trend | hourly, 2024 to today | -12.7 bp (t -8.2) | +0.2 bp | 0/13 |

**All five fail.** Before costs each one averages about zero, so ETF price moves within the day were close to
unpredictable with these rules. Every round trip costs about 6 bp, so the more a rule trades, the more it loses.
Running the rules the opposite way fails too.

The lab now caches hourly bars (`marketdata.load_intraday`) and merges every download into the cache. Yahoo only serves
about 3 years of hourly bars, so this history grows the longer the lab runs.

## Round 6: the crypto rule on other crash-prone assets (no edge found)

`tools/edge_hunt6.py` was pre-registered (committed before it was run) and writes `reports/edge_hunt6.md`.

It ran the frozen 28-day rule on 18 volatile sector, theme and country ETFs, and on 15 3× leveraged ETFs. It also ran
the 10-day moving-average rule from Han, Yang and Zhou (2013) on both groups. The test period was 2013 to today, with
0.05% per side.

| Rule | Return/yr | Worst drop | Holding the same assets | Alpha over holding |
|---|---|---|---|---|
| 28-day rule, volatile ETFs | +7.8% | 23% | +9.6%, worst drop 42% | +2.5%/yr (t 1.2) |
| 28-day rule, 3× leveraged ETFs | +12.9% | 39% | +22.0%, worst drop 77% | +2.8%/yr (t 0.5) |
| 10-day average, both | +7.3% | 37% | +16.3%, worst drop 59% | -0.5%/yr (t -0.2) |

**All three fail** (bar: t 2.39). On these assets the trend rule roughly halves the worst drop, but it gives up about
as much return as it saves. So it adds no edge here. Crypto's trends are strong enough that dodging crashes pays;
these assets' trends aren't.

## Paper trading the crypto edge on Alpaca

`lab/cryptobot.py` trades the crypto rule on an **Alpaca paper account**, which uses fake money. It only talks to
`paper-api.alpaca.markets`, and it refuses any account whose number does not start with `PA`.

To start it:

1. Make a free account at app.alpaca.markets. On the **Paper** account, generate API keys; paper key IDs start with `PK`.
2. Double-click `set-alpaca-keys.bat` and type the keys there. They are saved for your Windows user only. A key that
   does not start with `PK` is refused, because it looks like a real-money key. Never paste keys into a chat.
3. Double-click `start-crypto-bot.bat` and leave it open. `install-shortcuts.ps1` can also start it at login.

Once a day, just after 00:00 UTC, the bot:

* reads the last complete daily close (never the day still forming);
* sells coins that turned off;
* buys coins that turned on, each with an equal share of the crypto budget (`crypto_budget_usd` in `config.json`,
  default 10,000);
* logs every order and fill to `state/cryptobot.json`.

The **Crypto edge** panel shows the account's value next to the backtest's forward record. To see what it would do
without keys or orders, run `py -m lab.cryptobot --dry-run`.

**Optional: smaller positions in wild coins.** In `config.json`, change `"crypto_vol_target": 0` to
`"crypto_vol_target": 0.6`, then restart the bot. Each coin that is on then gets its share × min(1, 60% ÷ its
volatility over the last 30 days), and a held coin is topped up or trimmed when it drifts more than 5% of its share
from that. In round 4 this kept the same Sharpe and cut the worst drop from 65% to 42%, for about 10 points a year
less return. It gives a smoother ride, not a better edge. With `0` (the default) the bot behaves exactly as before.
