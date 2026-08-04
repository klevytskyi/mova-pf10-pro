#!/usr/bin/env python3
"""Probe a silent UART for a request/response command set.

Built for the 上位机1 factory port, which emits nothing on its own. Factory test
ports are commonly request/response rather than chatty, so silence on TX does not
mean the peripheral is disabled -- the firmware may simply be waiting to be
addressed. With no output to scan against, the baud rate is unknown too, so this
sweeps baud rate and probe payload together and reports anything that answers.

    ./uart_poke.py                      # full sweep
    ./uart_poke.py -b 115200            # one baud only
    ./uart_poke.py --probe 'status\\r\\n' # add your own payload

WIRING -- get this right before powering anything:

    adapter RX  -> pad 2, PB0 (UART4_TX), the MCU's output
    adapter TX  -> pad 3, PB1 (UART4_RX), the MCU's input
    adapter GND -> pad 1
    adapter set to 3.3V

Never put the adapter's TX on pad 2. PB0 is an MCU output; driving it fights the
MCU's own driver. PB1 is an input, so driving that is safe. Both pins are "TTa:
3.3V Standard IO" per the datasheet -- NOT 5V tolerant, and a dead MCU means a dead
feeder, since its firmware cannot be replaced.

Requires pyserial.
"""

import argparse
import sys
import time

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    sys.exit("pyserial is required:  pip install pyserial")

BAUDS = [115200, 9600, 38400, 57600, 19200, 230400, 921600, 74880]

# Ordered cheapest-hypothesis-first: line endings alone often wake a shell, then
# common AT/CLI verbs, then binary framings seen on module-to-MCU links.
PROBES = [
    ("bare CR LF", b"\r\n"),
    ("bare LF", b"\n"),
    ("AT", b"AT\r\n"),
    ("at (lower)", b"at\r\n"),
    ("question mark", b"?\r\n"),
    ("help", b"help\r\n"),
    ("HELP", b"HELP\r\n"),
    ("version", b"version\r\n"),
    ("test", b"test\r\n"),
    ("ctrl-C", b"\x03"),
    # Tuya serial heartbeat: 55 AA ver cmd len_hi len_lo checksum.
    # Checksum is the 8-bit sum of preceding bytes: 0x55+0xAA = 0xFF.
    ("tuya heartbeat", b"\x55\xaa\x00\x00\x00\x00\xff"),
    # Generic "enquiry" control byte, used by some Chinese test protocols.
    ("ENQ", b"\x05"),
]


def unescape(text: str) -> bytes:
    """Turn a shell-supplied string with \\r \\n \\xNN escapes into bytes."""
    return text.encode().decode("unicode_escape").encode("latin-1")


def sweep(port: str, bauds: list[int], probes: list, wait: float,
          settle: float) -> list[tuple]:
    hits = []
    for baud in bauds:
        print(f"\n--- {baud} baud")
        try:
            ser = serial.Serial(port, baud, timeout=0.1)
        except serial.SerialException as exc:
            sys.exit(f"cannot open {port}: {exc}")

        time.sleep(settle)
        with ser:
            # Anything arriving unprompted is itself a finding.
            ser.reset_input_buffer()
            time.sleep(0.3)
            spontaneous = ser.read(4096)
            if spontaneous:
                print(f"  [unprompted] {spontaneous[:120].hex()}")
                hits.append((baud, "(unprompted)", spontaneous))

            for name, payload in probes:
                ser.reset_input_buffer()
                ser.write(payload)
                ser.flush()

                data = bytearray()
                deadline = time.monotonic() + wait
                while time.monotonic() < deadline:
                    chunk = ser.read(512)
                    if chunk:
                        data.extend(chunk)
                        deadline = time.monotonic() + 0.15  # extend while flowing

                if data:
                    text = "".join(chr(b) if 0x20 <= b < 0x7F else "."
                                   for b in data)
                    print(f"  {name:<16} -> {len(data):3d} bytes  "
                          f"{bytes(data[:48]).hex()}")
                    print(f"  {'':<16}    {text[:48]}")
                    hits.append((baud, name, bytes(data)))
                else:
                    print(f"  {name:<16} -- silence")
    return hits


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-p", "--port", help="serial device (default: autodetect)")
    ap.add_argument("-b", "--baud", type=int, action="append",
                    help="test only this rate; repeatable")
    ap.add_argument("--probe", action="append", default=[],
                    help="extra payload, with \\r \\n \\xNN escapes; repeatable")
    ap.add_argument("--wait", type=float, default=0.6,
                    help="seconds to listen after each probe (default 0.6)")
    ap.add_argument("--settle", type=float, default=0.2,
                    help="seconds to settle after opening the port")
    args = ap.parse_args()

    port = args.port
    if not port:
        candidates = [p.device for p in list_ports.comports()
                      if "usb" in p.device.lower() or "USB" in p.device]
        if len(candidates) != 1:
            sys.exit("specify --port; found: "
                     + (", ".join(candidates) or "no USB serial devices"))
        port = candidates[0]
        print(f"using {port}")

    probes = list(PROBES) + [(f"custom {i+1}", unescape(p))
                             for i, p in enumerate(args.probe)]
    bauds = args.baud or BAUDS

    print("Confirm before continuing: adapter TX on pad 3 (PB1, an MCU input),")
    print("NOT pad 2. Adapter set to 3.3V. Ctrl-C to abort.\n")

    hits = sweep(port, bauds, probes, args.wait, args.settle)

    print("\n=== summary")
    if not hits:
        print("Nothing answered at any rate. Combined with a silent TX line, that")
        print("points to UART4 being uninitialised in production firmware. Check")
        print("PB0's idle voltage to confirm, then fall back to the module link.")
        return
    for baud, name, data in hits:
        print(f"  {baud} baud, probe {name!r}: {len(data)} bytes")
    print("\nRe-run uart_sniff.py at the responding rate to capture properly.")


if __name__ == "__main__":
    main()
