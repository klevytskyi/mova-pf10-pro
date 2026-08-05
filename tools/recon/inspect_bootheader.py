#!/usr/bin/env python
"""Dump a BL602 boot header and say whether its CRC/hash are actually enforced.

Patching the flash-config block invalidates the whole-header CRC32 at 0xAC.
That only matters if the BootROM checks it -- bootCfg bit 'crc_ignore'
decides. Compare against the stock image, which is known to boot on this
exact hardware.
"""
import sys, os, zlib, struct

for path in sys.argv[1:]:
    raw = open(path, "rb").read(0x100)
    print(f"=== {os.path.basename(path)} ===")
    if raw[0:4] != b"BFNP":
        print(f"  no BFNP magic (got {raw[0:4]!r}) -- skipping\n")
        continue

    fcfg = raw[0x0C:0x60]
    print(f"  flashCfg[13] (mfg id) = 0x{fcfg[13]:02x}"
          f"   {'<- 0xff/0x00 => mismatch tolerated' if fcfg[13] in (0, 0xff) else '<- enforced'}")
    stored_fcrc = struct.unpack("<I", raw[0x60:0x64])[0]
    calc_fcrc = zlib.crc32(fcfg) & 0xFFFFFFFF
    print(f"  flashcfg crc32  stored=0x{stored_fcrc:08x} calc=0x{calc_fcrc:08x}"
          f"  {'OK' if stored_fcrc == calc_fcrc else 'MISMATCH'}")

    bootcfg = struct.unpack("<I", raw[0x74:0x78])[0]
    # BL602 Boot_Flash_Cfg_Type bootCfg bitfield
    sign        = (bootcfg >> 0) & 0x3
    encrypt     = (bootcfg >> 2) & 0x3
    key_sel     = (bootcfg >> 4) & 0x3
    no_segment  = (bootcfg >> 8) & 0x1
    cache_enable= (bootcfg >> 9) & 0x1
    hash_ignore = (bootcfg >> 12) & 0x1
    crc_ignore  = (bootcfg >> 16) & 0x1
    print(f"  bootCfg = 0x{bootcfg:08x}  sign={sign} encrypt={encrypt} "
          f"key_sel={key_sel} no_segment={no_segment} cache={cache_enable}")
    print(f"    hash_ignore = {hash_ignore}   crc_ignore = {crc_ignore}")

    stored_hcrc = struct.unpack("<I", raw[0xAC:0xB0])[0]
    calc_hcrc = zlib.crc32(raw[0x00:0xAC]) & 0xFFFFFFFF
    print(f"  header crc32    stored=0x{stored_hcrc:08x} calc=0x{calc_hcrc:08x}"
          f"  {'OK' if stored_hcrc == calc_hcrc else 'MISMATCH'}")

    if crc_ignore:
        print("  => header CRC is IGNORED by the BootROM; patching flashCfg is safe")
    elif stored_hcrc == calc_hcrc:
        print("  => header CRC is VALID and enforced; it MUST be recomputed after patching")
    else:
        print("  => header CRC enforced but already invalid in this image (suspicious)")
    print()
