"""Options chain model: loading and validation.

A chain file is JSON or CSV. JSON carries the spot and rate next to the
contracts. CSV carries one contract per row and takes spot and rate from
comment lines at the top, like:

    # underlying: Sample Index
    # spot: 5000
    # rate_pct: 4.0

Both sample files hold the same chain, and a test checks they agree.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from pathlib import Path

CONTRACT_MULTIPLIER = 100  # shares per contract, the usual equity size


@dataclass(frozen=True)
class Contract:
    strike: float
    option_type: str  # "call" or "put"
    expiry_days: int
    open_interest: int
    iv_pct: float  # implied volatility, percent a year

    @property
    def years(self) -> float:
        return self.expiry_days / 365.0

    @property
    def vol(self) -> float:
        return self.iv_pct / 100.0

    @property
    def sign(self) -> int:
        """Assumed dealer position sign.

        This project follows the common gamma exposure convention:
        dealers are treated as long calls and short puts, so call gamma
        counts positive and put gamma counts negative. Nobody can see
        the real dealer book from open interest alone, so this is an
        assumption, stated in the README and in every report.
        """
        return 1 if self.option_type == "call" else -1


@dataclass
class Chain:
    underlying: str
    spot: float
    rate_pct: float
    contracts: list[Contract] = field(default_factory=list)

    @property
    def rate(self) -> float:
        return self.rate_pct / 100.0

    @property
    def strikes(self) -> list[float]:
        return sorted({c.strike for c in self.contracts})

    @property
    def expiries(self) -> list[int]:
        return sorted({c.expiry_days for c in self.contracts})


def _contract_from_row(row: dict) -> Contract:
    kind = str(row["option_type"]).strip().lower()
    if kind not in ("call", "put"):
        raise ValueError(f"option_type must be call or put, got {kind!r}")
    return Contract(
        strike=float(row["strike"]),
        option_type=kind,
        expiry_days=int(row["expiry_days"]),
        open_interest=int(row["open_interest"]),
        iv_pct=float(row["iv_pct"]),
    )


def load_chain(path: str | Path) -> Chain:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix.lower() == ".json":
        raw = json.loads(text)
        chain = Chain(
            underlying=str(raw.get("underlying", "Sample underlying")),
            spot=float(raw["spot"]),
            rate_pct=float(raw.get("rate_pct", 4.0)),
            contracts=[_contract_from_row(r) for r in raw["contracts"]],
        )
    elif path.suffix.lower() == ".csv":
        meta: dict[str, str] = {}
        body_lines = []
        for line in text.splitlines():
            if line.startswith("#"):
                key, _, value = line[1:].partition(":")
                meta[key.strip().lower()] = value.strip()
            else:
                body_lines.append(line)
        if "spot" not in meta:
            raise ValueError("CSV chain needs a '# spot:' comment line")
        reader = csv.DictReader(io.StringIO("\n".join(body_lines)))
        chain = Chain(
            underlying=meta.get("underlying", "Sample underlying"),
            spot=float(meta["spot"]),
            rate_pct=float(meta.get("rate_pct", 4.0)),
            contracts=[_contract_from_row(r) for r in reader if r.get("strike")],
        )
    else:
        raise ValueError("chain file must be .json or .csv")
    errors = chain_errors(chain)
    if errors:
        raise ValueError("; ".join(errors))
    return chain


def chain_errors(chain: Chain) -> list[str]:
    errors: list[str] = []
    if chain.spot <= 0:
        errors.append("spot must be positive")
    if not chain.contracts:
        errors.append("chain has no contracts")
    seen: set[tuple[float, str, int]] = set()
    for c in chain.contracts:
        label = f"{c.option_type} {c.strike:g} {c.expiry_days}d"
        if c.strike <= 0:
            errors.append(f"{label}: strike must be positive")
        if c.expiry_days <= 0:
            errors.append(f"{label}: expiry_days must be positive")
        if c.open_interest < 0:
            errors.append(f"{label}: open_interest cannot be negative")
        if c.iv_pct <= 0:
            errors.append(f"{label}: iv_pct must be positive")
        key = (c.strike, c.option_type, c.expiry_days)
        if key in seen:
            errors.append(f"{label}: duplicate contract")
        seen.add(key)
    return errors


def chain_warnings(chain: Chain) -> list[str]:
    warnings: list[str] = []
    strikes = chain.strikes
    if strikes and not (strikes[0] <= chain.spot <= strikes[-1]):
        warnings.append("spot sits outside the strike range")
    for c in chain.contracts:
        label = f"{c.option_type} {c.strike:g} {c.expiry_days}d"
        if c.open_interest == 0:
            warnings.append(f"{label}: zero open interest, contributes nothing")
        if c.iv_pct > 100:
            warnings.append(f"{label}: implied volatility above 100%")
        if c.expiry_days <= 1:
            warnings.append(f"{label}: expires within a day, gamma is jumpy")
        if chain.spot and abs(c.strike / chain.spot - 1) > 0.30:
            warnings.append(f"{label}: strike more than 30% from spot")
    if len(chain.expiries) == 1:
        warnings.append("only one expiry in the chain")
    return warnings
