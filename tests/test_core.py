import random
import unittest
from math import comb

from signalgate import estimate as est
from signalgate.change import rank_test, vis_test
from signalgate.data import Answer, normalise_name
from signalgate.exact import binom_pmf, convolve_all, hypergeom_pmf
from signalgate.fdr import bh
from signalgate.gate import analyse, tarone_k
from signalgate.power import runs_needed
from signalgate.simulate import Injection, inject, plan_injection


class TestExact(unittest.TestCase):
    def test_hypergeom_sums_to_one_and_matches_comb(self):
        pmf = hypergeom_pmf(5, 7, 7)
        self.assertAlmostEqual(sum(pmf), 1.0, places=12)
        self.assertAlmostEqual(pmf[2], comb(5, 2) * comb(9, 5) / comb(14, 7), places=12)

    def test_convolution_of_binomials_is_binomial(self):
        a = binom_pmf(7, 3, 10)
        both = convolve_all([a, a])
        direct = binom_pmf(14, 3, 10)
        for x, y in zip(both, direct):
            self.assertAlmostEqual(x, y, places=12)


class TestEstimators(unittest.TestCase):
    def test_wilson_never_degenerate_at_zero(self):
        lo, hi = est.wilson(0, 35)
        self.assertEqual(lo, 0.0)
        self.assertGreater(hi, 0.05)

    def test_eb_interval_contains_point_and_is_narrower_than_pooled_for_split_prompts(self):
        ys, ns = [7, 7, 0, 0, 3], [7] * 5
        rho = est.fit_rho([(ys, ns)])
        eb = est.eb_interval(ys, ns, rho)
        pooled = est.wilson_pooled(ys, ns)
        self.assertTrue(eb.lo <= eb.est <= eb.hi)
        self.assertLess(eb.hi - eb.lo, pooled.hi - pooled.lo)

    def test_plugin_bootstrap_collapses_but_eb_does_not(self):
        ys, ns = [7, 0, 7, 0, 0], [7] * 5
        boot = est.bootstrap_interval(ys, ns)
        self.assertEqual(boot.lo, boot.hi)  # every prompt is 0/7 or 7/7: zero bootstrap variance
        eb = est.eb_interval(ys, ns, est.fit_rho([(ys, ns)]))
        self.assertGreater(eb.hi - eb.lo, 0.05)

    def test_fit_rho_bounds(self):
        self.assertEqual(est.fit_rho([]), est.RHO_MIN)
        r = est.fit_rho([([7, 0, 7, 0, 7], [7] * 5)])
        self.assertLessEqual(r, est.RHO_MAX)
        self.assertGreater(r, 0.5)

    def test_mover_diff_sign(self):
        a = est.Interval(0.2, 0.1, 0.3)
        b = est.Interval(0.5, 0.4, 0.6)
        d = est.mover_diff(a, b)
        self.assertAlmostEqual(d.est, 0.3)
        self.assertGreater(d.lo, 0)


class TestChangeTest(unittest.TestCase):
    def test_no_change_gives_large_p(self):
        t = vis_test([3, 2, 4, 1, 0], [7] * 5, [3, 2, 4, 1, 0], [7] * 5)
        self.assertGreater(t.p, 0.5)

    def test_big_change_gives_small_p(self):
        t = vis_test([0, 0, 1, 0, 0], [7] * 5, [6, 5, 7, 6, 5], [7] * 5)
        self.assertLess(t.p, 1e-6)

    def test_p_min_reflects_margins(self):
        t = vis_test([0] * 5, [7] * 5, [1, 0, 0, 0, 0], [7] * 5)
        self.assertAlmostEqual(t.p_min, 0.5)  # one mention in total: never significant
        self.assertGreater(t.p_min, 0.1)

    def test_null_p_values_are_not_anticonservative(self):
        rng = random.Random(3)
        rates = [0.1, 0.4, 0.6, 0.2, 0.3]
        rej = 0
        trials = 3000
        for _ in range(trials):
            ya = [sum(rng.random() < r for _ in range(7)) for r in rates]
            yb = [sum(rng.random() < r for _ in range(7)) for r in rates]
            rej += vis_test(ya, [7] * 5, yb, [7] * 5, mid=False).p <= 0.05
        self.assertLess(rej / trials, 0.06)

    def test_rank_test_detects_shift(self):
        rng = random.Random(1)
        strata = [([1, 1, 2, 1], [5, 6, 5, 7]), ([2, 1, 1], [6, 5, 6])]
        self.assertLess(rank_test(strata, rng), 0.05)
        same = [([1, 3, 2], [2, 3, 1]), ([2, 2], [2, 2])]
        self.assertGreater(rank_test(same, rng), 0.3)


class TestFDR(unittest.TestCase):
    def test_bh_known_example(self):
        p = [0.01, 0.04, 0.03, 0.005, 0.5]
        rej, q = bh(p, 0.05)
        self.assertEqual(rej, [True, True, True, True, False])
        self.assertAlmostEqual(q[3], 0.025)

    def test_bh_monotone_qvalues(self):
        p = sorted(random.Random(2).random() for _ in range(50))
        _, q = bh(p, 0.1)
        self.assertEqual(q, sorted(q))

    def test_tarone_k(self):
        # three cells can reach small p, many cannot reach anything
        self.assertEqual(tarone_k([0.001, 0.002, 0.004] + [0.9] * 100, 0.1), 3)


class TestPower(unittest.TestCase):
    def test_more_runs_for_smaller_moves(self):
        rates = [0.2, 0.3, 0.1, 0.25, 0.15]
        r10 = runs_needed(rates, 0.10, 0.05)
        r30 = runs_needed(rates, 0.30, 0.05)
        self.assertGreater(r10.runs_per_prompt_week, r30.runs_per_prompt_week)
        self.assertGreaterEqual(r10.runs_per_day, 1)
        self.assertGreaterEqual(r10.prompts_needed, 5)


class TestSimulation(unittest.TestCase):
    def test_plan_injection(self):
        self.assertAlmostEqual(plan_injection([0.4] * 5, -0.2), 0.5)
        self.assertAlmostEqual(plan_injection([0.5] * 5, 0.25), 0.5)
        self.assertIsNone(plan_injection([0.1] * 5, -0.2))

    def test_injection_moves_rate_by_delta_in_expectation(self):
        rng = random.Random(4)
        base = [Answer(f"r{i}", ("brand_x", "brand_y") if i % 2 else ("brand_y",)) for i in range(4000)]
        week = {("g", "e"): {"p": list(base)}}
        inject(week, Injection("g", "e", "brand_x", -0.25, plan_injection([0.5], -0.25)), rng)
        rate = sum("brand_x" in a.brands for a in week[("g", "e")]["p"]) / 4000
        self.assertAlmostEqual(rate, 0.25, delta=0.03)
        self.assertTrue(all("brand_y" in a.brands for a in week[("g", "e")]["p"]))

    def test_normalise_name(self):
        self.assertEqual(normalise_name("Deloitte Singapore"), normalise_name("Deloitte"))
        self.assertEqual(normalise_name("Rajah & Tann"), "rajah and tann")
        self.assertEqual(normalise_name("ABC Pte. Ltd."), "abc")


class TestGateEndToEnd(unittest.TestCase):
    def _week(self, rng, label, rates_by_brand):
        prompts = {}
        for p in range(5):
            out = []
            for d in range(7):
                brands = tuple(b for b, rs in rates_by_brand.items() if rng.random() < rs[p])
                out.append(Answer(f"{label}{d + 1}-p{p}", brands))
            prompts[f"p{p}"] = out
        return {("g", "e"): prompts}

    def test_detects_large_move_and_ignores_noise(self):
        rng = random.Random(11)
        base = {f"brand_{i}": [0.3, 0.5, 0.2, 0.4, 0.3] for i in range(30)}
        moved = dict(base)
        moved["brand_0"] = [0.95] * 5
        a = self._week(rng, "A", base)
        b = self._week(rng, "B", moved)
        cells = [("g", "e", f"brand_{i}") for i in range(30)]
        run = analyse(a, b, cells)
        sig = [r.cell[2] for r in run.significant]
        self.assertEqual(sig, ["brand_0"])


if __name__ == "__main__":
    unittest.main()
