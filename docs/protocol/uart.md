# UART0 protocol — X-C13SG ↔ N32G435

The serial link between the Wi-Fi module and the main MCU. Every action the MOVAhome
app can perform crosses this link, so decoding it is the core of the project.

**Status: not yet captured.** This document holds the method and will hold the
findings.

## Where to probe

**Not on the module's designated UART pins.** Solder inspection shows UART0 (pins
6/7) and UART1 (pins 4/22) are both unconnected on this board. The host link is on
the bottom-edge pads. See `../hardware/module-x-c13sg.md` for the evidence.

Module pin 1 is the top-left pad with the antenna oriented upward, so the bottom row
reads **9 at the left through 15 at the right**. These pads are ~2.35 mm long and
fully exposed — considerably easier to solder to than the side castellations.

| Module pin | Bottom-row position | Vendor name | Expected role |
|---|---|---|---|
| **9** | 1st from left | GPIO12 | data link — candidate TX or RX |
| **10** | 2nd | GPIO1 | data link — candidate TX or RX |
| 11 | 3rd | GPIO3 "Factory" | factory-reset input |
| 12 | 4th | GPIO4 "Ready" | boot status out |
| 13 | 5th | GPIO5 "Link" | Wi-Fi status out |
| 14 | 6th | GND | reference |
| 15 | 7th (rightmost) | +3.3V | supply — do not probe as signal |

Pin 3 (RESET, left edge) is also wired; the MCU can reset the module.

The vendor pin names come from ChipFresh's reference firmware. Dreame ships custom
firmware and BL602 can mux any peripheral to any pin, so treat the "expected role"
column as hypothesis, not fact.

### Pads 9 and 10 carry 100 Ω series resistors

Measured on the board. This is **series termination**, the standard treatment for a
chip-to-chip digital link, and it corroborates 9/10 as the data lines rather than
status.

It also defeats naive tracing: a multimeter's continuity buzzer typically triggers
below ~50 Ω, so 100 Ω reads as an open circuit. **Use resistance mode on the 200 Ω
range instead** — the correct MCU pin reads ~100 Ω from the module pad, not zero. Or
trace in two hops: module pad → near resistor pad (~0 Ω), far resistor pad → MCU pin
(~0 Ω).

The resistor pads are also the better place to solder a probe wire: larger and more
robust than the module's castellations, carrying the same signal.

### Trace before you probe

Cheaper and more definitive than any capture: trace each soldered module pad through
to its N32G435 pin and look the pin number up in `../hardware/n32g435-pinout.md`.

If pads 9 and 10 land on **pins 12+13** the link is USART2; **21+22** is USART3;
**30+31** is USART1. The MCU pin that is a *TX* is the module's *RX*, which resolves
the direction of each line before a probe is soldered. A landing on a plain GPIO with
no serial alternate function would instead mean the link is bit-banged or that the
pad carries status.

All three USARTs remain candidates — the `烧录口1` header turned out to be SWD, so
USART1 is not spoken for after all.

### Instrument choice

A USB-UART adapter reads one line at a time, which makes characterising five unknown
signals slow and makes it easy to mistake a status line for a dead data line. An
8-channel logic analyzer with Sigrok/PulseView captures all five simultaneously and
its UART decoder recovers the baud rate automatically. Worth the ~$10.

With only a UART adapter: try pin 9 first, then pin 10, scanning bauds at each. The
line that yields clean framing is the module's transmit; the other is most likely
receive.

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
3. **Try the debug console on pin 22 anyway.** UART1_TX is not routed on this board,
   but an unrouted pin says nothing about whether the firmware still drives it — and
   BL602 SDK builds commonly emit a boot banner on UART1 regardless. Solder a wire to
   the free castellation (right edge, 2nd from top) and listen at 2000000 and 115200.
   A banner naming the SDK version, or better the application layer, can identify the
   protocol before any frame analysis. Being unrouted makes this *easier* to tap, not
   harder — nothing else drives the line.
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
