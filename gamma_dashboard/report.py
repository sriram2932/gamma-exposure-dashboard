"""Text, Markdown, CSV, JSON, SVG and HTML rendering."""

from __future__ import annotations

import csv
import html
import io
import json

from . import exposure
from .model import Chain

ASSUMPTION = (
    "Sign convention: dealers treated as long calls and short puts, so "
    "call gamma counts positive and put gamma negative. Open interest "
    "does not show who holds what, so this is an assumption, not a fact."
)


def money(value: float) -> str:
    sign = "-" if value < 0 else ""
    v = abs(value)
    if v >= 1e9:
        return f"{sign}${v / 1e9:,.2f}bn"
    if v >= 1e6:
        return f"{sign}${v / 1e6:,.1f}m"
    return f"{sign}${v:,.0f}"


def summary_text(chain: Chain) -> str:
    s = exposure.summary(chain)
    lines = [
        f"{s['underlying']} gamma exposure (sample chain, made up data)",
        f"Spot {s['spot']:,.2f}, rate {s['rate_pct']:.1f}%, "
        f"{s['contracts']} contract lines, expiries "
        f"{', '.join(str(d) + 'd' for d in s['expiries'])}",
        "",
        f"Net GEX: {money(s['net_gex'])} per 1% move ({s['regime']})",
        f"Gross GEX: {money(s['gross_gex'])} per 1% move",
        f"Call wall: {s['call_wall_strike']:,.0f} "
        f"({money(s['call_wall_gex'])})",
        f"Put wall: {s['put_wall_strike']:,.0f} "
        f"({money(s['put_wall_gex'])})",
    ]
    if s["gamma_flip"] is None:
        lines.append("Gamma flip: none within 20% of spot")
    else:
        lines.append(
            f"Gamma flip: {s['gamma_flip']:,.1f} "
            f"({s['flip_distance_pct']:+.2f}% from spot)")
    lines += [
        f"Net dealer delta: {s['net_delta_shares']:,.0f} shares",
        f"Open interest: {s['call_oi']:,} calls, {s['put_oi']:,} puts",
        f"Busiest strike: {s['top_strike']:,.0f} holds "
        f"{s['top_strike_share_pct']:.1f}% of gross GEX",
        "",
        "Expiry split:",
    ]
    for row in exposure.by_expiry(chain):
        lines.append(
            f"  {row['expiry_days']:>3}d  net {money(row['net_gex']):>10}  "
            f"gross {money(row['gross_gex']):>10}  "
            f"open interest {row['open_interest']:,}")
    lines += ["", "Hedge flow if spot moves (gamma held fixed):"]
    for move in (-2.0, -1.0, 1.0, 2.0):
        flow = exposure.hedge_flow(chain, move)
        lines.append(
            f"  {move:+.0f}%  dealers {flow['direction']} about "
            f"{abs(flow['hedge_shares']):,.0f} shares "
            f"({money(abs(flow['hedge_dollars']))}) to re-hedge")
    lines += ["", ASSUMPTION]
    return "\n".join(lines) + "\n"


def strikes_rows(chain: Chain) -> list[dict]:
    return [{
        "strike": r.strike,
        "call_oi": r.call_oi,
        "put_oi": r.put_oi,
        "call_gex": round(r.call_gex, 2),
        "put_gex": round(r.put_gex, 2),
        "net_gex": round(r.net_gex, 2),
    } for r in exposure.by_strike(chain)]


def strikes_text(chain: Chain) -> str:
    lines = [f"{'Strike':>8} {'Call OI':>10} {'Put OI':>10} "
             f"{'Call GEX':>12} {'Put GEX':>12} {'Net GEX':>12}"]
    for r in exposure.by_strike(chain):
        marker = "  <- spot" if r.strike == chain.spot else ""
        lines.append(
            f"{r.strike:>8,.0f} {r.call_oi:>10,} {r.put_oi:>10,} "
            f"{money(r.call_gex):>12} {money(r.put_gex):>12} "
            f"{money(r.net_gex):>12}{marker}")
    lines += ["", "GEX is dollars of dealer delta per 1% move.", ASSUMPTION]
    return "\n".join(lines) + "\n"


def strikes_markdown(chain: Chain) -> str:
    lines = [
        f"# {chain.underlying} gamma exposure by strike",
        "",
        f"Spot {chain.spot:,.2f}. Sample chain, made up data. "
        "GEX is dollars of dealer delta per 1% move.",
        "",
        "| Strike | Call OI | Put OI | Call GEX | Put GEX | Net GEX |",
        "|---:|---:|---:|---:|---:|---:|",
    ]
    for r in exposure.by_strike(chain):
        lines.append(
            f"| {r.strike:,.0f} | {r.call_oi:,} | {r.put_oi:,} | "
            f"{money(r.call_gex)} | {money(r.put_gex)} | {money(r.net_gex)} |")
    lines += ["", ASSUMPTION, ""]
    return "\n".join(lines)


def to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def to_json(payload) -> str:
    return json.dumps(payload, indent=2) + "\n"


def profile_rows(chain: Chain) -> list[dict]:
    return [{"move_pct": round(p["move_pct"], 2),
             "spot": round(p["spot"], 2),
             "net_gex": round(p["net_gex"], 2)}
            for p in exposure.profile(chain)]


def profile_text(chain: Chain) -> str:
    lines = ["Net GEX if spot were at each level (IV held fixed):", ""]
    points = exposure.profile(chain)
    peak = max(abs(p["net_gex"]) for p in points) or 1.0
    for p in points:
        bar_len = int(abs(p["net_gex"]) / peak * 30)
        bar = ("#" * bar_len).rjust(30) if p["net_gex"] < 0 else \
            " " * 30 + "#" * bar_len
        lines.append(f"{p['move_pct']:+6.1f}%  {p['spot']:>9,.1f}  "
                     f"{money(p['net_gex']):>10}  {bar}")
    flip = exposure.gamma_flip(chain)
    lines += ["", "Gamma flip: " + (
        "none within 20% of spot" if flip is None else f"{flip:,.1f}")]
    return "\n".join(lines) + "\n"


def ascii_chart(chain: Chain, width: int = 36) -> str:
    rows = exposure.by_strike(chain)
    peak = max(abs(r.net_gex) for r in rows) or 1.0
    lines = [f"Net GEX by strike, {chain.underlying}, spot {chain.spot:,.0f}",
             ""]
    for r in rows:
        n = int(abs(r.net_gex) / peak * width)
        if r.net_gex < 0:
            bar = ("#" * n).rjust(width) + "|"
        else:
            bar = " " * width + "|" + "#" * n
        lines.append(f"{r.strike:>7,.0f} {bar} {money(r.net_gex)}")
    return "\n".join(lines) + "\n"


def svg_chart(chain: Chain, width: int = 900, height: int = 520) -> str:
    rows = exposure.by_strike(chain)
    peak = max(max(abs(r.call_gex), abs(r.put_gex)) for r in rows) or 1.0
    left, right, top, bottom = 90, 30, 50, 60
    plot_w = width - left - right
    plot_h = height - top - bottom
    zero_y = top + plot_h / 2
    slot = plot_w / len(rows)
    bar_w = slot * 0.36

    def y(value: float) -> float:
        return zero_y - (value / peak) * (plot_h / 2)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{left}" y="28" font-family="sans-serif" font-size="18">'
        f'{html.escape(chain.underlying)} gamma exposure by strike '
        f'(sample data)</text>',
        f'<line x1="{left}" y1="{zero_y:.1f}" x2="{width - right}" '
        f'y2="{zero_y:.1f}" stroke="#333" stroke-width="1"/>',
    ]
    for i, r in enumerate(rows):
        cx = left + slot * i + slot / 2
        for value, colour, dx in ((r.call_gex, "#1a7f4b", -bar_w - 1),
                                  (r.put_gex, "#b3261e", 1)):
            y1, y2 = sorted((zero_y, y(value)))
            parts.append(
                f'<rect x="{cx + dx:.1f}" y="{y1:.1f}" width="{bar_w:.1f}" '
                f'height="{max(y2 - y1, 1):.1f}" fill="{colour}"/>')
        parts.append(
            f'<text x="{cx:.1f}" y="{height - 35}" font-family="sans-serif" '
            f'font-size="12" text-anchor="middle">{r.strike:,.0f}</text>')
        if r.strike == chain.spot:
            parts.append(
                f'<line x1="{cx:.1f}" y1="{top}" x2="{cx:.1f}" '
                f'y2="{height - bottom}" stroke="#555" '
                f'stroke-dasharray="4 4"/>')
            parts.append(
                f'<text x="{cx:.1f}" y="{top - 8}" font-family="sans-serif" '
                f'font-size="12" text-anchor="middle">spot</text>')
    parts += [
        f'<text x="{left}" y="{height - 10}" font-family="sans-serif" '
        f'font-size="12">Green: call GEX. Red: put GEX. Dollars of dealer '
        f'delta per 1% move. Made up sample chain.</text>',
        "</svg>",
    ]
    return "\n".join(parts) + "\n"


def html_dashboard(chain: Chain) -> str:
    s = exposure.summary(chain)
    flip = ("none within 20% of spot" if s["gamma_flip"] is None
            else f"{s['gamma_flip']:,.1f} ({s['flip_distance_pct']:+.2f}%)")
    rows = "\n".join(
        f"<tr><td>{r.strike:,.0f}</td><td>{r.call_oi:,}</td>"
        f"<td>{r.put_oi:,}</td><td>{money(r.call_gex)}</td>"
        f"<td>{money(r.put_gex)}</td><td>{money(r.net_gex)}</td></tr>"
        for r in exposure.by_strike(chain))
    flows = "\n".join(
        f"<tr><td>{move:+.0f}%</td><td>{f['direction']}</td>"
        f"<td>{abs(f['hedge_shares']):,.0f} shares</td>"
        f"<td>{money(abs(f['hedge_dollars']))}</td></tr>"
        for move in (-2.0, -1.0, 1.0, 2.0)
        for f in [exposure.hedge_flow(chain, move)])
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{html.escape(chain.underlying)} gamma exposure dashboard</title>
<style>
body {{ font-family: sans-serif; margin: 2rem auto; max-width: 960px;
  padding: 0 1rem; color: #1a1a1a; }}
.cards {{ display: flex; flex-wrap: wrap; gap: 1rem; }}
.card {{ border: 1px solid #ccc; border-radius: 8px; padding: 1rem;
  min-width: 180px; }}
.card .label {{ font-size: 0.85rem; color: #555; }}
.card .value {{ font-size: 1.4rem; font-weight: bold; }}
table {{ border-collapse: collapse; margin: 1rem 0; }}
th, td {{ border: 1px solid #ccc; padding: 0.35rem 0.7rem;
  text-align: right; }}
th:first-child, td:first-child {{ text-align: left; }}
.note {{ color: #444; font-size: 0.9rem; }}
</style>
</head>
<body>
<h1>{html.escape(chain.underlying)} gamma exposure</h1>
<p>Spot {s['spot']:,.2f}. Sample chain, made up data. No live prices,
no financial advice. GEX is dollars of dealer delta per 1% move.</p>
<div class="cards">
<div class="card"><div class="label">Net GEX</div>
<div class="value">{money(s['net_gex'])}</div><div>{s['regime']}</div></div>
<div class="card"><div class="label">Gross GEX</div>
<div class="value">{money(s['gross_gex'])}</div></div>
<div class="card"><div class="label">Call wall</div>
<div class="value">{s['call_wall_strike']:,.0f}</div>
<div>{money(s['call_wall_gex'])}</div></div>
<div class="card"><div class="label">Put wall</div>
<div class="value">{s['put_wall_strike']:,.0f}</div>
<div>{money(s['put_wall_gex'])}</div></div>
<div class="card"><div class="label">Gamma flip</div>
<div class="value">{flip}</div></div>
</div>
<h2>By strike</h2>
{svg_chart(chain)}
<table>
<tr><th>Strike</th><th>Call OI</th><th>Put OI</th><th>Call GEX</th>
<th>Put GEX</th><th>Net GEX</th></tr>
{rows}
</table>
<h2>Hedge flow if spot moves</h2>
<table>
<tr><th>Move</th><th>Dealers</th><th>Shares</th><th>Value</th></tr>
{flows}
</table>
<p class="note">{ASSUMPTION}</p>
</body>
</html>
"""
