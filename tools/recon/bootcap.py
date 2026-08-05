#!/usr/bin/env python
"""Capture the MCU's transmissions (pad 10) from power-on, with timestamps.

The MCU is the master. At boot it interrogates the module -- model, version,
net, time posix -- before settling into get_down polling. Those early
commands are the tell: if the module never answers, the MCU either retries
them or gives up and polls forever. Comparing a stock boot against a
replacement-firmware boot shows immediately whether anything is answering.

    bootcap.py <seconds> [outfile]
"""
import serial, sys, time
from collections import Counter

dur = float(sys.argv[1]) if len(sys.argv) > 1 else 60.0
out = sys.argv[2] if len(sys.argv) > 2 else None

s = serial.Serial("/dev/cu.usbserial-ADAPTER_B", 115200, timeout=0)
s.reset_input_buffer()

t0 = time.time()
buf = bytearray()
lines = []          # (t, text)
while time.time() - t0 < dur:
    d = s.read(4096)
    if d:
        now = time.time() - t0
        buf += d
        while b"\r" in buf:
            ln, buf = buf.split(b"\r", 1)
            txt = ln.decode("ascii", "replace").strip()
            if txt:
                lines.append((now, txt))
    time.sleep(0.005)
s.close()

first = None
counts = Counter(t for _, t in lines)
print(f"{len(lines)} lines over {dur:.0f}s\n")
print("--- distinct commands seen (count) ---")
for cmd, n in counts.most_common(20):
    print(f"  {n:>5}  {cmd[:90]}")

print("\n--- first 40 lines, with timestamps ---")
for t, txt in lines[:40]:
    print(f"  {t:6.2f}  {txt[:100]}")

nonpoll = [(t, x) for t, x in lines if not x.startswith("get_down")]
print(f"\n--- non-get_down traffic: {len(nonpoll)} lines ---")
for t, txt in nonpoll[:40]:
    print(f"  {t:6.2f}  {txt[:100]}")

if out:
    with open(out, "w") as fp:
        for t, txt in lines:
            fp.write(f"{t:.3f}\t{txt}\n")
    print(f"\nwrote {out}")
