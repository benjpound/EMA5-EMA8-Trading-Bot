# Strategy Lab report, 2009-06-03

Paper trading only. Symbols: SP500, NASDAQ, WTI. Run #1.

- Backtests run so far: **2479**
- Promoted (trading on the paper account): **12**
- In forward test on real new bars (need 40): **10**
- Live-paper book (equal-weight promoted, simulated): **9.80%**
- Average amount backtests overstated real Sharpe: **-0.50**
- Trading: not run

## Promoted

| ID | Strategy | Train | Holdout | Fresh | Fresh bars | Next position |
|---|---|---|---|---|---|---|
| S-0015 | SMA 34/46 · NASDAQ | 0.57 | 0.41 | 1.27 | 105 | +0 |
| S-0024 | SMA 29/53 · NASDAQ | 0.66 | 0.44 | 2.55 | 105 | +0 |
| S-0062 | SMA 25/71 · NASDAQ | 0.92 | 0.36 | 1.85 | 105 | +0 |
| S-0064 | SMA 28/60 · NASDAQ | 0.53 | 0.43 | 1.62 | 105 | +0 |
| S-0096 | SMA 28/74 · NASDAQ | 0.67 | 0.47 | 2.08 | 102 | +0 |
| S-0137 | SMA 16/66 · NASDAQ | 0.80 | 0.64 | 1.83 | 102 | +0 |
| S-0159 | SMA 12/76 · NASDAQ | 1.13 | 0.35 | 4.44 | 63 | +0 |
| S-0166 | SMA 10/62 · NASDAQ | 0.98 | 0.74 | 2.49 | 63 | +0 |
| S-0170 | SMA 18/46 · NASDAQ | 0.77 | 0.96 | 3.38 | 63 | +0 |
| S-0177 | SMA 12/62 · NASDAQ | 1.16 | 0.62 | 2.77 | 63 | +0 |
| S-0203 | SMA 11/62 · NASDAQ | 1.04 | 0.96 | 2.49 | 63 | +0 |
| S-0217 | SMA 14/66 · NASDAQ | 1.15 | 1.25 | 3.98 | 63 | +0 |

## In forward test

| ID | Strategy | Train | Holdout | Fresh bars so far | Fresh Sharpe |
|---|---|---|---|---|---|
| S-0285 | SMA 3/110 · WTI | 1.04 | 0.78 | 36 | -2.49 |
| S-0289 | RSI 9 30/73 · SP500 | 0.70 | 0.62 | 21 | 0.00 |
| S-0294 | SMA 16/76 · NASDAQ | 0.78 | 0.58 | 21 | 1.63 |
| S-0301 | SMA 9/76 · NASDAQ | 1.01 | 0.61 | 21 | 1.63 |
| S-0314 | SMA 18/57 · NASDAQ | 0.56 | 0.57 | 21 | 1.63 |
| S-0330 | SMA 4/92 · WTI | 0.72 | 0.53 | 21 | 5.77 |
| S-0347 | SMA 15/73 · NASDAQ | 1.01 | 0.59 | 21 | -4.78 |
| S-0348 | SMA 17/58 · NASDAQ | 0.71 | 0.65 | 18 | 3.34 |
| S-0356 | SMA 11/72 · NASDAQ | 0.86 | 0.76 | 18 | 3.34 |
| S-0433 | SMA 8/62 · NASDAQ | 0.94 | 0.83 | 18 | 3.34 |

## Family results

| Family | Tried | Train ✓ | Critic ✓ | Promoted | Retired |
|---|---|---|---|---|---|
| SMA cross | 772 | 98 | 59 | 12 | 6 |
| RSI reversion | 727 | 209 | 12 | 0 | 2 |
| Donchian breakout | 328 | 14 | 6 | 0 | 0 |
| Bollinger reversion | 297 | 9 | 0 | 0 | 0 |
| Momentum | 355 | 32 | 3 | 0 | 0 |

## Latest lessons

- 2009-03-09: S-0137 SMA 16/66 · NASDAQ promoted: Sharpe 0.80 training, 1.74 on 42 real fresh bars.
- 2009-03-09: S-0141 SMA 14/51 · NASDAQ retired. Sharpe 0.70 training, 1.07 holdout, -0.69 on fresh bars. failed forward test (Sharpe -0.69, return -1.9% over 42 bars). Likely overfit; avoid this neighbourhood.
- 2009-04-13: S-0152 RSI 6 22/66 · WTI retired. Sharpe 0.67 training, 0.49 holdout, -2.45 on fresh bars. failed forward test (Sharpe -2.45, return -5.3% over 42 bars). Likely overfit; avoid this neighbourhood.
- 2009-05-04: S-0159 SMA 12/76 · NASDAQ promoted: Sharpe 1.13 training, 5.53 on 42 real fresh bars.
- 2009-05-04: S-0166 SMA 10/62 · NASDAQ promoted: Sharpe 0.98 training, 3.06 on 42 real fresh bars.
- 2009-05-04: S-0170 SMA 18/46 · NASDAQ promoted: Sharpe 0.77 training, 4.17 on 42 real fresh bars.
- 2009-05-04: S-0177 SMA 12/62 · NASDAQ promoted: Sharpe 1.16 training, 3.41 on 42 real fresh bars.
- 2009-05-04: S-0203 SMA 11/62 · NASDAQ promoted: Sharpe 1.04 training, 3.06 on 42 real fresh bars.
- 2009-05-04: S-0217 SMA 14/66 · NASDAQ promoted: Sharpe 1.15 training, 4.93 on 42 real fresh bars.
- 2009-05-07: S-0224 SMA 12/89 · NASDAQ retired. Sharpe 0.53 training, 1.03 holdout, -0.61 on fresh bars. failed forward test (Sharpe -0.61, return -2.6% over 42 bars). Likely overfit; avoid this neighbourhood.
- 2009-05-07: S-0252 SMA 13/76 · NASDAQ retired. Sharpe 0.97 training, 0.68 holdout, -0.72 on fresh bars. failed forward test (Sharpe -0.72, return -2.7% over 42 bars). Likely overfit; avoid this neighbourhood.
- 2009-05-07: S-0265 SMA 13/73 · NASDAQ retired. Sharpe 0.99 training, 0.62 holdout, -0.35 on fresh bars. failed forward test (Sharpe -0.35, return -1.5% over 42 bars). Likely overfit; avoid this neighbourhood.

## Top rejection reasons

- below Sharpe hurdle: 1563
- too few trades: 554
- failed holdout: 246
- Monte Carlo drawdown: 29
- fragile to parameters: 5
- drawdown too deep: 3
