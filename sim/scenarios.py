"""Scenario definitions for Phase 4 experiments (Baseline + 5 What-If Scenarios).

Implements SPEC.md Section 4 and approved modeling specifications:
    0. baseline: SPEC defaults (1200 cap, 3 labs, c=3 cafeteria, Q=400 m^3/h)
    1. plus_20_students: +20% student population (1440 cap, 1.2x arrivals)
    2. one_lab_closed: LAB_3 closed for maintenance (2 labs = 60 computers)
    3. cafeteria_plus_one_noon: +1 cafeteria counter during noon (11:30-13:30)
    4. shifted_timetable: +30 min timetable shift for half of groups (G07..G12)
    5. smart_ventilation: Classrooms use Q_min from Phase 3 during active classes
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from analysis.air_quality import find_min_ventilation_q
from sim.model import SimConfig


@dataclass(frozen=True)
class ScenarioSpec:
    """Metadata and configuration factory for a simulation scenario."""

    key: str
    label: str
    description: str


SCENARIO_SPECS: List[ScenarioSpec] = [
    ScenarioSpec(
        key="baseline",
        label="Baseline (SPEC Defaults)",
        description="1200 student cap, 3 labs (90 PCs), 3 cafeteria counters, Q=400 m^3/h.",
    ),
    ScenarioSpec(
        key="plus_20_students",
        label="+20% Student Population",
        description="Student capacity raised to 1440 and entrance/printer demand scaled by 1.20x.",
    ),
    ScenarioSpec(
        key="one_lab_closed",
        label="1 Computer Lab Closed",
        description="LAB_3 closed for maintenance (60 computers open across LAB_1 & LAB_2).",
    ),
    ScenarioSpec(
        key="cafeteria_plus_one_noon",
        label="Cafeteria +1 Counter at Noon",
        description="Opens a 4th cafeteria counter during the 11:30-13:30 lunch rush.",
    ),
    ScenarioSpec(
        key="shifted_timetable",
        label="Timetable Shifted +30m (Half)",
        description="Shifts all scheduled sessions by +30 min for Cohort B (groups G07..G12).",
    ),
    ScenarioSpec(
        key="smart_ventilation",
        label="Smart Ventilation (Q_min)",
        description="Sets classroom ventilation to analytical Q_min (~1241.3 m^3/h) during active classes.",
    ),
]


def get_scenario_config(
    key: str,
    seed: int = 42,
    record_keyframes: bool = True,
    record_snapshots: bool = True,
) -> SimConfig:
    """Construct a SimConfig for the named scenario with a given seed."""
    base = dict(
        seed=seed,
        scenario_name=key,
        record_keyframes=record_keyframes,
        record_snapshots=record_snapshots,
    )
    if key == "baseline":
        return SimConfig(**base)
    if key == "plus_20_students":
        return SimConfig(
            **base,
            student_capacity=1440,
            arrival_scale=1.20,
        )
    if key == "one_lab_closed":
        return SimConfig(
            **base,
            closed_labs=("LAB_3",),
        )
    if key == "cafeteria_plus_one_noon":
        return SimConfig(
            **base,
            cafeteria_noon_extra_counters=1,
        )
    if key == "shifted_timetable":
        return SimConfig(
            **base,
            half_shifted_timetable=True,
            timetable_shift_min=30.0,
        )
    if key == "smart_ventilation":
        q_min = find_min_ventilation_q()
        return SimConfig(
            **base,
            ventilation_q_class_override=q_min,
        )
    raise ValueError(f"Unknown scenario key: {key!r}")


def list_scenario_keys() -> List[str]:
    """Return ordered list of scenario keys."""
    return [s.key for s in SCENARIO_SPECS]


def get_scenario_meta_map() -> Dict[str, Dict[str, str]]:
    """Return scenario labels & descriptions keyed by scenario key."""
    return {
        s.key: {"label": s.label, "description": s.description}
        for s in SCENARIO_SPECS
    }
