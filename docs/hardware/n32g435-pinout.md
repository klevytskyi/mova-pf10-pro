# Nations N32G435 — pinout reference

The feeder's main MCU. A lookup table for tracing module pads to MCU pins with a
multimeter.

Datasheet: https://www.nationstech.com/uploads/packs/1662531738522061.pdf
(87 pages; LQFP48 pinout is Figure 3-3 p.34, pin description Table 3-1 from p.36.)

The package on this board appears to be **LQFP48**, 7×7 mm. Pin 1 is marked by the
dimple at one corner — visible in `photos/unit-a/mainboard-top-in-case.jpg`. Numbering runs
counter-clockwise viewed from above, starting down the left edge.

Core: ARM Cortex-M4F. Peripherals relevant here: 3× USART, 2× UART, 1× LPUART,
2× I²C, 2× SPI.

## LQFP48 pin map

Transcribed from Figure 3-3.

| | | | |
|---|---|---|---|
| 1 VDD | 13 PA3 | 25 PB12 | 37 PA14 |
| 2 PC13-TAMPER-RTC | 14 PA4 | 26 PB13 | 38 PA15 |
| 3 PC14-OSC32_IN | 15 PA5 | 27 PB14 | 39 PB3 |
| 4 PC15-OSC32_OUT | 16 PA6 | 28 PB15 | 40 PB4 |
| 5 PD14-OSC_IN | 17 PA7 | 29 PA8 | 41 PB5 |
| 6 PD15-OSC_OUT | 18 PB0 | 30 PA9 | 42 PB6 |
| **7 NRST** | 19 PB1 | 31 PA10 | 43 PB7 |
| 8 VSSA | 20 PB2 | 32 PA11-USB_DM | **44 PD0-BOOT0** |
| 9 VDDA | 21 PB10 | 33 PA12-USB_DP | 45 PB8 |
| 10 PA0 | 22 PB11 | 34 PA13 | 46 PB9 |
| 11 PA1 | 23 VSS | 35 VSS | 47 VSS |
| 12 PA2 | 24 VDD | 36 VDD | 48 VDD |

## Serial pin pairs

Verified individually against Table 3-1 — the table's multi-line layout makes bulk
extraction unreliable, so each row below was read directly.

| Peripheral | TX | RX | Notes |
|---|---|---|---|
| **USART1** | **PA9 = pin 30** | **PA10 = pin 31** | Also the ROM bootloader's port |
| USART1 (remap) | PB6 = pin 42 | PB7 = pin 43 | PB7/RX confirmed; PB6/TX inferred from the standard pairing |
| **USART2** | **PA2 = pin 12** | **PA3 = pin 13** | |
| USART2 (alt) | PD14 = pin 5 | PD15 = pin 6 | Shares the oscillator pins |
| **USART3** | **PB10 = pin 21** | **PB11 = pin 22** | |

I²C, for the outside chance the module link is I²C rather than UART:

| Peripheral | SCL | SDA |
|---|---|---|
| I²C1 | PA9 alt / PB6 | PA10 alt / PB7 |
| I²C2 | PB10 = pin 21, PA9 = pin 30 | PB11 = pin 22, PA10 = pin 31 |

Note that PA9/PA10 and PB10/PB11 each serve both a USART and an I²C. Continuity
tracing alone will not distinguish the two — the capture will.

## What each pin does on this board

The starting point was the partial KiCad schematic of the **PF10A** in
[ArtNlk/mova_pf10a_firmware](https://github.com/ArtNlk/mova_pf10a_firmware) (read at
commit `0721511`, 2026-10-12). That board carries the same silkscreen as ours; see
[teardown.md](teardown.md#the-pf10a-uses-the-same-board). Each row was then checked
against the GPIO, ADC and I²C code in our own unit A dump, region A.

- **Code** is where our stock firmware configures or uses the pin. It confirms the
  pin and direction.
- **What the pin is wired to** comes from the PF10A schematic unless noted. Except for
  PB6, PB7, PA13, PA14, PB0 and PB1, nobody has traced these on a PF10 Pro.

| Pin | LQFP48 | Function | Code (region A) |
|---|---|---|---|
| PA0, PA1 | 10, 11 | Motor driver inputs, through 1 kΩ. One high drives, the other reverses, both high brakes | `0x08004C9C`, `0x08004A94` |
| PA2 | 12 | Motor current: ADC channel 3 across `Rcs1` (marked `R470`) | `0x08002874` |
| PA9 | 30 | Motor rotation sensor output. Input with pull-up, active low, debounced over 11 reads | `0x08005108` |
| PA15 | 38 | Rotation sensor power, high = on | `0x08005108`, `0x080051EC` |
| PB3 | 39 | Hopper IR emitter, high = on, pulsed only while measuring | `0x08003DE4` |
| PA4 | 14 | Hopper IR receiver, ADC channel 5 | `0x0800286A` |
| PA8 | 29 | Scale clock (HX712 `PD_SCK`) | `0x08005E30` |
| PB15 | 28 | Scale data (HX712 `DOUT`) | `0x08005678` |
| PA6 | 16 | Battery voltage through a divider, ADC channel 7 | `0x08002860` |
| PB4 | 40 | Mains present, high = yes, divided down from the 5 V input | `0x08002FFC` |
| PB8 | 45 | Clock chip SCL, bit-banged I²C | `0x08005490`, `0x0800C178` |
| PB5 | 41 | Clock chip SDA, bit-banged I²C | `0x08005490`, `0x0800C178` |
| PB9 | 46 | Clock chip interrupt, falling edge | `0x08005490` |
| PB10, PB11, PB12 | 21, 22, 25 | Button LED red, green, blue, each through an NPN transistor | `0x080042F0`, `0x08004444` |
| PB13 | 26 | Front button, low = pressed | `0x0800350C` |
| PC13 | 2 | Button on the underside (`S1`), low = pressed | `0x0800350C` |
| PA7 | 17 | Buzzer, through an NPN transistor | `0x080030A4` |
| PD14 | 5 | **Wi-Fi module power, high = on** | `0x08007034` off, `0x08007068` on |
| PB6, PB7 | 42, 43 | USART1 to the module. Traced on our board | `0x08006CAC` |
| PB0, PB1 | 18, 19 | UART4 on `上位机1`. Traced on our board | not initialised |
| PA13, PA14 | 34, 37 | SWD. Traced on our board | — |

PA12 (pin 33) is also read by the bootloader to choose between the two applications;
see [mcu-firmware-analysis.md](../protocol/mcu-firmware-analysis.md#q6-region-b).

Notes:

- **The MCU can cut the module's power.** The "on" routine configures the UART pins,
  drives PD14 high and enables USART1; the "off" routine does the reverse. To find out
  whether an offline module is unpowered or hung, measure its pad 15 (3.3 V) or PD14
  before power-cycling.
- **The clock chip answers at I²C address `0x32`** (`0x64` write, `0x65` read). That
  and the registers used (`0x17`, `0x1D`–`0x1F`, `0x30`–`0x32`) fit the RX8010 named in
  the PF10A schematic. Its part number has not been read off our board.
- **Green and blue were the open question** in the LED analysis. The PF10A schematic
  and its firmware both give PB11 = green and PB12 = blue. Neither was checked on ours.
- The scale is clocked 25 times per reading: 24 data bits plus one.

## Using this

Buzz each soldered module pad (9, 10, 11, 12, 13, and 3) through to an MCU pin, read
the pin number off the package, and look it up above.

- Module pads landing on **pin 12 + 13** → USART2. **21 + 22** → USART3.
  **30 + 31** → USART1 (unlikely; see below).
- The pin that maps to a **TX** is the MCU talking, so the module's **RX**, and vice
  versa. This resolves the direction ambiguity before any probing.
- Landing on a plain GPIO with no serial function tells us the link is bit-banged or
  that the pad carries status rather than data.

## The 烧录口 header is SWD

Measured on the board, reading from the silkscreen marker downward:

| Pad | Signal | LQFP48 pin |
|---|---|---|
| 1 | VDD | — |
| 2 | **PA14 = SWCLK** | 37 |
| 3 | **PA13 = SWDIO** | 34 |
| 4 | VSS | — |

PA13/PA14 are the SWD pins on any Cortex-M, so this is a standard 4-pin debug header,
not the USART1 ROM-bootloader interface. (An earlier guess here was the bootloader,
on the reasoning that the datasheet advertises USART1 programming. Production boards
generally use SWD instead.)

USART1 therefore is *not* accounted for by this header and remains a candidate for
the module link, alongside USART2 and USART3.

### What SWD gives us

More than flash programming:

- **Live debug.** Halt the core, read RAM, breakpoint on the USART peripheral and
  observe what the firmware actually transmits — decoding the protocol from the
  authoritative side rather than inferring it from captured traffic.
- **Firmware dump**, if flash readout protection is disabled. Many Chinese consumer
  products ship without it.

Any CMSIS-DAP, ST-Link V2 or J-Link probe works, driven by OpenOCD or pyOCD. The
N32G4 series is STM32-compatible enough that a generic `cortex_m` target usually
attaches.

### Measured: unit A, 2026-12-18 — readout protection is OFF

Dumped over SWD and verified. **Nothing was written to the MCU**: no reset, no
option-byte or protection commands — halt, memory reads, resume.

**Setup.** ST-Link V2 clone (firmware V2J37S7, USB `0483:3748`) on `烧录口1`, with
SWDIO, SWCLK and GND only. The ST-Link's 3V3 pin was left unconnected and the board
self-powered; target voltage read 3.29 V. OpenOCD 0.12 (Homebrew) with a bare
`cortex_m` target and no STM32 scripts —
[`tools/recon/n32g435-swd.cfg`](../../tools/recon/n32g435-swd.cfg). Two
tool notes: `hla newtap` is deprecated and errors in 0.12 (use `swd newdap` +
`dap create`); `st-info --probe` fails with `ENTER_SWD` error `0x09` when the board
is unpowered, and is unusable for this chip anyway.

**What was observed:**

| Item | Value |
|---|---|
| Core | Cortex-M4 r0p1, 6 breakpoints, 4 watchpoints |
| `0xE0042000` | `0x31544317` — an N32 id, not an ST one |
| Readout protection | **off** — flash reads back a valid vector table |
| Vector table | `200028a8 08000209 08000a15 080006ed 08000a11 0800030f 08000fe1 00000000` |
| Flash size | **128 KB** — a read at `0x08020000` returns error -4 even with good contacts |
| Last non-`FF` byte | `0x0801F8B7` |

**Layout of the image:**

| Range | Size | Content |
|---|---|---|
| `0x08000000`–`0x0800C800` | ~50 KB | region A: vector table + firmware, entropy 6.65 |
| `0x0800C800`–`0x08016000` | ~38 KB | erased (`FF`) |
| `0x08016000`–`0x0801F8B8` | ~38 KB, application at `0x08017000` | region B, entropy 5.79 |

Both regions contain the MIoT strings (`get_down`, `down`, `ok`, `result`,
`properties_changed`, `event_occured`, `DMIO`, `model`, `time`) — region A's table
around `0x0800C62F`, region B's around `0x0801E21F`. `mova` appears **only** in
region A (`0x0800C7D1`). Region B is a second,
Dreame-branded application, not an update slot: see
[mcu-firmware-analysis.md](../protocol/mcu-firmware-analysis.md#q6-region-b).

**Backup:** `~/mova-flash-backup/n32g435-unitA-20261218.bin` (plus `-pass2.bin` and
`.sha256`), sha256
`c0fee280182a0c2539f958f7a445a0d58903747d6f8798361c43444c6f0b6e3e`. Two full passes
identical, zero retries. Kept out of git like the module dumps. Two early bad reads in
the same folder are renamed `*.CORRUPT-do-not-use.bin`.

**Same application as the PF10A.** The dump published in
[ArtNlk/mova_pf10a_firmware](https://github.com/ArtNlk/mova_pf10a_firmware) is
byte-identical to unit A's from `0x08000000` to `0x08017018`: bootloader and the whole
of region A. The differences are in region B, plus 15 bytes in the boot and config
pages. So PF10A findings about region A apply here directly. Writing that image, or
unit A's, to another feeder is untested, and the last pages hold per-unit calibration.

This means the "no copy exists" warning below no longer holds **for unit A**. It still
holds for unit B until that MCU is dumped too, and whether one unit's image can be
written to the other is untested — treat the warning as standing.

### Getting a trustworthy dump with a hand-held probe

**Dumps were not repeatable at first, and the failure mode matters.** It was not bit
flips: the ST-Link occasionally **dropped a word inside a block read**, shifting the
rest of that block by 4 bytes. Majority-voting whole dumps is therefore invalid — four
reads produced 1,599 exact ties. Dropping the clock from 1 MHz to 200 kHz did not
help; fixing the contacts did.

The method that worked, in
[`tools/recon/chunkdump.py`](../../tools/recon/chunkdump.py): halt once, read 8 KB
chunks, re-read each until two consecutive reads match, run two full passes and
compare hashes. It drives OpenOCD over its TCL port (6666) and resumes the core in a
`finally`.

**Trap: a failing command in an OpenOCD `-c` chain aborts the rest of it.** A
`mdw` past the end of flash killed the chain, the trailing `resume` never ran, and the
feeder MCU sat halted for 1–2 minutes (idling in a delay loop at pc `0x0800bd8a`; no
harm done). Wrap risky commands in `catch {...}` and confirm with `targets` that the
state is `running` before disconnecting.

### ⚠️ Never unlock the chip

Reading over SWD is safe. **Changing readout protection is not** — on this MCU family
that triggers a **mass erase**, destroying the stock feeder firmware and the unit's
calibration. Restoring either from another unit's dump has never been tested, so treat
it as permanent.

If a tool reports the device as read-protected, stop. Do not accept its offer to
unlock, mass-erase, or "fix" the connection. Live debugging may still be available
even when flash reads are blocked.
