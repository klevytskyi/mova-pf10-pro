# MOVA PF10 Pro — local Home Assistant integration

Reverse engineering the **MOVA PF10 Pro** automatic pet feeder for **native LAN
control in Home Assistant**, with no cloud dependency.

> **Status: reverse engineering.** No working integration yet. The hardware is
> documented, the module datasheet is recovered and the protocol work is starting.
> Watch or contribute — see [Current state](#current-state).

## Why

The PF10 Pro ships as cloud-only, through the MOVAhome app. That means feeding your
pet depends on a vendor's servers staying up and staying friendly. This project aims
to make the feeder answer to your own network instead.

## The device

The PF10 Pro is internally a **Dreame AFF155** — MOVA is a Dreame sub-brand. There is
essentially nothing public about this board, so the documentation here is a
contribution in its own right.

| | |
|---|---|
| Main MCU | Nations **N32G435** (ARM Cortex-M4F) |
| Wi-Fi/BLE | **X-C13SG** module — SoC is a **TG7100C**, a BL602 clone |
| Display driver | Holtek HT16D13H |
| Board | `HT16D13H_宠物喂食器Dreame版(AFF155)_PWR_V22A 20240928` |

It is a **two-chip design**, which is what makes the project tractable: the N32G435
owns all the feeder logic — motor, load cell, portion counting — while the X-C13SG
only does networking. They talk over a handful of GPIO lines. Nothing about feeding
has to be reimplemented; that link is the whole game.

**That link speaks the Xiaomi MIoT serial protocol** — plain ASCII at 115200, a
published standard. Dispensing is one line: `down action 3 1 1 <portions>`. See
[device-map.md](docs/protocol/device-map.md) for what has been decoded so far.

Note for anyone probing: the link is **not** on the module's designated UART pins.
Those pads are unsoldered on this board — the host connection is on the bottom edge.

Full detail: [`docs/hardware/teardown.md`](docs/hardware/teardown.md) and
[`docs/hardware/module-x-c13sg.md`](docs/hardware/module-x-c13sg.md).

## Routes under evaluation

**~~Track A — LAN control over Wi-Fi~~ — ruled out.** Both units were scanned across
all 65535 TCP ports and answered on none, with no response to miIO, Tuya, mDNS or
SSDP either. The feeder is a pure outbound cloud client that listens on nothing, so
the app reaches it via the vendor's servers even when the phone is on the same
network. Details in [network-recon.md](docs/protocol/network-recon.md).

**Track A-BLE — untested.** The Wi-Fi module also carries BLE 5.0. If it exposes a
GATT control service, that would still be a no-hardware-mod path, and Home Assistant
speaks BLE natively. Needs someone with a phone and a BLE scanner next to a feeder —
**this is the single easiest way to contribute to this project right now.**

**Track B — replace the module firmware.** Decode the module↔MCU link, flash
**OpenBeken** onto the TG7100C, drive the stock MCU directly. Requires opening the
unit; entirely independent of the vendor thereafter.

**~~Track C — piggyback on the factory-test port~~ — ruled out.** The board carries
an unpopulated `上位机1` ("host computer") header on a dedicated UART4, which would
have been the least invasive route of all. It is dead: the peripheral is never
initialised in production firmware, both pins float, and nothing is emitted at any
baud rate. Documented in [factory-port.md](docs/protocol/factory-port.md) so nobody
repeats the investigation.

Note for anyone arriving with the usual assumption: **ESPHome cannot target this
chip**, and neither can LibreTiny. BL602 support comes from OpenBeken.

Replacing the N32G435's own firmware was considered and rejected — enormous effort
reimplementing motor control, portion counting and weighing, for no gain over Track B.

## Current state

- [x] Teardown, component identification
- [x] Module identified, datasheet recovered from the FCC filing, full pinout
- [x] SoC identified as BL602-class; firmware path settled on OpenBeken
- [x] Host link traced — USART1 on the MCU's PB6/PB7 remap, direction of both lines
      known, SWD port located
- [x] Factory-test port investigated and **ruled out** — UART4 not initialised
- [x] Network recon on both units — **no Wi-Fi local protocol**; Track A ruled out
- [x] BLE investigated via the flash image — **provisioning only** (`blelink_*`
      state machine, no GATT control service). Track A-BLE closed
- [x] Serial capture — link identified as **Xiaomi MIoT serial**, model
      `mova.feeder.q2401`
- [x] Dispense command decoded: `down action 3 1 1 <portions>`
- [x] Module simulator written — drive the MCU from Python, no firmware needed
- [x] **Simulator validated on hardware** — commanded a real dispense from a laptop,
      and enumerated all 19 properties, with nothing flashed
- [~] `drv_miotMCU` for OpenBeken — skeleton done, in its own repo
      (`drv-miot-mcu`); property mapping still to write
- [x] **Flash backup of the stock module image** — 2 MB read over UART0, two
      independent dumps byte-identical. Procedure in
      [flashing.md](docs/hardware/flashing.md)
- [ ] Integration

## Repository layout

```
docs/hardware/   Teardown notes, module pinout, photos, datasheet
docs/protocol/   Network recon and UART findings; captures/ holds raw logs
tools/recon/     Probe scripts
custom_components/mova_pf10_pro/   HA integration (placeholder)
openbeken/       Track B — driver plan for `drv_miotMCU`
```

## Contributing

Findings are as welcome as code — a capture from a different firmware revision, a
corrected pin, a photo of a board variant. If you own a PF10 Pro and are willing to
run the recon scripts in `tools/recon/`, that alone is useful.

**Scrub your captures before opening a PR.** Wi-Fi credentials, cloud tokens and
account identifiers travel over these links.

## Disclaimer

Opening the feeder voids your warranty, and writing to the module's flash can brick
it. Back up the original image before writing anything — it is the only route back to
stock and no public copy exists. This is independent work, not affiliated with or
endorsed by MOVA or Dreame.

## License

MIT — see [LICENSE](LICENSE).
