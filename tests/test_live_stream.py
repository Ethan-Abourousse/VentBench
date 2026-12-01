"""Live simulation sample publication tests."""

import asyncio
from dataclasses import replace
from pathlib import Path

from ventbench.communication.live import stream_simulation
from ventbench.communication.schema import Snapshot
from ventbench.fault_injection.faults import FaultConfig
from ventbench.simulation import load_scenario


ROOT = Path(__file__).resolve().parents[1]


class RecordingAgent:
    def __init__(self) -> None:
        self.snapshots: list[Snapshot] = []
        self.loss_changes: list[bool] = []

    def update(self, snapshot: Snapshot) -> None:
        self.snapshots.append(snapshot)

    def set_communication_loss(self, enabled: bool) -> None:
        self.loss_changes.append(enabled)


def test_stream_publishes_final_sample_and_brackets_communication_loss() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    scenario = replace(
        scenario,
        duration=0.1,
        faults=FaultConfig(start_s=0.02, end_s=0.05, communication_loss=True),
    )
    agent = RecordingAgent()
    result = asyncio.run(stream_simulation(scenario, agent, step_period_s=0.0001, publish_every=4))

    assert result.samples_generated == 10
    assert result.samples_published == 4
    assert len(agent.snapshots) == 4
    assert agent.snapshots[-1].time_s == 0.1
    assert agent.loss_changes == [True, False]
