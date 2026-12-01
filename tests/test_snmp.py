"""Loopback SNMP integration tests using real UDP packets."""

import asyncio
import json
import os
import socket
import sys
import time
from dataclasses import replace
from pathlib import Path

import pytest
from pysnmp.hlapi.v3arch.asyncio import (
    CommunityData,
    ContextData,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    get_cmd,
    set_cmd,
)
from pysnmp.proto.rfc1902 import Integer32

from ventbench.communication.agent import VirtualAgent
from ventbench.communication.client import SnmpError, read_snapshot
from ventbench.communication.schema import ROOT_OID, Scalar, Snapshot, VirtualVentilatorAdapter
from ventbench.simulation import load_scenario, run

ROOT = Path(__file__).resolve().parents[1]


def test_loopback_returns_simulation_snapshot_and_updates() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    samples = run(scenario)
    initial = Snapshot.from_simulation(samples[149], scenario)
    later = Snapshot.from_simulation(samples[150], scenario)

    async def exercise() -> None:
        agent = VirtualAgent(initial)
        await agent.start(0)
        try:
            received = await read_snapshot(agent.port, timeout=0.3)
            assert received.phase == "inspiration"
            assert received.pressure_cm_h2o == pytest.approx(initial.pressure_cm_h2o, abs=0.0005)
            assert received.flow_l_s == pytest.approx(initial.flow_l_s, abs=0.0005)
            assert received.volume_l == pytest.approx(initial.volume_l, abs=0.0005)
            assert received.setpoint_cm_h2o == pytest.approx(initial.setpoint_cm_h2o)
            assert received.resistance == scenario.lung.resistance
            assert received.compliance == scenario.lung.compliance
            agent.update(later)
            received = await read_snapshot(agent.port, timeout=0.3)
            assert received.phase == "expiration"
            assert received.flow_l_s == pytest.approx(later.flow_l_s, abs=0.0005)
            assert received.time_s == pytest.approx(later.time_s)
        finally:
            agent.close()
            agent.close()

    asyncio.run(exercise())


def test_unavailable_endpoint_times_out() -> None:
    async def exercise() -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            started = time.monotonic()
            with pytest.raises(SnmpError, match="communication error"):
                await read_snapshot(port, timeout=0.15, retries=0)
            assert time.monotonic() - started < 3.0

    asyncio.run(exercise())


def test_injected_communication_loss_and_recovery() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    snapshot = Snapshot.from_simulation(run(scenario)[0], scenario)

    async def exercise() -> None:
        agent = VirtualAgent(snapshot)
        await agent.start(0)
        try:
            assert (await read_snapshot(agent.port, timeout=0.3)).phase == "inspiration"
            agent.set_communication_loss(True)
            with pytest.raises(SnmpError, match="communication error"):
                await read_snapshot(agent.port, timeout=0.15)
            agent.set_communication_loss(False)
            assert (await read_snapshot(agent.port, timeout=0.3)).phase == "inspiration"
        finally:
            agent.close()

    asyncio.run(exercise())


def test_missing_oid_is_a_protocol_error() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    snapshot = Snapshot.from_simulation(run(scenario)[0], scenario)

    class UnknownAdapter:
        scalars = (Scalar("missing", (1, 3, 6, 1, 3, 9999, 1, 42, 0), 1),)

        def decode(self, values: tuple[int, ...]) -> Snapshot:
            raise AssertionError("Missing OID must not be decoded")

    async def exercise() -> None:
        agent = VirtualAgent(snapshot)
        await agent.start(0)
        try:
            with pytest.raises(SnmpError, match="not available"):
                await read_snapshot(agent.port, timeout=0.3, adapter=UnknownAdapter())
        finally:
            agent.close()

    asyncio.run(exercise())


def test_snapshot_validation_and_port_collision() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    snapshot = Snapshot.from_simulation(run(scenario)[0], scenario)
    with pytest.raises(ValueError, match="Unknown breathing phase"):
        VirtualAgent(replace(snapshot, phase="unknown"))
    with pytest.raises(ValueError, match="Integer32"):
        VirtualVentilatorAdapter.encode(replace(snapshot, volume_l=1e10))

    async def exercise() -> None:
        first = VirtualAgent(snapshot)
        second = VirtualAgent(snapshot)
        await first.start(0)
        try:
            with pytest.raises(ValueError, match="Integer32"):
                first.update(replace(snapshot, volume_l=1e10))
            with pytest.raises(OSError):
                await second.start(first.port)
            received = await read_snapshot(first.port, timeout=0.3)
            assert received.phase == "inspiration"
            assert received.volume_l == pytest.approx(snapshot.volume_l, abs=0.0005)
        finally:
            first.close()
            second.close()

    asyncio.run(exercise())


def test_wrong_community_and_set_do_not_modify_the_snapshot() -> None:
    scenario = load_scenario(ROOT / "scenarios" / "nominal.yaml")
    snapshot = Snapshot.from_simulation(run(scenario)[149], scenario)

    async def exercise() -> None:
        agent = VirtualAgent(snapshot)
        await agent.start(0)
        engine = SnmpEngine()
        try:
            target = await UdpTransportTarget.create(
                ("127.0.0.1", agent.port), timeout=0.15, retries=0
            )
            oid = ObjectIdentity(ROOT_OID + (2, 0))
            error, status, _, _ = await get_cmd(
                engine, CommunityData("wrong-community", mpModel=1), target,
                ContextData(), ObjectType(oid), lookupMib=False,
            )
            assert error or status
            error, status, _, _ = await set_cmd(
                engine, CommunityData("public", mpModel=1), target, ContextData(),
                ObjectType(ObjectIdentity(ROOT_OID + (2, 0)), Integer32(1234)),
                lookupMib=False,
            )
            assert error or status
            received = await read_snapshot(agent.port, timeout=0.3)
            assert received.pressure_cm_h2o == pytest.approx(snapshot.pressure_cm_h2o, abs=0.0005)
        finally:
            engine.close_dispatcher()
            agent.close()

    asyncio.run(exercise())


def test_agent_and_client_run_in_separate_processes() -> None:
    async def exercise() -> None:
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            filter(None, (str(ROOT / "src"), env.get("PYTHONPATH", "")))
        )
        agent = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "ventbench.communication", "serve",
            str(ROOT / "scenarios" / "nominal.yaml"), "--port", "0", "--sample-index", "149",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env,
        )
        try:
            assert agent.stdout is not None
            line = await asyncio.wait_for(agent.stdout.readline(), timeout=5)
            assert line.startswith(b"SNMPv2c agent on 127.0.0.1:")
            port = int(line.decode().split(":")[1].split(";")[0])
            client = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "ventbench.communication", "read", "--port", str(port),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env,
            )
            stdout, stderr = await asyncio.wait_for(client.communicate(), timeout=5)
            assert client.returncode == 0, stderr.decode()
            result = json.loads(stdout)
            assert result["phase"] == "inspiration"
            assert result["time_s"] == 1.5
            assert result["pressure_cm_h2o"] == pytest.approx(14.117, abs=0.01)
        finally:
            if agent.returncode is None:
                agent.terminate()
            await asyncio.wait_for(agent.communicate(), timeout=5)

    asyncio.run(exercise())
