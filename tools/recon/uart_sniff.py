#!/usr/bin/env python3
"""Passively capture the X-C13SG <-> N32G435 serial link.

The link is NOT on the module's designated UART pins -- those are unsoldered on this
board. It is USART1 remapped to the MCU's PB6/PB7, reaching the module on its
bottom-edge pads 9 and 10, each behind a 100R series resistor. Ground on pad 14.

    pad 9  (-> MCU PB7, USART1_RX)   module -> MCU   commands
    pad 10 (<- MCU PB6, USART1_TX)   MCU -> module   telemetry

Scan for the baud rate on pad 10: the telemetry side is chattier, so there is more
traffic to lock onto. Then capture on pad 9 with stimulus, where one app action
should produce one command. Solder to the resistor pads rather than the module
castellations -- same signal, much easier target. See docs/protocol/uart.md.

Leave the adapter's TX disconnected. Driving a line that the module or the MCU is
also driving can damage one of them, and nothing here needs to transmit.

Reading five unknown lines one at a time is slow and error-prone; an 8-channel logic
analyzer with PulseView does the same job in one capture and recovers the baud rate
for you.

    ./uart_sniff.py --scan                       # find the baud rate
    ./uart_sniff.py -b 115200 -o 001-boot.log    # capture at a known baud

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

# Ordered by how often they turn up on module-to-MCU links.
COMMON_BAUDS = [115200, 9600, 57600, 38400, 19200, 921600, 230400, 74880]

# A frame is likely real if it is mostly printable or has a recognisable header.
KNOWN_HEADERS = {
    b"\x55\xaa": "Tuya serial protocol",
}


def printable_ratio(data: bytes) -> float:
    if not data:
        return 0.0
    good = sum(1 for b in data if 0x20 <= b < 0x7F or b in (0x09, 0x0A, 0x0D))
    return good / len(data)


def scan(port: str, dwell: float) -> None:
    """Try each candidate baud and report which produces plausible framing."""
    print(f"Scanning {port}, {dwell:.0f}s per rate. Exercise the feeder meanwhile.\n")
    results = []

    for baud in COMMON_BAUDS:
        try:
            with serial.Serial(port, baud, timeout=0.2) as ser:
                ser.reset_input_buffer()
                data = bytearray()
                deadline = time.monotonic() + dwell
                while time.monotonic() < deadline:
                    data.extend(ser.read(4096))
        except serial.SerialException as exc:
            sys.exit(f"cannot open {port}: {exc}")

        note = ""
        for header, name in KNOWN_HEADERS.items():
            if header in data:
                note = f"  <-- {name} header found"
        ratio = printable_ratio(bytes(data))
        results.append((baud, len(data), ratio, note))
        print(f"  {baud:>7} baud: {len(data):>6} bytes, "
              f"{ratio:5.0%} printable{note}")

    print()
    scored = [r for r in results if r[1] > 0]
    if not scored:
        print("No data at any rate. Check the ground connection and that you are on")
        print("the right pad — module pin 7 for the module's transmissions.")
        return

    best = max(scored, key=lambda r: (bool(r[3]), r[2], r[1]))
    print(f"Most promising: {best[0]} baud.")
    print("Confirm by capturing and eyeballing the frames — a wrong rate yields")
    print("consistent-looking garbage, not obvious noise.")


def capture(port: str, baud: float, out: str | None) -> None:
    """Hexdump the line with timestamps and idle-gap separation."""
    sink = open(out, "w") if out else None

    def emit(line: str) -> None:
        print(line)
        if sink:
            sink.write(line + "\n")
            sink.flush()

    emit(f"# {port} @ {baud} baud, started {time.strftime('%Y-%m-%d %H:%M:%S')}")
    emit("# blank line = >50ms idle, i.e. probable frame boundary")

    try:
        ser = serial.Serial(port, baud, timeout=0.05)
    except serial.SerialException as exc:
        sys.exit(f"cannot open {port}: {exc}")

    frame = bytearray()
    last_rx = time.monotonic()
    start = time.monotonic()

    def flush_frame() -> None:
        if not frame:
            return
        hexs = " ".join(f"{b:02x}" for b in frame)
        text = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in frame)
        emit(f"[{time.monotonic() - start:9.3f}] {len(frame):3d}  {hexs}")
        emit(f"{'':12} {'':3}  {text}")
        emit("")
        frame.clear()

    try:
        while True:
            chunk = ser.read(1024)
            now = time.monotonic()
            if chunk:
                if frame and now - last_rx > 0.05:
                    flush_frame()
                frame.extend(chunk)
                last_rx = now
            elif frame and now - last_rx > 0.05:
                flush_frame()
    except KeyboardInterrupt:
        flush_frame()
        emit("# stopped")
    finally:
        ser.close()
        if sink:
            sink.close()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-p", "--port", help="serial device (default: autodetect)")
    ap.add_argument("-b", "--baud", type=int, default=115200)
    ap.add_argument("-o", "--out", help="also write the capture to this file")
    ap.add_argument("--scan", action="store_true", help="try common baud rates")
    ap.add_argument("--dwell", type=float, default=5.0, help="seconds per rate")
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

    if args.scan:
        scan(port, args.dwell)
    else:
        capture(port, args.baud, args.out)


if __name__ == "__main__":
    main()
