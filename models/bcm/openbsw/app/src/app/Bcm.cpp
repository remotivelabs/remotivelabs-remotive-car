/********************************************************************************
 * Copyright (c) 2026 Remotive Labs AB
 *
 * SPDX-License-Identifier: MIT
 ********************************************************************************/

#include "app/Bcm.h"

#include "app/AppLogger.h"

#include <can/canframes/CANFrame.h>

namespace bcm
{
using ::util::logger::APP;
using ::util::logger::Logger;

namespace
{
// DriverCan (driver_can.dbc), received from the SCCM
constexpr uint32_t HAZARD_LIGHT_BUTTON_ID     = 100U; // HazardLightButton: bit 0
constexpr uint32_t TURN_STALK_ID              = 101U; // TurnSignal: bits 0-1, 0=off 1=left 2=right
constexpr uint32_t STEERING_ANGLE_ID          = 102U; // SteeringAngle: bits 0-13, 0.1 deg, -819.2 offset
constexpr uint32_t LIGHT_STALK_ID             = 103U; // LightMode: bits 0-1, HighBeam: bit 2
constexpr uint32_t BRAKE_PEDAL_POSITION_ID    = 104U; // E2E CRC/counter: bits 0-11, BrakePedalPosition: bits 12-19
constexpr uint32_t ACCELERATOR_PEDAL_POSITION_ID = 105U; // AcceleratorPedalPosition: bits 0-7
constexpr uint32_t GEAR_SHIFT_PADDLES_ID      = 106U; // GearShiftUp: bit 0, GearShiftDown: bit 1

// BodyCan (body_can.dbc), sent by the BCM. The light control frames carry Left in bit 0 and
// Right in bit 1.
constexpr uint32_t DAYLIGHT_RUNNING_LIGHT_CONTROL_ID = 100U;
constexpr uint32_t LOW_BEAM_LIGHT_CONTROL_ID         = 101U;
constexpr uint32_t HIGH_BEAM_LIGHT_CONTROL_ID        = 102U;
constexpr uint32_t TURN_LIGHT_CONTROL_ID             = 103U;
constexpr uint32_t BRAKE_LIGHT_CONTROL_ID            = 104U;
constexpr uint32_t STEERING_WHEEL_INFO_ID            = 106U; // SteeringWheelPosition: bits 0-13, as SteeringAngle
constexpr uint32_t ACCELERATOR_PEDAL_INFO_ID         = 107U; // AcceleratorPedalPosition: bits 0-7
constexpr uint32_t GEAR_INFO_ID                      = 108U; // GearLeverPosition: 0=reverse 1=drive

constexpr uint8_t LEFT_AND_RIGHT = 0x03U;

uint8_t leftAndRight(bool const on) { return on ? LEFT_AND_RIGHT : 0U; }

char const* onOff(bool const on) { return on ? "on" : "off"; }
} // namespace

Bcm::Bcm(::async::ContextType const context, ::can::ICanSystem& canSystem)
: _context(context)
, _timeout()
, _driverCan(canSystem.getCanTransceiver(::busid::CAN_0))
, _bodyCan(canSystem.getCanTransceiver(::busid::CAN_1))
, _rxFilter()
{}

::can::IFilter& Bcm::getFilter() { return _rxFilter; }

void Bcm::run()
{
    _rxFilter.add(HAZARD_LIGHT_BUTTON_ID);
    _rxFilter.add(TURN_STALK_ID);
    _rxFilter.add(STEERING_ANGLE_ID);
    _rxFilter.add(LIGHT_STALK_ID);
    _rxFilter.add(BRAKE_PEDAL_POSITION_ID);
    _rxFilter.add(ACCELERATOR_PEDAL_POSITION_ID);
    _rxFilter.add(GEAR_SHIFT_PADDLES_ID);
    if (_driverCan != nullptr)
    {
        _driverCan->addCANFrameListener(*this);
    }
    else
    {
        Logger::error(APP, "no DriverCan transceiver");
    }
    // Only sending on BodyCan so no need to add a listener.
    if (_bodyCan == nullptr)
    {
        Logger::error(APP, "no BodyCan transceiver");
    }
    _turnSignals.reset();
    _beams.reset();
    _gears.reset();
    Logger::info(APP, "started: turn signals off, beams off, gear drive");
    ::async::scheduleAtFixedRate(
        _context, *this, _timeout, CYCLE_TIME_MS, ::async::TimeUnit::MILLISECONDS);
}

void Bcm::shutdown()
{
    _timeout.cancel();
    if (_driverCan != nullptr)
    {
        _driverCan->removeCANFrameListener(*this);
    }
}

void Bcm::frameReceived(::can::CANFrame const& frame)
{
    uint8_t const* const data = frame.getPayload();
    uint8_t const length      = frame.getPayloadLength();
    if (length < 1U)
    {
        return;
    }
    switch (frame.getId())
    {
        case TURN_STALK_ID: _turnStalkRaw.store(data[0] & 0x03U); break;
        case HAZARD_LIGHT_BUTTON_ID: _hazardButtonRaw.store(data[0] & 0x01U); break;
        case LIGHT_STALK_ID: _lightStalkRaw.store(data[0] & 0x07U); break;
        case GEAR_SHIFT_PADDLES_ID: _shiftPaddlesRaw.store(data[0] & 0x03U); break;
        case ACCELERATOR_PEDAL_POSITION_ID: _acceleratorRaw.store(data[0]); break;
        case BRAKE_PEDAL_POSITION_ID:
            if (length >= 3U)
            {
                // 8 bits starting at bit 12 (little endian): high nibble of byte 1, low nibble of byte 2
                _brakePedalRaw.store(static_cast<uint8_t>((data[1] >> 4U) | (data[2] << 4U)));
            }
            break;
        case STEERING_ANGLE_ID:
            if (length >= 2U)
            {
                _steeringRaw.store(static_cast<uint16_t>(data[0] | ((data[1] & 0x3FU) << 8U)));
            }
            break;
        default: break;
    }
}

void Bcm::execute()
{
    processInputs();

    if (_turnSignals.tick(CYCLE_TIME_MS))
    {
        // Lights toggled: send the new TurnLightControl right away, same as the python model
        // updating the restbus on every blink.
        _msSinceLastTx = TX_PERIOD_MS;
    }

    _msSinceLastTx += CYCLE_TIME_MS;
    if (_msSinceLastTx >= TX_PERIOD_MS)
    {
        _msSinceLastTx = 0U;
        transmitOutputs();
    }
}

void Bcm::processInputs()
{
    bool changed = processTurnSignals();
    changed      = processBeams() || changed;
    changed      = processGears() || changed;
    changed      = processPedals() || changed;
    if (changed)
    {
        // Something visible changed: transmit right away instead of waiting for the next cycle.
        _msSinceLastTx = TX_PERIOD_MS;
    }
}

bool Bcm::processTurnSignals()
{
    uint8_t const stalk  = _turnStalkRaw.load();
    uint8_t const hazard = _hazardButtonRaw.load();

    TurnSignals::StalkPosition position = TurnSignals::StalkPosition::OFF;
    if (stalk == 1U)
    {
        position = TurnSignals::StalkPosition::LEFT;
    }
    else if (stalk == 2U)
    {
        position = TurnSignals::StalkPosition::RIGHT;
    }

    bool changed = _turnSignals.setStalkPosition(position);

    // The hazard button toggles on every press; it does not need to be held.
    if ((_hazardButtonPrev == 0U) && (hazard != 0U))
    {
        changed = _turnSignals.hazardPressed() || changed;
    }
    _hazardButtonPrev = hazard;

    if (changed)
    {
        // NOLINTNEXTLINE(cppcoreguidelines-pro-type-vararg): Logger API is variadic by design.
        Logger::info(APP, "turn signals: %s", TurnSignals::name(_turnSignals.state()));
    }
    return changed;
}

bool Bcm::processBeams()
{
    uint8_t const lightStalk = _lightStalkRaw.load();

    Beams::LightMode mode = Beams::LightMode::OFF;
    switch (lightStalk & 0x03U)
    {
        case 1U: mode = Beams::LightMode::DRL; break;
        case 2U: mode = Beams::LightMode::LOW; break;
        default: break;
    }
    bool changed = _beams.setLightMode(mode);
    if (changed)
    {
        // NOLINTNEXTLINE(cppcoreguidelines-pro-type-vararg): Logger API is variadic by design.
        Logger::info(APP, "beams: %s", Beams::name(_beams.state()));
    }

    bool const highBeams = (lightStalk & 0x04U) != 0U;
    if (highBeams != _highBeams)
    {
        _highBeams = highBeams;
        changed    = true;
        // NOLINTNEXTLINE(cppcoreguidelines-pro-type-vararg): Logger API is variadic by design.
        Logger::info(APP, "high beams: %s", onOff(_highBeams));
    }
    return changed;
}

bool Bcm::processGears()
{
    uint8_t const paddles = _shiftPaddlesRaw.load();
    uint8_t const pressed = static_cast<uint8_t>(paddles & ~_shiftPaddlesPrev); // rising edges
    _shiftPaddlesPrev     = paddles;

    bool changed = false;
    if ((pressed & 0x01U) != 0U)
    {
        changed = _gears.shiftUp() || changed;
    }
    if ((pressed & 0x02U) != 0U)
    {
        changed = _gears.shiftDown() || changed;
    }
    if (changed)
    {
        // NOLINTNEXTLINE(cppcoreguidelines-pro-type-vararg): Logger API is variadic by design.
        Logger::info(APP, "gear: %s", Gears::name(_gears.state()));
    }
    return changed;
}

bool Bcm::processPedals()
{
    bool changed = false;

    bool const brakeLights = _brakePedalRaw.load() > 0U;
    if (brakeLights != _brakeLights)
    {
        _brakeLights = brakeLights;
        changed      = true;
        // NOLINTNEXTLINE(cppcoreguidelines-pro-type-vararg): Logger API is variadic by design.
        Logger::info(APP, "brake lights: %s", onOff(_brakeLights));
    }

    // Accelerator pedal and steering angle are forwarded as they are, without logging.
    uint8_t const accelerator = _acceleratorRaw.load();
    if (accelerator != _acceleratorOut)
    {
        _acceleratorOut = accelerator;
        changed         = true;
    }
    uint16_t const steering = _steeringRaw.load();
    if (steering != _steeringOut)
    {
        _steeringOut = steering;
        changed      = true;
    }
    return changed;
}

void Bcm::transmitOutputs()
{
    uint8_t const daylightRunningLights[1] = {leftAndRight(_beams.daylightRunningLightsOn())};
    uint8_t const lowBeams[1]              = {leftAndRight(_beams.lowBeamsOn())};
    uint8_t const highBeams[1]             = {leftAndRight(_highBeams)};
    uint8_t const turnLights[1]            = {static_cast<uint8_t>(
        (_turnSignals.leftLightOn() ? 0x01U : 0x00U)
        | (_turnSignals.rightLightOn() ? 0x02U : 0x00U))};
    uint8_t const brakeLights[1]           = {leftAndRight(_brakeLights)};
    uint8_t const steering[8]              = {
        static_cast<uint8_t>(_steeringOut & 0xFFU),
        static_cast<uint8_t>((_steeringOut >> 8U) & 0x3FU),
        0U,
        0U,
        0U,
        0U,
        0U,
        0U};
    uint8_t const accelerator[8] = {_acceleratorOut, 0U, 0U, 0U, 0U, 0U, 0U, 0U};
    uint8_t const gear[1]        = {_gears.leverPosition()};

    send(DAYLIGHT_RUNNING_LIGHT_CONTROL_ID, daylightRunningLights, 1U);
    send(LOW_BEAM_LIGHT_CONTROL_ID, lowBeams, 1U);
    send(HIGH_BEAM_LIGHT_CONTROL_ID, highBeams, 1U);
    send(TURN_LIGHT_CONTROL_ID, turnLights, 1U);
    send(BRAKE_LIGHT_CONTROL_ID, brakeLights, 1U);
    send(STEERING_WHEEL_INFO_ID, steering, 8U);
    send(ACCELERATOR_PEDAL_INFO_ID, accelerator, 8U);
    send(GEAR_INFO_ID, gear, 1U);
}

void Bcm::send(uint32_t const id, uint8_t const* const payload, uint8_t const length)
{
    if (_bodyCan == nullptr)
    {
        return;
    }
    ::can::CANFrame const frame(id, payload, length);
    auto const result = _bodyCan->write(frame);
    if (result != ::can::ICanTransceiver::ErrorCode::CAN_ERR_OK)
    {
        ++_txErrors;
        if ((_txErrors == 1U) || ((_txErrors % 1000U) == 0U))
        {
            // NOLINTNEXTLINE(cppcoreguidelines-pro-type-vararg): Logger API is variadic by design.
            Logger::warn(
                APP,
                "BodyCan write failed, id=0x%X, result=%d, failures=%u",
                static_cast<int>(id),
                static_cast<int>(result),
                static_cast<unsigned>(_txErrors));
        }
    }
}

} // namespace bcm
