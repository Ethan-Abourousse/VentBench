"""Known signals and actual simulation checks for flow processing."""

from pathlib import Path

import pytest

from ventbench.signal_processing.flow import detect_phases, moving_average
from ventbench.simulation import load_scenario, run

ROOT = Path(__file__).resolve().parents[1]


def test_causal_moving_average_and_initial_window() -> None:
    assert moving_average([1.0, 2.0, 3.0, 4.0], 3) == pytest.approx([1.0, 1.5, 2.0, 3.0])
    assert moving_average([], 2) == []


def test_hysteresis_ignores_deadband_and_tracks_sign_changes() -> None:
    flow = [0.0, 0.2, 0.01, -0.01, -0.2, 0.0, 0.2]
    phases, transitions = detect_phases(flow, threshold=0.1)
    assert phases == ["unknown", "inspiration", "inspiration", "inspiration",
                      "expiration", "expiration", "inspiration"]
    assert [(event.index, event.phase) for event in transitions] == [
        (4, "expiration"), (6, "inspiration")
    ]


@pytest.mark.parametrize("window", [0, -1, True])
def test_invalid_filter_window_is_rejected(window: int) -> None:
    with pytest.raises(ValueError):
        moving_average([1.0], window)


@pytest.mark.parametrize("threshold", [0.0, -0.1, float("nan")])
def test_invalid_threshold_is_rejected(threshold: float) -> None:
    with pytest.raises(ValueError):
        detect_phases([0.0], threshold)


def test_nonfinite_samples_are_rejected() -> None:
    with pytest.raises(ValueError):
        moving_average([1.0, float("nan")], 2)
    with pytest.raises(ValueError):
        detect_phases([float("inf")], 0.1)


@pytest.mark.parametrize("name", ["nominal", "leak", "obstruction"])
def test_filtered_flow_finds_simulated_cycle_transitions(name: str) -> None:
    samples = run(load_scenario(ROOT / "scenarios" / f"{name}.yaml"))
    filtered = moving_average((sample.flow_l_s for sample in samples), window=5)
    phases, transitions = detect_phases(filtered, threshold=0.02)
    assert len(phases) == len(samples)
    assert len(transitions) == 9
    expected = [150, 400, 550, 800, 950, 1200, 1350, 1600, 1750]
    for event, start in zip(transitions, expected):
        assert start <= event.index <= start + 5
        assert event.phase == samples[start].phase
