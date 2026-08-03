# 上位机1 — factory test port (Track C)

An unpopulated 4-pad header wired to a **dedicated UART on the N32G435**, separate
from the one serving the Wi-Fi module. If production firmware answers on it, this is
the least invasive route to local control of the whole project.

**Status: traced, not yet listened to.**

## Pinout

Traced with a multimeter; MCU functions from `../hardware/n32g435-pinout.md`.
Numbered along the header in the order traced, GND at one end and VDD at the other.

| Pad | Signal | MCU pin | Direction |
|---|---|---|---|
| 1 | GND | — | Reference for all measurements |
| 2 | **PB0 = `UART4_TX`** | LQFP48 pin 18 | MCU → host. **Listen here.** |
| 3 | **PB1 = `UART4_RX`** | LQFP48 pin 19 | host → MCU. Drive here to send commands. |
| 4 | VDD | — | **Measured 3.3 V**, a live output rail |

Elsewhere in these docs "module pad *n*" always refers to the X-C13SG's 23 pads;
pads named here without that qualifier are this header's four.

`上位机` (*shàngwèijī*) is standard Chinese industrial usage for the PC side of a
PC↔device link; the counterpart `下位机` is the embedded MCU. This is the production
line's test and calibration interface.

## Why this route is attractive

**UART4 is a separate peripheral from USART1**, which carries the Wi-Fi module. The
MCU therefore has an otherwise-unused serial channel exposed on an unpopulated
header, with nothing contending for the bus.

Wiring an ESP32 here would mean:

- The X-C13SG stays **completely stock** — no reflashing, no brick risk
- The MOVAhome app and cloud **keep working**, with local control alongside
- A private channel to the chip that actually runs the feeder
- Reversible: unsolder four wires and the unit is factory-original

Compare Track B, which requires flashing the module and permanently replaces its
cloud function.

## The open question

Whether the production firmware enables UART4 at all. Three outcomes, in decreasing
order of luck:

1. **Live command set.** A test protocol accepting dispense, calibration and status
   commands. Track C wins outright.
2. **Factory mode only.** UART4 enabled behind a GPIO strap, a magic byte sequence,
   or a boot-time window. Recoverable — find the trigger.
3. **Write-only or disabled.** Diagnostics with no input handling, or the peripheral
   never initialised. Track C is dead; nothing else is affected.

## Method

### ⚠️ 3.3 V logic — not 5 V tolerant

The VDD pad measures **3.3 V**, and the datasheet's I/O footnote reads
*"TTa: 3.3V Standard IO."* PB0 and PB1 are plain 3.3 V pins with **no 5 V
tolerance**.

- **Set the USB-UART adapter to 3.3 V before it touches the board.** Many
  CH340/CP2102/FTDI boards ship jumpered to 5 V. Driving 5 V into `UART4_RX` risks
  killing the MCU — and with it the feeder firmware, which cannot be replaced.
- **Leave the adapter's TX disconnected while listening.** An idle 5 V TX line
  resting on PB1 is exactly the failure case.
- **Do not power an ESP32 from the VDD pad.** An ESP32 draws ~300 mA peaks on
  transmit; this rail is sized for a test jig's logic, and browning out the MCU
  mid-dispense is a bad failure mode. Power any future ESP32 from the DC input.

That the rail is live confirms the port is powered. It says nothing about whether
firmware has UART4 enabled — only listening answers that.

**1 — Listen through boot.** Tap pad 2, ground on pad 1, adapter TX disconnected and
set to 3.3 V. Factory ports frequently emit a banner or self-test output unprompted,
which settles outcome 3 immediately.

```
tools/recon/uart_sniff.py --scan --dwell 8
```

Expect 115200 or 9600.

**2 — If silent, probe for input handling.** Only after establishing the baud, and
only with the adapter's TX on pad 3 — pad 3 is an MCU *input*, so driving it is safe
in a way that driving pad 2 would not be. Try, in order: bare newlines, `AT\r\n`,
`?\r\n`, `help\r\n`, and a `55 AA` framed packet in case it shares framing with the
module link.

**3 — Correlate with the module link.** If both ports speak, capture them together.
A command whose framing appears on both is strong evidence of a shared internal
protocol, which would let findings from one transfer directly to the other.

## Findings

| Property | Value |
|---|---|
| VDD pad rail | **3.3 V**, live output |
| Logic level | **3.3 V, not 5 V tolerant** (datasheet: *"TTa: 3.3V Standard IO"*) |
| Baud rate | *pending* |
| Output at boot | *pending* |
| Responds to input | *pending* |
| Framing | *pending* |
