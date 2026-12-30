# LON-Bridge für HeatNexus

Firmware für einen ESP32 mit RS-485-Baustein. Sie liest am LON-Bus einer Heizung (39 kbit/s) und gibt die Antworten im Heimnetz an HeatNexus weiter. Einstellungen der Heizung kann sie nicht ändern: Schreibende Anfragen lehnt sie ab.

**Die Firmware ist noch an keiner Heizung erprobt.**

| Ordner | Inhalt |
|---|---|
| `components/kern` | Rahmen, Ablauf am Bus, Zeilenprotokoll und Anmeldung, ohne Hardware; geprüft durch `tests/test_lon_kern.py` |
| `main` | Bustreiber, WLAN, TCP-Server, Webseite, Update |

Bauen mit ESP-IDF 5.5.7:

```bash
idf.py build
```

Eine Gegenstelle für den Tisch, die sich wie ein Kessel verhält und nie an eine Heizung gehört:

```bash
idf.py -B build-pruefkessel -D SDKCONFIG=build-pruefkessel/sdkconfig -D LON_ZIEL=pruefkessel build
```

Mit `LON_ZIEL=emulator` entsteht ein Stand für QEMU, den `emulator_pruefen.py` startet und prüft.
