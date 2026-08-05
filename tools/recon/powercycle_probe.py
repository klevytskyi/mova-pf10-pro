#!/usr/bin/env python
"""Watch both UART adapters across a power cycle.

Discriminates two hypotheses for "module will not enter ROM mode":

  H1  the board never actually loses power (second supply in the battery slot),
      so GPIO8 is never re-sampled at reset.
        -> adapter B keeps emitting `get_down` right through the OFF window.

  H2  adapter A's RX is on a GND pad, not pad 7 (module UART0_TX).
        -> adapter A streams 0x00 with framing errors even while the board is
           UNPOWERED. A real, floating-or-idle TX line goes silent instead.

Prints one line per second per port: bytes seen, and what they look like.
"""
import sys, time, serial

PORTS = {
    "A pad7 (module TX)": "/dev/cu.usbserial-ADAPTER_A",
    "B pad10 (MCU TX)":   "/dev/cu.usbserial-ADAPTER_B",
}
DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 45.0

handles = {}
for name, dev in PORTS.items():
    try:
        handles[name] = serial.Serial(dev, 115200, timeout=0)
    except Exception as e:
        print(f"!! cannot open {name} {dev}: {e}", flush=True)

if not handles:
    sys.exit("no ports opened")

print(f"# watching {len(handles)} port(s) for {DURATION:.0f}s", flush=True)
print("# t     port                  bytes  character", flush=True)

t0 = time.time()
while time.time() - t0 < DURATION:
    slot = time.time() + 1.0
    buf = {n: bytearray() for n in handles}
    while time.time() < slot:
        for n, h in handles.items():
            d = h.read(4096)
            if d:
                buf[n] += d
        time.sleep(0.005)

    t = time.time() - t0
    for n in handles:
        b = bytes(buf[n])
        if not b:
            desc = "SILENT (line idle high / unpowered)"
        elif b.count(0) == len(b):
            desc = "ALL 0x00  <- line held LOW (grounded, or break)"
        elif b.count(0) > len(b) * 0.9:
            desc = f"{100*b.count(0)//len(b)}% nulls + noise"
        else:
            txt = b.decode("ascii", "replace").replace("\r", " ").replace("\n", " ")
            desc = "DATA: " + (txt[:60] if len(txt) <= 60 else txt[:60] + "...")
        print(f"{t:6.1f}  {n:<20}  {len(b):6d}  {desc}", flush=True)
    print("", flush=True)

for h in handles.values():
    h.close()
print("# done", flush=True)
