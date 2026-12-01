"""Run the virtual SNMP agent or request a snapshot."""

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path

from ventbench.communication.agent import VirtualAgent
from ventbench.communication.client import read_snapshot
from ventbench.communication.live import stream_simulation
from ventbench.communication.schema import ADAPTERS, Snapshot, create_adapter
from ventbench.models.profiles import apply_profile, load_profiles
from ventbench.simulation import load_scenario, run


async def serve(
    scenario_path: Path,
    sample_index: int,
    port: int,
    drop_requests: bool = False,
    adapter_name: str = "ventbench-standard",
) -> None:
    """Expose one fixed simulated sample until interrupted."""
    scenario = load_scenario(scenario_path)
    samples = run(scenario)
    if not 0 <= sample_index < len(samples):
        raise ValueError(f"sample index must be between 0 and {len(samples) - 1}")
    agent = VirtualAgent(
        Snapshot.from_simulation(samples[sample_index], scenario),
        create_adapter(adapter_name),
    )
    await agent.start(port)
    try:
        if drop_requests:
            agent.set_communication_loss(True)
        print(f"SNMPv2c agent on 127.0.0.1:{agent.port}; sample {sample_index}", flush=True)
        await asyncio.Event().wait()
    finally:
        agent.close()


async def serve_live(
    scenario_path: Path,
    port: int,
    adapter_name: str,
    step_period_s: float | None,
    profiles_path: Path,
    profile_name: str | None,
) -> None:
    """Stream a simulation through a selectable local virtual device."""
    scenario = load_scenario(scenario_path)
    if profile_name:
        profiles = load_profiles(profiles_path)
        try:
            scenario = apply_profile(scenario, profiles[profile_name])
        except KeyError as exc:
            raise ValueError(f"Unknown synthetic respiratory profile: {profile_name}") from exc
    adapter = create_adapter(adapter_name)
    agent = VirtualAgent(Snapshot.initial(scenario), adapter)
    await agent.start(port)
    try:
        print(
            f"Live SNMPv2c agent on 127.0.0.1:{agent.port}; "
            f"device {adapter.model_name}",
            flush=True,
        )
        summary = await stream_simulation(scenario, agent, step_period_s=step_period_s)
        print(json.dumps({
            "samples_generated": summary.samples_generated,
            "samples_published": summary.samples_published,
            "elapsed_s": summary.ended_at_s - summary.started_at_s,
        }))
    finally:
        agent.close()


def main() -> None:
    """Parse fixed-snapshot, live-agent, and loopback-client commands."""
    parser = argparse.ArgumentParser(description="Educational loopback SNMP demo.")
    commands = parser.add_subparsers(dest="command", required=True)
    agent_parser = commands.add_parser("serve", help="Serve a fixed simulation snapshot")
    agent_parser.add_argument("scenario", type=Path)
    agent_parser.add_argument("--sample-index", type=int, default=0)
    agent_parser.add_argument("--port", type=int, default=1161)
    agent_parser.add_argument("--drop-requests", action="store_true", help="Simulate total communication loss")
    agent_parser.add_argument("--adapter", choices=tuple(ADAPTERS), default="ventbench-standard")
    live_parser = commands.add_parser("live", help="Stream live samples from a synthetic simulation")
    live_parser.add_argument("scenario", type=Path)
    live_parser.add_argument("--port", type=int, default=1161)
    live_parser.add_argument("--adapter", choices=("ventbench-standard", "ventbench-compact"), default="ventbench-standard")
    live_parser.add_argument("--step-period", type=float, help="Wall-clock seconds per simulation step")
    live_parser.add_argument("--profiles", type=Path, default=Path("config/respiratory-profiles.yaml"))
    live_parser.add_argument("--profile", help="Optional synthetic profile name from the profiles YAML")
    client_parser = commands.add_parser("read", help="Read a snapshot over SNMP")
    client_parser.add_argument("--port", type=int, default=1161)
    client_parser.add_argument("--timeout", type=float, default=1.0)
    client_parser.add_argument("--retries", type=int, default=0)
    client_parser.add_argument("--adapter", choices=tuple(ADAPTERS), default="ventbench-standard")
    args = parser.parse_args()
    if args.command == "serve":
        try:
            asyncio.run(serve(
                args.scenario,
                args.sample_index,
                args.port,
                args.drop_requests,
                args.adapter,
            ))
        except KeyboardInterrupt:
            print("\nSNMP agent stopped.")
    elif args.command == "live":
        try:
            asyncio.run(serve_live(
                args.scenario,
                args.port,
                args.adapter,
                args.step_period,
                args.profiles,
                args.profile,
            ))
        except KeyboardInterrupt:
            print("\nLive SNMP stream stopped.")
    else:
        snapshot = asyncio.run(read_snapshot(
            args.port,
            args.timeout,
            args.retries,
            create_adapter(args.adapter),
        ))
        print(json.dumps(asdict(snapshot), indent=2))


if __name__ == "__main__":
    main()
