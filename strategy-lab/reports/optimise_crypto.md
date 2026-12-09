# Round 4: walk-forward optimisation of the crypto trend rule

This protocol was written and committed before any of its numbers were run (see git history).

Universe: the 19 coins Alpaca trades (lab/cryptotrend.COINS), daily Yahoo bars with volume.
Check universe: every other coin in the price cache, same protocol.
Execution exactly as in the passed test: decide on the daily close, trade at the next close (lag 1), 0.30% per side,
idle cash earns T-bills, equal money per coin. A coin joins once it has 200 days of history, so every setting starts
on the same day. Fractional positions drift with prices and are rebalanced when 5 points off target (or to zero).

Settings (56) = 28 signals x 2 sizings.
  signals: momentum L in {7,10,14,21,28,42,56,84,112} (price above its level L days ago);
           price above EMA N, N in {10,20,30,50,100,200};
           EMA f above EMA s for (5,20),(10,30),(10,50),(20,50),(20,100),(50,200);
           price above rolling VWAP N (typical price, volume weighted), N in {10,20,30,50,100};
           ens5 = average of momentum 14,21,28,42,56;  mix = average of momentum 28, price>EMA 50, EMA 20>100,
           price>VWAP 30.
  sizing:  full; vol target = signal x min(1, 60% / realised 30-day volatility).

Candidates, each compared with the frozen 28-day rule on the same out-of-sample days, 2018-01-01 to today:
  C1 walk-forward, expanding: every 1 January pick the setting with the best Sharpe on all data before that day,
     trade it for that year.
  C2 walk-forward, rolling: the same, picking on the 3 years before.
  C3 ens5, fixed (no tuning).  C4 28-day + vol target, fixed.  C5 ens5 + vol target, fixed.
Pass (adopt in the bot): alpha over the frozen rule (regress the candidate's excess returns on the frozen rule's,
  Newey-West 5 lags) with t >= 2.33 (Bonferroni for 5 candidates, one-sided 1%), positive in both halves
  (2018-2021 and 2022-today), and positive on the check universe. Otherwise the frozen rule stays.
Reported but not tested: the best setting in hindsight (how much tuning flatters a backtest), and each candidate's
Sharpe, return, worst drop, and alpha over buy-and-hold.

## Main universe (the 19 coins Alpaca trades): 19 coins, 2014-09-17 to 2026-12-09

Volume data on 17 of 19 coins (VWAP falls back to a plain average without it).

Simulator check against cryptotrend.pooled, the code the edge passed with (frozen rule, every day since 2014): largest daily difference 0.0e+00.


### Out of sample 2018-today

| | Return/yr | Sharpe | Worst drop | Alpha vs frozen rule | Alpha vs buy & hold |
|---|---|---|---|---|---|
| Frozen 28-day rule (today's bot) | +33.2% | 0.77 | 65% | – | +19.5% (t 1.87) |
| C1 walk-forward, expanding | +18.0% | 0.62 | 54% | -0.5% (t -0.09) | +8.2% (t 1.08) |
| C2 walk-forward, rolling 3y | +26.5% | 0.77 | 58% | +5.1% (t 0.73) | +15.3% (t 1.67) |
| C3 ens5 (fixed) | +27.3% | 0.70 | 62% | -2.2% (t -0.50) | +13.5% (t 1.51) |
| C4 28-day + vol target (fixed) | +23.5% | 0.76 | 42% | +1.1% (t 0.33) | +12.2% (t 1.69) |
| C5 ens5 + vol target (fixed) | +21.3% | 0.72 | 41% | +0.8% (t 0.18) | +9.8% (t 1.54) |
| Best in hindsight: ema10>30+vt (not a real option) | +27.8% | 0.88 | 40% | +5.5% (t 1.30) | +15.6% (t 2.17) |
| Buy and hold, equal money | +10.5% | 0.50 | 87% | -6.2% (t -0.36) | +0.0% (t 0.86) |

### First half 2018-2021

| | Return/yr | Sharpe | Worst drop | Alpha vs frozen rule | Alpha vs buy & hold |
|---|---|---|---|---|---|
| Frozen 28-day rule (today's bot) | +81.2% | 1.27 | 65% | – | +29.3% (t 1.61) |
| C1 walk-forward, expanding | +40.6% | 1.20 | 42% | +4.5% (t 0.52) | +16.7% (t 1.36) |
| C2 walk-forward, rolling 3y | +60.6% | 1.46 | 40% | +17.5% (t 1.52) | +29.8% (t 2.07) |
| C3 ens5 (fixed) | +69.8% | 1.22 | 62% | -0.6% (t -0.07) | +20.9% (t 1.38) |
| C4 28-day + vol target (fixed) | +45.4% | 1.26 | 42% | +3.0% (t 0.50) | +17.8% (t 1.52) |
| C5 ens5 + vol target (fixed) | +43.5% | 1.27 | 40% | +4.5% (t 0.62) | +15.7% (t 1.51) |
| Best in hindsight: ema10>30+vt (not a real option) | +51.5% | 1.40 | 34% | +8.7% (t 1.29) | +21.6% (t 1.91) |
| Buy and hold, equal money | +68.5% | 1.02 | 87% | +4.5% (t 0.15) | +0.0% (t 0.95) |

### Second half 2022-today

| | Return/yr | Sharpe | Worst drop | Alpha vs frozen rule | Alpha vs buy & hold |
|---|---|---|---|---|---|
| Frozen 28-day rule (today's bot) | +3.8% | 0.19 | 55% | – | +8.5% (t 0.72) |
| C1 walk-forward, expanding | +2.3% | 0.08 | 54% | -2.1% (t -0.29) | +3.0% (t 0.32) |
| C2 walk-forward, rolling 3y | +4.3% | 0.18 | 58% | +0.4% (t 0.05) | +7.2% (t 0.64) |
| C3 ens5 (fixed) | +0.7% | 0.10 | 55% | -3.1% (t -0.64) | +4.8% (t 0.46) |
| C4 28-day + vol target (fixed) | +8.2% | 0.28 | 39% | +2.6% (t 0.91) | +8.5% (t 0.96) |
| C5 ens5 + vol target (fixed) | +5.8% | 0.19 | 38% | +0.5% (t 0.11) | +6.0% (t 0.77) |
| Best in hindsight: ema10>30+vt (not a real option) | +11.3% | 0.38 | 36% | +5.8% (t 1.18) | +11.4% (t 1.27) |
| Buy and hold, equal money | -21.5% | -0.05 | 80% | -12.8% (t -0.63) | +0.0% (t 0.10) |

### Walk-forward picks (setting, its Sharpe on the data before)

| Year | C1 expanding | C2 rolling 3y |
|---|---|---|
| 2018 | mom28+vt (2.52) | mom28+vt (2.52) |
| 2019 | mom28+vt (1.81) | px>vwap20+vt (1.74) |
| 2020 | ema5>20+vt (1.67) | px>vwap20 (1.91) |
| 2021 | px>vwap20+vt (1.80) | px>vwap20+vt (1.39) |
| 2022 | px>vwap20+vt (1.89) | mom14+vt (2.20) |
| 2023 | px>vwap20+vt (1.57) | mom14 (1.50) |
| 2024 | px>vwap20+vt (1.59) | mix (1.29) |
| 2025 | px>vwap20+vt (1.59) | px>vwap20+vt (0.77) |
| 2026 | mom28+vt (1.42) | ema10>30+vt (1.05) |

### All 56 settings, Sharpe 2018-today (frozen rule: 0.77, buy & hold: 0.50)

ema10>30+vt 0.88, px>vwap20+vt 0.87, ema10>30 0.85, px>vwap50+vt 0.84, px>vwap20 0.83, px>vwap30+vt 0.78, mix+vt 0.78, px>ema30+vt 0.77, mom28 0.77, ema5>20+vt 0.77, px>ema20+vt 0.77, mom28+vt 0.76, px>vwap50 0.75, px>ema30 0.74, px>ema50+vt 0.74, mom14+vt 0.73, mom14 0.73, mix 0.72, ens5+vt 0.72, ema10>50+vt 0.71, px>ema50 0.70, px>vwap100+vt 0.70, ens5 0.70, ema10>50 0.70, px>vwap30 0.69, px>ema20 0.68, px>ema100+vt 0.67, ema20>50+vt 0.65, ema5>20 0.65, px>vwap100 0.63, mom56+vt 0.62, mom21+vt 0.62, ema20>50 0.61, px>ema100 0.61, mom56 0.59, mom21 0.57, ema20>100+vt 0.57, px>ema10+vt 0.55, mom10+vt 0.55, ema20>100 0.54, mom112+vt 0.53, mom112 0.52, mom10 0.52, px>vwap10+vt 0.52, mom84 0.52, mom42 0.51, mom42+vt 0.51, px>ema10 0.50, px>ema200+vt 0.49, px>vwap10 0.48, mom84+vt 0.47, px>ema200 0.46, ema50>200 0.37, ema50>200+vt 0.36, mom7+vt 0.34, mom7 0.33

## Check universe (other cached coins): 28 coins, 2017-11-09 to 2026-12-09

Volume data on 27 of 28 coins (VWAP falls back to a plain average without it).


### Out of sample 2018-today

| | Return/yr | Sharpe | Worst drop | Alpha vs frozen rule | Alpha vs buy & hold |
|---|---|---|---|---|---|
| Frozen 28-day rule (today's bot) | +50.8% | 1.07 | 61% | – | +26.5% (t 2.64) |
| C1 walk-forward, expanding | +17.3% | 0.54 | 58% | -12.4% (t -1.78) | +4.1% (t 0.46) |
| C2 walk-forward, rolling 3y | +18.5% | 0.58 | 52% | -10.3% (t -1.47) | +5.3% (t 0.60) |
| C3 ens5 (fixed) | +46.8% | 1.03 | 59% | -0.2% (t -0.04) | +22.7% (t 2.62) |
| C4 28-day + vol target (fixed) | +30.1% | 0.98 | 39% | -1.1% (t -0.41) | +14.6% (t 2.25) |
| C5 ens5 + vol target (fixed) | +27.6% | 0.94 | 38% | -1.4% (t -0.40) | +12.1% (t 2.14) |
| Best in hindsight: ema10>30 (not a real option) | +59.7% | 1.20 | 53% | +7.7% (t 1.84) | +32.5% (t 3.16) |
| Buy and hold, equal money | +21.2% | 0.62 | 88% | -13.9% (t -0.84) | +0.0% (t 2.25) |

### First half 2018-2021

| | Return/yr | Sharpe | Worst drop | Alpha vs frozen rule | Alpha vs buy & hold |
|---|---|---|---|---|---|
| Frozen 28-day rule (today's bot) | +173.4% | 2.14 | 39% | – | +46.7% (t 2.84) |
| C1 walk-forward, expanding | +43.3% | 1.09 | 50% | -17.3% (t -1.41) | +1.3% (t 0.10) |
| C2 walk-forward, rolling 3y | +43.3% | 1.09 | 50% | -17.3% (t -1.41) | +1.3% (t 0.10) |
| C3 ens5 (fixed) | +156.9% | 2.05 | 40% | -1.4% (t -0.23) | +38.3% (t 2.73) |
| C4 28-day + vol target (fixed) | +76.0% | 2.07 | 24% | +0.4% (t 0.11) | +25.2% (t 2.68) |
| C5 ens5 + vol target (fixed) | +70.0% | 1.97 | 25% | -0.5% (t -0.10) | +20.6% (t 2.47) |
| Best in hindsight: ema10>30 (not a real option) | +185.1% | 2.18 | 35% | +5.9% (t 0.91) | +50.8% (t 2.94) |
| Buy and hold, equal money | +156.8% | 1.50 | 74% | -12.2% (t -0.46) | +0.0% (t 2.16) |

### Second half 2022-today

| | Return/yr | Sharpe | Worst drop | Alpha vs frozen rule | Alpha vs buy & hold |
|---|---|---|---|---|---|
| Frozen 28-day rule (today's bot) | -2.2% | 0.04 | 61% | – | +6.6% (t 0.52) |
| C1 walk-forward, expanding | +1.3% | 0.11 | 58% | +2.7% (t 0.46) | +8.5% (t 0.67) |
| C2 walk-forward, rolling 3y | +3.2% | 0.15 | 52% | +3.9% (t 0.54) | +9.2% (t 0.74) |
| C3 ens5 (fixed) | -2.3% | 0.01 | 59% | -0.8% (t -0.16) | +5.8% (t 0.53) |
| C4 28-day + vol target (fixed) | +4.4% | 0.15 | 39% | +3.1% (t 1.00) | +7.6% (t 0.84) |
| C5 ens5 + vol target (fixed) | +3.6% | 0.11 | 38% | +1.9% (t 0.45) | +6.4% (t 0.82) |
| Best in hindsight: ema10>30 (not a real option) | +4.8% | 0.21 | 53% | +6.5% (t 1.17) | +12.6% (t 1.00) |
| Buy and hold, equal money | -29.9% | -0.19 | 85% | -15.3% (t -0.72) | +0.0% (t 0.46) |

### Walk-forward picks (setting, its Sharpe on the data before)

| Year | C1 expanding | C2 rolling 3y |
|---|---|---|
| 2018 | mom7 (picked on under a year of data) | mom7 (picked on under a year of data) |
| 2019 | ema50>200+vt (picked on under a year of data) | ema50>200+vt (picked on under a year of data) |
| 2020 | px>vwap100 (1.04) | px>vwap100 (1.04) |
| 2021 | px>vwap100+vt (1.59) | px>vwap100+vt (1.59) |
| 2022 | px>vwap30 (2.19) | px>vwap30 (2.75) |
| 2023 | px>vwap50 (1.67) | px>vwap30 (2.26) |
| 2024 | px>vwap50 (1.70) | px>ema30 (1.93) |
| 2025 | px>vwap30 (1.50) | px>vwap100+vt (0.67) |
| 2026 | ema10>30 (1.29) | ema10>30+vt (0.76) |

### All 56 settings, Sharpe 2018-today (frozen rule: 1.07, buy & hold: 0.62)

ema10>30 1.20, px>vwap50 1.17, ema10>50 1.15, px>vwap30 1.15, ema20>50 1.13, px>vwap100 1.12, ema10>30+vt 1.12, mix 1.11, ema20>50+vt 1.09, px>vwap100+vt 1.09, ema10>50+vt 1.08, px>vwap50+vt 1.08, mom28 1.07, px>ema50 1.06, mom42 1.06, mix+vt 1.06, ema5>20 1.05, px>ema100 1.04, ens5 1.03, px>vwap30+vt 1.03, px>ema50+vt 1.01, px>ema100+vt 1.01, px>ema30 1.01, mom28+vt 0.98, px>vwap20 0.96, ema5>20+vt 0.95, mom42+vt 0.94, ens5+vt 0.94, px>ema200+vt 0.94, px>ema30+vt 0.93, px>ema20 0.93, mom14 0.92, px>ema200 0.91, ema20>100 0.91, ema20>100+vt 0.90, mom21 0.89, px>vwap20+vt 0.87, px>ema20+vt 0.85, mom56 0.84, mom14+vt 0.83, mom21+vt 0.78, mom56+vt 0.76, mom84 0.74, mom112 0.73, mom112+vt 0.70, mom84+vt 0.67, ema50>200 0.66, ema50>200+vt 0.64, mom10 0.61, px>vwap10 0.58, px>ema10 0.56, px>vwap10+vt 0.53, mom10+vt 0.52, mom7 0.51, px>ema10+vt 0.49, mom7+vt 0.47

## Verdict

- **C1 walk-forward, expanding: fail.** Alpha over the frozen rule -0.5%/yr (t -0.09, bar 2.33); halves +4.5% / -2.1%; check universe -12.4% (t -1.78).
- **C2 walk-forward, rolling 3y: fail.** Alpha over the frozen rule +5.1%/yr (t 0.73, bar 2.33); halves +17.5% / +0.4%; check universe -10.3% (t -1.47).
- **C3 ens5 (fixed): fail.** Alpha over the frozen rule -2.2%/yr (t -0.50, bar 2.33); halves -0.6% / -3.1%; check universe -0.2% (t -0.04).
- **C4 28-day + vol target (fixed): fail.** Alpha over the frozen rule +1.1%/yr (t 0.33, bar 2.33); halves +3.0% / +2.6%; check universe -1.1% (t -0.41).
- **C5 ens5 + vol target (fixed): fail.** Alpha over the frozen rule +0.8%/yr (t 0.18, bar 2.33); halves +4.5% / +0.5%; check universe -1.4% (t -0.40).
