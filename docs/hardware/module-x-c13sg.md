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

Note the two separate UARTs. **UART0 (pins 6/7) is the application link to the
N32G435** — the interesting one. **UART1 (pins 4/22) is a debug console**, which on
BL602 SDK firmware typically emits a boot banner.

Pins 12 and 13 are status outputs to the host MCU, so the N32G435 learns about Wi-Fi
state over dedicated GPIOs rather than only over the serial link. Any replacement
firmware must drive these too, or the feeder may believe it is permanently offline.

## Entering flash mode

Standard BL602 ROM downloader procedure:

1. Pull **pin 2 (GPIO8) high** to 3.3 V
2. Pulse **pin 3 (RESET)** low, then release
3. Release GPIO8
4. Connect to **UART0** — module pin 7 (TX) → adapter RX, module pin 6 (RX) →
   adapter TX, common ground on pin 8
5. Flash at **2000000 baud** with `bflb-mcu-tool` (PyPI), `blflash` (Rust), or
   Bouffalo BLDevCube

**Back up the original 2 MB flash image before writing anything.** It is the only
route back to stock, and no public copy exists.
