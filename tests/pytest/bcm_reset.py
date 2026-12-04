"""
Resetting the BCM between tests.

The python and FMU models are reset with a RebootRequest on the control plane. The OpenBSW BCM has no control plane,
so it is reset the way a real ECU is: with a UDS ECU Reset (service 0x11, hard reset) over ISO-TP on DriverCan, see
uds.py. bcm_uds_target() is how to reach the BCM's UDS server.
"""

from __future__ import annotations

import asyncio
import time
from enum import Enum

from remotivelabs.broker import BrokerClient
from remotivelabs.topology.behavioral_model import RebootRequest
from remotivelabs.topology.control import ControlClient
from uds import UdsTarget, uds_client, uds_target
from udsoncan.exceptions import (
    InvalidResponseException,
    NegativeResponseException,
    TimeoutException,
    UnexpectedResponseException,
)
from udsoncan.services import ECUReset

# DriverCan as the topology's own broker namespace, which carries all of DriverCan's frames from
# platform/databases/driver_can.dbc.
DRIVER_CAN = "topology-DriverCan"

RESTART_TIMEOUT = 10.0


class BcmReset(str, Enum):
    """How to reset the BCM between tests, see the --bcm_reset pytest option."""

    CONTROL = "control"
    """A RebootRequest on the control plane, for the python and FMU models."""
    UDS = "uds"
    """A UDS ECU Reset on DriverCan, for the OpenBSW BCM."""

    def __str__(self) -> str:
        return self.value


async def bcm_uds_target(broker_client: BrokerClient) -> UdsTarget:
    """
    How to reach the BCM's UDS server: the tester sends requests on DiagReqBCM and the BCM responds on DiagRespBCM, over
    ISO-TP with frames padded to 8 bytes, as driver_can.dbc describes them.
    """
    return await uds_target(broker_client, DRIVER_CAN, "DiagReqBCM", "DiagRespBCM", tx_padding=0x00)


async def reset_bcm(broker_client: BrokerClient, mode: BcmReset, can_channel: str) -> None:
    """Reset the BCM the way mode says."""
    if mode is BcmReset.CONTROL:
        async with ControlClient(broker_client) as cc:
            await cc.send(target_ecu="BCM", request=RebootRequest(), timeout=1, retries=10)
    elif mode is BcmReset.UDS:
        target = await bcm_uds_target(broker_client)
        await asyncio.to_thread(uds_ecu_reset, can_channel, target)
    else:
        raise ValueError(f"unknown BCM reset mode: {mode}")


def uds_ecu_reset(can_channel: str, target: UdsTarget) -> None:
    """Hard reset the BCM and wait until it answers again."""
    with uds_client(can_channel, target) as client:
        try:
            client.ecu_reset(ECUReset.ResetType.hardReset)
        except TimeoutException:
            raise TimeoutError(
                f"The BCM did not answer a UDS ECU Reset on {can_channel} ({target}). Is the BCM running and the "
                "tester on DriverCan? Does the BCM still use the ids of DiagReqBCM and DiagRespBCM in driver_can.dbc?"
            ) from None

    # The BCM now restarts, which takes a fraction of a second. It stops answering diagnostic requests as soon as it
    # has acknowledged the reset, so poll TesterPresent until it is back. While it restarts, a request may also get a
    # negative response or a stray frame back, so retry on those too.
    deadline = time.monotonic() + RESTART_TIMEOUT
    with uds_client(can_channel, target, request_timeout=0.2) as client:
        while True:
            try:
                client.tester_present()
                return
            except (
                TimeoutException,
                NegativeResponseException,
                InvalidResponseException,
                UnexpectedResponseException,
            ) as e:
                if time.monotonic() > deadline:
                    raise TimeoutError(f"BCM did not come back after the ECU Reset, last error: {e}") from None
