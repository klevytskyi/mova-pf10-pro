# X-C13SG Wi-Fi/BLE module

The networking half of the feeder. Everything here is from the manufacturer's user
manual, archived at `x-c13sg-user-manual.pdf` (obtained from the FCC filing, since
the vendor does not publish it openly).

- Vendor: Shanghai ChipFresh Internet of Things Technology Co., Ltd (`chipfresh.com`)
- FCC ID: `2A3M5-X-C13SG` — https://fccid.io/2A3M5-X-C13SG
- The FCC document is internally titled *"HF-LPX70 系列Wi-Fi_BLE_模块用户手册"*,
  indicating X-C13SG is a rebadge of the Hi-Flying HF-LPX70 series. Multiple module
  houses have filed under the same part name (RaymonIoT `2A8LU-X-C13SG`,
  ChipFresh/XinMiaoLink `2A3M5-X-C13SG`).

## The SoC: TG7100C

The manual states: *"TG7100C embedded, 32-bit RISC-V single-core processor, 160 MHz
CPU, 276 KB RAM, 128 KB ROM, 1 Kb eFuse"*, with 2 MB SPI flash and 2.7–3.6 V supply.

**TG7100C is a BL602 clone** (a Tmall/Tuya-badged variant) and flashes as a standard
BL602. Three independent confirmations:

1. 276 KB RAM is the BL602's exact SRAM figure — an ESP32-C3 has 400 KB.
2. Boot select is on **GPIO8**, which is the BL602's fixed boot strap.
3. The download UART is **RX=GPIO7 / TX=GPIO16**, the BL602 ROM bootloader's fixed
   UART0 assignment.

### Firmware implication

| Firmware | Supported? | Why |
|---|---|---|
| **OpenBeken** | **Yes** | Build matrix includes BL602 / TG7100C |
| ESPHome | No | Espressif targets only |
| ESPHome + LibreTiny | No | LibreTiny covers BK72xx and RTL87xx, not Bouffalo |
| Tasmota | No | No Bouffalo port |

OpenBeken it is. HA integration then arrives via MQTT autodiscovery. OpenBeken also
ships a **TuyaMCU driver** for exactly this topology (Wi-Fi module speaking serial to
a host MCU), which is a useful starting point even if the Dreame framing differs —
and adding a custom driver in C is well-trodden in that codebase.

## Pinout

23 pins. Reproduced from Table 1 of the manual. Physical layout is a top view with
the antenna at the top, which matches the orientation of `photos/mainboard-top.jpeg`
— so **pin 1 is the top-left pad**.

```
GND   1 ┤ ▓▓ antenna ▓▓ ├ 23  GND
IO8   2 ┤              ├ 22  IO17  UART1_TX (debug)
RST   3 ┤              ├ 21  IO20
IO11  4 ┤              ├ 20  IO21
IO14  5 ┤              ├ 19  IO2
RXD   6 ┤              ├ 18  IO0
TXD   7 ┤              ├ 17  IO22
GND   8 ┤              ├ 16  GND
        └ 9 10 11 12 13 14 15 ┘
        IO12 IO1 IO3 IO4 IO5 GND VCC
```

Left edge 8 pads, bottom edge 7 pads, right edge 8 pads. Body 15.5 × 21.0 mm
including the antenna keepout; 1.27 mm pad pitch.

| Pin | Name | Type | Function |
|---|---|---|---|
| 1, 8, 14, 16, 23 | GND | P | Ground |
| **2** | **GPIO8** | IPD | Internal 10K pull-down. Boot select: **Low = boot from flash, High = boot from external UART.** Factory programming only; leave unconnected in application |
| **3** | **RESET** | I, PU | Active-low reset input |
| 4 | UART1_RX / GPIO11 | I | 3.3 V TTL UART1 debug input. Also SPI, PWM |
| 5 | GPIO14 | IPU/O | SPI, DAC, ADC |
| **6** | **UART0_RX / GPIO7** | I | 3.3 V TTL UART0 communication input |
| **7** | **UART0_TX / GPIO16** | O, PU | 3.3 V TTL UART0 communication output |
| 9 | GPIO12 | I/O | SPI, PWM, ADC |
| 10 | GPIO1 | IPU/O | SPI, PWM |
| 11 | GPIO3 "Factory" | IPU | Hold low > 4 s then release → factory reset |
| 12 | GPIO4 "Ready" | O | 0 = boot-up OK, 1 = boot-up fail |
| 13 | GPIO5 "Link" | IPU/O | 0 = Wi-Fi connected to router, 1 = unconnected |
| 15 | +3.3V | P | Supply. External source should provide ≥ 500 mA |
| 17 | GPIO22 | IPU/O | SPI, PWM |
| 18 | GPIO0 | IPU/O | SPI, PWM |
| 19 | GPIO2 | I/O | SPI, PWM |
| 20 | GPIO21 | IPU/O | SPI, PWM |
| 21 | GPIO20 | IPU/O | SPI, PWM |
| 22 | UART1_TX / GPIO17 | O | 3.3 V TTL UART1 debug output |

The table above is the module vendor's reference design. **The PF10 Pro does not wire
it that way** — see the next section before probing anything.

## As actually wired in the PF10 Pro

Determined by inspecting solder fillets under magnification in
`photos/mainboard-top.jpeg`. Only these pads are soldered:

```
        connected            not connected
GND   1 ●                    2  IO8    (boot select)
RST   3 ●                    4  IO11   (UART1_RX)
GND   8 ●                    5  IO14
IO12  9 ●                    6  IO7    (UART0_RX)
IO1  10 ●                    7  IO16   (UART0_TX)
IO3  11 ●                    17 IO22
IO4  12 ●                    18 IO0
IO5  13 ●                    19 IO2
GND  14 ●                    20 IO21
VCC  15 ●                    21 IO20
GND  16 ●                    22 IO17   (UART1_TX)
GND  23 ●
```

Left edge: fillets on 1, 3, 8 only; pads 2, 4–7 sit over bare untinned board pads.
Right edge: corners 16 and 23 only. Bottom edge: all seven of 9–15 soldered.

**Neither UART0 nor UART1 reaches the host.** The link to the N32G435 is on the
bottom-edge pins instead. This is unsurprising: BL602 has a fully flexible GPIO
matrix, so any peripheral can be muxed to any pin, and the bottom edge faces the MCU
and routes more cleanly than the left edge.

Six signals are wired: RESET (3) plus GPIO12, GPIO1, GPIO3, GPIO4, GPIO5 (pins 9–13).

**Confirmed by tracing:** pads 9 and 10 are the data link, each behind a 100 Ω series
resistor.

| Module pin | MCU pin | MCU function | Direction |
|---|---|---|---|
| 9 (GPIO12) | PB7, LQFP48 pin 43 | `USART1_RX` | module → MCU, **commands** |
| 10 (GPIO1) | PB6, LQFP48 pin 42 | `USART1_TX` | MCU → module, **telemetry** |

Both land on one peripheral's TX/RX pair, so the link is **USART1 on the PB6/PB7
remap**. The MCU's TX facing the module's RX fixes the direction of each line.

Pads 11, 12 and 13 remain untraced — presumed status per the vendor names, but Dreame
ships custom firmware and BL602 muxes any peripheral to any pin, so that is a
hypothesis rather than a fact.

Note the 100 Ω resistors defeat a continuity-buzzer trace, since buzzers trigger below
~50 Ω. Measure resistance instead; the resistor pads are also easier probe points than
the module castellations. See `../protocol/uart.md`.

### Consequence for replacement firmware

Because Dreame moved the link off the module's default UART pins, **stock OpenBeken
cannot reach the MCU on this board**. Its BL602 HAL only chooses between `/dev/ttyS0`
and `/dev/ttyS1`, whose GPIOs come from the SDK's device tree:

| Device | rx | tx |
|---|---|---|
| ttyS0 | GPIO7 (pad 6) | GPIO16 (pad 7) |
| ttyS1 | GPIO3 | GPIO4 |

This board needs **rx = GPIO1 (pad 10), tx = GPIO12 (pad 9)** — neither matches, so the
firmware would run and never see a byte. `HAL_UART_Init` does take `txOverride` and
`rxOverride` arguments, but the BL602 implementation ignores them.

The fix is a device-tree edit rather than a code patch; see the `drv-miot-mcu`
repository. Worth knowing before assuming a build will just work.

### Two useful consequences

**Probing is harder.** Five unknown lines, and a USB-UART adapter reads one at a
time. A cheap 8-channel logic analyzer plus Sigrok/PulseView captures all five at
once and recovers the baud rate automatically. Strongly recommended.

**Flashing is easier.** Pins 2 (boot select), 6 and 7 (UART0) are electrically
floating, so the ROM bootloader's pins can be wired directly with no contention from
the board. The flash procedure below applies unchanged; just solder to the free
castellations.

Note also that pins 12 and 13 are status *outputs* to the MCU, so the N32G435 learns
Wi-Fi state over dedicated GPIOs and not only over the data link. Any replacement
firmware must drive these too, or the feeder may conclude it is permanently offline.

## Entering flash mode

The standard BL602 ROM downloader procedure, **as adjusted for this board** — see
[`flashing.md`](flashing.md) for the reasoning and the verified command lines.

1. Pull **pin 2 (GPIO8) high** to 3.3 V through a resistor. 10 kΩ works; 1 kΩ
   measures 3.0 V at the pad and also works.
2. Connect to **UART0** — module pin 7 (TX) → adapter RX, module pin 6 (RX) →
   adapter TX, common ground on pin 8. 3.3 V logic.
3. **Power-cycle the board and wait ≥30 s in the off state.** Do *not* pulse pin 3:
   RESET is wired to the N32G435, which drives it, so an adapter would be fighting
   the MCU. And the board keeps running for ~25 s after power is cut — a shorter
   cycle never resets the module, so GPIO8 is never sampled and the attempt fails
   in a way that mimics a wiring fault.
4. Flash at **115200 baud** with `bflb-mcu-tool` (PyPI). The prebuilt OpenBeken
   image needs its boot-header flash config patched first or the loader refuses
   it — this module's flash is a Zbit ZB25Q16B (jedec `5e4015`) driven in
   single-line mode, where OpenBeken's header assumes Winbond in QIO.

**Back up the original 2 MB flash image before writing anything.** It is the only
route back to stock, and no public copy exists.
