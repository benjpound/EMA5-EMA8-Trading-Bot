# Round 5: day-trading rules (pre-registered)

This protocol was written and committed before any of its numbers were run (see git history).

Universe (13 ETFs, cheap to trade, no single-stock news risk): SPY QQQ IWM DIA XLB XLE XLF XLI XLK XLP XLU XLV XLY.
Costs: 3 bp (0.03%) per side, every entry and exit; the check doubles it. Each ETF gets the same money; the daily result is
the average over the ETFs with data that day (a day without a trade counts as 0).

Tier A, daily open and close prices (Yahoo, split- and dividend-adjusted), the signal is known at the open, enter at the
open, exit at the close. Test period 2013-01-01 to today; 1993-2012 must point the same way.
  A1 Gap fade. Gap = open vs yesterday's close. Gap below -0.5%: buy the open. Gap above +0.5%: short the open.
  A2 Yesterday's big move reverses. Yesterday's close-to-close move below -1%: buy the open. Above +1%: short the open.

Tier B, hourly bars (Yahoo regular hours, about 730 trading days from January 2024; 09:30 bar ... 15:30 bar). Only full
days (7 bars). Test period: all of it; each half must point the same way.
  B1 Intraday momentum (Gao, Han, Li and Zhou, 2018). The move from yesterday's close to 10:30 sets the side for the last
     half hour: up -> buy at 15:30, down -> short at 15:30, exit at the 16:00 close.
  B2 Opening-range breakout. Range = high and low of 09:30-10:30. The first hourly close above the range buys, below it
     shorts (checked at 11:30 ... 15:30), exit at the 16:00 close. At most one trade a day.
  B3 Session VWAP trend. After each hourly close from 10:30 to 15:30: long if the price is above the day's VWAP so far,
     short if below. Flat at the 16:00 close. Costs on every change.

Pass, for each rule: (1) average net daily result > 0 with Newey-West (5 lags) t >= 2.33 in the test period
(Bonferroni for 5 rules, one-sided 1%); (2) positive in the other period(s); (3) positive on at least 2/3 of the 13 ETFs
in the test period; (4) still positive at double costs. A rule that fails stays out of the lab.
Reported, not tested: results before costs, and the same rules run the opposite way.


## A1 Gap fade (open to close)

| | Period | Average day | t | Per year | Sharpe | Worst drop | ETFs positive |
|---|---|---|---|---|---|---|---|
| Test period, after costs | 2013-2026 (3505 days) | -2.21 bp | -2.66 | -5.7% | -0.72 | 59% | 0/13 |
| Design 1993-2012, after costs | 1993-2012 (5016 days) | +0.88 bp | +0.96 | +1.6% | +0.20 | 58% | 7/13 |
| Test period, double costs | 2013-2026 (3505 days) | -4.08 bp | -4.88 | -10.1% | -1.32 | 77% | 0/13 |
| Test period, before costs | 2013-2026 (3505 days) | -0.33 bp | -0.40 | -1.1% | -0.11 | 38% | 4/13 |

Traded on 31% of ETF-days. The opposite rule would average about -1.55 bp a day after costs. Per ETF (test period, after costs, bp a day): SPY -2.4, QQQ -2.7, IWM -1.9, DIA -2.2, XLB -2.8, XLE -3.3, XLF -1.7, XLI -2.2, XLK -2.3, XLP -1.2, XLU -2.1, XLV -1.8, XLY -2.1

## A2 Yesterday's big move reverses (open to close)

| | Period | Average day | t | Per year | Sharpe | Worst drop | ETFs positive |
|---|---|---|---|---|---|---|---|
| Test period, after costs | 2013-2026 (3505 days) | -0.61 bp | -0.78 | -1.8% | -0.21 | 30% | 4/13 |
| Design 1993-2012, after costs | 1993-2012 (5016 days) | +0.58 bp | +0.74 | +1.0% | +0.15 | 31% | 10/13 |
| Test period, double costs | 2013-2026 (3505 days) | -2.41 bp | -3.07 | -6.1% | -0.84 | 59% | 0/13 |
| Test period, before costs | 2013-2026 (3505 days) | +1.19 bp | +1.50 | +2.8% | +0.41 | 19% | 10/13 |

Traded on 30% of ETF-days. The opposite rule would average about -2.98 bp a day after costs. Per ETF (test period, after costs, bp a day): SPY -0.6, QQQ -0.2, IWM -0.3, DIA -0.3, XLB -2.0, XLE +0.1, XLF +0.5, XLI -2.1, XLK +0.7, XLP -1.4, XLU -1.8, XLV -1.1, XLY +0.4

## B1 Intraday momentum (last half hour)

| | Period | Average day | t | Per year | Sharpe | Worst drop | ETFs positive |
|---|---|---|---|---|---|---|---|
| Test period, after costs | 2024-2026 (722 days) | -6.23 bp | -10.93 | -14.5% | -7.30 | 36% | 0/13 |
| First half, after costs | 2024-2025 (361 days) | -6.23 bp | -6.10 | -14.6% | -5.96 | 20% | 0/13 |
| Second half, after costs | 2025-2026 (361 days) | -6.22 bp | -12.45 | -14.5% | -10.30 | 20% | 0/13 |
| Test period, double costs | 2024-2026 (722 days) | -12.21 bp | -21.43 | -26.5% | -14.32 | 59% | 0/13 |
| Test period, before costs | 2024-2026 (722 days) | -0.24 bp | -0.43 | -0.6% | -0.29 | 4% | 5/13 |

Traded on 99% of ETF-days. The opposite rule would average about -5.74 bp a day after costs. Per ETF (test period, after costs, bp a day): SPY -7.1, QQQ -6.9, IWM -5.5, DIA -7.4, XLB -6.6, XLE -6.7, XLF -5.8, XLI -6.4, XLK -6.8, XLP -4.4, XLU -4.7, XLV -5.6, XLY -6.9

## B2 Opening-range breakout (hourly)

| | Period | Average day | t | Per year | Sharpe | Worst drop | ETFs positive |
|---|---|---|---|---|---|---|---|
| Test period, after costs | 2024-2026 (723 days) | -3.92 bp | -2.97 | -9.5% | -2.06 | 27% | 0/13 |
| First half, after costs | 2024-2025 (361 days) | -3.70 bp | -1.61 | -9.1% | -1.70 | 16% | 0/13 |
| Second half, after costs | 2025-2026 (362 days) | -4.14 bp | -3.18 | -10.0% | -2.62 | 16% | 0/13 |
| Test period, double costs | 2024-2026 (723 days) | -8.35 bp | -6.35 | -19.1% | -4.40 | 46% | 0/13 |
| Test period, before costs | 2024-2026 (723 days) | +0.51 bp | +0.38 | +1.2% | +0.27 | 6% | 9/13 |

Traded on 73% of ETF-days. The opposite rule would average about -4.94 bp a day after costs. Per ETF (test period, after costs, bp a day): SPY -4.1, QQQ -2.7, IWM -3.7, DIA -4.0, XLB -3.3, XLE -4.8, XLF -4.0, XLI -4.8, XLK -2.5, XLP -4.3, XLU -3.9, XLV -4.2, XLY -4.5

## B3 Session VWAP trend (hourly)

| | Period | Average day | t | Per year | Sharpe | Worst drop | ETFs positive |
|---|---|---|---|---|---|---|---|
| Test period, after costs | 2024-2026 (723 days) | -12.72 bp | -8.24 | -27.6% | -4.30 | 62% | 0/13 |
| First half, after costs | 2024-2025 (361 days) | -12.28 bp | -5.62 | -26.9% | -3.74 | 36% | 0/13 |
| Second half, after costs | 2025-2026 (362 days) | -13.17 bp | -6.04 | -28.4% | -5.06 | 40% | 0/13 |
| Test period, double costs | 2024-2026 (723 days) | -25.66 bp | -15.89 | -47.8% | -8.31 | 85% | 0/13 |
| Test period, before costs | 2024-2026 (723 days) | +0.22 bp | +0.15 | +0.3% | +0.08 | 12% | 8/13 |

Traded on 100% of ETF-days. The opposite rule would average about -13.16 bp a day after costs. Per ETF (test period, after costs, bp a day): SPY -11.0, QQQ -15.1, IWM -12.4, DIA -12.2, XLB -11.1, XLE -13.6, XLF -12.8, XLI -12.3, XLK -14.3, XLP -12.3, XLU -12.9, XLV -10.8, XLY -14.1

## Verdict

- **A1 Gap fade (open to close): fail.** Test period -2.21 bp a day after costs (t -2.66, bar 2.33); design 1993-2012 +0.88 bp; 0/13 ETFs positive; double costs -4.08 bp.
- **A2 Yesterday's big move reverses (open to close): fail.** Test period -0.61 bp a day after costs (t -0.78, bar 2.33); design 1993-2012 +0.58 bp; 4/13 ETFs positive; double costs -2.41 bp.
- **B1 Intraday momentum (last half hour): fail.** Test period -6.23 bp a day after costs (t -10.93, bar 2.33); first half -6.23 bp; second half -6.22 bp; 0/13 ETFs positive; double costs -12.21 bp.
- **B2 Opening-range breakout (hourly): fail.** Test period -3.92 bp a day after costs (t -2.97, bar 2.33); first half -3.70 bp; second half -4.14 bp; 0/13 ETFs positive; double costs -8.35 bp.
- **B3 Session VWAP trend (hourly): fail.** Test period -12.72 bp a day after costs (t -8.24, bar 2.33); first half -12.28 bp; second half -13.17 bp; 0/13 ETFs positive; double costs -25.66 bp.
