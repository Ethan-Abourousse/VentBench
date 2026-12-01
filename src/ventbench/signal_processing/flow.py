"""Causal flow filtering and hysteretic sign-transition detection."""

from collections import deque
from dataclasses import dataclass
from math import isfinite
from typing import Iterable, Literal

Phase = Literal["unknown", "inspiration", "expiration"]


@dataclass(frozen=True)
class FlowTransition:
    """Index and inferred phase following a threshold-crossing sign change."""

    index: int
    phase: Literal["inspiration", "expiration"]


def moving_average(values: Iterable[float], window: int) -> list[float]:
    """Apply a causal moving mean; use shorter windows at the start."""
    if isinstance(window, bool) or not isinstance(window, int) or window < 1:
        raise ValueError("window must be a positive integer")
    history: deque[float] = deque()
    total = 0.0
    result: list[float] = []
    for value in values:
        if not isfinite(value):
            raise ValueError("flow values must be finite")
        history.append(value)
        total += value
        if len(history) > window:
            total -= history.popleft()
        if not isfinite(total):
            raise ValueError("flow moving sum exceeds the finite numeric range")
        result.append(total / len(history))
    return result


def detect_phases(
    flow: Iterable[float], threshold: float
) -> tuple[list[Phase], list[FlowTransition]]:
    """Infer phases using sign hysteresis; report flips after initial detection.

    Flow must reach +threshold or -threshold before a phase is inferred. Values
    inside the deadband retain the last phase, including during zero flow.
    """
    if isinstance(threshold, bool) or not isfinite(threshold) or threshold <= 0:
        raise ValueError("threshold must be finite and positive")
    phases: list[Phase] = []
    transitions: list[FlowTransition] = []
    phase: Phase = "unknown"
    for index, value in enumerate(flow):
        if not isfinite(value):
            raise ValueError("flow values must be finite")
        next_phase: Phase = phase
        if value >= threshold:
            next_phase = "inspiration"
        elif value <= -threshold:
            next_phase = "expiration"
        if next_phase != phase and phase != "unknown" and next_phase != "unknown":
            transitions.append(FlowTransition(index, next_phase))
        phase = next_phase
        phases.append(phase)
    return phases, transitions
