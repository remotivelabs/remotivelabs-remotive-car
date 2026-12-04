/********************************************************************************
 * Copyright (c) 2026 Remotive Labs AB
 *
 * SPDX-License-Identifier: MIT
 ********************************************************************************/

#include "app/Beams.h"

namespace bcm
{

void Beams::reset() { _state = State::OFF; }

bool Beams::setLightMode(LightMode const mode)
{
    State next = _state;
    switch (mode)
    {
        case LightMode::DRL:
            if ((_state == State::OFF) || (_state == State::LOW))
            {
                next = State::DRL;
            }
            break;
        case LightMode::LOW:
            if (_state == State::DRL)
            {
                next = State::LOW;
            }
            break;
        case LightMode::OFF:
        default: next = State::OFF; break;
    }
    if (next == _state)
    {
        return false;
    }
    _state = next;
    return true;
}

char const* Beams::name(State const state)
{
    switch (state)
    {
        case State::DRL: return "daylight running lights";
        case State::LOW: return "low beams";
        case State::OFF:
        default: return "off";
    }
}

} // namespace bcm
