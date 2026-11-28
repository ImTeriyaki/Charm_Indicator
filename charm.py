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


def add_charm(df, S, T, r):
    """df has columns type, strike, iv, oi. Adds charm (per day) and exposure ($ of delta per day)."""
    df = df.copy()
    df["charm"] = [charm_per_day(S, k, T, iv, r, t == "call") for t, k, iv in zip(df["type"], df["strike"], df["iv"])]
    df["exposure"] = df["charm"] * df["oi"] * 100 * S
    return df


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
    print("charm self-check OK")
