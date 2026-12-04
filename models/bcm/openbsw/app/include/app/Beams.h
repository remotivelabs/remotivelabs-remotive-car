/********************************************************************************
 * Copyright (c) 2026 Remotive Labs AB
 *
 * SPDX-License-Identifier: MIT
 ********************************************************************************/

// Port of BeamsStateMachine (models/bcm/python/bcm/state_machines/beams.py).

#pragma once

#include <cstdint>

namespace bcm
{

class Beams
{
public:
    /// LightStalk.LightMode on DriverCan.
    enum class LightMode : uint8_t
    {
        OFF = 0,
        DRL = 1,
        LOW = 2,
    };

    enum class State : uint8_t
    {
        OFF,
        DRL,
        LOW,
    };

    void reset();

    /// Returns true if the state changed. Low beams can only be reached from daylight running
    /// lights, same as the python model.
    bool setLightMode(LightMode mode);

    State state() const { return _state; }

    bool daylightRunningLightsOn() const { return _state != State::OFF; }
    bool lowBeamsOn() const { return _state == State::LOW; }

    static char const* name(State state);

private:
    State _state = State::OFF;
};

} // namespace bcm
