/********************************************************************************
 * Copyright (c) 2026 Remotive Labs AB
 *
 * SPDX-License-Identifier: MIT
 ********************************************************************************/

// RemotiveCar BCM (Body Control Module) on OpenBSW.
//
// Port of the python behavioral model in models/bcm/python. Driver inputs on DriverCan (turn
// stalk, hazard button, light stalk, pedals, shift paddles, steering angle) drive the BCM frames
// on BodyCan (turn, daylight running, low beam, high beam and brake lights, gear, pedal and
// steering wheel info). The state machines live in TurnSignals, Beams and Gears; this class does
// the CAN mapping and the cyclic transmission.
//
// Frame ids and layouts must match platform/databases/driver_can.dbc and body_can.dbc.

#pragma once

#include "app/Beams.h"
#include "app/Gears.h"
#include "app/TurnSignals.h"

#include <async/Async.h>
#include <async/IRunnable.h>
#include <can/filter/BitFieldFilter.h>
#include <can/framemgmt/ICANFrameListener.h>
#include <can/transceiver/ICanTransceiver.h>
#include <systems/ICanSystem.h>

#include <atomic>
#include <cstdint>

namespace bcm
{

class Bcm final
: public ::can::ICANFrameListener
, private ::async::IRunnable
{
public:
    Bcm(::async::ContextType context, ::can::ICanSystem& canSystem);
    Bcm(Bcm const&)            = delete;
    Bcm& operator=(Bcm const&) = delete;

    void run();
    void shutdown();

    // ICANFrameListener, called in the CAN task context
    void frameReceived(::can::CANFrame const& frame) final;
    ::can::IFilter& getFilter() final;

private:
    // IRunnable, the cyclic BCM task
    void execute() final;

    void processInputs();
    bool processTurnSignals();
    bool processBeams();
    bool processGears();
    bool processPedals();
    void transmitOutputs();
    void send(uint32_t id, uint8_t const* payload, uint8_t length);

    static constexpr uint32_t CYCLE_TIME_MS = 10U;
    static constexpr uint32_t TX_PERIOD_MS  = 50U;

    ::async::ContextType const _context;
    ::async::TimeoutType _timeout;
    ::can::ICanTransceiver* _driverCan;
    ::can::ICanTransceiver* _bodyCan;
    ::can::BitFieldFilter _rxFilter;

    // Latest raw signal values received on DriverCan, written by the CAN task and sampled by
    // the cyclic BCM task.
    ::std::atomic<uint8_t> _turnStalkRaw{0U};
    ::std::atomic<uint8_t> _hazardButtonRaw{0U};
    ::std::atomic<uint8_t> _lightStalkRaw{0U};   // bits 0-1 LightMode, bit 2 HighBeam
    ::std::atomic<uint8_t> _brakePedalRaw{0U};   // BrakePedalPosition 0..255
    ::std::atomic<uint8_t> _acceleratorRaw{0U};  // AcceleratorPedalPosition 0..255
    ::std::atomic<uint8_t> _shiftPaddlesRaw{0U}; // bit 0 GearShiftUp, bit 1 GearShiftDown
    ::std::atomic<uint16_t> _steeringRaw{0U};    // SteeringAngle, raw 14 bit

    // Inputs that act on their rising edge
    uint8_t _hazardButtonPrev = 0U;
    uint8_t _shiftPaddlesPrev = 0U;

    // Outputs
    TurnSignals _turnSignals;
    Beams _beams;
    Gears _gears;
    bool _highBeams            = false;
    bool _brakeLights          = false;
    uint8_t _acceleratorOut    = 0U;
    uint16_t _steeringOut      = 0U;

    uint32_t _msSinceLastTx = 0U;
    uint32_t _txErrors      = 0U;
};

} // namespace bcm
