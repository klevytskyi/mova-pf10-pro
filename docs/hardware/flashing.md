# Backing up and flashing the X-C13SG module

The module is a BL602-class part (TG7100C), so it programs over its **ROM bootloader
on UART0** — nothing to do with the `烧录口1` SWD header, which belongs to the
N32G435 and is a separate, optional investigation.

> ## ⚠️ Back up first, always
>
> The stock 2 MB image is the **only** route back to a working feeder. No public copy
> exists, Dreame does not publish one, and a bad write leaves a feeder that cannot be
> restored. Read and verify the dump before writing anything.
>
> The image contains the device's **provisioned Wi-Fi credentials and cloud keys**.
> `*.bin` is gitignored; keep it out of the repository and out of any issue report.

## Why this is the easy part

Every pin the ROM bootloader needs is **unconnected on this board** — pads 2, 6 and 7
sit over bare footprint (see [`module-x-c13sg.md`](module-x-c13sg.md)). Nothing else
drives them, so there is no bus contention, unlike the data lines on pads 9 and 10.

| Module pad | Signal | Connect to |
|---|---|---|
| 2 | GPIO8 — boot select | 3.3 V **through a 10 kΩ resistor** |
| 6 | UART0_RX (GPIO7) | adapter **TX** |
| 7 | UART0_TX (GPIO16) | adapter **RX** |
| 8 or 14 | GND | adapter GND |

3.3 V logic. Do not use a 5 V adapter.

Note this is the one operation where connecting the adapter's TX **is** correct —
pad 6 is a module input and nothing else drives it.

## Entering download mode

BL602 samples GPIO8 at reset: high means "boot from external UART".

**Power-cycle the board rather than pulsing pad 3.** Pad 3 is RESET and *is* wired to
the MCU, which drives it — pulling it low with an adapter would fight the MCU's
driver, exactly the contention problem to avoid. Cycling board power achieves the
same thing with nothing in opposition.

1. Wire GPIO8 (pad 2) to 3.3 V through 10 kΩ, leaving it held high.
2. Power the board off, then on.
3. The module boots into the ROM downloader instead of its firmware. The MCU will
   keep polling `get_down` and get no answer — harmless.

## Reading the image

**BLDevCube** (Bouffalo Lab's own tool), advanced view → Flash tab:

- port: your adapter
- start offset `0x0`, length `0x1FFFFF` (2 MB)
- **baud 200000** — the 2000000 default is widely reported as too fast for a reliable
  read; a truncated or corrupt backup is worse than none

Command-line alternative: [`bflb-mcu-tool`](https://pypi.org/project/bflb-mcu-tool)
from PyPI, which exposes the same functions as DevCube's MCU view.

```bash
pip install bflb-mcu-tool
```

### Verify before trusting it

A dump that silently truncated is indistinguishable from a good one until the moment
you need it. Check:

- File is exactly **2097152 bytes**.
- It is not uniformly `00` or `FF`.
- `strings` finds plausible content — the model `mova.feeder.q2401`, an SSID, or
  Bouffalo SDK identifiers.
- **Read it twice and compare hashes.** Two identical dumps at 200000 baud is strong
  evidence; one dump is not.

```bash
shasum -a 256 backup1.bin backup2.bin
```

Store it outside the repository, and keep a second copy somewhere else.

## Flashing OpenBeken

Only after a verified backup exists. OpenBeken's build matrix covers BL602/TG7100C —
see [`module-x-c13sg.md`](module-x-c13sg.md) for why ESPHome and LibreTiny cannot.

Replacement firmware has to implement the **module half of the MIoT serial protocol**:
answer the MCU's `get_down` polls, issue `down` commands when Home Assistant asks for
something, and keep the housekeeping commands satisfied — including reporting a
plausible network state, since a feeder whose MCU believes it is offline may refuse
scheduled feeding. See [`../protocol/miot-serial.md`](../protocol/miot-serial.md) and
[`../protocol/device-map.md`](../protocol/device-map.md).

## The SWD header is a separate, optional path

`烧录口1` reaches the **N32G435**, not the module. Dumping it would expose the feeder's
own firmware, which could settle the properties still unmapped (`3/1`, `3/3`, the
siid 4 statistics) and show whether per-day scheduling is supported despite the app
never using it.

It is **not a prerequisite** for Track B, and it carries its own hazard: a
readout-protection change mass-erases the MCU, destroying firmware that cannot be
replaced. See [`n32g435-pinout.md`](n32g435-pinout.md).
