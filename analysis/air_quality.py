"""Continuous Classroom Air Quality (CO2) ODE Sub-Model.

Implements SPEC.md Sections 2 and 3:
    dC/dt = (n * G * 10^6) / V - (Q / V) * (C - C_out)
with:
    V = 200 m^3, G = 0.018 m^3/h per student, C_out = 420 ppm,
    C(0) = 420 ppm, n = 40 students over t in [0, 1.5 h],
    comfort threshold <= 1000 ppm, Q in [100, 1500] m^3/h.

Provides:
    - Exact analytical solution
    - Forward Euler and 4th-Order Runge-Kutta (RK4) integrators
    - Error comparison across multiple ventilation rates Q
    - Exact solver for Q_min ensuring C(t) <= 1000 ppm for all t in [0, 1.5 h]
    - Trajectory figure saved to analysis/figures/co2_air_quality.png
"""

from __future__ import annotations

import math
import pathlib
from typing import Any, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import optimize

DEFAULT_V: float = 200.0
DEFAULT_G: float = 0.018
DEFAULT_C_OUT: float = 420.0
DEFAULT_N_STUDENTS: int = 40
DEFAULT_DURATION_H: float = 1.5
DEFAULT_COMFORT_PPM: float = 1000.0


def co2_rhs(
    c: float,
    q: float,
    n: int = DEFAULT_N_STUDENTS,
    v: float = DEFAULT_V,
    g: float = DEFAULT_G,
    c_out: float = DEFAULT_C_OUT,
) -> float:
    """Right-hand side dC/dt of the classroom CO2 mass-balance ODE."""
    return (n * g * 1e6) / v - (q / v) * (c - c_out)


def co2_exact(
    t: float | np.ndarray,
    q: float,
    c0: float = DEFAULT_C_OUT,
    n: int = DEFAULT_N_STUDENTS,
    v: float = DEFAULT_V,
    g: float = DEFAULT_G,
    c_out: float = DEFAULT_C_OUT,
) -> float | np.ndarray:
    """Exact closed-form solution C(t) for constant n and Q."""
    c_steady = c_out + (n * g * 1e6) / q
    return c_steady + (c0 - c_steady) * np.exp(-(q / v) * np.asarray(t))


def integrate_euler(
    q: float,
    dt: float = 0.05,
    t_end: float = DEFAULT_DURATION_H,
    c0: float = DEFAULT_C_OUT,
    n: int = DEFAULT_N_STUDENTS,
    v: float = DEFAULT_V,
    g: float = DEFAULT_G,
    c_out: float = DEFAULT_C_OUT,
) -> Tuple[np.ndarray, np.ndarray]:
    """Integrate the CO2 ODE using Forward Euler with fixed step dt (hours)."""
    steps = int(round(t_end / dt))
    ts = np.linspace(0.0, steps * dt, steps + 1)
    cs = np.empty(steps + 1, dtype=float)
    cs[0] = c0
    for i in range(steps):
        cs[i + 1] = cs[i] + dt * co2_rhs(cs[i], q, n=n, v=v, g=g, c_out=c_out)
    return ts, cs


def integrate_rk4(
    q: float,
    dt: float = 0.05,
    t_end: float = DEFAULT_DURATION_H,
    c0: float = DEFAULT_C_OUT,
    n: int = DEFAULT_N_STUDENTS,
    v: float = DEFAULT_V,
    g: float = DEFAULT_G,
    c_out: float = DEFAULT_C_OUT,
) -> Tuple[np.ndarray, np.ndarray]:
    """Integrate the CO2 ODE using 4th-Order Runge-Kutta (RK4)."""
    steps = int(round(t_end / dt))
    ts = np.linspace(0.0, steps * dt, steps + 1)
    cs = np.empty(steps + 1, dtype=float)
    cs[0] = c0
    for i in range(steps):
        ci = cs[i]
        k1 = co2_rhs(ci, q, n=n, v=v, g=g, c_out=c_out)
        k2 = co2_rhs(ci + 0.5 * dt * k1, q, n=n, v=v, g=g, c_out=c_out)
        k3 = co2_rhs(ci + 0.5 * dt * k2, q, n=n, v=v, g=g, c_out=c_out)
        k4 = co2_rhs(ci + dt * k3, q, n=n, v=v, g=g, c_out=c_out)
        cs[i + 1] = ci + (dt / 6.0) * (k1 + 2.0 * k2 + 2.0 * k3 + k4)
    return ts, cs


def find_min_ventilation_q(
    threshold_ppm: float = DEFAULT_COMFORT_PPM,
    t_end: float = DEFAULT_DURATION_H,
    c0: float = DEFAULT_C_OUT,
    n: int = DEFAULT_N_STUDENTS,
    v: float = DEFAULT_V,
    g: float = DEFAULT_G,
    c_out: float = DEFAULT_C_OUT,
) -> float:
    """Solve for minimum Q (m^3/h) such that C(t) <= threshold_ppm on [0, t_end].

    Since C(t) increases monotonically toward C_steady > c0, the maximum over
    [0, t_end] occurs at t = t_end.
    """
    def residual(q: float) -> float:
        return float(co2_exact(t_end, q, c0=c0, n=n, v=v, g=g, c_out=c_out)) - threshold_ppm

    return float(optimize.brentq(residual, 50.0, 5000.0, xtol=1e-9))


def compare_methods_across_q(
    q_values: Sequence[float] = (100.0, 400.0, 800.0, 1200.0, 1500.0),
    dt: float = 0.05,
) -> List[Dict[str, float]]:
    """Compare Euler, RK4, and exact CO2 solutions across ventilation rates."""
    rows: List[Dict[str, float]] = []
    for q in q_values:
        ts, c_euler = integrate_euler(q, dt=dt)
        _, c_rk4 = integrate_rk4(q, dt=dt)
        c_ex = np.asarray(co2_exact(ts, q), dtype=float)
        rows.append(
            {
                "Q_m3_per_h": float(q),
                "C_end_exact_ppm": float(c_ex[-1]),
                "C_end_euler_ppm": float(c_euler[-1]),
                "C_end_rk4_ppm": float(c_rk4[-1]),
                "max_err_euler_ppm": float(np.max(np.abs(c_euler - c_ex))),
                "max_err_rk4_ppm": float(np.max(np.abs(c_rk4 - c_ex))),
                "C_steady_ppm": float(DEFAULT_C_OUT + (DEFAULT_N_STUDENTS * DEFAULT_G * 1e6) / q),
            }
        )
    return rows


def save_air_quality_figure(
    q_min: float,
    out_path: str | pathlib.Path = "analysis/figures/co2_air_quality.png",
) -> pathlib.Path:
    """Save Euler vs RK4 vs Exact CO2 trajectories and Q_min sensitivity plot."""
    path = pathlib.Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle("Classroom CO2 ODE Sub-Model (n=40, V=200 m^3, 1h30 Session)", fontweight="bold")

    q_plot = [100.0, 400.0, 800.0, q_min, 1500.0]
    labels = [
        "Q=100 (closed)",
        "Q=400 (baseline)",
        "Q=800",
        f"Q_min={q_min:.1f} (<=1000 ppm)",
        "Q=1500 (open)",
    ]
    colors = ["#c53030", "#dd6b20", "#d69e2e", "#2b6cb0", "#38a169"]

    dt = 0.05
    for q, lbl, col in zip(q_plot, labels, colors):
        ts_fine = np.linspace(0.0, 1.5, 151)
        c_ex = co2_exact(ts_fine, q)
        axes[0].plot(ts_fine * 60.0, c_ex, color=col, lw=2, label=lbl)
        if q == 400.0:
            ts_num, c_eu = integrate_euler(q, dt=0.15)
            _, c_rk = integrate_rk4(q, dt=0.15)
            axes[0].plot(ts_num * 60.0, c_eu, "o", markersize=4, color="#744210", label="Euler (dt=9m, Q=400)")
            axes[0].plot(ts_num * 60.0, c_rk, "x", markersize=5, color="#1a365d", label="RK4 (dt=9m, Q=400)")

    axes[0].axhline(1000.0, color="black", linestyle="--", lw=1.2, label="1000 ppm limit")
    axes[0].set_title("CO2 Concentration C(t) over 90 Minutes")
    axes[0].set_xlabel("Time (min)")
    axes[0].set_ylabel("CO2 (ppm)")
    axes[0].legend(fontsize=7.5)
    axes[0].grid(alpha=0.3)

    qs = np.linspace(100.0, 1500.0, 100)
    c_ends = [float(co2_exact(1.5, float(q))) for q in qs]
    axes[1].plot(qs, c_ends, color="#2b6cb0", lw=2.2)
    axes[1].axhline(1000.0, color="red", linestyle="--", label="1000 ppm comfort limit")
    axes[1].axvline(q_min, color="#38a169", linestyle="--", label=f"Q_min = {q_min:.2f} m^3/h")
    axes[1].set_title("End-of-Session CO2 C(1.5h) vs Ventilation Q")
    axes[1].set_xlabel("Ventilation Q (m^3/h)")
    axes[1].set_ylabel("C(1.5h) [ppm]")
    axes[1].legend()
    axes[1].grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close(fig)
    return path


def run_air_quality_analysis() -> Dict[str, Any]:
    """Execute ODE comparison, find Q_min, print table, and save figure."""
    rows = compare_methods_across_q(dt=0.05)
    q_min = find_min_ventilation_q()
    fig_path = save_air_quality_figure(q_min)

    print("=" * 72)
    print("PHASE 3: CLASSROOM CO2 AIR QUALITY ODE ANALYSIS (dt = 0.05 h)")
    print("=" * 72)
    print("  Q (m3/h) | C_exact(1.5h) | C_Euler(1.5h) | C_RK4(1.5h) | Err_Euler | Err_RK4")
    for r in rows:
        print(
            f"  {r['Q_m3_per_h']:8.1f} | {r['C_end_exact_ppm']:13.4f} | "
            f"{r['C_end_euler_ppm']:13.4f} | {r['C_end_rk4_ppm']:11.4f} | "
            f"{r['max_err_euler_ppm']:9.4f} | {r['max_err_rk4_ppm']:7.2e}"
        )
    print(f"\nCritical Ventilation Q_min (C(1.5h) <= 1000 ppm): {q_min:.4f} m^3/h")
    print(f"Saved figure: {fig_path}")

    return {"comparison": rows, "Q_min": q_min}


if __name__ == "__main__":
    run_air_quality_analysis()
