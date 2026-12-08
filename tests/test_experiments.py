"""Unit and validation tests for Phase 4 scenarios and experiments."""

from __future__ import annotations

import json
import pathlib
import unittest

from analysis.air_quality import find_min_ventilation_q
from analysis.analytics import solve_mm1k
from sim.export_trace import validate_trace_schema
from sim.experiments import (
    compute_ci,
    printer_spn_crosscheck,
    required_sample_size,
    welch_noon_cafeteria_analysis,
)
from sim.scenarios import get_scenario_config, list_scenario_keys


class TestPhase4Experiments(unittest.TestCase):
    """Verify scenarios, CIs, Welch method, SPN cross-check, and exported artifacts."""

    def test_all_six_scenarios_configured_correctly(self) -> None:
        keys = list_scenario_keys()
        self.assertEqual(
            keys,
            [
                "baseline",
                "plus_20_students",
                "one_lab_closed",
                "cafeteria_plus_one_noon",
                "shifted_timetable",
                "smart_ventilation",
            ],
        )
        c_plus = get_scenario_config("plus_20_students")
        self.assertEqual(c_plus.student_capacity, 1440)
        self.assertAlmostEqual(c_plus.arrival_scale, 1.2)

        c_lab = get_scenario_config("one_lab_closed")
        self.assertEqual(c_lab.closed_labs, ("LAB_3",))

        c_caf = get_scenario_config("cafeteria_plus_one_noon")
        self.assertEqual(c_caf.cafeteria_noon_extra_counters, 1)

        c_shift = get_scenario_config("shifted_timetable")
        self.assertTrue(c_shift.half_shifted_timetable)
        self.assertAlmostEqual(c_shift.timetable_shift_min, 30.0)

        c_vent = get_scenario_config("smart_ventilation")
        self.assertAlmostEqual(
            c_vent.ventilation_q_class_override, find_min_ventilation_q(), places=4
        )
        # Smart ventilation must change only classroom class-time Q
        self.assertEqual(c_vent.student_capacity, 1200)
        self.assertEqual(c_vent.cafeteria_counters, 3)

    def test_ci_and_sample_size(self) -> None:
        ci = compute_ci([10.0, 12.0, 14.0, 12.0, 12.0])
        self.assertEqual(ci["n"], 5)
        self.assertAlmostEqual(ci["mean"], 12.0, places=9)
        self.assertGreater(ci["half_width"], 0.0)
        n_req = required_sample_size([10.0, 12.0, 14.0, 12.0, 12.0], rel_precision=0.05)
        self.assertGreaterEqual(n_req, 2)

    def test_independent_spn_crosscheck_matches_mm1k(self) -> None:
        analyt = solve_mm1k(lam=0.4, mu=0.5, K=10)
        spn = printer_spn_crosscheck(lam=0.4, mu=0.5, K=10)
        self.assertAlmostEqual(spn["pi_K"], analyt.pi_K, places=12)
        self.assertAlmostEqual(spn["lam_eff"], analyt.lam_eff, places=12)
        self.assertAlmostEqual(spn["W_min"], analyt.W, places=10)
        self.assertAlmostEqual(spn["utilization"], 1.0 - analyt.pi[0], places=12)

    def test_welch_noon_cafeteria_warmup(self) -> None:
        welch = welch_noon_cafeteria_analysis(n_reps=10, window_w=5)
        self.assertEqual(len(welch["y_bar"]), 121)
        self.assertEqual(len(welch["y_welch"]), 121)
        self.assertGreaterEqual(welch["warmup_period_min"], 0)
        self.assertLess(welch["warmup_period_min"], 60)

    def test_exported_results_and_all_six_traces(self) -> None:
        results_path = pathlib.Path("data/results.json")
        web_results_path = pathlib.Path("web/data/results.json")
        self.assertTrue(results_path.exists(), "Run `python -m sim.experiments` first.")
        self.assertTrue(web_results_path.exists())

        data = json.loads(results_path.read_text(encoding="utf-8"))
        self.assertGreaterEqual(data["n_replications"], 20)
        for key in list_scenario_keys():
            self.assertIn(key, data["scenarios"])
            tr_data_path = pathlib.Path(f"data/traces/{key}.json")
            tr_web_path = pathlib.Path(f"web/data/traces/{key}.json")
            self.assertTrue(tr_data_path.exists(), f"Missing {tr_data_path}")
            self.assertTrue(tr_web_path.exists(), f"Missing {tr_web_path}")
            validate_trace_schema(json.loads(tr_data_path.read_text(encoding="utf-8")))

        # Smart ventilation must reduce max_co2_ppm vs baseline
        base_co2 = data["scenarios"]["baseline"]["metrics"]["max_co2_ppm"]["mean"]
        smart_co2 = data["scenarios"]["smart_ventilation"]["metrics"]["max_co2_ppm"]["mean"]
        self.assertLess(smart_co2, base_co2)
        self.assertLessEqual(smart_co2, 1050.0)


if __name__ == "__main__":
    unittest.main()
