# LON-Bridge für HeatNexus

Firmware für einen ESP32 mit RS-485-Baustein. Sie liest am LON-Bus einer Heizung (39 kbit/s) und gibt die Antworten im Heimnetz an HeatNexus weiter. Einstellungen der Heizung kann sie nicht ändern: Schreibende Anfragen lehnt sie ab.

**Die Firmware ist noch an keiner Heizung erprobt.**

| Ordner | Inhalt |
|---|---|
| `components/kern` | Rahmen, Ablauf am Bus, Zeilenprotokoll und Anmeldung, ohne Hardware; geprüft durch `tests/test_lon_kern.py` |
| `main` | Bustreiber, WLAN, TCP-Server, Webseite, Update; den Bustreiber prüft `tests/test_lon_leitung.py` |

An manchen Anlagen läuft der LON-Bus mit 78 kbit/s. Die Bridge erkennt das und hört dort nur mit, sie sendet nicht.

Bauen mit ESP-IDF 5.5.7:

```bash
idf.py build
```

Für den M5Stack Core2 mit COMMU-Modul gibt es einen eigenen Stand:

```bash
idf.py -B build-core2 -D SDKCONFIG=build-core2/sdkconfig -D LON_ZIEL=core2 build
```

Das COMMU-Modul kann im Originalzustand nicht frei senden. Am SP3485 muss Pin 4 (DI) vom Lötpad getrennt und mit GPIO 19 verbunden sein. Der Empfang liegt an GPIO 13, die Umschaltung an GPIO 14. Ein Gerät mit Originalmodul darf nur mithören, der Sender bleibt dann aus.

Beim Senden hört dieses Modul nicht mit. Die Bridge erkennt daher weder einen defekten Sender noch einen Zusammenstoß auf dem Bus. Außerdem schaltet nur die Firmware den Sender ab, eine Zeitabschaltung in der Schaltung fehlt. Bleibt der Sender hängen, blockiert er den Bus und die Heizung kann auf Störung gehen. Deshalb zuerst nur mithören und beim ersten Senden danebenstehen. Der Bildschirm bleibt dunkel oder zeigt ein altes Bild, bedient wird die Bridge über ihre Webseite.

Eine Gegenstelle für den Tisch, die sich wie ein Kessel verhält und nie an eine Heizung gehört:

```bash
idf.py -B build-pruefkessel -D SDKCONFIG=build-pruefkessel/sdkconfig -D LON_ZIEL=pruefkessel build
```

Mit `LON_ZIEL=emulator` entsteht ein Stand für QEMU, den `emulator_pruefen.py` startet und prüft.

Die Dateien zum Aufspielen stellt `paket.py` aus den Bauordnern zusammen: je Gerät vier Teile und ein Manifest für ESP Web Tools, dazu Fassung und Prüfsummen. Gleicher Quelltext ergibt die gleichen Dateien.

```bash
python paket.py dateien bridge=build core2=build-core2
```
