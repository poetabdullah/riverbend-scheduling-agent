"""Eval statistics: each scenario runs k times; report pass@1, pass^k and a Wilson 95% interval."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

Z_95 = 1.96


def pass_at_1(results: Sequence[bool]) -> float:
    """Mean pass rate over the k runs."""
    if not results:
        raise ValueError("no results")
    return sum(results) / len(results)


def pass_hat_k(results: Sequence[bool]) -> bool:
    """True only if every one of the k runs passed (reliability, not luck)."""
    if not results:
        raise ValueError("no results")
    return all(results)


def wilson_interval(passes: int, n: int, z: float = Z_95) -> tuple[float, float]:
    """Wilson score interval for a pass rate of ``passes`` out of ``n``."""
    if n <= 0 or not 0 <= passes <= n:
        raise ValueError("need n > 0 and 0 <= passes <= n")
    p = passes / n
    denom = 1 + z**2 / n
    centre = p + z**2 / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
    # Float rounding can leave the bound a hair inside the observed rate at the extremes.
    low = 0.0 if passes == 0 else max(0.0, (centre - margin) / denom)
    high = 1.0 if passes == n else min(1.0, (centre + margin) / denom)
    return low, high


@dataclass(frozen=True)
class ScenarioSummary:
    name: str
    runs: int
    passes: int
    pass_at_1: float
    pass_hat_k: bool
    wilson_low: float
    wilson_high: float


def summarize(name: str, results: Sequence[bool]) -> ScenarioSummary:
    low, high = wilson_interval(sum(results), len(results))
    return ScenarioSummary(
        name, len(results), sum(results), pass_at_1(results), pass_hat_k(results), low, high
    )
