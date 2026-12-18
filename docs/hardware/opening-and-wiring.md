# Opening the feeder and wiring the UART

How to get from a closed MOVA PF10 Pro to a Wi-Fi module you can back up and flash.
Photos are of unit A. After the first flash, updates go over Wi-Fi, so this is
normally done once.

> **Before you start:** this voids the warranty. Unplug the power adapter, take out
> the batteries, and empty the hopper and bowl. The board keeps running for about 25
> seconds after power is cut, so wait at least 30 seconds before touching it.

## You need

- Phillips screwdriver, long and thin enough for the recessed holes
- USB-UART adapter set to **3.3 V**. 5 V can damage the module
- Fine soldering iron, flux, thin insulated wire
- A 10 kΩ resistor
- Multimeter

## 1. Remove the screws

Turn the feeder upside down and take off the battery cover.

![Screw positions on the underside](photos/unit-a/case-bottom-screws-marked.jpg)

- **1-4 (red):** hidden under round rubber pads at the hopper end. Peel the pads off
  to reach the recessed holes. Keep the pads; stick them somewhere clean.
- **5 (blue):** in the recess beside the battery bay, under the battery cover.

Those five screws are all that holds it. There are no clips, and nothing is under the
two pads at the bowl end, so leave those on.

![The central screw removed](photos/unit-a/case-bottom-screw-removed.jpg)

## 2. Separate the hopper from the base

**Lift slowly.** Cables still join the two halves: the motor, the button light and
the sensors all plug into the mainboard.

![Hopper lifted, cables still attached](photos/unit-a/case-opened-hopper-lifted.jpg)

Photograph the connectors, then unplug all the cables from the mainboard. Pull on the
plug, not the wires. Some are held with white glue.

The battery leads are soldered to the board, not plugged in. Unsoldering them is
optional, but makes the board much easier to work on. **Note which wire goes to which
pad first;** reversing them can destroy the board.

## 3. Find the module

The mainboard sits in the base. The Wi-Fi module is the metal can marked **X-C13SG**.

![Mainboard in the base](photos/unit-a/mainboard-top-in-case.jpg)

Hold the board with the module's antenna (the black end) pointing up. Pad 1 is then
top left, and the left edge runs 1 to 8 from top to bottom.

## 4. Solder the wires

![Module pads to use](photos/unit-a/module-uart-pads-marked.jpg)

| Module pad | Signal | Connect to |
|---|---|---|
| **8** | GND | adapter GND. Solder this first |
| **6** | RX (GPIO7) | adapter **TX** |
| **7** | TX (GPIO16) | adapter **RX** |
| **2** | BOOT (GPIO8) | 10 kΩ resistor to pad 15 |
| **15** | 3.3 V | the other end of that resistor, nothing else |

Pads 2, 6 and 7 are not connected to anything on this board, so they are free to use.
Pads 8 and 15 already have solder; add your wire to it.

**Do not:**

- **Connect the adapter's 3.3 V or 5 V output.** Power the board from its own adapter.
- **Use pad 3 (RST).** The main MCU drives it. Pulling it to GND through 1 kΩ did not
  reset the module, and a direct short could damage the MCU.
- **Use pads 9 and 10 for flashing.** They carry the live link to the MCU.

Tips:

- Pads are 1.27 mm apart. Use flux and little solder, and tin the wire first.
- Tape the wires to the board so they can't pull on the pads.
- Before applying power, check there are no shorts between neighbouring pads, or
  between pad 15 and GND.

**If you expect to flash repeatedly,** wire pad 2 to the adapter's DTR instead of the
resistor. See [flashing.md](flashing.md#wire-gpio8-to-the-adapters-dtr-instead-of-to-33-v).

## 5. Enter download mode, back up and flash

1. With the pad 2 resistor fitted, make sure the board has been off for **30 seconds**,
   with the USB adapter unplugged too.
2. Plug in the feeder's own power adapter. The module starts in its downloader.
3. Follow [flashing.md](flashing.md). **Take two matching backups before writing.**

Repeat the 30-second power cycle between every read and write. `ack is not ok` or
`BFLB LOAD HELP BIN FAIL` usually means the module did not really reset.

## 6. First boot

1. Unplug the feeder **and** the USB adapter, and wait **30 seconds**. Check with a
   multimeter that pad 15 is at 0 V. A connected USB adapter can keep feeding the
   module through its signal pins.
2. **Unsolder the pad 2 resistor** (or DTR wire), then power the feeder on. With it in
   place, the module goes back into the downloader every time.
3. Join the open `OpenBL602_…` access point and open `http://192.168.4.1`.
4. Set up Wi-Fi, MQTT and the driver as described in
   [`drv-miot-mcu`](https://github.com/klevytskyi/drv-miot-mcu).

## 7. Reassemble

Unplug the feeder and the USB adapter, wait 30 seconds, and plug the cables back into
the mainboard using your photos. Then power it on.

**Before closing the case,** check that Home Assistant shows a believable status and
bowl weight. Both come from the MCU, so they prove the link works.
Press lightly on the bowl: the weight should change. Also confirm that
an over-the-air update succeeds, or you will have to open the feeder again.

Then unplug both again, wait 30 seconds, remove the wires, and check for solder bridges.
If you unsoldered the battery leads, solder them back and check the polarity. Route the cables clear of the motor and screw
posts, and refit the screws and pads. Tare the scale with an empty bowl in place.
