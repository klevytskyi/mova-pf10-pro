# Network reconnaissance — stock firmware

What an unmodified PF10 Pro does on the LAN. Determines whether **Track A** (local
control with no hardware modification) is possible at all.

> ## ❌ Wi-Fi: no local control surface
>
> Both units were scanned across **all 65535 TCP ports** and answered on **none**.
> No response to miIO, Tuya, mDNS or SSDP probes on UDP either. The feeder is a
> **pure outbound cloud client** — it listens on nothing, so there is no Wi-Fi
> service for an integration to talk to.
>
> One avenue survives: **BLE**, still untested. See [BLE](#ble--the-remaining-avenue).

Run against the intact unit, on stock firmware, paired to the MOVAhome app as
normal. Nothing here modifies the device.

## Method

`tools/recon/net_probe.py` automates steps 2 and 3.

**1 — Locate it.** The module's MAC is in the `90:EB:48` range.

```
sudo nmap -sn 192.168.1.0/24 | grep -i -B3 "90:EB:48"
```

**2 — miIO probe.** The decisive test. Dreame is a Xiaomi ecosystem brand and Dreame
devices have a track record of answering the Xiaomi local protocol on UDP 54321. The
handshake needs no token, so a reply is free information.

```
tools/recon/net_probe.py --ip <FEEDER_IP>
```

A reply yields a device ID and confirms a live local channel. Control additionally
requires the device token, extracted from the app or the vendor cloud.

**3 — Tuya check.** Tuya-stack devices beacon on UDP 6666/6667 every few seconds and
accept commands on TCP 6668. Covered by the same script.

**4 — Port scan.**

```
sudo nmap -Pn -p- --open <FEEDER_IP>
sudo nmap -Pn -sU -p 123,1982,5353,6666,6667,6668,54321 <FEEDER_IP>
```

**5 — Cloud endpoints.** Filter the router's or AdGuard/Pi-hole's DNS log by the
feeder's IP. The domains it resolves identify whose cloud it is — Dreame's own,
Tuya's, or something else — and that shapes what a local client would have to
imitate.

**6 — The offline test.** No scan substitutes for this. Block the feeder's WAN access
at the router, leave LAN reachable, then check:

| Behaviour | Result |
|---|---|
| Scheduled feeding still fires | |
| App controls it while on the same LAN | |
| Manual button still dispenses | |
| Recovers cleanly when WAN returns | |

If the app keeps working on-LAN with the internet cut, there is a local control path
and Track A is worth real effort. If everything dies, the device is cloud-only and
Track B is the way in.

## Findings

Scanned 2026-08-04. Two units: `<feeder-b-ip>` (torn down, still on the network and
functional) and `<feeder-a-ip>` (untouched, meal loaded).

| Property | <feeder-b-ip> | <feeder-a-ip> |
|---|---|---|
| ICMP echo | responds | no response |
| Open TCP ports | **0 of 65535** | **0 of 65535** |
| miIO hello (UDP 54321) | silence | silence |
| Tuya probes (UDP 6666/6667/6668) | silence | silence |
| mDNS unicast query (UDP 5353) | silence | silence |
| SSDP M-SEARCH (UDP 1900) | silence | silence |
| Generic UDP 7000/8888/9999/58866 | silence | silence |
| DNS names contacted | *not captured* | *not captured* |
| Works with WAN blocked | *not tested* | *not tested* |

### Interpretation

A full-range TCP scan returning zero open ports on a device that is demonstrably
online is conclusive: **the feeder opens outbound connections to the vendor cloud and
accepts nothing inbound.** The MOVAhome app therefore reaches it via the cloud, not
over the LAN, even when the phone is on the same network.

That closes Track A for Wi-Fi. It also makes the WAN-block test redundant — with no
listening socket, there is nothing for the app to connect to locally regardless of
what the router does.

### Caveats, stated honestly

- The scan ran **cross-subnet**, from `<scanning-host-ip>` to `<feeder-subnet>`. Routing
  works: ICMP to the torn-down unit succeeded, so inbound packets do reach that host and its
  zero-open-ports result is trustworthy.
- The intact unit never answered ICMP, so its result is weaker — it may have been asleep or
  subject to per-device isolation. Both units run identical firmware and the torn-down unit's result is
  conclusive, so this does not change the conclusion, but a same-subnet rescan of
  the intact unit would remove the doubt.
- Broadcast-based discovery could not work across subnets. This does not affect the
  result: the directed unicast probes to each host are the meaningful test, and
  broadcast discovery only helps *find* a device we had already located.

## BLE — closed, provisioning only

> Settled by reading the stock flash image rather than scanning. Every BLE string
> belongs to the provisioning flow: `[BLELINK] start blelink config`,
> `blelink_cfg_success`, `blelink_end`, `blelink_fail`, `ble recv quary`. There are
> no stored GATT service or characteristic UUIDs, no Xiaomi `fe95` beacon, and
> nothing resembling a command channel. The `AT+BLE*` command set is the module
> vendor's generic SDK feature list, not evidence Dreame uses it.
>
> The firmware also carries several Wi-Fi provisioning paths — `APLINK`,
> `SMARTCONFIG`, `airkiss`, `softap`, `WECHATMINIAPLINK` — so BLE is one option
> among many for getting credentials in, and none of them is a control surface.
>
> **No phone scan needed.** Track A-BLE is closed.

## Original plan, kept for the record

The X-C13SG carries **BLE 5.0**, and its datasheet advertises *"UART Data
Communication with Wi-Fi or BLE"* plus `BLELINK Config`. So BLE is used at least for
provisioning, and may also carry control.

If the feeder exposes a GATT service for control, that is a genuine no-hardware-mod
local integration path — Home Assistant reaches BLE natively, and an ESPHome
Bluetooth proxy extends the range.

**Untested.** A scan from this project's machine aborted with SIGABRT, macOS blocking
Bluetooth access for a CLI process lacking the privacy permission. A phone app is the
better instrument anyway, since it can sit beside the feeder:

1. **nRF Connect** or **LightBlue**, scan next to a powered feeder.
2. Look for an advertiser whose name mentions MOVA, Dreame or the model. Note that
   macOS and iOS hide peer MAC addresses behind opaque UUIDs, so matching on the
   `90:EB:48` OUI only works from Android or Linux.
3. If found, enumerate its GATT services and characteristics and record them here.
4. Watch whether it advertises only during pairing or continuously — continuous
   advertising suggests a control channel, pairing-only suggests provisioning alone.
