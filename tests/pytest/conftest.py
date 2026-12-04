from __future__ import annotations

import os

from bcm_reset import BcmReset

import pytest


# pytest_addoption hook
def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--broker_url",
        action="store",
        default=os.environ.get("BROKER_URL", "http://127.0.0.1:50051"),
        type=str,
        help="Broker to run tests towards, e.g. http://127.0.0.1:50051.",
    )
    parser.addoption(
        "--android_device_host",
        action="store",
        default=os.environ.get("ANDROID_DEVICE_HOST", "localhost"),
        type=str,
        help="Host where the android device residies",
    )
    parser.addoption(
        "--android_performance_level",
        action="store",
        choices=["high", "low"],
        default="high",
        type=str,
        help="Performance level of the android device",
    )
    parser.addoption(
        "--bcm_reset",
        action="store",
        choices=list(BcmReset),
        default=BcmReset(os.environ.get("BCM_RESET", BcmReset.CONTROL.value)),
        type=BcmReset,
        help="How to reset the BCM between tests: 'control' sends a RebootRequest on the control plane "
        "(python and FMU models), 'uds' sends a UDS ECU Reset on DriverCan (OpenBSW).",
    )
    parser.addoption(
        "--can_channel",
        action="store",
        default=os.environ.get("CAN_CHANNEL", "drivercan"),
        type=str,
        help="SocketCAN interface on DriverCan for --bcm_reset=uds: the RemotiveBus interface in the topology, "
        "or a CAN adapter on the bus.",
    )
