# Notice

This directory builds the RemotiveCar BCM on Eclipse OpenBSW. It contains files derived from Eclipse OpenBSW, which
are covered by OpenBSW's license, and RemotiveLabs' own BCM sources.

## Eclipse OpenBSW

Parts of this directory are derived from content produced and maintained by the Eclipse OpenBSW project.

- Project home: https://projects.eclipse.org/projects/automotive.openbsw
- Source code: https://github.com/eclipse-openbsw/openbsw
- The BCM is built from the Remotive Labs fork, https://github.com/remotivelabs/openbsw (the tag used is
  `OPENBSW_REF` in the [Dockerfile](Dockerfile)), which is also under the Apache License 2.0

Eclipse OpenBSW is a trademark of the Eclipse Foundation.

OpenBSW content is the property of the respective authors or their employers; see the OpenBSW source code repository
logs for authorship. It is made available under the terms of the Apache License, Version 2.0, a copy of which is in
[LICENSE](LICENSE).

SPDX-License-Identifier: Apache-2.0

## Which files are under which license

Apache License 2.0 (modified copies of OpenBSW files):

- `app/include/systems/DemoSystem.h`
- `app/src/systems/DemoSystem.cpp`

Each says near its top that it is part of the RemotiveCar BCM and what was changed.

MIT License, like the rest of this repository (Copyright (c) 2026 Remotive Labs AB, see the repository's `LICENSE`):

- the BCM sources in `app/`: `Bcm`, `TurnSignals`, `Beams`, `Gears` (`include/app/*.h`, `src/app/*.cpp`),
  and `CMakeLists.txt`
- everything else in this directory (`Dockerfile`, `run-bcm.sh`, the documentation)

Building the BCM clones and compiles the OpenBSW fork, including the third-party libraries it uses; their
licenses are listed in OpenBSW's own `NOTICE.md`. A built container image or board image contains that compiled code
and is subject to those licenses.
