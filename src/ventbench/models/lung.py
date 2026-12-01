"""Single-compartment lung model using litres, seconds and cmH2O."""

from dataclasses import dataclass
from math import isclose, isfinite


@dataclass(frozen=True)
class LungParameters:
    """Constant linear mechanics and baseline pressure."""

    resistance: float
    compliance: float
    peep: float
    leak_resistance: float | None = None

    def __post_init__(self) -> None:
        for name in ("resistance", "compliance"):
            value = getattr(self, name)
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive")
        if not isfinite(self.peep) or self.peep < 0:
            raise ValueError("peep must be finite and nonnegative")
        if self.leak_resistance is not None and (
            not isfinite(self.leak_resistance) or self.leak_resistance <= 0
        ):
            raise ValueError("leak_resistance must be finite and positive")

    def validate_timestep(self, dt: float) -> None:
        """Check the conservative Euler timestep bound, including leaks."""
        if not isfinite(dt) or dt <= 0:
            raise ValueError("dt must be finite and positive")
        conductance = 1 / self.resistance
        if self.leak_resistance is not None:
            conductance += 1 / self.leak_resistance
        ratio = dt * conductance / self.compliance
        if ratio > 0.1 and not isclose(ratio, 0.1, rel_tol=1e-12):
            raise ValueError("dt must not exceed one tenth of the effective RC time constant")


@dataclass(frozen=True)
class LungState:
    """Lung state; flow is the circuit flow before leakage."""

    volume: float
    pressure: float
    flow: float
    leak_flow: float


class RCLung:
    """Integrate a linear RC lung with an optional parallel leak."""

    def __init__(self, parameters: LungParameters, volume: float = 0.0) -> None:
        if not isfinite(volume) or volume < 0:
            raise ValueError("initial volume must be finite and nonnegative")
        self.parameters = parameters
        self.volume = volume

    @property
    def pressure(self) -> float:
        """Return the current alveolar pressure."""
        return self.parameters.peep + self.volume / self.parameters.compliance

    def step(self, source_pressure: float, dt: float) -> LungState:
        """Advance one Euler step and return the resulting state.

        The returned flows are the flows used during this step, evaluated at
        its beginning. Pressure and volume are evaluated at its end.
        """
        if not isfinite(source_pressure) or source_pressure < 0:
            raise ValueError("source_pressure must be finite and nonnegative")
        p = self.parameters
        p.validate_timestep(dt)
        flow = (source_pressure - self.pressure) / p.resistance
        leak_flow = (
            max(self.pressure - p.peep, 0) / p.leak_resistance
            if p.leak_resistance is not None
            else 0.0
        )
        self.volume = max(0.0, self.volume + dt * (flow - leak_flow))
        return LungState(self.volume, self.pressure, flow, leak_flow)
