# The link speaks Xiaomi MIoT serial protocol

The X-C13SG ↔ N32G435 link is not a bespoke Dreame protocol. It is the **Xiaomi MIoT
Serial Communication protocol**, a published standard for talking between a device
MCU and a Xiaomi IoT module. Dreame is a Xiaomi ecosystem partner, so this fits.

Reference: <https://blakadder.github.io/miot/> (translated from Xiaomi's IoT
Developer Platform).

> **Early notes.** The published spec for this model turned out to be a stub, so the
> meanings came from captures and firmware analysis instead. Use
> [device-map.md](device-map.md) and
> [mcu-firmware-analysis.md](mcu-firmware-analysis.md).

**Why this mattered at the time:** the protocol is
documented, and the device's capabilities are described by a **published MIoT spec**
keyed on its model string. Recover the model and we get every service, property and
action with human-readable names — no further reverse engineering of semantics.

## Transport

115200 8N1, plain ASCII, `\r`-terminated. Up to 512 bytes per command, at most 64
parameters. The MCU is the master and polls; the module answers.

In the reference notation `↑` is MCU → module and `↓` is module → MCU.

## Observed traffic

Idle, roughly every 200 ms:

```
↑ get_down
↓ down none
```

A real exchange captured at idle:

```
↓ down get_properties 2 1  2 2  2 4  3 1  4 1  3 5  3 7
↑ result 2 1 0 4   2 2 0 4   2 4 -4003 0   3 1 0 0   4 1 0 0   3 5 0 5   3 7 -4003 0
↓ ok
```

Decoding `result` as `siid piid code value` quadruples:

| siid | piid | code | value | Note |
|---|---|---|---|---|
| 2 | 1 | 0 | 4 | |
| 2 | 2 | 0 | 4 | |
| 2 | 4 | **-4003** | 0 | does not exist on this model |
| 3 | 1 | 0 | 0 | |
| 4 | 1 | 0 | 0 | |
| 3 | 5 | 0 | 5 | |
| 3 | 7 | **-4003** | 0 | does not exist on this model |

The module polls for properties this device does not implement, which suggests its
firmware carries a superset covering several models rather than being tailored to
the AFF155.

## Command reference

### MCU → module

| Command | Meaning |
|---|---|
| `get_down` | Poll for a pending downstream instruction |
| `result <values...>` | Report the outcome of a downstream instruction |
| `error "message" <code>` | Report failure; codes −9999 to −5000 |
| `properties_changed <siid> <piid> <value> ...` | Push a property change |
| `event_occured <siid> <eiid> <piid> <value> ...` | Push an event |
| `model <model>` | Report/set the product model |
| `mcu_version <nnnn>` | Report MCU firmware version, 4 digits |
| `net` | Query network state |
| `mac` | Query module MAC |
| `time` / `time posix` | Query current time |
| `version` | Query module firmware version |
| `reboot`, `restore`, `factory`, `echo on\|off` | Control |
| `check_update` | Observed on this device, not in Xiaomi's reference. The MCU asking whether a firmware update is available; presumably expects an OTA answer. Replacement firmware should answer it rather than leave it unacknowledged |

### module → MCU, as answers to `get_down`

| Response | Meaning |
|---|---|
| `down none` | Nothing pending |
| `down get_properties <siid> <piid> ...` | Read properties → `result <siid> <piid> <code> [value] ...` |
| `down set_properties <siid> <piid> <value> ...` | Write properties → `result <siid> <piid> <code> ...` |
| `down action <siid> <aiid> <piid> <value> ...` | Invoke an action → `result <siid> <aiid> <code> <piid> <value> ...` |
| `down DMIO_net_change <status>` | Network state changed (Xiaomi calls this `MIIO_net_change`; Dreame rebranded the prefix): `offline`, `local`, `cloud`, `updating`, `uap`, `unprov` |
| `down update_fw` | Firmware update request → `result "ready"` or `result "busy"` |

### Status codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Operation pending |
| −4001 | Property not readable |
| −4002 | Property not writable |
| −4003 | Property, method or event does not exist |
| −4004 | Internal error |
| −4005 | Invalid property value |
| −4006 | Invalid method parameter |
| −4007 | Device ID error |

## What this means for Track B

Replacement firmware on the module is a **responder implementing the module half**:

1. Answer `get_down` with `down none` when idle.
2. When Home Assistant wants something, answer the next `get_down` with
   `down set_properties …` or `down action …` instead, then consume the `result`.
3. Read state by issuing `down get_properties …` and parsing the `result`.
4. Accept unsolicited `properties_changed` and `event_occured` from the MCU and
   publish them — that is the live telemetry an integration needs.
5. Answer the housekeeping commands: `net` (report `cloud` or `local` so the MCU
   believes it is online), `time`, `mac`, `version`.

Point 5 matters: a feeder whose MCU thinks it is offline may refuse scheduled
feeding, so replacement firmware must keep asserting a plausible network state.

This is a much smaller job than an unknown binary protocol, and it is mostly
mechanical once the spec is known.

## Identity, from the boot handshake

| Property | Value |
|---|---|
| Model reported by the module | **`mova.feeder.q2401`** |
| Module firmware | `product id 10526, version 1.6.10_1031` |
| MIoT spec model | **`dreame.feeder.q2401`** |
| Spec URN | `urn:miot-spec-v2:device:pet-feeder:0000A06C:dreame-q2401:1` |

The registry contains **no `mova.*` models at all** — MOVA is purely a rebrand and
everything lives under Dreame, consistent with the AFF155 board marking.

Boot sequence observed, module → MCU:

```
ok                                    (answers to MCU setup commands)
mova.feeder.q2401                     (answer to `model`)
["product id":10526,"version":1.6.10_1031]   (answer to `version`)
down DMIO_net_change offline
down DMIO_net_change local
down DMIO_net_change cloud
down action 8 2
1785843874 10800                      (answer to `time posix`: epoch + UTC+3 offset)
```

Note **`DMIO_net_change`**, not Xiaomi's `MIIO_net_change`. Dreame forked the
protocol and rebranded the prefix; everything else observed matches the Xiaomi
reference exactly.

### The published spec is a stub

`dreame.feeder.q2401` has status `debug` and is 1358 bytes: it declares siid 1, 3, 5,
6 and defines almost no properties. Live traffic uses siid **2, 3, 4, 8**. It was
registered and never completed, so it does **not** hand us the property map.

Semantics therefore have to come from traffic — but MIoT *service types* are
standardised, so complete specs from other vendors give strong priors.

### Reference: the standard `pet-feeder` service

From `mmgg.feeder.spec` and `skyrc.feeder.vfed`, both released and complete:

| | Meaning |
|---|---|
| `siid 2 / piid 1` | **Device Fault**. skyrc: `0=Normal, 1=Lack, 2=Exhaustion, 3=Blocking` |
| `siid 2 / piid 5` | Feeding Measure — portion count |
| `siid 2 / action 1` | **Pet Food Out** — the dispense action |

`mmgg` additionally shows the shape a fuller feeder takes: `outfood-num`,
`foodstatus`, `outletstatus`, `doorstatus`, a feed-plan service with
`feedlistadd`/`feedlistedit`/`feedlistdel`, and `keylock`. Dreame's numbering will
differ beyond the standard service, but the standard `pet-feeder` service at siid 2
should hold.

## Working hypotheses

Observed `result 2 1 0 4  2 2 0 4  2 4 -4003 0  3 1 0 0  4 1 0 0  3 5 0 5  3 7 -4003 0`
while the feeder was reporting a **low-food error**:

| siid/piid | Value | Hypothesis | Test |
|---|---|---|---|
| 2/1 | 4 | **Device Fault**, 4 = hopper empty | Refill; expect it to change |
| 2/2 | 4 | unknown | |
| 3/1 | 0 | Indicator Light switch (stub spec calls siid 3 Indicator Light) | Toggle the LED in the app |
| 3/5 | 5 | unknown | |
| 4/1 | 0 | unknown | |
| 8/a2 | — | seen as `down action 8 2` at boot | |

## Findings

| Property | Value |
|---|---|
| Protocol | Xiaomi MIoT serial |
| Transport | 115200 8N1, ASCII, `\r`-terminated |
| Poll interval | ~200 ms |
| Model string | `mova.feeder.q2401` (spec registry: `dreame.feeder.q2401`) |
| MIoT spec URN | `…:pet-feeder:0000A06C:dreame-q2401:1` — **stub, incomplete** |
| Module firmware | product id 10526, version 1.6.10_1031 |
| Services seen in traffic | siid 2, 3, 4, 8 |
| Known-good siid/piid | (2,1) (2,2) (3,1) (3,5) (4,1) |
| Known-absent siid/piid | (2,4) (3,7) → −4003 |
