/********************************************************************************
 * Copyright (c) 2026 Remotive Labs AB
 *
 * SPDX-License-Identifier: MIT
 ********************************************************************************/

// Port of TurnSignalsStateMachine (models/bcm/python/bcm/state_machines/turn_signals.py).

#pragma once

#include <cstdint>

namespace bcm
{

class TurnSignals
{
public:
    enum class StalkPosition : uint8_t
    {
        OFF   = 0,
        LEFT  = 1,
        RIGHT = 2,
    };

    enum class State : uint8_t
    {
        OFF,
        LEFT,
        RIGHT,
        HAZARD,
    };

    static constexpr uint32_t BLINK_INTERVAL_MS = 1000U;

    void reset();

    /// Returns true if the state changed.
    bool setStalkPosition(StalkPosition position);
    /// Returns true if the state changed. Called on every press (rising edge) of the button.
    bool hazardPressed();
    /// Advances the blink timer. Returns true if the lights toggled.
    bool tick(uint32_t elapsedMs);

    State state() const { return _state; }

    bool leftLightOn() const;
    bool rightLightOn() const;

    static char const* name(State state);

private:
    void enter(State state);

    State _state               = State::OFF;
    StalkPosition _lastStalk   = StalkPosition::OFF;
    bool _lightsOn             = false;
    uint32_t _msSinceLastBlink = 0U;
};

} // namespace bcm
