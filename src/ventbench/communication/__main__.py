"""Run the virtual SNMP agent or request a snapshot."""

import argparse
import asyncio
import json
from dataclasses import asdict
from pathlib import Path

from ventbench.communication.agent import VirtualAgent
from ventbench.communication.client import read_snapshot
from ventbench.communication.schema import Snapshot
from ventbench.simulation import load_scenario, run


async def serve(scenario_path: Path, sample_index: int, port: int, drop_requests: bool = False) -> None:
    """Expose one fixed simulated sample until interrupted."""
    scenario = load_scenario(scenario_path)
    samples = run(scenario)
    if not 0 <= sample_index < len(samples):
        raise ValueError(f"sample index must be between 0 and {len(samples) - 1}")
    agent = VirtualAgent(Snapshot.from_simulation(samples[sample_index], scenario))
    await agent.start(port)
    try:
        if drop_requests:
            agent.set_communication_loss(True)
        print(f"SNMPv2c agent on 127.0.0.1:{agent.port}; sample {sample_index}", flush=True)
        await asyncio.Event().wait()
    finally:
        agent.close()


def main() -> None:
    """Parse the loopback-only agent and client commands."""
    parser = argparse.ArgumentParser(description="Educational loopback SNMP demo.")
    commands = parser.add_subparsers(dest="command", required=True)
    agent_parser = commands.add_parser("serve", help="Serve a fixed simulation snapshot")
    agent_parser.add_argument("scenario", type=Path)
    agent_parser.add_argument("--sample-index", type=int, default=0)
    agent_parser.add_argument("--port", type=int, default=1161)
    agent_parser.add_argument("--drop-requests", action="store_true", help="Simulate total communication loss")
    client_parser = commands.add_parser("read", help="Read a snapshot over SNMP")
    client_parser.add_argument("--port", type=int, default=1161)
    client_parser.add_argument("--timeout", type=float, default=1.0)
    client_parser.add_argument("--retries", type=int, default=0)
    args = parser.parse_args()
    if args.command == "serve":
        try:
            asyncio.run(serve(args.scenario, args.sample_index, args.port, args.drop_requests))
        except KeyboardInterrupt:
            print("\nSNMP agent stopped.")
    else:
        snapshot = asyncio.run(read_snapshot(args.port, args.timeout, args.retries))
        print(json.dumps(asdict(snapshot), indent=2))


if __name__ == "__main__":
    main()
