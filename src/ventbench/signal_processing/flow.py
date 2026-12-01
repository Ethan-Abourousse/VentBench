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


@dataclass(frozen=True)
class TransitionAssessment:
    """Detection counts against known simulator phase transitions."""

    expected: int
    matched: int
    missed: int
    extra: int
    max_delay_samples: int | None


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


def assess_transitions(
    reference: list[str], detected: list[FlowTransition], max_delay: int
) -> TransitionAssessment:
    """Match detected flips to simulation ground truth within a causal window."""
    if isinstance(max_delay, bool) or not isinstance(max_delay, int) or max_delay < 0:
        raise ValueError("max_delay must be a nonnegative integer")
    if any(phase not in ("inspiration", "expiration") for phase in reference):
        raise ValueError("reference contains an unknown phase")
    if any(
        event.phase not in ("inspiration", "expiration") or event.index < 0 or event.index >= len(reference)
        or (i > 0 and event.index <= detected[i - 1].index)
        for i, event in enumerate(detected)
    ):
        raise ValueError("detected transitions must be ordered valid phase events")
    expected = [
        (index, reference[index])
        for index in range(1, len(reference))
        if reference[index] != reference[index - 1]
    ]
    unmatched = set(range(len(expected)))
    delays = []
    extra = 0
    for event in detected:
        matching = next(
            (i for i in sorted(unmatched)
             if expected[i][1] == event.phase and 0 <= event.index - expected[i][0] <= max_delay),
            None,
        )
        if matching is None:
            extra += 1
        else:
            unmatched.remove(matching)
            delays.append(event.index - expected[matching][0])
    return TransitionAssessment(
        len(expected), len(delays), len(unmatched), extra, max(delays) if delays else None
    )
