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

### Confirmed by continuity tracing

| Module pin | Vendor name | MCU pin | MCU function | Direction | Carries |
|---|---|---|---|---|---|
| **9** | GPIO12 | **PB7** (LQFP48 pin 43) | `USART1_RX` | module → MCU | **commands** |
| **10** | GPIO1 | **PB6** (LQFP48 pin 42) | `USART1_TX` | MCU → module | **telemetry** |

Both data lines land on the same peripheral's TX/RX pair, so the link is **USART1 on
the PB6/PB7 remap** rather than the default PA9/PA10. Because the MCU's TX must face
the module's RX, this also fixes the direction of each line:

- **Pin 9 carries commands** — app/cloud asking the feeder to dispense, schedule, etc.
- **Pin 10 carries telemetry** — bowl weight, food level, status and errors.

Both pads sit behind 100 Ω series resistors (see below).

Still unprobed, all on the bottom row:

| Module pin | Position | Vendor name | Expected role |
|---|---|---|---|
| 11 | 3rd from left | GPIO3 "Factory" | factory-reset input |
| 12 | 4th | GPIO4 "Ready" | boot status out |
| 13 | 5th | GPIO5 "Link" | Wi-Fi status out |
| 14 | 6th | GND | reference |
| 15 | 7th (rightmost) | +3.3V | supply — do not probe as signal |

Pin 3 (RESET, left edge) is also wired; the MCU can reset the module.

The vendor pin names come from ChipFresh's reference firmware. Dreame ships custom
firmware and BL602 can mux any peripheral to any pin, so treat the "expected role"
column as hypothesis, not fact.

### Which peripheral, and so which baud

PB6/PB7 host three possibilities. Ranked:

1. **USART1 (remap)** — most likely. Expect **115200**.
2. **LPUART** — also on these pins, and the datasheet notes LPUART *"supports wakeup
   MCU in STOP2 mode."* For a feeder with battery backup, letting the module wake a
   sleeping MCU is a plausible design. Expect **9600**.
3. **I²C1** — effectively ruled out. The 100 Ω series resistors are push-pull series
   termination; I²C is open-drain and wants pull-ups to rail instead.

Both plausible rates are already first in `uart_sniff.py`'s scan order.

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

### Remaining pads to trace

Pads 9 and 10 are done. Pads 11, 12 and 13 are still unidentified; tracing them to
MCU pins would confirm whether they are the status lines the vendor names suggest, or
something Dreame repurposed. Look pin numbers up in `../hardware/n32g435-pinout.md`.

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

1. **Passive tap only, and 3.3 V logic.** Connect adapter RX to the module pin and
   share ground. Do not connect adapter TX while sniffing — driving a line that the
   module or MCU is also driving risks damaging one of them.

   Both ends of this link are 3.3 V: the module datasheet specifies 3.3 V TTL, and
   the N32G435's I/O footnote reads *"TTa: 3.3V Standard IO"* — **not 5 V tolerant**.
   Many CH340/CP2102/FTDI boards ship jumpered to 5 V. Set yours to 3.3 V before it
   touches the board; the MCU firmware cannot be replaced if you kill it.
2. **Find the baud rate**, scanning on **pin 10**. The telemetry side is the chattier
   of the two, so there is more traffic for the scanner to lock onto. Try **115200
   first, then 9600** — the two rates the peripheral candidates imply. Wrong baud
   yields consistent-looking garbage rather than obvious noise. Others: 57600, 38400,
   19200, 921600.
3. **Try the debug console on pin 22 anyway.** UART1_TX is not routed on this board,
   but an unrouted pin says nothing about whether the firmware still drives it — and
   BL602 SDK builds commonly emit a boot banner on UART1 regardless. Solder a wire to
   the free castellation (right edge, 2nd from top) and listen at 2000000 and 115200.
   A banner naming the SDK version, or better the application layer, can identify the
   protocol before any frame analysis. Being unrouted makes this *easier* to tap, not
   harder — nothing else drives the line.
4. **Capture with stimulus, on pin 9.** The command side is where cause and effect
   are cleanest: trigger one action in the app and exactly one command should appear.
   Idle traffic is mostly heartbeat. Pair each log with a known action, one at a
   time:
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

### It is plain ASCII, line-oriented

**115200 8N1, CR-terminated text.** Not a binary protocol — no framing header, no
length field, no checksum. Commands and responses are human-readable words.

This is far better than the Tuya-style binary framing anticipated: replacement
firmware only has to emit the right strings, and the capture is readable without a
decoder.

### The MCU is the master

The N32G435 polls; the Wi-Fi module answers. That inverts the natural assumption that
a cloud-connected module pushes commands inward.

Observed at idle, roughly every 200 ms:

```
[MCU → module]  get_down\r
[module → MCU]  down none\r
```

`down` is almost certainly *download*: the MCU asks "is there anything from the
cloud?" and the module replies `none` when nothing is pending. A queued app command
should therefore appear as a different `down …` response, in the same poll slot.

That structure has a useful consequence for Track B — replacement firmware is a
**responder**, not an initiator. It only has to answer the MCU's polls, which is a
much simpler thing to get right than driving a device unprompted.

### It is the Xiaomi MIoT serial protocol

Not a bespoke Dreame invention — a **published standard**. See
[`miot-serial.md`](miot-serial.md) for the full command set, status codes, and what
it means for replacement firmware. The device's capabilities are described by a
public MIoT spec keyed on its model string, so recovering that model turns every
siid/piid number into a named property.

### Capture notes

- The link is silent when the feeder is powered off — verify power before
  diagnosing a wiring fault.
- After any bus-contention episode the FTDI and kernel buffers hold megabytes of
  stale garbage. `uart_dual.py` flushes twice at start; a huge opening frame of
  repeating `80` or `00`/`ff` bytes is that residue, not real traffic.
| | | | |
