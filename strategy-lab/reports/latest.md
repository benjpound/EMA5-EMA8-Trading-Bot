# Strategy Lab report, 2012-03-06

Paper trading only. Symbols: SP500, NASDAQ, WTI. Run #1.

- Backtests run so far: **1513**
- Promoted (trading on the paper account): **5**
- In forward test on real new bars (need 40): **0**
- Live-paper book (equal-weight promoted, simulated): **1.52%**
- Average amount backtests overstated real Sharpe: **0.48**
- Trading: not run

## Promoted

| ID | Strategy | Train | Holdout | Fresh | Fresh bars | Next position |
|---|---|---|---|---|---|---|
| S-0188 | Momentum 43 >4.4% · NASDAQ | 0.77 | 0.43 | 0.30 | 720 | +0 |
| S-0251 | Momentum 20 >1.9% · WTI | 0.82 | 0.56 | 0.51 | 720 | +0 |
| S-0627 | RSI 13 33/79 · SP500 | 0.70 | 0.72 | 0.46 | 520 | +0 |
| S-1315 | SMA 8/53 · NASDAQ | 0.88 | 1.08 | -0.38 | 120 | +0 |
| S-1490 | Momentum 51 >3.1% · NASDAQ | 0.75 | 0.46 | 4.84 | 40 | +0 |

## In forward test

| ID | Strategy | Train | Holdout | Fresh bars so far | Fresh Sharpe |
|---|---|---|---|---|---|

## Family results

| Family | Tried | Train ✓ | Critic ✓ | Promoted | Retired |
|---|---|---|---|---|---|
| SMA cross | 213 | 15 | 2 | 1 | 0 |
| RSI reversion | 235 | 13 | 2 | 1 | 1 |
| Donchian breakout | 226 | 12 | 5 | 1 | 5 |
| Bollinger reversion | 183 | 13 | 1 | 0 | 1 |
| Momentum | 656 | 254 | 41 | 7 | 14 |

## Latest lessons

- 2010-11-26: S-0890 Momentum 49 >2.8% · NASDAQ promoted: Sharpe 0.60 training, 1.98 on 40 real fresh bars.
- 2011-01-25: S-0771 Momentum 19 >2.4% · WTI retired. Sharpe 1.06 training, 0.60 holdout, -0.24 on fresh bars. decayed live (drawdown 11.7%, Sharpe -0.24). Likely overfit; avoid this neighbourhood.
- 2011-01-25: S-0937 Momentum 19 >3.0% · WTI retired. Sharpe 0.61 training, 0.29 holdout, -0.09 on fresh bars. failed forward test (Sharpe -0.09, return -0.2% over 40 bars).
- 2011-01-25: S-0969 Momentum 20 >2.0% · WTI retired. Sharpe 0.73 training, 0.59 holdout, 0.13 on fresh bars. failed forward test (Sharpe 0.13, return 0.1% over 40 bars).
- 2011-03-23: S-1069 Momentum 49 >1.9% · NASDAQ retired. Sharpe 0.75 training, 0.39 holdout, -0.03 on fresh bars. failed forward test (Sharpe -0.03, return -0.1% over 40 bars).
- 2011-05-19: S-1119 Bollinger 11 2.4σ · WTI retired. Sharpe 0.74 training, 0.87 holdout, -2.51 on fresh bars. failed forward test (Sharpe -2.51, return -3.1% over 40 bars). Likely overfit; avoid this neighbourhood.
- 2011-07-18: S-0388 Momentum 44 >4.4% · NASDAQ retired. Sharpe 1.33 training, 0.44 holdout, -0.02 on fresh bars. decayed live (drawdown 17.0%, Sharpe -0.02). Likely overfit; avoid this neighbourhood.
- 2011-07-18: S-0890 Momentum 49 >2.8% · NASDAQ retired. Sharpe 0.60 training, 0.31 holdout, -0.37 on fresh bars. decayed live (drawdown 5.0%, Sharpe -0.37).
- 2011-07-18: S-1166 Momentum 23 >2.5% · WTI retired. Sharpe 0.69 training, 0.41 holdout, -2.56 on fresh bars. failed forward test (Sharpe -2.56, return -2.7% over 40 bars). Likely overfit; avoid this neighbourhood.
- 2011-09-13: S-1264 Momentum 42 >5.6% · NASDAQ retired. Sharpe 0.62 training, 0.41 holdout, -0.71 on fresh bars. failed forward test (Sharpe -0.71, return -3.2% over 40 bars). Likely overfit; avoid this neighbourhood.
- 2011-11-08: S-1315 SMA 8/53 · NASDAQ promoted: Sharpe 0.88 training, 1.39 on 40 real fresh bars.
- 2012-03-06: S-1490 Momentum 51 >3.1% · NASDAQ promoted: Sharpe 0.75 training, 4.84 on 40 real fresh bars.

## Top rejection reasons

- below Sharpe hurdle: 928
- too few trades: 278
- failed holdout: 222
- Monte Carlo drawdown: 29
- drawdown too deep: 25
- fragile to parameters: 5
