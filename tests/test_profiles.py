"""Synthetic respiratory profile configuration tests."""

from pathlib import Path

from ventbench.models.profiles import apply_profile, load_profiles
from ventbench.simulation import load_scenario


ROOT = Path(__file__).resolve().parents[1]


def test_profiles_configure_distinct_mechanics_and_breathing_patterns() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    profiles = load_profiles(ROOT / "config" / "respiratory-profiles.yaml")
    assert {"nominal", "stiff_slow", "resistive_fast", "compliant_slow"} == set(profiles)
    assert all("synthetic" in profile.description.lower() for profile in profiles.values())

    stiff = apply_profile(scenario, profiles["stiff_slow"])
    fast = apply_profile(scenario, profiles["resistive_fast"])
    assert (stiff.lung.resistance, stiff.lung.compliance) == (18.0, 0.025)
    assert (stiff.cycle, stiff.inspiration) == (5.0, 2.0)
    assert (fast.lung.resistance, fast.lung.compliance) == (24.0, 0.07)
    assert (fast.cycle, fast.inspiration) == (3.0, 1.0)
