"""Custom random number generator (LCG) and variate generation module.

Implements the Park-Miller minimal standard Linear Congruential Generator:
    X_{i+1} = (16807 * X_i) mod (2^31 - 1)
without using numpy.random or Python's built-in random for simulation sampling.

Provides:
    - LCG class with state tracking, uniform U(0, 1) draws, and variate methods
    - Inverse transform sampling for exponential and discrete distributions
    - Box-Muller transform for standard and general normal variates
    - Truncated normal variates for faculty sojourn times (mean 5h, sd 1.5h, min 1h)
    - Small-modulus period verification and statistical validation suite
      (chi-square, Kolmogorov-Smirnov at alpha=0.05, and runs-up-and-down tests)
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple, TypeVar

from scipy import stats

T = TypeVar("T")

LCG_MULTIPLIER: int = 16807
LCG_MODULUS: int = (1 << 31) - 1  # 2147483647


@dataclass(frozen=True)
class StatTestResult:
    """Container for a statistical hypothesis test result."""

    name: str
    statistic: float
    p_value: float
    alpha: float
    passed: bool
    details: str = ""


class LCG:
    """Park-Miller Linear Congruential Generator with variate transforms.

    Recurrence:
        X_{n+1} = (a * X_n) mod m
        U_{n+1} = X_{n+1} / m
    Default parameters follow SPEC.md: a = 16807, m = 2^31 - 1.
    """

    def __init__(
        self,
        seed: int = 12345,
        multiplier: int = LCG_MULTIPLIER,
        modulus: int = LCG_MODULUS,
    ) -> None:
        """Initialize the LCG with a valid non-zero seed in [1, modulus - 1]."""
        if modulus <= 2:
            raise ValueError(f"Modulus must be > 2, got {modulus}.")
        if not (1 <= seed < modulus):
            raise ValueError(
                f"Seed must satisfy 1 <= seed < {modulus}, got {seed}."
            )
        self.multiplier: int = multiplier
        self.modulus: int = modulus
        self.seed: int = seed
        self._state: int = seed
        self._spare_normal: Optional[float] = None

    @property
    def state(self) -> int:
        """Return the current integer state X_i."""
        return self._state

    def next_int(self) -> int:
        """Advance the LCG by one step and return the integer state X_{i+1}."""
        self._state = (self.multiplier * self._state) % self.modulus
        return self._state

    def random(self) -> float:
        """Return a uniform variate U in (0, 1)."""
        return self.next_int() / self.modulus

    def uniform(self, low: float = 0.0, high: float = 1.0) -> float:
        """Return a continuous uniform variate in (low, high)."""
        if high < low:
            raise ValueError(f"high ({high}) must be >= low ({low}).")
        return low + (high - low) * self.random()

    def exponential(self, rate: float) -> float:
        """Sample Exp(rate) via inverse transform: -ln(1 - U) / rate.

        Args:
            rate: Positive rate parameter lambda (> 0). Mean is 1 / rate.
        """
        if rate <= 0.0:
            raise ValueError(f"Exponential rate must be > 0, got {rate}.")
        u = self.random()
        # Guard against u == 1.0 in floating point even though X_i <= m - 1
        one_minus_u = max(1e-16, 1.0 - u)
        return -math.log(one_minus_u) / rate

    def discrete(
        self,
        probabilities: Sequence[float],
        values: Optional[Sequence[T]] = None,
    ) -> T | int:
        """Sample from a finite discrete distribution via inverse transform.

        Args:
            probabilities: Non-negative probabilities summing to 1 (within 1e-9).
            values: Optional sequence of outcomes; defaults to indices 0..k-1.
        """
        if not probabilities:
            raise ValueError("probabilities must not be empty.")
        total = sum(probabilities)
        if not math.isclose(total, 1.0, rel_tol=1e-6, abs_tol=1e-9):
            raise ValueError(f"Probabilities must sum to 1.0, got {total}.")
        if any(p < 0.0 for p in probabilities):
            raise ValueError("Probabilities must be non-negative.")
        if values is not None and len(values) != len(probabilities):
            raise ValueError("values and probabilities must have the same length.")

        u = self.random()
        cdf = 0.0
        chosen_idx = len(probabilities) - 1
        for idx, p in enumerate(probabilities):
            cdf += p
            if u <= cdf:
                chosen_idx = idx
                break
        return values[chosen_idx] if values is not None else chosen_idx

    def randint(self, low: int, high_inclusive: int) -> int:
        """Sample a uniform integer in [low, high_inclusive]."""
        if high_inclusive < low:
            raise ValueError(
                f"high_inclusive ({high_inclusive}) must be >= low ({low})."
            )
        span = high_inclusive - low + 1
        return low + int(self.random() * span) % span

    def choice(self, seq: Sequence[T]) -> T:
        """Select a uniform random element from a non-empty sequence."""
        if not seq:
            raise ValueError("Cannot choose from an empty sequence.")
        return seq[self.randint(0, len(seq) - 1)]

    def normal(self, mu: float = 0.0, sigma: float = 1.0) -> float:
        """Sample N(mu, sigma^2) using the Box-Muller transform.

        Generates a pair of independent standard normal variates (Z0, Z1) from
        two uniform draws (U1, U2) and caches Z1 for the next call.
        """
        if sigma < 0.0:
            raise ValueError(f"sigma must be >= 0, got {sigma}.")
        if sigma == 0.0:
            return mu

        if self._spare_normal is not None:
            z = self._spare_normal
            self._spare_normal = None
            return mu + sigma * z

        u1 = max(1e-16, self.random())
        u2 = self.random()
        radius = math.sqrt(-2.0 * math.log(u1))
        theta = 2.0 * math.pi * u2
        z0 = radius * math.cos(theta)
        z1 = radius * math.sin(theta)
        self._spare_normal = z1
        return mu + sigma * z0

    def truncated_normal(
        self,
        mu: float = 5.0,
        sigma: float = 1.5,
        min_val: float = 1.0,
        max_val: Optional[float] = None,
    ) -> float:
        """Sample a truncated normal variate using Box-Muller rejection sampling.

        Defaults match SPEC.md faculty sojourn time: N(5h, 1.5h) truncated >= 1h.
        """
        if max_val is not None and max_val <= min_val:
            raise ValueError(f"max_val ({max_val}) must exceed min_val ({min_val}).")
        while True:
            x = self.normal(mu, sigma)
            if x >= min_val and (max_val is None or x <= max_val):
                return x


def measure_lcg_period(
    multiplier: int = 3,
    modulus: int = 31,
    seed: int = 1,
) -> int:
    """Exhaustively measure the cycle period of an LCG on a small modulus.

    Default (a=3, m=31) has primitive root 3 mod 31, yielding full period m-1 = 30.
    """
    gen = LCG(seed=seed, multiplier=multiplier, modulus=modulus)
    seen: Dict[int, int] = {}
    step = 0
    state = gen.state
    while state not in seen:
        seen[state] = step
        state = gen.next_int()
        step += 1
    return step - seen[state]


def chi_square_uniform_test(
    samples: Sequence[float],
    num_bins: int = 20,
    alpha: float = 0.05,
) -> StatTestResult:
    """Chi-square goodness-of-fit test against Uniform(0, 1)."""
    n = len(samples)
    if n < num_bins * 5:
        raise ValueError("Need at least 5*num_bins samples for chi-square validity.")
    counts = [0] * num_bins
    for u in samples:
        idx = min(num_bins - 1, max(0, int(u * num_bins)))
        counts[idx] += 1
    expected = n / num_bins
    chi2_stat = sum((c - expected) ** 2 / expected for c in counts)
    df = num_bins - 1
    p_val = float(stats.chi2.sf(chi2_stat, df))
    return StatTestResult(
        name=f"Chi-square Uniform({num_bins} bins)",
        statistic=float(chi2_stat),
        p_value=p_val,
        alpha=alpha,
        passed=p_val > alpha,
        details=f"df={df}, n={n}",
    )


def ks_uniform_test(
    samples: Sequence[float],
    alpha: float = 0.05,
) -> StatTestResult:
    """One-sample Kolmogorov-Smirnov test against Uniform(0, 1)."""
    res = stats.kstest(samples, "uniform")
    return StatTestResult(
        name="Kolmogorov-Smirnov 1-sample vs U(0,1)",
        statistic=float(res.statistic),
        p_value=float(res.pvalue),
        alpha=alpha,
        passed=float(res.pvalue) > alpha,
        details=f"n={len(samples)}",
    )


def ks_two_sample_test(
    samples_a: Sequence[float],
    samples_b: Sequence[float],
    alpha: float = 0.05,
) -> StatTestResult:
    """Two-sample Kolmogorov-Smirnov test comparing LCG vs Python random."""
    res = stats.ks_2samp(samples_a, samples_b)
    return StatTestResult(
        name="Kolmogorov-Smirnov 2-sample (LCG vs Python)",
        statistic=float(res.statistic),
        p_value=float(res.pvalue),
        alpha=alpha,
        passed=float(res.pvalue) > alpha,
        details=f"n1={len(samples_a)}, n2={len(samples_b)}",
    )


def runs_up_and_down_test(
    samples: Sequence[float],
    alpha: float = 0.05,
) -> StatTestResult:
    """Runs-up-and-down test for serial independence of a continuous sequence.

    Counts runs of strictly increasing or decreasing consecutive pairs and
    compares against the asymptotic normal distribution:
        E[R] = (2N - 1) / 3,  Var[R] = (16N - 29) / 90.
    """
    n = len(samples)
    if n < 20:
        raise ValueError("Need at least 20 samples for runs-up-and-down test.")

    signs: List[int] = []
    for i in range(n - 1):
        if samples[i + 1] > samples[i]:
            signs.append(1)
        elif samples[i + 1] < samples[i]:
            signs.append(-1)

    if len(signs) < 2:
        raise ValueError("Too many ties for runs-up-and-down test.")

    runs = 1
    for i in range(1, len(signs)):
        if signs[i] != signs[i - 1]:
            runs += 1

    eff_n = len(signs) + 1
    mean_r = (2.0 * eff_n - 1.0) / 3.0
    var_r = (16.0 * eff_n - 29.0) / 90.0
    z_stat = (runs - mean_r) / math.sqrt(var_r)
    p_val = float(2.0 * stats.norm.sf(abs(z_stat)))
    return StatTestResult(
        name="Runs Up-and-Down Independence Test",
        statistic=float(z_stat),
        p_value=p_val,
        alpha=alpha,
        passed=p_val > alpha,
        details=f"runs={runs}, E[R]={mean_r:.1f}, n={eff_n}",
    )


def validate_lcg_vs_python(
    n_samples: int = 10000,
    lcg_seed: int = 42,
    py_seed: int = 42,
    alpha: float = 0.05,
) -> Dict[str, StatTestResult]:
    """Run the full battery of statistical validation tests on the custom LCG."""
    lcg = LCG(seed=lcg_seed)
    py_rng = random.Random(py_seed)

    lcg_u = [lcg.random() for _ in range(n_samples)]
    py_u = [py_rng.random() for _ in range(n_samples)]

    return {
        "lcg_chi2": chi_square_uniform_test(lcg_u, num_bins=20, alpha=alpha),
        "py_chi2": chi_square_uniform_test(py_u, num_bins=20, alpha=alpha),
        "lcg_ks_1samp": ks_uniform_test(lcg_u, alpha=alpha),
        "py_ks_1samp": ks_uniform_test(py_u, alpha=alpha),
        "ks_2samp": ks_two_sample_test(lcg_u, py_u, alpha=alpha),
        "lcg_runs": runs_up_and_down_test(lcg_u, alpha=alpha),
        "py_runs": runs_up_and_down_test(py_u, alpha=alpha),
    }


def generate_rng_validation_figures(
    output_path: str = "analysis/figures/rng_validation.png",
    n_samples: int = 10000,
    seed: int = 42,
) -> str:
    """Generate diagnostic histograms comparing LCG variates against theory."""
    import os
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    lcg = LCG(seed=seed)
    py_rng = random.Random(seed)

    u_lcg = np.array([lcg.random() for _ in range(n_samples)])
    u_py = np.array([py_rng.random() for _ in range(n_samples)])
    exp_samples = np.array([lcg.exponential(rate=1.0 / 1.2) for _ in range(n_samples)])
    disc_probs = [0.40, 0.25, 0.20, 0.10, 0.05]
    disc_samples = np.array([lcg.discrete(disc_probs) for _ in range(n_samples)])
    norm_samples = np.array([lcg.normal(0.0, 1.0) for _ in range(n_samples)])
    sojourn_samples = np.array(
        [lcg.truncated_normal(mu=5.0, sigma=1.5, min_val=1.0) for _ in range(n_samples)]
    )

    fig, axes = plt.subplots(2, 3, figsize=(15, 9))
    fig.suptitle(
        "Phase 1: Custom LCG (16807, 2^31-1) Validation & Variate Distributions",
        fontsize=13,
        fontweight="bold",
    )

    # 1. Uniform LCG vs Python
    ax = axes[0, 0]
    ax.hist(u_lcg, bins=20, density=True, alpha=0.65, label="Custom LCG", color="#2b6cb0")
    ax.hist(
        u_py,
        bins=20,
        density=True,
        histtype="step",
        linewidth=1.8,
        label="Python random",
        color="#dd6b20",
    )
    ax.axhline(1.0, color="black", linestyle="--", linewidth=1, label="U(0,1) PDF")
    ax.set_title("Uniform(0, 1): LCG vs Python")
    ax.set_xlabel("u")
    ax.set_ylabel("Density")
    ax.legend(fontsize=8)

    # 2. Lag plot U_{i+1} vs U_i (first 1500 points)
    ax = axes[0, 1]
    ax.scatter(u_lcg[:1500], u_lcg[1:1501], s=4, alpha=0.45, color="#2b6cb0")
    ax.set_title("Serial Independence: U_{i+1} vs U_i")
    ax.set_xlabel("U_i")
    ax.set_ylabel("U_{i+1}")

    # 3. Exponential(mean=1.2)
    ax = axes[0, 2]
    ax.hist(exp_samples, bins=40, density=True, alpha=0.7, color="#319795", label="Sampled")
    x_exp = np.linspace(0, exp_samples.max(), 200)
    ax.plot(
        x_exp,
        (1.0 / 1.2) * np.exp(-x_exp / 1.2),
        "r-",
        lw=1.8,
        label="Exp(mean=1.2) PDF",
    )
    ax.set_title("Inverse Transform: Exponential(mean=1.2)")
    ax.set_xlabel("x")
    ax.set_ylabel("Density")
    ax.legend(fontsize=8)

    # 4. Discrete Inverse Transform
    ax = axes[1, 0]
    emp_probs = np.bincount(disc_samples, minlength=len(disc_probs)) / n_samples
    idx = np.arange(len(disc_probs))
    w = 0.35
    ax.bar(idx - w / 2, emp_probs, width=w, label="Empirical", color="#805ad5")
    ax.bar(idx + w / 2, disc_probs, width=w, label="Target", color="#cbd5e0", edgecolor="#2d3748")
    ax.set_xticks(idx)
    ax.set_title("Inverse Transform: Discrete PMF")
    ax.set_xlabel("Category")
    ax.set_ylabel("Probability")
    ax.legend(fontsize=8)

    # 5. Box-Muller Normal(0, 1)
    ax = axes[1, 1]
    ax.hist(norm_samples, bins=40, density=True, alpha=0.7, color="#38a169", label="Box-Muller")
    x_norm = np.linspace(-4, 4, 200)
    ax.plot(x_norm, stats.norm.pdf(x_norm, 0, 1), "r-", lw=1.8, label="N(0,1) PDF")
    ax.set_title("Box-Muller: Standard Normal N(0, 1)")
    ax.set_xlabel("z")
    ax.set_ylabel("Density")
    ax.legend(fontsize=8)

    # 6. Truncated Normal Faculty Sojourn
    ax = axes[1, 2]
    ax.hist(
        sojourn_samples,
        bins=40,
        density=True,
        alpha=0.7,
        color="#d69e2e",
        label="Sampled (>= 1h)",
    )
    a_trunc = (1.0 - 5.0) / 1.5
    x_tr = np.linspace(1.0, sojourn_samples.max(), 200)
    ax.plot(
        x_tr,
        stats.truncnorm.pdf(x_tr, a_trunc, np.inf, loc=5.0, scale=1.5),
        "r-",
        lw=1.8,
        label="TruncNorm(5, 1.5, >=1)",
    )
    ax.axvline(1.0, color="black", linestyle="--", lw=1)
    ax.set_title("Faculty Sojourn: Truncated N(5h, 1.5h), min 1h")
    ax.set_xlabel("Hours")
    ax.set_ylabel("Density")
    ax.legend(fontsize=8)

    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close(fig)
    return output_path


def run_cli_report() -> None:
    """Print validation results and save histograms."""
    small_period = measure_lcg_period(multiplier=3, modulus=31, seed=1)
    print(f"Small-modulus LCG (a=3, m=31, seed=1) period: {small_period} (expected 30)")
    results = validate_lcg_vs_python(n_samples=10000, lcg_seed=42, py_seed=42, alpha=0.05)
    print("\nStatistical Validation (n=10,000, alpha=0.05):")
    for key, res in results.items():
        status = "PASS" if res.passed else "FAIL"
        print(
            f"  [{status}] {key:<14} {res.name:<42} stat={res.statistic:8.4f}  p={res.p_value:7.4f}  ({res.details})"
        )
    fig_path = generate_rng_validation_figures()
    print(f"\nSaved histograms to: {fig_path}")


if __name__ == "__main__":
    run_cli_report()
