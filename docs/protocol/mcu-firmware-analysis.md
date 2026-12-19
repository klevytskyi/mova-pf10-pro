# MCU firmware analysis — Nations N32G435, unit A

Static analysis and partial emulation of the stock feeder firmware, done to answer
specific questions for `drv_miotMCU`. No device was touched.

**Source.** A 128 KB SWD read of **unit A**, taken 2026-12-18 and kept outside this
repository. It is vendor code and must not be committed. Unit B's MCU has not been
read, so applying these results to unit B assumes it runs the same firmware. Both
report `0.0.1031` over `1/4`.

**Evidence labels**

| Label | Meaning |
|---|---|
| **[code]** | Read in the disassembly at the address given |
| **[emu]** | The original machine code was run in Ghidra's emulator with crafted RAM and input, and produced this result |
| **[wire]** | Matches a capture in [`captures/`](captures/) |
| **[inferred]** | A conclusion, not an observation |

`G` is the main state struct at `0x200019C0`. Schedules live at `0x20001B08`.

## Summary

1. **The weekday mask in our docs is reversed.** Bit 6 is Monday and bit 0 is Sunday.
   `31` means Wednesday–Sunday, not Monday–Friday.
2. **Schedules run on whatever clock we send.** The firmware has no timezone or DST
   logic. Stock sends a *local* epoch; we send UTC, which is why ours fire on UTC.
3. **`enabled = 0` lasts only until the date changes**, then the MCU turns the record
   back on by itself.
4. **No schedule runs after an MCU reset until a valid `time` reply arrives**, and the
   MCU asks for time only while `net` is `cloud`.
5. **`2/1 = 4` means any fault**, not only an empty hopper. `2/2` says which one.
6. **At most 30 schedules.** A 31st corrupts the count.
7. **`down action 6 2 2 0` erases the schedules, and `down update_fw` enters the
   bootloader.** Neither should be reachable from Home Assistant.

## Flash layout

| Range | Content |
|---|---|
| `0x08000000`–`0x08001C00` | Bootloader, reset vector `0x08000209` |
| `0x08002000`–`0x0800C800` | **Region A**, the running app, reset vector `0x0800215D` |
| `0x0800C800`–`0x08017000` | Erased; the bootloader backs region A up here during an update |
| `0x08017000`–~`0x0801E400` | **Region B**, reset vector `0x0801715D` |
| `0x0801F000` | Boot and calibration page: update flag, image-valid marks, load-cell calibration |
| `0x0801F800` | Config page: light, tare, `3/3`, `3/4`, portion size, schedule count and records |

### Main functions (region A)

| Address | Role |
|---|---|
| `0x0800708C` | Protocol dispatcher: replies, `down` commands, outgoing messages |
| `0x08006E34` / `0x08006EF8` | Line assembler / sender |
| `0x080066B4` | Change detector behind `properties_changed` |
| `0x08006DB8` | Marks everything for reporting on entering `cloud` |
| `0x0800B048` | Schedules, feed events, eating statistics |
| `0x08004690`, `0x08004A94` | Motor control |
| `0x08003D3C`, `0x08003DE4` | Hopper sensor |
| `0x08002B10`, `0x08002C7C` | Battery measurement |
| `0x0800C3F0`, `0x0800BD90`, `0x0800BC40` | Epoch to date, date to epoch, weekday |
| `0x0800A990`, `0x0800AB7C` | Config load, config defaults |
| `0x0800AFA8`, `0x0800AE48`, `0x0800AEA8` | Power states and sleep |

## Q1. Time, timezone and DST

**The epoch sent in reply to `time posix` becomes the feeder's wall clock unchanged.
Schedules can be local: send a local epoch.**

### Observed

- The parser at `0x080071C6`–`0x0800728C` reads digits up to a space, and accepts them
  only if the value is at least `0x65920080` (2024-01-01). It then reads an optional
  `-` (`G+0x13C`) and the offset in seconds (`G+0x138`). **[code]**
- The epoch is converted straight to calendar fields and written to the external RTC.
  The offset is not applied. **[code]**

  | Reply | Resulting clock |
  |---|---|
  | `1785843874 10800` | 2026-08-04 11:44:34 **[emu]** |
  | `1785843874 -18000` | 2026-08-04 11:44:34, offset stored as negative **[emu]** |
  | `0 0` | Rejected, clock untouched **[emu]** |

- The offset is used in one place only, event timestamps: `stamp = clock − offset`
  (`0x0800B746`, `0x0800B76A`). **[code]** With the clock at 12:03:40 and offset
  10800, the code produced `1785834220`, the same stamp recorded in the dispense
  capture. **[emu] [wire]**
- No DST logic was found.
- **Stock sends local time.** `002-boot.log` starts at 11:44:57 local (UTC+3), and the
  module's `1785843874 10800` reads as 11:44:34, so the epoch is local, not UTC.
  **[wire]**

So the stock contract is `time posix` → `<LOCAL epoch> <offset>`. `drv_miotMCU` sends
`<UTC epoch> <offset>`. That one difference explains both known oddities: schedules
firing on UTC, and event stamps running behind by exactly the offset.

### When the MCU asks

- Only while net state is `cloud`. It retries after roughly 5 s plus 3 s until it gets
  a valid reply, then re-syncs about hourly (`0x36EE80` ticks of ~1 ms). **[code]**
- `down action 8 2` forces a request. **[code] [wire]**
- The "clock valid" flag `G+0x13F` is set only by this reply and is not stored in
  flash. **After every MCU reset, schedules do nothing until the first valid reply.**
  **[code]**

### A malformed reply can hang the MCU

The digit loop stops only on a space, and its index wraps at 256. If no space is in
the first 256 bytes of the line buffer, the loop never ends. The buffer is not
cleared between lines, so an old `down none` can supply a space by accident.

| Reply | Earlier buffer content | Result |
|---|---|---|
| `1785843874` (no offset) | empty, or `down none` | **Never returned [emu]** |
| `ok` | empty | **Never returned [emu]** |
| `ok` | `down none`, then `cloud` | **Never returned [emu]** |
| `ok` | `down none` | Ignored safely **[emu]** |

The dispatcher runs inside the TIM3 interrupt (`0x080061C0` → `0x080060B0`), and the
window watchdog is refreshed after it, so a hang most likely ends in a watchdog reset.
**[inferred]** A reset clears the clock and stops schedules.

Our driver answers `ok` to `time` before NTP has synced. In normal traffic a
`down none` nearly always precedes it, so this is an unlikely failure, but `0 0`
avoids it entirely.

## Q2. Schedules (`3/6`)

Five bytes per record, hex in quotes: `days hh mm portions enabled`. The layout in
[`device-map.md`](device-map.md) is correct; the mask order was not.

### Weekday mask

The test at `0x0800B962` is `mask & (0x80 >> weekday)`, with Monday = 1 and
Sunday = 7. **[code]** Each of the 56 combinations of weekday and bit 0–7 was run
through the scheduler, and exactly one bit matched each day. **[emu]**

| Day | Mon | Tue | Wed | Thu | Fri | Sat | Sun |
|---|---|---|---|---|---|---|---|
| Bit | 6 | 5 | 4 | 3 | 2 | 1 | 0 |
| Value | 64 | 32 | 16 | 8 | 4 | 2 | 1 |

| Set | Correct value | Old documented value, and what it really does |
|---|---|---|
| Every day | `127` or `255` | `255`, correct |
| Mon–Fri | **`124`** (`0x7C`) | `31` fires **Wed–Sun** |
| Sat–Sun | **`3`** | `96` fires **Mon–Tue** |

Bit 7 is ignored. Thursday is the middle bit, so it is the one day that looks the same
in either order. That is why the earlier hardware test (bit 3 = Thursday) could not
reveal the direction.

### `enabled`

- `enabled = 0` is skipped when the next feed is chosen. **[emu]**
- **On a date change, every disabled record is set back to 1**, saved to flash and
  pushed as `3/6` (`0x0800B1F6`–`0x0800B28C`). **[code]** The flag was seen to flip
  in emulation. **[emu]**
- The first time sync after an MCU reset also counts as a date change, because the
  remembered date starts at zero. **[code]**

This fits the app's "disable next scheduled feeding" toggle. **`0` means "skip
today", not "off".** The date is the MCU's own clock, so with a UTC clock it changes
at UTC midnight.

### Choosing the next feed

- The scheduler picks the nearest matching minute within the week. **[code]**
- If two records share a minute, **only the first in the list fires**. **[emu]**
- A record matching the current minute is not picked when the schedule is
  recalculated. **[emu]**
- The firmware adds its own record after the last one, `7F 00 00 00 01`, as a midnight
  wake-up with no food. It never appears in `3/6`. **[code]**
- A re-sync that moves the clock across a scheduled minute could skip or repeat that
  feed. **[inferred]**

### Limits and bad input

| Input | Result |
|---|---|
| 30 records | Stored, scheduled and read back intact **[emu]** |
| **31 records** | **The wake-up record overwrites the schedule count, which became 127 [emu]** |
| 33 records | Count became 255 **[emu]** |
| Length not a multiple of 10 digits | Ignored, **but answered `result 3 6 0` [emu]** |
| Lowercase hex | Answered `0`, **stored wrong**: `ff0c0f02ab` became `1f2c2f0201` **[emu]** |

The array holds 30 records plus the wake-up record and sits directly before the count
byte (`G+0x1E3`). Flash also restores 30. Nothing checks the bound, and a success code
does not prove the write worked, so **read `3/6` back after writing it**.

Portions are an unclamped 8-bit value; `0` is ignored.

## Q3. Properties and actions

The property table is at `0x0800C5C0`, actions at `0x0800C5E4`.

**A `set_properties` result of `0` does not mean anything changed.** The handler
accepts every property in the table but only acts on `3/2`–`3/6`. Writing `2/1`,
`3/1`, `4/1` and `5/2` returned `0` and did nothing. None of the values are
range-checked. **[code] [emu]**

| siid/piid | Writable | Meaning |
|---|---|---|
| 1/4 | — | Firmware version, `"0.0.1031"` |
| 1/5 | — | Listed, never has a value |
| **2/1** | — | `1` normal, `2` feeding, **`4` any of: motor jam, hopper empty, scale fault** |
| **2/2** | — | Fault bitmask, see Q4 |
| 2/3 | — | Push only: the bit of the fault just raised |
| **3/1** | — | Battery percent, interpolated from a table, 3.30 V = 0 % to 4.30 V = 100 % |
| **3/2** | yes | Indicator light. Any byte is stored, only `1` lights it |
| **3/3** | yes | Enables the bowl-full check. Default `1` |
| **3/4** | yes | **Bowl-full threshold in grams.** Default `50` |
| **3/5** | yes | Portion size in grams. **Stored and reported only; motor code does not use it** |
| **3/6** | yes | Schedules |
| **4/1** | — | Bowl weight in grams, capped at 999 |
| **4/2** | — | **Grams eaten today** |
| **4/3** | — | **Number of eating sessions today**, not feeds |
| 4/4 | — | Grams eaten in the last session. Push only |
| 5/1, 5/3 | — | Event arguments, no readable value |
| 5/2 | — | Portions *requested* in the last feed. Push only |
| 6/1 | — | Push only, always `0`, sent after a tare |

siid 8 has no properties.

**`3/4` is not portion size.** The app writes `3/4 = 10 × 3/5`, which looked like the
same setting in 0.1 g. In the code it is compared with bowl weight: fault bit 64 is
set at or above the threshold and cleared at threshold − 10 g. A reasonable reading is
that the app sets "bowl full" to ten portions. **[inferred]**

**`4/2`–`4/4` are eating statistics.** `0x0800B048` watches the bowl get lighter,
adds the loss to the totals, and clears the totals when the date changes. **[code]**
In `015-1-err-motor-stuck-.log` the bowl goes from 10 g to 0 and the MCU pushes
`4/1 = 0`, `4/3 = 3`, `4/2 = 66`, `4/4 = 10`: the third session, 10 g eaten.
**[wire]** This explains why `4/2` matched neither portions nor grams dispensed.

### Actions

The argument piid must equal the action id, or the result is `-4003`. `8/2` takes no
argument.

| Call | Effect |
|---|---|
| `3 1 1 <N>` | Dispense N, reported with trigger 2 |
| `3 2 2 <N>` | Also dispenses, **reported with trigger 1**. Not seen from the app |
| `6 1 1 <x>` | Tare. The argument is ignored |
| **`6 2 2 0`** | **Resets settings and erases all schedules** (`nsched` 2 → 0 **[emu]**) |
| `6 2 2 <non-zero>` | Resets settings, keeps schedules **[code]** |
| `8 2` | Asks the MCU to request the time |

**There is no upper limit on portions.** **[emu]**

| Argument | Queued |
|---|---|
| `0` | `0`, nothing dispensed |
| `255` | **255 portions** |
| `300` | 44 |
| `-1` | **227 portions** |

Requests go into a 10-entry queue with no overflow check. **[code]**

`down update_fw` is also handled: the MCU answers `result "ready"`, sets the update
flag and jumps to the bootloader to wait for an XMODEM image. **[code]** Never send it.

## Q4. Faults, pushes and events

### Fault bits in `2/2`

| Bit | Fault | Set | Cleared |
|---|---|---|---|
| **1** | Motor jam | Overcurrent for over ~1 s, declared on the fourth attempt | — |
| **4** | Hopper empty | Sensor reading below 200 | Above 1300 |
| **8** | Low battery | Pack present and at or below 20 % | At 30 %, or pack removed |
| **16** | Scale fault | Over 300 g or under −10 g for ~10 min, or 10 portions in a row adding under 3 g each | — |
| **64** | Bowl full | Weight at or above `3/4` | At or below `3/4` − 10 g |

All **[code]**. Bits 8 and 64 do not change `2/1`. The `8` that `device-map.md`
attributed to a stalled feed is the low-battery bit.

### Pushes

`properties_changed` can carry `1/4`, `2/1`, `2/2`, `2/3`, `3/1` (about every 5 min),
`3/2`–`3/6`, `4/1`–`4/4`, `5/2` and `6/1`. Entering `cloud` queues nearly all of them.

### Events

**`event_occured 5 1` is the only event.** Jams and an empty hopper have no event;
they appear only as `2/1`, `2/2` and `2/3` pushes. **[code]**

| Trigger | Source |
|---|---|
| `1` | Action `3/2` |
| `2` | Action `3/1` |
| `3` | Schedule |
| `4` | Button |

- The portion count is what was **requested**. With the jam flag set, a normal event
  was still emitted. **[emu]** An event is not proof that food landed.
- Schedule events carry the scheduled time with zero seconds. **[emu]**
- Feeds before the clock is valid produce no event. **[code]**
- Events wait in a 20-entry ring while not `cloud`; the oldest are lost. The read
  position advances when an event is *sent*, not when it is acknowledged, so a slow
  `ok` can produce stale repeats. **[code]**

### Automatic feed after a refill

When the hopper goes from empty to not empty, the code starts a feed of **1 or 2
portions** and suppresses its event (`0x0800B048`, `G+0x38`). **[emu]** Which count is
used depends on the byte at `0x2000006D`, whose meaning was not established. It looks
like re-priming the feed mechanism. **[inferred]**

Not confirmed on hardware: `004-refill-cleared.log` contains no data either way. If it
is real, refilling drops food that Home Assistant is never told about.

## Q5. `net` status

| Reply | State `G+0x14` | Effect |
|---|---|---|
| `cloud` | 3 | Pushes, events and time requests are enabled |
| `local`, `offline` | 2 | Nothing is pushed, no time request |
| `uap` | 1 | As above |
| `unprov` | 1 | As above, **and the MCU sends `reboot` to the module until answered `ok`** |
| `updating` | unchanged | Ignored |

All **[emu]** for the state change. `down DMIO_net_change <word>` is handled the same
way. **[code]**

**A disconnected state does not stop schedules.** The scheduler checks only that the
clock is valid. **[code]** The risk is indirect: an MCU that has not seen `cloud`
since its last reset never asks for time, so it never runs a schedule.

The MCU asks for `net` only every ~60 s. **[code] [wire]** After a power cut, feeds
could be dead for over a minute. Stock avoids this by sending
`down DMIO_net_change cloud` and then `down action 8 2` as soon as it connects.
**[wire]**

### On battery

Without mains the MCU switches the Wi-Fi module off (PD14 low, `0x08007034`) and sleeps after ~5 s idle, waking
on the RTC alarm for feeds. **At or below 30 % it goes back to sleep without feeding**
(`0x0800AEA8`). **[code]** With no module powered, nothing reports this.

## Q6. Region B

**A second complete application for the Dreame-branded model, not an update slot.**

- The bootloader at `0x08001730` reads GPIOA pin 12: low starts `0x08017000`, high
  starts `0x08002000`. **[code]** This is presumably a board strap that selects the
  brand. **[inferred]**
- Region B holds `dreame.feeder.q2401` and product id `10378`; region A holds
  `mova.feeder.q2401` and `10526`.
- The property and action tables are identical, and 213 of B's 288 functions match A
  after normalisation.
- B lacks A's 2024 epoch check and hourly re-sync constant, so its time handling
  differs. Its scheduler was not analysed. Which build is older is unknown.
- Updates go elsewhere: the bootloader copies A to `0x0800C800`, writes the new image
  over A, and restores the copy if the new image is not marked valid. **[code]**

## Q7. Button LED colour

**The MCU drives the LED alone, and chooses the colour from its own state. The module
affects it only through the `net` word and the light setting `3/2`.**

### Outputs

Three GPIO lines with software PWM, written at `0x08004444`. **[code]**

| Channel | Pin | Colour |
|---|---|---|
| 0 | PB10 | Red **[inferred]**: the only channel lit for an empty hopper, which the user saw as red |
| 1 | PB11 | Green, per the [PF10A schematic and firmware](https://github.com/ArtNlk/mova_pf10a_firmware). Not checked on our board |
| 2 | PB12 | Blue, same source |

### Normal operation

Selected at `0x08003F80`. Every combination of light, mains, pairing, fault and network
state was run. **[emu]** The first matching row wins.

| Condition | ch0 | ch1 | ch2 | Expected look |
|---|---|---|---|---|
| `3/2` is not `1`, or no mains | off | off | off | Dark |
| Wi-Fi reset / pairing (`G+0x15`) | blink | blink | blink | White, blinking |
| **Hopper empty or motor jam** | **100 %** | off | off | **Red** |
| `net` is not `cloud` | 100 % | 25 % | 0 % | Amber, if ch1 is green |
| `net` is `cloud` | 100 % | 100 % | 100 % | White, or tinted by the LED and diffuser |

"Expected look" is **[inferred]** from the channel mix.

- **Red does not depend on `net`.** It appears the same in every network state. It does
  need `3/2 = 1` and mains power, and pairing hides it.
- Scale fault, bowl full and low battery do not change the LED.
- **No normal state lights green or blue alone.** Channels 1 and 2 are lit singly only
  in a factory self-test (`G+2 = 1`), started from the button.

### How `net` is matched

The words are at `0x0800C6EE`: `offline`, `local`, `cloud`, `updating`, `uap`,
`unprov`. The match is case-sensitive and on the prefix only, so `cloudy` counts as
`cloud`, while `CLOUD`, `clou` and `ok` leave the state unchanged. **[emu]**

For the LED only `cloud` matters. `local`, `offline`, `uap`, `unprov` and "never
answered" all look the same.

### The reported colour difference

The user recalls blue and red with the stock module, and "green, I guess" with ours.
The firmware has no separate blue and green states, so this is not fully explained:

- If both modules reach `cloud`, the LED must look the same.
- A steady difference therefore suggests the MCU is **not** in `cloud` with our module.
  One known way for that to happen briefly: our driver answers `offline` before Wi-Fi
  is up, and the MCU does not ask again for ~60 s.
- A missing red points at the sensor, not the network. The hopper counts as empty below
  200 and as full only above 1300, so a partly filled hopper keeps its previous state.

To settle it, compare the LED colour with the last `net` answer, and read `2/2`
(bit 4 = hopper empty) and `3/2` while the hopper is empty.

## What was not established

- Whether unit B's MCU firmware is byte-identical to unit A's.
- The refill auto-feed and the 30-record limit on real hardware.
- The purpose of `0x2000006D`.
- Region B's scheduler, weekday order and LED logic.
- Which of PB11 and PB12 is green and which is blue.

Emulation covered the dispatcher, scheduler and LED selection only. Peripherals were stubbed, so
analog thresholds and timings rest on reading the code.

## Recommended `drv_miotMCU` changes

### Do first

1. **Correct the weekday order** wherever a mask is built or shown: docs, HA calendar
   script, helpers. Mon = 64 … Sun = 1. Weekday-limited schedules already on a feeder
   need rewriting; `255` is unaffected.
2. **Reply to `time` with local time:** `(utc + offset) offset`. Schedules then run on
   local time and event stamps become true UTC.
   **Ship this together with the conversion of stored schedules and the HA script from
   UTC to local.** On its own it moves every existing feed by the offset.
3. **Before NTP sync reply `0 0`, not `ok`.** Always include the space and offset.
4. **Get the clock set quickly after any restart.** When Wi-Fi comes up, send
   `down DMIO_net_change cloud`, and after NTP sync send `down action 8 2`. Send `8 2`
   again when the offset changes, since DST is entirely the driver's job.
5. **Block `down update_fw` and action `6/2`** in `miot_send` and `miot_action`, and
   never answer `unprov`.
6. **Keep the portion cap in the driver**, on every path that can dispense, including
   raw commands and schedules. Reject negatives. The MCU accepts 255.

### Schedules

7. **Do not use `enabled = 0` as "off".** Leave disabled records out of the write and
   keep them in Home Assistant, or label the flag "skip today".
8. **Limit to 30 records**, reject two records at the same minute with overlapping
   days, and always write uppercase hex.
9. **Read `3/6` back after each write** and compare. Also handle the `3/6` push, since
   the MCU changes the list itself when the date changes.

### Entities

10. Rename `2/1 = 4` from "Hopper empty" to "Fault", and expose `2/2` as separate
    binary sensors: jam (1), hopper empty (4), low battery (8), scale (16), bowl
    full (64).
11. Rename `4/3` to "Eating sessions today", and add `4/2` "Eaten today" and `4/4`
    "Eaten last session". Take `4/4` from pushes; a read returns no value.
12. Add trigger `1` to the map. After change 2, event timestamps are usable; use them
    to drop repeated events.
13. Optionally expose `3/3` and `3/4` as the bowl-full check and its threshold.
