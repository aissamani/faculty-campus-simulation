"""Unit and statistical validation tests for sim/rng.py (Phase 1)."""

from __future__ import annotations

import ast
import math
import pathlib
import unittest

import numpy as np
from scipy import stats

from sim.rng import (
    LCG,
    LCG_MODULUS,
    LCG_MULTIPLIER,
    generate_rng_validation_figures,
    measure_lcg_period,
    validate_lcg_vs_python,
)


class TestCustomLCGAndVariates(unittest.TestCase):
    """Test suite for custom Park-Miller LCG and variate transforms."""

    def test_no_numpy_random_in_sim_rng(self) -> None:
        """RULES.md #3: No numpy.random inside the simulator."""
        src_path = pathlib.Path(__file__).resolve().parent.parent / "sim" / "rng.py"
        source = src_path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Attribute) and node.attr == "random":
                if isinstance(node.value, ast.Name) and node.value.id in {"np", "numpy"}:
                    self.fail("numpy.random is forbidden in sim/rng.py")

    def test_known_park_miller_sequence_and_reproducibility(self) -> None:
        """Verify exact Park-Miller recurrence and deterministic replay."""
        rng1 = LCG(seed=1)
        rng2 = LCG(seed=1)
        x1 = rng1.next_int()
        x2 = rng1.next_int()
        self.assertEqual(x1, 16807)
        self.assertEqual(x2, (16807 * 16807) % LCG_MODULUS)
        self.assertEqual(LCG_MULTIPLIER, 16807)
        self.assertEqual(LCG_MODULUS, 2147483647)

        # Replay check
        self.assertEqual(rng2.next_int(), x1)
        self.assertEqual(rng2.next_int(), x2)

    def test_invalid_seed_raises(self) -> None:
        """Seed 0 or >= modulus must be rejected."""
        with self.assertRaises(ValueError):
            LCG(seed=0)
        with self.assertRaises(ValueError):
            LCG(seed=LCG_MODULUS)

    def test_small_modulus_period_check(self) -> None:
        """Verify full period m-1 on small prime moduli with primitive roots."""
        self.assertEqual(measure_lcg_period(multiplier=3, modulus=31, seed=1), 30)
        self.assertEqual(measure_lcg_period(multiplier=5, modulus=7, seed=1), 6)
        self.assertEqual(measure_lcg_period(multiplier=2, modulus=11, seed=1), 10)

    def test_uniform_validation_against_python(self) -> None:
        """Chi-square, 1-sample KS, 2-sample KS, and runs up-and-down pass at alpha=0.05."""
        results = validate_lcg_vs_python(
            n_samples=10000, lcg_seed=42, py_seed=42, alpha=0.05
        )
        for key, res in results.items():
            with self.subTest(test=key):
                self.assertTrue(
                    res.passed,
                    f"{res.name} failed: stat={res.statistic:.4f}, p={res.p_value:.4f}",
                )

    def test_exponential_inverse_transform(self) -> None:
        """Exponential variates pass KS test and match theoretical mean/std."""
        rate = 1.0 / 1.2
        rng = LCG(seed=2026)
        samples = [rng.exponential(rate) for _ in range(5000)]
        ks = stats.kstest(samples, "expon", args=(0.0, 1.0 / rate))
        self.assertGreater(ks.pvalue, 0.05)
        self.assertAlmostEqual(float(np.mean(samples)), 1.2, delta=0.06)

    def test_discrete_inverse_transform(self) -> None:
        """Discrete variates match target PMF via chi-square goodness-of-fit."""
        probs = [0.60, 0.10, 0.10, 0.10, 0.10]
        labels = ["C", "L", "B", "F", "O"]
        rng = LCG(seed=777)
        n = 5000
        draws = [rng.discrete(probs, labels) for _ in range(n)]
        observed = [draws.count(lbl) for lbl in labels]
        expected = [p * n for p in probs]
        chi2, p_val = stats.chisquare(observed, f_exp=expected)
        self.assertGreater(p_val, 0.05, f"Discrete chi2={chi2:.4f}, p={p_val:.4f}")

    def test_box_muller_normal(self) -> None:
        """Box-Muller normal variates pass KS test against N(mu, sigma^2)."""
        mu, sigma = 10.0, 2.5
        rng = LCG(seed=999)
        samples = [rng.normal(mu, sigma) for _ in range(5000)]
        ks = stats.kstest(samples, stats.norm(loc=mu, scale=sigma).cdf)
        self.assertGreater(ks.pvalue, 0.05)
        self.assertAlmostEqual(float(np.mean(samples)), mu, delta=0.12)
        self.assertAlmostEqual(float(np.std(samples, ddof=1)), sigma, delta=0.12)

    def test_truncated_normal_faculty_sojourn(self) -> None:
        """Faculty sojourn N(5h, 1.5h) >= 1h passes KS test vs truncnorm."""
        mu, sigma, min_val = 5.0, 1.5, 1.0
        rng = LCG(seed=31415)
        samples = [rng.truncated_normal(mu, sigma, min_val) for _ in range(5000)]
        self.assertTrue(all(x >= min_val for x in samples))
        a = (min_val - mu) / sigma
        ks = stats.kstest(samples, "truncnorm", args=(a, math.inf, mu, sigma))
        self.assertGreater(ks.pvalue, 0.05)

    def test_generate_histograms(self) -> None:
        """Validation figure renders cleanly to analysis/figures/rng_validation.png."""
        out_path = pathlib.Path("analysis/figures/rng_validation.png")
        result_path = generate_rng_validation_figures(output_path=str(out_path), n_samples=5000)
        self.assertTrue(pathlib.Path(result_path).exists())
        self.assertGreater(pathlib.Path(result_path).stat().st_size, 10000)


if __name__ == "__main__":
    unittest.main()
