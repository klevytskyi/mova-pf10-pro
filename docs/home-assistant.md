# Home Assistant integration

Everything arrives over **MQTT autodiscovery** from OpenBeken. There is no custom
component and there probably never needs to be — `custom_components/` stays empty.

## Entities

| Entity | Source | Notes |
|---|---|---|
| `sensor.…_status` | `2/1` | Words, not codes: Normal / Feeding / Hopper empty |
| `sensor.…_battery` | `3/1` | 4S1P pack; 0% at 3.0 V, 56% at 4.0 V, 100% from 4.5 V |
| `sensor.…_portion_size` | `3/5` | grams |
| `sensor.…_bowl_weight` | `4/1` | grams, from the load cell |
| `sensor.…_feed_count` | `4/3` | **counts food actually delivered**, not dispense commands — it does not move for a dispense into an empty hopper |
| `sensor.…_last_portions` | `5/2` | see the caveat below |
| `switch.…_indicator_light` | `3/2` | writable |
| `select.…_dispense` | action `3/1/1` | Idle / 1…6 portions; returns to Idle after firing |
| `switch.…_tare_scale` | action `6/1/1` | sends the fixed `0` argument the MCU expects |
| `text.…_schedule` | `3/6` | **UTC**; see below. Marked `config` — it is transport, not a control surface |
| `event.…_feed` | `event_occured 5 1` | **the one to automate on** |

### Automate on the event, not on `last_portions`

`CHANNEL_Set` suppresses an unchanged value, so two consecutive 1-portion feeds
never move `last_portions` and never publish — an automation watching it misses
every repeat feed. `event.…_feed` fires once per feed regardless and carries the
trigger source:

| `trigger` | meaning |
|---|---|
| `app` | commanded remotely (HA, or the vendor app on stock) |
| `schedule` | the device's own schedule fired |
| `button` | someone pressed the physical button |

That distinction is the useful part: "the cat was fed, and it wasn't me."

## Schedules

The feeder stores and fires its schedules **itself**. Once written they run even
with HA down, the broker down, or the network out — which is the whole point for a
pet feeder. HA is the editor, not the runtime.

### Two things that will catch you out

**Times are UTC.** The device fires on UTC whatever timezone the module is set to.
Confirmed: a schedule written as `20:12` fired at 20:12 real UTC with the module on
UTC+3. The entity is named "Schedule (UTC)" for this reason.

**One string replaces the entire list.** A stray keystroke wipes every feeding.
Prefer the calendar flow below over hand-editing.

Wire format, as exchanged with the entity:

```
HH:MM,portions,days,enabled;HH:MM,portions,days,enabled;...
05:00,1,31,1;07:30,2,96,1
```

`days` is a decimal bitmask, `255` = every day:

| bit | 0 | 1 | 2 | **3** | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| value | 1 | 2 | 4 | **8** | 16 | 32 | 64 |
| day | Mon | Tue | Wed | **Thu** | Fri | Sat | Sun |

Only **bit 3 = Thursday is measured** (eight single-bit schedules written a minute
apart on a Thursday; exactly the `0x08` one fired). Monday-first ordering for the
rest is inference — it is the only common convention placing Thursday at bit 3.
`255` is unaffected either way.

## The calendar editor

`calendar.pet_feeding` (a Local Calendar) is the editing surface. Add events with
the portion count in the title — `1 portion`, `2 portions` — and recur them however
you like.

- **`script.pet_feeder_sync_schedule`** reads the next 7 days, converts each
  occurrence to UTC, groups by (time, portions), builds the weekday mask from which
  days each combination actually occurs on, and writes the result to the device.
- **`automation.pet_feeder_push_calendar_schedule_to_device`** runs it every 30
  minutes, at HA start, and 30 s after the feeder returns from `unavailable`.

Scanning a whole week and observing the occurrences means **any** recurrence rule HA
supports collapses correctly into a mask — no RRULE parsing, no guessing.

Worked example:

| Calendar event | Becomes |
|---|---|
| `1 portion`, 08:00 local, `FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR` | `05:00,1,31,1` |
| `2 portions`, 10:30 local, `FREQ=WEEKLY;BYDAY=SA,SU` | `07:30,2,96,1` |

### What the calendar cannot express

The device format holds only time + portions + weekday mask + enabled. **A one-off
event on a specific date cannot be represented on the device.** Those have to fire
from an HA automation calling `select.…_dispense` directly — which means they only
happen if HA is up at that moment. Recurring meals belong on the device; one-offs
are the thing you accept a dependency for.

Deleting all events yields an empty string, which clears every schedule on the
device.

## Unwanted feeding after an HA restart or network outage — fixed

**Symptom:** food dropped into the bowl whenever HA rebooted or the network went
down for maintenance.

**Cause:** OpenBeken discovers `TextField` channels with `"ret": true`, so HA
publishes their commands **retained**. Channel 8 was a TextField before it became
the dispense select, and a dispense sent through it left `mova_pf10_pro/8/set`
retained on the broker. The broker redelivers retained messages on every
resubscribe — after a boot, a broker restart (which an HA restart causes, the
broker being an HA app), or an outage — so each of those dispensed again.

**Fix, two layers:**

1. The retained message was deleted from the broker (empty retained publish to
   `mova_pf10_pro/8/set`, and `/9/set` for tare).
2. Firmware `dev_hold_*` refuses action channels for 20 s after boot and after
   every MQTT reconnect, and logs the refusal. OpenBeken does not expose the retain
   flag to subscribers, so the window is the only reliable defence against a
   retained command from any source. A dispense pressed in those 20 s is refused
   too — deliberately.

**Rule for the future:** never map an *action* (dispense, tare) to a channel type
whose discovery sets `ret: true`. Actions must not be retained.
