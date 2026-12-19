# 上位机1 — factory test port (Track C)

An unpopulated 4-pad header wired to a **dedicated UART on the N32G435**, separate
from the one serving the Wi-Fi module. If production firmware answers on it, this is
the least invasive route to local control of the whole project.

> ## ❌ Closed — this route is a dead end
>
> UART4 is **not initialised in production firmware**. Both PB0 and PB1 sit at
> ~0.5 V, the floating reset default for an unconfigured GPIO, and nothing is
> emitted at any baud rate. There is no way in through this header.
>
> The port itself works: [ArtNlk/mova_pf10a_firmware](https://github.com/ArtNlk/mova_pf10a_firmware)
> replaces the MCU firmware on the same board and uses UART4 at 115200 for its logs.
> That does not reopen the route for stock firmware.
>
> Kept as a record so nobody repeats the investigation. The rest of this document
> is the reasoning and the measurements.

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

**1 — Listen through boot.** *(done — silent)* Tap pad 2, ground on pad 1, adapter TX
disconnected and set to 3.3 V.

```
tools/recon/uart_sniff.py --scan --dwell 8
```

## Silent TX: what it does and does not mean

Nothing was received at any rate. This is **not** conclusive, because **factory test
ports are commonly request/response rather than chatty** — a production device that
continuously emitted debug output would be the unusual case. The firmware may be
listening on `UART4_RX` and simply waiting to be addressed.

**2 — Triage with a multimeter.** Measure DC volts on pad 2 (PB0) against pad 1, with
the board running:

| Reading | Interpretation |
|---|---|
| ~3.3 V steady | Configured as UART TX, idling high. Alive but quiet — proceed to step 3 |
| ~0 V | Driven low; likely a GPIO output, not UART |
| Floating, unstable ~0.5–2 V | High-impedance input; UART4 probably never initialised |

**3 — Poke it.** With no output to scan against the baud rate is unknown, so sweep
baud and payload together:

```
tools/recon/uart_poke.py
```

Adapter TX goes on **pad 3** (PB1, an MCU input — safe to drive). Never on pad 2,
which the MCU drives itself. The tool tries line endings, `AT`, `?`, `help`,
`version`, Ctrl-C, a Tuya heartbeat frame and `ENQ` across eight rates, and reports
anything that answers. Add your own with `--probe`.

**4 — Correlate with the module link.** If the port does answer, capture it alongside
the module link. A framing that appears on both is strong evidence of a shared
internal protocol, letting findings transfer between them.

If step 3 is also silent and step 2 showed a floating or low pin, UART4 is not
initialised in production firmware. Track C is then dead and the module link (Track B
groundwork) is the way forward — nothing else is affected.

## Findings

| Property | Value |
|---|---|
| VDD pad rail | **3.3 V**, live output |
| Logic level | **3.3 V, not 5 V tolerant** (datasheet: *"TTa: 3.3V Standard IO"*) |
| Output at boot | **None** at 115200, 9600, 57600, 38400, 19200, 921600, 230400, 74880 |
| PB0 (TX) idle voltage | **~0.5 V** — floating. A configured UART TX idles at 3.3 V |
| PB1 (RX) idle voltage | **~0.5 V** — floating. A configured UART RX carries a pull-up |
| Verdict | **UART4 not initialised in production firmware** |

## Conclusion

Both pins float at the reset default for an unconfigured GPIO, and nothing is emitted
at any rate. The peripheral is never brought up, so `uart_poke.py` was not run — with
TX unconfigured the MCU could not answer even if it heard us.

This fits a common manufacturing pattern: the line flashes a test firmware, runs the
jig, then overwrites it with production firmware that has the test code compiled out.
The header survives on the PCB because respinning the board to delete it costs more
than leaving it unpopulated.

`uart_poke.py` remains in `tools/recon/` — it is a general-purpose request/response
prober, useful against any silent UART, not just this one.

### The only way this reopens

A firmware dump over SWD (`烧录口1`) would show whether UART4 code exists at all and,
if so, what gates it — a build flag, a GPIO strap, a magic sequence. Worth revisiting
only if the module link proves intractable, since that link is known to carry live
traffic and this one is known not to.
