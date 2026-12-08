# Strategy Lab report, 2018-12-28

Paper trading only. Symbols: SP500, NASDAQ, WTI. Run #1.

- Backtests run so far: **9247**
- Promoted (trading on the paper account): **12**
- In forward test on real new bars (need 40): **3**
- Live-paper book (equal-weight promoted, simulated): **1.17%**
- Average amount backtests overstated real Sharpe: **1.44**
- Trading: not run

## Promoted

| ID | Strategy | Train | Holdout | Fresh | Fresh bars | Next position |
|---|---|---|---|---|---|---|
| S-0356 | Momentum 39 >1.9% · NASDAQ | 0.58 | 0.28 | 0.89 | 2412 | +0 |
| S-0372 | Momentum 36 >3.4% · NASDAQ | 0.71 | 0.32 | 0.32 | 2412 | +0 |
| S-0389 | Momentum 48 >1.5% · WTI | 0.79 | 0.44 | 0.62 | 2412 | +0 |
| S-0446 | Momentum 62 >1.2% · NASDAQ | 0.61 | 0.40 | 0.64 | 2392 | +0 |
| S-1000 | Momentum 47 >1.0% · WTI | 0.99 | 0.49 | 0.59 | 2232 | +0 |
| S-1845 | Momentum 39 >2.2% · NASDAQ | 0.60 | 0.48 | 0.95 | 2012 | +0 |
| S-2493 | Momentum 45 >1.2% · NASDAQ | 1.04 | 0.28 | 0.95 | 1852 | +0 |
| S-2994 | Momentum 46 >1.4% · NASDAQ | 0.77 | 0.52 | 0.85 | 1712 | +0 |
| S-5774 | Momentum 45 >1.6% · NASDAQ | 1.18 | 0.54 | 0.99 | 972 | +0 |
| S-7309 | Momentum 45 >1.9% · NASDAQ | 1.06 | 0.79 | 1.54 | 532 | +0 |
| S-7424 | Momentum 44 >1.6% · NASDAQ | 0.94 | 0.37 | 1.24 | 512 | +0 |
| S-7510 | Momentum 49 >1.2% · NASDAQ | 1.04 | 0.26 | 1.93 | 472 | +0 |

## In forward test

| ID | Strategy | Train | Holdout | Fresh bars so far | Fresh Sharpe |
|---|---|---|---|---|---|
| S-8135 | Momentum 71 >2.1% · NASDAQ | 0.71 | 0.58 | 312 | 1.40 |
| S-8222 | Momentum 45 >3.2% · NASDAQ | 1.00 | 0.25 | 292 | 1.36 |
| S-9222 | Momentum 44 >4.2% · NASDAQ | 1.37 | 0.34 | 12 | 6.50 |

## Family results

| Family | Tried | Train ✓ | Critic ✓ | Promoted | Retired |
|---|---|---|---|---|---|
| SMA cross | 1507 | 52 | 26 | 5 | 11 |
| RSI reversion | 2685 | 848 | 18 | 0 | 15 |
| Donchian breakout | 1311 | 40 | 24 | 4 | 16 |
| Bollinger reversion | 1209 | 30 | 1 | 0 | 1 |
| Momentum | 2535 | 545 | 91 | 17 | 41 |

## Latest lessons

- 2017-02-08: S-7424 Momentum 44 >1.6% · NASDAQ promoted: Sharpe 0.94 training, 2.62 on 40 real fresh bars.
- 2017-03-09: S-7471 SMA 5/110 · WTI retired. Sharpe 0.97 training, 0.74 holdout, -0.96 on fresh bars. failed forward test (Sharpe -0.96, return -4.1% over 40 bars). Likely overfit; avoid this neighbourhood.
- 2017-04-06: S-7565 RSI 7 24/84 · WTI retired. Sharpe 0.72 training, 0.25 holdout, -3.51 on fresh bars. failed forward test (Sharpe -3.51, return -3.6% over 40 bars). Likely overfit; avoid this neighbourhood.
- 2017-08-30: S-0260 Momentum 48 >1.1% · WTI retired. Sharpe 0.80 training, 0.62 holdout, 0.18 on fresh bars. decayed live (drawdown 24.1%, Sharpe 0.18).
- 2017-08-30: S-7510 Momentum 49 >1.2% · NASDAQ promoted: Sharpe 1.04 training, 3.06 on 140 real fresh bars.
- 2017-08-30: S-7830 Momentum 49 >1.0% · NASDAQ retired. Sharpe 1.06 training, 0.35 holdout, -0.80 on fresh bars. failed forward test (Sharpe -0.80, return -2.3% over 60 bars). Likely overfit; avoid this neighbourhood.
- 2017-08-30: S-7907 Momentum 45 >2.7% · NASDAQ retired. Sharpe 1.19 training, 0.56 holdout, -0.76 on fresh bars. failed forward test (Sharpe -0.76, return -0.8% over 40 bars). Likely overfit; avoid this neighbourhood.
- 2018-02-22: S-8316 Donchian 25 · NASDAQ retired. Sharpe 0.83 training, 0.25 holdout, -2.10 on fresh bars. drawdown breach 12.1% after 40 fresh bars. Likely overfit; avoid this neighbourhood.
- 2018-03-22: S-8024 Donchian 39 · NASDAQ retired. Sharpe 0.64 training, 0.29 holdout, 0.48 on fresh bars. drawdown breach 12.1% after 140 fresh bars.
- 2018-03-22: S-8425 Momentum 60 >1.4% · NASDAQ retired. Sharpe 0.71 training, 0.48 holdout, 0.15 on fresh bars. failed forward test (Sharpe 0.15, return 0.2% over 40 bars).
- 2018-08-14: S-8789 Momentum 44 >4.4% · NASDAQ retired. Sharpe 1.20 training, 0.50 holdout, -0.05 on fresh bars. failed forward test (Sharpe -0.05, return -0.2% over 40 bars). Likely overfit; avoid this neighbourhood.
- 2018-09-12: S-8846 RSI 9 30/85 · SP500 retired. Sharpe 0.76 training, 0.75 holdout, 0.00 on fresh bars. failed forward test (Sharpe 0.00, return 0.0% over 40 bars).

## Top rejection reasons

- below Sharpe hurdle: 5762
- too few trades: 1970
- failed holdout: 1347
- drawdown too deep: 61
- fragile to parameters: 8
