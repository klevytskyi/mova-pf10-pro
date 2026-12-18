# Home Assistant integration

Everything arrives over **MQTT autodiscovery** from OpenBeken. There is no custom
component and there probably never needs to be — `custom_components/` stays empty.

## Entities

| Entity | Source | Notes |
|---|---|---|
| `sensor.…_status` | `2/1` | Normal / Feeding / Fault. A fault is a motor jam, empty hopper or scale fault; which one is in `2/2`, not exposed yet |
| `sensor.…_battery` | `3/1` | 4S1P pack; 0% at 3.0 V, 56% at 4.0 V, 100% from 4.5 V |
| `sensor.…_portion_size` | `3/5` | grams |
| `sensor.…_bowl_weight` | `4/1` | grams, from the load cell |
| `sensor.…_eating_sessions` | `4/3` | eating sessions today, counted as the bowl gets lighter. **Not a feed count** |
| `sensor.…_last_portions` | `5/2` | portions **requested**; see the caveat below |
| `switch.…_indicator_light` | `3/2` | writable |
| `select.…_dispense` | action `3/1/1` | Idle / 1…6 portions; returns to Idle after firing |
| `switch.…_tare_scale` | action `6/1/1` | sends the fixed `0` argument the MCU expects |
| `text.…_schedule` | `3/6` | **UTC**; see below. Marked `config` — it is transport, not a control surface |
| `event.…_feed` | `event_occured 5 1` | **the one to automate on** |

### Automate on the event, not on `last_portions`

`CHANNEL_Set` suppresses an unchanged value, so two consecutive 1-portion feeds
never move `last_portions` and never publish — an automation watching it misses
every repeat feed. `event.…_feed` reports repeats too and carries the trigger
source:

| `trigger` | meaning |
|---|---|
| `app` | commanded remotely (HA, or the vendor app on stock) |
| `schedule` | the device's own schedule fired |
| `button` | someone pressed the physical button |

**An event means a feed was attempted, not that food landed.** A jam can still send a
normal one, feeds before the clock is set send none, and a slow reply can repeat one.
The feeder can also drop 1-2 portions by itself after a refill, with no event. For
anything that matters, check the status and bowl weight too.

## Schedules

The feeder stores and fires its schedules **itself**. Once written they run even
with HA down, the broker down, or the network out — which is the whole point for a
pet feeder. HA is the editor, not the runtime.

**Two exceptions:**

- **After a power loss** the feeder has no clock. Schedules stay off until the module is
  online and has the time.
- **On batteries at or below 30 %** it skips feeds and reports nothing.

Both come from the firmware analysis. Test an outage with your own feeder before you
rely on it.

### Coming from stock firmware

Stock schedules are in **local** time and stay in the feeder after flashing. With this
driver they run as UTC, so every feed moves. Rewrite them in UTC before relying on the
feeder, and shift the weekday if the time crosses midnight.

### Two things that will catch you out

**Times are UTC.** The device fires on UTC whatever timezone the module is set to.
Confirmed: a schedule written as `20:12` fired at 20:12 real UTC with the module on
UTC+3. The entity is named "Schedule (UTC)" for this reason.

**One string replaces the entire list.** A stray keystroke wipes every feeding.
Prefer the calendar flow below over hand-editing.

Wire format, as exchanged with the entity:

```
HH:MM,portions,days,enabled;HH:MM,portions,days,enabled;...
05:00,1,124,1;07:30,2,3,1
```

`days` is a decimal bitmask, `255` = every day:

| day | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| bit | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
| value | 64 | 32 | 16 | 8 | 4 | 2 | 1 |

Monday to Friday is `124`; the weekend is `3`. Earlier notes had this **reversed**.
Thursday is the middle day, so the original single-bit test (bit 3 = Thursday) fitted
both orders. The direction comes from unit A's MCU firmware, not from a feeding seen
on another day.

**`enabled = 0` means "skip today", not "off".** The MCU turns such records back on
when its date changes, at UTC midnight with our clock. Leave a record out instead.

### Length limits

The entity announces `max: 180`, about 12 records. Two ceilings sit above that:

- Home Assistant **rejects the whole entity** if `max` exceeds 255. The driver used
  to announce 767, so the schedule entity silently stopped existing on 9 August
  2026 and calendar sync was dead until December. The only trace was one log line.
- lwIP's MQTT receive buffer is 256 bytes including the topic. A longer command
  arrives in pieces and OpenBeken runs each piece as its own command.

## The calendar editor

> This describes the author's own setup. The script and automations are not in this
> repository yet. Without them, write the schedule text entity directly.

Each feeder has its own calendar, skip switch and automation. They share one script.

| | Feeder 1 (MOVA PF10 Pro) | Feeder 2 (MOVA PF10 Pro 2) |
|---|---|---|
| Calendar | `calendar.pet_feeding` | `calendar.pet_feeding_2` |
| Skip next feeding | `input_boolean.pet_feeder_skip_next_feeding` | `input_boolean.pet_feeder_2_skip_next_feeding` |
| Which feeding is skipped | `input_datetime.pet_feeder_skipped_feeding` | `input_datetime.pet_feeder_2_skipped_feeding` |
| Automation | `automation.pet_feeder_push_calendar_schedule_to_device` | `automation.pet_feeder_2_push_calendar_schedule_to_device` |

Event titles must be exactly `N portions`, N from 1 to 10. Put notes in the
description. `20 g = 4 portions` is refused; an earlier version read it as 20.

`script.pet_feeder_sync_schedule` runs twice an hour, when the skip switch changes,
and 30 s after the feeder comes back. It reads **7 whole UTC days from today's UTC
midnight**, converts each occurrence to UTC, builds the weekday mask and writes only
if the result differs from what the device reports. Starting the window at "now"
would arm today's finished meal a second time in a clock-change week.

**It fails closed.** An empty calendar, an all-day event, an unreadable title or two
different portion counts at the same time write nothing, leave the last good schedule
running and raise a notification. The same happens when the feeder is unreachable or
does not confirm a write. The automation has no availability condition on purpose:
that condition is what hid the dead entity for four months.

**Skip** records the next feeding's exact time and removes only that occurrence;
everything else stays armed. It expires five minutes after the skipped time. If Home
Assistant is down when it should expire, that weekday's feeding stays off until HA
returns.

Scanning a whole week and observing the occurrences means **any** recurrence rule HA
supports collapses correctly into a mask — no RRULE parsing, no guessing.

Worked example:

| Calendar event | Becomes |
|---|---|
| `1 portion`, 08:00 local, `FREQ=WEEKLY;BYDAY=MO,TU,WE,TH,FR` | `05:00,1,124,1` |
| `2 portions`, 10:30 local, `FREQ=WEEKLY;BYDAY=SA,SU` | `07:30,2,3,1` |

### What the calendar cannot express

The device format holds only time + portions + weekday mask + enabled. **A one-off
event on a specific date cannot be represented on the device.** Those have to fire
from an HA automation calling `select.…_dispense` directly — which means they only
happen if HA is up at that moment. Recurring meals belong on the device; one-offs
are the thing you accept a dependency for.

Deleting all events does **not** clear the device: an empty list is refused by both
the script and the firmware. To really clear it, run `miot_scheduleSet clear` on the
device console.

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
