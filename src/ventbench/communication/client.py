"""SNMP client for virtual VentBench devices."""

from math import isfinite
from typing import Protocol

from pysnmp.hlapi.v3arch.asyncio import (
    CommunityData,
    ContextData,
    ObjectIdentity,
    ObjectType,
    SnmpEngine,
    UdpTransportTarget,
    get_cmd,
)
from pysnmp.proto import rfc1902, rfc1905

from ventbench.communication.schema import Scalar, Snapshot, VirtualVentilatorAdapter


class SnmpError(RuntimeError):
    """SNMP communication or response error."""


class SnapshotAdapter(Protocol):
    """Model-specific mapping kept separate from network transport."""

    scalars: tuple[Scalar, ...]

    def decode(self, values: tuple[int, ...]) -> Snapshot:
        """Convert wire values to a common snapshot."""
        ...


async def read_snapshot(
    port: int = 1161,
    timeout: float = 1.0,
    retries: int = 0,
    adapter: SnapshotAdapter = VirtualVentilatorAdapter(),
) -> Snapshot:
    """Read one coherent snapshot via SNMPv2c on IPv4 loopback."""
    if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
        raise ValueError("port must be an integer between 1 and 65535")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be finite and positive")
    if isinstance(retries, bool) or not isinstance(retries, int) or retries < 0:
        raise ValueError("retries must be a nonnegative integer")
    if not adapter.scalars:
        raise ValueError("adapter must define at least one scalar")
    snmp_engine = SnmpEngine()
    try:
        target = await UdpTransportTarget.create(
            ("127.0.0.1", port), timeout=timeout, retries=retries
        )
        indication, status, index, bindings = await get_cmd(
            snmp_engine, CommunityData("public", mpModel=1), target, ContextData(),
            *(ObjectType(ObjectIdentity(scalar.oid)) for scalar in adapter.scalars),
            lookupMib=False,
        )
        if indication:
            raise SnmpError(f"SNMP communication error: {indication}")
        if status:
            raise SnmpError(f"SNMP response error at index {index}: {status}")
        if len(bindings) != len(adapter.scalars):
            raise SnmpError("Incomplete SNMP response")
        values = []
        for scalar, (oid, value) in zip(adapter.scalars, bindings):
            if tuple(oid) != scalar.oid:
                raise SnmpError(f"Unexpected OID in response for {scalar.name}: {oid}")
            if isinstance(value, (rfc1905.NoSuchObject, rfc1905.NoSuchInstance, rfc1905.EndOfMibView)):
                raise SnmpError(f"SNMP object not available: {scalar.name} ({oid})")
            if not isinstance(value, rfc1902.Integer32):
                raise SnmpError(f"Unexpected SNMP type for {scalar.name}: {type(value).__name__}")
            values.append(int(value))
        try:
            return adapter.decode(tuple(values))
        except ValueError as exc:
            raise SnmpError(f"Invalid SNMP data: {exc}") from exc
    finally:
        snmp_engine.close_dispatcher()
