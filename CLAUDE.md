# CLAUDE.md

Guidance for Claude Code when working in this repository.

## What this project is

Reverse engineering the **MOVA PF10 Pro** automatic pet feeder to get **native LAN
control in Home Assistant**, with no cloud dependency, released as open source.

Two physical units are involved:

- **Unit A — intact.** Stays on stock firmware and the MOVAhome cloud. Used for
  network reconnaissance and as the behavioural reference ("what does a working
  feeder do?").
- **Unit B — torn down.** The modification target. Board is out of the case and
  accessible.

Status: **reverse engineering. No integration code exists yet.** Everything in
`custom_components/` and `openbeken/` is an empty placeholder.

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
| 9 (GPIO12) | PB7 = `USART1_RX` | module → MCU | commands |
| 10 (GPIO1) | PB6 = `USART1_TX` | MCU → module | telemetry |

So it is **USART1 on the PB6/PB7 remap**, with 100 Ω series resistors on both lines.
Baud unknown; 115200 (USART1) and 9600 (if LPUART, also on these pins) are the
candidates.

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
- **Track B — reflash the module, keep the stock MCU.** Decode the USART1 link, put
  OpenBeken on the TG7100C, drive the N32G435 directly. Requires opening each unit;
  immune to vendor changes. Carries brick risk.
- **~~Track C — the `上位机1` factory-test port~~. CLOSED.** Traced to a dedicated
  UART4 (`GND / PB0 / PB1 / VDD`), which would have been the least invasive route.
  But UART4 is **not initialised in production firmware**: both pins float at ~0.5 V
  and nothing is emitted at any baud. Do not re-investigate. See
  `docs/protocol/factory-port.md`.

Rejected: replacing the N32G435 firmware. Enormous effort, no benefit over Track B.

## Repository layout

```
docs/hardware/     Teardown notes, module pinout, photos, datasheets
docs/protocol/     Network recon + UART protocol findings; captures/ holds raw logs
docs/superpowers/  Design specs from brainstorming sessions
tools/recon/       Probe scripts
custom_components/mova_pf10_pro/   Track A — HA integration (empty)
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
