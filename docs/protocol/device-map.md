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

**Updated 2026-12-18 from the MCU firmware itself** — see
[`mcu-firmware-analysis.md`](mcu-firmware-analysis.md) for addresses and evidence.
That analysis corrected the weekday bit order, the `enabled` flag, `3/4` and siid 4.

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
| 0 | Day bitmask | `FF` = every day. The app only ever writes `FF`, but the field **is** honoured — **bit 6 = Monday, bit 0 = Sunday**, see below |
| 1 | Hour | Plain binary, not BCD: `0x12` = 18 |
| 2 | Minute | `0x2D` = 45 |
| 3 | Portions | |
| 4 | **Enabled flag** | `01` active, `00` skipped **until the date changes**, when the MCU sets it back to `01` |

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

**`00` is a one-day skip, not an off switch.** On every date change, and on the first
time sync after an MCU reset, the firmware re-enables all disabled records, saves them
and pushes `3/6`. To keep a schedule off, leave it out of the list.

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
| **2/1** | **Device status / fault** | `1` normal · `2` feeding · `4` **any of motor jam, hopper empty, scale fault** | **confirmed** — wire for the empty hopper, firmware for the others |
| **2/2** | **Fault bitmask** | `1` motor jam · `4` hopper empty · `8` low battery · `16` scale fault · `64` bowl full | firmware; `4` and `8` also seen on the wire |
| 2/3 | Bit of the fault just raised, push only | — | firmware |
| **4/1** | **Bowl weight, grams** | 6, 11, 12, 15, 46 … | **confirmed** — a capture ending `4 1 12` coincided with the app reporting "12 g left in bowl" |
| **5/2** | **Portions in the last dispense** | `1` after a 1-portion feed, `3` after a 3-portion feed | **confirmed** — tracks the requested count exactly |
| **3/2** | **Indicator light**, writable | `0` off · `1` on | **confirmed** — `down set_properties 3 2 0` / `3 2 1` toggled it from the app |
| **3/5** | **Portion size, grams** | `5` default, set to `6` and `9` | **confirmed** — app's portion-weight setting writes it. The MCU only stores and reports it; it does not change how much is dispensed |
| **3/4** | **Bowl-full threshold, grams** | `50`, `60`, `90` — the app writes 10× `3/5` | firmware: compared with bowl weight, raises fault bit 64. Earlier read as portion size in 0.1 g |
| **3/6** | **Schedule list** | see above | **confirmed** |
| **3/1** | **Battery charge, percent** | `0`, `56`, `100` | **confirmed** — see below |
| 3/3 | Enables the bowl-full check, writable | `1` | firmware |
| **4/2** | **Grams eaten today** | `66` | firmware, and consistent with capture `015-1` |
| **4/3** | **Eating sessions today** — not feeds | `3` | firmware, and consistent with capture `015-1` |
| 4/4 | Grams eaten in the last session, push only | `10` | firmware, and consistent with capture `015-1` |
| 2/4, 3/7 | **do not exist** | `-4003` | confirmed |

## Actions

| Call | Meaning | Confidence |
|---|---|---|
| `down action 3 1 1 <portions>` | **Dispense** N portions | **confirmed** |
| `down action 3 2 2 <portions>` | Also dispenses, reported with trigger 1 | firmware only |
| **`down action 6 2 2 0`** | **Resets settings and ERASES all schedules. Do not send** | firmware only |
| `down action 6 1 1 0` | **Zero / tare the scale** | **confirmed** — `4/1` went to 0 immediately after |
| `down action 8 2` | **Time sync trigger** — MCU responds by issuing `time posix` | **confirmed**; also fires at boot |

The MCU puts **no upper limit on portions**: `255` queues 255 and `-1` queues 227.
The cap must be in the caller. A `set_properties` result of `0` likewise only means the
property exists, not that the value was used.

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
| `1` | Action `3/2` — firmware only, never captured |
| `2` | App / cloud dispense |
| **`3`** | **Device's own schedule firing** — confirmed by writing a schedule and watching it fire |
| `4` | Manual `S1` button press |

Portion count confirmed across dispense captures: requesting 1 and 3 produced 1 and 3.

The count is what was **requested**: a jammed feed still reports a normal event. There
is no jam or low-food event; those appear only as `2/1`, `2/2` and `2/3` pushes.

**Resolved:** the event timestamp is the MCU's clock *minus* the offset we hand it. See
"Event timestamps" below.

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
were suppressed.

The firmware settles the rest. Its test is `mask & (0x80 >> weekday)` with Monday = 1,
checked by running the scheduler for every weekday and bit:

| bit | value | day |
|---|---|---|
| 6 | 64 | Monday |
| 5 | 32 | Tuesday |
| 4 | 16 | Wednesday |
| **3** | **8** | **Thursday — also measured on hardware** |
| 2 | 4 | Friday |
| 1 | 2 | Saturday |
| 0 | 1 | Sunday |
| 7 | 128 | ignored |

Mon–Fri is `124`, Sat–Sun is `3`, and `0xFF` is still every day.

> **Correction.** This table used to run the other way, with bit 0 = Monday. Thursday
> is the middle bit and matches both orders, so the hardware test could not tell them
> apart. Masks built from the old table are wrong: `31` fires Wed–Sun, `96` Mon–Tue.

### Schedules fire on the clock we send

A schedule written as `20:12` fired at 20:12 real UTC with the module on UTC+3. That is
a property of **our driver**, not the feeder: the MCU uses the epoch from the
`time posix` reply as its wall clock and applies no offset to it. Stock sends a *local*
epoch, so on stock firmware schedules are local.

While `drv_miotMCU` sends a UTC epoch, anything writing schedules must convert to UTC.

After an MCU reset no schedule runs until a valid time reply arrives.

### Event timestamps

The stamp is the MCU clock minus the offset. With stock's local epoch that gives
correct UTC. With our UTC epoch it runs behind by the offset: the feed above was
stamped `1785949920` = 17:12 UTC instead of 20:12.

Until the driver sends a local epoch, use the moment the event arrived.

### 30 schedule slots

Ten records were written and read back on hardware, against the three the app allows.
In the firmware the limit is **30**. It is not checked: a 31st record makes the MCU
overwrite its own schedule count. Malformed and lowercase input is also answered with
`0`, so read `3/6` back after writing.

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
| **2/1** | `1` | **Status**: 1 normal, 2 feeding, 4 fault (jam, hopper empty or scale) |
| 2/2 | `0` | **Fault bitmask**, see above. The `8` once read after a stalled feed is the low-battery bit |
| 2/3 | *(empty)* | Bit of the fault just raised, push only |
| **3/1** | `0` | **Battery charge, percent** — confirmed against the app at two points |
| **3/2** | `1` | **Indicator light**, writable |
| 3/3 | `1` | Bowl-full check enabled |
| **3/4** | `50` | **Bowl-full threshold in grams** |
| **3/5** | `5` | **Portion size in grams** |
| **3/6** | `""` | **Schedule list** |
| **4/1** | `0` | **Bowl weight, grams** |
| **4/2** | `0` | **Grams eaten today.** Measures food leaving the bowl, which is why it matched neither portions nor grams dispensed |
| **4/3** | `0` | **Eating sessions today**, not a feed counter |
| 4/4 | *(empty)* | Grams eaten in the last session, push only |
| 5/1, **5/2**, 5/3 | *(empty)* | Feed records; **5/2 = portions in last dispense** |
| 6/1 | *(empty)* | Weighing service |

Two notes from the sweep:

- **`4/2` and `4/3` reset to 0 when the MCU's date changes**, and on a power cycle. They
  count eating, so the app's *feeding* totals must still come from the feed event log.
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
| 8 | Time sync, action 2 only |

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
  completion. The firmware needs about a second of overcurrent and declares a jam only
  on the fourth attempt, and it sends a normal feed event even then.
- **Desiccant reset produces no traffic at all** — 95 frames, every one an idle poll.
  That counter lives in the app or cloud, not the device, so an integration cannot
  expose it.
- **Daily totals are not pushed by the device.** A controlled 2-portion feed moved
  the app's counters exactly as expected (+2 portions, +10 g at 5 g/portion, +1
  session) yet produced no `4/2`/`4/3`/`4/4` traffic whatsoever. Those totals are
  most likely computed cloud-side from the feed event log, which an integration can
  reconstruct the same way from `event_occured 5 1`.

## Still to map

None of these block an integration:

- **Automatic feed after a refill.** The firmware dispenses 1 or 2 portions, with no
  event, when the hopper goes from empty to not empty. Seen in the code, not yet on
  hardware.
- **Child lock**, if this model exposes it at all — declared in the stub spec, never
  seen on the wire, and absent from the firmware's property table.

Resolved by the firmware analysis: `2/2` bits, `2/3`, `3/3`, `3/4`, `4/2`–`4/4`, the
weekday order, and the schedule limit.
