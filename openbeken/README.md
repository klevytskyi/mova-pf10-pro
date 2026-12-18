# OpenBeken driver plan — `drv_miotMCU`

> **Historical.** The driver is written and lives in
> [`drv-miot-mcu`](https://github.com/klevytskyi/drv-miot-mcu). Since this plan was
> written, a separate MIoT driver was proposed upstream in
> [OpenBK7231T_App#2352](https://github.com/openshwprojects/OpenBK7231T_App/pull/2352).

Replacement firmware for the X-C13SG has to implement the **module half of the MIoT
serial protocol**: answer the MCU's `get_down` polls, issue `down` commands when Home
Assistant asks for something, and absorb the state the MCU pushes back.

**No such driver exists in OpenBeken today**, so this would be a novel contribution
rather than a local hack — worth upstreaming.

## Precedent in the codebase

OpenBeken already carries drivers for exactly this shape of problem — a Wi-Fi module
speaking a vendor serial protocol to a host MCU:

| Driver | Size | Note |
|---|---|---|
| `src/driver/drv_tuyaMCU.c` | 88 KB | The big one. Tuya's binary serial protocol |
| `src/driver/drv_girierMCU.c` | **14.5 KB** | Much closer in scale to what we need — the better template |
| `src/driver/drv_uart.c` | — | Shared UART plumbing both build on |

Our protocol is ASCII and line-oriented rather than binary and checksummed, so
`drv_miotMCU` should land nearer girierMCU's size than tuyaMCU's.

## Registration

Drivers are entries in a table in `src/driver/drv_main.c`, each with a
`//drvdetail:{...}` JSON comment that feeds the documentation. An entry supplies the
driver name plus function pointers for init, per-second tick, quick tick, stop,
channel-changed and Home Assistant discovery.

Adding one means: a `.c`/`.h` pair in `src/driver/`, one table entry, and a build
flag.

## Building without a toolchain

Fork `openshwprojects/OpenBK7231T_App`, add the driver, open a PR — **GitHub Actions
builds firmware for every platform automatically**, including BL602, and the
artifacts are downloadable from the PR. No local toolchain, no SDK submodules.

`platforms/<platform>/pre_build.sh` exists for patching SDK sources when needed;
we should not need it.

## Home Assistant integration

Two routes, and the first is better than the MQTT assumption this project started with:

- **`ESPHomeAPI` driver** — OpenBeken can speak the native ESPHome API, so the feeder
  would appear in HA as an ESPHome device. No broker, no autodiscovery topics.
- **MQTT autodiscovery** — the conventional OpenBeken path, fine if a broker already
  exists.

## What the driver must do

Derived from captured traffic; see [`../docs/protocol/miot-serial.md`](../docs/protocol/miot-serial.md)
and [`../docs/protocol/device-map.md`](../docs/protocol/device-map.md).

1. **Answer `get_down` within ~200 ms**, with either a queued command or `down none`.
   This is the hot path and everything else hangs off it.
2. **Serve housekeeping**: `net` → `cloud`, `time posix` → epoch plus offset, `model`,
   `version`, `mac`, `mcu_version` → `ok`. A feeder whose MCU believes it is offline
   may refuse to run its schedules, so the network state must stay plausible.
3. **Announce link-up at boot** — `down DMIO_net_change offline`, then `local`, then
   `cloud`, mirroring the stock module.
4. **Consume `result`, `properties_changed` and `event_occured`**, answering `ok`, and
   map them onto channels: status, bowl weight, portions, feed events.
5. **Expose commands**: dispense (`down action 3 1 1 <n>`), indicator light
   (`set_properties 3 2`), portion size (`3 5`/`3 4`), schedules (`3 6`), scale tare
   (`action 6 1 1 0`).

Note Dreame renamed Xiaomi's `MIIO_` prefix to `DMIO_`. A general MIoT driver should
accept both.

## Validate before writing any C

[`../tools/miot_module_sim.py`](../tools/miot_module_sim.py) implements this same
module half in Python, driving the MCU over a USB-UART adapter while the real module
sits parked in ROM download mode. It proves the protocol end to end — including a
real dispense — with nothing flashed and nothing at risk.

Get that working first. The driver then becomes a port of logic already demonstrated
on hardware, rather than protocol and firmware debugged at the same time.
