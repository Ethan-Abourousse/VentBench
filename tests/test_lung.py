"""Physical model tests against analytical and limiting cases."""

import math

import pytest

from ventbench.models.lung import LungParameters, RCLung


def test_rc_step_response_matches_analytical_solution() -> None:
    params = LungParameters(resistance=10.0, compliance=0.05, peep=5.0)
    lung = RCLung(params)
    for _ in range(1000):
        state = lung.step(source_pressure=15.0, dt=0.001)
    expected = params.compliance * 10 * (1 - math.exp(-1 / 0.5))
    assert state.volume == pytest.approx(expected, rel=0.002)
    assert state.pressure == pytest.approx(5 + state.volume / 0.05)


def test_expiration_returns_to_rest_without_negative_volume() -> None:
    lung = RCLung(LungParameters(10.0, 0.05, 5.0), volume=0.5)
    for _ in range(500):
        state = lung.step(source_pressure=5.0, dt=0.01)
    assert 0 <= state.volume < 0.001
    assert state.flow < 0


def test_leak_reduces_steady_volume() -> None:
    nominal = RCLung(LungParameters(10.0, 0.05, 5.0))
    leaking = RCLung(LungParameters(10.0, 0.05, 5.0, leak_resistance=10.0))
    for _ in range(1000):
        a = nominal.step(15.0, 0.005)
        b = leaking.step(15.0, 0.005)
    assert b.volume < a.volume * 0.51
    assert b.leak_flow > 0


@pytest.mark.parametrize(
    "parameters",
    [
        (0.0, 0.05, 5.0, None),
        (10.0, -0.05, 5.0, None),
        (10.0, 0.05, float("nan"), None),
        (10.0, 0.05, 5.0, 0.0),
    ],
)
def test_invalid_parameters_are_rejected(parameters: tuple[float, ...]) -> None:
    with pytest.raises(ValueError):
        LungParameters(*parameters)


def test_timestep_limit_includes_leak_conductance() -> None:
    lung = RCLung(LungParameters(10.0, 0.05, 5.0, leak_resistance=10.0))
    with pytest.raises(ValueError, match="effective RC"):
        lung.step(15.0, 0.03)


def test_timestep_exactly_at_limit_is_accepted() -> None:
    lung = RCLung(LungParameters(10.0, 0.05, 5.0))
    assert lung.step(15.0, 0.05).volume > 0
    with pytest.raises(ValueError, match="effective RC"):
        lung.step(15.0, 0.050001)
