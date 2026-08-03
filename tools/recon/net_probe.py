#!/usr/bin/env python3
"""Probe a stock PF10 Pro for a local control protocol (Track A).

Answers one question: does the feeder speak anything on the LAN, or is it purely a
cloud client? A miIO reply would be the good outcome — that is the Xiaomi/Dreame
local protocol, and Dreame is a Xiaomi ecosystem brand.

    ./net_probe.py                  # broadcast miIO discovery, listen for Tuya
    ./net_probe.py --ip 192.168.1.5 # also probe one host directly

Standard library only.
"""

import argparse
import socket
import struct
import time

MIIO_PORT = 54321
TUYA_PORTS = (6666, 6667)

# miIO "hello": magic 0x2131, length 32, then unknown/device/stamp and a 16-byte
# checksum field, all 0xFF. Unauthenticated — no device token needed.
MIIO_HELLO = bytes.fromhex("21310020" + "ffffffff" * 3 + "ff" * 16)


def miio_discover(timeout: float, target: str | None) -> list[tuple[str, bytes]]:
    dest = target or "255.255.255.255"
    print(f"miIO discovery -> {dest}:{MIIO_PORT} ({timeout:.0f}s)")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    sock.settimeout(0.5)
    sock.sendto(MIIO_HELLO, (dest, MIIO_PORT))

    found = []
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            data, addr = sock.recvfrom(1024)
        except socket.timeout:
            continue
        if len(data) < 32 or data[:2] != b"\x21\x31":
            continue
        device_id, stamp = struct.unpack(">II", data[8:16])
        token = data[16:32]
        print(f"  {addr[0]}  device id 0x{device_id:08x}  uptime {stamp}s")
        if token not in (b"\x00" * 16, b"\xff" * 16):
            print(f"    token in handshake: {token.hex()}")
        else:
            print("    token withheld — extract it from the app or cloud")
        found.append((addr[0], data))
    sock.close()

    if not found:
        print("  no reply")
    return found


def tuya_listen(timeout: float) -> bool:
    """Tuya devices beacon their presence every few seconds on UDP 6666/6667."""
    print(f"\nListening for Tuya broadcasts on {TUYA_PORTS} ({timeout:.0f}s)")
    socks = []
    for port in TUYA_PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("", port))
        except OSError as exc:
            print(f"  cannot bind {port}: {exc}")
            s.close()
            continue
        s.settimeout(0.5)
        socks.append(s)

    seen = False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and socks:
        for s in socks:
            try:
                data, addr = s.recvfrom(2048)
            except socket.timeout:
                continue
            print(f"  {addr[0]}: {data[:64].hex()}")
            seen = True
    for s in socks:
        s.close()

    if not seen:
        print("  nothing heard")
    return seen


def scan_ports(ip: str) -> None:
    """Quick TCP check of the ports these ecosystems actually use."""
    ports = {80: "http", 443: "https", 6668: "Tuya local", 8883: "MQTT/TLS",
             1883: "MQTT", 54321: "miIO (tcp)"}
    print(f"\nTCP scan of {ip}")
    for port, name in sorted(ports.items()):
        s = socket.socket()
        s.settimeout(1.0)
        state = "open" if s.connect_ex((ip, port)) == 0 else None
        s.close()
        if state:
            print(f"  {port:>5}/tcp open   {name}")
    print("  (silence here means closed or filtered, not that the host is down)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ip", help="feeder address, if known")
    ap.add_argument("-t", "--timeout", type=float, default=8.0)
    args = ap.parse_args()

    hits = miio_discover(args.timeout, args.ip)
    tuya = tuya_listen(args.timeout)
    if args.ip:
        scan_ports(args.ip)

    print("\n--- summary")
    if hits:
        print("miIO responder found. Track A is live: get the device token and")
        print("talk to it locally. See docs/protocol/network-recon.md.")
    elif tuya:
        print("Tuya broadcasts seen. Track A via the Tuya local protocol; you will")
        print("need the device's local key.")
    else:
        print("No local protocol answered. Not yet conclusive — confirm by blocking")
        print("the feeder's WAN access and checking whether the app still controls")
        print("it on-LAN. If it goes dead, the device is cloud-only and Track B")
        print("(reflash the module) is the way in.")


if __name__ == "__main__":
    main()
