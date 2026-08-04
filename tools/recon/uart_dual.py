#!/usr/bin/env python3
"""Capture both directions of the X-C13SG <-> N32G435 link on one timebase.

Two adapters, receive-only, sharing a clock. Seeing a command and the reply it
provokes in one ordered log is most of the work in decoding an unknown protocol --
with a single adapter you capture one direction at a time and have to pair frames
across separate runs by guesswork.

    ./uart_dual.py -d 60 -n "idle baseline"
    ./uart_dual.py -d 25 -n "app dispense 2 portions" -o captures/004.log

WIRING -- receive only, both adapters:

    cmd-port RX  -> module pad 9   (module -> MCU, the module's answers)
    tlm-port RX  -> module pad 10  (MCU -> module, the MCU's polls)
    both     GND -> board ground
    both     TX  -> NOT CONNECTED

Never connect an adapter's TX to either pad. Both are actively driven -- pad 9 by
the module, pad 10 by the MCU -- and a UART TX line idles high, so an attached TX
fights the real driver continuously, not just while transmitting. On pad 9 the
100 ohm series resistor sits on the MCU side and does not protect against this.

Requires pyserial.
"""

import argparse
import sys
import threading
import time

try:
    import serial
except ImportError:
    sys.exit("pyserial is required:  pip install pyserial")

# The MCU is the master: it polls the module, the module answers.
MOD, MCU = "MOD", "MCU"   # MOD = module->MCU (pad 9), MCU = MCU->module (pad 10)


def reader(port, baud, label, gap, stop, sink, lock, start, live):
    """Assemble frames on idle gaps and stamp them against the shared clock."""
    try:
        ser = serial.Serial(port, baud, timeout=0.02)
    except serial.SerialException as exc:
        with lock:
            sink.append((0.0, label, b"", f"cannot open {port}: {exc}"))
        return

    # Drain before capturing. reset_input_buffer() alone is not enough: the
    # macOS FTDI driver keeps its own queue, so a backlog accumulated since the
    # port was last read surfaces as one enormous opening frame. Read and
    # discard until the line has actually been idle for a full gap period, so
    # capture begins on a real frame boundary.
    ser.reset_input_buffer()
    drain_until = time.monotonic() + 2.0
    last_data = time.monotonic()
    while time.monotonic() < drain_until:
        if ser.read(4096):
            last_data = time.monotonic()
        elif time.monotonic() - last_data > gap:
            break

    frame = bytearray()
    frame_start = None
    last = time.monotonic()

    def flush():
        nonlocal frame_start
        if frame:
            blob = bytes(frame)
            ts = frame_start - start
            with lock:
                sink.append((ts, label, blob, None))
                if live:
                    # Echo as it arrives so whoever is working the app can see
                    # their action land. ASCII, since the protocol is text.
                    txt = "".join(chr(b) if 0x20 <= b < 0x7F else "."
                                  for b in blob)
                    print(f"[{ts:8.3f}] {label} {len(blob):3d}  {txt}",
                          flush=True)
            frame.clear()
            frame_start = None

    with ser:
        while not stop.is_set():
            chunk = ser.read(4096)
            now = time.monotonic()
            if chunk:
                if frame and now - last > gap:
                    flush()
                if not frame:
                    frame_start = now
                frame.extend(chunk)
                last = now
            elif frame and now - last > gap:
                flush()
        flush()


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cmd-port", default="/dev/cu.usbserial-ADAPTER_B",
                    help="adapter whose RX is on module pad 9 (commands)")
    ap.add_argument("--tlm-port", default="/dev/cu.usbserial-ADAPTER_A",
                    help="adapter whose RX is on module pad 10 (telemetry)")
    ap.add_argument("-b", "--baud", type=int, default=115200)
    ap.add_argument("-d", "--duration", type=float, default=30.0)
    ap.add_argument("-n", "--note", help="what stimulus was applied")
    ap.add_argument("-o", "--out", help="write the log here as well as stdout")
    ap.add_argument("--gap", type=float, default=0.05,
                    help="idle seconds treated as a frame boundary")
    ap.add_argument("-q", "--quiet", action="store_true",
                    help="suppress the live echo; only print the summary")
    args = ap.parse_args()

    sink, lock, stop = [], threading.Lock(), threading.Event()
    start = time.monotonic()

    live = not args.quiet
    threads = [
        threading.Thread(target=reader,
                         args=(args.cmd_port, args.baud, MOD, args.gap,
                               stop, sink, lock, start, live),
                         daemon=True),
        threading.Thread(target=reader,
                         args=(args.tlm_port, args.baud, MCU, args.gap,
                               stop, sink, lock, start, live),
                         daemon=True),
    ]
    for t in threads:
        t.start()

    print(f"capturing {args.duration:.0f}s at {args.baud} baud"
          + (f" -- {args.note}" if args.note else ""), file=sys.stderr)
    try:
        time.sleep(args.duration)
    except KeyboardInterrupt:
        pass
    stop.set()
    for t in threads:
        t.join(timeout=2)

    with lock:
        frames = sorted(sink, key=lambda r: r[0])

    lines = [
        f"# {time.strftime('%Y-%m-%d %H:%M:%S')}  {args.baud} baud  "
        f"{args.duration:.0f}s",
        f"# note: {args.note}" if args.note else "# note: (none)",
        f"# MOD = module pad 9,  module -> MCU  (answers)  ({args.cmd_port})",
        f"# MCU = module pad 10, MCU -> module  (polls)    ({args.tlm_port})",
        "# columns: [elapsed] DIR length  hex / ascii",
        "",
    ]
    for ts, label, blob, err in frames:
        if err:
            lines.append(f"# ERROR {label}: {err}")
            continue
        text = "".join(chr(b) if 0x20 <= b < 0x7F else "." for b in blob)
        lines.append(f"[{ts:8.3f}] {label} {len(blob):3d}  "
                     + " ".join(f"{b:02x}" for b in blob))
        lines.append(f"{'':10} {'':3} {'':3}  {text}")

    # Per-direction summary. Heartbeats dominate by volume; collapsing identical
    # frames is what makes the interesting traffic visible.
    for label in (MCU, MOD):
        blobs = [b for _, l, b, e in frames if l == label and not e]
        lines += ["", f"# === {label}: {len(blobs)} frames, "
                      f"{len(set(blobs))} distinct"]
        if not blobs:
            lines.append("#   (nothing received -- check RX wire and ground)")
            continue
        counts = {}
        for b in blobs:
            counts[b] = counts.get(b, 0) + 1
        for b, n in sorted(counts.items(), key=lambda kv: -kv[1])[:12]:
            # The protocol is line-oriented ASCII, so show text where it reads.
            printable = all(0x20 <= c < 0x7F or c in (0x0d, 0x0a) for c in b)
            shown = (repr(b.decode("ascii", "replace")) if printable
                     else b[:32].hex())
            lines.append(f"#   x{n:<4} {len(b):3d}B  {shown}")
        lengths = {}
        for b in blobs:
            lengths[len(b)] = lengths.get(len(b), 0) + 1
        lines.append("#   lengths: "
                     + ", ".join(f"{k}B x{v}" for k, v in sorted(lengths.items())))
        heads = {}
        for b in blobs:
            heads[b[:2]] = heads.get(b[:2], 0) + 1
        lines.append("#   leading 2B: "
                     + ", ".join(f"{h.hex()} x{n}" for h, n in
                                 sorted(heads.items(), key=lambda kv: -kv[1])[:6]))

    text = "\n".join(lines)
    print("\n".join(l for l in lines if l.startswith("#")))
    if args.out:
        with open(args.out, "w") as fh:
            fh.write(text + "\n")
        print(f"\n# written to {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
