# Lizenz der LON-Bridge

Copyright (C) 2026-2027 xIceTea

Die Firmware in diesem Ordner steht unter der GNU General Public License, Version 3 ([`LICENSE`](../../LICENSE)). Zusätzlich gilt die folgende Erlaubnis nach Abschnitt 7. Maßgeblich ist der englische Text.

> Additional permission under GNU GPL version 3 section 7
>
> If you modify this Program, or any covered work, by linking or combining it with the libraries of ESP-IDF, including those that Espressif Systems distributes only in binary form (or a modified version of those libraries), containing parts covered by the terms of the Apache License 2.0 or the other licenses listed by ESP-IDF, the licensors of this Program grant you additional permission to convey the resulting work.

„This Program“ ist die Firmware in diesem Ordner. Für den übrigen Teil von HeatNexus gilt die Erlaubnis nicht.

## Warum

Für WLAN und Funk liefert Espressif fertige Bibliotheken ohne Quelltext ([esp32-wifi-lib](https://github.com/espressif/esp32-wifi-lib), [esp-phy-lib](https://github.com/espressif/esp-phy-lib)). Sie stecken in jeder gebauten Firmware. Die Erlaubnis stellt klar, dass die Firmware trotzdem weitergegeben werden darf. Der Quelltext der Bridge selbst bleibt wie bei der GPL-3.0 verpflichtend.

## Fremde Bestandteile

| Bestandteil | Lizenz |
|---|---|
| [ESP-IDF](https://github.com/espressif/esp-idf) | Apache-2.0, einzelne Teile unter [eigenen Lizenzen](https://docs.espressif.com/projects/esp-idf/en/v5.5.7/esp32/COPYRIGHT.html) |
| [espressif/mdns](https://components.espressif.com/components/espressif/mdns) | Apache-2.0 |
