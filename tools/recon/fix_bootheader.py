#!/usr/bin/env python
"""Graft the correct SPI-flash config into a BL602 image's boot header.

The eflash_loader refuses to program an image whose boot-header flash config
does not describe the flash chip actually fitted (ErrorCode 0040, "BFLB FLASH
CFG NOT FIT WITH BOOTHEADER"). OpenBeken's prebuilt BL602 image carries the
config for its reference board's flash; this board has a Zbit ZB25Q16B
(jedec 5e4015).

This rebuilds the flash-config block from Bouffalo's own .conf for the real
chip, patches it into a COPY of the image, fixes the flashcfg CRC32, and then
re-runs the loader's own check to prove the result will be accepted.

    fix_bootheader.py <in.bin> <out.bin> [flash_id]
"""
import sys, os, shutil

HERE = os.path.dirname(os.path.abspath(__file__))

# Needs bflb-mcu-tool's own modules. Point BLVENV at the venv holding it (see
# flashing.md -- it must be a Python with both lzma and telnetlib, so 3.9-3.12).
#   BLVENV=/path/to/blvenv ./fix_bootheader.py in.bin out.bin
def _find_pkg():
    roots = []
    if os.environ.get("BLVENV"):
        roots.append(os.environ["BLVENV"])
    roots += [os.path.join(HERE, "blvenv"), os.path.join(os.getcwd(), "blvenv")]
    for root in roots:
        import glob
        hits = glob.glob(os.path.join(root, "lib/python3.*/site-packages/bflb_mcu_tool"))
        if hits:
            return hits[0]
    sys.exit("bflb_mcu_tool not found -- set BLVENV=/path/to/venv "
             "(python3 -m venv blvenv && ./blvenv/bin/pip install bflb-mcu-tool)")

PKG = _find_pkg()
sys.path.insert(0, PKG)
sys.path.insert(0, os.path.join(PKG, "libs"))
os.chdir(PKG)  # the package resolves its chip data relative to its own directory

from libs import bflb_utils, bflb_flash_select

SRC = os.path.abspath(sys.argv[1])
DST = os.path.abspath(sys.argv[2])
FLASH_ID = sys.argv[3] if len(sys.argv) > 3 else "5e4015"
# Optional donor image: take its proven flashCfg block verbatim instead of the
# vendor table entry. Preferred here -- the stock image's config is empirically
# known to boot this module, and it uses single-line SPI rather than the table's
# QIO, which is unproven on this module's internal flash.
DONOR = os.path.abspath(os.environ["DONOR"]) if os.environ.get("DONOR") else None

CHIP = "bl602"
MAGIC = 0x504E4642        # 'BFNP' boot header
FLASH_MAGIC = 0x47464346  # 'FCFG' flash config

off, cfg_len, data, flash_crc_off, crc_off = \
    bflb_flash_select.update_flash_cfg_data_do(CHIP, CHIP, FLASH_ID)

if data is None:
    sys.exit(f"no flash conf found for id {FLASH_ID}")

print(f"conf for {FLASH_ID}: cfg offset={off} len={cfg_len} "
      f"flashcfg_crc_offset={flash_crc_off} header_crc_offset={crc_off}")

raw = bytearray(open(SRC, "rb").read())
print(f"image {os.path.basename(SRC)}: {len(raw)} bytes")

if DONOR:
    draw = open(DONOR, "rb").read(0x100)
    if draw[0:4] != b"BFNP" or draw[8:12] != b"FCFG":
        sys.exit(f"donor {DONOR} has no BL602 boot header")
    donor_cfg = bytearray(draw[off:off+cfg_len])
    print(f"donor flash config from {os.path.basename(DONOR)}: "
          f"ioMode=0x{donor_cfg[0]:02x} mfg=0x{donor_cfg[13]:02x}")

# Scan the WHOLE image, not just the first header. A BL602 whole-flash image
# carries at least two: boot2 at 0x0 and the firmware at its partition offset
# (0x10000 here), each with its own FCFG block. The firmware header is what
# reprograms the flash controller once boot2 hands over, so leaving it on the
# wrong chip/bus mode gives a board that boots boot2 and then goes silent --
# no console, no AP. Bouffalo's own checker only looks at the first 128 bytes,
# so it will happily pass an image whose second header is still wrong.
patched = 0
seen = 0
i = 0
while True:
    i = raw.find(b"BFNP", i)
    if i < 0:
        break
    if raw[i+8:i+12] != bflb_utils.int_to_4bytearray_l(FLASH_MAGIC):
        i += 4
        continue          # 'BFNP' bytes without an FCFG block -- not a header
    seen += 1
    print(f"boot header at 0x{i:x}")

    if DONOR:
        new = bytearray(donor_cfg)
    else:
        new = bytearray(data)
        # the checker copies these two bytes out of the image rather than
        # the conf, so they are image-owned -- preserve them exactly.
        new[2:4] = raw[i+14:i+16]

    bc = int.from_bytes(raw[i+0x74:i+0x78], "little")
    if not (bc >> 16) & 1:
        print(f"  !! crc_ignore is CLEAR (bootCfg=0x{bc:08x}) -- this header's "
              f"CRC32 at 0x{i+crc_off:x} is enforced and is NOT recomputed here")

    old = bytes(raw[i+off:i+off+cfg_len])
    if bytes(new) == old:
        print("  flash config already correct, nothing to do")
    else:
        diff = sum(1 for a, b in zip(old, bytes(new)) if a != b)
        print(f"  replacing flash config ({diff}/{cfg_len} bytes differ)")
        print(f"    old: ioMode=0x{old[0]:02x} mfg=0x{old[13]:02x}  {old[:16].hex()} ...")
        print(f"    new: ioMode=0x{new[0]:02x} mfg=0x{new[13]:02x}  {bytes(new)[:16].hex()} ...")
        raw[i+off:i+off+cfg_len] = new

        crc = bflb_utils.get_crc32_bytearray(raw[i+off:i+off+cfg_len])
        print(f"    flashcfg crc32 @0x{i+flash_crc_off:x}: "
              f"{bytes(raw[i+flash_crc_off:i+flash_crc_off+4]).hex()}"
              f" -> {bytes(crc).hex()}")
        raw[i+flash_crc_off:i+flash_crc_off+4] = crc
        patched += 1
    i += 4

print(f"\n{seen} boot header(s) found, {patched} patched")
if seen == 0:
    print("!! no boot header found -- image layout not as expected")

open(DST, "wb").write(raw)
print(f"wrote {DST} ({len(raw)} bytes)")

# Validate with the loader's OWN check, so we know the write will be accepted.
ok = bflb_flash_select.flash_bootheader_config_check(CHIP, CHIP, FLASH_ID, DST, "")
print(f"\nloader bootheader check on patched image: {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok else 1)
