# RemotiveCar OpenBSW instance

This instance is the same topology as the [hello world instance](../hello_world/README.md), except that the `BCM` is an
[Eclipse OpenBSW](https://github.com/eclipse-openbsw/openbsw) application instead of a python behavioral model, and the
`BMS` is a mock. The BCM is a port of the python BCM's behaviour, see [models/bcm/openbsw](../../models/bcm/openbsw/README.md)
for what it does and how it is built.

> :link: [main.instance.yaml](main.instance.yaml)<br>
> :link: [BCM/openbsw.instance.yaml](../ecus/BCM/openbsw.instance.yaml) - the BCM running OpenBSW<br>
> :link: [BCM/python.instance.yaml](../ecus/BCM/python.instance.yaml) - the BCM running the python model, for comparison

## How the BCM is connected to the buses

The python and FMU BCMs are gRPC clients of a RemotiveBroker inside the `BCM` ECU. The OpenBSW BCM has no broker: its
instance file declares the ECU with a `container:` directly, which replaces the BCM RemotiveBroker and attaches the
container to the ECU's CAN networks. RemotiveBus gives the container the SocketCAN interfaces `drivercan` and
`bodycan`, and OpenBSW's `SocketCanTransceiver` opens them.

```mermaid
graph LR
    SCCM[SCCM<br/>ECU mock]
    subgraph BCM
        APP[OpenBSW app]
    end
    CONSUMERS[DIM, FLCM, RLCM, GWM]

    SCCM -->|"<b>DriverCan</b><br/><small>stalks, buttons, pedals, steering</small>"| APP
    APP -->|"<b>BodyCan</b><br/><small>light control, gear, pedal and steering info</small>"| CONSUMERS
```

## Host setup
- `RemotiveTopology` <https://developer.remotivelabs.com/docs/remotive-topology/install>
- `RemotiveBus` <https://developer.remotivelabs.com/docs/remotive-bus/install>. This instance requires RemotiveBus
  `vcan` networks; the `can_over_udp` settings do not work with it, since OpenBSW speaks SocketCAN.

## Getting started
In order to run the commands in the sections below, first navigate to the root of this repository.

### Build
```bash
remotive topology build -f instances/openbsw/main.instance.yaml build
```

### Run
```bash
docker compose -f build/remotive_car_openbsw/docker-compose.yml --profile jupyter --profile 3dcar up -d --build
```

The topology runs in the background, so the commands below can be run in the same terminal. The first `--build`
compiles OpenBSW from source, which takes a few minutes.

Browse to [http://localhost:8888/lab?token=remotivelabs](http://localhost:8888/lab?token=remotivelabs) to drive the
inputs from the notebook, and to [http://localhost:3000](http://localhost:3000) for the 3D car, which shows the lights,
the gear and the driver inputs. Use [RemotiveStudio](https://developer.remotivelabs.com/docs/remotive-studio) to view
the frames. The BCM logs its state changes:

```bash
docker compose -f build/remotive_car_openbsw/docker-compose.yml logs -f bcm
```

### Test
With the topology running:

```bash
docker compose -f build/remotive_car_openbsw/docker-compose.yml --profile tester run --rm --no-deps --build tester
```

Use `--no-deps` against a running topology: starting the tester with `up` would also start the services it depends on,
and recreate those whose configuration changed.

This instance runs the same [tests](../../tests) as the hello world instance, since the tests only use the CAN
interface of the `BCM` and not its implementation. The exceptions are described below.

### Stop
```bash
docker compose -f build/remotive_car_openbsw/docker-compose.yml --profile jupyter --profile 3dcar --profile tester down
```

## Differences from the python BCM

- **Reset with UDS instead of the control plane.** The tests reset the BCM before every test that depends on its
  state. The python and FMU models are rebooted with a `RebootRequest` on the control plane. The OpenBSW BCM has no
  control plane and is reset the way a real ECU is, with a UDS ECU Reset over ISO-TP on `DriverCan`
  (`--bcm_reset=uds`, see [bcm_reset.py](../../tests/pytest/bcm_reset.py)). UDS goes straight to the bus with
  [udsoncan](https://github.com/pylessard/python-udsoncan), not through the broker, so the tester is a `TESTER` ECU
  on `DriverCan` instead of a plain container, see
  [tester_openbsw.instance.yaml](../../tests/tester_openbsw.instance.yaml).
- **UDS diagnostics.** With a tester on the bus, the suite also reads the BCM's software version from DID `0xF195`
  ([test_bcm_diagnostics.py](../../tests/pytest/test_bcm_diagnostics.py)); it is skipped for the python and FMU BCMs,
  which do not speak UDS.
- **No ping and no emergency mode.** Both need the control plane. The two tests are deselected by
  [tester_openbsw.instance.yaml](../../tests/tester_openbsw.instance.yaml), and the `Emergency Mode` button in the
  Jupyter notebook does nothing in this instance.

To run the tests from the host instead, with the topology running, the broker port published by the topology and
RemotiveBus' host side interface of `DriverCan`, `vdrivercan`:

```bash
cd tests
uv run pytest --broker_url=http://localhost:50051 --bcm_reset=uds --can_channel=vdrivercan \
  --deselect "pytest/test_ping.py::test_ping_topology[BCM]" \
  --deselect pytest/test_simulate_driver.py::test_emergency
```
