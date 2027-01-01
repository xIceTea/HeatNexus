---
titel: LON bridge guide
beschreibung: Which boilers need the LON bridge, how to connect it, how to pair it with Home Assistant and what to do if something goes wrong.
lonbridge: true
lang: en
andere_sprache: /lon-bridge/anleitung
---

<section id="anleitung" class="teil" markdown="1">

# LON bridge guide

HeatNexus normally reads the controller over your home network. Older boilers have no connection for that, but
they exchange their values with the control unit and the modules over the LON bus. The bridge listens there,
requests values and passes them on to HeatNexus. It does not change any settings; you still operate the heating
system on the unit itself.

> **The firmware has not been tested on any heating system yet.** This page describes what it was built for. Only
> connecting it will show whether your boiler answers.

## Which boilers are suitable?

The control unit decides whether you need the bridge. If you can open the web interface of an InfoWIN Touch or
InfoWIN Plus in a browser, the network is enough. The bridge has no benefit then, and you set up HeatNexus
[directly over the network](https://github.com/xIceTea/HeatNexus/blob/main/README.en.md).

This table applies to boilers whose control unit has no network connection. That includes an InfoWIN Touch without a
web server, as found on a PuroWIN without the MES INFINITY controller.

| Boiler without network connection | Way to HeatNexus |
|---|---|
| BioWIN, BioWIN XL | LON bridge |
| BioWIN 2 with a LON connection | LON bridge |
| VarioWIN, FireWIN, LogWIN | LON bridge |
| SilvaWIN | LON bridge, fewer values |
| JetWIN | LON bridge, only a few values |
| PuroWIN without the MES INFINITY controller | LON bridge |

“LON bridge” means: the boiler has a LON bus, and HeatNexus knows its values. Only connecting it will show whether it
answers the bridge.

Newer BioWIN 2, LogWIN 2 and DuoWIN 2 boilers no longer have a LON bus. There, only a control unit with a network
connection leads to HeatNexus. The wiring diagram of the boiler shows which version you have: if it contains
terminals for LON+ and LON−, there is a LON bus.

## What it consists of

The firmware is intended for two setups. Neither has been tested on a heating system yet, so this list is not a
buying recommendation and the circuit is not a finished building guide. The ground of the bridge is connected to the
ground of the bus; there is no galvanic isolation.

**ESP32 board:** an ESP32 with WROOM-32E and 4 MB of memory, for example the ESP32-DevKitC, plus an RS-485 module
for 3.3 V that has DE and /RE on separate pins. They are connected like this:

| ESP32 | RS-485 module |
|---|---|
| GPIO 34 | RO |
| GPIO 25 | DI |
| GPIO 26 | DE, through a timeout circuit |
| 3V3 | VCC |
| GND | GND and /RE |

The timeout circuit takes the transmitter off the bus if the board hangs. It consists of 1 kΩ and 1 µF (X7R, at
least 16 V) in series between GPIO 26 and DE. In addition, 22 kΩ and a 1N5817 diode go from DE to ground, with the
cathode at DE. The module must have **no resistor from DE to plus**, otherwise the timeout circuit does not reliably
disconnect the transmitter.

A light on GPIO 2 shows what the bridge is doing. Many boards already have one.

| Light | Meaning |
|---|---|
| flashes once per second | waiting for the Wi-Fi setup |
| on for five seconds | connected to the home network |
| flashes quickly | fault on the bus, the transmitter stays off |
| off | normal operation or no power |

**M5Stack Core2** with COMMU module: with the module in its original state the bridge can only listen. Leave the
transmitter turned off then, because the bridge cannot detect the conversion. To request values, pin 4 (DI) of the SP3485 must be lifted from its pad and connected to
GPIO 19. The screen stays dark.

You also need a USB power supply and a short two-wire cable with ground. The bridge sits right at the boiler and needs
a socket and 2.4 GHz Wi-Fi there. Check both beforehand.

## Safety

- **There is mains voltage inside the boiler and the controller.** Work there belongs in the hands of an
  electrician or your heating engineer. Disconnect the heating system and the bridge from power before wiring.
- **The bridge is connected to the bus of the controller.** A transmitter that hangs can block the bus and put the
  heating system into a fault. The first time, only turn the transmitter on while you are standing next to it, and
  not on a frosty day. If the heating system runs normally, it stays on with the ESP32 board.
- **The M5Stack Core2 is only meant for trying things out.** It has no timeout circuit. Turn the transmitter off again
  before you leave.
- **If in doubt, unplug it.** If the heating system reports a fault, take the bridge off the bus and restart the
  heating system.
- **Warranty:** modifications by unauthorised companies can void the warranty. Ask Windhager or your heating
  engineer first.
- **Home network only:** the bridge transmits without encryption. Do not make it reachable from the internet.

## Connect it to the heating system

Install the [firmware](./) first and connect the bridge to your Wi-Fi. Only then connect it to the heating system.

1. Disconnect the heating system from power and unplug the power supply of the bridge.
2. Find the terminals of the LON bus in the wiring diagram of the boiler. Connect **A to LON+**, **B to LON−** and
   the ground of the bridge to the ground of the bus. There is often a 12 V terminal next to them, leave it
   unconnected. Without a wiring diagram, ask your heating engineer instead of guessing.
3. Keep the cable shorter than 30 cm. There must be no 120 Ω termination resistor on the RS-485 module, because the
   bus usually has two already. A resistor from DE to plus has to go as well.
4. Power the bridge from a USB power supply, neither from the 12 V of the bus nor from a computer.
5. Turn the heating system on and check that it starts without a fault.

Then open the page of the bridge. Under “Status”, “Received” must count up. The transmitter is off by default, so
until now the bridge only listens. If “Received” counts up and the heating system runs normally, turn the
transmitter on. The first time, the bridge listens for another ten minutes before it asks. After that, “Search” under
“Devices on the bus” shows which devices answer.

## Pair it with Home Assistant

Two things must be in place first: HeatNexus is
[installed](https://github.com/xIceTea/HeatNexus/blob/main/README.en.md) in Home Assistant, and “Search” on the page of
the bridge has found at least one device. For that, the transmitter is turned on.

Home Assistant then finds the bridge on its own. Under *Settings → Devices & services* it is listed as “LON-Bridge”
among the discovered devices. Click *Add* and enter its password.

If it does not appear there, add the HeatNexus integration manually. Use the address of the bridge as the IP address
and its password as the password.

## What is stored where?

The bridge only stores what it needs itself. Everything else is in Home Assistant and part of its backup.

| What | Page of the bridge | HeatNexus | Home Assistant backup |
|---|---|---|---|
| Wi-Fi | change | – | – |
| Password of the bridge | change | stored | included |
| Transmitter | turn on and off | – | – |
| Firmware | install | download | – |
| Names, areas and history of the values | – | change | included |
| File for troubleshooting | “Download diagnostics” | “Download diagnostics” on the entry | – |

You open the page of the bridge in HeatNexus under *Settings*, card “LON bridge”.

**Change the password:** the new password applies to the page of the bridge, its own Wi-Fi and HeatNexus. Home
Assistant then reports that the login is no longer correct. Enter the new password there as well.

**Back up and restore:** “Back up” saves the settings of the bridge in a file. Without passwords, a bridge only takes
over from it whether the transmitter was turned on. With “Include passwords, for a replacement device” ticked, the
Wi-Fi and the password are added, encrypted with the current password of the bridge. Write this password down, because
“Restore” asks for it.

If the file or its password is missing, set up the replacement bridge from scratch and pair it again. The entities in
Home Assistant stay the same.

## Update

In HeatNexus, open *Settings* from the menu at the top right and turn on “LON bridge”. Download the firmware for your
board there. On the page of the bridge, install the file with “Install firmware”. Wi-Fi, password and pairing are
kept.

Once the first firmware has been released, Home Assistant shows a newer version as “Firmware” on the device of the
bridge. It is always installed through the page of the bridge.

Leave the bridge powered for two minutes afterwards. During this time it checks the new firmware and returns to the
previous one on its own if something is wrong.

## Reset

“Reset” on the page of the bridge deletes all settings, including Wi-Fi and password. On the ESP32 board you can also hold the BOOT
button for ten seconds. The bridge then prints a new password on the USB port, and you set it up again. HeatNexus then
needs the new password.

## Troubleshooting

**Installation and Wi-Fi**

| What you see | What helps |
|---|---|
| The browser shows no port during the installation | Use another USB cable that carries data. On Windows and macOS the driver for the USB chip (CP210x or CH34x) may be missing. |
| The installation stops at “Preparing” or “Connecting” | Hold the BOOT button on the board and start again. |
| The Wi-Fi of the bridge is missing | The bridge is already in your home network. After three minutes without a connection it opens its own Wi-Fi again. |
| “… was not found” | The bridge needs 2.4 GHz Wi-Fi. Turn it on in the router or move the bridge closer. |
| “No connection to …” | Enter the Wi-Fi password again and watch upper and lower case. |
| `heatnexus-lon-….local` cannot be opened | Look up the address of the bridge in your router and use that. |
| “The power supply was too weak” | Use another power adapter or a shorter USB cable. |

**On the LON bus**

| What you see | What helps |
|---|---|
| “Nothing can be heard on the bus” | Check the wiring of A, B and ground. A and B may be swapped. |
| “The LON bus runs at 78 kbit/s” | On this bus the bridge only listens. It does not read values there. |
| “Another device uses the number of the bridge” | A device on the bus has number 127. The transmitter stays off so that the two do not interfere. |
| “An error occurred while sending” | Disconnect the power, check the wiring and the module, then turn the transmitter on again. |
| “Search” cannot be clicked | The transmitter is off or still listening. The remaining time is shown under “Transmitter”. |
| Something is received, but “Search” finds no device | The boiler does not answer, or the requests of the bridge do not reach the bus. Check the wiring of the transmitter. If that does not help, write in the [discussions](https://github.com/xIceTea/HeatNexus/discussions) with your boiler type and the file from “Download diagnostics”. It contains no passwords or serial numbers. |

**In Home Assistant**

| What you see | What helps |
|---|---|
| The bridge is missing among the discovered devices | HeatNexus must be installed, and the bridge and Home Assistant must be in the same network. Otherwise add it manually. |
| The password is rejected | It is printed on the USB port at startup, see [Write down name and password](./#write-down-name-and-password). |
| The transmitter is off or waiting | Turn it on on the page of the bridge. The first time it listens for ten minutes, after a restart for one minute. |

</section>
