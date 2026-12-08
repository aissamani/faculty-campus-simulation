"""Verification and unit tests for sim/fsm.py, sim/model.py, and sim/export_trace.py (Phase 2)."""

from __future__ import annotations

import ast
import json
import pathlib
import tempfile
import unittest

from sim.export_trace import export_trace, validate_trace_schema
from sim.fsm import LabComputerFSM, LabComputerState, RoomFSM, RoomState
from sim.model import FacultySimulation, SimConfig


class TestFSMs(unittest.TestCase):
    """Tests for RoomFSM and LabComputerFSM state transitions."""

    def test_room_fsm_lifecycle_and_invalid_guard(self) -> None:
        fsm = RoomFSM("CLASS_01")
        self.assertEqual(fsm.state, RoomState.FREE)
        self.assertEqual(fsm.trigger("reserve", 25.0), RoomState.RESERVED)
        self.assertEqual(fsm.trigger("session_start", 30.0), RoomState.OCCUPIED)
        self.assertEqual(fsm.trigger("session_end", 120.0), RoomState.CLEANING)
        self.assertEqual(fsm.trigger("cleaning_done", 125.0), RoomState.FREE)
        self.assertEqual(len(fsm.history), 4)

        with self.assertRaises(ValueError):
            fsm.trigger("session_end", 130.0)

        fsm.trigger("fault", 140.0)
        self.assertEqual(fsm.state, RoomState.OUT_OF_SERVICE)
        fsm.trigger("repair", 160.0)
        self.assertEqual(fsm.state, RoomState.FREE)

    def test_lab_computer_fsm_lifecycle(self) -> None:
        pc = LabComputerFSM("LAB_1_PC01", record_history=True)
        self.assertEqual(pc.state, LabComputerState.AVAILABLE)
        self.assertEqual(pc.trigger("allocate", 10.0), LabComputerState.IN_USE)
        self.assertEqual(pc.trigger("release", 55.0), LabComputerState.AVAILABLE)
        self.assertEqual(pc.trigger("maintain", 60.0), LabComputerState.MAINTENANCE)
        self.assertEqual(pc.trigger("repair", 90.0), LabComputerState.AVAILABLE)
        with self.assertRaises(ValueError):
            pc.trigger("release", 95.0)


class TestSimulatorVerification(unittest.TestCase):
    """Verification tests: no numpy.random, 5-student hand trace, flow conservation, blocking."""

    def test_no_numpy_random_in_sim_package(self) -> None:
        """RULES.md #3: No numpy.random anywhere inside sim/."""
        sim_dir = pathlib.Path(__file__).resolve().parent.parent / "sim"
        for py_file in sim_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr == "random":
                    if isinstance(node.value, ast.Name) and node.value.id in {"np", "numpy"}:
                        self.fail(f"Forbidden numpy.random reference in {py_file.name}")

    def test_five_student_one_room_hand_trace(self) -> None:
        """Verify SimPy trace against a hand-calculated 5-student / 1-room trace.

        Hand trace over t in [0, 20] min:
            S0: arr=1.0, stay=5.0 -> dep=6.0
            S1: arr=2.0, stay=6.0 -> dep=8.0
            S2: arr=4.0, stay=5.0 -> dep=9.0
            S3: arr=7.0, stay=4.0 -> dep=11.0
            S4: arr=10.0, stay=5.0 -> dep=15.0

        Expected snapshot headcounts in CLASS_01 at integer minutes:
            t=0: 0
            t=1: 1 (S0)
            t=2: 2 (S0, S1)
            t=3: 2 (S0, S1)
            t=4,5: 3 (S0, S1, S2)
            t=6: 2 (S1, S2; S0 departs at 6.0)
            t=7: 3 (S1, S2, S3)
            t=8: 2 (S2, S3; S1 departs at 8.0)
            t=9: 1 (S3; S2 departs at 9.0)
            t=10: 2 (S3, S4)
            t=11..14: 1 (S4; S3 departs at 11.0)
            t=15..20: 0 (S4 departs at 15.0)
        """
        arrivals = [
            (1.0, 5.0, "CLASS_01"),
            (2.0, 6.0, "CLASS_01"),
            (4.0, 5.0, "CLASS_01"),
            (7.0, 4.0, "CLASS_01"),
            (10.0, 5.0, "CLASS_01"),
        ]
        cfg = SimConfig(
            seed=1,
            sim_duration_min=20.0,
            student_capacity=10,
            num_teachers=0,
            num_amphitheaters=0,
            num_classrooms=1,
            num_labs=0,
            use_default_timetable=False,
            enable_teachers=False,
            enable_printer_stream=False,
            deterministic_arrivals=arrivals,
        )
        res = FacultySimulation(cfg).run()

        self.assertEqual(res.arrivals_attempted, 5)
        self.assertEqual(res.arrivals_accepted, 5)
        self.assertEqual(res.departures, 5)
        self.assertEqual(res.present_end, 0)
        self.assertEqual(res.entrance_rejections, 0)
        self.assertEqual(res.student_sojourns, [5.0, 6.0, 5.0, 4.0, 5.0])

        expected_counts = [
            0, 1, 2, 2, 3, 3, 2, 3, 2, 1, 2, 1, 1, 1, 1, 0, 0, 0, 0, 0, 0
        ]
        observed_counts = [snap["rooms"]["CLASS_01"]["count"] for snap in res.snapshots]
        self.assertEqual(observed_counts, expected_counts)

        # Flow conservation at every minute
        for snap in res.snapshots:
            tot = snap["totals"]
            self.assertEqual(
                tot["arrivals_accepted"], tot["departures"] + tot["students_present"]
            )

    def test_capacity_blocking_and_flow_conservation(self) -> None:
        """Arrivals beyond student_capacity are rejected while flow conservation holds."""
        arrivals = [
            (1.0, 10.0, "CLASS_01"),
            (2.0, 10.0, "CLASS_01"),
            (3.0, 10.0, "CLASS_01"),
            (4.0, 10.0, "CLASS_01"),  # blocked
            (5.0, 10.0, "CLASS_01"),  # blocked
        ]
        cfg = SimConfig(
            seed=2,
            sim_duration_min=20.0,
            student_capacity=3,
            num_teachers=0,
            num_amphitheaters=0,
            num_classrooms=1,
            num_labs=0,
            use_default_timetable=False,
            enable_teachers=False,
            enable_printer_stream=False,
            deterministic_arrivals=arrivals,
        )
        res = FacultySimulation(cfg).run()
        self.assertEqual(res.arrivals_attempted, 5)
        self.assertEqual(res.arrivals_accepted, 3)
        self.assertEqual(res.entrance_rejections, 2)
        self.assertEqual(res.departures, 3)
        self.assertEqual(res.present_end, 0)
        self.assertEqual(
            res.arrivals_accepted, res.departures + res.present_end
        )

    def test_full_baseline_simulation_and_trace_export(self) -> None:
        """Run full-day baseline (07:30-18:00), verify flow conservation & JSON trace."""
        cfg = SimConfig(seed=42, scenario_name="baseline")
        res = FacultySimulation(cfg).run()

        self.assertEqual(len(res.snapshots), 631)
        self.assertEqual(
            res.arrivals_attempted, res.arrivals_accepted + res.entrance_rejections
        )
        self.assertEqual(
            res.arrivals_accepted, res.departures + res.present_end
        )
        self.assertGreater(res.arrivals_accepted, 1000)
        self.assertGreater(res.fsm_transitions_count, 50)
        self.assertGreater(res.max_co2_ppm, 420.0)

        with tempfile.TemporaryDirectory() as tmpdir:
            trace_file = pathlib.Path(tmpdir) / "baseline.json"
            export_trace(res, output_path=trace_file, mirror_web_path=None)
            self.assertTrue(trace_file.exists())
            # Compactness check: should stay well below 5 MB for 1200+ agents
            self.assertLess(trace_file.stat().st_size, 5 * 1024 * 1024)
            data = json.loads(trace_file.read_text(encoding="utf-8"))
            validate_trace_schema(data)

    def test_teacher_present_at_front_podium_during_active_class(self) -> None:
        """Every active scheduled session has a teacher present in the room with seat=-1."""
        cfg = SimConfig(seed=42, scenario_name="baseline")
        res = FacultySimulation(cfg).run()
        teacher_tracks = [
            v for v in res.agent_keyframes.values() if v["role"] == "teacher"
        ]
        self.assertEqual(len(teacher_tracks), 80)
        teaching_kfs = [
            kf
            for tr in teacher_tracks
            for kf in tr["keyframes"]
            if kf["room"].startswith(("AMPHI_", "CLASS_", "LAB_"))
        ]
        self.assertGreater(len(teaching_kfs), 30)
        for kf in teaching_kfs:
            self.assertEqual(kf["seat"], -1)

    def test_no_occupied_classroom_or_amphi_without_teacher(self) -> None:
        """Every minute [0..629], any occupied or active CLASS_*/AMPHI_* has a teacher inside."""
        for sc_name, extra in (
            ("baseline", {}),
            ("plus_20_students", {"student_capacity": 1440, "arrival_scale": 1.2}),
            ("shifted_timetable", {"half_shifted_timetable": True}),
        ):
            cfg = SimConfig(seed=42, scenario_name=sc_name, **extra)
            res = FacultySimulation(cfg).run()
            self.assertEqual(res.present_end, 0)
            for snap in res.snapshots[:-1]:
                for rid, rinfo in snap["rooms"].items():
                    if rid.startswith(("CLASS_", "AMPHI_")):
                        if rinfo["students"] > 0 or rinfo["state"] == "OCCUPIED":
                            self.assertGreaterEqual(
                                rinfo["teachers"],
                                1,
                                f"Teacher missing at t={snap['t']} in {rid} ({sc_name}): {rinfo}",
                            )


if __name__ == "__main__":
    unittest.main()
