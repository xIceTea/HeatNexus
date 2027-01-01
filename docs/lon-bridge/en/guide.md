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
| BioWIN 2, older version | LON bridge |
| VarioWIN, FireWIN, LogWIN | LON bridge |
| SilvaWIN | LON bridge, fewer values |
| JetWIN | LON bridge, only a few values |
| PuroWIN without the MES INFINITY controller | LON bridge |
| BioWIN 2, LogWIN 2, DuoWIN 2 with the new burner control unit | network only, there is no LON bus |

“LON bridge” means: according to the documentation the boiler has a LON bus, and HeatNexus knows its values.

## What it consists of

The firmware is available for two setups. Neither has been tested on a heating system yet, so this list is not a
buying recommendation.

**ESP32 board:** an ESP32 with WROOM-32E and 4 MB of memory, for example the ESP32-DevKitC, plus an RS-485 module
for 3.3 V. They are connected like this:

| ESP32 | RS-485 module |
|---|---|
| GPIO 34 | RO |
| GPIO 25 | DI |
| GPIO 26 | DE, through a timeout circuit |
| 3V3 | VCC |
| GND | GND and /RE |

The timeout circuit takes the transmitter off the bus if the board hangs. It consists of 1 kΩ and 1 µF (X7R, at
least 16 V) in series between GPIO 26 and DE. In addition, 22 kΩ and a 1N5817 diode go from DE to ground, with the
cathode at DE.

**M5Stack Core2** with COMMU module: with the module in its original state the bridge can only listen, and the
transmitter stays off. To request values, pin 4 (DI) of the SP3485 must be lifted from its pad and connected to
GPIO 19. The screen stays dark.

You also need a USB power supply and a short two-wire cable with ground.

## Safety

- **There is mains voltage inside the boiler and the controller.** Work there belongs in the hands of an
  electrician or your heating engineer. Disconnect the heating system and the bridge from power before wiring.
- **The bridge is connected to the bus of the controller.** A transmitter that hangs can block the bus and put the
  heating system into a fault. The M5Stack Core2 has no timeout circuit. Only turn the transmitter on while you are
  standing next to it, and not on a frosty day.
- **If in doubt, unplug it.** If the heating system reports a fault, take the bridge off the bus and restart the
  heating system.
- **Warranty:** modifications by unauthorised companies can void the warranty. Ask Windhager or your heating
  engineer first.
- **Home network only:** the bridge transmits without encryption. Do not make it reachable from the internet.

## Connect it to the heating system

Install the [firmware](./) first and connect the bridge to your Wi-Fi. Only then connect it to the heating system.

1. Disconnect the heating system from power and unplug the power supply of the bridge.
2. Find the terminals of the LON bus in the wiring diagram of the boiler. Connect **A to LON+**, **B to LON−** and
   the ground of the bridge to the ground of the bus.
3. Keep the cable shorter than 30 cm. There must be no 120 Ω termination resistor on the RS-485 module, because the
   bus usually has two already.
4. Power the bridge from a USB power supply, neither from the 12 V of the bus nor from a computer.
5. Turn the heating system on and check that it starts without a fault.

Then open the page of the bridge. Under “Status”, “Received” must count up. The transmitter is off by default, so
until now the bridge only listens. If “Received” counts up and the heating system runs normally, turn the
transmitter on. The first time, the bridge listens for another ten minutes before it asks. After that, “Search” under
“Devices on the bus” shows which devices answer.

## Pair it with Home Assistant

Home Assistant finds the bridge on its own. Under *Settings → Devices & services* it is listed as “LON-Bridge” among
the discovered devices. Click *Add* and enter its password.

If it does not appear there, add the HeatNexus integration manually. Use the address of the bridge as the IP address
and its password as the password. The transmitter must be on for this, because HeatNexus looks for devices on the bus.

## Update

In HeatNexus, open *Settings* from the menu at the top right and turn on “LON bridge”. Download the firmware for your
board there. On the page of the bridge, install the file with “Install firmware”. Wi-Fi, password and pairing are
kept. If the bridge does not work with the new firmware, it returns to the previous one on its own.

## Reset

“Reset” on the page of the bridge deletes Wi-Fi settings and password. On the ESP32 board you can also hold the BOOT
button for ten seconds. The bridge then prints a new password on the USB port, and you set it up again.

## Troubleshooting

| What you see | What helps |
|---|---|
| The browser shows no port during the installation | Use another USB cable that carries data. On Windows and macOS the driver for the USB chip (CP210x or CH34x) may be missing. |
| The installation stops at “Preparing” or “Connecting” | Hold the BOOT button on the board and start again. |
| The Wi-Fi of the bridge is missing | The bridge is already in your home network. After three minutes without a connection it opens its own Wi-Fi again. |
| `heatnexus-lon-….local` cannot be opened | Look up the address of the bridge in your router and use that. |
| “Nothing can be heard on the bus” | Check the wiring of A, B and ground. A and B may be swapped. |
| “The LON bus runs at 78 kbit/s” | On this bus the bridge only listens. It does not read values there. |
| “Another device uses the number of the bridge” | A device on the bus has number 127. The transmitter stays off so that the two do not interfere. |
| “An error occurred while sending” | Disconnect the power, check the wiring and the module, then turn the transmitter on again. |
| Something is received, but “Search” finds no device | The boiler does not answer requests. Write in the [discussions](https://github.com/xIceTea/HeatNexus/discussions) with your boiler type and the file from “Download recording”. |
| Home Assistant rejects the password | It is printed on the USB port at startup, see [Write down name and password](./#write-down-name-and-password). |

</section>
