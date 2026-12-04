# RemotiveCar with the OpenBSW BCM on an S32K148EVB

This instance is the same topology as the [OpenBSW instance](../openbsw/README.md), except that the `BCM` is not a
container: it is the [OpenBSW BCM](../../models/bcm/openbsw/README.md) running on an NXP S32K148EVB board. RemotiveBus
bridges the topology's `DriverCan` and `BodyCan` networks to two host CAN channels, and the board sits on those two
physical buses.

> :link: [main.instance.yaml](main.instance.yaml)<br>
> :link: [BCM/external.instance.yaml](../ecus/BCM/external.instance.yaml) - the BCM marked as external: the topology runs nothing for it<br>
> :link: [HARDWARE.md](../../models/bcm/openbsw/HARDWARE.md) - the board: parts, wiring, build and flash

```mermaid
graph LR
    subgraph Topology
        SCCM[SCCM<br/>ECU mock]
        CONSUMERS[DIM, FLCM, RLCM, GWM]
    end
    BOARD[S32K148EVB<br/>OpenBSW BCM]

    SCCM -->|"<b>DriverCan</b><br/>host drivercan → J11 (FlexCAN0)"| BOARD
    BOARD -->|"<b>BodyCan</b><br/>J1-23/J5-8 (FlexCAN1) → host bodycan"| CONSUMERS
```

## Host setup
- `RemotiveTopology` <https://developer.remotivelabs.com/docs/remotive-topology/install>
- `RemotiveBus` <https://developer.remotivelabs.com/docs/remotive-bus/install>
- An S32K148EVB flashed with the BCM and wired to the host, see [HARDWARE.md](../../models/bcm/openbsw/HARDWARE.md).
  `DriverCan` goes to the host interface `drivercan` and `BodyCan` to `bodycan` (`host_device` in
  [main.instance.yaml](main.instance.yaml)). Naming the interfaces so is up to you: rename your CAN adapter's
  channels after the buses, see
  [HARDWARE.md](../../models/bcm/openbsw/HARDWARE.md#name-the-host-interfaces), or change `host_device` to the
  names they have.

RemotiveBus sets up both host channels from the platform when the topology starts, and reconfigures them if they are
already up with other settings. If it cannot, Docker reports that the network could not be created and the topology
does not start.

The platform declares `DriverCan` and `BodyCan` as classic CAN at 500 kbit/s, like the board. RemotiveBus may still
put the host channels in CAN FD mode, with the data bitrate equal to the bitrate; the topology then sends classic
frames on them, which the board accepts.

## Getting started
In order to run the commands in the sections below, first navigate to the root of this repository.

### Build
```bash
remotive topology build -f instances/openbsw_board/main.instance.yaml build
```

### Run
```bash
docker compose -f build/remotive_car_openbsw_board/docker-compose.yml --profile jupyter --profile 3dcar up -d --build
```

The topology runs in the background, so the commands below can be run in the same terminal.

Browse to [http://localhost:8888/lab?token=remotivelabs](http://localhost:8888/lab?token=remotivelabs) to drive the
inputs from the notebook, and to [http://localhost:3000](http://localhost:3000) for the 3D car. The lights now come
from the board.

### Test
With the topology running:

```bash
docker compose -f build/remotive_car_openbsw_board/docker-compose.yml --profile tester run --rm --no-deps --build tester
```

The tester is the one of the [OpenBSW instance](../openbsw/README.md#differences-from-the-python-bcm): a `TESTER` ECU on
`DriverCan`, which resets the BCM with a UDS ECU Reset before the tests that depend on its state. Here the reset goes
out on `drivercan` and resets the board's MCU. The same tests pass, and the software version test reads the version the
board was built with.

Use `--no-deps` against a running topology: starting the tester with `up` would also start the services it depends on,
and recreate those whose configuration changed.

Each reset leaves bus errors in the host channels' error counters while the board restarts, see
[HARDWARE.md](../../models/bcm/openbsw/HARDWARE.md#known-behaviour).

### Stop
```bash
docker compose -f build/remotive_car_openbsw_board/docker-compose.yml --profile jupyter --profile 3dcar --profile tester down
```
