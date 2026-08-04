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


def capture(port: str, baud: float, out: str | None, duration: float | None,
            note: str | None, gap: float) -> None:
    """Hexdump the line with timestamps and idle-gap framing, then summarise.

    Runs until `duration` elapses, or until Ctrl-C when duration is None. The
    bounded form exists so captures can be driven from a script rather than
    needing an interactive interrupt.
    """
    sink = open(out, "w") if out else None

    def emit(line: str) -> None:
        print(line)
        if sink:
            sink.write(line + "\n")
            sink.flush()

    emit(f"# {port} @ {baud} baud, started {time.strftime('%Y-%m-%d %H:%M:%S')}")
    if note:
        emit(f"# note: {note}")
    emit(f"# blank line = >{gap*1000:.0f}ms idle, i.e. probable frame boundary")
    emit("# columns: [elapsed] length  hex / ascii")

    try:
        ser = serial.Serial(port, baud, timeout=0.05)
    except serial.SerialException as exc:
        sys.exit(f"cannot open {port}: {exc}")

    frame = bytearray()
    frames: list[tuple[float, bytes]] = []
    last_rx = time.monotonic()
    start = time.monotonic()

    def flush_frame() -> None:
        if not frame:
            return
        blob = bytes(frame)
        elapsed = time.monotonic() - start
        frames.append((elapsed, blob))
        hexs = " ".join(f"{b:02x}" for b in blob)
        text = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in blob)
        emit(f"[{elapsed:9.3f}] {len(blob):3d}  {hexs}")
        emit(f"{'':12} {'':3}  {text}")
        emit("")
        frame.clear()

    deadline = start + duration if duration else None
    try:
        while deadline is None or time.monotonic() < deadline:
            chunk = ser.read(1024)
            now = time.monotonic()
            if chunk:
                if frame and now - last_rx > gap:
                    flush_frame()
                frame.extend(chunk)
                last_rx = now
            elif frame and now - last_rx > gap:
                flush_frame()
    except KeyboardInterrupt:
        pass
    finally:
        flush_frame()
        ser.close()

    # Summary: heartbeats dominate by volume and are the least interesting part
    # of a capture, so collapse identical frames and show what varies.
    emit(f"# stopped after {time.monotonic() - start:.1f}s")
    emit(f"# {len(frames)} frames, {len(set(f for _, f in frames))} distinct")
    if frames:
        counts: dict[bytes, int] = {}
        for _, blob in frames:
            counts[blob] = counts.get(blob, 0) + 1
        emit("# most repeated:")
        for blob, n in sorted(counts.items(), key=lambda kv: -kv[1])[:8]:
            emit(f"#   x{n:<5} {len(blob):3d}B  {blob[:32].hex()}")
        lengths: dict[int, int] = {}
        for _, blob in frames:
            lengths[len(blob)] = lengths.get(len(blob), 0) + 1
        emit("# frame lengths: "
             + ", ".join(f"{ln}B x{n}" for ln, n in sorted(lengths.items())))
        heads: dict[bytes, int] = {}
        for _, blob in frames:
            heads[blob[:2]] = heads.get(blob[:2], 0) + 1
        emit("# leading 2 bytes: "
             + ", ".join(f"{h.hex()} x{n}"
                         for h, n in sorted(heads.items(), key=lambda kv: -kv[1])[:6]))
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
    ap.add_argument("-d", "--duration", type=float,
                    help="stop after N seconds (default: run until Ctrl-C)")
    ap.add_argument("-n", "--note",
                    help="one-line description of the stimulus, recorded in the file")
    ap.add_argument("--gap", type=float, default=0.05,
                    help="idle seconds treated as a frame boundary (default 0.05)")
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
        capture(port, args.baud, args.out, args.duration, args.note, args.gap)


if __name__ == "__main__":
    main()
