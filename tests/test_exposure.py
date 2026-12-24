import unittest
from pathlib import Path

from gamma_dashboard import exposure, greeks
from gamma_dashboard.model import Chain, Contract, load_chain

DATA = Path(__file__).resolve().parent.parent / "data"


def tiny_chain(contracts, spot=100.0):
    return Chain(underlying="Tiny", spot=spot, rate_pct=4.0,
                 contracts=contracts)


class TestExposure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chain = load_chain(DATA / "sample_chain.json")

    def test_call_gex_positive_put_gex_negative(self):
        call = Contract(100, "call", 30, 1000, 20.0)
        put = Contract(100, "put", 30, 1000, 20.0)
        chain = tiny_chain([call, put])
        self.assertGreater(exposure.contract_gex(chain, call), 0)
        self.assertLess(exposure.contract_gex(chain, put), 0)

    def test_gex_simplification_identity(self):
        # sign x gamma x OI x 100 x spot^2 x 0.01 == sign x gamma x OI x spot^2
        c = Contract(5100, "call", 7, 22000, 14.1)
        chain = tiny_chain([c], spot=5000.0)
        expected = greeks.gamma(5000, 5100, 7 / 365, 0.141, 0.04) \
            * 22000 * 5000 ** 2
        self.assertAlmostEqual(exposure.contract_gex(chain, c), expected)

    def test_gex_scales_with_open_interest(self):
        one = Contract(100, "call", 30, 1000, 20.0)
        two = Contract(100, "call", 30, 2000, 20.0)
        chain = tiny_chain([one, two])
        self.assertAlmostEqual(exposure.contract_gex(chain, two),
                               2 * exposure.contract_gex(chain, one))

    def test_sample_net_short_gamma(self):
        s = exposure.summary(self.chain)
        self.assertLess(s["net_gex"], 0)
        self.assertEqual(s["regime"], "short gamma")
        self.assertAlmostEqual(s["net_gex"] / 1e9, -1.94, delta=0.01)
        self.assertAlmostEqual(s["gross_gex"] / 1e9, 15.16, delta=0.01)

    def test_walls_are_gamma_walls_not_oi_walls(self):
        # Most call open interest sits at 5300, most put at 4700, but
        # gamma fades away from spot so the walls sit closer in.
        rows = exposure.by_strike(self.chain)
        self.assertEqual(max(rows, key=lambda r: r.call_oi).strike, 5300)
        self.assertEqual(max(rows, key=lambda r: r.put_oi).strike, 4700)
        self.assertEqual(exposure.call_wall(self.chain).strike, 5100)
        self.assertEqual(exposure.put_wall(self.chain).strike, 4900)

    def test_strike_rows_add_to_total(self):
        rows = exposure.by_strike(self.chain)
        self.assertAlmostEqual(sum(r.net_gex for r in rows),
                               exposure.total_gex(self.chain), delta=1.0)
        self.assertEqual([r.strike for r in rows],
                         sorted(r.strike for r in rows))

    def test_expiry_rows_add_to_total(self):
        rows = exposure.by_expiry(self.chain)
        self.assertEqual([r["expiry_days"] for r in rows], [7, 35])
        self.assertAlmostEqual(sum(r["net_gex"] for r in rows),
                               exposure.total_gex(self.chain), delta=1.0)

    def test_near_expiry_dominates_gross(self):
        rows = exposure.by_expiry(self.chain)
        self.assertGreater(rows[0]["gross_gex"], rows[1]["gross_gex"])

    def test_gamma_flip_is_a_root(self):
        flip = exposure.gamma_flip(self.chain)
        self.assertIsNotNone(flip)
        self.assertAlmostEqual(flip, 5033.2, delta=1.0)
        self.assertAlmostEqual(
            exposure.total_gex(self.chain, flip) / 1e9, 0.0, delta=0.001)

    def test_flip_none_when_one_sided(self):
        chain = tiny_chain([Contract(100, "call", 30, 1000, 20.0)])
        self.assertIsNone(exposure.gamma_flip(chain))

    def test_hedge_flow_short_gamma_buys_rises_sells_falls(self):
        up = exposure.hedge_flow(self.chain, 1.0)
        down = exposure.hedge_flow(self.chain, -1.0)
        self.assertEqual(up["direction"], "buy")
        self.assertEqual(down["direction"], "sell")
        self.assertAlmostEqual(up["hedge_shares"], -down["hedge_shares"])

    def test_hedge_flow_long_gamma_sells_rises(self):
        chain = tiny_chain([Contract(100, "call", 30, 10000, 20.0)])
        flow = exposure.hedge_flow(chain, 1.0)
        self.assertEqual(flow["direction"], "sell")
        self.assertAlmostEqual(abs(flow["hedge_dollars"]),
                               exposure.total_gex(chain))

    def test_profile_shape_and_sign_change(self):
        points = exposure.profile(self.chain)
        self.assertEqual(len(points), 21)
        self.assertLess(points[0]["net_gex"], 0)
        self.assertGreater(points[-1]["net_gex"], 0)
        at_spot = min(points, key=lambda p: abs(p["move_pct"]))
        self.assertAlmostEqual(at_spot["net_gex"],
                               exposure.total_gex(self.chain), delta=1.0)

    def test_profile_rejects_one_step(self):
        with self.assertRaises(ValueError):
            exposure.profile(self.chain, steps=1)

    def test_net_delta_sign_under_convention(self):
        # Long calls and short puts both give positive delta.
        self.assertGreater(exposure.net_delta_shares(self.chain), 0)

    def test_summary_fields(self):
        s = exposure.summary(self.chain)
        self.assertEqual(s["contracts"], 36)
        self.assertEqual(s["top_strike"], 5000)
        self.assertAlmostEqual(s["top_strike_share_pct"], 23.4, delta=0.1)
        self.assertAlmostEqual(s["flip_distance_pct"], 0.66, delta=0.02)


if __name__ == "__main__":
    unittest.main()
