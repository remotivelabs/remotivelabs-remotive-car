"""
UDS over ISO-TP, straight on a SocketCAN interface: for tests that talk diagnostics to an ECU on a CAN bus that the
tester is on itself, rather than through the broker. The ECU's addressing is passed in as a UdsTarget, and the
tester's interface on the ECU's bus as can_channel. uds_target() reads the addressing from the ECU's diagnostic frames
in the signal database, through the broker.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import can
import isotp
import udsoncan
import udsoncan.configs
import udsoncan.connections
from remotivelabs.broker import BrokerClient, FrameName, NamespaceName
from udsoncan.client import Client


@dataclass(frozen=True)
class UdsTarget:
    """
    How to reach an ECU's UDS server with normal 11-bit addressing: the CAN ids the tester sends requests on and the
    ECU responds on, and the byte to pad frames to 8 bytes with, for an ECU that only takes full frames (None: no
    padding).
    """

    request_id: int
    response_id: int
    tx_padding: int | None = None

    def __str__(self) -> str:
        return f"request 0x{self.request_id:X}, response 0x{self.response_id:X}"


async def uds_target(
    broker_client: BrokerClient,
    namespace: NamespaceName,
    request_frame: FrameName,
    response_frame: FrameName,
    tx_padding: int | None = None,
) -> UdsTarget:
    """
    The UdsTarget of an ECU whose diagnostic frames are in the signal database: the CAN ids of request_frame and
    response_frame in namespace, as the broker has them.
    """
    request = await broker_client.get_frame_info(request_frame, namespace)
    response = await broker_client.get_frame_info(response_frame, namespace)
    missing = [name for name, info in ((request_frame, request), (response_frame, response)) if info is None]
    if request is None or response is None:
        raise LookupError(f"no frame {' or '.join(missing)} in namespace {namespace}")
    return UdsTarget(request_id=request.id, response_id=response.id, tx_padding=tx_padding)


class RawCodec(udsoncan.DidCodec):
    """Hands a data identifier's value over as the bytes the ECU sent."""

    def encode(self, *args: object, **kwargs: object) -> bytes:
        raise NotImplementedError("RawCodec only decodes")

    def decode(self, string_bin: bytes) -> bytes:
        return string_bin

    def __len__(self) -> int:
        raise udsoncan.DidCodec.ReadAllRemainingData


@contextmanager
def uds_client(can_channel: str, target: UdsTarget, request_timeout: float = 2.0, data_identifiers: Iterable[int] = ()) -> Iterator[Client]:
    """
    A UDS client for the ECU that target addresses, on the given SocketCAN interface, with classic CAN frames. The data
    identifiers listed are read as raw bytes.
    """
    address = isotp.Address(isotp.AddressingMode.Normal_11bits, txid=target.request_id, rxid=target.response_id)
    params = {} if target.tx_padding is None else {"tx_padding": target.tx_padding}
    bus = can.Bus(channel=can_channel, interface="socketcan")
    notifier = can.Notifier(bus, [])
    try:
        stack = isotp.NotifierBasedCanStack(bus=bus, notifier=notifier, address=address, params=params)
        config = udsoncan.configs.default_client_config.copy()
        config["data_identifiers"] = {did: RawCodec for did in data_identifiers}
        with Client(udsoncan.connections.PythonIsoTpConnection(stack), config=config, request_timeout=request_timeout) as client:
            yield client
    finally:
        notifier.stop()
        bus.shutdown()
