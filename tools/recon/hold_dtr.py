#!/usr/bin/env python
"""Hold adapter A's DTR line in a fixed state, to drive the module's GPIO8.

GPIO8 (pad 2) is sampled only at reset, so the line just has to be held
across the power-on. Once the module has booted the line no longer matters
and this can exit, freeing the port for the flash tool.

    hold_dtr.py <0|1> <seconds>

pyserial's dtr=True *asserts* DTR, which on an FTDI TTL breakout normally
drives the pin LOW. Polarity is confirmed empirically, not assumed.
"""
import serial, sys, time

state = sys.argv[1] == "1"
dur = float(sys.argv[2])
port = sys.argv[3] if len(sys.argv) > 3 else "/dev/cu.usbserial-ADAPTER_A"

s = serial.Serial(port, 115200, timeout=0)
s.dtr = state
print(f"DTR asserted={state} on {port}, holding {dur:.0f}s", flush=True)
t0 = time.time()
while time.time() - t0 < dur:
    s.dtr = state          # re-assert, in case anything else touches it
    time.sleep(0.2)
s.close()
print("released", flush=True)
