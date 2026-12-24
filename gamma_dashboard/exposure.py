"""Gamma exposure maths.

Gamma exposure (GEX) here means: how many dollars of delta the assumed
dealer book gains for a 1% rise in the underlying.

    GEX = sign x gamma x open interest x 100 x spot^2 x 0.01

The 100 is shares per contract and the 0.01 turns a one point delta
change into a 1% move, so they cancel and GEX simplifies to
sign x gamma x open interest x spot^2. The long form stays in the code
so the units are visible.

Positive net GEX means dealers are long gamma under the sign convention
in model.py: they sell into rises and buy into falls to stay hedged,
which tends to damp moves. Negative net GEX means short gamma: hedging
trades go with the move and can amplify it. Tends to, can. Open interest
does not reveal who holds what, so treat the sign as a stated assumption.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import greeks
from .model import CONTRACT_MULTIPLIER, Chain, Contract


def contract_gex(chain: Chain, contract: Contract,
                 spot: float | None = None) -> float:
    """Signed gamma exposure of one contract line, dollars per 1% move."""
    s = chain.spot if spot is None else spot
    g = greeks.gamma(s, contract.strike, contract.years, contract.vol,
                     chain.rate)
    return (contract.sign * g * contract.open_interest
            * CONTRACT_MULTIPLIER * s * s * 0.01)


def contract_delta_shares(chain: Chain, contract: Contract,
                          spot: float | None = None) -> float:
    """Signed dealer delta in shares for one contract line."""
    s = chain.spot if spot is None else spot
    d = greeks.delta(s, contract.strike, contract.years, contract.vol,
                     contract.option_type, chain.rate)
    return contract.sign * d * contract.open_interest * CONTRACT_MULTIPLIER


@dataclass
class StrikeRow:
    strike: float
    call_oi: int
    put_oi: int
    call_gex: float
    put_gex: float

    @property
    def net_gex(self) -> float:
        return self.call_gex + self.put_gex

    @property
    def gross_gex(self) -> float:
        return abs(self.call_gex) + abs(self.put_gex)


def by_strike(chain: Chain, spot: float | None = None) -> list[StrikeRow]:
    rows: dict[float, StrikeRow] = {}
    for c in chain.contracts:
        row = rows.setdefault(c.strike, StrikeRow(c.strike, 0, 0, 0.0, 0.0))
        gex = contract_gex(chain, c, spot)
        if c.option_type == "call":
            row.call_oi += c.open_interest
            row.call_gex += gex
        else:
            row.put_oi += c.open_interest
            row.put_gex += gex
    return [rows[k] for k in sorted(rows)]


def by_expiry(chain: Chain) -> list[dict]:
    out = []
    for days in chain.expiries:
        contracts = [c for c in chain.contracts if c.expiry_days == days]
        out.append({
            "expiry_days": days,
            "contracts": len(contracts),
            "open_interest": sum(c.open_interest for c in contracts),
            "net_gex": sum(contract_gex(chain, c) for c in contracts),
            "gross_gex": sum(abs(contract_gex(chain, c)) for c in contracts),
        })
    return out


def total_gex(chain: Chain, spot: float | None = None) -> float:
    return sum(contract_gex(chain, c, spot) for c in chain.contracts)


def gross_gex(chain: Chain) -> float:
    return sum(abs(contract_gex(chain, c)) for c in chain.contracts)


def call_wall(chain: Chain) -> StrikeRow:
    """Strike with the largest call gamma exposure. Not the same as the
    strike with the most call open interest, because gamma fades away
    from the money."""
    return max(by_strike(chain), key=lambda r: r.call_gex)


def put_wall(chain: Chain) -> StrikeRow:
    """Strike with the largest put gamma exposure (most negative)."""
    return min(by_strike(chain), key=lambda r: r.put_gex)


def net_delta_shares(chain: Chain) -> float:
    return sum(contract_delta_shares(chain, c) for c in chain.contracts)


def hedge_flow(chain: Chain, move_pct: float) -> dict:
    """Rough hedge trade if spot moves move_pct percent, gamma held fixed.

    Dealer delta changes by about GEX x move_pct dollars. To get back to
    neutral they trade the opposite way. Positive shares means buying.
    This is a straight line approximation: gamma itself moves as spot
    moves, which the profile command shows.
    """
    delta_dollars = total_gex(chain) * move_pct
    shares = -delta_dollars / chain.spot
    return {
        "move_pct": move_pct,
        "delta_change_dollars": delta_dollars,
        "hedge_shares": shares,
        "hedge_dollars": shares * chain.spot,
        "direction": "buy" if shares > 0 else "sell" if shares < 0 else "none",
    }


def profile(chain: Chain, low_pct: float = -10.0, high_pct: float = 10.0,
            steps: int = 21) -> list[dict]:
    """Net GEX if spot were at each level, IV and expiry held fixed."""
    if steps < 2:
        raise ValueError("steps must be at least 2")
    out = []
    for i in range(steps):
        pct = low_pct + (high_pct - low_pct) * i / (steps - 1)
        spot = chain.spot * (1 + pct / 100.0)
        out.append({"move_pct": pct, "spot": spot,
                    "net_gex": total_gex(chain, spot)})
    return out


def gamma_flip(chain: Chain, low_pct: float = -20.0,
               high_pct: float = 20.0) -> float | None:
    """Spot level where net GEX crosses zero, or None if it never does
    inside the scanned range. Bisection on the profile function, so the
    answer is a real root of the model, not a grid point."""
    points = profile(chain, low_pct, high_pct, steps=81)
    for a, b in zip(points, points[1:]):
        if a["net_gex"] == 0:
            return a["spot"]
        if (a["net_gex"] < 0) != (b["net_gex"] < 0):
            lo, hi = a["spot"], b["spot"]
            lo_negative = a["net_gex"] < 0
            for _ in range(60):
                mid = (lo + hi) / 2.0
                if (total_gex(chain, mid) < 0) == lo_negative:
                    lo = mid
                else:
                    hi = mid
            return (lo + hi) / 2.0
    return None


def summary(chain: Chain) -> dict:
    rows = by_strike(chain)
    net = total_gex(chain)
    gross = gross_gex(chain)
    flip = gamma_flip(chain)
    top = max(rows, key=lambda r: r.gross_gex)
    return {
        "underlying": chain.underlying,
        "spot": chain.spot,
        "rate_pct": chain.rate_pct,
        "contracts": len(chain.contracts),
        "expiries": chain.expiries,
        "net_gex": net,
        "gross_gex": gross,
        "regime": "long gamma" if net > 0 else "short gamma" if net < 0
                  else "flat",
        "call_wall_strike": call_wall(chain).strike,
        "call_wall_gex": call_wall(chain).call_gex,
        "put_wall_strike": put_wall(chain).strike,
        "put_wall_gex": put_wall(chain).put_gex,
        "gamma_flip": flip,
        "flip_distance_pct": (None if flip is None
                              else (flip / chain.spot - 1) * 100),
        "net_delta_shares": net_delta_shares(chain),
        "top_strike": top.strike,
        "top_strike_share_pct": (top.gross_gex / gross * 100) if gross else 0.0,
        "call_oi": sum(c.open_interest for c in chain.contracts
                       if c.option_type == "call"),
        "put_oi": sum(c.open_interest for c in chain.contracts
                      if c.option_type == "put"),
    }
