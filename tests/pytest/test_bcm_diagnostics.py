"""
Diagnostic tests that read from the BCM over UDS.

Only the OpenBSW BCM speaks UDS, so these tests run with --bcm_reset=uds and are skipped otherwise.
"""

from __future__ import annotations

import re

from bcm_reset import BcmReset, bcm_uds_target
from remotivelabs.broker import BrokerClient
from uds import UdsTarget, uds_client

import pytest

SOFTWARE_VERSION = 0xF195  # DID: system supplier ECU software version


def require_uds(request: pytest.FixtureRequest) -> None:
    if request.config.getoption("bcm_reset") is not BcmReset.UDS:
        pytest.skip("the BCM does not speak UDS, run with --bcm_reset=uds")


@pytest.fixture()
def can_channel(request: pytest.FixtureRequest) -> str:
    require_uds(request)
    return str(request.config.getoption("can_channel"))


@pytest.fixture()
async def bcm_uds(request: pytest.FixtureRequest) -> UdsTarget:
    require_uds(request)
    async with BrokerClient(url=request.config.getoption("broker_url")) as broker_client:
        return await bcm_uds_target(broker_client)


def test_bcm_reports_its_software_version(can_channel: str, bcm_uds: UdsTarget):
    with uds_client(can_channel, bcm_uds, data_identifiers=[SOFTWARE_VERSION]) as client:
        response = client.read_data_by_identifier(SOFTWARE_VERSION)

    # The image build derives it from the BCM sources and the OpenBSW commit, see models/bcm/openbsw/Dockerfile.
    version = response.service_data.values[SOFTWARE_VERSION].decode("ascii")
    assert re.fullmatch(r"bcm-[0-9a-f]{8}\+openbsw-[0-9a-f]{8}", version), version
