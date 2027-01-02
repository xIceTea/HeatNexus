---
titel: LON bridge
beschreibung: Values of a Windhager boiler without a network connection in Home Assistant.
lonbridge: true
kennung: start
sprache: en
---

# LON bridge

The LON bridge reads the values of a Windhager boiler that has no network connection and passes them on to HeatNexus
over your home network. It does not change any settings.

It is designed to read the operating phase, boiler temperature, faults and operating hours, among others. Depending on the
boiler, this also includes flue gas temperature, output and pellet consumption.

LON is the data line between the boiler and the control units and modules of the heating system. The bridge listens there
and requests values. To request them it needs its transmitter, which is off by default.

> **The firmware has not been published yet, nor tested on any heating system.** Only connecting the bridge will show whether
> your boiler answers.

## Boilers

The first row that matches your boiler applies.

| Your boiler | Connection |
|---|---|
| InfoWIN Touch or InfoWIN Plus with a web interface in the browser | [Network](https://github.com/xIceTea/HeatNexus/blob/main/README.en.md), no bridge |
| BioWIN, BioWIN XL, BioWIN 2 with a LON bus | LON bridge |
| FireWIN, LogWIN, VarioWIN | LON bridge |
| PuroWIN without the MES INFINITY controller | LON bridge |
| SilvaWIN, JetWIN | LON bridge, with fewer values |
| Newer BioWIN 2, LogWIN 2, DuoWIN 2 | Control unit with a network connection, because they have no LON bus |

The wiring diagram shows whether your boiler has a LON bus: it contains terminals for LON+ and LON− or LON A and LON B.
Ask Windhager or your heating engineer for it before you start building. These pages list the [terminals](wiring#terminals) only
for PuroWIN, BioWIN 2 and FireWIN
so far.

## Before you build
{: #before-you-build}

Each of these points can end the project:

- Does the modification void the [warranty](wiring#safety)? Ask Windhager or your heating engineer.
- Does the [120 Ω resistor](wiring#terminals) have to be removed? Ask Windhager.
- Is there a free LON terminal, or is the occupied one approved for two wires? The qualified person checks this. On the
  LogWIN Klassik, the wiring diagram only shows connectors.
- Does a cable shorter than 30 cm reach from the terminals to the outside of the boiler? The qualified person measures this.
- Does the LON bus run at 78 kbit/s? The bridge can then only listen and cannot request values. Which boilers are affected is
  not known. Only connecting the bridge will show it.

## Requirements

- [Parts](bridge#esp32-board), a soldering iron, a multimeter and the wiring diagram of your boiler
- At the boiler: a socket and 2.4 GHz Wi-Fi
- A computer with Chrome, Edge or Firefox 151 or later and a USB cable that also carries data
- HeatNexus is [downloaded](https://github.com/xIceTea/HeatNexus/blob/main/README.en.md#installation) in Home Assistant. You
  add it in step 4
- A qualified person for the wiring, because there is mains voltage inside the boiler

## Steps

{% include lon_ablauf.html %}
