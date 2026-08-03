# UART0 protocol — X-C13SG ↔ N32G435

The serial link between the Wi-Fi module and the main MCU. Every action the MOVAhome
app can perform crosses this link, so decoding it is the core of the project.

**Status: not yet captured.** This document holds the method and will hold the
findings.

## Where to probe

From `../hardware/module-x-c13sg.md`. Module pin 1 is the top-left pad with the
antenna oriented upward.

| Signal | Module pin | Position | Direction |
|---|---|---|---|
| UART0_TX | **7** | left edge, 7th from top | module → MCU |
| UART0_RX | **6** | left edge, 6th from top | MCU → module |
| GND | 8 | left edge, bottom | reference |
| UART1_TX | 22 | right edge, 2nd from top | debug console out |

Check the on-board **烧录口1** header first — it may already break these out. See
`../hardware/teardown.md`.

## Method

Both UART lines are 3.3 V TTL. A 3.3 V USB-UART adapter can read one direction at a
time; capture each separately and correlate by timestamp, or use two adapters to get
both at once.

1. **Passive tap only.** Connect adapter RX to the module pin and share ground. Do
   not connect adapter TX while sniffing — driving a line that the module or MCU is
   also driving risks damaging one of them.
2. **Find the baud rate.** Try **115200 first, then 9600** — between them they cover
   most MCU-to-module links. Wrong baud yields consistent garbage rather than
   plausible frames. Other candidates: 57600, 38400, 19200, 921600.
3. **Capture the debug console (pin 22)** early. A BL602 SDK boot banner often names
   the SDK version and sometimes the application layer, which can identify the
   protocol before any frame analysis.
4. **Capture with stimulus.** Idle traffic is mostly heartbeat. The useful captures
   pair a log with a known action, one action at a time:
   - power-on / boot
   - Wi-Fi connect and disconnect (pull the router)
   - manual feed via the `S1` button
   - app-triggered dispense of 1 portion, then 2, then 5 — the portion count should
     be visible as a changing byte
   - schedule add / edit / delete
   - bowl weight change (add and remove food)
   - error states: empty hopper, jammed auger
5. **Record every capture** in `captures/` as `NNN-<action>-<baud>.log`, with a
   one-line note stating exactly what was done and when.

## What to look for

The topology — Wi-Fi module speaking serial to a host MCU — is the same one Tuya
uses, and OpenBeken ships a **TuyaMCU driver**. Check for Tuya framing first, since
matching it would save substantial work:

> Tuya serial: header `0x55 0xAA`, then version, command, 2-byte big-endian length,
> payload, then a checksum that is the 8-bit sum of all preceding bytes.

If the framing is bespoke Dreame, expect the usual construction anyway: a magic
header, a length field, a sequence number, a command/type byte, payload, and a
checksum or CRC. Establish those six things and the rest follows.

Take care to distinguish **heartbeat/keepalive** frames (fixed period, unchanging
payload) from **event** frames. Heartbeats dominate a capture by volume and are the
least interesting part of it.

## Findings

*Empty — populate as captures land.*

### Frame format

| Offset | Field | Notes |
|---|---|---|
| | | |

### Commands

| ID | Direction | Meaning | Payload |
|---|---|---|---|
| | | | |
