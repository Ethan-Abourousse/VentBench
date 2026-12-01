"""Time-bounded physical and sensor faults for the virtual simulation."""

from dataclasses import dataclass, field
from math import isfinite
from random import Random


@dataclass(frozen=True)
class SensorFault:
    """Gaussian noise, linear drift and an optional frozen reading."""

    noise_std: float = 0.0
    drift_per_s: float = 0.0
    freeze: bool = False

    def __post_init__(self) -> None:
        for name in ("noise_std", "drift_per_s"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        if self.noise_std < 0:
            raise ValueError("noise_std must be nonnegative")
        if not isinstance(self.freeze, bool):
            raise ValueError("freeze must be a boolean")

    @property
    def enabled(self) -> bool:
        """Return whether this sensor has a configured fault."""
        return bool(self.noise_std or self.drift_per_s or self.freeze)


@dataclass(frozen=True)
class FaultConfig:
    """Faults active in a half-open virtual-time interval."""

    start_s: float = 0.0
    end_s: float | None = None
    leak_resistance: float | None = None
    resistance_multiplier: float = 1.0
    compliance_multiplier: float = 1.0
    actuator_max: float | None = None
    communication_loss: bool = False
    pressure_sensor: SensorFault = field(default_factory=SensorFault)
    flow_sensor: SensorFault = field(default_factory=SensorFault)
    volume_sensor: SensorFault = field(default_factory=SensorFault)

    def __post_init__(self) -> None:
        for name in ("start_s", "resistance_multiplier", "compliance_multiplier"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
                raise ValueError(f"{name} must be a finite number")
        for name in ("end_s", "leak_resistance", "actuator_max"):
            value = getattr(self, name)
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value)
            ):
                raise ValueError(f"{name} must be a finite number")
        if self.start_s < 0 or (self.end_s is not None and self.end_s <= self.start_s):
            raise ValueError("fault interval must be nonnegative and nonempty")
        if self.resistance_multiplier < 1:
            raise ValueError("resistance_multiplier must be at least one")
        if self.compliance_multiplier <= 0:
            raise ValueError("compliance_multiplier must be positive")
        if self.leak_resistance is not None and self.leak_resistance <= 0:
            raise ValueError("leak_resistance must be positive")
        for name in ("pressure_sensor", "flow_sensor", "volume_sensor"):
            if not isinstance(getattr(self, name), SensorFault):
                raise ValueError(f"{name} must be a sensor fault")
        if not isinstance(self.communication_loss, bool):
            raise ValueError("communication_loss must be a boolean")

    def labels(self) -> tuple[str, ...]:
        """Describe configured faults without implying anomaly detection."""
        labels = []
        if self.leak_resistance is not None:
            labels.append("leak")
        if self.resistance_multiplier != 1:
            labels.append("obstruction")
        if self.compliance_multiplier != 1:
            labels.append("compliance")
        if self.actuator_max is not None:
            labels.append("actuator_limit")
        if self.communication_loss:
            labels.append("communication_loss")
        for name in ("pressure_sensor", "flow_sensor", "volume_sensor"):
            if getattr(self, name).enabled:
                labels.append(name)
        return tuple(labels)


class Sensor:
    """Independent seeded sensor distortion with freeze-on-entry behavior."""

    def __init__(self, fault: SensorFault, seed: int) -> None:
        self.fault = fault
        self._random = Random(seed)
        self._frozen: float | None = None

    def measure(self, true_value: float, elapsed_s: float, active: bool) -> float:
        """Apply the configured fault and reset freeze state outside the interval."""
        if not active:
            self._frozen = None
            return true_value
        if self._frozen is not None:
            return self._frozen
        value = true_value + self.fault.drift_per_s * elapsed_s
        if self.fault.noise_std:
            value += self._random.gauss(0.0, self.fault.noise_std)
        if not isfinite(value):
            raise ValueError("sensor calculation produced a non-finite value")
        if self.fault.freeze:
            self._frozen = value
        return value
