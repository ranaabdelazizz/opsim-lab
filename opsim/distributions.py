"""Discrete distributions used by both simulations."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Discrete:
    """Finite support with probabilities that sum to 1."""

    values: tuple[float, ...]
    probabilities: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.values) != len(self.probabilities):
            raise ValueError("values and probabilities must have the same length")
        if any(p < 0 for p in self.probabilities):
            raise ValueError("probabilities must be non-negative")
        if abs(sum(self.probabilities) - 1.0) > 1e-9:
            raise ValueError("probabilities must sum to 1")

    @property
    def mean(self) -> float:
        return float(sum(v * p for v, p in zip(self.values, self.probabilities)))

    def sample(self, rng: np.random.Generator, size: int | None = None):
        return rng.choice(list(self.values), size=size, p=list(self.probabilities))
