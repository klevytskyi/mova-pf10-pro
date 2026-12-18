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

BL602 samples GPIO8 **only at reset**: high means "boot from external UART". That
one word — *only* — is where all the time went on this board. See the warning below.

**Power-cycle the board rather than pulsing pad 3.** Pad 3 is RESET and *is* wired to
the MCU, which drives it — pulling it low with an adapter would fight the MCU's
driver, exactly the contention problem to avoid. Cycling board power achieves the
same thing with nothing in opposition.

1. Wire GPIO8 (pad 2) to 3.3 V through a resistor. **10 kΩ works** (measured: two
   full dumps taken through one); 1 kΩ measures 3.0 V at the pad and also works.
2. Power the board off, **wait at least 30 seconds**, then on.
3. The module boots into the ROM downloader instead of its firmware. The MCU will
   keep polling `get_down` and get no answer — harmless.

### ⚠️ The board runs for ~25 seconds after you cut power

This is the failure mode that costs hours, because it perfectly imitates a wiring or
resistor fault. A power cycle shorter than the hold-up time never resets the module,
so **GPIO8 is never sampled and its voltage is irrelevant.** Every attempt fails with
`ack is not ok`.

Measured on this unit by capturing the MCU link across a switched power cut:

```
   1.0  B pad10 (MCU TX)   45  DATA: get_down get_down get_down ...   <- power cut here
  ...                                                                     traffic continues
  28.1  B pad10 (MCU TX)   36  DATA: ...0.@.(8   .  @  00(  `        <- brownout garbage
  29.1  B pad10 (MCU TX)    0  SILENT                                 <- actually dead
```

**Observation:** ~26 s of normal 5 Hz polling after the switch reported `off`, then a
burst of framing garbage, then silence. **Inference:** the module only resets at the
end of that window. Immediately afterwards, with the *same* 1 kΩ fitted that had been
failing all morning, the ROM answered on the first attempt.

The hold-up source was not isolated — candidates are board bulk capacitance, the
switched outlet's own turn-off delay, and anything wired into the battery slot. It
does not matter which; **wait for silence on the MCU link, or wait 30 s, before
assuming the module has reset.**

### Diagnosing boot state from the MCU link — with one caveat

Listening on pad 10 while the board runs is a handy no-multimeter check, but it is
weaker than it first appears:

- **Calm ~5 Hz `get_down` proves nothing at idle.** The MCU polls at 5 Hz whether or
  not anything answers, and pad 10 carries only the MCU's own transmissions — the
  module's replies are on pad 9. An earlier note in this repo claimed calm traffic
  meant "booted from flash"; that is wrong at idle and it sent this investigation
  down a blind alley.
- **Silence does mean the board is unpowered**, and that is the genuinely useful
  signal: it is how you know the power cycle has actually landed.
- The retransmission hot loop (>20 lines/s) only appears when the MCU has a *push*
  pending and nothing acks it, not during idle polling.

`tools/recon/powercycle_probe.py` watches both adapters at once and labels each
second as `SILENT` / `ALL 0x00` / `DATA`, which is enough to tell "unpowered" from
"running" from "line shorted to ground" without a meter.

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

### The stock OpenBeken image is refused: wrong flash chip in the boot header

```
flashcfg does not match firstly / again
ErrorCode: 0040, ErrorMsg: BFLB FLASH CFG NOT FIT WITH BOOTHEADER
```

**Nothing is erased when this fires** — the loader validates before programming, so
the module is untouched and this is safe to hit.

A BL602 image begins with a boot header (`BFNP` magic at `0x0`) containing an `FCFG`
block that tells the BootROM how to drive the SPI flash. The loader compares that
block against the chip it actually found and refuses on mismatch. Byte 13 of the
block is the JEDEC manufacturer ID, and the comparison has one escape clause:

```python
if data != flash_cfg:
    if flash_cfg[13:14] != b"\xff" and flash_cfg[13:14] != b"\x00":
        return False        # 0xff / 0x00 act as a wildcard
```

| Image | `flashCfg[13]` | `ioMode` | Loader verdict |
|---|---|---|---|
| Stock Dreame | `0xff` wildcard | `0x10` — **single-line SPI** | accepted |
| OpenBeken BL602 | `0xef` **Winbond** | `0x04` — **QIO** | rejected |
| This module's flash | `0x5e` **Zbit ZB25Q16B**, jedec `5e4015` | | |

Two separate mismatches, then: manufacturer *and* bus mode. OpenBeken's prebuilt
BL602 header assumes a Winbond part in quad mode; this module has a Zbit part that
stock firmware drives in single-line mode.

### ⚠️ Do not patch headers — build for the right flash chip instead

Grafting a different `FCFG` block into the image gets it *past the loader*, and it
still will not boot. That was established the hard way: an image with stock's block
in both headers wrote cleanly, verified by device-side SHA256, and then produced
total silence. The header is only what the ROM reads; **boot2 and the app are
compiled with their own flash support**, and a Winbond build cannot drive a Zbit
part no matter what the header says.

The SDK emits **one whole-flash image per flash chip**, named by JEDEC id, and
teaching it a new chip takes **two** edits — doing only the first silently changes
nothing:

| | file | what it does |
|---|---|---|
| 1 | `image_conf/bl602/flash_select/<part>_<id>.conf` | the chip parameters. Confs for ~65 parts already ship under `tools/flash_tool/utils/flash/bl602/`, just not in the directory image generation reads |
| 2 | `image_conf/bl602/eflash_loader_cfg.conf`, key `flash_id` | the comma-separated list `flash_build.py` actually iterates. **`flash_select/` is only consulted for ids in this list**, so an unlisted conf is dead weight |

Stock ships `flash_id = c84015,ef6015,ef4015,ef7015` — GigaDevice and Winbond only.
Adding `5e4015` produces `whole_dts40M_pt2M_boot2release_5e4015.bin`, which boots
this module first time. QIO turned out to be fine, incidentally: the native image
uses `ioMode=0x04` and runs, so stock's single-line choice was Dreame being
conservative, not a hardware limit.

Both edits are automated in the `drv-miot-mcu` build (`--flash-id`, default
`5e4015`), which also refuses to export an image whose id does not match rather than
shipping one that fails silently.

`tools/recon/fix_bootheader.py` remains useful for *diagnosis* — it shows what a
header claims — but grafting is not the fix.

#### There are TWO boot headers

A whole-flash image contains one at `0x0` (boot2) and another at `0x10000` (the
firmware), each with its own `FCFG` block. **Bouffalo's checker only scans the first
128 bytes**, so it happily passes an image whose second header is still wrong. Worth
knowing when reading headers, though the fix is to build for the right chip, not to
edit either of them.

`tools/recon/inspect_bootheader.py` dumps a header; `fix_bootheader.py` scans the
whole image and reports every one it finds.

Patching is safe because **both** images set `crc_ignore = 1` and `hash_ignore = 1`
in `bootCfg` (`0x00033300`) and store `0xdeadbeef` as the whole-header CRC at
`0xAC` — the BootROM does not check it, so it does not need recomputing. Verify that
for yourself on any new image rather than assuming it.

`tools/recon/fix_bootheader.py` does the graft and then re-runs the loader's own
`flash_bootheader_config_check` against the result, so acceptance is proven before
the write; `tools/recon/inspect_bootheader.py` dumps a header and reports whether its
CRC is enforced. A correct patch touches only 11 bytes and leaves the size identical.

```bash
DONOR=xc13sg-dump1.bin ./tools/recon/fix_bootheader.py OpenBL602_whole_flash.bin patched.bin
```

### The write — verified procedure

Same wiring as the read. Takes about 50 seconds; only the ~457 KB of non-erased
payload is actually transferred, not the full 2 MB.

```bash
./blvenv/bin/python blread.py --chipname=bl602 --interface=uart \
  --port=/dev/cu.usbserial-XXXX --baudrate=115200 \
  --flash --write --addr=0x0 --file=patched.bin
```

Note `--addr` for writes, where reads take `--start`/`--end`.

A healthy run ends by reading the flash back in XIP mode and comparing hashes on
both sides — trust this over the progress bar:

```
sha256 caled by host: 44f14e62cfe8048e58d5da0540b9c13b75bf1c429d3cdc396968cde32546703b
sha256 caled by dev:  44f14e62cfe8048e58d5da0540b9c13b75bf1c429d3cdc396968cde32546703b
verification succeeded / program finished / [All Successful]
```

Power-cycle properly between *every* loader invocation, including a failed one — a
failed attempt still leaves the helper stub resident, and the next run dies with
`BFLB LOAD HELP BIN FAIL`.

### Confirming the replacement firmware actually booted

Three signals, in order of usefulness. Do not trust a successful write — an image
for the wrong flash chip writes and SHA256-verifies perfectly and still never runs.

**1. The console on pad 7, at 2000000 baud.** OpenBeken's log lives on `ttyS0`
(rx `GPIO7`, tx `GPIO16` = pads 6/7). A healthy device emits one line per second:

```
Info:MAIN:Time 60, idle 1197/s, free 106192, MQTT 0(0), bWifi 0, secondsWithNoPing -1, socks 2/21
```

> #### ⚠️ A boot capture contains your Wi-Fi password in cleartext
>
> Once associated, OpenBeken logs the credentials it used:
>
> ```
> ssid: <yours>, passphr: <your password in plaintext>, band: 0, chan: 1, ...
> ```
>
> It also prints the module MAC and the AP's BSSID. **Never commit a boot capture**,
> and scrub `passphr:` before sharing one in an issue. The same applies to any
> console log taken across a Wi-Fi connect, not just the first one.

Capture from power-on to catch the boot messages — `tools/recon/bootcap.py`, or read
pad 7 directly. A successful boot shows the AP coming up:

```
[WF] APM_START_REQ Done
[WF][SM] stateGlobalGuard_AP: AP iface has started!
  IP: 192.168.4.1
[DHCP] ip_start: [192.168.4.2]
```

Note 2 Mbaud is marginal over flying leads — expect some corrupted lines. It is fine
for confirming health, not for driving a console session.

**Silence on pad 7 does not by itself prove a dead module** — stock Dreame firmware
emits nothing there either, so this signal only works once OpenBeken is on.

**2. The Wi-Fi AP.** An unconfigured OpenBeken raises an open AP (`OpenBL602_…`,
2.4 GHz, 20 MHz). Judge it by signal strength: a module on the bench reads about
−32 dBm, whereas a neighbour's open network reads −90 and is 40 MHz / 802.11ac.

**3. The MCU link on pad 10** distinguishes *stock* from anything else, because only
stock answers the MCU. A live stock module produces `result 8 2 0` and `time posix`
within ~8 s of boot; without a responder the MCU emits its opening burst and then
only `get_down` forever. Note this cannot validate OpenBeken until `MiotMCU` is
started, since OpenBeken does not answer the MCU by default either.

### Wire GPIO8 to the adapter's DTR instead of to 3.3 V

Do this before anything else — it turns every flash/boot cycle from a soldering job
into a software toggle, and this investigation needed a dozen of them.

Connect **pad 2 directly to adapter A's `DTR`** (or `RTS`). Both are push-pull 3.3 V
outputs; GPIO8 is a plain input, so no resistor is wanted. Confirm the adapter is
jumpered to **3.3 V, not 5 V**.

Measured polarity on an FTDI TTL adapter — verify yours, the convention is inverted
and boards differ:

| pyserial | GPIO8 | boots into |
|---|---|---|
| `dtr = False` (deasserted) | high | **ROM downloader** |
| `dtr = True` (asserted) | low | flash / normal firmware |

GPIO8 is sampled only at reset, so the line only has to be held across the power-on;
release it afterwards and the flash tool can have the port. `tools/recon/hold_dtr.py`
does exactly that.

> ### ⚠️ Otherwise: remove the GPIO8 pull-up before the first real boot
>
> With the pull-up still fitted the module re-enters the ROM downloader on every
> power cycle and the new firmware never runs. Desolder or unclip the pad 2 wire,
> then power-cycle — remembering the ~25 s hold-up — and the module boots OpenBeken.
>
> **The ROM does not time out.** Measured: with GPIO8 held high and nothing
> handshaking it, the module was still answering the loader 40 s after power-on and
> never fell through to flash. So there is no "just wait a bit" shortcut — the
> pull-up has to come off physically before the firmware can run.
>
> Convenient while iterating, though: leave it fitted and every power cycle drops
> straight back into a flashable state.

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

**Unit A's MCU has been dumped (2026-12-18).** Readout protection is off; the 128 KB
image was read twice with identical hashes and is backed up as
`~/mova-flash-backup/n32g435-unitA-20261218.bin`. Procedure, the OpenOCD config and
the flaky-probe pitfalls are in
[`n32g435-pinout.md`](n32g435-pinout.md#measured-unit-a-2026-12-18--readout-protection-is-off);
the read-only dump script is [`tools/recon/chunkdump.py`](../../tools/recon/chunkdump.py).
Unit B's MCU has not been dumped.
