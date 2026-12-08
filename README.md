# Faculty Discrete-Event Simulation & Interactive 3D Campus

A rigorous SimPy + analytical modeling project of a university faculty (`07:30–18:00`) whose real simulation outputs drive an interactive 3D campus built with Three.js.

---

## Project Structure

```text
sim/
  rng.py            Custom Park-Miller LCG (16807, 2^31-1), variates & validation
  fsm.py            RoomFSM and LabComputerFSM state machines
  model.py          SimPy process-interaction campus simulator
  scenarios.py      Baseline + 5 what-if scenario definitions
  experiments.py    20 replications, 95% CIs, Welch's method, validation & exports
  export_trace.py   Compact JSON trace exporter for Three.js
analysis/
  analytics.py      Goodness-of-fit, NHPP, DTMC, M/M/c, M/M/1/K, Erlang B
  petri.py          Lab allocation Petri net & isomorphic SPN/CTMC
  air_quality.py    Classroom CO2 ODE: Euler, RK4, exact, Q_min
  figures/          Saved diagnostic & experimental plots
data/
  empirical_dataset.csv
  results.json
  traces/           Compact JSON traces for all 6 scenarios
web/
  index.html        Interactive 3D campus + analytics dashboard (no backend)
  styles.css
  src/              Three.js ES modules (layout, pathfinding, campus, agents, scene, ui, dashboard)
  data/             Mirrored JSON traces & results for static serving
tests/
  test_rng.py
  test_sim.py
  test_analytics.py
  test_experiments.py
  test_web_assets.py
report/
  report.md         Technical report, SPEC.md audit checklist, and 5-min demo script
```

---

## Explicit Modeling Assumptions

1. **Enrolled Capacity & Blocking:** Campus student capacity is `1200` concurrent students (`1440` in `+20%` scenario). When `1200` students are already on campus, any arriving student from the NHPP entrance stream $\lambda(t)$ is blocked and counted in `entrance_rejections`. Departed students free their pool slot so `arrivals_accepted == departures + present` holds identically at every minute.
2. **Student Stay Time:** Truncated normal $\mathcal{N}(5\text{ h}, 1.5\text{ h})$ (min $1\text{ h}$) applies exclusively to faculty/teachers (`80` teachers). Each admitted student leaves after completing `1–3` remaining scheduled sessions for their group, subject to a random minimum campus stay drawn from $\text{Uniform}(90, 180)\text{ min}$ and hard closing at `18:00` (`t = 630`).
3. **Timetable Group Assignment Rule:** The student body is partitioned into `12` equal groups (`G01..G12`) split into two cohorts:
   - **Cohort A (`G01..G06`):** Assigned to `AMPHI_1`, `AMPHI_2`, `CLASS_01..CLASS_06`, `LAB_1`, `LAB_2`.
   - **Cohort B (`G07..G12`):** Assigned to `AMPHI_3`, `AMPHI_4`, `CLASS_07..CLASS_12`, `LAB_3`.
   This cohort separation ensures zero room collisions when Cohort B's timetable is shifted by `+30 min` in Scenario #4. Between scheduled sessions, students transition every `30 min` via the Markov chain $P$ over `{C, L, B, F, O}`.
4. **Classroom Ventilation:** Baseline ventilation is $Q = 400\text{ m}^3/\text{h}$ for all 12 classrooms ($V = 200\text{ m}^3$, $G = 0.018\text{ m}^3/\text{h}$ per occupant, $C_{\text{out}} = 420\text{ ppm}$). Scenario #5 (`smart_ventilation`) switches classrooms to $Q_{\min} = 1241.27\text{ m}^3/\text{h}$ while classrooms are occupied/active.

---

## JSON Trace Schema (`schema_version: "1.0"`)

Exported by `sim/export_trace.py` to `data/traces/<scenario>.json` and `web/data/traces/<scenario>.json`.

```json
{
  "schema_version": "1.0",
  "meta": {
    "scenario": "baseline",
    "seed": 42,
    "start_clock": "07:30",
    "end_clock": "18:00",
    "duration_min": 630,
    "student_capacity": 1200,
    "num_teachers": 80,
    "closed_labs": [],
    "cafeteria_counters": 3,
    "cafeteria_noon_extra_counters": 0,
    "ventilation_q_default": 400.0,
    "ventilation_q_class_override": null,
    "rooms": {
      "AMPHI_1": { "type": "amphi", "capacity": 200 },
      "CLASS_01": { "type": "classroom", "capacity": 40 }
    }
  },
  "summary": {
    "arrivals_attempted": 2160,
    "arrivals_accepted": 2160,
    "departures": 2160,
    "present_end": 0,
    "entrance_rejections": 0,
    "printer_arrivals": 250,
    "printer_rejections": 0,
    "lab_attempts": 180,
    "lab_rejections": 0,
    "cafeteria_served": 320,
    "avg_cafeteria_wait_min": 0.15,
    "avg_cafeteria_noon_wait_min": 0.25,
    "avg_printer_wait_min": 1.8,
    "peak_occupancy": 980,
    "mean_occupancy": 590.0,
    "max_co2_ppm": 945.2
  },
  "snapshots": [
    {
      "t": 0,
      "rooms": {
        "CLASS_01": { "count": 0, "capacity": 40, "util": 0.0, "state": "FREE", "co2": 420.0 }
      },
      "queues": {
        "cafeteria_len": 0,
        "cafeteria_busy": 0,
        "printer_len": 0,
        "printer_busy": 0
      },
      "totals": {
        "students_present": 0,
        "teachers_present": 0,
        "arrivals_accepted": 0,
        "departures": 0,
        "entrance_rejections": 0,
        "printer_rejections": 0,
        "lab_rejections": 0
      }
    }
  ],
  "agents": [
    {
      "id": "S0000",
      "role": "student",
      "slot": 0,
      "kf": [
        { "t": 0.42, "loc": "O", "room": "OUTDOOR", "seat": null },
        { "t": 30.0, "loc": "C", "room": "AMPHI_1", "seat": 0 },
        { "t": 312.5, "loc": "EXIT", "room": "OFF_CAMPUS", "seat": null }
      ]
    }
  ]
}
```

### Field Notes
- `snapshots`: Exactly `631` per-minute records (`t = 0` for `07:30` through `t = 630` for `18:00`). `co2` is populated in ppm for classrooms and `null` for other room types.
- `agents[].kf`: Sparse keyframes emitted **only** when `(loc, room, seat)` changes.
  - `role`: `"student"` or `"teacher"`.
  - `slot`: Reusable instanced mesh slot (`0..student_capacity-1` for students, `0..num_teachers-1` for teachers).
  - `loc`: Markov state (`"C"`, `"L"`, `"B"`, `"F"`, `"O"`) or `"EXIT"` on departure.

---

## Reproducing Everything from a Clean Checkout

```powershell
# 1. RNG validation & histograms
python -m sim.rng

# 2. Phase 3 analytical models, Petri net/SPN & CO2 ODE
python -m analysis.analytics
python -m analysis.petri
python -m analysis.air_quality

# 3. Phase 4 experiments (20 replications x 6 scenarios, results.json, all 6 traces)
python -m sim.experiments

# 4. Run full automated test suite
python -m unittest discover -s tests -v

# 5. Launch the 3D campus & dashboard (no backend)
python -m http.server 8000 --directory web
# Then open http://localhost:8000 in your browser
```
