# Network reconnaissance — stock firmware

What an unmodified PF10 Pro does on the LAN. Determines whether **Track A** (local
control with no hardware modification) is possible at all.

**Status: not yet run.** Method below; findings to follow.

Run against the intact unit, on stock firmware, paired to the MOVAhome app as
normal. Nothing here modifies the device.

## Method

`tools/recon/net_probe.py` automates steps 2 and 3.

**1 — Locate it.** The module's MAC is in the `90:EB:48` range.

```
sudo nmap -sn 192.168.1.0/24 | grep -i -B3 "90:EB:48"
```

**2 — miIO probe.** The decisive test. Dreame is a Xiaomi ecosystem brand and Dreame
devices have a track record of answering the Xiaomi local protocol on UDP 54321. The
handshake needs no token, so a reply is free information.

```
tools/recon/net_probe.py --ip <FEEDER_IP>
```

A reply yields a device ID and confirms a live local channel. Control additionally
requires the device token, extracted from the app or the vendor cloud.

**3 — Tuya check.** Tuya-stack devices beacon on UDP 6666/6667 every few seconds and
accept commands on TCP 6668. Covered by the same script.

**4 — Port scan.**

```
sudo nmap -Pn -p- --open <FEEDER_IP>
sudo nmap -Pn -sU -p 123,1982,5353,6666,6667,6668,54321 <FEEDER_IP>
```

**5 — Cloud endpoints.** Filter the router's or AdGuard/Pi-hole's DNS log by the
feeder's IP. The domains it resolves identify whose cloud it is — Dreame's own,
Tuya's, or something else — and that shapes what a local client would have to
imitate.

**6 — The offline test.** No scan substitutes for this. Block the feeder's WAN access
at the router, leave LAN reachable, then check:

| Behaviour | Result |
|---|---|
| Scheduled feeding still fires | |
| App controls it while on the same LAN | |
| Manual button still dispenses | |
| Recovers cleanly when WAN returns | |

If the app keeps working on-LAN with the internet cut, there is a local control path
and Track A is worth real effort. If everything dies, the device is cloud-only and
Track B is the way in.

## Findings

*Empty — populate as results land.*

| Property | Value |
|---|---|
| Feeder IP / MAC | |
| Open TCP ports | |
| Open UDP ports | |
| miIO (54321) responds | |
| Tuya broadcasts | |
| DNS names contacted | |
| Works with WAN blocked | |
