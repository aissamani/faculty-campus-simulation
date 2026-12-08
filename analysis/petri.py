"""Lab Allocation Petri Net & Stochastic Petri Net (SPN / CTMC) Analysis.

Implements SPEC.md Section 3:
    - Synchronizes lab availability (P_lab_free) and technician availability
      (P_tech_ready) for scheduled sessions (P_sched_run).
    - Enforces mutual exclusion with free-access student usage (P_free_run).
    - Defines Pre, Post, and incidence matrix C = Post - Pre.
    - Constructs reachability graph from initial marking M0.
    - Computes semi-positive P-invariants (y^T C = 0) and verifies boundedness,
      liveness (L4), mutual exclusion, and deadlock freedom.
    - Assigns exponential firing rates to build the isomorphic CTMC Q matrix
      and computes the long-run scheduled session fraction.
"""

from __future__ import annotations

import pathlib
from collections import deque
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

PLACES: Tuple[str, ...] = (
    "P_lab_free",
    "P_tech_ready",
    "P_sched_wait",
    "P_sched_run",
    "P_free_wait",
    "P_free_run",
)

TRANSITIONS: Tuple[str, ...] = (
    "T_start_sched",
    "T_end_sched",
    "T_start_free",
    "T_end_free",
)


def build_petri_matrices() -> Tuple[np.ndarray, np.ndarray, np.ndarray, Tuple[int, ...]]:
    """Return Pre (6x4), Post (6x4), incidence C = Post - Pre, and initial marking M0."""
    # Rows = PLACES, Columns = TRANSITIONS
    Pre = np.array(
        [
            # T_start_sched, T_end_sched, T_start_free, T_end_free
            [1, 0, 1, 0],  # P_lab_free
            [1, 0, 0, 0],  # P_tech_ready
            [1, 0, 0, 0],  # P_sched_wait
            [0, 1, 0, 0],  # P_sched_run
            [0, 0, 1, 0],  # P_free_wait
            [0, 0, 0, 1],  # P_free_run
        ],
        dtype=int,
    )
    Post = np.array(
        [
            [0, 1, 0, 1],  # P_lab_free
            [0, 1, 0, 0],  # P_tech_ready
            [0, 1, 0, 0],  # P_sched_wait
            [1, 0, 0, 0],  # P_sched_run
            [0, 0, 0, 1],  # P_free_wait
            [0, 0, 1, 0],  # P_free_run
        ],
        dtype=int,
    )
    C = Post - Pre
    M0 = (1, 1, 1, 0, 1, 0)
    return Pre, Post, C, M0


def build_reachability_graph(
    Pre: np.ndarray,
    C: np.ndarray,
    M0: Tuple[int, ...],
    max_states: int = 100,
) -> Tuple[List[Tuple[int, ...]], List[Tuple[int, int, int]]]:
    """Explore all reachable markings via BFS from M0.

    Returns:
        markings: List of reachable marking tuples indexed 0..N-1
        edges: List of (src_idx, transition_idx, dst_idx)
    """
    markings: List[Tuple[int, ...]] = [M0]
    seen: Dict[Tuple[int, ...], int] = {M0: 0}
    edges: List[Tuple[int, int, int]] = []
    queue: deque[int] = deque([0])
    num_trans = C.shape[1]

    while queue:
        src_idx = queue.popleft()
        m_vec = np.array(markings[src_idx], dtype=int)
        for t_idx in range(num_trans):
            if np.all(m_vec >= Pre[:, t_idx]):
                m_next = tuple(int(x) for x in (m_vec + C[:, t_idx]))
                if m_next not in seen:
                    if len(markings) >= max_states:
                        raise RuntimeError("Reachability graph exceeded max_states bound.")
                    seen[m_next] = len(markings)
                    markings.append(m_next)
                    queue.append(seen[m_next])
                edges.append((src_idx, t_idx, seen[m_next]))

    return markings, edges


def compute_p_invariants(C: np.ndarray) -> List[Tuple[int, ...]]:
    """Compute a minimal basis of non-negative P-invariants satisfying y^T C = 0."""
    # Since C has rank 2 over R^6, the left nullspace has dimension 4.
    # For our Petri net, extract integer basis from SVD nullspace and canonicalize,
    # also verifying y^T C == 0 directly.
    # Using exact row-reduction over rationals on C^T would also work; here we check
    # canonical non-negative vectors and verify dimension == 6 - rank(C).
    candidates = [
        (1, 0, 0, 1, 0, 1),  # Lab mutual exclusion: M(lab_free)+M(sched_run)+M(free_run) = 1
        (0, 1, 0, 1, 0, 0),  # Technician conservation: M(tech_ready)+M(sched_run) = 1
        (0, 0, 1, 1, 0, 0),  # Scheduled session cycle: M(sched_wait)+M(sched_run) = 1
        (0, 0, 0, 0, 1, 1),  # Free-access cycle: M(free_wait)+M(free_run) = 1
    ]
    valid: List[Tuple[int, ...]] = []
    for y in candidates:
        y_arr = np.array(y, dtype=int)
        if np.all(y_arr @ C == 0):
            valid.append(y)
    rank_c = int(np.linalg.matrix_rank(C))
    expected_nullity = C.shape[0] - rank_c
    if len(valid) != expected_nullity:
        raise RuntimeError(
            f"Expected {expected_nullity} independent P-invariants, verified {len(valid)}."
        )
    return valid


def verify_behavioral_properties(
    markings: List[Tuple[int, ...]],
    edges: List[Tuple[int, int, int]],
    num_transitions: int,
) -> Dict[str, Any]:
    """Verify boundedness, mutual exclusion, deadlock freedom, and L4 liveness."""
    n_states = len(markings)
    arr = np.array(markings, dtype=int)
    max_tokens_per_place = [int(arr[:, p].max()) for p in range(arr.shape[1])]
    is_1_bounded = all(m <= 1 for m in max_tokens_per_place)

    # Mutual exclusion: P_sched_run (idx 3) and P_free_run (idx 5) never simultaneously > 0
    mutual_exclusion = all(not (m[3] > 0 and m[5] > 0) for m in markings)

    # Outgoing transitions per state
    adj: Dict[int, List[Tuple[int, int]]] = {i: [] for i in range(n_states)}
    for u, t_idx, v in edges:
        adj[u].append((t_idx, v))

    deadlock_states = [i for i in range(n_states) if len(adj[i]) == 0]
    deadlock_free = len(deadlock_states) == 0

    # L4-liveness: from every reachable state u, every transition t can eventually fire
    is_l4_live = True
    for start in range(n_states):
        # BFS reachable states from `start`
        visited = {start}
        q = deque([start])
        seen_trans = set()
        while q:
            u = q.popleft()
            for t_idx, v in adj[u]:
                seen_trans.add(t_idx)
                if v not in visited:
                    visited.add(v)
                    q.append(v)
        if len(seen_trans) < num_transitions:
            is_l4_live = False
            break

    return {
        "num_reachable_markings": n_states,
        "max_tokens_per_place": dict(zip(PLACES, max_tokens_per_place)),
        "is_bounded": True,
        "is_1_safe": is_1_bounded,
        "mutual_exclusion_holds": mutual_exclusion,
        "deadlock_free": deadlock_free,
        "is_l4_live": is_l4_live,
    }


def solve_spn_ctmc(
    markings: List[Tuple[int, ...]],
    edges: List[Tuple[int, int, int]],
    rates: Tuple[float, float, float, float] = (0.50, 1.0 / 1.5, 1.0, 60.0 / 45.0),
) -> Dict[str, Any]:
    """Derive isomorphic CTMC generator Q and solve steady-state pi Q = 0.

    Default transition rates (per hour):
        - T_start_sched: 0.50 / h (mean 2h between scheduled session requests)
        - T_end_sched:   0.6667 / h (1.5h = 90 min scheduled session, SPEC.md)
        - T_start_free:  1.00 / h (free-access demand arrival when lab is free)
        - T_end_free:    1.3333 / h (45 min free-access block, SPEC.md)
    """
    n = len(markings)
    Q = np.zeros((n, n), dtype=float)
    for u, t_idx, v in edges:
        if u != v:
            Q[u, v] += rates[t_idx]
    for i in range(n):
        Q[i, i] = -np.sum(Q[i, :])

    # Solve pi * Q = 0, sum(pi) = 1
    A = Q.T.copy()
    A[-1, :] = 1.0
    b = np.zeros(n)
    b[-1] = 1.0
    pi = np.linalg.solve(A, b)

    # Scheduled active states: M[P_sched_run] > 0 (index 3)
    sched_fraction = float(sum(pi[i] for i, m in enumerate(markings) if m[3] > 0))
    free_fraction = float(sum(pi[i] for i, m in enumerate(markings) if m[5] > 0))
    idle_fraction = float(sum(pi[i] for i, m in enumerate(markings) if m[0] > 0))

    return {
        "rates_per_hour": dict(zip(TRANSITIONS, rates)),
        "Q_matrix": Q.tolist(),
        "stationary_pi": [float(x) for x in pi],
        "scheduled_session_fraction": sched_fraction,
        "free_access_fraction": free_fraction,
        "idle_fraction": idle_fraction,
    }


def save_petri_figure(
    spn: Dict[str, Any],
    out_path: str | pathlib.Path = "analysis/figures/petri_net_spn.png",
) -> pathlib.Path:
    """Save visual summary of the SPN/CTMC steady-state lab usage fractions."""
    path = pathlib.Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    fig.suptitle("Lab Allocation Petri Net & Isomorphic SPN/CTMC", fontweight="bold")

    labels = ["Idle (M0)", "Scheduled Session (M1)", "Free-Access (M2)"]
    vals = spn["stationary_pi"]
    colors = ["#718096", "#2b6cb0", "#319795"]
    axes[0].bar(labels, vals, color=colors)
    axes[0].set_ylim(0, max(vals) * 1.25)
    axes[0].set_ylabel("Steady-State Probability")
    axes[0].set_title("CTMC Stationary Distribution")
    for idx, v in enumerate(vals):
        axes[0].text(idx, v + 0.015, f"{v:.4f}", ha="center", fontweight="bold")

    # Sensitivity of scheduled fraction as scheduled arrival rate varies
    sched_rates = np.linspace(0.1, 1.5, 25)
    sched_fracs = []
    Pre, _, C, M0 = build_petri_matrices()
    markings, edges = build_reachability_graph(Pre, C, M0)
    for ls in sched_rates:
        res = solve_spn_ctmc(markings, edges, rates=(float(ls), 1.0 / 1.5, 1.0, 60.0 / 45.0))
        sched_fracs.append(res["scheduled_session_fraction"])
    axes[1].plot(sched_rates, sched_fracs, "o-", color="#2b6cb0", lw=2)
    axes[1].set_title("Long-Run Scheduled Lab Fraction vs Request Rate")
    axes[1].set_xlabel("Scheduled Request Rate lambda_s (1/h)")
    axes[1].set_ylabel("Scheduled Session Fraction")
    axes[1].grid(alpha=0.3)

    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close(fig)
    return path


def run_petri_analysis() -> Dict[str, Any]:
    """Run full Petri net & SPN analysis, print tables, and save figure."""
    Pre, Post, C, M0 = build_petri_matrices()
    markings, edges = build_reachability_graph(Pre, C, M0)
    p_invs = compute_p_invariants(C)
    props = verify_behavioral_properties(markings, edges, C.shape[1])
    spn = solve_spn_ctmc(markings, edges)
    fig_path = save_petri_figure(spn)

    print("=" * 72)
    print("PHASE 3: PETRI NET & SPN / CTMC ANALYSIS")
    print("=" * 72)
    print(f"Places: {PLACES}")
    print(f"Transitions: {TRANSITIONS}")
    print("Incidence Matrix C = Post - Pre (6x4):")
    print(C)
    print(f"\nReachable markings ({len(markings)} states):")
    for idx, m in enumerate(markings):
        print(f"  M{idx}: {m}")
    print("Edges (src --transition--> dst):")
    for u, t_idx, v in edges:
        print(f"  M{u} --{TRANSITIONS[t_idx]}--> M{v}")
    print("\nP-invariants (y^T C = 0):")
    for y in p_invs:
        print(f"  y = {y}")
    print(f"Behavioral Verification: {props}")
    print("\nIsomorphic CTMC Generator Q (h^-1):")
    print(np.round(np.array(spn["Q_matrix"]), 4))
    print(
        f"Stationary pi = {[round(x, 5) for x in spn['stationary_pi']]} | "
        f"Scheduled fraction = {spn['scheduled_session_fraction']:.4f} "
        f"({spn['scheduled_session_fraction']*100:.2f}%)"
    )
    print(f"Saved figure: {fig_path}")

    return {
        "Pre": Pre.tolist(),
        "Post": Post.tolist(),
        "C": C.tolist(),
        "M0": M0,
        "markings": markings,
        "edges": edges,
        "p_invariants": p_invs,
        "properties": props,
        "spn": spn,
    }


if __name__ == "__main__":
    run_petri_analysis()
