# Edge hunt, round 2 (pre-registered)

Pass = alpha t >= 2 (P1), above the multiple-testing bar (P2: US 2.96, crypto 2.24), replicates (P3), still positive at 2x costs (P4).

| Candidate | Rule | Test per year | Sharpe | Worst drop | Benchmark per year | Alpha/yr | t | Beta | P1 | P2 | P3 | P4 | PASS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| H1 Crypto trend (BTC) | 28-day | +42.8% | 1.01 | 58% | +31.5% | +21.3% | +1.84 | 0.46 | ✗ | ✗ | ✗ | ✓ | **fail** |
| H2 Crypto cross-sectional momentum | 4-week | +39.2% | 0.77 | 94% | +39.3% | +7.5% | +0.46 | 1.03 | ✗ | ✗ | ✗ | ✗ | **fail** |
| H3 Volatility term structure (SVXY) | VIX < VIX3M | +12.0% | 0.45 | 66% | +14.3% | +0.0% | +0.00 | 1.46 | ✗ | ✗ | ✗ | ✗ | **fail** |
| H4 Pension rebalancing | last 4 days when stocks trail bonds | +4.7% | 0.57 | 6% | +14.3% | +1.7% | +1.47 | 0.09 | ✗ | ✗ | ✓ | ✓ | **fail** |
| H5 Pre-holiday | day before holidays | +2.2% | 0.16 | 6% | +14.3% | +0.1% | +0.26 | 0.02 | ✗ | ✗ | ✗ | ✗ | **fail** |
| H6 Halloween | Nov-Apr | +7.5% | 0.47 | 34% | +14.3% | -1.9% | -0.87 | 0.64 | ✗ | ✗ | ✓ | ✗ | **fail** |
| H7 Leveraged trend | SSO above 200-day | +15.1% | 0.64 | 42% | +14.3% | +2.3% | +0.48 | 0.98 | ✗ | ✗ | ✓ | ✓ | **fail** |

**H1 Crypto trend (BTC)**
- Replication (alpha/yr, t): ETH-USD +30.4% (+2.1), XRP-USD +14.9% (+0.9), LTC-USD -1.2% (-0.1), BCH-USD -6.3% (-0.4), ADA-USD +37.8% (+2.2), XLM-USD -1.4% (-0.1), EOS-USD +4.5% (+0.3), TRX-USD -4.6% (-0.3), DOGE-USD +12.5% (+0.6), LINK-USD +3.0% (+0.2), XMR-USD -13.6% (-0.9), DASH-USD -5.8% (-0.3), ETC-USD +37.8% (+2.1), NEO-USD +19.0% (+1.1), ZEC-USD +25.7% (+1.2)
- Alpha at 2x costs: +12.9%/yr

**H2 Crypto cross-sectional momentum**
- Halves: first -2.3%/yr (t -0.1), second +15.6%/yr (t +0.7)
- Alpha at 2x costs: -3.9%/yr

**H3 Volatility term structure (SVXY)**
- Halves: first -6.5%/yr (t -0.5), second -4.0%/yr (t -0.4)
- Against holding SVXY all the time: alpha +5.8%/yr (t +0.7)
- Alpha at 2x costs: -0.6%/yr

**H4 Pension rebalancing**
- Halves: first +2.3%/yr (t +1.6), second +0.9%/yr (t +0.5)
- 1991-2012 alpha +2.7%/yr (t +2.0)
- Alpha at 2x costs: +1.4%/yr

**H5 Pre-holiday**
- Replication (alpha/yr, t): QQQ -0.1% (-0.1), IWM +1.2% (+1.7)
- Alpha at 2x costs: -0.8%/yr

**H6 Halloween**
- Replication (alpha/yr, t): EFA +2.0% (+0.9), EWJ -0.5% (-0.2), EWG +3.0% (+1.1), EWU +3.5% (+1.5), EWC +1.1% (+0.4), EWA +2.0% (+0.7), EWL +2.2% (+1.0), EWQ +3.0% (+1.1), EWI +2.9% (+0.9), EWP +3.2% (+1.1), EWN +1.9% (+0.7), EWD +3.1% (+1.1)
- Since publication: alpha +0.3%/yr (t +0.2)
- Alpha at 2x costs: -2.1%/yr

**H7 Leveraged trend**
- Replication (alpha/yr, t): QLD vs QQQ +4.1% (+0.8), UPRO vs SPY +3.6% (+0.5), TQQQ vs QQQ +6.5% (+0.8)
- Since publication: alpha +2.5%/yr (t +0.4)
- Alpha at 2x costs: +2.0%/yr

Design-period choices (counted trials): H1 L=7: +0.83, H1 L=14: +1.26, H1 L=28: +1.34, H1 L=56: +1.16, H2 L=1w: -0.98, H2 L=2w: +0.04, H2 L=4w: +0.98
