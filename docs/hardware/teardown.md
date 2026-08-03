# Teardown — MOVA PF10 Pro mainboard

Everything below is read off the two board photographs in `photos/`, taken from a
unit disassembled in August 2026. Chinese silkscreen is translated inline.

## Identification

The board silkscreen reads:

```
HT16D13H_宠物喂食器Dreame版(AFF155)_PWR_V22A 20240928
```

Translating: *"pet feeder, Dreame version (AFF155), power board, V22A, 2024-09-28."*

So the MOVA PF10 Pro is internally a **Dreame AFF155**. MOVA is a Dreame sub-brand
launched in 2024, which is consistent — and it means Dreame ecosystem tooling and
prior art are worth checking before assuming this device is unique.

`HT16D13H` in the board name is the Holtek LED display driver, a common Chinese
convention of naming the board after its display controller.

A white QR label on the underside reads `0xbd192dbc` / `250314` — likely a unit
serial and a 2025-03-14 manufacturing date.

## Major components

| Ref | Part | Role |
|---|---|---|
| U7 (large QFP) | **Nations N32G435** | Main MCU, ARM Cortex-M4F. Runs all feeder logic |
| (shielded module) | **X-C13SG** | Wi-Fi b/g/n + BLE 5.0. See `module-x-c13sg.md` |
| — | **HT16D13H** | LED display driver (board namesake) |
| U8 | AVILINC 74HC.. | Logic buffer |
| U1 (SOP-8) | marked `HT66..`/`CD..` | Unidentified — likely load-cell amplifier (HX711-class) |
| LS1 | Buzzer | Audible alerts |
| CE1/CE3/CE5 | Electrolytics incl. 470µF 10V | Power filtering |

The Nations N32G435 is a Chinese STM32 work-alike — Cortex-M4F, ~108 MHz. Relevant
later if we ever want to read its firmware, though that is explicitly out of scope.

## Connectors (translated silkscreen)

| Silkscreen | Translation | Notes |
|---|---|---|
| 称重1 | Weighing 1 | Load cell for the stainless bowl |
| 电机1 | Motor 1 | Dispensing auger motor |
| 喇叭1 | Speaker 1 | Voice recording playback |
| 光电开关1 | Photoelectric switch 1 | Optical sensor — food-level or dispense verification |
| 电池1 | Battery 1 | Backup batteries (dual power supply) |
| 接收1 | Receiver 1 | IR receiver, likely paired with the photoelectric switch |
| DC1 | DC jack | Mains adapter input |

**J1** is a second unpopulated footprint, a 2-pin connector between the `喇叭1` and
`光电开关1` labels. Which of the two it belongs to is not resolvable from the photo.

## Headers of interest

Two unpopulated headers are broken out on the board, both of obvious value:

- **烧录口1** — *"programming / flash port 1"*, a 4-pad header near board centre.
  **Measured: it is the N32G435's SWD debug port.** Reading from the silkscreen
  marker downward: `VDD`, `PA14` (SWCLK), `PA13` (SWDIO), `VSS`. This gives live
  debug access to the main MCU and possibly a firmware dump — see
  `n32g435-pinout.md`, including the warning about never unlocking the chip.
- **上位机1** — *"host computer 1"*. A **4-pad unpopulated** wire-to-board footprint
  at bottom centre, with two mechanical hold-down tabs. `上位机` is standard Chinese
  industrial usage for the PC side of a PC↔device link (its counterpart is `下位机`,
  the embedded MCU), so this is the **factory test and calibration port** — where a
  PC connects on the line to exercise the motor, calibrate the load cell and write
  serial numbers. Four pins on such a port means **VCC, GND, TX, RX**.

  Not a camera connector, despite being the most conspicuous unpopulated port. Four
  pins is far too few (DVP needs ~15, MIPI CSI 8+ just for lanes), the footprint is
  wire-to-board rather than an FPC/ZIF socket, the N32G435 has no DCMI/DVP
  peripheral, and its SRAM could not hold a frame.

  **Worth probing.** A factory-test UART talks directly to the MCU that runs the
  feeder, bypassing the Wi-Fi module. If it exposes a usable command set it opens a
  route that avoids reflashing entirely — wire an ESP32 to this port, leave the
  X-C13SG stock, and gain local control alongside a still-working app. Speculative
  until characterised: such ports are sometimes write-only diagnostics.

  Trace it to find the peripheral. USART1 is taken by the module, so expect USART2
  (LQFP48 pins 12/13) or USART3 (pins 21/22).

Also present: `S1` tact switch (manual feed / pairing), `LD1`/`LD2` LEDs, and a
`2303.B` FPC connector for the display.

## Open questions

- [x] `烧录口1` identified as the N32G435's SWD port (VDD / PA14 / PA13 / VSS)
- [x] Module pads 9 and 10 traced to MCU PB7/PB6 — USART1 remap. See
      `../protocol/uart.md`
- [ ] Trace `上位机1` to its MCU pins — which USART, and is there a live command set?
- [ ] Trace module pads 11, 12, 13 — confirm or refute the vendor's status-pin names
- [ ] What is U1? Confirms whether the load cell is read by a dedicated ADC
- [ ] Which connector does the unpopulated J1 footprint serve?
- [ ] Confirm by continuity that module pads 2, 4–7 and 17–22 are genuinely
      unrouted, not merely unsoldered with a trace present
