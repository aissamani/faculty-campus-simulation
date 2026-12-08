"""Compact JSON trace exporter for the Three.js 3D campus visualization.

Outputs per-minute room headcounts, capacities, utilizations, FSM states,
CO2 levels, and queue lengths, plus sparse per-agent keyframes emitted only
when an agent changes location/room/seat. Writes canonical files under
data/traces/ and mirrors them to web/data/traces/ for static serving.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any, Dict, List, Optional

from sim.model import FacultySimulation, SimConfig, SimulationResult


def build_trace_payload(result: SimulationResult) -> Dict[str, Any]:
    """Convert a SimulationResult into the compact JSON schema consumed by web/."""
    cfg = result.config

    # Compute summary KPIs for quick display in the 3D HUD
    avg_caf_wait = (
        sum(result.cafeteria_waits) / len(result.cafeteria_waits)
        if result.cafeteria_waits
        else 0.0
    )
    avg_caf_noon_wait = (
        sum(result.cafeteria_noon_waits) / len(result.cafeteria_noon_waits)
        if result.cafeteria_noon_waits
        else 0.0
    )
    avg_printer_wait = (
        sum(result.printer_waits) / len(result.printer_waits)
        if result.printer_waits
        else 0.0
    )

    rooms_meta: Dict[str, Dict[str, Any]] = {}
    if result.snapshots:
        for rid, info in result.snapshots[0]["rooms"].items():
            if rid.startswith("AMPHI"):
                rtype = "amphi"
            elif rid.startswith("CLASS"):
                rtype = "classroom"
            elif rid.startswith("LAB"):
                rtype = "lab"
            elif rid == "LIBRARY":
                rtype = "library"
            elif rid == "CAFETERIA":
                rtype = "cafeteria"
            elif rid == "PRINTER":
                rtype = "printer"
            else:
                rtype = "outdoor"
            rooms_meta[rid] = {
                "type": rtype,
                "capacity": info["capacity"],
            }

    # Flatten agents dict into compact list ordered by slot/role
    agents_list: List[Dict[str, Any]] = []
    for agent_id, adata in result.agent_keyframes.items():
        agents_list.append(
            {
                "id": agent_id,
                "role": adata["role"],
                "slot": adata["slot"],
                "kf": adata["keyframes"],
            }
        )

    payload: Dict[str, Any] = {
        "schema_version": "1.0",
        "meta": {
            "scenario": cfg.scenario_name,
            "seed": cfg.seed,
            "start_clock": "07:30",
            "end_clock": "18:00",
            "duration_min": int(cfg.sim_duration_min),
            "student_capacity": cfg.student_capacity,
            "num_teachers": cfg.num_teachers,
            "closed_labs": list(cfg.closed_labs),
            "cafeteria_counters": cfg.cafeteria_counters,
            "cafeteria_noon_extra_counters": cfg.cafeteria_noon_extra_counters,
            "ventilation_q_default": cfg.ventilation_q_default,
            "ventilation_q_class_override": cfg.ventilation_q_class_override,
            "rooms": rooms_meta,
        },
        "summary": {
            "arrivals_attempted": result.arrivals_attempted,
            "arrivals_accepted": result.arrivals_accepted,
            "departures": result.departures,
            "present_end": result.present_end,
            "entrance_rejections": result.entrance_rejections,
            "printer_arrivals": result.printer_arrivals,
            "printer_rejections": result.printer_rejections,
            "lab_attempts": result.lab_attempts,
            "lab_rejections": result.lab_rejections,
            "cafeteria_served": result.cafeteria_served,
            "avg_cafeteria_wait_min": round(avg_caf_wait, 4),
            "avg_cafeteria_noon_wait_min": round(avg_caf_noon_wait, 4),
            "avg_printer_wait_min": round(avg_printer_wait, 4),
            "peak_occupancy": result.peak_occupancy_total,
            "mean_occupancy": round(result.mean_occupancy_total, 2),
            "max_co2_ppm": round(result.max_co2_ppm, 1),
        },
        "snapshots": result.snapshots,
        "agents": agents_list,
    }
    return payload


def export_trace(
    result: SimulationResult,
    output_path: str | pathlib.Path = "data/traces/baseline.json",
    mirror_web_path: Optional[str | pathlib.Path] = "web/data/traces/baseline.json",
) -> pathlib.Path:
    """Write compact JSON trace to data/traces/ and optionally web/data/traces/."""
    payload = build_trace_payload(result)
    serialized = json.dumps(payload, separators=(",", ":"))

    out = pathlib.Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(serialized, encoding="utf-8")

    if mirror_web_path is not None:
        web_out = pathlib.Path(mirror_web_path)
        web_out.parent.mkdir(parents=True, exist_ok=True)
        web_out.write_text(serialized, encoding="utf-8")

    return out


def validate_trace_schema(trace: Dict[str, Any]) -> None:
    """Validate required fields and invariants of an exported trace dictionary."""
    for key in ("schema_version", "meta", "summary", "snapshots", "agents"):
        if key not in trace:
            raise AssertionError(f"Missing top-level trace key: {key}")

    snaps = trace["snapshots"]
    if not snaps:
        raise AssertionError("snapshots must be non-empty.")

    for i, snap in enumerate(snaps):
        if snap["t"] != i:
            raise AssertionError(f"Expected minute t={i}, got {snap['t']}")
        totals = snap["totals"]
        if totals["arrivals_accepted"] != totals["departures"] + totals["students_present"]:
            raise AssertionError(
                f"Flow conservation violated at t={i}: {totals}"
            )

    for ag in trace["agents"]:
        if "id" not in ag or "role" not in ag or "slot" not in ag or "kf" not in ag:
            raise AssertionError(f"Invalid agent entry: {ag}")
        if not ag["kf"]:
            raise AssertionError(f"Agent {ag['id']} has empty keyframes.")
        prev_t = -1.0
        for kf in ag["kf"]:
            if kf["t"] < prev_t:
                raise AssertionError(f"Non-monotonic keyframe time for {ag['id']}")
            prev_t = kf["t"]


def generate_baseline_trace(seed: int = 42) -> pathlib.Path:
    """Run baseline simulation and export compact JSON trace."""
    cfg = SimConfig(seed=seed, scenario_name="baseline")
    res = FacultySimulation(cfg).run()
    out = export_trace(
        res,
        output_path="data/traces/baseline.json",
        mirror_web_path="web/data/traces/baseline.json",
    )
    size_kb = out.stat().st_size / 1024.0
    print(
        f"Exported baseline trace to {out} ({size_kb:.1f} KB, "
        f"{len(res.snapshots)} snapshots, {len(res.agent_keyframes)} agents)"
    )
    return out


if __name__ == "__main__":
    generate_baseline_trace()
