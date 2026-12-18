# AGENTS.md

Guidance for coding agents working in this repository.

## What this project is

Reverse engineering the **MOVA PF10 Pro** automatic pet feeder to get **native LAN
control in Home Assistant**, with no cloud dependency, released as open source.

Two physical units are involved. **Both are converted and run without the cloud**
(unit A since 2026-12-18):

| | Unit B, converted first | Unit A, converted second |
|---|---|---|
| Home Assistant name | MOVA PF10 Pro | MOVA PF10 Pro 2 |
| MQTT client | `mova_pf10_pro` | `mova_pf10_pro_2` |
| Calendar | `calendar.pet_feeding` | `calendar.pet_feeding_2` |
| MCU firmware backup | none | yes, outside this repo |

Status: **working local control on both units, end to end**. OpenBeken runs
on the module, joined to Wi-Fi, and `drv_miotMCU` relays MIoT commands to the stock
MCU. Verified on hardware: an HTTP request to the module produced
`result 2 1 0 1  4 1 0 0  3 5 0 5` from the MCU -- device fault normal, bowl 0 g,
portion 5 g. No cloud involved.

The driver starts automatically at boot from an `autoexec.bat` in the module's
LittleFS (`device/autoexec.bat` in the `drv-miot-mcu` repo, uploaded with
`curl -X POST --data-binary @autoexec.bat http://<device>/api/lfs/autoexec.bat`).
Home Assistant has status, battery, portion size, bowl weight, feed count, last
portions, an indicator-light switch, a dispense select, tare, a schedule text
entity, and a feed **event** carrying its trigger source (app / schedule /
button). `custom_components/` is an empty placeholder -- the integration is MQTT
autodiscovery, so it may never be needed. Tracks A and C are closed.

**Firmware updates no longer need the UART.** OTA works, but only by POSTing the
`.bin.xz.ota` to `/api/ota`; the "enter a URL" box (`/ota_exec?host=`) is a no-op
on BL602 and fails silently.

Unit B's module was restored to stock mid-investigation as a control and then
re-flashed, so its stock image is proven restorable from `~/mova-flash-backup/` --
see `docs/hardware/flashing.md`.

The HA side is described in `docs/home-assistant.md`, including the calendar
editor (`calendar.pet_feeding` + a sync script and automation) that renders
recurring events into the device's packed weekday schedule.

The stock MCU firmware (unit A) has been analysed in
`docs/protocol/mcu-firmware-analysis.md`. Read its recommendations before changing
`drv_miotMCU`.

Next steps: set the MCU clock promptly after a restart, block the raw commands that
erase schedules or enter the bootloader, and expose the fault bits in `2/2`.

## Hardware facts

Established from teardown photos and the module datasheet. Do not re-derive these;
see `docs/hardware/` for the full detail and provenance.

| Item | Value |
|---|---|
| Marketing name | MOVA PF10 Pro |
| Internal model | Dreame **AFF155** (MOVA is a Dreame sub-brand) |
| Board silkscreen | `HT16D13H_宠物喂食器Dreame版(AFF155)_PWR_V22A 20240928` |
| Main MCU | **Nations N32G435**, ARM Cortex-M4F |
| Display driver | Holtek **HT16D13H** |
| Wi-Fi/BLE module | **X-C13SG** (Shanghai ChipFresh), FCC ID `2A3M5-X-C13SG` |
| Module SoC | **TG7100C** — a BL602 clone. RISC-V, 160 MHz, 276 KB RAM, 2 MB flash |
| Module MAC (unit B) | `90:EB:48:xx:xx:xx` |
| App / cloud | MOVAhome, 2.4 GHz Wi-Fi only |

### The architecture that makes this tractable

The feeder is a **two-chip design**. The N32G435 runs all the feeder logic — motor,
load cell, portion counting, buzzer, display. The X-C13SG module only does
networking. They talk over a serial link.

The consequence: we never reimplement feeding logic. Everything the phone app can do
crosses that link, so owning the link is enough to own the device.

**The link is not on the module's designated UART pins.** UART0 (pins 6/7) and UART1
(pins 4/22) are unsoldered. Traced and confirmed:

| Module pin | MCU pin | Direction | Carries |
|---|---|---|---|
| 9 (GPIO12) | PB7 = `USART1_RX` | module → MCU | the module's **answers** |
| 10 (GPIO1) | PB6 = `USART1_TX` | MCU → module | the MCU's **polls** |

**USART1 on the PB6/PB7 remap, 115200 8N1**, with 100 Ω series resistors on both
lines. Note the MCU is the *master*: it polls with `get_down` and the module answers,
so cloud commands arrive as replies rather than pushes.

More generally: BL602 muxes any peripheral to any pin, and the module datasheet's pin
names reflect ChipFresh's reference firmware, not Dreame's. Never assume a pin's
function from the datasheet name on this board — pads 11/12/13 are still unverified.
See `docs/hardware/module-x-c13sg.md`.

The `烧录口1` header is the N32G435's **SWD port** (VDD / PA14 / PA13 / VSS). Reading
over it is safe; **changing readout protection mass-erases the stock firmware**, of
which no copy exists. Never unlock the chip.

**Do not conflate the two programming paths.** SWD reaches the *MCU* and is optional.
The *module* is a BL602-class part programmed over its ROM bootloader on **UART0**
(pads 2/6/7, all unconnected and therefore contention-free) — that is the path Track B
needs. See `docs/hardware/flashing.md`.

### Toolchain consequence — read this before suggesting ESPHome

The module is BL602-family. **ESPHome cannot target it**, and neither can LibreTiny
(which covers BK72xx and RTL87xx only). **OpenBeken is the firmware path**, since its
build matrix does include BL602/TG7100C. HA integration would then be over MQTT
autodiscovery.

Do not propose an ESPHome config for this device.

### The protocol is solved

The link speaks the **Xiaomi MIoT serial protocol** — plain ASCII, `\r`-terminated,
a published standard (Dreame renamed the `MIIO_` prefix to `DMIO_`). Device model is
`mova.feeder.q2401`; its published MIoT spec is a **stub**, so semantics came from
controlled captures instead.

Everything an integration needs is confirmed:

| Capability | Wire form |
|---|---|
| Dispense N portions | `down action 3 1 1 <N>` |
| Status | `2/1` — 1 normal, 2 feeding, 4 fault (`2/2` says which) |
| Bowl weight, grams | `4/1` |
| Portion size, grams | `3/5` (reported only; `3/4` is the bowl-full threshold) |
| Schedules | `3/6` — concatenated 5-byte records `days hh mm portions enabled`; **times are UTC**, days bit 6 = Monday … bit 0 = Sunday |
| Indicator light | `down set_properties 3 2 <0|1>` |
| Tare the scale | `down action 6 1 1 0` |
| Feed event | `event_occured 5 1` — trigger (2=app, **3=schedule**, 4=button), portions, timestamp |

Full detail in `docs/protocol/miot-serial.md` and `docs/protocol/device-map.md`.
Raw captures in `docs/protocol/captures/`.

## Candidate end-states

Not competitors — evaluate in order of decreasing reach.

- **~~Track A — LAN client over Wi-Fi~~. CLOSED.** Both units scanned across all
  65535 TCP ports: **zero open**, and silence to miIO, Tuya, mDNS and SSDP on UDP.
  The feeder is a pure outbound cloud client with no listening socket, so the app
  reaches it through the vendor cloud even on the same LAN. See
  `docs/protocol/network-recon.md`.
- **Track A-BLE — untested.** The module has BLE 5.0 and its datasheet advertises
  BLE data communication. If a GATT control service exists, that is still a
  no-hardware-mod path and HA speaks BLE natively. Needs a phone scan next to the
  feeder.
- **Track B — reflash the module, keep the stock MCU. ACTIVE, and proven.** OpenBeken
  runs on unit B and relays MIoT commands to the stock MCU over the remapped UART; a
  property read issued over HTTP came back answered. What remains is fleshing out
  `drv_miotMCU` and the HA integration. Requires opening each unit; immune to vendor
  changes. **Back up the stock flash first** — see `docs/hardware/flashing.md`, which
  covers the three traps that cost a day: the board's ~25 s power hold-up, building
  the image for the module's *actual* flash chip (a mismatched one writes, verifies
  and then boots to silence), and needing `--clean-build` or the SDK repackages a
  stale binary.
- **~~Track C — the `上位机1` factory-test port~~. CLOSED.** Traced to a dedicated
  UART4 (`GND / PB0 / PB1 / VDD`), which would have been the least invasive route.
  But UART4 is **not initialised in production firmware**: both pins float at ~0.5 V
  and nothing is emitted at any baud. Do not re-investigate. See
  `docs/protocol/factory-port.md`.

Rejected: replacing the N32G435 firmware. Enormous effort, no benefit over Track B.

## Repository layout

```
docs/home-assistant.md   Entities, schedules and the calendar editor
docs/hardware/     Teardown notes, module pinout, photos, datasheets
docs/protocol/     Network recon + UART protocol findings; captures/ holds raw logs
docs/superpowers/  Design specs from brainstorming sessions
tools/recon/       Probe scripts
custom_components/mova_pf10_pro/   HA integration (empty)
openbeken/         Track B — OpenBeken config and custom driver (empty)
```

## Working conventions

- **Documentation is the primary deliverable right now.** There is essentially
  nothing public on the AFF155. Board-level notes and a decoded protocol outlive any
  one integration, so record findings in `docs/` as they land, including the ones
  that turned out to be dead ends.
- **Separate observation from inference.** Write down what was measured and what was
  concluded from it. A guess recorded as fact costs hours later.
- **Redact before committing captures.** Wi-Fi credentials, cloud tokens, device
  tokens, and account identifiers pass over these links. Scrub them in
  `docs/protocol/captures/`.
- **Cite provenance for hardware claims** — datasheet page, photo, or measurement.
- Prefer `entity_id` over `device_id` in any Home Assistant YAML.

## Key references

- Module datasheet: `docs/hardware/x-c13sg-user-manual.pdf` (pinout is Table 1, p.7-8)
- FCC filing: https://fccid.io/2A3M5-X-C13SG
- OpenBeken: https://github.com/openshwprojects/OpenBK7231T_App
- BL602 flashing: `bflb-mcu-tool` (PyPI), `blflash`, or BLDevCube
- Prior art for Dreame local control: https://github.com/Tasshack/dreame-vacuum
