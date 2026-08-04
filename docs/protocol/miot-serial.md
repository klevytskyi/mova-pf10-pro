# The link speaks Xiaomi MIoT serial protocol

The X-C13SG ↔ N32G435 link is not a bespoke Dreame protocol. It is the **Xiaomi MIoT
Serial Communication protocol**, a published standard for talking between a device
MCU and a Xiaomi IoT module. Dreame is a Xiaomi ecosystem partner, so this fits.

Reference: <https://blakadder.github.io/miot/> (translated from Xiaomi's IoT
Developer Platform).

**Why this matters more than anything else found so far:** the protocol is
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

### module → MCU, as answers to `get_down`

| Response | Meaning |
|---|---|
| `down none` | Nothing pending |
| `down get_properties <siid> <piid> ...` | Read properties → `result <siid> <piid> <code> [value] ...` |
| `down set_properties <siid> <piid> <value> ...` | Write properties → `result <siid> <piid> <code> ...` |
| `down action <siid> <aiid> <piid> <value> ...` | Invoke an action → `result <siid> <aiid> <code> <piid> <value> ...` |
| `down MIIO_net_change <status>` | Network state changed: `offline`, `local`, `cloud`, `updating`, `uap`, `unprov` |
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

## Next: recover the model string

The MCU reports `model <model>` during startup handshake. With it we can fetch the
device's full MIoT spec:

```
https://miot-spec.org/miot-spec-v2/instance?type=urn:miot-spec-v2:device:pet-feeder:...
```

That yields every siid/piid/aiid with names — food level, portions dispensed, bowl
weight, error states, the dispense action — turning the numbers above into a complete
map of the device.

**Capture across a power cycle to get it.** Comparable devices for reference:
`mmgg.feeder.petfeeder`, `mmgg.feeder.fi1`, `xiaomi.feeder.iv2001`. Expect something
like `dreame.feeder.*`.

## Findings

| Property | Value |
|---|---|
| Protocol | Xiaomi MIoT serial |
| Transport | 115200 8N1, ASCII, `\r`-terminated |
| Poll interval | ~200 ms |
| Model string | *pending — needs a boot capture* |
| MIoT spec URN | *pending* |
| Known-good siid/piid | (2,1) (2,2) (3,1) (3,5) (4,1) |
| Known-absent siid/piid | (2,4) (3,7) → −4003 |
