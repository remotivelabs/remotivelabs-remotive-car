/********************************************************************************
 * Copyright (c) 2024 Accenture
 * Modifications copyright (c) 2026 Remotive Labs AB
 *
 * This program and the accompanying materials are made available under the
 * terms of the Apache License Version 2.0 which is available at
 * https://www.apache.org/licenses/LICENSE-2.0
 *
 * SPDX-License-Identifier: Apache-2.0
 ********************************************************************************/

// RemotiveCar BCM: in place of the referenceApp DemoSystem, a lifecycle component that hosts the
// BCM application. The referenceApp builds it instead of its own when REFERENCE_APP_APPLICATION_DIR
// names this directory; the class name and constructor signature are kept so app.cpp does not
// need to change. Only the CAN-only platform configuration (see the Dockerfile) is supported.

#pragma once

#include "app/Bcm.h"

#include <async/Async.h>
#include <lifecycle/AsyncLifecycleComponent.h>
#include <lifecycle/ILifecycleManager.h>
#include <systems/ICanSystem.h>

namespace systems
{

class DemoSystem : public ::lifecycle::AsyncLifecycleComponent
{
public:
    explicit DemoSystem(
        ::async::ContextType context,
        ::lifecycle::ILifecycleManager& lifecycleManager,
        ::can::ICanSystem& canSystem);

    DemoSystem(DemoSystem const&)            = delete;
    DemoSystem& operator=(DemoSystem const&) = delete;

    void init() override;
    void run() override;
    void shutdown() override;

private:
    ::bcm::Bcm _bcm;
};

} // namespace systems
