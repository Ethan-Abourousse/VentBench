"""SNMP mapping for one virtual ventilator model."""

from dataclasses import dataclass
from math import isfinite
from typing import Protocol

from ventbench.simulation import Sample, Scenario

# Unregistered experimental subtree; never use as a real enterprise identifier.
ROOT_OID = (1, 3, 6, 1, 3, 9999, 1)


@dataclass(frozen=True)
class Scalar:
    """A model-specific scalar instance and its integer scaling factor."""

    name: str
    oid: tuple[int, ...]
    scale: int


@dataclass(frozen=True)
class Snapshot:
    """A fixed simulation sample and its associated lung parameters."""

    time_s: float
    pressure_cm_h2o: float
    flow_l_s: float
    volume_l: float
    setpoint_cm_h2o: float
    phase: str
    resistance: float
    compliance: float
    peep: float

    @classmethod
    def from_simulation(cls, sample: Sample, scenario: Scenario) -> "Snapshot":
        """Create a snapshot from actual simulation output."""
        return cls(
            sample.time_s, sample.measured_pressure_cm_h2o, sample.measured_flow_l_s,
            sample.measured_volume_l, sample.setpoint_cm_h2o, sample.phase,
            sample.resistance_cm_h2o_s_l, sample.compliance_l_per_cm_h2o, scenario.lung.peep,
        )

    @classmethod
    def initial(cls, scenario: Scenario) -> "Snapshot":
        """Create a valid resting snapshot before the first live sample."""
        lung = scenario.faulted_lung() if scenario.faults.start_s == 0 else scenario.lung
        phase = "inspiration"
        return cls(
            0.0, scenario.lung.peep, 0.0, 0.0, scenario.target, phase,
            lung.resistance, lung.compliance, scenario.lung.peep,
        )


class SnapshotAdapter(Protocol):
    """Common model-specific representation for an SNMP virtual device."""

    model_name: str
    scalars: tuple[Scalar, ...]

    @classmethod
    def encode(cls, snapshot: Snapshot) -> tuple[int, ...]:
        """Scale a common snapshot into this device's scalar representation."""
        ...

    @classmethod
    def decode(cls, values: tuple[int, ...]) -> Snapshot:
        """Convert wire values to a common snapshot."""
        ...


class IntegerSnapshotAdapter:
    """Base mapping for integer-scaled read-only scalar snapshots."""

    model_name = "integer-snapshot"
    scalars: tuple[Scalar, ...] = ()

    @classmethod
    def encode(cls, snapshot: Snapshot) -> tuple[int, ...]:
        """Scale values into SNMP Integer32 with explicit range checks."""
        result = []
        for scalar in cls.scalars:
            value = getattr(snapshot, scalar.name)
            if scalar.name == "phase":
                if value not in ("inspiration", "expiration"):
                    raise ValueError(f"Unknown breathing phase: {value}")
                encoded = 1 if value == "inspiration" else 2
            else:
                if not isinstance(value, (int, float)) or not isfinite(value):
                    raise ValueError(f"{scalar.name} must be finite")
                scaled = value * scalar.scale
                if not isfinite(scaled):
                    raise ValueError(f"{scalar.name} exceeds SNMP Integer32 range")
                encoded = round(scaled)
            if not -(2**31) <= encoded < 2**31:
                raise ValueError(f"{scalar.name} exceeds SNMP Integer32 range")
            result.append(encoded)
        return tuple(result)

    @classmethod
    def decode(cls, values: tuple[int, ...]) -> Snapshot:
        """Decode a complete, validated response from this model."""
        if len(values) != len(cls.scalars):
            raise ValueError("Incomplete SNMP response")
        decoded: dict[str, float | str] = {}
        for scalar, value in zip(cls.scalars, values):
            if scalar.name == "phase":
                if value not in (1, 2):
                    raise ValueError(f"Unknown SNMP breathing phase: {value}")
                decoded[scalar.name] = "inspiration" if value == 1 else "expiration"
            else:
                decoded[scalar.name] = value / scalar.scale
        return Snapshot(
            time_s=float(decoded["time_s"]),
            pressure_cm_h2o=float(decoded["pressure_cm_h2o"]),
            flow_l_s=float(decoded["flow_l_s"]),
            volume_l=float(decoded["volume_l"]),
            setpoint_cm_h2o=float(decoded["setpoint_cm_h2o"]),
            phase=str(decoded["phase"]),
            resistance=float(decoded["resistance"]),
            compliance=float(decoded["compliance"]),
            peep=float(decoded["peep"]),
        )


class VirtualVentilatorAdapter(IntegerSnapshotAdapter):
    """Nine-scalar experimental profile, with pressure and flow at 0.001 units."""

    model_name = "ventbench-standard"
    scalars = (
        Scalar("time_s", ROOT_OID + (1, 0), 1000),
        Scalar("pressure_cm_h2o", ROOT_OID + (2, 0), 1000),
        Scalar("flow_l_s", ROOT_OID + (3, 0), 1000),
        Scalar("volume_l", ROOT_OID + (4, 0), 1000),
        Scalar("setpoint_cm_h2o", ROOT_OID + (5, 0), 1000),
        Scalar("phase", ROOT_OID + (6, 0), 1),
        Scalar("resistance", ROOT_OID + (7, 0), 1000),
        Scalar("compliance", ROOT_OID + (8, 0), 1000000),
        Scalar("peep", ROOT_OID + (9, 0), 1000),
    )


class CompactVentilatorAdapter(IntegerSnapshotAdapter):
    """Alternate experimental OIDs and per-signal integer resolution."""

    model_name = "ventbench-compact"
    scalars = (
        Scalar("phase", ROOT_OID + (2, 1, 0), 1),
        Scalar("pressure_cm_h2o", ROOT_OID + (2, 2, 0), 100),
        Scalar("flow_l_s", ROOT_OID + (2, 3, 0), 10000),
        Scalar("volume_l", ROOT_OID + (2, 4, 0), 10000),
        Scalar("time_s", ROOT_OID + (2, 5, 0), 100),
        Scalar("setpoint_cm_h2o", ROOT_OID + (2, 6, 0), 100),
        Scalar("peep", ROOT_OID + (2, 7, 0), 100),
        Scalar("resistance", ROOT_OID + (2, 8, 0), 100),
        Scalar("compliance", ROOT_OID + (2, 9, 0), 10000),
    )


ADAPTERS: dict[str, type[IntegerSnapshotAdapter]] = {
    VirtualVentilatorAdapter.model_name: VirtualVentilatorAdapter,
    CompactVentilatorAdapter.model_name: CompactVentilatorAdapter,
}


def create_adapter(model_name: str) -> SnapshotAdapter:
    """Create one of the known simulated adapters; reject unknown devices."""
    try:
        return ADAPTERS[model_name]()
    except KeyError as exc:
        raise ValueError(f"Unknown virtual device adapter: {model_name}") from exc
