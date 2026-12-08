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
