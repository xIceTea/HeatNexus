---
titel: LON-Bridge
beschreibung: Werte eines Windhager-Kessels ohne Netzwerkanschluss in Home Assistant.
lonbridge: true
kennung: start
lang: de
---

# LON-Bridge

Sie liest die Werte eines Windhager-Kessels ohne Netzwerkanschluss und gibt sie im Heimnetz an HeatNexus weiter.
Einstellungen ändert sie nicht.

> **Die Firmware ist noch an keiner Heizung erprobt.** Ob dein Kessel antwortet, zeigt erst der Anschluss.

## Kessel

| Dein Kessel | Weg zu HeatNexus |
|---|---|
| InfoWIN Touch oder InfoWIN Plus mit Weboberfläche im Browser | [Netzwerk](../EINRICHTUNG), ohne Bridge |
| BioWIN, BioWIN XL, BioWIN 2 mit LON-Bus | LON-Bridge |
| FireWIN, LogWIN, VarioWIN | LON-Bridge |
| PuroWIN ohne die Regelung MES INFINITY | LON-Bridge |
| SilvaWIN, JetWIN | LON-Bridge, mit weniger Werten |
| Neuere BioWIN 2, LogWIN 2, DuoWIN 2 | Bediengerät mit Netzwerkanschluss, denn sie haben keinen LON-Bus |

Ob dein Kessel einen LON-Bus hat, zeigt sein Anschlussplan: Dort sind Klemmen mit LON+ und LON− oder LON A und LON B
eingezeichnet. HeatNexus kennt die Werte dieser Kessel. Ob deiner der Bridge antwortet, zeigt erst der Anschluss.

## Voraussetzungen

- Am Kessel: eine Steckdose und WLAN mit 2,4 GHz
- Ein Computer mit Chrome, Edge oder Firefox ab 151 und ein USB-Kabel, das auch Daten überträgt
- HeatNexus ist in Home Assistant [installiert](../EINRICHTUNG#installation)
- Eine Fachkraft für den Anschluss, denn im Kessel liegt Netzspannung

## Ablauf

{% include lon_ablauf.html %}
