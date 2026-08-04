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

## Properties

| siid/piid | Meaning | Values seen | Confidence |
|---|---|---|---|
| **2/1** | **Device status / fault** | `1` normal · `2` feeding in progress · `4` hopper empty | **confirmed** — read 4 during a low-food fault, 1 after refilling, and observed stepping 2→1 across a dispense |
| 2/2 | Fault code, distinct from status | `4` during low-food fault, `0` after refill | hypothesis — tracked 2/1 across the refill but not during feeding |
| **4/1** | **Bowl weight, grams** | 6 → 11 → 15 → 30 → 46 | **strong** — rises monotonically, and jumps at the moment food lands. 2×1 portion added ~4 g, 2×3 portions added ~16 g |
| **5/2** | **Portions in the last dispense** | `1` after a 1-portion feed, `3` after a 3-portion feed | **confirmed** — tracks the requested count exactly |
| 3/1 | unknown | `0` | — |
| 3/5 | unknown | `5` | — |
| 3/2, 3/3, 3/4, 3/6 | unknown | queried by the cloud, values not yet captured | — |
| 2/4, 3/7 | **do not exist** | `-4003` | confirmed |

## Events

```
event_occured 5 1 1 2 2 <portions> 3 <timestamp>
```

siid 5, eiid 1 — a feed-completed event. Arguments decode as
`piid 1 = 2` (constant, plausibly the trigger source: app vs schedule vs button),
`piid 2 = portion count`, `piid 3 = Unix timestamp`.

Confirmed across both dispense captures: the portion argument was 1 and 3
respectively, matching the request.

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

## Still to map

- 3/2, 3/3, 3/4, 3/6 — capture the `result` for the third poll group
- Schedules: add, edit and delete a feeding schedule in the app
- The manual `S1` button: does it emit the same event with a different piid 1?
- Indicator light and child lock, both declared in the stub spec
- `siid 8` and its action 2
- Error states beyond low food: jam the auger, remove the bowl
