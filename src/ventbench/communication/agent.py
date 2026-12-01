"""Read-only SNMPv2c agent exposing an explicit simulation snapshot."""

import asyncio
import logging
import socket

from pysnmp.carrier.asyncio.dgram import udp
from pysnmp.carrier.base import AbstractTransportAddress
from pysnmp.entity import config, engine
from pysnmp.entity.rfc3413 import cmdrsp, context
from pysnmp.proto.api import v2c

from ventbench.communication.schema import (
    ROOT_OID,
    Snapshot,
    SnapshotAdapter,
    VirtualVentilatorAdapter,
)

logger = logging.getLogger(__name__)


class VirtualAgent:
    """An asyncio SNMP agent bound exclusively to IPv4 loopback."""

    def __init__(
        self, snapshot: Snapshot, adapter: SnapshotAdapter | None = None
    ) -> None:
        self.adapter = adapter or VirtualVentilatorAdapter()
        self._values = self.adapter.encode(snapshot)
        self._engine: engine.SnmpEngine | None = None
        self._port: int | None = None
        self._responders: list[object] = []
        self._communication_lost = False

    @property
    def port(self) -> int:
        """Return the bound UDP port after startup."""
        if self._port is None:
            raise RuntimeError("SNMP agent is not running")
        return self._port

    def update(self, snapshot: Snapshot) -> None:
        """Replace all fields on the agent's event loop; callers control virtual time."""
        self._values = self.adapter.encode(snapshot)

    def set_communication_loss(self, enabled: bool) -> None:
        """Enable or disable deliberate packet loss on the agent's event loop."""
        if not isinstance(enabled, bool):
            raise ValueError("communication loss must be a boolean")
        self._communication_lost = enabled
        logger.warning("Simulated SNMP communication loss %s", "enabled" if enabled else "disabled")

    async def start(self, port: int = 1161) -> None:
        """Bind and start the agent, or raise on a bind/configuration error."""
        if self._engine is not None:
            raise RuntimeError("SNMP agent is already running")
        if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
            raise ValueError("port must be an integer between 0 and 65535")
        snmp_engine = engine.SnmpEngine()
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        protocol: udp.UdpTransport | None = None
        try:
            sock.bind(("127.0.0.1", port))
            bound_port = sock.getsockname()[1]
            sock.setblocking(False)
            agent = self

            class FaultTransport(udp.UdpTransport):
                def datagram_received(self, datagram: bytes, transportAddress: AbstractTransportAddress) -> None:
                    if not agent._communication_lost:
                        super().datagram_received(datagram, transportAddress)

            protocol = FaultTransport()
            await asyncio.get_running_loop().create_datagram_endpoint(lambda: protocol, sock=sock)
            config.add_transport(snmp_engine, udp.DOMAIN_NAME, protocol)
            config.add_v1_system(snmp_engine, "ventbench-local", "public")
            config.add_vacm_user(snmp_engine, 2, "ventbench-local", "noAuthNoPriv", ROOT_OID)
            snmp_context = context.SnmpContext(snmp_engine)
            builder = snmp_context.get_mib_instrum().get_mib_builder()
            MibScalar, MibScalarInstance = builder.import_symbols(
                "SNMPv2-SMI", "MibScalar", "MibScalarInstance"
            )
            class SnapshotInstance(MibScalarInstance):
                def __init__(self, oid: tuple[int, ...], index: int) -> None:
                    super().__init__(oid, (0,), v2c.Integer32(0))
                    self.index = index

                def getValue(self, name: object, **context: object) -> object:
                    return self.getSyntax().clone(agent._values[self.index])

            for index, scalar in enumerate(self.adapter.scalars):
                oid = scalar.oid[:-1]
                builder.export_symbols(
                    "__VENTBENCH-MIB",
                    **{
                        f"scalar{index}": MibScalar(oid, v2c.Integer32()).setMaxAccess("read-only"),
                        f"instance{index}": SnapshotInstance(oid, index),
                    },
                )
            self._responders = [cmdrsp.GetCommandResponder(snmp_engine, snmp_context)]
            self._engine = snmp_engine
            self._port = bound_port
        finally:
            if self._engine is None:
                snmp_engine.close_dispatcher()
                if protocol is not None:
                    protocol.close_transport()
                sock.close()

    def close(self) -> None:
        """Release the socket and PySNMP dispatcher; safe to call twice."""
        if self._engine is not None:
            self._engine.close_dispatcher()
            self._engine = None
            self._responders.clear()
            self._port = None
