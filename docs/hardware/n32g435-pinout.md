# Nations N32G435 — pinout reference

The feeder's main MCU. A lookup table for tracing module pads to MCU pins with a
multimeter.

Datasheet: https://www.nationstech.com/uploads/packs/1662531738522061.pdf
(87 pages; LQFP48 pinout is Figure 3-3 p.34, pin description Table 3-1 from p.36.)

The package on this board appears to be **LQFP48**, 7×7 mm. Pin 1 is marked by the
dimple at one corner — visible in `photos/mainboard-top.jpeg`. Numbering runs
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

## Using this

Buzz each soldered module pad (9, 10, 11, 12, 13, and 3) through to an MCU pin, read
the pin number off the package, and look it up above.

- Module pads landing on **pin 12 + 13** → USART2. **21 + 22** → USART3.
  **30 + 31** → USART1 (unlikely; see below).
- The pin that maps to a **TX** is the MCU talking, so the module's **RX**, and vice
  versa. This resolves the direction ambiguity before any probing.
- Landing on a plain GPIO with no serial function tells us the link is bit-banged or
  that the pad carries status rather than data.

## The 烧录口 header, explained

The datasheet states: *"The Bootloader is stored in the system memory and can program
the flash memory through USART1 or USB interface."*

That makes the 4-pad `烧录口1` header almost certainly **BOOT0 (pin 44), USART1_TX
(PA9, pin 30), USART1_RX (PA10, pin 31), and GND** — exactly four signals, exactly
the factory-programming interface for this MCU. Worth confirming by continuity, and
if correct it is a route to dumping the MCU firmware, which would document the
protocol from the other side.

It also implies the module link is **not** on USART1, since that peripheral is spoken
for. USART2 or USART3 is the likelier landing.
