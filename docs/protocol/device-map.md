# Device map — `mova.feeder.q2401`

> **Validated end to end on hardware.** `tools/miot_module_sim.py` impersonated the
> module and commanded a real dispense from a laptop, with nothing flashed:
>
> ```
> → down action 3 1 1 1
> ← result 3 1 0 1 1
> ← properties_changed 2 1 2          status → feeding
> ← properties_changed 2 1 1          status → normal
> ← event_occured 5 1 1 2 2 1 3 …     trigger 2 (remote), 1 portion
> ← properties_changed 5 2 1
> ```

What each siid/piid actually means, derived from captured traffic. The published MIoT
spec for this model is a stub (see [`miot-serial.md`](miot-serial.md)), so everything
here comes from controlled experiments rather than documentation.

Confidence is stated per row. Treat **confirmed** as safe to build on and
**hypothesis** as needing another experiment.

## The dispense action — confirmed

```
down action 3 1 1 <portions>
```

siid 3, aiid 1, with input argument piid 1 carrying the portion count.

Confirmed by a two-point test: requesting 1 portion from the app produced
`down action 3 1 1 1`, requesting 3 produced `down action 3 1 1 3`, with everything
else in the exchange identical. This is the command an integration needs to send.

The full exchange for one dispense:

```
↓ down action 3 1 1 1              cloud asks for 1 portion
↑ ok
↑ properties_changed 2 1 2         status -> feeding
↑ properties_changed 5 2 1         portions dispensed = 1
↑ event_occured 5 1 1 2 2 1 3 1785834220
↑ properties_changed 4 1 11        bowl weight
↑ properties_changed 4 1 15        bowl weight, after food lands
↑ properties_changed 2 1 1         status -> normal
```

## Schedules — `3/6`, confirmed

A single string property holds the entire schedule list as **fixed-width 5-byte
records, hex-encoded and concatenated with no delimiter**. Writing the property
replaces the whole list; an empty string clears it.

```
down set_properties 3 6 "FF07000101FF0C0F0201FF122D0301"
                        └──── 1 ───┘└──── 2 ───┘└──── 3 ───┘
```

| Byte | Field | Notes |
|---|---|---|
| 0 | Day bitmask | `FF` = every day. The app only ever writes `FF`, but the field **is** honoured — bit 0 = Monday, see below |
| 1 | Hour | Plain binary, not BCD: `0x12` = 18 |
| 2 | Minute | `0x2D` = 45 |
| 3 | Portions | |
| 4 | **Enabled flag** | `01` active, `00` skipped — **confirmed** |

Verified by adding three schedules one at a time and watching the string grow:

| Entered in app | Record |
|---|---|
| 07:00, 1 portion | `FF 07 00 01 01` |
| 12:15, 2 portions | `FF 0C 0F 02 01` |
| 18:45, 3 portions | `FF 12 2D 03 01` |

Deleting all schedules writes `""`.

### The enabled flag — confirmed

The app's *"disable next scheduled feeding"* toggle clears byte 4 on whichever
schedule is next, leaving the rest of the string untouched:

```
enabled   FF07000101 FF0C0F0201 FF122D03 01
disabled  FF07000101 FF0C0F0201 FF122D03 00
```

### The day bitmask — solved, and it is a feature the app lacks

**The MOVAhome app offers no per-day scheduling at all**, so every schedule it writes
carries `FF`. That is exactly why the bit order could not be recovered from any
amount of app-driven capture, and why listening to stock firmware would never have
answered it — the answer required *writing* a mask, which needs the link.

Resolved by experiment; see the table further down. An integration can expose
weekday scheduling that the official app cannot.

## Properties

| siid/piid | Meaning | Values seen | Confidence |
|---|---|---|---|
| **2/1** | **Device status / fault** | `1` normal · `2` feeding in progress · `4` hopper empty | **confirmed** — read 4 during a low-food fault, 1 after refilling, and observed stepping 2→1 across a dispense |
| 2/2 | Fault code, distinct from status | `4` during low-food fault, `0` after refill | hypothesis — tracked 2/1 across the refill but not during feeding |
| **4/1** | **Bowl weight, grams** | 6, 11, 12, 15, 46 … | **confirmed** — a capture ending `4 1 12` coincided with the app reporting "12 g left in bowl" |
| **5/2** | **Portions in the last dispense** | `1` after a 1-portion feed, `3` after a 3-portion feed | **confirmed** — tracks the requested count exactly |
| **3/2** | **Indicator light**, writable | `0` off · `1` on | **confirmed** — `down set_properties 3 2 0` / `3 2 1` toggled it from the app |
| **3/5** | **Portion size, grams** | `5` default, set to `6` and `9` | **confirmed** — app's portion-weight setting writes it |
| **3/4** | Portion size in 0.1 g | `50`, `60`, `90` — always 10× `3/5` | **confirmed** — written together with 3/5 |
| **3/6** | **Schedule list** | see above | **confirmed** |
| 3/1 | unknown | `0` | — |
| 3/3 | unknown | `1` | — |
| 4/2 | unknown | `66`, seen **once** | unconfirmed — see below |
| 4/3 | unknown | `3`, seen **once** | unconfirmed |
| 4/4 | unknown | `10`, seen **once** | unconfirmed |
| 2/4, 3/7 | **do not exist** | `-4003` | confirmed |

## Actions

| Call | Meaning | Confidence |
|---|---|---|
| `down action 3 1 1 <portions>` | **Dispense** N portions | **confirmed** |
| `down action 6 1 1 0` | **Zero / tare the scale** | **confirmed** — `4/1` went to 0 immediately after |
| `down action 8 2` | **Time sync trigger** — MCU responds by issuing `time posix` | **confirmed**; also fires at boot |

Action results follow `result <siid> <aiid> <code> <piid> <value>`:

```
result 3 1 0 1 1     dispense 1 portion, ok
result 6 1 0 1 0     scale zero, ok
result 8 2 0         time sync, ok
```

## Events

```
event_occured 5 1 1 2 2 <portions> 3 <timestamp>
```

siid 5, eiid 1 — a feed-completed event. Arguments decode as
`piid 1 = trigger source`, `piid 2 = portion count`, `piid 3 = Unix timestamp`.

**The trigger source is confirmed**, and it is exactly what an integration needs to
tell a remote command apart from someone pressing the button:

| Value | Trigger |
|---|---|
| `2` | App / cloud dispense |
| **`3`** | **Device's own schedule firing** — confirmed by writing a schedule and watching it fire |
| `4` | Manual `S1` button press |

Portion count confirmed across dispense captures: requesting 1 and 3 produced 1 and 3.

**Resolved:** the event timestamp is the MCU's wall clock *minus* the timezone
offset we hand it, so with the module on UTC+3 the stamps run exactly 3 h behind
real UTC. Schedules meanwhile fire on the raw epoch. See "Event timestamps are NOT
the wall clock" below — **do not use these stamps for wall-clock time**, use the
moment the event arrived.

## Validated live via the simulator

Weighing service, proven end to end:

| Step | `4/1` |
|---|---|
| Bowl placed on the load cell | 16 g |
| `down action 6 1 1 0` (tare) | **0 g** |
| Dispense 1 portion | **5 g** |

Tare and bowl weight are both confirmed, and `properties_changed 4 1 5` arrives
unprompted — that is the live sensor an integration binds to.

### The MCU retries unacknowledged pushes in a hot loop

With no module answering, one `properties_changed` was retransmitted **354 times in
6 seconds**. Replacement firmware must answer `ok` promptly or the MCU floods the
link. This is not visible in stock captures because the real module always answers.

### Per-day schedules work, though the app cannot set them

Writing `3/6` with a non-`FF` day byte is accepted and reads straight back:

```
down set_properties 3 6 "1F08000201"
result 3 6 0
3/6 -> "1F08000201"
```

The app offers no per-day scheduling at all, so **an integration can expose a feature
the official app cannot**.

**The mask is honoured, and the bit order is now known.**

Eight schedules were written a minute apart, each with a *single* day bit set and a
*distinct portion count* so the feed event would identify which one fired. On a
**Thursday**, exactly one fired:

```
event_occured 5 1  1 3  2 4  3 <ts>      trigger 3 = schedule, 4 portions
```

4 portions was the `days = 0x08` entry, so **bit 3 = Thursday**, and the other seven
were suppressed. That also re-confirms masking with single bits rather than only the
degenerate `0x00` case.

| bit | value | day |
|---|---|---|
| 0 | 1 | Monday |
| 1 | 2 | Tuesday |
| 2 | 4 | Wednesday |
| **3** | **8** | **Thursday — measured** |
| 4 | 16 | Friday |
| 5 | 32 | Saturday |
| 6 | 64 | Sunday |
| 7 | 128 | unused (set in `0xFF`, harmless) |

**Stated precisely:** bit 3 = Thursday is measured. The rest of the table is the
natural consequence of Monday-first ordering, which is the only common convention
that puts Thursday at bit 3 — but it is inference from one observation, not eight.
Confirming the direction needs one more single-bit test on a different weekday.
`0xFF` = every day is consistent either way, and remains the safe default.

### Schedules fire on UTC, not local time

Confirmed by experiment: a schedule written as `20:12` fired when real UTC was
20:12, with the module configured for UTC+3. **Anything writing schedules must
convert local time to UTC first**, or feeds land hours out.

### Event timestamps are NOT the wall clock

The same feed was stamped `1785949920` = **17:12 UTC**, three hours behind the real
20:12 — exactly the configured offset. So the MCU subtracts the timezone offset when
stamping events while evaluating schedules against the raw epoch. This resolves the
open question noted earlier about event times running "~2.7 hours behind".

**Do not trust `event_occured` timestamps for wall-clock time.** Use the moment the
event arrived instead; it is accurate to well under a second.

### At least 10 schedule slots

Ten records were written and read back byte-identical, against the three the app
allows. The real ceiling was not found: a 10-record write is 126 characters, and
`drv_miotMCU`'s own line buffer is 128 bytes. MIoT permits 512, so the buffer is the
limit worth raising before probing further.

### Battery charge is `3/1`

The feeder takes **4S1P AA cells** (~6 V nominal, not 3 V). `3/1` reports charge as a
percentage and matches the app exactly — 100 and 56 read on the wire while the app
displayed 100% and 56%.

It read `0` in every earlier sweep, which was correct: no pack was installed. It was
recorded as "unknown" only because nothing had been connected to measure.

Measured against a bench supply on the battery input:

| Volts | V/cell | `3/1` | Slope |
|---|---|---|---|
| 3.0 | 0.75 | 0 | — |
| 3.4 | 0.85 | 5 | 12 %/V |
| 3.45 | 0.86 | 7 | |
| 3.5 | 0.88 | 8 | 20 %/V |
| 3.75 | 0.94 | 31 | 92 %/V |
| 4.0 | 1.00 | 56 | 100 %/V |
| 4.25 | 1.06 | 91 | **140 %/V** |
| 4.5 | 1.13 | 100 | 36 %/V |
| 5.0 – 6.0 | — | 100 | saturated |

**Not linear.** A shallow tail below 3.5 V, a steep middle, then hard saturation at
4.5 V — an S-curve whose entire dynamic range sits between 3.4 and 4.5 V.

Note what that means in use: four fresh alkalines start at ~6.4 V and the gauge reads
100% until they fall below **1.13 V per cell**, which is roughly the last quarter of
their life. So this is not a fuel gauge — it behaves like a *"is there enough left to
turn the motor"* gauge, which for a feeder is arguably the more useful measurement
even though it presents as a percentage.

An integration should expose `3/1` directly, but treat any movement away from 100% as
a meaningful low-battery signal rather than waiting for it to approach zero.

### Delivery undershoots the configured portion

Three portions at `3/5 = 5 g` added **9 g**, not 15 g. Nominal portion size is a
setting, not a measurement — an integration should treat `4/1` as truth and portion
count as intent.

## Complete property enumeration

Swept siid 1–9 × piid 1–12 with the simulator, recording which return code `0`
versus `-4003`. **19 properties exist; siid 7, 8 and 9 have none.**

| siid/piid | Value at rest | Meaning |
|---|---|---|
| 1/4 | `"0.0.1031"` | **MCU firmware version** (Device Information service) |
| 1/5 | *(empty)* | Serial number, unset |
| **2/1** | `1` | **Status**: 1 normal, 2 feeding, 4 hopper empty |
| 2/2 | `0` | Fault code. Read `4` during a low-food fault and `8` after a stalled feed; **cleared to 0 by a reboot**, so it holds transient state rather than stored condition |
| 2/3 | *(empty)* | unknown |
| **3/1** | `0` | **Battery charge, percent** — confirmed against the app at two points |
| **3/2** | `1` | **Indicator light**, writable |
| 3/3 | `1` | unknown — a flag of some kind |
| **3/4** | `50` | **Portion size in 0.1 g** |
| **3/5** | `5` | **Portion size in grams** |
| **3/6** | `""` | **Schedule list** |
| **4/1** | `0` | **Bowl weight, grams** |
| 4/2 | `0` | **Unexplained.** Read 2 after two feeds, then 40 after a third — matching neither portions (3) nor grams delivered (9). Was 66 before a power cycle, so it does reset at boot |
| **4/3** | `0` | **Feed counter, but not of every dispense.** Confirmed stepping 2 → 3 across one feed with food loaded. However a dispense of 1 portion issued **with the hopper empty** left it at 0 while `5/2` went to 1 and a full `event_occured 5 1` fired — so it appears to count food actually delivered, not dispense commands. Do not use it as a command counter |
| 4/4 | *(empty)* | unknown |
| 5/1, **5/2**, 5/3 | *(empty)* | Feed records; **5/2 = portions in last dispense** |
| 6/1 | *(empty)* | Weighing service |

Two notes from the sweep:

- **`4/2` and `4/3` reset to 0 on power cycle**, so they count since boot rather than
  per day. The app's daily totals must be computed cloud-side from the feed event log,
  which confirms the earlier retraction.
- **siid 8 has no properties but does have action 2** (time sync). A service can be
  action-only, so an empty property sweep does not mean an empty service.

### A parsing trap

The `result` grammar has an **optional** value field, and its absence is positionally
indistinguishable from the start of the next tuple:

```
query   get_properties 4 1  4 2  5 1  5 2
result             4 1 0 0  4 2 0 0  5 1 0  5 2 0
                   └ 4 ──┘  └ 4 ──┘  └ 3 ┘  └ 3 ┘
```

Parsing positionally silently desynchronises and produces nonsense such as
`siid 4 piid -4003`. Parse **guided by the pairs that were requested**, backtracking
when a reading fails to consume the line exactly. Any implementation — including the
OpenBeken driver — has to handle this.

## Services

| siid | Role |
|---|---|
| 2 | Device status and faults |
| 3 | Feeding — carries the dispense action (aiid 1) and at least piid 1–6 |
| 4 | Weighing — bowl weight |
| 5 | Feed records — portion count and the feed-completed event |
| 8 | Seen once at boot as `down action 8 2`; purpose unknown |

Note the dispense action lives on **siid 3**, not on siid 2 where the standard
`pet-feeder` service would put it. Dreame did not follow the canonical layout, which
is why the reference specs from other vendors only got us partway.

## What the cloud polls

Three distinct property groups, seen while the app was open:

```
down get_properties 2 1  2 2  2 4  3 1  4 1  3 5  3 7
down get_properties 2 1  2 2  3 5  3 6  4 1
down get_properties 3 2  3 3  3 4  3 5
```

The union — 2/1, 2/2, 3/1–3/6, 4/1 — is a good first cut at what an integration
should poll.

## Negative results

Worth recording so they are not re-investigated:

- **Removing the bowl raises no fault.** `4/1` simply drops to `0`. Weight is the
  only signal; there is no bowl-present state.
- **Stalling the motor by hand did not register an error.** The feed reported normal
  completion. Either the stall was not forceful enough or detection is more
  sensitive than a hand can trigger.
- **Desiccant reset produces no traffic at all** — 95 frames, every one an idle poll.
  That counter lives in the app or cloud, not the device, so an integration cannot
  expose it.
- **Daily totals are not pushed by the device.** A controlled 2-portion feed moved
  the app's counters exactly as expected (+2 portions, +10 g at 5 g/portion, +1
  session) yet produced no `4/2`/`4/3`/`4/4` traffic whatsoever. Those totals are
  most likely computed cloud-side from the feed event log, which an integration can
  reconstruct the same way from `event_occured 5 1`.

## Still to map

Everything an integration needs is confirmed. These are the remainder, none blocking:

- **`2/3`, `3/3`, `4/4`** — exist and return code 0, but always empty. Purpose unknown.
- **`4/2`** — the one property that contradicts every reading tried. Read 2 after two
  feeds, then 40 after a third, matching neither portions nor grams; 66 before a
  power cycle. Resets at boot.
- **`2/2` bit meanings** beyond `4` (low food) and `8` (seen after a stalled feed).
  It holds transient state and clears on reboot.
- **Whether a per-day schedule mask is honoured when it fires**, not merely stored.
  Needs a scheduled feed to come around with a restrictive mask set.
- **Child lock**, if this model exposes it at all — declared in the stub spec, never
  seen on the wire.

Resolved since this list was first written: the day bitmask (accepted by firmware),
`3/1` (battery percent), `4/3` (feed counter — but see the caveat above: it did
not move for a dispense into an empty hopper).
