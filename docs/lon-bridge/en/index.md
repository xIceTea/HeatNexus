---
titel: LON bridge
beschreibung: Values of a Windhager boiler without a network connection in Home Assistant.
lonbridge: true
kennung: start
lang: en
---

# LON bridge

It reads the values of a Windhager boiler without a network connection and passes them on to HeatNexus in your home
network. It does not change any settings.

> **The firmware has not been tested on any heating system yet.** Only connecting it will show whether your boiler
> answers.

## Boilers

| Your boiler | Way to HeatNexus |
|---|---|
| InfoWIN Touch or InfoWIN Plus with a web interface in the browser | [Network](https://github.com/xIceTea/HeatNexus/blob/main/README.en.md), no bridge |
| BioWIN, BioWIN XL, BioWIN 2 with a LON bus | LON bridge |
| FireWIN, LogWIN, VarioWIN | LON bridge |
| PuroWIN without the MES INFINITY controller | LON bridge |
| SilvaWIN, JetWIN | LON bridge, with fewer values |
| Newer BioWIN 2, LogWIN 2, DuoWIN 2 | Control unit with a network connection, because they have no LON bus |

The wiring diagram shows whether your boiler has a LON bus: it contains terminals for LON+ and LON− or LON A and LON B.
HeatNexus knows the values of these boilers. Only connecting it will show whether yours answers the bridge.

## Requirements

- At the boiler: a socket and 2.4 GHz Wi-Fi
- A computer with Chrome, Edge or Firefox 151 or later and a USB cable that also carries data
- HeatNexus is [installed](https://github.com/xIceTea/HeatNexus/blob/main/README.en.md) in Home Assistant
- A qualified person for the wiring, because there is mains voltage inside the boiler

## Steps

{% include lon_ablauf.html %}
