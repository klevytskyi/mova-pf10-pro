[![Stand With Ukraine](https://raw.githubusercontent.com/vshymanskyy/StandWithUkraine/main/banner-direct-single.svg)](https://stand-with-ukraine.pp.ua)

# MOVA PF10 Pro — local Home Assistant integration

Reverse engineering the **MOVA PF10 Pro** automatic pet feeder for **native LAN
control in Home Assistant**, with no cloud dependency.

> **Status: working.** Two feeders run without the cloud: dispensing, schedules,
> bowl weight, battery and feed events are all in Home Assistant. It requires opening
> the feeder and replacing the Wi-Fi module's firmware. See
> [Current state](#current-state).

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
| Scale ADC / motor driver | HX712 / TC118AH |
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

## How it works

The Wi-Fi module is reflashed with **OpenBeken** plus a custom driver,
[`drv-miot-mcu`](https://github.com/klevytskyi/drv-miot-mcu). The feeder's own MCU
keeps its stock firmware and still does all the feeding. Home Assistant finds the
feeder over MQTT. Schedules are stored in the feeder, so they keep running if Home
Assistant or the network goes down. After a power loss they wait until the feeder is
online and has the time again.

- Opening the case and soldering: [opening-and-wiring.md](docs/hardware/opening-and-wiring.md)
- Flashing and backup: [flashing.md](docs/hardware/flashing.md)
- Entities, schedules and the calendar editor: [home-assistant.md](docs/home-assistant.md)

### Routes that were ruled out

- **LAN control with stock firmware:** no open TCP ports, and no reply to miIO, Tuya,
  mDNS or SSDP. See [network-recon.md](docs/protocol/network-recon.md).
- **BLE:** the stock image appears to use it for provisioning only. This comes from
  analysing the flash image, not from a live scan.
- **The factory-test port:** not initialised in production firmware. See
  [factory-port.md](docs/protocol/factory-port.md).

Note for anyone arriving with the usual assumption: **ESPHome cannot target this
chip**, and neither can LibreTiny. BL602 support comes from OpenBeken.

Replacing the N32G435's own firmware was considered and rejected — enormous effort
reimplementing motor control, portion counting and weighing, for no gain over
replacing the module firmware.

## Current state

Working on both units:

- [x] Dispensing, and taring the scale
- [x] Status, battery, portion size, bowl weight and eating sessions
- [x] Schedules, stored in the feeder and editable from Home Assistant
- [x] Feed events with their source: app, schedule or button
- [x] Firmware updates over the network

Still to do:

- [ ] Set the feeder's clock promptly after a restart
- [ ] Run the newest driver safety changes on hardware
- [ ] Publish the Home Assistant calendar script and automations
- [ ] Expose the individual fault bits

## Repository layout

```
docs/hardware/   Opening and wiring guide, flashing, module pinout, photos
docs/protocol/   Network recon and UART findings; captures/ holds raw logs
tools/recon/     Probe scripts
openbeken/       The original driver plan
```

## Related projects

- [ArtNlk/mova_pf10a_firmware](https://github.com/ArtNlk/mova_pf10a_firmware):
  replacement firmware for the main MCU of the MOVA PF10A, which uses the same board.
  Its schematic was the starting point for our
  [pin table](docs/hardware/n32g435-pinout.md#what-each-pin-does-on-this-board).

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

MIT — see [LICENSE](LICENSE). Product names and quoted firmware strings belong to their
owners.
