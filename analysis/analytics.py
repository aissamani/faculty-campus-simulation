"""Phase 3 Analytical Models: Empirical GOF, NHPP, DTMC, Queueing & Operational Laws.

Implements SPEC.md Sections 3 and 4:
    - Generates/loads empirical dataset (data/empirical_dataset.csv)
    - Goodness-of-fit (sample mean/var, MLE, chi-square, KS at alpha=0.05)
    - NHPP expected morning arrivals E[N(7:30, 9:30)]
    - 30-min DTMC over {C, L, B, F, O}: pi(1..8), irreducibility/aperiodicity,
      stationary pi, and expected library headcount 900 * pi_B
    - Cafeteria M/M/c (c=3, min c for Wq < 2 min)
    - Printer M/M/1/K (K=10, min K for pi_K < 0.01)
    - Free-Access Labs M/M/c/c Erlang B for c in {30, 60, 90}
    - Operational laws (U = X * S, L = lambda * W)
    - Saves publication-quality figures under analysis/figures/
"""

from __future__ import annotations

import csv
import math
import pathlib
from dataclasses import dataclass
from typing import Any, Dict, List, Sequence, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy import stats

from sim.model import DEFAULT_ARRIVAL_INTERVALS, DEFAULT_MARKOV_MATRIX, MARKOV_STATES
from sim.rng import LCG


# ---------------------------------------------------------------------------
# 1. Empirical Dataset & Goodness-of-Fit
# ---------------------------------------------------------------------------

def generate_empirical_dataset(
    output_csv: str | pathlib.Path = "data/empirical_dataset.csv",
    seed: int = 2026,
) -> pathlib.Path:
    """Create a reproducible empirical measurement CSV matching SPEC.md Section 4.

    Contains:
        - 6 five-minute entrance count bins over 30 min (07:30-08:00, lambda=15/min)
        - 20 cafeteria service time observations (Exp(mean=1.2 min))
        - 9 library free-seat snapshots every 15 min over 2h (80 total seats)
    """
    rng = LCG(seed=seed)
    out = pathlib.Path(output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)

    # Simulate 30 minutes of entrance arrivals at lambda=15/min into 6 five-min bins
    bin_counts = [0] * 6
    t = 0.0
    while True:
        t += rng.exponential(15.0)
        if t >= 30.0:
            break
        bin_idx = min(5, int(t // 5.0))
        bin_counts[bin_idx] += 1

    # 20 cafeteria service times from Exp(mean=1.2 min => rate=1/1.2)
    caf_services = [round(rng.exponential(1.0 / 1.2), 4) for _ in range(20)]

    # Library free seats every 15 min (t=0..120 min, 9 readings out of 80 seats)
    # Realistic morning buildup around stationary ~80 - 0.14*N_present
    target_occupied = [2, 18, 34, 48, 62, 70, 74, 68, 60]
    lib_free_seats = [
        max(0, min(80, 80 - occ + rng.randint(-4, 4)))
        for occ in target_occupied
    ]

    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["subsystem", "index", "time_label", "metric", "value"])
        for i, cnt in enumerate(bin_counts):
            m0 = 30 + i * 5
            m1 = m0 + 5
            label = f"07:{m0:02d}-07:{m1:02d}"
            writer.writerow(["entrance_5min", i + 1, label, "arrivals_count", cnt])
        for i, svc in enumerate(caf_services):
            writer.writerow(["cafeteria_service", i + 1, f"obs_{i+1:02d}", "service_time_min", svc])
        for i, free in enumerate(lib_free_seats):
            tot_m = 7 * 60 + 30 + i * 15
            hh, mm = divmod(tot_m, 60)
            writer.writerow(["library_seats", i + 1, f"{hh:02d}:{mm:02d}", "free_seats", free])

    return out


def load_empirical_dataset(
    csv_path: str | pathlib.Path = "data/empirical_dataset.csv",
) -> Dict[str, List[float]]:
    """Load empirical measurements grouped by subsystem."""
    path = pathlib.Path(csv_path)
    if not path.exists():
        generate_empirical_dataset(path)

    data: Dict[str, List[float]] = {
        "entrance_5min": [],
        "cafeteria_service": [],
        "library_seats": [],
    }
    with path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            data[row["subsystem"]].append(float(row["value"]))
    return data


def analyze_empirical_goodness_of_fit(
    data: Dict[str, List[float]],
    alpha: float = 0.05,
) -> Dict[str, Any]:
    """Compute sample stats, MLE parameters, chi-square and KS tests on empirical data."""
    entrance = np.array(data["entrance_5min"], dtype=float)
    caf_svc = np.array(data["cafeteria_service"], dtype=float)
    lib_free = np.array(data["library_seats"], dtype=float)

    # Entrance bins: Poisson(lambda_5min = 75)
    ent_mean = float(np.mean(entrance))
    ent_var = float(np.var(entrance, ddof=1))
    ent_rate_per_min = ent_mean / 5.0
    # Chi-square against uniform across 6 constant-rate 5-min bins (expected = mean)
    chi2_ent, p_chi2_ent = stats.chisquare(entrance, f_exp=np.full_like(entrance, ent_mean))

    # Cafeteria 20 service times: Exp(rate = mu)
    caf_mean = float(np.mean(caf_svc))
    caf_var = float(np.var(caf_svc, ddof=1))
    caf_mu_hat = 1.0 / caf_mean
    ks_caf = stats.kstest(caf_svc, "expon", args=(0.0, caf_mean))

    # Chi-square on 4 equiprobable quantile bins of fitted Exp(mean=caf_mean)
    n_bins = 4
    edges = [stats.expon.ppf(q, scale=caf_mean) for q in np.linspace(0.0, 1.0, n_bins + 1)]
    edges[0] = 0.0
    edges[-1] = np.inf
    obs_caf, _ = np.histogram(caf_svc, bins=edges)
    exp_caf = np.full(n_bins, len(caf_svc) / n_bins)
    # ddof=1 because 1 parameter (scale/rate) estimated from data
    chi2_caf, p_chi2_caf = stats.chisquare(obs_caf, f_exp=exp_caf, ddof=1)

    lib_occupied = 80.0 - lib_free

    return {
        "entrance": {
            "n_bins": len(entrance),
            "counts": entrance.tolist(),
            "sample_mean_per_5min": ent_mean,
            "sample_var_per_5min": ent_var,
            "mle_lambda_per_min": ent_rate_per_min,
            "chi2_stat": float(chi2_ent),
            "chi2_pvalue": float(p_chi2_ent),
            "chi2_passed": bool(p_chi2_ent > alpha),
        },
        "cafeteria_service": {
            "n": len(caf_svc),
            "sample_mean_min": caf_mean,
            "sample_var_min2": caf_var,
            "mle_mu_per_min": caf_mu_hat,
            "ks_stat": float(ks_caf.statistic),
            "ks_pvalue": float(ks_caf.pvalue),
            "ks_passed": bool(ks_caf.pvalue > alpha),
            "chi2_stat": float(chi2_caf),
            "chi2_pvalue": float(p_chi2_caf),
            "chi2_passed": bool(p_chi2_caf > alpha),
        },
        "library": {
            "n_readings": len(lib_free),
            "mean_free_seats": float(np.mean(lib_free)),
            "mean_occupied_seats": float(np.mean(lib_occupied)),
            "mean_utilization": float(np.mean(lib_occupied) / 80.0),
        },
    }


# ---------------------------------------------------------------------------
# 2. NHPP Integral
# ---------------------------------------------------------------------------

def nhpp_expected_arrivals(t_start: float = 0.0, t_end: float = 120.0) -> float:
    """Integrate piecewise-constant lambda(t) over [t_start, t_end] in minutes from 07:30.

    Default [0, 120] corresponds to 07:30-09:30:
        30 * 15 + 90 * 3 = 450 + 270 = 720 students.
    """
    total = 0.0
    for a, b, rate in DEFAULT_ARRIVAL_INTERVALS:
        overlap = max(0.0, min(b, t_end) - max(a, t_start))
        total += overlap * rate
    return total


# ---------------------------------------------------------------------------
# 3. Discrete-Time Markov Chain (30-min Transitions)
# ---------------------------------------------------------------------------

def markov_matrix() -> np.ndarray:
    """Return the 5x5 SPEC transition matrix P over {C, L, B, F, O}."""
    return np.array([DEFAULT_MARKOV_MATRIX[s] for s in MARKOV_STATES], dtype=float)


def analyze_markov_chain(n_students: int = 900) -> Dict[str, Any]:
    """Perform transient (t=1..8), structural, and stationary Markov analysis."""
    P = markov_matrix()
    pi0 = np.array([0.0, 0.0, 0.0, 0.0, 1.0], dtype=float)

    transient: Dict[int, List[float]] = {}
    cur = pi0.copy()
    for t in range(1, 9):
        cur = cur @ P
        transient[t] = [float(x) for x in cur]

    # Irreducibility & Aperiodicity check:
    # Since P_{ij} > 0 for all i, j in a single step, every state communicates in 1 step
    # (irreducible) and P_{ii} > 0 implies period gcd = 1 (aperiodic).
    is_strictly_positive = bool(np.all(P > 0.0))
    is_irreducible = is_strictly_positive
    is_aperiodic = is_strictly_positive and bool(np.all(np.diag(P) > 0.0))

    # Solve pi * P = pi, sum(pi) = 1  =>  (P^T - I) * pi = 0 with last row = 1
    n = P.shape[0]
    A = P.T - np.eye(n)
    A[-1, :] = 1.0
    b = np.zeros(n)
    b[-1] = 1.0
    pi_stat = np.linalg.solve(A, b)

    pi_dict = {s: float(pi_stat[i]) for i, s in enumerate(MARKOV_STATES)}
    expected_lib = float(n_students * pi_dict["B"])

    return {
        "states": list(MARKOV_STATES),
        "P": P.tolist(),
        "pi0": pi0.tolist(),
        "transient": transient,
        "irreducible": is_irreducible,
        "aperiodic": is_aperiodic,
        "stationary": pi_dict,
        "expected_library_900": expected_lib,
    }


# ---------------------------------------------------------------------------
# 4. Queueing Theory & Operational Laws
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class MMcMetrics:
    lam: float
    mu: float
    c: int
    rho: float
    pi0: float
    p_wait: float
    Lq: float
    L: float
    Wq: float
    W: float


def solve_mmc(lam: float, mu: float, c: int) -> MMcMetrics:
    """Exact analytical solution for an M/M/c queue (Erlang C)."""
    a = lam / mu
    rho = a / c
    if rho >= 1.0:
        raise ValueError(f"Unstable M/M/c queue: rho={rho:.4f} >= 1.")

    sum_terms = sum((a ** k) / math.factorial(k) for k in range(c))
    tail_term = ((a ** c) / math.factorial(c)) * (1.0 / (1.0 - rho))
    pi0 = 1.0 / (sum_terms + tail_term)
    p_wait = tail_term * pi0
    Lq = p_wait * rho / (1.0 - rho)
    Wq = Lq / lam
    W = Wq + 1.0 / mu
    L = lam * W
    return MMcMetrics(
        lam=lam,
        mu=mu,
        c=c,
        rho=rho,
        pi0=pi0,
        p_wait=p_wait,
        Lq=Lq,
        L=L,
        Wq=Wq,
        W=W,
    )


def min_servers_cafeteria(
    lam: float = 2.0,
    mu: float = 1.0 / 1.2,
    max_wq: float = 2.0,
) -> int:
    """Find minimum counter count c such that M/M/c is stable and Wq < max_wq."""
    c = max(1, math.floor(lam / mu) + 1)
    while True:
        m = solve_mmc(lam, mu, c)
        if m.Wq < max_wq:
            return c
        c += 1


@dataclass(frozen=True)
class MM1KMetrics:
    lam: float
    mu: float
    K: int
    rho: float
    pi: List[float]
    pi_K: float
    lam_eff: float
    L: float
    Lq: float
    W: float
    Wq: float


def solve_mm1k(lam: float, mu: float, K: int) -> MM1KMetrics:
    """Exact analytical solution for a finite-capacity M/M/1/K queue."""
    rho = lam / mu
    if math.isclose(rho, 1.0, rel_tol=1e-12):
        pi = [1.0 / (K + 1)] * (K + 1)
    else:
        pi0 = (1.0 - rho) / (1.0 - rho ** (K + 1))
        pi = [pi0 * (rho ** k) for k in range(K + 1)]

    pi_K = pi[K]
    lam_eff = lam * (1.0 - pi_K)
    L = sum(k * pi[k] for k in range(K + 1))
    Lq = sum(max(0, k - 1) * pi[k] for k in range(K + 1))
    W = L / lam_eff
    Wq = Lq / lam_eff
    return MM1KMetrics(
        lam=lam,
        mu=mu,
        K=K,
        rho=rho,
        pi=pi,
        pi_K=pi_K,
        lam_eff=lam_eff,
        L=L,
        Lq=Lq,
        W=W,
        Wq=Wq,
    )


def min_k_printer(
    lam: float = 0.4,
    mu: float = 0.5,
    max_reject: float = 0.01,
) -> int:
    """Find minimum system capacity K such that blocking probability pi_K < max_reject."""
    k = 1
    while True:
        m = solve_mm1k(lam, mu, k)
        if m.pi_K < max_reject:
            return k
        k += 1


def erlang_b(c: int, offered_load: float) -> float:
    """Compute Erlang B blocking probability B(c, a) via stable recursion."""
    b = 1.0
    for k in range(1, c + 1):
        b = (offered_load * b) / (k + offered_load * b)
    return b


def analyze_queueing_and_laws(empirical_gof: Dict[str, Any]) -> Dict[str, Any]:
    """Compute all analytical queueing models and apply Operational Laws."""
    # Cafeteria M/M/c
    caf_peak = solve_mmc(lam=2.0, mu=1.0 / 1.2, c=3)
    caf_offpeak = solve_mmc(lam=0.3, mu=1.0 / 1.2, c=3)
    caf_min_c = min_servers_cafeteria(lam=2.0, mu=1.0 / 1.2, max_wq=2.0)

    # Printer M/M/1/K
    prt_default = solve_mm1k(lam=0.4, mu=0.5, K=10)
    prt_min_k = min_k_printer(lam=0.4, mu=0.5, max_reject=0.01)

    # Labs Erlang B (lambda=0.5/min, mean session=45 min => offered load a = 22.5)
    lam_lab = 0.5
    mean_lab_session = 45.0
    a_lab = lam_lab * mean_lab_session
    erlang_b_vals = {c: erlang_b(c, a_lab) for c in (30, 60, 90)}

    # Operational Laws on empirical data
    emp_caf_s = empirical_gof["cafeteria_service"]["sample_mean_min"]
    # Evaluate peak cafeteria at X = 2.0/min across c=3 servers -> per-server util U_srv = (X * S)/c
    emp_caf_u_per_counter = (2.0 * emp_caf_s) / 3.0
    emp_caf_L_at_analytical_W = 2.0 * (caf_peak.Wq + emp_caf_s)

    # Printer operational law check: U = X_eff * S, L = X_eff * W
    prt_u_law = prt_default.lam_eff * (1.0 / prt_default.mu)
    prt_l_law = prt_default.lam_eff * prt_default.W

    # Empirical library: Little's Law implied mean stay if arrival rate ~0.9/min during morning
    emp_lib_L = empirical_gof["library"]["mean_occupied_seats"]

    return {
        "cafeteria_peak": caf_peak.__dict__,
        "cafeteria_offpeak": caf_offpeak.__dict__,
        "cafeteria_min_c_wq_lt_2": caf_min_c,
        "printer_k10": prt_default.__dict__,
        "printer_min_k_reject_lt_1pct": prt_min_k,
        "labs_offered_load": a_lab,
        "labs_erlang_b": erlang_b_vals,
        "operational_laws": {
            "cafeteria_empirical_S_min": emp_caf_s,
            "cafeteria_empirical_U_per_counter_at_peak": emp_caf_u_per_counter,
            "cafeteria_analytical_rho": caf_peak.rho,
            "cafeteria_little_L_peak": emp_caf_L_at_analytical_W,
            "cafeteria_analytical_L_peak": caf_peak.L,
            "printer_U_law": prt_u_law,
            "printer_1_minus_pi0": 1.0 - prt_default.pi[0],
            "printer_little_L": prt_l_law,
            "printer_analytical_L": prt_default.L,
            "library_empirical_mean_L": emp_lib_L,
        },
    }


# ---------------------------------------------------------------------------
# 5. Figures & Full Report Driver
# ---------------------------------------------------------------------------

def save_analytics_figures(
    empirical_data: Dict[str, List[float]],
    gof: Dict[str, Any],
    markov: Dict[str, Any],
    queues: Dict[str, Any],
    out_dir: str | pathlib.Path = "analysis/figures",
) -> List[pathlib.Path]:
    """Generate and save all analytical figures for Phase 3."""
    fig_dir = pathlib.Path(out_dir)
    fig_dir.mkdir(parents=True, exist_ok=True)
    saved: List[pathlib.Path] = []

    # Figure 1: Empirical GOF & NHPP lambda(t)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    fig.suptitle("Empirical Goodness-of-Fit & NHPP Arrival Rate lambda(t)", fontweight="bold")

    # Panel 1: 5-min entrance bins
    bins = np.arange(1, 7)
    axes[0].bar(bins, empirical_data["entrance_5min"], color="#2b6cb0", alpha=0.8)
    axes[0].axhline(75.0, color="red", linestyle="--", label="Expected = 75")
    axes[0].set_title("Entrance 5-min Bins (07:30-08:00)")
    axes[0].set_xlabel("5-min Bin")
    axes[0].set_ylabel("Arrivals")
    axes[0].legend()

    # Panel 2: Cafeteria service times + fitted Exp
    svc = np.array(empirical_data["cafeteria_service"])
    axes[1].hist(svc, bins=6, density=True, alpha=0.7, color="#319795", label="Empirical (n=20)")
    xs = np.linspace(0, max(svc.max(), 4.5), 150)
    mu_hat = gof["cafeteria_service"]["mle_mu_per_min"]
    axes[1].plot(xs, mu_hat * np.exp(-mu_hat * xs), "r-", lw=2, label=f"MLE Exp(mu={mu_hat:.2f})")
    axes[1].plot(xs, (1 / 1.2) * np.exp(-xs / 1.2), "k--", lw=1.5, label="SPEC Exp(1/1.2)")
    axes[1].set_title(f"Cafeteria Service (KS p={gof['cafeteria_service']['ks_pvalue']:.3f})")
    axes[1].set_xlabel("Service time (min)")
    axes[1].set_ylabel("Density")
    axes[1].legend(fontsize=8)

    # Panel 3: NHPP lambda(t)
    t_pts, lam_pts = [], []
    for a, b, rate in DEFAULT_ARRIVAL_INTERVALS:
        t_pts.extend([a / 60.0 + 7.5, b / 60.0 + 7.5])
        lam_pts.extend([rate, rate])
    axes[2].plot(t_pts, lam_pts, color="#805ad5", lw=2.5)
    axes[2].fill_between(t_pts, lam_pts, alpha=0.2, color="#805ad5")
    axes[2].set_title("NHPP Arrival Rate lambda(t)")
    axes[2].set_xlabel("Clock Hour")
    axes[2].set_ylabel("Students / min")
    axes[2].set_xlim(7.5, 18.0)

    plt.tight_layout()
    p1 = fig_dir / "empirical_gof_and_lambda.png"
    plt.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(p1)

    # Figure 2: Markov chain transient -> stationary
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    fig.suptitle("30-Minute Location Markov Chain (pi(0) -> Stationary pi)", fontweight="bold")
    steps = list(range(0, 9))
    series = {s: [markov["pi0"][i]] + [markov["transient"][t][i] for t in range(1, 9)] for i, s in enumerate(MARKOV_STATES)}
    for s in MARKOV_STATES:
        axes[0].plot(steps, series[s], marker="o", label=f"{s} (pi*={markov['stationary'][s]:.3f})")
    axes[0].set_title("Transient State Probabilities pi(t)")
    axes[0].set_xlabel("30-min Step t")
    axes[0].set_ylabel("Probability")
    axes[0].legend(fontsize=8)
    axes[0].grid(alpha=0.3)

    stat_vals = [markov["stationary"][s] for s in MARKOV_STATES]
    axes[1].bar(MARKOV_STATES, stat_vals, color=["#2b6cb0", "#805ad5", "#d69e2e", "#e53e3e", "#38a169"])
    axes[1].set_title(f"Stationary Distribution (900*pi_B = {markov['expected_library_900']:.1f})")
    axes[1].set_ylabel("Stationary Probability")
    for idx, val in enumerate(stat_vals):
        axes[1].text(idx, val + 0.01, f"{val:.3f}", ha="center", fontsize=9)

    plt.tight_layout()
    p2 = fig_dir / "markov_chain_analysis.png"
    plt.savefig(p2, dpi=150)
    plt.close(fig)
    saved.append(p2)

    # Figure 3: Queueing Parametric Curves
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    fig.suptitle("Queueing Analytical Sweeps (M/M/c, M/M/1/K, Erlang B)", fontweight="bold")

    cs = [3, 4, 5, 6]
    wqs = [solve_mmc(2.0, 1.0 / 1.2, c).Wq for c in cs]
    axes[0].plot(cs, wqs, "o-", color="#e53e3e", lw=2)
    axes[0].axhline(2.0, color="black", linestyle="--", label="Target Wq < 2 min")
    axes[0].set_title(f"Cafeteria M/M/c (min c = {queues['cafeteria_min_c_wq_lt_2']})")
    axes[0].set_xlabel("Counters c")
    axes[0].set_ylabel("Mean Wait Wq (min)")
    axes[0].legend()
    axes[0].grid(alpha=0.3)

    ks = list(range(4, 21))
    pks = [solve_mm1k(0.4, 0.5, k).pi_K for k in ks]
    axes[1].plot(ks, pks, "s-", color="#319795", lw=2)
    axes[1].axhline(0.01, color="black", linestyle="--", label="Target pi_K < 0.01")
    axes[1].set_title(f"Printer M/M/1/K (min K = {queues['printer_min_k_reject_lt_1pct']})")
    axes[1].set_xlabel("System Capacity K")
    axes[1].set_ylabel("Blocking Probability pi_K")
    axes[1].legend()
    axes[1].grid(alpha=0.3)

    lab_cs = [20, 25, 30, 40, 50, 60, 75, 90]
    eb = [erlang_b(c, 22.5) for c in lab_cs]
    axes[2].plot(lab_cs, eb, "^-", color="#805ad5", lw=2)
    axes[2].set_title("Free-Access Labs Erlang B (a = 22.5)")
    axes[2].set_xlabel("Computers c")
    axes[2].set_ylabel("Blocking Probability B(c, a)")
    axes[2].grid(alpha=0.3)

    plt.tight_layout()
    p3 = fig_dir / "queueing_analysis.png"
    plt.savefig(p3, dpi=150)
    plt.close(fig)
    saved.append(p3)

    return saved


def run_all_analytics() -> Dict[str, Any]:
    """Execute all Phase 3 analytical computations, print clean tables, and save figures."""
    csv_path = generate_empirical_dataset()
    emp_data = load_empirical_dataset(csv_path)
    gof = analyze_empirical_goodness_of_fit(emp_data)
    nhpp_730_930 = nhpp_expected_arrivals(0.0, 120.0)
    markov = analyze_markov_chain(n_students=900)
    queues = analyze_queueing_and_laws(gof)
    figs = save_analytics_figures(emp_data, gof, markov, queues)

    print("=" * 72)
    print("PHASE 3: ANALYTICAL MODELS SUMMARY")
    print("=" * 72)
    print(f"Empirical CSV: {csv_path}")
    print(
        f"  Entrance 5-min bins: mean={gof['entrance']['sample_mean_per_5min']:.2f}, "
        f"var={gof['entrance']['sample_var_per_5min']:.2f}, "
        f"lambda_hat={gof['entrance']['mle_lambda_per_min']:.2f}/min, "
        f"chi2 p={gof['entrance']['chi2_pvalue']:.4f}"
    )
    print(
        f"  Cafeteria svc (n=20): mean={gof['cafeteria_service']['sample_mean_min']:.3f} min, "
        f"mu_hat={gof['cafeteria_service']['mle_mu_per_min']:.3f}/min, "
        f"KS p={gof['cafeteria_service']['ks_pvalue']:.4f}, "
        f"chi2 p={gof['cafeteria_service']['chi2_pvalue']:.4f}"
    )
    print(f"\nNHPP E[N(07:30, 09:30)] = {nhpp_730_930:.1f} students")

    print("\nDTMC Transient pi(t) & Stationary pi:")
    print("  t   |    C       L       B       F       O")
    for t in range(1, 9):
        row = markov["transient"][t]
        print(f"  {t}   | " + "  ".join(f"{v:6.4f}" for v in row))
    st = markov["stationary"]
    print(
        "  pi* | "
        + "  ".join(f"{st[s]:6.4f}" for s in MARKOV_STATES)
        + f"  (irreducible={markov['irreducible']}, aperiodic={markov['aperiodic']})"
    )
    print(f"  Expected library headcount (N=900): {markov['expected_library_900']:.2f}")

    cp = queues["cafeteria_peak"]
    print(
        f"\nCafeteria M/M/3 Peak (lambda=2.0, mu=0.8333): rho={cp['rho']:.4f}, "
        f"pi0={cp['pi0']:.4f}, PW={cp['p_wait']:.4f}, Lq={cp['Lq']:.4f}, "
        f"Wq={cp['Wq']:.4f} min, W={cp['W']:.4f} min"
    )
    print(f"  Minimum c for Wq < 2 min: c = {queues['cafeteria_min_c_wq_lt_2']}")

    pk = queues["printer_k10"]
    print(
        f"\nPrinter M/M/1/10 (lambda=0.4, mu=0.5): rho={pk['rho']:.4f}, "
        f"pi_K={pk['pi_K']:.5f}, lambda_eff={pk['lam_eff']:.5f}/min, W={pk['W']:.4f} min"
    )
    print(f"  Minimum K for pi_K < 0.01: K = {queues['printer_min_k_reject_lt_1pct']}")

    print("\nFree-Access Labs Erlang B (a = 22.5 Erlangs):")
    for c, bval in queues["labs_erlang_b"].items():
        print(f"  c = {c:2d}: B(c, 22.5) = {bval:.6e}")

    ol = queues["operational_laws"]
    print("\nOperational Laws (U = X*S, L = lambda*W):")
    print(
        f"  Cafeteria empirical S={ol['cafeteria_empirical_S_min']:.3f}m => "
        f"U_counter={ol['cafeteria_empirical_U_per_counter_at_peak']:.4f} vs analytical rho={ol['cafeteria_analytical_rho']:.4f}"
    )
    print(
        f"  Printer U_law={ol['printer_U_law']:.4f} vs (1-pi0)={ol['printer_1_minus_pi0']:.4f}; "
        f"Little L={ol['printer_little_L']:.4f} vs analytical L={ol['printer_analytical_L']:.4f}"
    )
    print(f"Saved figures: {[str(p) for p in figs]}")

    return {
        "empirical_gof": gof,
        "nhpp_0730_0930": nhpp_730_930,
        "markov": markov,
        "queueing": queues,
    }


if __name__ == "__main__":
    run_all_analytics()
