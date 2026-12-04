/********************************************************************************
 * Copyright (c) 2026 Remotive Labs AB
 *
 * SPDX-License-Identifier: MIT
 ********************************************************************************/

// Port of GearsStateMachine (models/bcm/python/bcm/state_machines/gears.py).

#pragma once

#include <cstdint>

namespace bcm
{

class Gears
{
public:
    /// Values match GearInfo.GearLeverPosition on BodyCan.
    enum class State : uint8_t
    {
        REVERSE = 0,
        DRIVE   = 1,
    };

    void reset();

    /// Shift paddle pressed. Return true if the gear changed.
    bool shiftUp();
    bool shiftDown();

    State state() const { return _state; }
    uint8_t leverPosition() const { return static_cast<uint8_t>(_state); }

    static char const* name(State state);

private:
    State _state = State::DRIVE;
};

} // namespace bcm
