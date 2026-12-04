"""
Tests for the BCM features that map driver inputs on DriverCan to BodyCan more or less directly:
brake pedal -> brake lights, accelerator pedal and steering angle -> info frames, shift paddles -> gear.

Like test_turn_lights.py they only rely on the BCM's CAN interface and pass for every BCM implementation in this example.
"""

from __future__ import annotations

import asyncio
from typing import AsyncIterator

import pytest_asyncio
from bcm_reset import reset_bcm
from remotivelabs.broker import BrokerClient, RestbusSignalConfig
from remotivelabs.topology.testing.frames import FrameCapture, capture_frames

import pytest

SCCM = "SCCM-DriverCan"
GWM = "GWM-BodyCan"
RLCM = "RLCM-BodyCan"

BRAKE_LIGHTS = "BrakeLightControl"
BRAKE_ON = {"BrakeLightControl.LeftBrakeLightRequest": 1, "BrakeLightControl.RightBrakeLightRequest": 1}
BRAKE_OFF = {"BrakeLightControl.LeftBrakeLightRequest": 0, "BrakeLightControl.RightBrakeLightRequest": 0}

ACCELERATOR_INFO = "AcceleratorPedalInfo"
STEERING_INFO = "SteeringWheelInfo"
GEAR_INFO = "GearInfo"
GEAR_DRIVE = {"GearInfo.GearLeverPosition": 1}
GEAR_REVERSE = {"GearInfo.GearLeverPosition": 0}

TIMEOUT = 2.0

# How many GearShiftPaddles frames (50 ms apart) a press lasts. As for the hazard button in test_turn_lights.py, the
# FMU BCM samples its inputs once per 50 ms step and can miss a press of a single frame.
PADDLE_PRESS_FRAMES = 4


async def release_inputs(broker_client: BrokerClient) -> None:
    """Put every driver input used here back to its default."""
    await broker_client.restbus.update_signals(
        (
            SCCM,
            [
                RestbusSignalConfig.set(name="BrakePedalPositionSensor.BrakePedalPosition", value=0),
                RestbusSignalConfig.set(name="AcceleratorPedalPositionSensor.AcceleratorPedalPosition", value=0),
                RestbusSignalConfig.set(name="SteeringAngle.SteeringAngle", value=0),
                RestbusSignalConfig.set(name="GearShiftPaddles.GearShiftUp", value=0),
                RestbusSignalConfig.set(name="GearShiftPaddles.GearShiftDown", value=0),
            ],
        )
    )


async def set_input(broker_client: BrokerClient, signal: str, value: float) -> None:
    await broker_client.restbus.update_signals((SCCM, [RestbusSignalConfig.set(name=signal, value=value)]))


async def press_paddle(broker_client: BrokerClient, signal: str) -> None:
    """Press and release a shift paddle. Every press shifts at most once."""
    await broker_client.restbus.update_signals((SCCM, [RestbusSignalConfig(name=signal, loop=[0], initial=[1] * PADDLE_PRESS_FRAMES)]))


async def wait_for_value_close_to(cap: FrameCapture, frame: str, signal: str, value: float, tolerance: float) -> None:
    """Like wait_for_frame, but for a physical (float) signal that may carry a rounding error."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + TIMEOUT
    last = None
    while (remaining := deadline - loop.time()) > 0:
        try:
            received = await cap.next(timeout=remaining)
        except asyncio.TimeoutError:
            break
        if received.name == frame:
            last = received.signals[signal]
            if isinstance(last, (int, float)) and abs(last - value) <= tolerance:
                return
    raise AssertionError(f"{signal} did not reach {value} within {TIMEOUT}s, last value {last!r}")


async def assert_gear_after_press(broker_client: BrokerClient, expected: dict[str, int]) -> None:
    """Check the gear the BCM reports once a paddle press is over, in a capture opened after it."""
    await asyncio.sleep(0.05 * PADDLE_PRESS_FRAMES + 0.3)
    async with capture_frames((broker_client, GWM), [GEAR_INFO]) as cap:
        received = await cap.next(timeout=TIMEOUT)
    assert received.signals["GearInfo.GearLeverPosition"] == expected["GearInfo.GearLeverPosition"]


@pytest_asyncio.fixture()
async def broker_client(request: pytest.FixtureRequest) -> AsyncIterator[BrokerClient]:
    url = request.config.getoption("broker_url")
    async with BrokerClient(url=url) as broker_client:
        # The gear is stateful in the BCM, so start every test from a known state: release the inputs, let the BCM
        # see that, then reset it.
        await release_inputs(broker_client)
        await asyncio.sleep(0.2)
        await reset_bcm(broker_client, request.config.getoption("bcm_reset"), request.config.getoption("can_channel"))
        yield broker_client
        await release_inputs(broker_client)


@pytest.mark.asyncio
async def test_brake_pedal_turns_brake_lights_on_and_off(broker_client: BrokerClient):
    async with capture_frames((broker_client, RLCM), [BRAKE_LIGHTS]) as cap:
        await cap.wait_for_frame(BRAKE_LIGHTS, BRAKE_OFF, TIMEOUT)

        await set_input(broker_client, "BrakePedalPositionSensor.BrakePedalPosition", 50)
        await cap.wait_for_frame(BRAKE_LIGHTS, BRAKE_ON, TIMEOUT)

        await set_input(broker_client, "BrakePedalPositionSensor.BrakePedalPosition", 0)
        await cap.wait_for_frame(BRAKE_LIGHTS, BRAKE_OFF, TIMEOUT)


@pytest.mark.asyncio
async def test_accelerator_pedal_position_is_forwarded(broker_client: BrokerClient):
    async with capture_frames((broker_client, GWM), [ACCELERATOR_INFO]) as cap:
        await set_input(broker_client, "AcceleratorPedalPositionSensor.AcceleratorPedalPosition", 77)
        await cap.wait_for_frame(ACCELERATOR_INFO, {"AcceleratorPedalInfo.AcceleratorPedalPosition": 77}, TIMEOUT)

        await set_input(broker_client, "AcceleratorPedalPositionSensor.AcceleratorPedalPosition", 0)
        await cap.wait_for_frame(ACCELERATOR_INFO, {"AcceleratorPedalInfo.AcceleratorPedalPosition": 0}, TIMEOUT)


@pytest.mark.asyncio
async def test_steering_angle_is_forwarded(broker_client: BrokerClient):
    async with capture_frames((broker_client, GWM), [STEERING_INFO]) as cap:
        await set_input(broker_client, "SteeringAngle.SteeringAngle", 90.0)
        await wait_for_value_close_to(cap, STEERING_INFO, "SteeringWheelInfo.SteeringWheelPosition", 90.0, 0.1)

        await set_input(broker_client, "SteeringAngle.SteeringAngle", -45.5)
        await wait_for_value_close_to(cap, STEERING_INFO, "SteeringWheelInfo.SteeringWheelPosition", -45.5, 0.1)


@pytest.mark.asyncio
async def test_shift_paddles_select_reverse_and_drive(broker_client: BrokerClient):
    async with capture_frames((broker_client, GWM), [GEAR_INFO]) as cap:
        await cap.wait_for_frame(GEAR_INFO, GEAR_DRIVE, TIMEOUT)

        await press_paddle(broker_client, "GearShiftPaddles.GearShiftDown")
        await cap.wait_for_frame(GEAR_INFO, GEAR_REVERSE, TIMEOUT)

        await press_paddle(broker_client, "GearShiftPaddles.GearShiftUp")
        await cap.wait_for_frame(GEAR_INFO, GEAR_DRIVE, TIMEOUT)


@pytest.mark.asyncio
async def test_shift_up_in_drive_and_down_in_reverse_do_nothing(broker_client: BrokerClient):
    await press_paddle(broker_client, "GearShiftPaddles.GearShiftUp")
    await assert_gear_after_press(broker_client, GEAR_DRIVE)

    await press_paddle(broker_client, "GearShiftPaddles.GearShiftDown")
    await assert_gear_after_press(broker_client, GEAR_REVERSE)

    await press_paddle(broker_client, "GearShiftPaddles.GearShiftDown")
    await assert_gear_after_press(broker_client, GEAR_REVERSE)
