/********************************************************************************
 * Copyright (c) 2026 Remotive Labs AB
 *
 * SPDX-License-Identifier: MIT
 ********************************************************************************/

#include "app/TurnSignals.h"

namespace bcm
{
void TurnSignals::reset()
{
    _lastStalk = StalkPosition::OFF;
    enter(State::OFF);
}

bool TurnSignals::setStalkPosition(StalkPosition const position)
{
    _lastStalk = position;
    switch (position)
    {
        case StalkPosition::LEFT:
            if ((_state == State::OFF) || (_state == State::RIGHT))
            {
                enter(State::LEFT);
                return true;
            }
            break;
        case StalkPosition::RIGHT:
            if ((_state == State::OFF) || (_state == State::LEFT))
            {
                enter(State::RIGHT);
                return true;
            }
            break;
        case StalkPosition::OFF:
        default:
            if ((_state == State::LEFT) || (_state == State::RIGHT))
            {
                enter(State::OFF);
                return true;
            }
            break;
    }
    return false;
}

bool TurnSignals::hazardPressed()
{
    if (_state != State::HAZARD)
    {
        enter(State::HAZARD);
    }
    else if (_lastStalk == StalkPosition::LEFT)
    {
        enter(State::LEFT);
    }
    else if (_lastStalk == StalkPosition::RIGHT)
    {
        enter(State::RIGHT);
    }
    else
    {
        enter(State::OFF);
    }
    return true;
}

bool TurnSignals::tick(uint32_t const elapsedMs)
{
    if (_state == State::OFF)
    {
        return false;
    }
    _msSinceLastBlink += elapsedMs;
    if (_msSinceLastBlink < BLINK_INTERVAL_MS)
    {
        return false;
    }
    _msSinceLastBlink = 0U;
    _lightsOn         = !_lightsOn;
    return true;
}

bool TurnSignals::leftLightOn() const
{
    return _lightsOn && ((_state == State::LEFT) || (_state == State::HAZARD));
}

bool TurnSignals::rightLightOn() const
{
    return _lightsOn && ((_state == State::RIGHT) || (_state == State::HAZARD));
}

char const* TurnSignals::name(State const state)
{
    switch (state)
    {
        case State::LEFT: return "left";
        case State::RIGHT: return "right";
        case State::HAZARD: return "hazard";
        case State::OFF:
        default: return "off";
    }
}

void TurnSignals::enter(State const state)
{
    _state            = state;
    _lightsOn         = (state != State::OFF);
    _msSinceLastBlink = 0U;
}

} // namespace bcm
