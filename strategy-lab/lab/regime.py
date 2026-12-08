"""Regime detection: a two-state Markov-switching model of daily returns (a calm state and a stormy, high-volatility
state), the standard textbook regime model (Hamilton 1989).

No look-ahead: the model's parameters are fitted on the TRAINING bars only, and the probability of being in the stormy
state at bar i is the *filtered* probability, which uses returns up to bar i and nothing after it. (The more familiar
"smoothed" probabilities use the whole sample and would leak the future; they are never used here.)
If statsmodels is missing or the fit fails, a simple fallback is used: the share of the last 20 days' volatility above its
1-year median.
"""
import math
import warnings

_FIT = {}  # (symbol, train_end) -> fitted parameters, so a replay does not refit on every step


def _fallback(c):
    n = len(c)
    r = [0.0] + [c[i] / c[i - 1] - 1 for i in range(1, n)]
    vol = [None] * n
    for i in range(20, n):
        w = r[i - 19:i + 1]
        m = sum(w) / 20
        vol[i] = math.sqrt(sum((x - m) ** 2 for x in w) / 19)
    out = [0.0] * n
    for i in range(n):
        h = [v for v in vol[max(0, i - 252):i] if v is not None]
        if vol[i] is not None and len(h) >= 60:
            med = sorted(h)[len(h) // 2]
            out[i] = max(0.0, min(1.0, (vol[i] / med - 0.8) / 0.8))
    return out


def storm_prob(c, train_end, key=None):
    """Probability (0-1) that bar i is in the stormy regime, known at the close of bar i. Same length as c."""
    if len(c) < 300 or train_end < 300:
        return _fallback(c)
    try:
        import numpy as np
        from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression
        r = np.diff(np.log(np.asarray(c, dtype=float))) * 100
        k = (key, train_end)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            if k not in _FIT:
                fit = MarkovRegression(r[:train_end - 1], k_regimes=2, switching_variance=True).fit(disp=False)
                names = fit.model.param_names
                sig = [i for i, nme in enumerate(names) if "sigma2" in nme]
                _FIT[k] = (np.asarray(fit.params), int(np.argmax(np.asarray(fit.params)[sig])))
            params, storm = _FIT[k]
            f = MarkovRegression(r, k_regimes=2, switching_variance=True).filter(params)
        p = np.asarray(f.filtered_marginal_probabilities)[:, storm]
        return [0.0] + [float(x) for x in p]  # return j is known at the close of bar j+1
    except Exception:
        return _fallback(c)
