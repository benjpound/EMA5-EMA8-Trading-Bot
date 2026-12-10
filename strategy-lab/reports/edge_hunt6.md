# Round 6: the crypto trend rule on other crash-prone assets (pre-registered)

This protocol was written and committed before any of its numbers were run (see git history).

Why: the crypto edge comes from stepping aside before crashes. Han, Yang and Zhou (2013, JFQA) found moving-average
timing pays most on the most volatile assets. So test the same idea, untuned, on other volatile assets Alpaca trades.

Universes (fixed now, before looking at any result):
  U1 volatile sector, theme and country ETFs: XBI SMH KRE XME GDX GDXJ TAN URA LIT EWZ TUR XOP OIH ITB IBB FXI ARKK KWEB
  U2 3x leveraged ETFs: TQQQ UPRO SOXL TNA FAS ERX LABU NUGT TECL CURE DRN YINN EDC UDOW FNGU
Rules:
  T1 the frozen crypto rule on U1: hold while the price is above where it was 28 days ago, else T-bills.
  T2 the frozen crypto rule on U2.
  T3 Han-Yang-Zhou: hold while the price is above its 10-day average, else T-bills, on U1 and U2 together.
Execution as in every earlier round: decide on the close, trade at the next close, 0.05% per side, idle cash earns
T-bills, equal money per asset. An asset joins once its signal exists. Delisted funds are missing (survivors only);
that hurts trend rules, whose job is to dodge the crashes that close funds.

Test period 2013-01-01 to today. Pass, for each rule: alpha over holding the same assets (equal money; Newey-West 5 lags)
with t >= 2.39 (Bonferroni for 3 rules, as in round 3); alpha positive on at least 2/3 of the assets; positive in
both halves (2013-2019 and 2020-today); still positive at double costs. 2006-2012 is reported where data exists.
Reported, not tested: the same rule on SPY and QQQ for contrast, and how the passing rule would mix with the crypto rule.

## T1: frozen 28-day rule on volatile sector, theme and country ETFs

- **Test period 2013-today:** rule +7.8%/yr, Sharpe 0.53, worst drop 23%; holding the same assets +9.6%/yr, Sharpe 0.44, worst drop 42%.
- **Alpha over holding:** +2.5%/yr, t 1.19 (bar 2.39), beta 0.40.
- **Halves:** 2013-2019 -0.1%/yr (t -0.04); 2020-today +5.0%/yr (t 1.50).
- **Double costs:** alpha +1.5%/yr (t 0.72).
- **Assets with positive alpha:** 11/18: GDXJ +8%, URA +7%, KWEB +6%, TAN +6%, LIT +6%, GDX +6%, ARKK +4%, XME +2%, TUR +1%, OIH +1%, ITB +0%, FXI -1%, SMH -1%, EWZ -1%, XBI -1%, XOP -2%, IBB -3%, KRE -3%
- **Before 2013 (where data exists):** alpha -0.6%/yr (t -0.19).
- **Verdict: fail.**

## T2: frozen 28-day rule on 3x leveraged ETFs

- **Test period 2013-today:** rule +12.9%/yr, Sharpe 0.52, worst drop 39%; holding the same assets +22.0%/yr, Sharpe 0.61, worst drop 77%.
- **Alpha over holding:** +2.8%/yr, t 0.54 (bar 2.39), beta 0.36.
- **Halves:** 2013-2019 -2.3%/yr (t -0.40); 2020-today +6.6%/yr (t 0.82).
- **Double costs:** alpha +1.8%/yr (t 0.35).
- **Assets with positive alpha:** 7/15: NUGT +23%, FNGU +21%, YINN +4%, FAS +3%, EDC +3%, SOXL +3%, TECL +1%, UDOW -0%, UPRO -1%, LABU -2%, CURE -2%, TQQQ -2%, ERX -3%, DRN -4%, TNA -5%
- **Before 2013 (where data exists):** alpha -5.1%/yr (t -0.37).
- **Verdict: fail.**

## T3: price above its 10-day average, both universes

- **Test period 2013-today:** rule +7.3%/yr, Sharpe 0.38, worst drop 37%; holding the same assets +16.3%/yr, Sharpe 0.56, worst drop 59%.
- **Alpha over holding:** -0.5%/yr, t -0.15 (bar 2.39), beta 0.38.
- **Halves:** 2013-2019 +0.2%/yr (t 0.07); 2020-today -1.5%/yr (t -0.29).
- **Double costs:** alpha -2.7%/yr (t -0.83).
- **Assets with positive alpha:** 15/33: FNGU +12%, GDXJ +9%, UDOW +4%, ERX +4%, UPRO +4%, LIT +3%, NUGT +3%, FAS +2%, XME +2%, KWEB +2%, TQQQ +1%, URA +1%, KRE +1%, XOP +1%, ARKK +0%, CURE -1%, OIH -1%, EWZ -1%, TNA -1%, SMH -1%, TECL -1%, TUR -2%, GDX -2%, TAN -4%, FXI -5%, YINN -5%, ITB -5%, IBB -5%, DRN -5%, EDC -6%, XBI -7%, SOXL -10%, LABU -18%
- **Before 2013 (where data exists):** alpha -12.8%/yr (t -3.40).
- **Verdict: fail.**

## For contrast (not tested): the 28-day rule on calmer markets

- SPY: rule +5.9%/yr, Sharpe 0.43, worst drop 22%; holding +14.3%/yr, Sharpe 0.77, worst drop 34%; alpha -0.6%/yr (t -0.25).
- QQQ: rule +8.2%/yr, Sharpe 0.51, worst drop 25%; holding +19.0%/yr, Sharpe 0.84, worst drop 35%; alpha -0.5%/yr (t -0.18).

## Verdict

- **T1: fail** (alpha +2.5%/yr, t 1.19).
- **T2: fail** (alpha +2.8%/yr, t 0.54).
- **T3: fail** (alpha -0.5%/yr, t -0.15).
