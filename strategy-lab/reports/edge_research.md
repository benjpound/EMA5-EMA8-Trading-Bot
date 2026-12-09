# Edge research on real ETF history

Design years 1991-2012, holdout 2013-2026-12-08 (never used to choose anything).
Costs 5 bp per side, next-close execution, idle cash earns T-bills. Variants tried on design years: 55.

## Benchmarks

- **S&P 500 buy & hold**  design:  +9.0%/yr  Sharpe +0.38  worst drop 55.2%  t +1.8  PSR  96%  up-years  82%
  - holdout: +14.3%/yr  Sharpe +0.77  worst drop 33.7%  t +2.9  PSR 100%  up-years  86%
- **60/40 stocks/bonds**  design:  +8.9%/yr  Sharpe +0.54  worst drop 32.6%  t +2.5  PSR  99%  up-years  77%
  - holdout:  +9.1%/yr  Sharpe +0.75  worst drop 21.3%  t +2.8  PSR 100%  up-years  86%

## Families (variant chosen on design years only)

| Family | Pick | Holdout %/yr | Sharpe | Worst drop | PSR | 3x costs Sharpe | Turnover/yr | Design Sharpe |
|---|---|---|---|---|---|---|---|---|
| Multi-asset trend | blend | +3.6% | +0.38 | 8% | 92% | +0.32 | 2.9x | +0.98 |
| Dual momentum | 6m | +5.4% | +0.31 | 34% | 88% | +0.27 | 5.6x | +0.54 |
| Risk parity + trend (SPY/TLT/GLD) | sma10 | +5.6% | +0.55 | 10% | 98% | +0.52 | 2.6x | +0.99 |
| Vol-managed S&P | t10 w63 | +9.4% | +0.72 | 18% | 100% | +0.71 | 1.4x | +0.46 |
| Turn of month (S&P) | -2..+3 | +5.0% | +0.43 | 14% | 94% | +0.12 | 24.2x | +0.35 |
| RSI(2) pullbacks (S&P) | <10 | +4.3% | +0.42 | 10% | 94% | +0.14 | 17.2x | +0.65 |
| Sector momentum | top3 | +10.0% | +0.56 | 30% | 98% | +0.52 | 5.8x | +0.41 |
| Sector pairs (stat arb) | top4 | +1.8% | +0.02 | 11% | 53% | -0.15 | 8.3x | +0.22 |
| Overnight drift (S&P) | close->open, 1bp/side | +2.5% | +0.11 | | 66% | | 504x | |

Pairs traded: XLV/XLY, XLE/XLU, XLI/XLU, XLI/XLV (most cointegrated on 1999-2012).

## Does it add anything the S&P does not? (alpha against the S&P, Newey-West t)

| Family | Design alpha | t | Holdout alpha | t | Beta (holdout) |
|---|---|---|---|---|---|
| Multi-asset trend | +4.4%/yr | +4.2 | -0.1%/yr | -0.1 | 0.14 |
| Dual momentum | +4.6%/yr | +2.3 | -4.0%/yr | -1.7 | 0.66 |
| Risk parity + trend (SPY/TLT/GLD) | +7.1%/yr | +4.5 | +1.9%/yr | +1.1 | 0.15 |
| Vol-managed S&P | +1.2%/yr | +1.4 | +0.2%/yr | +0.1 | 0.58 |
| Turn of month (S&P) | +1.6%/yr | +1.0 | +0.6%/yr | +0.3 | 0.21 |
| RSI(2) pullbacks (S&P) | +3.3%/yr | +2.9 | +0.8%/yr | +0.6 | 0.14 |
| Sector momentum | +3.2%/yr | +1.4 | -1.0%/yr | -0.4 | 0.77 |
| Sector pairs (stat arb) | +0.7%/yr | +0.9 | -0.8%/yr | -0.6 | 0.07 |

## Same rule, other markets (holdout years, rule unchanged)

| Rule | QQQ | IWM | EFA | EEM |
|---|---|---|---|---|
| Vol-managed S&P | Sharpe +0.84, alpha +0.7% (t +0.6) | Sharpe +0.29, alpha -1.7% (t -1.7) | Sharpe +0.24, alpha -1.4% (t -1.5) | Sharpe +0.13, alpha -0.8% (t -1.0) |
| Turn of month (S&P) | Sharpe +0.50, alpha +1.0% (t +0.4) | Sharpe +0.13, alpha -0.9% (t -0.4) | Sharpe +0.03, alpha -1.2% (t -0.6) | Sharpe +0.22, alpha +1.2% (t +0.5) |
| RSI(2) pullbacks (S&P) | Sharpe +0.43, alpha +0.9% (t +0.5) | Sharpe +0.41, alpha +1.8% (t +1.1) | Sharpe -0.11, alpha -1.6% (t -1.1) | Sharpe -0.01, alpha -0.4% (t -0.3) |

## Correlation of daily returns (holdout)

```
                                   Multi-asset trend  Dual momentum  Risk parity + trend (SPY/TLT/GLD)  Vol-managed S&P  Turn of month (S&P)  RSI(2) pullbacks (S&P)  Sector momentum  Sector pairs (stat arb)   S&P
Multi-asset trend                               1.00           0.57                               0.83             0.61                 0.27                    0.27             0.56                     0.06  0.52
Dual momentum                                   0.57           1.00                               0.43             0.79                 0.38                    0.40             0.80                     0.18  0.76
Risk parity + trend (SPY/TLT/GLD)               0.83           0.43                               1.00             0.47                 0.20                    0.25             0.40                     0.02  0.36
Vol-managed S&P                                 0.61           0.79                               0.47             1.00                 0.47                    0.45             0.80                     0.21  0.92
Turn of month (S&P)                             0.27           0.38                               0.20             0.47                 1.00                    0.28             0.38                     0.08  0.46
RSI(2) pullbacks (S&P)                          0.27           0.40                               0.25             0.45                 0.28                    1.00             0.37                     0.03  0.37
Sector momentum                                 0.56           0.80                               0.40             0.80                 0.38                    0.37             1.00                     0.12  0.81
Sector pairs (stat arb)                         0.06           0.18                               0.02             0.21                 0.08                    0.03             0.12                     1.00  0.23
S&P                                             0.52           0.76                               0.36             0.92                 0.46                    0.37             0.81                     0.23  1.00
```

## Combination picked by design-year rules

Rule (set before the holdout): keep every family whose design-year PSR is at least 95% and whose Sharpe is still positive at 3x costs; weight them so each carries the same design-year risk.

- Multi-asset trend: 25% of capital
- Dual momentum: 13% of capital
- Risk parity + trend (SPY/TLT/GLD): 17% of capital
- Vol-managed S&P: 13% of capital
- RSI(2) pullbacks (S&P): 21% of capital
- Sector momentum: 11% of capital

- Design:  +8.6%/yr  Sharpe +0.93  worst drop  9.3%  t +4.4  PSR 100%  up-years 100%
- **Holdout:  +6.0%/yr  Sharpe +0.61  worst drop 12.3%  t +2.3  PSR  99%  up-years  79%**
- Holdout alpha vs S&P -0.1%/yr (t -0.1), beta 0.34
- Deflated Sharpe on holdout (best of 9 families tried there): 77%
- At the S&P's risk level (17% vol) this Sharpe would earn about 12.1%/yr (S&P: 14.3%/yr) - needs leverage, shown only to compare like with like.

