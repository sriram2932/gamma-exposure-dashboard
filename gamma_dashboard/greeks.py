"""Black-Scholes delta and gamma, standard library only.

European options, no dividends. Gamma is the same for a call and a put at
the same strike and expiry, which is why the sign in this project comes
from the assumed dealer position, not from the option type alone.
"""

from __future__ import annotations

import math


def norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _check(spot: float, strike: float, years: float, vol: float) -> None:
    if spot <= 0:
        raise ValueError("spot must be positive")
    if strike <= 0:
        raise ValueError("strike must be positive")
    if years <= 0:
        raise ValueError("time to expiry must be positive")
    if vol <= 0:
        raise ValueError("volatility must be positive")


def d1(spot: float, strike: float, years: float, vol: float,
       rate: float = 0.04) -> float:
    _check(spot, strike, years, vol)
    return (math.log(spot / strike) + (rate + 0.5 * vol * vol) * years) / (
        vol * math.sqrt(years))


def gamma(spot: float, strike: float, years: float, vol: float,
          rate: float = 0.04) -> float:
    """Change in delta for a one point move in the underlying, per share."""
    _check(spot, strike, years, vol)
    return norm_pdf(d1(spot, strike, years, vol, rate)) / (
        spot * vol * math.sqrt(years))


def delta(spot: float, strike: float, years: float, vol: float,
          option_type: str, rate: float = 0.04) -> float:
    """Call delta in (0, 1), put delta in (-1, 0). No dividend yield."""
    _check(spot, strike, years, vol)
    kind = option_type.strip().lower()
    if kind not in ("call", "put"):
        raise ValueError("option_type must be call or put")
    value = norm_cdf(d1(spot, strike, years, vol, rate))
    return value if kind == "call" else value - 1.0
