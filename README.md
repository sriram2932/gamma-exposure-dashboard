# Gamma Exposure Dashboard

Options dealers hedge. When you buy a call from a dealer, they hold the other side, and to stay neutral they trade the underlying as the price moves. How much they have to trade, and in which direction, depends on gamma: how fast their delta changes as spot moves.

I built this to work that out from an options chain instead of just reading about it. It takes open interest by strike and expiry, prices gamma with Black-Scholes, and shows where the hedging pressure sits: net gamma exposure, the call and put walls, the level where net gamma flips sign, and roughly what dealers would trade if spot moved 1% or 2%.

The chain is made up. The Sample Index at 5,000, its 36 contract lines and every open interest figure are numbers I typed in. There is no live market data, no real underlying, and nothing here is financial advice. It is a learning model with simplified assumptions, stated plainly below. The biggest one: open interest does not say who holds what, so the dealer position is an assumed sign convention, not an observed fact.

## What it does

- Loads a chain from JSON or CSV. The same sample chain ships in both forms, and a test checks they agree.
- Computes Black-Scholes delta and gamma per contract from spot, strike, expiry, implied volatility and rate. A test checks gamma against a finite difference of delta.
- Aggregates gamma exposure (GEX) by strike and by expiry, in dollars of dealer delta per 1% move.
- Finds the call wall and put wall: the strikes carrying the most call and put gamma exposure.
- Scans spot from 10% below to 10% above and recomputes net GEX at each level, then solves for the gamma flip, the level where net GEX crosses zero, by bisection.
- Estimates hedge flow: roughly how many shares dealers buy or sell to re-hedge after a 1% or 2% move.
- Renders a text summary, strike tables in text, Markdown, CSV and JSON, an ASCII chart, a standalone SVG chart, and a standalone HTML dashboard with no scripts and no external files.
- Validates the chain file: hard errors for impossible contracts, warnings for smells like zero open interest or volatility above 100%.

Standard library only. No dependencies to install.

## Run it

```bash
python3 scripts/demo.py
python3 -m gamma_dashboard summary
python3 -m gamma_dashboard summary --format json
python3 -m gamma_dashboard strikes
python3 -m gamma_dashboard strikes --format markdown
python3 -m gamma_dashboard profile
python3 -m gamma_dashboard chart
python3 -m gamma_dashboard chart --format svg --out chart.svg
python3 -m gamma_dashboard dashboard --out dashboard.html
python3 -m gamma_dashboard validate
python3 -m gamma_dashboard --file data/sample_chain.csv summary
python3 -m gamma_dashboard --spot 5300 summary
```

Exit code 0 means fine, 1 means validate found warnings, 2 means bad input. A short gamma reading is a finding, not an error, so summary still exits 0.

Run the tests with `python3 -m unittest discover -s tests`, or `pip install -r requirements-dev.txt` and then `python3 -m pytest`. There are 54 tests.

## The sample chain, as it came out

Spot 5,000, two expiries (7 and 35 days), nine strikes from 4,600 to 5,400. Call open interest peaks at 5,300 and put open interest peaks at 4,700, the usual shape: upside calls and downside protection.

| Strike | Call OI | Put OI | Call GEX | Put GEX | Net GEX |
|---:|---:|---:|---:|---:|---:|
| 4,600 | 3,100 | 74,400 | $13.6m | -$361.0m | -$347.4m |
| 4,700 | 5,425 | 111,600 | $44.6m | -$1.03bn | -$986.8m |
| 4,800 | 9,300 | 85,250 | $184.3m | -$1.83bn | -$1.65bn |
| 4,900 | 13,950 | 46,500 | $672.8m | -$2.18bn | -$1.51bn |
| 5,000 | 21,700 | 27,900 | $1.63bn | -$1.91bn | -$279.7m |
| 5,100 | 34,100 | 17,050 | $1.87bn | -$909.2m | $964.9m |
| 5,200 | 58,900 | 10,850 | $1.14bn | -$237.0m | $904.9m |
| 5,300 | 100,750 | 6,975 | $803.4m | -$61.1m | $742.4m |
| 5,400 | 65,100 | 4,650 | $243.8m | -$21.1m | $222.7m |

A few things worth noticing:

- Net GEX is -$1.94bn per 1% move, so under the sign convention dealers are short gamma at spot. A 1% rise would have them buying about 387,000 shares ($1.94bn) to re-hedge, and a 1% fall selling about the same. Hedging with the move, not against it. That is the setup people mean when they say moves can feed on themselves.
- The gamma flip sits at 5,033.2, only 0.66% above spot. Push spot through there and the same book turns long gamma: at 5,100 net GEX is +$4.09bn per 1%, and hedging starts damping moves instead. The regime is a level, not a property of the chain. Try `python3 -m gamma_dashboard --spot 5300 summary` and the headline flips to long gamma.
- The walls are not where the open interest is. The most call open interest sits at 5,300 (100,750 contracts) but the call wall is 5,100, because gamma fades as strikes move away from spot. Same on the put side: open interest peaks at 4,700, the put wall is 4,900. Anyone reading walls straight off an open interest chart is reading the wrong chart.
- The near expiry does most of the work. The 7 day contracts hold 65% of the open interest but 62% of gross GEX ($9.40bn of $15.16bn), and almost all of the net. Gamma concentrates as expiry approaches, so a weekly expiry can dominate a much larger monthly position. When the 7 day contracts expire, this whole picture resets.
- The profile is lopsided. Net GEX bottoms around 4,700 at -$12.76bn per 1% and peaks around 5,300 at +$15.14bn. Far from spot it fades both ways, because every strike is far from the money and gamma dies. The dangerous zone for hedging feedback is near the walls, not at the extremes.

## How the numbers are defined

- Gamma: Black-Scholes, European, no dividends. Gamma is the same for a call and a put at the same strike and expiry, so the sign comes from the assumed dealer position.
- Sign convention: dealers are treated as long calls and short puts. Call gamma counts positive, put gamma counts negative. This is the convention used by most public gamma exposure charts, and it is still an assumption. If customers sold the calls instead of buying them, the sign flips and so does every conclusion.
- GEX: sign x gamma x open interest x 100 x spot squared x 0.01. The 100 is shares per contract and the 0.01 turns a one point delta change into a 1% move, so they cancel. GEX is dollars of dealer delta gained for a 1% rise.
- Walls: the strike with the largest call GEX, and the strike with the most negative put GEX.
- Gamma flip: the spot level where net GEX crosses zero, with implied volatility and time to expiry held fixed. Solved by bisection, so it is a root of the model, not a grid point.
- Hedge flow: dealer delta changes by about GEX x the move in percent, and dealers trade the opposite way to get back to neutral. Gamma is held fixed for this estimate, which the profile shows is only true for small moves.

## Honest limits

- Sample data only. The chain is invented, the spot is round, and real chains have hundreds of strikes, many expiries, and open interest that updates once a day, after the fact.
- The sign convention is the whole ballgame and it is assumed, not measured. Open interest counts contracts, not holders. A strike can be customer long or customer short, and this model cannot tell.
- One implied volatility per contract, held fixed as spot moves in the profile. Real volatility moves with spot, usually up as spot falls, which would change the flip level.
- European Black-Scholes with no dividends and one interest rate. American exercise, borrow costs and discrete hedging all move real numbers.
- Dealers are treated as one book that hedges fully and instantly. Real desks hedge partially, net across underlyings, and sometimes do not hedge at all.
- Nothing here predicts direction. Gamma exposure describes how hedging flow might lean on a move that is already happening. It does not say which way spot goes next.

## Layout

- `gamma_dashboard/model.py` holds the chain type, loading and validation.
- `gamma_dashboard/greeks.py` holds Black-Scholes delta and gamma.
- `gamma_dashboard/exposure.py` holds GEX aggregation, walls, the flip solver, hedge flow and the profile scan.
- `gamma_dashboard/report.py` renders text, Markdown, CSV, JSON, SVG and the HTML dashboard.
- `gamma_dashboard/cli.py` is the command line.
- `data/` has the sample chain in JSON and CSV.
- `examples/` has the summary, the strike table, the profile, the SVG chart and the HTML dashboard.
- `tests/` has 54 tests across greeks, exposure, loading, reports and the CLI.
