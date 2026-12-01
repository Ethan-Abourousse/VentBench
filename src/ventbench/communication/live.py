"""Time-paced publishing of simulation measurements through a loopback agent."""

import asyncio
from dataclasses import dataclass
from math import isfinite
from time import monotonic
from typing import Protocol

from ventbench.communication.schema import Snapshot
from ventbench.simulation import Scenario, iter_samples


class LiveSnapshotAgent(Protocol):
    """Local agent methods needed by a virtual sample stream."""

    def update(self, snapshot: Snapshot) -> None:
        """Publish a complete measurement snapshot."""
        ...

    def set_communication_loss(self, enabled: bool) -> None:
        """Toggle local packet dropping."""
        ...


@dataclass(frozen=True)
class StreamSummary:
    """Timing and progress for one virtual simulation playback."""

    samples_generated: int
    samples_published: int
    started_at_s: float
    ended_at_s: float
    step_period_s: float


async def stream_simulation(
    scenario: Scenario,
    agent: LiveSnapshotAgent,
    step_period_s: float | None = None,
    publish_every: int = 1,
) -> StreamSummary:
    """Advance the virtual model and publish live samples on the asyncio loop.

    `step_period_s` is wall-clock pacing only; all physical calculations
    continue to use scenario.dt. Publication uses the final sample even when
    `publish_every` does not divide the total sample count.
    """
    period = scenario.dt if step_period_s is None else step_period_s
    if isinstance(period, bool) or not isinstance(period, (int, float)) or not isfinite(period) or period <= 0:
        raise ValueError("step_period_s must be finite and positive")
    if isinstance(publish_every, bool) or not isinstance(publish_every, int) or publish_every < 1:
        raise ValueError("publish_every must be a positive integer")
    loop = asyncio.get_running_loop()
    started = monotonic()
    deadline = loop.time()
    generated = 0
    published = 0
    loss_enabled = False
    last_sample = None
    try:
        for sample in iter_samples(scenario):
            last_sample = sample
            index = generated
            generated += 1
            loss_active = scenario.faults.communication_loss and (
                scenario.faults.start_s <= index * scenario.dt
                and (
                    scenario.faults.end_s is None
                    or index * scenario.dt < scenario.faults.end_s
                )
            )
            if loss_active != loss_enabled:
                agent.set_communication_loss(loss_active)
                loss_enabled = loss_active
            if index % publish_every == 0:
                agent.update(Snapshot.from_simulation(sample, scenario))
                published += 1
            deadline += period
            await asyncio.sleep(max(0.0, deadline - loop.time()))
        if last_sample is not None and (generated - 1) % publish_every:
            agent.update(Snapshot.from_simulation(last_sample, scenario))
            published += 1
    finally:
        if loss_enabled:
            agent.set_communication_loss(False)
    return StreamSummary(generated, published, started, monotonic(), period)
