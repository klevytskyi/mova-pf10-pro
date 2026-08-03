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
| 光电补光1 | Photoelectric 1 | Optical sensor — food-level or dispense verification |
| 电池1 | Battery 1 | Backup batteries (dual power supply) |
| 接收1 | Receiver 1 | IR receiver, likely the food-level detector pair |
| DC1 | DC jack | Mains adapter input |

## Headers of interest

Two unpopulated headers are broken out on the board, both of obvious value:

- **烧录口1** — *"programming / flash port 1"*, a 4-pad header near board centre.
  Since the module's UART0 and boot-select pads are unsoldered (see
  `module-x-c13sg.md`), this serves the **N32G435**. The N32G435 ROM bootloader
  programs over USART1, so the four pads are most likely **BOOT0, PA9 (USART1_TX),
  PA10 (USART1_RX), GND** — see `n32g435-pinout.md`. Not a route to the Wi-Fi module,
  but potentially a route to dumping the MCU firmware, which would document the
  protocol from the other side.
- **上位机1** — *"host computer 1"*, a 4-pin header at bottom centre. In Chinese
  embedded usage 上位机 means the host/PC side of a link, so this is most likely a
  factory-test or debug UART, plausibly on the N32G435 rather than the module.

Also present: `S1` tact switch (manual feed / pairing), `LD1`/`LD2` LEDs, and a
`2303.B` FPC connector for the display.

## Open questions

- [ ] Confirm `烧录口1` goes to the N32G435 and identify it as SWD or UART bootloader
- [ ] Trace module pins 9–13 to their N32G435 pins — identifies which MCU peripheral
      is on the other end, and so whether the link is UART, I²C or bit-banged
- [ ] What is U1? Confirms whether the load cell is read by a dedicated ADC
- [ ] What does `上位机1` connect to?
- [ ] Confirm by continuity that module pads 2, 4–7 and 17–22 are genuinely
      unrouted, not merely unsoldered with a trace present
