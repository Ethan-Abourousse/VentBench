"""Synthetic respiratory mechanics and breathing-pattern profiles."""

from dataclasses import dataclass, replace
from math import isfinite
from pathlib import Path
from typing import Any

import yaml

from ventbench.simulation import Scenario, _number


@dataclass(frozen=True)
class RespiratoryProfile:
    """Synthetic lung mechanics and timing, not a patient category."""

    name: str
    resistance_cm_h2o_s_l: float
    compliance_l_per_cm_h2o: float
    cycle_s: float
    inspiration_s: float
    description: str

    def __post_init__(self) -> None:
        if not self.name or not self.description:
            raise ValueError("profile name and description must be nonempty")
        for field in (
            "resistance_cm_h2o_s_l",
            "compliance_l_per_cm_h2o",
            "cycle_s",
            "inspiration_s",
        ):
            value = getattr(self, field)
            if not isfinite(value) or value <= 0:
                raise ValueError(f"{field} must be finite and positive")
        if self.inspiration_s >= self.cycle_s:
            raise ValueError("profile inspiration_s must be shorter than cycle_s")


def load_profiles(path: Path) -> dict[str, RespiratoryProfile]:
    """Load explicitly named, synthetic profiles from YAML."""
    with path.open(encoding="utf-8") as file:
        data: Any = yaml.safe_load(file)
    if not isinstance(data, dict) or not data:
        raise ValueError("profile file must be a nonempty mapping")
    profiles = {}
    required = {
        "resistance_cm_h2o_s_l", "compliance_l_per_cm_h2o",
        "cycle_s", "inspiration_s", "description",
    }
    for name, values in data.items():
        if not isinstance(name, str) or not name or not isinstance(values, dict) or set(values) != required:
            raise ValueError(f"invalid respiratory profile: {name}")
        profiles[name] = RespiratoryProfile(
            name,
            _number(values["resistance_cm_h2o_s_l"], f"{name}.resistance"),
            _number(values["compliance_l_per_cm_h2o"], f"{name}.compliance"),
            _number(values["cycle_s"], f"{name}.cycle"),
            _number(values["inspiration_s"], f"{name}.inspiration"),
            values["description"] if isinstance(values["description"], str) else "",
        )
    return profiles


def apply_profile(scenario: Scenario, profile: RespiratoryProfile) -> Scenario:
    """Return a scenario with synthetic mechanics and pattern from a profile."""
    return replace(
        scenario,
        lung=replace(
            scenario.lung,
            resistance=profile.resistance_cm_h2o_s_l,
            compliance=profile.compliance_l_per_cm_h2o,
        ),
        cycle=profile.cycle_s,
        inspiration=profile.inspiration_s,
    )
