# Device map — `mova.feeder.q2401`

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
| 0 | Day bitmask | Always `FF` so far — bit order **not yet determined** |
| 1 | Hour | Plain binary, not BCD: `0x12` = 18 |
| 2 | Minute | `0x2D` = 45 |
| 3 | Portions | |
| 4 | Enabled flag | Always `01` so far |

Verified by adding three schedules one at a time and watching the string grow:

| Entered in app | Record |
|---|---|
| 07:00, 1 portion | `FF 07 00 01 01` |
| 12:15, 2 portions | `FF 0C 0F 02 01` |
| 18:45, 3 portions | `FF 12 2D 03 01` |

Deleting all schedules writes `""`.

## Properties

| siid/piid | Meaning | Values seen | Confidence |
|---|---|---|---|
| **2/1** | **Device status / fault** | `1` normal · `2` feeding in progress · `4` hopper empty | **confirmed** — read 4 during a low-food fault, 1 after refilling, and observed stepping 2→1 across a dispense |
| 2/2 | Fault code, distinct from status | `4` during low-food fault, `0` after refill | hypothesis — tracked 2/1 across the refill but not during feeding |
| **4/1** | **Bowl weight, grams** | 6 → 11 → 15 → 30 → 46 | **strong** — rises monotonically, and jumps at the moment food lands. 2×1 portion added ~4 g, 2×3 portions added ~16 g |
| **5/2** | **Portions in the last dispense** | `1` after a 1-portion feed, `3` after a 3-portion feed | **confirmed** — tracks the requested count exactly |
| **3/2** | **Indicator light**, writable | `0` off · `1` on | **confirmed** — `down set_properties 3 2 0` / `3 2 1` toggled it from the app |
| **3/5** | **Portion size, grams** | `5` default, set to `6` and `9` | **confirmed** — app's portion-weight setting writes it |
| **3/4** | Portion size in 0.1 g | `50`, `60`, `90` — always 10× `3/5` | **confirmed** — written together with 3/5 |
| **3/6** | **Schedule list** | see above | **confirmed** |
| 3/1 | unknown | `0` | — |
| 3/3 | unknown | `1` | — |
| 4/2 | Total grams dispensed today? | `66`, against an app reading of ~65 g | hypothesis — needs the delta test |
| 4/3 | Feeding sessions today? | `3` | hypothesis |
| 4/4 | Total portions today? | `10` | hypothesis |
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
| `4` | Manual `S1` button press |

Portion count confirmed across dispense captures: requesting 1 and 3 produced 1 and 3.

**Open question:** the event timestamps (1785834220, 1785834286) are ~2.7 hours
*behind* the `time posix` value the module reported at boot (1785843874), which does
not fit a simple UTC-vs-local offset of 10800 s. Either the MCU keeps its own clock
independently, or these events carry a recorded rather than live time. Worth
resolving before an integration trusts them.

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

## Still to map

- **Day bitmask** in schedule byte 0 — every capture so far shows `FF`
- The schedule record's trailing flag byte — always `01` so far
- `3/1` and `3/3`
- `4/2`, `4/3`, `4/4` — the statistics hypothesis needs a controlled delta test
- Child lock, if this model exposes it at all
