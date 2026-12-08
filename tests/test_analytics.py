"""Unit and mathematical verification tests for Phase 3 analytics modules."""

from __future__ import annotations

import math
import pathlib
import unittest

import numpy as np

from analysis.air_quality import (
    co2_exact,
    compare_methods_across_q,
    find_min_ventilation_q,
    integrate_euler,
    integrate_rk4,
)
from analysis.analytics import (
    analyze_empirical_goodness_of_fit,
    analyze_markov_chain,
    analyze_queueing_and_laws,
    erlang_b,
    generate_empirical_dataset,
    load_empirical_dataset,
    min_k_printer,
    min_servers_cafeteria,
    nhpp_expected_arrivals,
    run_all_analytics,
    solve_mm1k,
    solve_mmc,
)
from analysis.petri import (
    build_petri_matrices,
    build_reachability_graph,
    compute_p_invariants,
    run_petri_analysis,
    solve_spn_ctmc,
    verify_behavioral_properties,
)


class TestPhase3Analytics(unittest.TestCase):
    """Verify NHPP, Markov, Queueing, Petri Net/SPN, and CO2 ODE models."""

    def test_nhpp_integral(self) -> None:
        # 07:30-08:00 (30*15=450) + 08:00-09:30 (90*3=270) = 720
        self.assertAlmostEqual(nhpp_expected_arrivals(0.0, 120.0), 720.0, places=9)
        self.assertAlmostEqual(nhpp_expected_arrivals(0.0, 630.0), 2160.0, places=9)

    def test_empirical_dataset_and_gof(self) -> None:
        csv_path = generate_empirical_dataset()
        self.assertTrue(pathlib.Path(csv_path).exists())
        data = load_empirical_dataset(csv_path)
        self.assertEqual(len(data["entrance_5min"]), 6)
        self.assertEqual(len(data["cafeteria_service"]), 20)
        self.assertEqual(len(data["library_seats"]), 9)
        gof = analyze_empirical_goodness_of_fit(data)
        self.assertTrue(gof["entrance"]["chi2_passed"])
        self.assertTrue(gof["cafeteria_service"]["ks_passed"])
        self.assertTrue(gof["cafeteria_service"]["chi2_passed"])

    def test_markov_chain_properties_and_stationary(self) -> None:
        mk = analyze_markov_chain(n_students=900)
        self.assertTrue(mk["irreducible"])
        self.assertTrue(mk["aperiodic"])
        P = np.array(mk["P"])
        # Row sums = 1
        self.assertTrue(np.allclose(P.sum(axis=1), 1.0))
        # Stationary condition pi P = pi
        pi = np.array([mk["stationary"][s] for s in mk["states"]])
        self.assertAlmostEqual(float(pi.sum()), 1.0, places=10)
        self.assertTrue(np.allclose(pi @ P, pi, atol=1e-10))
        # Transient rows sum to 1
        for t in range(1, 9):
            self.assertAlmostEqual(sum(mk["transient"][t]), 1.0, places=10)
        self.assertAlmostEqual(mk["expected_library_900"], 900.0 * mk["stationary"]["B"], places=8)

    def test_queueing_models_and_operational_laws(self) -> None:
        # M/M/3 cafeteria peak: lambda=2, mu=1/1.2 => rho = 2.4/3 = 0.8
        caf = solve_mmc(lam=2.0, mu=1.0 / 1.2, c=3)
        self.assertAlmostEqual(caf.rho, 0.8, places=10)
        self.assertGreater(caf.Wq, 0.0)
        self.assertAlmostEqual(caf.L, caf.lam * caf.W, places=10)
        min_c = min_servers_cafeteria(lam=2.0, mu=1.0 / 1.2, max_wq=2.0)
        self.assertGreaterEqual(min_c, 3)
        self.assertLess(solve_mmc(2.0, 1.0 / 1.2, min_c).Wq, 2.0)

        # M/M/1/10 printer: lambda=0.4, mu=0.5 => rho=0.8
        prt = solve_mm1k(lam=0.4, mu=0.5, K=10)
        self.assertAlmostEqual(sum(prt.pi), 1.0, places=10)
        self.assertAlmostEqual(prt.L, prt.lam_eff * prt.W, places=10)
        min_k = min_k_printer(lam=0.4, mu=0.5, max_reject=0.01)
        self.assertLess(solve_mm1k(0.4, 0.5, min_k).pi_K, 0.01)
        self.assertGreaterEqual(solve_mm1k(0.4, 0.5, min_k - 1).pi_K, 0.01)

        # Erlang B monotonicity across c=30, 60, 90
        b30 = erlang_b(30, 22.5)
        b60 = erlang_b(60, 22.5)
        b90 = erlang_b(90, 22.5)
        self.assertGreater(b30, b60)
        self.assertGreater(b60, b90)
        self.assertGreater(b30, 0.0)

    def test_petri_net_and_spn_ctmc(self) -> None:
        Pre, Post, C, M0 = build_petri_matrices()
        self.assertTrue(np.array_equal(C, Post - Pre))
        markings, edges = build_reachability_graph(Pre, C, M0)
        self.assertEqual(len(markings), 3)
        p_invs = compute_p_invariants(C)
        self.assertEqual(len(p_invs), 4)
        for y in p_invs:
            self.assertTrue(np.all(np.array(y) @ C == 0))

        props = verify_behavioral_properties(markings, edges, C.shape[1])
        self.assertTrue(props["is_1_safe"])
        self.assertTrue(props["mutual_exclusion_holds"])
        self.assertTrue(props["deadlock_free"])
        self.assertTrue(props["is_l4_live"])

        spn = solve_spn_ctmc(markings, edges)
        Q = np.array(spn["Q_matrix"])
        self.assertTrue(np.allclose(Q.sum(axis=1), 0.0, atol=1e-12))
        pi = np.array(spn["stationary_pi"])
        self.assertAlmostEqual(float(pi.sum()), 1.0, places=10)
        self.assertTrue(np.allclose(pi @ Q, 0.0, atol=1e-10))

    def test_co2_ode_euler_rk4_exact_and_qmin(self) -> None:
        rows = compare_methods_across_q(q_values=(100.0, 400.0, 1200.0), dt=0.05)
        for row in rows:
            # RK4 error at dt=0.05h must be tiny and orders of magnitude smaller than Euler
            self.assertLess(row["max_err_rk4_ppm"], 0.05)
            self.assertLess(row["max_err_rk4_ppm"] * 1000.0, row["max_err_euler_ppm"])

        q_min = find_min_ventilation_q()
        c_end = float(co2_exact(1.5, q_min))
        self.assertAlmostEqual(c_end, 1000.0, places=5)
        self.assertGreater(q_min, 100.0)
        self.assertLess(q_min, 1500.0)

    def test_full_phase3_cli_runners(self) -> None:
        a = run_all_analytics()
        p = run_petri_analysis()
        from analysis.air_quality import run_air_quality_analysis
        aq = run_air_quality_analysis()
        self.assertIn("Q_min", aq)
        self.assertIn("spn", p)
        self.assertIn("queueing", a)
        for fname in (
            "empirical_gof_and_lambda.png",
            "markov_chain_analysis.png",
            "queueing_analysis.png",
            "petri_net_spn.png",
            "co2_air_quality.png",
        ):
            fig = pathlib.Path("analysis/figures") / fname
            self.assertTrue(fig.exists(), f"Missing figure {fig}")
            self.assertGreater(fig.stat().st_size, 5000)


if __name__ == "__main__":
    unittest.main()
