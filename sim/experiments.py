"""Phase 4 Experimentation, Validation, Welch Warm-Up, Sensitivity & Cross-Checks.

Implements SPEC.md Sections 1 and 4:
    - >= 20 independent replications per scenario with fixed seeds
    - 95% Student-t confidence intervals and required sample size n
    - Welch's method for noon cafeteria peak warm-up detection
    - Validation against Phase 3 analytical values and empirical dataset
    - Independent SPN/CTMC Petri net cross-check of the printing subsystem
    - Baseline + 5 What-If scenarios comparison
    - Sensitivity analysis on cafeteria wait time and lab saturation
    - Exports data/results.json (+ web/data/results.json) and 6 trace JSONs
"""

from __future__ import annotations

import json
import math
import pathlib
from typing import Any, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import simpy
from scipy import stats

from analysis.analytics import (
    analyze_empirical_goodness_of_fit,
    erlang_b,
    load_empirical_dataset,
    nhpp_expected_arrivals,
    solve_mm1k,
    solve_mmc,
)
from sim.export_trace import export_trace
from sim.model import FacultySimulation, SimulationResult
from sim.rng import LCG
from sim.scenarios import get_scenario_config, get_scenario_meta_map, list_scenario_keys


# ---------------------------------------------------------------------------
# Confidence Interval & Sample Size Utilities
# ---------------------------------------------------------------------------

def compute_ci(values: Sequence[float], alpha: float = 0.05) -> Dict[str, float]:
    """Compute mean, std, and (1 - alpha) Student-t confidence interval."""
    arr = np.asarray(values, dtype=float)
    n = len(arr)
    mean = float(np.mean(arr)) if n > 0 else 0.0
    if n <= 1:
        return {
            "n": n,
            "mean": mean,
            "std": 0.0,
            "half_width": 0.0,
            "ci_low": mean,
            "ci_high": mean,
        }
    std = float(np.std(arr, ddof=1))
    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=n - 1))
    hw = t_crit * std / math.sqrt(n)
    return {
        "n": n,
        "mean": mean,
        "std": std,
        "half_width": hw,
        "ci_low": mean - hw,
        "ci_high": mean + hw,
    }


def required_sample_size(
    values: Sequence[float],
    rel_precision: float = 0.05,
    abs_precision: float | None = None,
    alpha: float = 0.05,
) -> int:
    """Compute required replications n* for target half-width precision."""
    arr = np.asarray(values, dtype=float)
    n0 = len(arr)
    if n0 <= 1:
        return 20
    mean = abs(float(np.mean(arr)))
    std = float(np.std(arr, ddof=1))
    eps = abs_precision if abs_precision is not None else max(1e-9, rel_precision * mean)
    if std == 0.0:
        return 2
    t_crit = float(stats.t.ppf(1.0 - alpha / 2.0, df=n0 - 1))
    n_req = math.ceil((t_crit * std / eps) ** 2)
    # One iterative t-refinement pass
    if n_req > 2:
        t_ref = float(stats.t.ppf(1.0 - alpha / 2.0, df=n_req - 1))
        n_req = math.ceil((t_ref * std / eps) ** 2)
    return max(2, int(n_req))


# ---------------------------------------------------------------------------
# Welch's Method for Noon Cafeteria Peak
# ---------------------------------------------------------------------------

def _run_noon_cafeteria_simpy(
    lam: float = 2.0,
    mu: float = 1.0 / 1.2,
    c: int = 3,
    duration_min: float = 120.0,
    seed: int = 100,
) -> Tuple[List[float], List[float], float]:
    """Standalone SimPy M/M/c simulation using custom LCG for Welch & validation."""
    rng = LCG(seed=seed)
    env = simpy.Environment()
    res = simpy.Resource(env, capacity=c)
    waits: List[float] = []
    q_samples: List[float] = []
    busy_time = 0.0

    def arrivals() -> Any:
        while True:
            ia = rng.exponential(lam)
            if env.now + ia >= duration_min:
                break
            yield env.timeout(ia)
            env.process(customer())

    def customer() -> Any:
        nonlocal busy_time
        t_arr = env.now
        with res.request() as req:
            yield req
            waits.append(env.now - t_arr)
            svc = rng.exponential(mu)
            busy_time += svc
            yield env.timeout(svc)

    def observer() -> Any:
        for m in range(int(duration_min) + 1):
            q_samples.append(float(len(res.queue)))
            if m < int(duration_min):
                yield env.timeout(1.0)

    env.process(arrivals())
    env.process(observer())
    env.run(until=duration_min + 0.01)
    rho = busy_time / (c * duration_min)
    return q_samples, waits, rho


def welch_noon_cafeteria_analysis(
    n_reps: int = 20,
    window_w: int = 5,
    base_seed: int = 5000,
) -> Dict[str, Any]:
    """Apply Welch's moving-average method to the 120-min noon cafeteria peak."""
    duration = 120  # 11:30-13:30
    matrix = np.zeros((n_reps, duration + 1), dtype=float)
    steady_waits: List[float] = []
    rhos: List[float] = []

    for r in range(n_reps):
        q_ts, waits, rho = _run_noon_cafeteria_simpy(
            lam=2.0, mu=1.0 / 1.2, c=3, duration_min=float(duration), seed=base_seed + r
        )
        matrix[r, :] = q_ts[: duration + 1]
        # Post-warmup waits (after 20 min)
        if len(waits) > 30:
            steady_waits.append(float(np.mean(waits[30:])))
        else:
            steady_waits.append(float(np.mean(waits)))
        rhos.append(rho)

    y_bar = matrix.mean(axis=0)
    m_len = len(y_bar)
    y_welch = np.zeros(m_len, dtype=float)
    for i in range(m_len):
        if i == 0:
            y_welch[i] = y_bar[0]
        elif i < window_w:
            y_welch[i] = float(np.mean(y_bar[0 : 2 * i + 1]))
        else:
            right = min(m_len, i + window_w + 1)
            y_welch[i] = float(np.mean(y_bar[i - window_w : right]))

    # Estimate warm-up period as first minute after which Welch MA stays within 10%
    # of the final-half plateau (or tail mean)
    tail_mean = float(np.mean(y_welch[duration // 2 :]))
    warmup_min = 0
    for i in range(duration // 2):
        if np.all(np.abs(y_welch[i : duration - window_w] - tail_mean) <= max(0.35, 0.12 * tail_mean)):
            warmup_min = i
            break

    return {
        "n_reps": n_reps,
        "window_w": window_w,
        "duration_min": duration,
        "warmup_period_min": int(warmup_min),
        "tail_mean_queue_len": tail_mean,
        "y_bar": [round(float(x), 4) for x in y_bar],
        "y_welch": [round(float(x), 4) for x in y_welch],
        "steady_state_wq_ci": compute_ci(steady_waits),
        "steady_state_rho_ci": compute_ci(rhos),
    }


# ---------------------------------------------------------------------------
# Independent Cross-Check: SPN / CTMC Printer Model vs SimPy & M/M/1/10
# ---------------------------------------------------------------------------

def printer_spn_crosscheck(
    lam: float = 0.4,
    mu: float = 0.5,
    K: int = 10,
) -> Dict[str, Any]:
    """Independent SPN / CTMC reachability & generator solver for the Printer M/M/1/K.

    Petri Net Places:
        - P_in_sys: jobs in system (0..K)
        - P_free_slots: free buffer slots (K - P_in_sys)
    Transitions:
        - T_arr (rate lam): P_free_slots -> P_in_sys
        - T_svc (rate mu):  P_in_sys -> P_free_slots
    """
    n_states = K + 1
    Q = np.zeros((n_states, n_states), dtype=float)
    for m in range(n_states):
        if m < K:
            Q[m, m + 1] += lam
        if m > 0:
            Q[m, m - 1] += mu
        Q[m, m] = -np.sum(Q[m, :])

    A = Q.T.copy()
    A[-1, :] = 1.0
    b = np.zeros(n_states)
    b[-1] = 1.0
    pi = np.linalg.solve(A, b)

    pi_K = float(pi[K])
    lam_eff = lam * (1.0 - pi_K)
    L = float(sum(k * pi[k] for k in range(n_states)))
    W = L / lam_eff
    util = float(1.0 - pi[0])

    return {
        "model": "Independent SPN / CTMC (11 markings)",
        "pi_K": pi_K,
        "lam_eff": lam_eff,
        "L": L,
        "W_min": W,
        "utilization": util,
    }


def _run_erlang_b_simpy(
    c: int,
    lam: float = 0.5,
    mean_sess: float = 45.0,
    duration_min: float = 2000.0,
    seed: int = 700,
) -> float:
    """Standalone SimPy M/M/c/c simulator using LCG to validate Erlang B."""
    rng = LCG(seed=seed)
    env = simpy.Environment()
    busy = 0
    arrivals = 0
    blocked = 0

    def arr_proc() -> Any:
        nonlocal arrivals, blocked, busy
        while True:
            ia = rng.exponential(lam)
            if env.now + ia >= duration_min:
                break
            yield env.timeout(ia)
            arrivals += 1
            if busy >= c:
                blocked += 1
            else:
                busy += 1
                env.process(use_pc())

    def use_pc() -> Any:
        nonlocal busy
        dur = rng.exponential(1.0 / mean_sess)
        yield env.timeout(dur)
        busy -= 1

    env.process(arr_proc())
    env.run(until=duration_min)
    return (blocked / arrivals) if arrivals > 0 else 0.0


# ---------------------------------------------------------------------------
# Full Scenario Experiment Runner
# ---------------------------------------------------------------------------

def _extract_rep_metrics(res: SimulationResult) -> Dict[str, Any]:
    """Extract scalar KPIs and hourly occupancy from a single replication."""
    snaps = res.snapshots
    # 11 hourly points: t=0 (07:30), 60 (08:30), ..., 600 (17:30)
    hourly_occ = [float(snaps[min(len(snaps) - 1, h * 60)]["totals"]["students_present"]) for h in range(11)]
    caf_qs = [float(s["queues"]["cafeteria_len"]) for s in snaps]
    prt_qs = [float(s["queues"]["printer_len"]) for s in snaps]

    ent_rej_rate = (res.entrance_rejections / res.arrivals_attempted) if res.arrivals_attempted > 0 else 0.0
    prt_rej_rate = (res.printer_rejections / res.printer_arrivals) if res.printer_arrivals > 0 else 0.0
    lab_rej_rate = (res.lab_rejections / res.lab_attempts) if res.lab_attempts > 0 else 0.0
    prt_lam_eff = (res.printer_arrivals - res.printer_rejections) / res.config.sim_duration_min

    return {
        "arrivals_attempted": float(res.arrivals_attempted),
        "arrivals_accepted": float(res.arrivals_accepted),
        "arrivals_early_morning": float(res.arrivals_early_morning),
        "entrance_rejection_rate": float(ent_rej_rate),
        "mean_occupancy": float(res.mean_occupancy_total),
        "peak_occupancy": float(res.peak_occupancy_total),
        "hourly_occupancy": hourly_occ,
        "amphi_util": float(res.amphi_utilization),
        "classroom_util": float(res.classroom_utilization),
        "lab_util": float(res.lab_utilization),
        "library_util": float(res.library_utilization),
        "cafeteria_util": float(res.cafeteria_utilization),
        "printer_util": float(res.printer_utilization),
        "cafeteria_wait_mean": float(np.mean(res.cafeteria_waits)) if res.cafeteria_waits else 0.0,
        "cafeteria_noon_wait_mean": float(np.mean(res.cafeteria_noon_waits)) if res.cafeteria_noon_waits else 0.0,
        "cafeteria_queue_mean": float(np.mean(caf_qs)),
        "cafeteria_queue_peak": float(np.max(caf_qs)),
        "printer_wait_mean": float(np.mean(res.printer_waits)) if res.printer_waits else 0.0,
        "printer_system_time_mean": float(np.mean(res.printer_system_times)) if res.printer_system_times else 0.0,
        "printer_queue_mean": float(np.mean(prt_qs)),
        "printer_rejection_rate": float(prt_rej_rate),
        "printer_lam_eff": float(prt_lam_eff),
        "lab_rejection_rate": float(lab_rej_rate),
        "max_co2_ppm": float(res.max_co2_ppm),
        "mean_peak_co2_ppm": float(res.mean_peak_co2_ppm),
    }


def run_scenario_replications(
    scenario_key: str,
    n_reps: int = 20,
    base_seed: int = 1000,
    export_first_trace: bool = True,
) -> Dict[str, Any]:
    """Run n_reps independent replications for one scenario and aggregate 95% CIs."""
    rep_rows: List[Dict[str, Any]] = []
    for r in range(n_reps):
        seed = base_seed + r
        cfg = get_scenario_config(
            scenario_key,
            seed=seed,
            record_keyframes=False,
            record_snapshots=True,
        )
        res = FacultySimulation(cfg).run()
        # Flow conservation assertion on every replication
        assert res.arrivals_accepted == res.departures + res.present_end
        rep_rows.append(_extract_rep_metrics(res))

    if export_first_trace:
        trace_cfg = get_scenario_config(
            scenario_key,
            seed=42,
            record_keyframes=True,
            record_snapshots=True,
        )
        trace_res = FacultySimulation(trace_cfg).run()
        export_trace(
            trace_res,
            output_path=f"data/traces/{scenario_key}.json",
            mirror_web_path=f"web/data/traces/{scenario_key}.json",
        )

    scalar_keys = [k for k in rep_rows[0] if k != "hourly_occupancy"]
    metrics_ci = {k: compute_ci([row[k] for row in rep_rows]) for k in scalar_keys}

    hourly_ci = []
    for h in range(11):
        vals = [row["hourly_occupancy"][h] for row in rep_rows]
        tot_m = 7 * 60 + 30 + h * 60
        hh, mm = divmod(tot_m, 60)
        ci = compute_ci(vals)
        ci["clock"] = f"{hh:02d}:{mm:02d}"
        hourly_ci.append(ci)

    req_n = {
        "mean_occupancy_5pct": required_sample_size(
            [row["mean_occupancy"] for row in rep_rows], rel_precision=0.05
        ),
        "cafeteria_noon_wait_025m": required_sample_size(
            [row["cafeteria_noon_wait_mean"] for row in rep_rows], abs_precision=0.25
        ),
        "printer_system_time_5pct": required_sample_size(
            [row["printer_system_time_mean"] for row in rep_rows], rel_precision=0.05
        ),
        "max_co2_5pct": required_sample_size(
            [row["max_co2_ppm"] for row in rep_rows], rel_precision=0.05
        ),
    }

    return {
        "n_reps": n_reps,
        "metrics": metrics_ci,
        "hourly_occupancy": hourly_ci,
        "required_sample_size": req_n,
    }


def run_sensitivity_analysis(n_reps: int = 10) -> Dict[str, Any]:
    """Run sensitivity sweeps for cafeteria wait time and lab saturation."""
    # 1. Cafeteria waiting time vs counters c and arrival scale
    caf_rows: List[Dict[str, Any]] = []
    for c in (3, 4, 5):
        for scale in (0.8, 1.0, 1.2, 1.4):
            lam = 2.0 * scale
            try:
                analyt_wq: float | None = solve_mmc(lam=lam, mu=1.0 / 1.2, c=c).Wq
            except ValueError:
                analyt_wq = None
            sim_wqs = []
            for r in range(n_reps):
                _, waits, _ = _run_noon_cafeteria_simpy(
                    lam=lam, mu=1.0 / 1.2, c=c, duration_min=180.0, seed=8000 + c * 100 + int(scale * 10) + r
                )
                sim_wqs.append(float(np.mean(waits[30:])) if len(waits) > 30 else float(np.mean(waits)))
            ci = compute_ci(sim_wqs)
            caf_rows.append(
                {
                    "c": c,
                    "demand_scale": scale,
                    "lambda": lam,
                    "analytical_Wq": analyt_wq,
                    "sim_Wq_mean": ci["mean"],
                    "sim_Wq_ci_low": ci["ci_low"],
                    "sim_Wq_ci_high": ci["ci_high"],
                }
            )

    # 2. Lab saturation vs computers c in {30, 60, 90} and demand scale
    lab_rows: List[Dict[str, Any]] = []
    for c in (30, 60, 90):
        for scale in (0.8, 1.0, 1.2, 1.5):
            lam = 0.5 * scale
            a = lam * 45.0
            eb = erlang_b(c, a)
            sim_blks = [
                _run_erlang_b_simpy(
                    c=c, lam=lam, mean_sess=45.0, duration_min=1200.0, seed=9000 + c * 10 + r
                )
                for r in range(n_reps)
            ]
            ci = compute_ci(sim_blks)
            lab_rows.append(
                {
                    "c": c,
                    "demand_scale": scale,
                    "lambda": lam,
                    "erlang_b_prob": eb,
                    "sim_block_mean": ci["mean"],
                    "sim_block_ci_low": ci["ci_low"],
                    "sim_block_ci_high": ci["ci_high"],
                }
            )

    return {"cafeteria_sensitivity": caf_rows, "lab_sensitivity": lab_rows}


def build_validation_and_crosscheck(
    baseline_res: Dict[str, Any],
    welch_res: Dict[str, Any],
    n_reps: int = 20,
) -> Dict[str, Any]:
    """Compare simulator outputs against Phase 3 analytical & SPN values."""
    # Phase 3 NHPP
    nhpp_theory = nhpp_expected_arrivals(0.0, 120.0)
    nhpp_sim = baseline_res["metrics"]["arrivals_early_morning"]

    # Phase 3 Printer M/M/1/10 vs SimPy vs Independent SPN/CTMC
    prt_analyt = solve_mm1k(lam=0.4, mu=0.5, K=10)
    prt_spn = printer_spn_crosscheck(lam=0.4, mu=0.5, K=10)
    prt_sim_rej = baseline_res["metrics"]["printer_rejection_rate"]
    prt_sim_w = baseline_res["metrics"]["printer_system_time_mean"]
    prt_sim_u = baseline_res["metrics"]["printer_util"]
    prt_sim_lam = baseline_res["metrics"]["printer_lam_eff"]

    # Phase 3 Cafeteria M/M/3 peak vs standalone SimPy steady-state (post-Welch warmup)
    caf_analyt = solve_mmc(lam=2.0, mu=1.0 / 1.2, c=3)
    caf_sim_wq = welch_res["steady_state_wq_ci"]
    caf_sim_rho = welch_res["steady_state_rho_ci"]

    # Phase 3 Labs Erlang B vs SimPy M/M/c/c
    lab_checks = {}
    for c in (30, 60, 90):
        eb = erlang_b(c, 22.5)
        sim_b = [
            _run_erlang_b_simpy(c=c, lam=0.5, mean_sess=45.0, duration_min=1500.0, seed=7100 + c + r)
            for r in range(n_reps)
        ]
        lab_checks[str(c)] = {
            "erlang_b": eb,
            "sim_blocking_ci": compute_ci(sim_b),
        }

    # Empirical dataset comparison
    emp = analyze_empirical_goodness_of_fit(load_empirical_dataset())

    return {
        "nhpp_0730_0930": {
            "analytical_expected": nhpp_theory,
            "sim_ci": nhpp_sim,
            "within_ci": nhpp_sim["ci_low"] <= nhpp_theory <= nhpp_sim["ci_high"],
        },
        "cafeteria_mmc_peak": {
            "analytical": {"Wq": caf_analyt.Wq, "rho": caf_analyt.rho, "Lq": caf_analyt.Lq},
            "sim_steady_wq_ci": caf_sim_wq,
            "sim_steady_rho_ci": caf_sim_rho,
        },
        "printer_crosscheck": {
            "analytical_mm1k": {
                "pi_K": prt_analyt.pi_K,
                "lam_eff": prt_analyt.lam_eff,
                "W_min": prt_analyt.W,
                "utilization": 1.0 - prt_analyt.pi[0],
            },
            "spn_ctmc_independent": prt_spn,
            "simpy_full_campus_ci": {
                "rejection_rate": prt_sim_rej,
                "lam_eff": prt_sim_lam,
                "W_min": prt_sim_w,
                "utilization": prt_sim_u,
            },
        },
        "labs_erlang_b": lab_checks,
        "empirical_reference": {
            "entrance_5min_mean": emp["entrance"]["sample_mean_per_5min"],
            "cafeteria_svc_mean": emp["cafeteria_service"]["sample_mean_min"],
            "library_occupied_mean": emp["library"]["mean_occupied_seats"],
        },
    }


def save_experiment_figures(
    welch: Dict[str, Any],
    scenarios: Dict[str, Any],
    sensitivity: Dict[str, Any],
    out_dir: str | pathlib.Path = "analysis/figures",
) -> List[pathlib.Path]:
    """Save Phase 4 figures (Welch, Scenario CI comparisons, Sensitivity)."""
    fig_dir = pathlib.Path(out_dir)
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved: List[pathlib.Path] = []

    # 1. Welch's method noon cafeteria plot
    fig, ax = plt.subplots(figsize=(10, 4.5))
    ts = np.arange(len(welch["y_bar"]))
    ax.plot(ts, welch["y_bar"], alpha=0.45, color="#718096", label="Ensemble Mean Y_bar(t)")
    ax.plot(ts, welch["y_welch"], color="#e53e3e", lw=2.2, label=f"Welch Moving Avg (w={welch['window_w']})")
    ax.axvline(
        welch["warmup_period_min"],
        color="#2b6cb0",
        linestyle="--",
        lw=1.8,
        label=f"Warm-up l = {welch['warmup_period_min']} min",
    )
    ax.axhline(
        welch["tail_mean_queue_len"],
        color="black",
        linestyle=":",
        label=f"Tail steady mean = {welch['tail_mean_queue_len']:.2f}",
    )
    ax.set_title("Welch's Method: Noon Cafeteria Peak Queue Length (20 Replications)")
    ax.set_xlabel("Minutes into Noon Peak (from 11:30)")
    ax.set_ylabel("Mean Queue Length Lq(t)")
    ax.legend()
    ax.grid(alpha=0.3)
    plt.tight_layout()
    p1 = fig_dir / "welch_noon_cafeteria.png"
    plt.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(p1)

    # 2. Scenario CI comparisons
    keys = list(scenarios.keys())
    short_labels = [
        "Baseline",
        "+20% Stud",
        "1 Lab Off",
        "+1 Caf Noon",
        "Shift +30m",
        "Smart Vent",
    ]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.8))
    fig.suptitle("What-If Scenarios Comparison (20 Replications, 95% CIs)", fontweight="bold")

    def _bar_ci(ax_obj: Any, metric_key: str, title: str, ylabel: str, color: str) -> None:
        means = [scenarios[k]["metrics"][metric_key]["mean"] for k in keys]
        hws = [scenarios[k]["metrics"][metric_key]["half_width"] for k in keys]
        x = np.arange(len(keys))
        ax_obj.bar(x, means, yerr=hws, capsize=4, color=color, alpha=0.85)
        ax_obj.set_xticks(x)
        ax_obj.set_xticklabels(short_labels, rotation=25, ha="right", fontsize=8.5)
        ax_obj.set_title(title)
        ax_obj.set_ylabel(ylabel)
        ax_obj.grid(axis="y", alpha=0.3)

    _bar_ci(axes[0], "cafeteria_noon_wait_mean", "Noon Cafeteria Wait (min)", "Minutes", "#dd6b20")
    _bar_ci(axes[1], "lab_rejection_rate", "Free-Access Lab Rejection Rate", "Rejection Prob.", "#805ad5")
    _bar_ci(axes[2], "max_co2_ppm", "Peak Classroom CO2 (ppm)", "ppm", "#319795")
    axes[2].axhline(1000.0, color="red", linestyle="--", lw=1.2, label="1000 ppm limit")
    axes[2].legend(fontsize=8)

    plt.tight_layout()
    p2 = fig_dir / "scenario_comparisons.png"
    plt.savefig(p2, dpi=150)
    plt.close(fig)
    saved.append(p2)

    # 3. Sensitivity Analysis
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    fig.suptitle("Sensitivity Analysis: Cafeteria Wait & Lab Saturation", fontweight="bold")

    caf_rows = sensitivity["cafeteria_sensitivity"]
    for c, col in zip((3, 4, 5), ("#e53e3e", "#3182ce", "#38a169")):
        sub = [r for r in caf_rows if r["c"] == c]
        xs = [r["demand_scale"] for r in sub]
        ys = [r["sim_Wq_mean"] for r in sub]
        axes[0].plot(xs, ys, "o-", color=col, label=f"Sim c={c}")
        stable_sub = [r for r in sub if r["analytical_Wq"] is not None]
        if stable_sub:
            axes[0].plot(
                [r["demand_scale"] for r in stable_sub],
                [r["analytical_Wq"] for r in stable_sub],
                "--",
                color=col,
                alpha=0.55,
            )
    axes[0].axhline(2.0, color="black", linestyle=":", label="2 min target")
    axes[0].set_title("Cafeteria Wq vs Demand Scale (dashed = M/M/c)")
    axes[0].set_xlabel("Demand Scale Factor (x 2.0/min)")
    axes[0].set_ylabel("Mean Queue Wait Wq (min)")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    lab_rows = sensitivity["lab_sensitivity"]
    for c, col in zip((30, 60, 90), ("#e53e3e", "#d69e2e", "#38a169")):
        sub = [r for r in lab_rows if r["c"] == c]
        xs = [r["demand_scale"] for r in sub]
        ys = [r["sim_block_mean"] * 100.0 for r in sub]
        ye = [r["erlang_b_prob"] * 100.0 for r in sub]
        axes[1].plot(xs, ys, "s-", color=col, label=f"Sim c={c}")
        axes[1].plot(xs, ye, "--", color=col, alpha=0.55)
    axes[1].set_title("Lab Blocking Probability (%) vs Demand Scale")
    axes[1].set_xlabel("Demand Scale Factor (x 0.5/min)")
    axes[1].set_ylabel("Blocking Probability (%)")
    axes[1].legend(fontsize=8)
    axes[1].grid(alpha=0.3)

    plt.tight_layout()
    p3 = fig_dir / "sensitivity_analysis.png"
    plt.savefig(p3, dpi=150)
    plt.close(fig)
    saved.append(p3)

    return saved


def run_all_experiments(
    n_reps: int = 20,
    export_traces: bool = True,
) -> Dict[str, Any]:
    """Execute full Phase 4 experimental suite and write data/results.json."""
    scenario_keys = list_scenario_keys()
    scenario_meta = get_scenario_meta_map()

    scenarios_out: Dict[str, Any] = {}
    for idx, key in enumerate(scenario_keys):
        print(f"Running {n_reps} replications for scenario [{idx+1}/{len(scenario_keys)}]: {key}...")
        scenarios_out[key] = run_scenario_replications(
            key,
            n_reps=n_reps,
            base_seed=1000 + idx * 100,
            export_first_trace=export_traces,
        )

    print("Running Welch's method on noon cafeteria peak...")
    welch = welch_noon_cafeteria_analysis(n_reps=n_reps)

    print("Running Phase 3 validation & independent SPN cross-check...")
    validation = build_validation_and_crosscheck(scenarios_out["baseline"], welch, n_reps=n_reps)

    print("Running sensitivity analysis sweeps...")
    sensitivity = run_sensitivity_analysis(n_reps=max(5, n_reps // 2))

    figs = save_experiment_figures(welch, scenarios_out, sensitivity)

    payload: Dict[str, Any] = {
        "schema_version": "1.0",
        "n_replications": n_reps,
        "scenario_meta": scenario_meta,
        "scenarios": scenarios_out,
        "welch_noon_cafeteria": welch,
        "validation": validation,
        "sensitivity": sensitivity,
    }

    serialized = json.dumps(payload, indent=2)
    for out_path in ("data/results.json", "web/data/results.json"):
        p = pathlib.Path(out_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(serialized, encoding="utf-8")

    # Clean summary tables
    print("\n" + "=" * 78)
    print(f"PHASE 4 SUMMARY ({n_reps} REPLICATIONS PER SCENARIO, 95% CIs)")
    print("=" * 78)
    print(f"{'Scenario':<25} | {'MeanOcc':>9} | {'NoonWait':>9} | {'LabRej%':>8} | {'MaxCO2':>8}")
    for key in scenario_keys:
        m = scenarios_out[key]["metrics"]
        print(
            f"{key:<25} | "
            f"{m['mean_occupancy']['mean']:9.1f} | "
            f"{m['cafeteria_noon_wait_mean']['mean']:9.3f} | "
            f"{m['lab_rejection_rate']['mean']*100:8.2f} | "
            f"{m['max_co2_ppm']['mean']:8.1f}"
        )

    print("\nValidation & Cross-Check:")
    nhpp = validation["nhpp_0730_0930"]
    print(
        f"  NHPP (07:30-09:30): Sim={nhpp['sim_ci']['mean']:.2f} "
        f"[{nhpp['sim_ci']['ci_low']:.2f}, {nhpp['sim_ci']['ci_high']:.2f}] "
        f"vs Analytical={nhpp['analytical_expected']:.1f} (in CI: {nhpp['within_ci']})"
    )
    pc = validation["printer_crosscheck"]
    print(
        f"  Printer Cross-Check (pi_K / W_min / Util):\n"
        f"    Analytical M/M/1/10 : pi_K={pc['analytical_mm1k']['pi_K']:.5f}, "
        f"W={pc['analytical_mm1k']['W_min']:.4f}m, U={pc['analytical_mm1k']['utilization']:.4f}\n"
        f"    Independent SPN/CTMC: pi_K={pc['spn_ctmc_independent']['pi_K']:.5f}, "
        f"W={pc['spn_ctmc_independent']['W_min']:.4f}m, U={pc['spn_ctmc_independent']['utilization']:.4f}\n"
        f"    SimPy (20-rep mean) : pi_K={pc['simpy_full_campus_ci']['rejection_rate']['mean']:.5f}, "
        f"W={pc['simpy_full_campus_ci']['W_min']['mean']:.4f}m, U={pc['simpy_full_campus_ci']['utilization']['mean']:.4f}"
    )
    print(
        f"  Welch Noon Warm-Up: l={welch['warmup_period_min']} min, "
        f"Steady Wq={welch['steady_state_wq_ci']['mean']:.3f}m "
        f"(Analytical M/M/3 Wq={validation['cafeteria_mmc_peak']['analytical']['Wq']:.3f}m)"
    )
    print(f"Saved figures: {[str(f) for f in figs]}")

    return payload


if __name__ == "__main__":
    run_all_experiments()
