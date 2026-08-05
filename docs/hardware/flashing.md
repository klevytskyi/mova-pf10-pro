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
| 2 | GPIO8 — boot select | 3.3 V through **≤1 kΩ** — see the warning below |
| 6 | UART0_RX (GPIO7) | adapter **TX** |
| 7 | UART0_TX (GPIO16) | adapter **RX** |
| 8 or 14 | GND | adapter GND |

3.3 V logic. Do not use a 5 V adapter.

Note this is the one operation where connecting the adapter's TX **is** correct —
pad 6 is a module input and nothing else drives it.

## Entering download mode

BL602 samples GPIO8 at reset: high means "boot from external UART".

### ⚠️ 10 kΩ is too weak — use 1 kΩ or less

GPIO8 has an **internal 10 K pull-down** (module datasheet, Table 1). A 10 kΩ
external pull-up forms a 50/50 divider and leaves the pin at **1.65 V**, below
BL602's ~2.3 V logic-high threshold — so the module boots from flash and every
attempt fails with `ack is not ok`, looking exactly like a wiring fault.

| External pull-up | GPIO8 settles at | Boots into |
|---|---|---|
| 10 kΩ | 1.65 V | flash ❌ |
| **1 kΩ** | **3.0 V** | ROM ✓ |
| 470 Ω | 3.15 V | ROM ✓ |
| direct to 3.3 V | 3.3 V | ROM ✓ |

Confirmed the hard way: a ~500 Ω path worked, and swapping to 10 kΩ silently
stopped the module entering download mode.

A useful sanity check that needs no multimeter — **listen on the MCU link while the
board runs**. If the module is parked in ROM it answers nothing and the MCU escalates
into its retransmission hot loop; if it booted from flash the link stays at a calm
5 Hz. Calm traffic means GPIO8 was not high.

**Power-cycle the board rather than pulsing pad 3.** Pad 3 is RESET and *is* wired to
the MCU, which drives it — pulling it low with an adapter would fight the MCU's
driver, exactly the contention problem to avoid. Cycling board power achieves the
same thing with nothing in opposition.

1. Wire GPIO8 (pad 2) to 3.3 V through 10 kΩ, leaving it held high.
2. Power the board off, then on.
3. The module boots into the ROM downloader instead of its firmware. The MCU will
   keep polling `get_down` and get no answer — harmless.

## Reading the image — verified procedure

This is what actually worked, on macOS, at 115200 baud. A full 2 MB read takes about
**3 minutes**.

### Do not hand-roll the handshake

Sending a bare `0x55` train to the ROM and waiting for `OK` **does not work** and
will make you think the module never entered download mode. The real sequence
uploads an `eflash_loader` helper stub into RAM first and then talks to *that*; flash
access is the stub's job, not the ROM's. Use Bouffalo's loader and let it do this.

### Python version matters

`bflb-mcu-tool` needs a Python with **both**:

- `lzma` — absent from some pyenv/asdf builds compiled without xz
- `telnetlib` — **removed in Python 3.13**, so 3.13+ will not work

macOS system `/usr/bin/python3` (3.9) has both. Install into a venv rather than your
main environment: the package pins an ancient `cryptography` and will silently
downgrade it, breaking anything else that depends on a current one (esphome, for
instance).

```bash
/usr/bin/python3 -m venv blvenv
./blvenv/bin/pip install bflb-mcu-tool pyserial
```

### The read

The shipped CLI only writes, so drive `bflb_eflash_loader` directly. It resolves chip
data relative to its own directory, hence the `chdir`:

```python
# blread.py
import sys, os
PKG = "<venv>/lib/python3.9/site-packages/bflb_mcu_tool"
sys.path.insert(0, PKG)
sys.path.insert(0, os.path.join(PKG, "libs"))
os.chdir(PKG)
sys.argv = ["eflash_loader"] + sys.argv[1:]
from libs import bflb_eflash_loader
bflb_eflash_loader.run()
```

```bash
./blvenv/bin/python blread.py --chipname=bl602 --interface=uart \
  --port=/dev/cu.usbserial-XXXX --baudrate=115200 \
  --flash --read --start=0x0 --end=0x1FFFFF --file=dump.bin
```

A healthy run reports `ack is 4f4b`, the MAC, `jedec id: 5e4015`, and
`get flash size: 0x00200000`.

### Power-cycle between reads

A second read immediately after the first fails with `BFLB LOAD HELP BIN FAIL` —
the helper stub is still resident in RAM and the loader will not re-upload over it.
Cycle board power to return the module to a clean ROM state before each attempt.

### Verify before trusting it

A dump that silently truncated is indistinguishable from a good one until the moment
you need it.

**Two independent dumps of this unit came back byte-identical**, `sha256
dc8c0b7692357b3542a14183fd9590155918a8e4e165d4a23700f4364800f5b8`, which is the
evidence that matters. One dump proves nothing.

```bash
shasum -a 256 dump1.bin dump2.bin && cmp dump1.bin dump2.bin
```

Other checks on the verified image, as a reference for what "good" looks like:

| Check | Observed |
|---|---|
| Size | exactly 2097152 bytes |
| Erased (`0xFF`) | 54.5% |
| `0x00` | 3.3% |
| Real content | 42.2% |
| Entropy | 4.29 bits/byte — code and data, neither blank nor encrypted |

`strings` on a good image finds `Booting BL602 Chip...`, `Bouffalo Lab`, and the SDK
path `bl_iot_sdk_v2.00`.

Store it **outside the repository** and keep a copy elsewhere — it is the only route
back to stock.

## What the image reveals

| String | Meaning |
|---|---|
| `=Dreame-Universa_chongwu_X-C13sg_%s` | The firmware is a **shared Dreame build** — *universal, pet* (宠物). This explains why it polls properties the feeder does not implement and receives `-4003`: the same binary serves several models |
| `20000.mt.eu.iot.mova-tech.com:19974` | MOVA cloud endpoint, EU region, in plaintext |
| `/home/wjt/bl_iot_sdk_v2.00/...` | Built against Bouffalo IoT SDK v2.00 |
| `[UART]recv uart mcu_version:%s` | The MIoT serial handling we captured on the wire |
| `AT+VER`, `AT+WEBVER`, MQTT and HTTP client strings | AT command set and the cloud transport |

The image contains the device's **provisioned Wi-Fi credentials and cloud keys**.
Never commit it or attach it to an issue.

## Producing a shareable image

A raw dump cannot be published: it carries the owner's Wi-Fi SSID and password, cloud
credentials and the module's MAC. A redacted copy can be, and is useful — it lets
others diff firmware revisions without each needing to solder.

Redact **in place, same length**, so offsets and the 2 MB size stay valid, and search
each value image-wide rather than only at the offset where it was found — duplicates
and backup copies are common.

On the unit examined here the config record sat at `0x1b4000`:

| Offset | Len | Field |
|---|---|---|
| `0x1b4002` | 10 | Wi-Fi SSID |
| `0x1b4023` | 22 | Wi-Fi password |
| `0x1b4064` | 8 | identifier |
| `0x1b4074` | 35 | cloud token |
| `0x1b40c4` | 11 | identifier |
| `0x1b40e4` | 4 | identifier |
| `0x1e7002`, `0x1e7802` | 6 each | module MAC, two copies |

Offsets will differ between units and firmware revisions — locate the SSID first and
map outward from it, rather than trusting these numbers.

Safe to keep: the model string at `0x1b5002` (`mova.feeder.q2401`), the vendor cloud
hostname, and firmware build strings. Those identify the product, not the owner.

Verify before sharing, and note that a **redacted image is not a restore image**:

```bash
strings redacted.bin | grep -i <your-ssid>    # expect no output
cmp -l original.bin redacted.bin | wc -l      # expect only the redacted byte count
```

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
