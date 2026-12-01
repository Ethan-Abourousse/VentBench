"""SNMP client for virtual VentBench devices."""

from dataclasses import dataclass
from math import isfinite
from time import monotonic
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

from ventbench.communication.schema import (
    Snapshot,
    SnapshotAdapter,
    VirtualVentilatorAdapter,
)


class SnmpError(RuntimeError):
    """SNMP communication or response error."""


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


class StaleMeasurementError(SnmpError):
    """Device returned the same quantized simulation timestamp for too long."""


@dataclass(frozen=True)
class AcquiredMeasurement:
    """A device snapshot with local monotonic acquisition time."""

    snapshot: Snapshot
    acquired_at_s: float
    device_name: str


class VentilatorDevice(Protocol):
    """Common acquisition interface for virtual ventilator devices."""

    device_name: str

    async def acquire(self) -> AcquiredMeasurement:
        """Acquire one validated snapshot or raise an explicit communication error."""
        ...


class SnmpVentilatorDevice:
    """Stateful, loopback-only device client with non-advancing-time detection."""

    def __init__(
        self,
        port: int,
        adapter: SnapshotAdapter | None = None,
        timeout: float = 0.2,
        retries: int = 0,
        stale_after_s: float = 1.0,
    ) -> None:
        if not isfinite(stale_after_s) or stale_after_s <= 0:
            raise ValueError("stale_after_s must be finite and positive")
        self.adapter = adapter or VirtualVentilatorAdapter()
        self.device_name = self.adapter.model_name
        self.port = port
        self.timeout = timeout
        self.retries = retries
        self.stale_after_s = stale_after_s
        self._last_source_time: float | None = None
        self._last_progress_at: float | None = None

    async def acquire(self) -> AcquiredMeasurement:
        """Read a sample and reject it once the source timestamp stops advancing."""
        now = monotonic()
        snapshot = await read_snapshot(
            self.port, self.timeout, self.retries, self.adapter
        )
        if self._last_source_time is None or snapshot.time_s > self._last_source_time:
            self._last_progress_at = now
        elif snapshot.time_s < self._last_source_time:
            self._last_progress_at = now
        elif self._last_progress_at is not None and now - self._last_progress_at > self.stale_after_s:
            raise StaleMeasurementError(
                f"{self.device_name} simulation time has not advanced for "
                f"{now - self._last_progress_at:.3f}s"
            )
        self._last_source_time = snapshot.time_s
        return AcquiredMeasurement(snapshot, now, self.device_name)
