"""Black-Scholes delta and charm (delta change per calendar day), plus dollar exposure.

Run `python charm.py` for the self-check.
"""
import math


def _cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_delta(S, K, T, iv, r, call):
    """Black-Scholes delta, no dividends. T in years, iv and r as decimals."""
    d1 = (math.log(S / K) + (r + 0.5 * iv * iv) * T) / (iv * math.sqrt(T))
    return _cdf(d1) if call else _cdf(d1) - 1


def charm_per_day(S, K, T, iv, r, call):
    """How much delta changes if one calendar day passes, stock price and IV held constant."""
    h = min(1 / 365, T / 2)  # 0DTE: step less than the time left, then scale up to one day
    return (bs_delta(S, K, T - h, iv, r, call) - bs_delta(S, K, T, iv, r, call)) / h / 365


def bs_gamma(S, K, T, iv, r):
    """Black-Scholes gamma (same for calls and puts)."""
    sT = iv * math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * iv * iv) * T) / sT
    return math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi) / (S * sT)


def add_charm(df, S, T, r):
    """df has columns type, strike, iv, oi. Adds charm (per day), exposure ($ of delta per day) and gex.

    gex uses Trade Echo's dealer convention, an assumption: calls +, puts -, in $ of delta per 1% move.
    """
    df = df.copy()
    rows = list(zip(df["type"], df["strike"], df["iv"]))
    df["charm"] = [charm_per_day(S, k, T, iv, r, t == "call") for t, k, iv in rows]
    df["exposure"] = df["charm"] * df["oi"] * 100 * S
    sign = df["type"].map({"call": 1, "put": -1})
    df["gex"] = sign * [bs_gamma(S, k, T, iv, r) for _, k, iv in rows] * df["oi"] * 100 * S * S * 0.01
    return df


def total_gex(df, spot, T, r):
    """Total dealer gamma if the stock were at `spot` (same contracts, IV and time)."""
    return sum((1 if t == "call" else -1) * bs_gamma(spot, k, T, iv, r) * oi
               for t, k, iv, oi in zip(df["type"], df["strike"], df["iv"], df["oi"])) * 100 * spot * spot * 0.01


def gamma_flip(df, S, T, r, lo, hi, n=81):
    """Price between lo and hi where total dealer gamma changes sign, nearest to S. None if it never does."""
    grid = [lo + (hi - lo) * i / (n - 1) for i in range(n)]
    g = [total_gex(df, x, T, r) for x in grid]
    flips = [a - ga * (b - a) / (gb - ga) for a, b, ga, gb in zip(grid, grid[1:], g, g[1:]) if ga * gb < 0]
    return min(flips, key=lambda x: abs(x - S)) if flips else None


if __name__ == "__main__":
    def analytic(S, K, T, iv, r):  # closed-form charm, q=0, per calendar day
        sT = iv * math.sqrt(T)
        d1 = (math.log(S / K) + (r + 0.5 * iv * iv) * T) / sT
        pdf = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi)
        return -pdf * (2 * r * T - (d1 - sT) * sT) / (2 * T * sT) / 365

    for K in (90, 100, 110):
        num, ref = charm_per_day(100, K, 30 / 365, 0.3, 0.04, True), analytic(100, K, 30 / 365, 0.3, 0.04)
        assert abs(num - ref) <= 0.03 * abs(ref) + 1e-6, (K, num, ref)
        assert abs(charm_per_day(100, K, 30 / 365, 0.3, 0.04, False) - num) < 1e-12  # put charm = call charm
    assert charm_per_day(100, 110, 30 / 365, 0.3, 0.04, True) < 0   # OTM call: delta decays toward 0
    assert charm_per_day(100, 90, 30 / 365, 0.3, 0.04, True) > 0    # ITM call: delta grows toward 1
    assert math.isfinite(charm_per_day(100, 101, 0.5 / 365 / 6.5, 0.2, 0.04, True))  # 30 min left
    for K in (90, 100, 110):  # gamma = slope of delta in price
        fd = (bs_delta(100.01, K, 0.1, 0.3, 0.04, True) - bs_delta(99.99, K, 0.1, 0.3, 0.04, True)) / 0.02
        assert abs(bs_gamma(100, K, 0.1, 0.3, 0.04) - fd) < 1e-5, K
    import pandas as pd
    g = add_charm(pd.DataFrame({"type": ["call", "put"], "strike": [100, 100], "iv": [0.3, 0.3], "oi": [10, 10]}),
                  100, 0.1, 0.04)["gex"]
    assert g[0] > 0 and abs(g[0] + g[1]) < 1e-9  # calls +, puts -, same size
    # flip: puts below, calls above -> gamma negative low, positive high, crossing in between
    two = pd.DataFrame({"type": ["put", "call"], "strike": [90, 110], "iv": [0.3, 0.3], "oi": [10, 10]})
    f = gamma_flip(two, 100, 0.1, 0.04, 80, 120)
    assert f is not None and 90 < f < 110 and abs(total_gex(two, f, 0.1, 0.04)) < 1, f
    assert gamma_flip(two.iloc[[1]], 100, 0.1, 0.04, 80, 120) is None  # calls only: never negative
    print("charm, gamma and flip self-check OK")
