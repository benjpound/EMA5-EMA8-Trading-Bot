"""Is the edge real? Backtests overstate. Three corrections from the statistics literature (Bailey and Lopez de Prado):

* Probabilistic Sharpe Ratio (PSR): the probability that the true Sharpe is above a benchmark, given how many bars were
  measured and how skewed and fat-tailed the returns are. A Sharpe of 1 over 60 days is close to a coin flip.
* Deflated Sharpe Ratio (DSR): the same, but the benchmark is the best Sharpe you would expect from pure luck after N
  tries. The lab runs thousands of backtests, so the best of them look good by chance; DSR asks whether this one beats that.
* Minimum track record length: how many bars of this performance are needed before it is 95% likely to be real.
"""
import math
from statistics import NormalDist

N01 = NormalDist()
EULER = 0.5772156649


def moments(rets):
    n = len(rets)
    if n < 3:
        return 0.0, 0.0, 3.0, n
    m = sum(rets) / n
    v = sum((x - m) ** 2 for x in rets) / (n - 1)
    sd = math.sqrt(v)
    if sd < 1e-12:
        return 0.0, 0.0, 3.0, n
    sk = sum(((x - m) / sd) ** 3 for x in rets) / n
    ku = sum(((x - m) / sd) ** 4 for x in rets) / n
    return m / sd, sk, ku, n


def psr(rets, sr0=0.0):
    """P(true per-bar Sharpe > sr0)."""
    sr, sk, ku, n = moments(rets)
    if n < 10:
        return 0.5
    den = 1 - sk * sr + (ku - 1) / 4 * sr * sr
    if den <= 0:
        return 0.5
    return N01.cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(den))


def expected_max_sharpe(n_bars, n_trials):
    """Per-bar Sharpe that the best of n_trials skill-less strategies would show by luck over n_bars."""
    if n_trials <= 1 or n_bars < 3:
        return 0.0
    z = (1 - EULER) * N01.inv_cdf(1 - 1 / n_trials) + EULER * N01.inv_cdf(1 - 1 / (n_trials * math.e))
    return z / math.sqrt(n_bars - 1)


def dsr(rets, n_trials):
    """P(this beats the luckiest of n_trials coin-flip strategies)."""
    return psr(rets, expected_max_sharpe(len(rets), n_trials))


def min_track_record(rets, sr0=0.0, conf=0.95):
    sr, sk, ku, n = moments(rets)
    if sr <= sr0:
        return None
    return int(1 + (1 - sk * sr + (ku - 1) / 4 * sr * sr) * (N01.inv_cdf(conf) / (sr - sr0)) ** 2)
