# The OpenBSW BCM on an S32K148EVB

The [OpenBSW BCM](README.md) also runs on an NXP S32K148EVB evaluation board, built from the same OpenBSW fork and BCM
application as the container. This page covers the hardware: what you need, how to wire the two CAN buses, and how to
build and flash the board. To run the board in the RemotiveCar topology, see
[instances/openbsw_board](../../../instances/openbsw_board/README.md).

## What you need

- An **NXP S32K148EVB** (tested with the S32K148EVB-Q176) and its **12 V power supply**.
- An **external CAN transceiver module** for the second bus, e.g. a TJA1051 breakout. The board has an onboard
  transceiver for one bus only.
- A **two-channel SocketCAN interface** on the host, e.g. a Kvaser, with its channels named after the buses,
  `drivercan` and `bodycan`, see [Name the host interfaces](#name-the-host-interfaces).
- **Termination**: 120 Ω at both ends of each bus. On a short bench bus with only the board and the host interface,
  one 120 Ω resistor per bus usually works, but two are correct.
- Docker, to build the firmware.

## The two CAN buses

The BCM reads the driver's inputs on `DriverCan` and drives the lights and the gear display on `BodyCan`. Both are
classic CAN at 500 kbit/s. The two buses use overlapping frame ids, so they must stay physically separate.

| Bus | OpenBSW | Controller | Board connection | Host |
|-----|---------|------------|------------------|------|
| `DriverCan` | `busid::CAN_0` | FlexCAN0 | onboard transceiver, connector J11: pin 1 CAN_H, pin 2 CAN_L, pin 4 GND | `drivercan` |
| `BodyCan` | `busid::CAN_1` | FlexCAN1 | external transceiver: TXD to J1-23 (PTA13, CAN1_TX), RXD to J5-8 (PTA12, CAN1_RX) | `bodycan` |

For `BodyCan`, wire the transceiver module's TXD, RXD and supply to the board, and its CAN_H and CAN_L to the
host interface. Connect the module's GND to the board's GND.

FlexCAN1 is not used by the stock OpenBSW referenceApp; the OpenBSW fork adds it (branch `feat/s32k148-flexcan1`, see
[The OpenBSW fork](README.md#the-openbsw-fork)).

## Name the host interfaces

The topology finds the host's CAN interfaces by name: `host_device` in
[instances/openbsw_board/main.instance.yaml](../../../instances/openbsw_board/main.instance.yaml) is `drivercan` for
`DriverCan` and `bodycan` for `BodyCan`. A CAN adapter's channels show up as `can0`, `can1` and so on, so rename them
after the buses, as RemotiveTopology recommends in
[Connect hardware](https://developer.remotivelabs.com/docs/remotive-topology/usage/hardware.md). An interface can only
be renamed while it is down:

```bash
sudo ip link set can0 down && sudo ip link set can0 name drivercan
sudo ip link set can1 down && sudo ip link set can1 name bodycan
```

Wire the channel you named `drivercan` to `DriverCan` and the one you named `bodycan` to `BodyCan`, see the table above.

These names last until the adapter is unplugged or the host restarts. To keep them, add a udev rule, which names the
channels every time the adapter is plugged in. With the adapter connected, look up its serial number, and check that
its channels tell themselves apart by `dev_port`:

```bash
udevadm info -a -p /sys/class/net/can0 | grep -m1 'ATTRS{serial}'
cat /sys/class/net/can0/dev_port /sys/class/net/can1/dev_port   # 0 and 1
```

Then create `/etc/udev/rules.d/70-remotive-car-can.rules`, with your adapter's serial number:

```
SUBSYSTEM=="net", ACTION=="add", ATTRS{serial}=="<serial>", ATTR{dev_port}=="0", NAME="drivercan"
SUBSYSTEM=="net", ACTION=="add", ATTRS{serial}=="<serial>", ATTR{dev_port}=="1", NAME="bodycan"
```

Load it with `sudo udevadm control --reload` and plug the adapter in again. If both channels have the same
`dev_port`, use another attribute from the `udevadm info` output that differs between them.

**CAN FD.** The board's FlexCAN driver is classic CAN only, and a classic controller answers every CAN FD frame with
an error frame. The board must not share a bus with CAN FD traffic. In RemotiveCar only `ChassisCan` is CAN FD, and
the board is not on it.

## Power

Power the board from the 12 V supply; the board's power jumpers (J8 and J18) select it by default. The BCM has only
been tested this way: USB power alone (J8 and J18 moved to 2-3) is not known to work with CAN. The USB cable to the
OpenSDA port is still needed for flashing.

## Build

The firmware is built in Docker, from the same `Dockerfile` as the container, with the `board` target. From this
directory:

```bash
docker build --target board --output type=local,dest=out .
```

This downloads the Arm GNU toolchain (the version OpenBSW's own development image uses), builds the `s32k148-freertos`
preset, and writes two files to `out/`:

- `bcm.srec`: the firmware, ready to flash.
- `bcm.version`: the software version that the BCM reports on UDS DID `0xF195`, e.g.
  `bcm-e1f00266+openbsw-f3f03331`. The container BCM built from the same sources reports the same version.

The build refuses to produce an image that would lock the chip: the S32K148's flash configuration field must leave it
unsecured (FSEC = 0xFE, branch `fix/s32k148-unsecured` of the OpenBSW fork). A secured chip locks out the OpenSDA
programmer until it is mass erased.

## Flash

Connect the board's OpenSDA USB port (J24, marked "SDA"). It shows up as a USB drive called `S32K148EVB`. Copy the
firmware to where the drive is mounted, for example on Ubuntu:

```bash
cp out/bcm.srec /media/$USER/S32K148EVB/
```

The drive takes the file and programs the chip; the board then restarts with the new firmware. `LASTSTAT.TXT` on the
drive reports the result. Some hosts keep showing the old directory listing until the drive is remounted, for
example with `udisksctl unmount -b <device>` and `udisksctl mount -b <device>`.

Use `cp` rather than a file manager: some file managers add hidden files that the programmer tries to flash.

## Check the board

With the host channels set up as classic CAN, the board is alive if it answers a UDS request on `DriverCan`. Read the
software version with `isotpsend`/`isotprecv` from can-utils (requests on `0x7E0`, responses on `0x7E8`, frames padded
to 8 bytes):

```bash
sudo ip link set drivercan down   # the bitrate can only be set while it is down
sudo ip link set drivercan up type can bitrate 500000 fd off
isotprecv -s 7E0 -d 7E8 -p 00:00 drivercan &
echo "22 F1 95" | isotpsend -s 7E0 -d 7E8 -p 00:00 drivercan
# 62 F1 95 followed by the version in ASCII, the same as out/bcm.version
```

You can leave the channels up: RemotiveBus reconfigures them from the platform when the topology starts.

## Known behaviour

- **Bus errors during resets.** A UDS ECU Reset restarts the MCU, which takes about 120 ms. While the board is down,
  nothing acknowledges the frames the host sends, so the host interface counts bus errors and may go error passive
  for a moment on both buses. It recovers when the board is back. A run of the test suite, which resets the BCM before
  most tests, leaves a few hundred bus errors in `ip -s -details link show drivercan`; that is expected.
- **Classic CAN only**, see above.
- **Ethernet** is built into the firmware because the OpenBSW S32K148 platform does not link without it. The BCM does
  not use it. Upstream's SOME/IP demo still runs on it and fails to send its announcements every second without a
  network link, so the board build turns off the `SOMEIP` and `UDP` log components; the console (the OpenSDA serial
  port, 115200 baud) shows the BCM's own messages. A single `ETHERNET: ERROR: ENET tx fifo is full` some 20 s after
  each start is left in.
