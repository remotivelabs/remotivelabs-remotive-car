# The RemotiveCar BCM, built by the OpenBSW referenceApp in place of its demo: the referenceApp adds
# this directory when REFERENCE_APP_APPLICATION_DIR names it, and searches include/ before its own.
# See ../README.md.

target_sources(
    app.referenceApp
    PRIVATE src/app/Bcm.cpp
            src/app/Beams.cpp
            src/app/Gears.cpp
            src/app/TurnSignals.cpp
            src/systems/DemoSystem.cpp)
