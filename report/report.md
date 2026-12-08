# Faculty Campus Simulation & Digital Twin — Technical Report

**Working Day Scope:** `07:30–18:00` (`630` minutes)  
**Core Stack:** Python 3.12 (`simpy`, `numpy`, `scipy`, `matplotlib`), custom Park-Miller LCG (`16807`, $2^{31}-1$), and Three.js WebGL interactive 3D campus.

---

## 1. System Classification & Explicit Simplifying Assumptions

### 1.1 System Classification
- **Static vs. Dynamic:** **Dynamic** — Campus occupancy, room FSM states, queue lengths, and indoor $\text{CO}_2$ evolve continuously over the `07:30–18:00` working day.
- **Deterministic vs. Stochastic:** **Stochastic** — Driven by non-homogeneous Poisson arrivals $\lambda(t)$, exponential service/session times, discrete Markov location transitions $P$, and truncated-normal faculty sojourn times, layered onto a deterministic 6-session group timetable.
- **Discrete vs. Continuous (Hybrid):** Primarily **discrete-event** (SimPy process-interaction worldview for arrivals, queueing, resource allocation, and FSM state changes), coupled with a **continuous** per-classroom $\text{CO}_2$ mass-balance ODE sub-model.
- **Simulation Horizon Type:** **Terminating** (`07:30–18:00` single working day starting empty and closing at `18:00`), complemented by **steady-state** analysis of the noon cafeteria peak (`11:30–13:30`) via Welch's method.

### 1.2 Explicit Simplifying Assumptions
1. **Homogeneous Student Population (`1200` Capacity Cap):** Students form a single homogeneous population without academic specialties ([RULES.md](file:///c:/Users/hp/Documents/ms_grav/RULES.md)). When `1200` students (`1440` in `+20%`) are simultaneously present on campus, arriving students from $\lambda(t)$ are blocked and counted as `entrance_rejections`. Departed students release their slot so exact flow conservation (`arrivals_accepted == departures + present`) holds at every instant.
2. **Student Stay Time vs. Faculty Sojourn:** The SPEC truncated normal $\mathcal{N}(5\text{ h}, 1.5\text{ h}) \ge 1\text{ h}$ governs the `80` teachers (`_teacher_process`). Each admitted student leaves after completing `1–3` remaining scheduled sessions for their group, subject to a random minimum stay $\text{Uniform}(90, 180)\text{ min}$ and hard campus close at `18:00`.
3. **12-Group Timetable Assignment Rule:** Enrolled capacity is partitioned into 12 equal groups (`G01–G12`) split into two room-disjoint cohorts:
   - **Cohort A (`G01–G06`):** `AMPHI_1`, `AMPHI_2`, `CLASS_01–CLASS_06`, `LAB_1`, `LAB_2`.
   - **Cohort B (`G07–G12`):** `AMPHI_3`, `AMPHI_4`, `CLASS_07–CLASS_12`, `LAB_3`.
   Between scheduled sessions, students transition every `30 min` using Markov matrix $P$ over `{C, L, B, F, O}`.
4. **Classroom Ventilation:** Baseline ventilation is $Q = 400\text{ m}^3/\text{h}$ for all 12 classrooms ($V = 200\text{ m}^3$, $G = 0.018\text{ m}^3/\text{h}$ per occupant, $C_{\text{out}} = 420\text{ ppm}$). Scenario #5 (`smart_ventilation`) switches classrooms to $Q_{\min} = 1241.27\text{ m}^3/\text{h}$ whenever occupied/active (`scheduled_active or occupants > 0`).
5. **Printing Service Stream:** Driven as an independent Poisson arrival process ($\lambda = 0.4\text{ jobs/min}$, $\text{Exp}(\text{mean}=2\text{ min})$, $K=10$) matching SPEC Section 2.
6. **Spatial & Travel Abstraction:** Discrete-event resource timers govern service/sojourn durations; in the 3D view, instanced walkers interpolate along hallway spine waypoints at ~`82 m/min` between trace keyframes.

---

## 2. Finite State Machines (FSMs)

Implemented in [sim/fsm.py](file:///c:/Users/hp/Documents/ms_grav/sim/fsm.py).

### 2.1 Teaching Room FSM (`RoomFSM`)
```mermaid
stateDiagram-v2
    [*] --> FREE
    FREE --> RESERVED : reserve
    FREE --> OCCUPIED : occupy
    FREE --> OUT_OF_SERVICE : fault / close
    RESERVED --> OCCUPIED : session_start
    RESERVED --> FREE : cancel
    RESERVED --> OUT_OF_SERVICE : fault
    OCCUPIED --> CLEANING : session_end
    OCCUPIED --> FREE : vacate
    OCCUPIED --> OUT_OF_SERVICE : fault
    CLEANING --> FREE : cleaning_done
    CLEANING --> OUT_OF_SERVICE : fault
    OUT_OF_SERVICE --> FREE : repair
```

### 2.2 Lab Computer FSM (`LabComputerFSM`)
```mermaid
stateDiagram-v2
    [*] --> AVAILABLE
    AVAILABLE --> IN_USE : allocate
    AVAILABLE --> MAINTENANCE : maintain
    AVAILABLE --> OFFLINE : power_off
    IN_USE --> AVAILABLE : release
    IN_USE --> MAINTENANCE : fail
    IN_USE --> OFFLINE : power_off
    MAINTENANCE --> AVAILABLE : repair
    MAINTENANCE --> OFFLINE : power_off
    OFFLINE --> AVAILABLE : power_on
    OFFLINE --> MAINTENANCE : maintain
```

---

## 3. RNG & Analytical Results (Phases 1 & 3)

### 3.1 Custom LCG Validation (`n = 10,000`, $\alpha = 0.05$, seed `42`)
Implemented in [sim/rng.py](file:///c:/Users/hp/Documents/ms_grav/sim/rng.py) with $X_{i+1} = 16807\,X_i \pmod{2^{31}-1}$.
- **Small-modulus period verification:** $(a=3, m=31) \implies 30$; $(a=5, m=7) \implies 6$; $(a=2, m=11) \implies 10$.
- **Hypothesis Tests vs. Python `random.Random`:**
  - Chi-square (20 bins): LCG `stat = 11.7600, p = 0.8956` (**PASS**); Python `stat = 27.8800, p = 0.0858` (**PASS**).
  - 1-sample KS vs. $U(0,1)$: LCG `stat = 0.0078, p = 0.5671` (**PASS**); Python `stat = 0.0063, p = 0.8256` (**PASS**).
  - 2-sample KS (LCG vs. Python): `stat = 0.0108, p = 0.6042` (**PASS**).
  - Runs Up-and-Down: LCG `z = -0.1265, p = 0.8993` (`runs = 6661`, $E[R] = 6666.3$) (**PASS**).

### 3.2 Analytical Sub-Models ([analysis/](file:///c:/Users/hp/Documents/ms_grav/analysis/))
- **Empirical Dataset GOF ([empirical_dataset.csv](file:///c:/Users/hp/Documents/ms_grav/data/empirical_dataset.csv)):**
  - 5-min entrance bins: $\bar{x} = 79.50$, $s^2 = 75.10$, $\hat{\lambda} = 15.90\text{ /min}$, $\chi^2\ p = 0.4506$ (**PASS**).
  - Cafeteria service ($n=20$): $\bar{x} = 1.495\text{ min}$, $\hat{\mu} = 0.669\text{ /min}$, KS $p = 0.1946$, $\chi^2\ p = 0.3012$ (**PASS**).
- **NHPP Integral:** $\mathbb{E}[N(7{:}30, 9{:}30)] = 30 \cdot 15 + 90 \cdot 3 = 720.0$ students (`2160.0` full-day integral).
- **30-min DTMC $P$:** Irreducible = `True`, Aperiodic = `True`. Stationary vector:
  $$\pi^* = (C: 0.4395,\; L: 0.1667,\; B: 0.1508,\; F: 0.1319,\; O: 0.1111)$$
  Expected library headcount for $N = 900$: $900 \cdot \pi_B = 135.71$ students.
- **Queueing Models:**
  - **Cafeteria $M/M/3$ Peak ($\lambda=2.0, \mu=1/1.2$):** $\rho = 0.8000$, $\pi_0 = 0.0562$, $P_W = 0.6472$, $L_q = 2.5888$, $W_q = 1.2944\text{ min}$, $W = 2.4944\text{ min}$. Minimum counters for $W_q < 2\text{ min}$: **$c = 3$**.
  - **Printer $M/M/1/10$ ($\lambda=0.4, \mu=0.5$):** $\rho = 0.8000$, $\pi_K = 0.02349$, $\lambda_{\text{eff}} = 0.39060\text{ /min}$, $W = 7.5942\text{ min}$, $L = 2.9663$. Minimum capacity for $\pi_K < 0.01$: **$K = 14$**.
  - **Free-Access Labs Erlang B ($a = 22.5$):** $B(30, 22.5) = 2.472 \times 10^{-2}$, $B(60, 22.5) = 2.749 \times 10^{-11}$, $B(90, 22.5) = 5.661 \times 10^{-27}$.
  - **Operational Laws:** Printer $U = \lambda_{\text{eff}} S = 0.7812 = 1 - \pi_0$; Little's $L = \lambda_{\text{eff}} W = 2.9663$.
- **Petri Net & SPN/CTMC ([petri.py](file:///c:/Users/hp/Documents/ms_grav/analysis/petri.py)):** `6` places, `4` transitions, `3` reachable markings, `4` P-invariants ($y^T C = 0$); 1-safe, mutual exclusion holds, deadlock-free, and L4-live. Isomorphic CTMC stationary $\pi = [0.4, 0.3, 0.3] \implies$ **30.00%** scheduled lab usage.
- **Classroom $\text{CO}_2$ ODE ([air_quality.py](file:///c:/Users/hp/Documents/ms_grav/analysis/air_quality.py)):** At $Q=400\text{ m}^3/\text{h}$, $n=40$, $t=1.5\text{ h}$: $C_{\text{exact}} = 2130.38\text{ ppm}$ (Euler max error `34.56 ppm`, RK4 max error `6.00e-4 ppm`). Critical ventilation keeping $C(t) \le 1000\text{ ppm}$: **$Q_{\min} = 1241.27\text{ m}^3/\text{h}$**.

---

## 4. Simulation Verification, Validation & Scenario Results (Phases 2 & 4)

### 4.1 Verification & Validation Cross-Check
- **5-Student / 1-Room Hand Trace:** Exact snapshot occupancy `[0,1,2,2,3,3,2,3,2,1,2,1,1,1,1,0,0,0,0,0,0]` and flow conservation verified in [test_sim.py](file:///c:/Users/hp/Documents/ms_grav/tests/test_sim.py).
- **NHPP (`07:30–09:30`, 20 reps):** Sim = `720.45` (`95% CI [709.25, 731.65]`) vs. Analytical = `720.0` (inside CI).
- **Welch's Method (Noon Peak, 20 reps, $w=5$):** Warm-up $l = 0\text{ min}$, plateau tail queue length `2.27`, steady $W_q = 0.897 \pm 0.292\text{ min}$ ($M/M/3$ analytical `1.294 min`), $\rho = 0.784 \pm 0.028$ ($M/M/3$ `0.800`).
- **Independent Printer Cross-Check:**
  | Model | $\pi_K$ (Rejection) | $\lambda_{\text{eff}}$ (/min) | $W$ (min) | Utilization |
  | :--- | :---: | :---: | :---: | :---: |
  | Analytical $M/M/1/10$ | `0.02349` | `0.39060` | `7.5942` | `0.7812` |
  | Independent SPN/CTMC | `0.02349` | `0.39060` | `7.5942` | `0.7812` |
  | SimPy Campus (20 reps) | `0.02057` | `0.39921` | `7.5104` | `0.7900` |
- **Erlang B Validation (20 reps):** At $c=30$, simulated blocking = `0.0219 ± 0.0057` vs. Erlang B `0.0247`; at $c=60, 90$, `0.0000` vs. `< 3e-11`.

### 4.2 Scenario Comparison (20 Replications Each, 95% CIs)
| Scenario | Mean Occupancy | Peak Occ. | Noon Cafeteria Wait (min) | Printer Rej. (%) | Lab Rej. (%) | Peak Classroom $\text{CO}_2$ (ppm) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `baseline` | `713.65 ± 7.78` | `1111.2` | `13.789 ± 1.497` | `2.06%` | `21.69 ± 0.89%` | `2236.8 ± 1.5` |
| `plus_20_students` | `854.91 ± 8.96` | `1311.7` | `26.778 ± 2.571` | `6.15%` | `25.34 ± 0.59%` | `2246.1 ± 1.8` |
| `one_lab_closed` | `717.95 ± 8.63` | `1118.2` | `13.674 ± 2.180` | `2.41%` | `34.18 ± 1.17%` | `2239.8 ± 1.7` |
| `cafeteria_plus_one_noon` | `713.27 ± 8.08` | `1092.8` | `4.664 ± 0.722` | `2.18%` | `21.56 ± 0.94%` | `2237.4 ± 1.9` |
| `shifted_timetable` | `721.78 ± 5.68` | `1059.0` | `9.958 ± 1.570` | `2.13%` | `14.51 ± 0.95%` | `2239.3 ± 1.6` |
| `smart_ventilation` | `708.39 ± 8.81` | `1094.5` | `11.249 ± 1.849` | `2.64%` | `21.00 ± 0.85%` | **`1014.5 ± 0.0`** |

**Required Sample Sizes ($n^*$) for 5% Relative Precision (Baseline):** `mean_occupancy`: `2`, `max_co2`: `2`, `printer_system_time`: `77`; for `±0.25 min` absolute precision on `cafeteria_noon_wait`: high post-lecture burst variance at `12:50` requires $> 1000$ replications.

**Key Insights:**
1. **Noon Cafeteria Bottleneck:** Simultaneous end-of-session release at `12:50` drives noon waits to `13.79 min` (`26.78 min` under `+20%` load). Adding `+1` noon counter cuts wait time by **66.2%** (`13.79 -> 4.66 min`).
2. **Lab Saturation & Timetable Staggering:** Closing `LAB_3` raises lab rejections from `21.69%` to `34.18%`. Shifting half the timetable by `+30 min` (`shifted_timetable`) drops lab rejections to **`14.51%`** by staggering free-access demand and scheduled lab locks.
3. **Air Quality:** Baseline $Q=400\text{ m}^3/\text{h}$ reaches `2236.8 ppm` (well above `1000 ppm`); `smart_ventilation` ($Q_{\min} = 1241.27\text{ m}^3/\text{h}$ for 40 students) drops peak classroom $\text{CO}_2$ by **54.6%** to `1014.5 ppm` (with 40 students + 1 supervising teacher).
4. **Sensitivity:** Cafeteria $c=3$ transitions into overload ($\rho = 1.12$) at `1.4x` demand (`sim Wq = 11.77 min`), while $c=4$ keeps $W_q = 1.28\text{ min}$ even at `1.4x`. Free-access lab blocking at $c=30$ rises from `0.35%` (`0.8x`) to `20.21%` (`1.5x`), remaining near `0%` for $c \ge 60$.

---

## 5. SPEC.md Audit Checklist & Gaps

| SPEC Section | Requirement | Status | Implementation / Evidence |
| :--- | :--- | :---: | :--- |
| §1 Scope & Classification | 07:30–18:00, 6 sessions, entities, classification & assumptions | `[x]` | [sim/model.py](file:///c:/Users/hp/Documents/ms_grav/sim/model.py), [report.md](file:///c:/Users/hp/Documents/ms_grav/report/report.md) |
| §1 FSMs | Room FSM & Lab Computer FSM + triggering events | `[x]` | [sim/fsm.py](file:///c:/Users/hp/Documents/ms_grav/sim/fsm.py), [test_sim.py](file:///c:/Users/hp/Documents/ms_grav/tests/test_sim.py) |
| §1 Custom RNG | LCG (16807, 2^31-1), small-modulus period, $\chi^2$, KS ($\alpha=0.05$), runs, inverse transform, Box-Muller | `[x]` | [sim/rng.py](file:///c:/Users/hp/Documents/ms_grav/sim/rng.py), [test_rng.py](file:///c:/Users/hp/Documents/ms_grav/tests/test_rng.py) |
| §1 SimPy Simulator | Process-interaction, $\lambda(t)$, timetable, Markov chain, resources, counters | `[x]` | [sim/model.py](file:///c:/Users/hp/Documents/ms_grav/sim/model.py) |
| §1 Verification & Validation | 5-student hand trace, flow conservation, Welch, $\ge 20$ reps, sample size, sensitivity, fixed seeds | `[x]` | [test_sim.py](file:///c:/Users/hp/Documents/ms_grav/tests/test_sim.py), [sim/experiments.py](file:///c:/Users/hp/Documents/ms_grav/sim/experiments.py) |
| §2 Input Parameters | 1200 students, 80 teachers, 4 amphis, 12 rooms, 3x30 labs, 80-seat library, caf c=3, printer K=10, CO2 | `[x]` | [sim/model.py](file:///c:/Users/hp/Documents/ms_grav/sim/model.py) |
| §3 Analytical Models | GOF, NHPP, DTMC, $M/M/c$, $M/M/1/K$, Erlang B, Operational Laws, Petri/SPN, CO2 Euler/RK4/Exact/$Q_{\min}$ | `[x]` | [analytics.py](file:///c:/Users/hp/Documents/ms_grav/analysis/analytics.py), [petri.py](file:///c:/Users/hp/Documents/ms_grav/analysis/petri.py), [air_quality.py](file:///c:/Users/hp/Documents/ms_grav/analysis/air_quality.py) |
| §4 Outputs & Cross-Tool | Empirical CSV, figures, 5 what-if scenarios, independent SPN/CTMC cross-check | `[x]` | [sim/scenarios.py](file:///c:/Users/hp/Documents/ms_grav/sim/scenarios.py), [sim/experiments.py](file:///c:/Users/hp/Documents/ms_grav/sim/experiments.py) |
| §5 Dashboard & 3D View | Three.js 3D campus, occupancy/queues/CO2 overlays, presets, scrubber, tooltips, scenario switcher, 3 charts | `[x]` | [web/index.html](file:///c:/Users/hp/Documents/ms_grav/web/index.html), [web/src/](file:///c:/Users/hp/Documents/ms_grav/web/src/) |

### Identified Gaps & Limitations
1. **External JMT GUI File:** Used an independent Python SPN/CTMC reachability & generator matrix cross-check (`printer_spn_crosscheck`) instead of an external `.jsimg` JMT GUI file.
2. **Three.js CDN Dependency:** `web/index.html` loads Three.js `0.170.0` via `unpkg.com` importmap, so opening the 3D view requires internet access and a local static HTTP server (`python -m http.server 8000 --directory web`).
3. **Browser Headless Execution:** `node` and Playwright/headless browser tests were not run inside the restricted sandbox; automated web verification covers asset presence, ES module import resolution, DOM ID integrity, and exact 23-room schema alignment (`tests/test_web_assets.py`).

---

## 6. Five-Minute Live Demo Script

- **0:00–0:45 — Problem & Architecture:** Show `SPEC.md` parameters and run `python -m unittest discover -s tests -v` in a terminal to prove custom Park-Miller LCG validation, 5-student hand trace, flow conservation, and analytical models all pass deterministically.
- **0:45–1:30 — Analytical Highlights:** Open [co2_air_quality.png](file:///c:/Users/hp/Documents/ms_grav/analysis/figures/co2_air_quality.png) and [welch_noon_cafeteria.png](file:///c:/Users/hp/Documents/ms_grav/analysis/figures/welch_noon_cafeteria.png) to highlight $Q_{\min} = 1241.27\text{ m}^3/\text{h}$, $K=14$ printer sizing, and the independent SPN/CTMC cross-check.
- **1:30–2:30 — 3D Campus Tour (`Baseline`):** Launch `python -m http.server 8000 --directory web` and open `http://localhost:8000`. Click **Overview → Hallway → Library → Garden** camera presets (and **Walk as Student** to stroll on foot with the Arrow Keys) to show reflective floor, wayfinding signs, open-frame bookshelves, glowing lab screens, instanced students vs. crisp-white teachers at front podiums, animated fountain, and dynamic `07:30–18:00` sun cycle + minimap.
- **2:30–3:30 — Live Bottlenecks & Tooltips:** Scrub timeline to `12:50`. Switch to **Cafeteria** preset, hover/click `CAFETERIA` to show pinned inspector headcount & wait time alongside the 3D queue line. Switch scenario dropdown to **Cafeteria +1 Counter at Noon** and watch the 4th green counter appear and queues shrink.
- **3:30–4:20 — $\text{CO}_2$ Air-Quality Comparison:** Switch to **Classrooms** preset, toggle **CO2 Overlay: ON**, scrub to `11:00` on `baseline` (rooms glowing red near `2190 ppm`), then switch scenario to **Smart Ventilation (`Q_min`)** to show rooms staying green/amber at `<= 1000 ppm`.
- **4:20–5:00 — Dashboard & Wrap-Up:** Click **Open Dashboard** to present the three synchronized charts (room type occupation curves, queue timelines, and 95% CI bars across all 6 scenarios) and conclude with recommendations (`+1` noon counter, staggered timetable, and $Q_{\min}$ smart ventilation).
