import math
import unittest

from gamma_dashboard import greeks


class TestGreeks(unittest.TestCase):
    def test_norm_pdf_peak(self):
        self.assertAlmostEqual(greeks.norm_pdf(0), 0.3989422804, places=9)

    def test_norm_cdf_zero(self):
        self.assertAlmostEqual(greeks.norm_cdf(0), 0.5)

    def test_norm_cdf_symmetry(self):
        self.assertAlmostEqual(greeks.norm_cdf(1.3) + greeks.norm_cdf(-1.3), 1.0)

    def test_atm_call_delta_above_half_with_positive_rate(self):
        d = greeks.delta(100, 100, 1.0, 0.20, "call", rate=0.04)
        self.assertGreater(d, 0.5)
        self.assertLess(d, 0.65)

    def test_call_put_delta_parity(self):
        call = greeks.delta(100, 95, 0.5, 0.25, "call")
        put = greeks.delta(100, 95, 0.5, 0.25, "put")
        self.assertAlmostEqual(call - put, 1.0)

    def test_deep_itm_call_delta_near_one(self):
        self.assertGreater(greeks.delta(200, 100, 0.25, 0.20, "call"), 0.99)

    def test_deep_otm_put_delta_near_zero(self):
        self.assertGreater(greeks.delta(200, 100, 0.25, 0.20, "put"), -0.01)

    def test_gamma_positive(self):
        self.assertGreater(greeks.gamma(100, 100, 0.5, 0.20), 0)

    def test_gamma_peaks_near_the_money(self):
        atm = greeks.gamma(100, 100, 0.25, 0.20)
        self.assertGreater(atm, greeks.gamma(100, 80, 0.25, 0.20))
        self.assertGreater(atm, greeks.gamma(100, 120, 0.25, 0.20))

    def test_gamma_rises_as_expiry_approaches_atm(self):
        near = greeks.gamma(100, 100, 7 / 365, 0.20)
        far = greeks.gamma(100, 100, 180 / 365, 0.20)
        self.assertGreater(near, far)

    def test_gamma_falls_with_higher_vol_atm(self):
        low = greeks.gamma(100, 100, 0.25, 0.10)
        high = greeks.gamma(100, 100, 0.25, 0.40)
        self.assertGreater(low, high)

    def test_gamma_matches_finite_difference_of_delta(self):
        spot, strike, years, vol = 5000, 5100, 35 / 365, 0.17
        bump = 1.0
        approx = (greeks.delta(spot + bump, strike, years, vol, "call")
                  - greeks.delta(spot - bump, strike, years, vol, "call")) \
            / (2 * bump)
        self.assertAlmostEqual(
            greeks.gamma(spot, strike, years, vol), approx, delta=1e-7)

    def test_bad_inputs_raise(self):
        for args in [(0, 100, 1, 0.2), (100, 0, 1, 0.2),
                     (100, 100, 0, 0.2), (100, 100, 1, 0)]:
            with self.assertRaises(ValueError):
                greeks.gamma(*args)

    def test_bad_option_type_raises(self):
        with self.assertRaises(ValueError):
            greeks.delta(100, 100, 1, 0.2, "straddle")

    def test_d1_sign_deep_itm(self):
        self.assertGreater(greeks.d1(200, 100, 0.25, 0.2), 0)
        self.assertLess(greeks.d1(50, 100, 0.25, 0.2), 0)
        self.assertTrue(math.isfinite(greeks.d1(100, 100, 0.25, 0.2)))


if __name__ == "__main__":
    unittest.main()
