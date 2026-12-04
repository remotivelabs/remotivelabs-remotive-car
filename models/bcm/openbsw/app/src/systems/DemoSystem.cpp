/********************************************************************************
 * Copyright (c) 2025 Accenture
 * Modifications copyright (c) 2026 Remotive Labs AB
 *
 * This program and the accompanying materials are made available under the
 * terms of the Apache License Version 2.0 which is available at
 * https://www.apache.org/licenses/LICENSE-2.0
 *
 * SPDX-License-Identifier: Apache-2.0
 ********************************************************************************/

// RemotiveCar BCM, see DemoSystem.h.

#include "systems/DemoSystem.h"

namespace systems
{

DemoSystem::DemoSystem(
    ::async::ContextType const context,
    ::lifecycle::ILifecycleManager& /* lifecycleManager */,
    ::can::ICanSystem& canSystem)
: _bcm(context, canSystem)
{
    setTransitionContext(context);
}

void DemoSystem::init() { transitionDone(); }

void DemoSystem::run()
{
    _bcm.run();
    transitionDone();
}

void DemoSystem::shutdown()
{
    _bcm.shutdown();
    transitionDone();
}

} // namespace systems
