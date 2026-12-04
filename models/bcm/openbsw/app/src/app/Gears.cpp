/********************************************************************************
 * Copyright (c) 2026 Remotive Labs AB
 *
 * SPDX-License-Identifier: MIT
 ********************************************************************************/

#include "app/Gears.h"

namespace bcm
{

void Gears::reset() { _state = State::DRIVE; }

bool Gears::shiftUp()
{
    if (_state != State::REVERSE)
    {
        return false;
    }
    _state = State::DRIVE;
    return true;
}

bool Gears::shiftDown()
{
    if (_state != State::DRIVE)
    {
        return false;
    }
    _state = State::REVERSE;
    return true;
}

char const* Gears::name(State const state)
{
    switch (state)
    {
        case State::REVERSE: return "reverse";
        case State::DRIVE:
        default: return "drive";
    }
}

} // namespace bcm
