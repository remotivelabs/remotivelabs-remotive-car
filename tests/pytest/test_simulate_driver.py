from __future__ import annotations

import asyncio
import logging
import time
from typing import AsyncIterator

import pytest_asyncio
from remotivelabs.broker import BrokerClient, RestbusSignalConfig
from remotivelabs.topology.control import ControlClient, ControlRequest
from remotivelabs.topology.testing.frames import capture_frames

import pytest

# The lights keep blinking once they are on and a blink period is at most 2 s (python BCM: 2 s, FMU BCM: 1 s),
# so a 5 s wait that starts after the action always covers an on phase, even on a busy machine.
BLINK_TIMEOUT = 5
BLINK_PERIOD = 2

# How many HazardLightButton frames (50 ms apart) the button is released for between two presses. The FMU BCM
# samples its inputs once per 50 ms step, so the release lasts long enough to be seen even if a step is late.
HAZARD_RELEASE_FRAMES = 10


@pytest_asyncio.fixture()
async def broker_client(request: pytest.FixtureRequest) -> AsyncIterator[BrokerClient]:
    url = request.config.getoption("broker_url")
    async with BrokerClient(url=url) as c:
        yield c
        # reset the state of SCCM after the test is done
        await c.restbus.update_signals(
            (
                "SCCM-DriverCan",
                [
                    RestbusSignalConfig.set(name="TurnStalk.TurnSignal", value=0),
                    RestbusSignalConfig.set(name="HazardLightButton.HazardLightButton", value=0),
                    RestbusSignalConfig.set(name="LightStalk.LightMode", value=0),
                    RestbusSignalConfig.set(name="LightStalk.HighBeam", value=0),
                ],
            )
        )


# @req COMP_REQ_BCM_TURN_LEFT: Turn Signal Left Activation
# @req COMP_REQ_FLCM_CONTROL: Front Light Control
# @req COMP_REQ_RLCM_CONTROL: Rear Light Control
@pytest.mark.asyncio
async def test_turn_left(broker_client: BrokerClient):
    # 1. turn left
    await broker_client.restbus.update_signals(
        (
            "SCCM-DriverCan",
            [
                RestbusSignalConfig.set(name="TurnStalk.TurnSignal", value=1),
            ],
        )
    )
    # 2. validate that FLCM and RLCM are blinking
    async with capture_frames((broker_client, "FLCM-BodyCan"), ["TurnLightControl"]) as cap:
        await cap.wait_for_frame(
            "TurnLightControl",
            {
                "TurnLightControl.LeftTurnLightRequest": 1,
                "TurnLightControl.RightTurnLightRequest": 0,
            },
            timeout=BLINK_TIMEOUT,
        )

    async with capture_frames((broker_client, "RLCM-BodyCan"), ["TurnLightControl"]) as cap:
        await cap.wait_for_frame(
            "TurnLightControl",
            {
                "TurnLightControl.LeftTurnLightRequest": 1,
                "TurnLightControl.RightTurnLightRequest": 0,
            },
            timeout=BLINK_TIMEOUT,
        )

    async with capture_frames((broker_client, "RL-RearLightLIN"), ["DEVMLIN01Fr01"]) as cap:
        await cap.wait_for_frame(
            "DEVMLIN01Fr01",
            {
                "DEVMLIN01Fr01.ReqRight": 0,
                "DEVMLIN01Fr01.ReqLeft": 1,
            },
            timeout=BLINK_TIMEOUT,
        )


# @req COMP_REQ_BCM_TURN_RIGHT: Turn Signal Right Activation
# @req COMP_REQ_FLCM_CONTROL: Front Light Control
# @req COMP_REQ_RLCM_CONTROL: Rear Light Control
@pytest.mark.asyncio
async def test_turn_right(broker_client: BrokerClient):
    # 1. turn right
    await broker_client.restbus.update_signals(
        (
            "SCCM-DriverCan",
            [
                RestbusSignalConfig.set(name="TurnStalk.TurnSignal", value=2),
            ],
        )
    )

    # 2. validate that FLCM and RLCM are blinking
    async with capture_frames((broker_client, "FLCM-BodyCan"), ["TurnLightControl"]) as cap:
        await cap.wait_for_frame(
            "TurnLightControl",
            {
                "TurnLightControl.LeftTurnLightRequest": 0,
                "TurnLightControl.RightTurnLightRequest": 1,
            },
            timeout=BLINK_TIMEOUT,
        )

    async with capture_frames((broker_client, "RLCM-BodyCan"), ["TurnLightControl"]) as cap:
        await cap.wait_for_frame(
            "TurnLightControl",
            {
                "TurnLightControl.LeftTurnLightRequest": 0,
                "TurnLightControl.RightTurnLightRequest": 1,
            },
            timeout=BLINK_TIMEOUT,
        )

    async with capture_frames((broker_client, "RL-RearLightLIN"), ["DEVMLIN01Fr01"]) as cap:
        await cap.wait_for_frame(
            "DEVMLIN01Fr01",
            {
                "DEVMLIN01Fr01.ReqRight": 1,
                "DEVMLIN01Fr01.ReqLeft": 0,
            },
            timeout=BLINK_TIMEOUT,
        )


async def press_hazard_button_again(broker_client: BrokerClient) -> None:
    """Release the hazard button, held since it was pressed, and press it again. Every press toggles the hazard lights."""
    await broker_client.restbus.update_signals(
        (
            "SCCM-DriverCan",
            [
                RestbusSignalConfig(name="HazardLightButton.HazardLightButton", loop=[1], initial=[0] * HAZARD_RELEASE_FRAMES),
            ],
        )
    )


async def turn_lights_stay_off(broker_client: BrokerClient) -> bool:
    """Whether the turn lights are off, and not merely in the off phase of blinking, once a press has had time to act."""
    # The press comes 0.5 s after `press_hazard_button_again` returns (the release), so after 2 s the lights it turns
    # off are off, with 1.5 s to spare on a busy machine, and no frame from before the press is read. A blinking
    # light is off for at most 1 s at a time (python BCM: 1 s, FMU BCM: 0.5 s) and TurnLightControl is sent every
    # 50 ms, so 2.5 s of frames without a light on means the lights are off, not between two blinks.
    await asyncio.sleep(2)
    async with capture_frames((broker_client, "FLCM-BodyCan"), ["TurnLightControl"]) as cap:
        end = time.monotonic() + BLINK_PERIOD + 0.5
        while time.monotonic() < end:
            # Raises if no frame comes: then nothing says whether the lights are on or off.
            frame = await cap.next(timeout=1)
            if frame.signals["TurnLightControl.LeftTurnLightRequest"] or frame.signals["TurnLightControl.RightTurnLightRequest"]:
                return False
    return True


# @req COMP_REQ_BCM_HAZARD: Hazard Light Signal Processing
# @req COMP_REQ_BCM_TURN_SM: Turn Signal State Machine
# @req COMP_REQ_FLCM_CONTROL: Front Light Control
@pytest.mark.asyncio
async def test_hazard(broker_client: BrokerClient):
    try:
        # 1. press the hazard button: the hazard lights blink
        await broker_client.restbus.update_signals(
            (
                "SCCM-DriverCan",
                [
                    RestbusSignalConfig.set(name="HazardLightButton.HazardLightButton", value=1),
                ],
            )
        )

        async with (
            capture_frames((broker_client, "FLCM-BodyCan"), ["TurnLightControl"]) as cap_flcm,
            capture_frames((broker_client, "RL-RearLightLIN"), ["DEVMLIN01Fr01"]) as cap_lin,
        ):
            await cap_flcm.wait_for_frame(
                "TurnLightControl",
                {
                    "TurnLightControl.LeftTurnLightRequest": 1,
                    "TurnLightControl.RightTurnLightRequest": 1,
                },
                timeout=BLINK_TIMEOUT,
            )
            await cap_lin.wait_for_frame(
                "DEVMLIN01Fr01",
                {
                    "DEVMLIN01Fr01.ReqRight": 1,
                    "DEVMLIN01Fr01.ReqLeft": 1,
                },
                timeout=BLINK_TIMEOUT,
            )

        # 2. release the button and press it again: the second press turns the hazard lights off
        await press_hazard_button_again(broker_client)
        assert await turn_lights_stay_off(broker_client), "the second press turns the hazard lights off"
    except Exception:
        # Releasing the button does not turn the hazard lights off, only a press does. So that the tests after this
        # one start with them off, press it again if they are still on.
        if not await turn_lights_stay_off(broker_client):
            await press_hazard_button_again(broker_client)
            if not await turn_lights_stay_off(broker_client):
                logging.getLogger(__name__).warning("The hazard lights are still on, which can fail the tests after this one")
        raise


# @req COMP_REQ_FLCM_CONTROL: Front Light Control
# @req COMP_REQ_RLCM_CONTROL: Rear Light Control
@pytest.mark.asyncio
async def test_lights_on(broker_client: BrokerClient):
    # 1. turn light on
    await broker_client.restbus.update_signals(
        (
            "SCCM-DriverCan",
            [
                RestbusSignalConfig.set(name="LightStalk.LightMode", value=1),
            ],
        )
    )

    # 2. validate that FLCM and RLCM turn on their daylight running lights
    async with capture_frames((broker_client, "FLCM-BodyCan"), ["DaylightRunningLightControl"]) as cap:
        await cap.wait_for_frame(
            "DaylightRunningLightControl",
            {
                "DaylightRunningLightControl.LeftDaylightRunningLightRequest": 1,
                "DaylightRunningLightControl.RightDaylightRunningLightRequest": 1,
            },
            timeout=2,
        )

    async with capture_frames((broker_client, "RLCM-BodyCan"), ["DaylightRunningLightControl"]) as cap:
        await cap.wait_for_frame(
            "DaylightRunningLightControl",
            {
                "DaylightRunningLightControl.LeftDaylightRunningLightRequest": 1,
                "DaylightRunningLightControl.RightDaylightRunningLightRequest": 1,
            },
            timeout=2,
        )


# @req COMP_REQ_FLCM_CONTROL: Front Light Control
# @req COMP_REQ_RLCM_CONTROL: Rear Light Control
@pytest.mark.asyncio
async def test_low_beams_on(broker_client: BrokerClient):
    # 1. turn daylight running lights on
    await broker_client.restbus.update_signals(
        (
            "SCCM-DriverCan",
            [
                RestbusSignalConfig(name="LightStalk.LightMode", loop=[2], initial=[1]),
            ],
        )
    )

    # 2. validate that FLCM and RLCM turn on their low beams
    async with capture_frames((broker_client, "FLCM-BodyCan"), ["DaylightRunningLightControl", "LowBeamLightControl"]) as cap:
        await cap.wait_for_frame(
            "DaylightRunningLightControl",
            {
                "DaylightRunningLightControl.LeftDaylightRunningLightRequest": 1,
                "DaylightRunningLightControl.RightDaylightRunningLightRequest": 1,
            },
            timeout=2,
        )
        await cap.wait_for_frame(
            "LowBeamLightControl",
            {
                "LowBeamLightControl.LeftLowBeamLightRequest": 1,
                "LowBeamLightControl.RightLowBeamLightRequest": 1,
            },
            timeout=2,
        )

    async with capture_frames((broker_client, "RLCM-BodyCan"), ["DaylightRunningLightControl", "LowBeamLightControl"]) as cap:
        await cap.wait_for_frame(
            "DaylightRunningLightControl",
            {
                "DaylightRunningLightControl.LeftDaylightRunningLightRequest": 1,
                "DaylightRunningLightControl.RightDaylightRunningLightRequest": 1,
            },
            timeout=2,
        )
        await cap.wait_for_frame(
            "LowBeamLightControl",
            {
                "LowBeamLightControl.LeftLowBeamLightRequest": 1,
                "LowBeamLightControl.RightLowBeamLightRequest": 1,
            },
            timeout=2,
        )


@pytest.mark.asyncio
async def test_high_beams_on(broker_client: BrokerClient):
    # 1. turn high beams on
    await broker_client.restbus.update_signals(
        (
            "SCCM-DriverCan",
            [
                RestbusSignalConfig.set(name="LightStalk.HighBeam", value=1),
            ],
        )
    )

    # 2. validate that FLCM turns on high beams
    async with capture_frames((broker_client, "FLCM-BodyCan"), ["HighBeamLightControl"]) as cap:
        await cap.wait_for_frame(
            "HighBeamLightControl",
            {
                "HighBeamLightControl.LeftHighBeamLightRequest": 1,
                "HighBeamLightControl.RightHighBeamLightRequest": 1,
            },
            timeout=2,
        )


@pytest_asyncio.fixture()
async def set_operating_mode_emergency(broker_client: BrokerClient) -> AsyncIterator[BrokerClient]:
    async with ControlClient(broker_client) as cc:
        await cc.send("BCM", ControlRequest(type="emergency_mode", argument="emergency"))
        yield broker_client
        # once we're test is done, restore mode
        await cc.send("BCM", ControlRequest(type="emergency_mode", argument="normal"))


# @req COMP_REQ_BCM_TURN_SM: Turn Signal State Machine
# @req COMP_REQ_FLCM_CONTROL: Front Light Control
# @req COMP_REQ_RLCM_CONTROL: Rear Light Control
# Only the python BCM implements the emergency_mode control request, so the FMU instance deselects
# this test, see tests/tester_fmu.instance.yaml
@pytest.mark.asyncio
async def test_emergency(set_operating_mode_emergency: BrokerClient):
    # We toggle using fixture, so we just need to validate that FLCM and RLCM are blinking
    async with capture_frames((set_operating_mode_emergency, "FLCM-BodyCan"), ["TurnLightControl"]) as cap:
        await cap.wait_for_frame(
            "TurnLightControl",
            {
                "TurnLightControl.LeftTurnLightRequest": 1,
                "TurnLightControl.RightTurnLightRequest": 1,
            },
            timeout=BLINK_TIMEOUT,
        )

    async with capture_frames((set_operating_mode_emergency, "RLCM-BodyCan"), ["TurnLightControl"]) as cap:
        await cap.wait_for_frame(
            "TurnLightControl",
            {
                "TurnLightControl.LeftTurnLightRequest": 1,
                "TurnLightControl.RightTurnLightRequest": 1,
            },
            timeout=BLINK_TIMEOUT,
        )
