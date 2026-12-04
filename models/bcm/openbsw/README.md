# BCM on Eclipse OpenBSW

The RemotiveCar `BCM` (Body Control Module) as an [Eclipse OpenBSW](https://github.com/eclipse-openbsw/openbsw)
application: the POSIX build of the OpenBSW `referenceApp`, with the BCM in [app](app) as its application, built
from the [Remotive Labs fork of OpenBSW](https://github.com/remotivelabs/openbsw) and run as a container in the
topology. See [instances/openbsw](../../../instances/openbsw/README.md) for the topology that
uses it. The same sources also build the BCM for an NXP S32K148EVB board, see [HARDWARE.md](HARDWARE.md) and
[instances/openbsw_board](../../../instances/openbsw_board/README.md).

The python ([models/bcm/python](../python)) and FMU ([models/bcm/fmu](../fmu)) BCMs talk to a RemotiveBroker over
gRPC. This one does not: the container is attached directly to the `DriverCan` and `BodyCan` networks and OpenBSW
opens the SocketCAN interfaces that RemotiveBus hands the container, exactly as it would open a `vcan` on a Linux host.

```mermaid
graph LR
    SCCM[SCCM<br/>ECU mock]
    subgraph BCM container
        APP[OpenBSW referenceApp<br/>+ BCM application]
    end
    CONSUMERS[DIM, FLCM, RLCM, GWM]

    SCCM -->|"<b>DriverCan</b> (drivercan)<br/><small>stalks, buttons, pedals, steering</small>"| APP
    APP -->|"<b>BodyCan</b> (bodycan)<br/><small>light control, gear, pedal and steering info</small>"| CONSUMERS
```

## Behaviour

The behaviour is a port of the python model, feature by feature, with the shared pytest suite in
[tests](../../../tests) as the acceptance criterion:

- **Turn signals**: the turn stalk and the hazard button drive a blinking `TurnLightControl`, with the same state
  machine and 1 s blink interval as `TurnSignalsStateMachine` in the python model.
- **Beams**: the light stalk drives `DaylightRunningLightControl` and `LowBeamLightControl` through a port of
  `BeamsStateMachine` (low beams are only reachable from daylight running lights), and `HighBeamLightControl`
  directly.
- **Brake lights**: any brake pedal position above zero turns `BrakeLightControl` on.
- **Gear**: the shift paddles move `GearInfo` between drive and reverse, a port of `GearsStateMachine`.
- **Pass-through**: the accelerator pedal position and the steering angle are forwarded as `AcceleratorPedalInfo`
  and `SteeringWheelInfo`.

All BCM frames are transmitted every 50 ms; a change in any of them is transmitted right away.

**UDS instead of a control plane.** There is no RemotiveBroker in the BCM, so the `RebootRequest` and the custom
`emergency_mode` control requests that the python model handles are not available. Instead, OpenBSW's UDS stack runs
over DoCAN on `DriverCan` (request `0x7E0`, response `0x7E8`), and the pytest suite resets the BCM with a UDS ECU
Reset (`0x11 0x01`) over ISO-TP when started with `--bcm_reset=uds`. `driver_can.dbc` names the two frames,
`DiagReqBCM`, sent by the `TESTER`, and `DiagRespBCM`, sent by the `BCM`, without signals: their payload is ISO-TP,
which a UDS client decodes, not the database. RemotiveStudio shows them by name with their raw payload, which reads
best as hex. On POSIX a hard reset exits the process, and `run-bcm.sh` starts it again, which takes about 100 ms; the
board resets its MCU. Emergency mode is not available.

The ids are not configured here: they are the OpenBSW referenceApp's defaults for normal addressing
(`NORMAL_ADDRESSING_REQUEST_CAN_ID` and `NORMAL_ADDRESSING_RESPONSE_CAN_ID` in
`executables/referenceApp/application/include/config/DoCanConfig.h`). If the BCM stops answering UDS after
`OPENBSW_REF` is bumped, check whether upstream changed them; the ids are also in
`driver_can.dbc` (`DiagReqBCM` and `DiagRespBCM`), where the tests read them from.

## Layout

```
openbsw/
├── Dockerfile      # clones the OpenBSW fork at a pinned tag and builds its referenceApp with app/ as the
│                   # application: for POSIX (default target) or the S32K148EVB (target board)
├── HARDWARE.md     # the S32K148EVB: parts, wiring, build and flash
├── run-bcm.sh      # container entrypoint: runs the BCM and restarts it after a UDS ECU Reset
└── app/            # the BCM, an application of the referenceApp (REFERENCE_APP_APPLICATION_DIR)
    ├── CMakeLists.txt                  # adds the sources below to the referenceApp
    ├── include/app/Bcm.h               # the BCM: CAN mapping of inputs and outputs, cyclic TX
    ├── src/app/Bcm.cpp
    ├── include/app/TurnSignals.h       # the state machines, ports of the python ones
    ├── include/app/Beams.h
    ├── include/app/Gears.h
    ├── src/app/{TurnSignals,Beams,Gears}.cpp
    ├── include/systems/DemoSystem.h    # lifecycle component hosting the BCM, in place of the referenceApp demo
    └── src/systems/DemoSystem.cpp
```

`CAN_0` is `DriverCan` and `CAN_1` is `BodyCan`, in the container and on the board.

Everything else is OpenBSW: FreeRTOS POSIX port, async/lifecycle framework, logger, console, cpp2can, the
`SocketCanTransceiver`, and the transport/DoCAN/UDS stack with the referenceApp's demo UDS services. The fork is
pinned by `OPENBSW_REF` in the `Dockerfile`, and the referenceApp's feature options (CAN, transport and UDS on;
storage and middleware off; ethernet off on POSIX) are set there with `-D`.

## The OpenBSW fork

The BCM is built from [remotivelabs/openbsw](https://github.com/remotivelabs/openbsw), at a tag of its branch
`remotive/main` (`OPENBSW_REF` in the `Dockerfile`, e.g. `remotive/2026-11-24`): upstream OpenBSW at a fixed commit,
with the fork's changes merged in from one topic branch each. The build pins a tag rather than a commit,
because `remotive/main` is rebuilt rather than fast-forwarded, and its old commits end up on no branch. The branches,
and which of them are meant for upstream, are described in the fork's
[REMOTIVELABS.md](https://github.com/remotivelabs/openbsw/blob/remotive/main/REMOTIVELABS.md), and each change in its
commit messages. In short, compared with upstream the fork:

- lets the idle handler sleep on POSIX, so an idle BCM uses ~14 % of a core instead of ~92 %;
- makes a UDS ECU Reset actually reset the ECU (process exit on POSIX, MCU reset on the board);
- uses the AArch64 minimum pthread stack size on arm64 hosts;
- adds a second CAN bus, `CAN_1`: `vcan1` on POSIX, FlexCAN1 on the S32K148EVB;
- reads the POSIX CAN interfaces from `OPENBSW_CAN0_IF` and `OPENBSW_CAN1_IF` (and the frame format from
  `OPENBSW_CAN_FD`);
- keeps the S32K148 unsecured after programming;
- lets the build set the software version (`-DREFERENCE_APP_SW_VERSION`), override the platform feature options, and
  build an application from outside the tree (`-DREFERENCE_APP_APPLICATION_DIR`) in place of the demo, with its own
  `APP` logger component;
- lets the build set the name and the levels of the log (`-DREFERENCE_APP_NAME`, `-DREFERENCE_APP_LOG_LEVELS`) and,
  on POSIX, how many CAN frames the CAN task moves per run (`-DREFERENCE_APP_CAN_FRAMES_PER_RUN`).

None of these changes is specific to the BCM. What makes the referenceApp the BCM is `app/` and the build settings in
the `Dockerfile`: the BCM's feature options in `OPENBSW_OPTIONS`, its log name in `BCM_OPTIONS` and its log levels in
`BCM_LOG_LEVELS` (on the board also with `SOMEIP` and `UDP` off, see [HARDWARE.md](HARDWARE.md#known-behaviour)), and 8
CAN frames per run on POSIX, since the BCM sends all of its BodyCan frames in the same cycle.

## Configuration

| Environment variable | Default     | Meaning                                                     |
|----------------------|-------------|-------------------------------------------------------------|
| `OPENBSW_CAN0_IF`    | `drivercan` | SocketCAN interface for `DriverCan` (OpenBSW `busid::CAN_0`) |
| `OPENBSW_CAN1_IF`    | `bodycan`   | SocketCAN interface for `BodyCan` (OpenBSW `busid::CAN_1`)   |
| `OPENBSW_CAN_FD`     | `0`         | `1` sends CAN FD with BRS instead of classic CAN frames      |

The RemotiveCar `DriverCan` and `BodyCan` channels are classic CAN, so the transceivers run in classic mode by
default.

## Software version

The BCM reports its software version in UDS DID `0xF195` (system supplier ECU software version). The `Dockerfile`
derives it from what it builds: a hash of `app/` and the commit of the OpenBSW fork that `OPENBSW_REF` names, for
example `bcm-7bcfbbce+openbsw-f3f03331`. The same sources give the same version, and any change to them gives a new
one, so the version names the build a running BCM came from. The container and the board firmware built from the same
sources report the same version. The build prints it (`BCM software version: ...`), and
[test_bcm_diagnostics.py](../../../tests/pytest/test_bcm_diagnostics.py) reads it over UDS.

The build passes it to the referenceApp as `-DREFERENCE_APP_SW_VERSION`, which only `UdsSystem.cpp` uses, so a new
version recompiles one file.

## Running it on its own

To try the image without a topology, start a shell in it, create two `vcan` interfaces and run the BCM in the
background under `run-bcm` (the container's default command, which restarts it after a UDS ECU Reset). From the root of
this repository:

```bash
docker build -t bcm-openbsw models/bcm/openbsw
docker run --rm -it --cap-add NET_ADMIN bcm-openbsw bash
```

Then, in the container:

```bash
for i in drivercan bodycan; do ip link add $i type vcan && ip link set up $i; done
run-bcm &
candump bodycan &
cansend drivercan 065#01   # TurnStalk = left: TurnLightControl starts blinking on bodycan
```

A UDS ECU Reset restarts the BCM:

```bash
cansend drivercan 7E0#0211010000000000   # ECU Reset, hard reset -> 7E8 02 51 01 ..., then the BCM restarts
cansend drivercan 7E0#023E000000000000   # TesterPresent -> 7E8 02 7E 00 ...
```

The software version is longer than one CAN frame, so it needs ISO-TP flow control, which `isotpsend`/`isotprecv` from
can-utils provide. The BCM only takes frames padded to 8 bytes, hence `-p`:

```bash
isotprecv -s 7E0 -d 7E8 -p 00:00 drivercan & echo 22 F1 95 | isotpsend -s 7E0 -d 7E8 -p 00:00 drivercan
# -> 62 F1 95 followed by the version in ASCII
```

## Build layers

The `Dockerfile` builds in two steps, so that an edit to `app/` rebuilds in seconds instead of recompiling all of
OpenBSW: it first builds the stock referenceApp with the BCM's feature options in its own layer, then configures again
with `app/` as the application and rebuilds incrementally. Changing `OPENBSW_REF` or the feature options invalidates
the first layer and costs a full build.

## License

The BCM sources in `app/` (`Bcm`, `TurnSignals`, `Beams`, `Gears`) are MIT, like the rest of this
repository. `app/include/systems/DemoSystem.h` and `app/src/systems/DemoSystem.cpp` are modified copies of Eclipse
OpenBSW files and stay under OpenBSW's Apache License 2.0, as does the OpenBSW fork. [LICENSE](LICENSE) is that license,
and [NOTICE.md](NOTICE.md) has the OpenBSW attribution and the file-by-file list.

## Known limitations

- The container needs RemotiveBus (`vcan` networks). It does not work with the `can_over_udp` settings, since OpenBSW speaks
  SocketCAN, not CAN over UDP.
- The OpenBSW console reads from stdin; it is harmless but unused in the container.
- Building the image compiles OpenBSW from source the first time, which takes a few minutes; later builds that only
  touch `app/` are incremental. The same goes for the `board` target, which also downloads the Arm toolchain.
- The board runs classic CAN only, see [HARDWARE.md](HARDWARE.md).
