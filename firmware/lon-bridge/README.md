# LON-Bridge für HeatNexus

Firmware für einen ESP32 mit RS-485-Baustein. Sie liest am LON-Bus einer Heizung (39 kbit/s) und gibt die Antworten im Heimnetz an HeatNexus weiter. Schreiben kann sie nur „Behaglichkeit Korrekturwert“ eines Heizkreises, von −3,0 bis +3,0 K. Alle anderen schreibenden Anfragen lehnt sie ab.

**Die Firmware ist noch an keiner Heizung erprobt.**

| Ordner | Inhalt |
|---|---|
| `components/kern` | Rahmen, Ablauf am Bus, Zeilenprotokoll, Anmeldung und Improv Serial, ohne Hardware; geprüft durch `tests/test_lon_kern.py` |
| `seite` | Webseite der Bridge: Vorlage, Stil, Skript und je Sprache eine Datei unter `texte`; `bauen.py` setzt sie beim Bau zusammen |
| `main` | Bustreiber, WLAN, Einrichten über USB, TCP-Server, Webseite, Diagnose, Sicherung, Update; den Bustreiber prüft `tests/test_lon_leitung.py` |

An manchen Anlagen läuft der LON-Bus mit 78 kbit/s. Die Bridge erkennt das und hört dort nur mit, sie sendet nicht.

## Bedienen

Nach dem Aufspielen im Browser lässt sich das WLAN im selben Fenster eintragen, über USB nach [Improv Serial](https://www.improv-wifi.com/serial/). Das Fenster zeigt auch Name und Passwort der Bridge.

Ohne WLAN-Daten öffnet die Bridge zusätzlich ein eigenes WLAN. Name und Passwort gibt sie beim Start am USB-Anschluss aus. Neue WLAN-Daten probiert sie zuerst und speichert sie nur, wenn die Verbindung gelingt; sonst nennt die Webseite den Grund.

Die Webseite führt durch WLAN, Heizung und Kopplung. Sobald HeatNexus einmal verbunden war, zeigt sie stattdessen den Zustand der Bridge und die gefundenen Geräte.

| Auf der Webseite | Wirkung |
|---|---|
| Sender | ein- und ausschalten; beim ersten Mal hört die Bridge zehn Minuten nur mit |
| Diagnose | Textdatei für die Fehlersuche, ohne Passwörter, WLAN-Name und Seriennummern |
| Sicherung | Einstellungen als Datei, auf Wunsch ohne Passwörter. Ein Ersatzgerät braucht sie. Sie sind verschlüsselt; zum Wiederherstellen ist das Passwort nötig, das beim Sichern galt |
| Passwort | 12 bis 63 Zeichen ohne Umlaute, gilt für Webseite, eigenes WLAN und HeatNexus |
| Zurücksetzen | löscht alle Einstellungen und zeigt das neue Passwort an. Am ESP32-Board geht das auch mit der Taste BOOT, zehn Sekunden gedrückt; das neue Passwort steht dann nur am USB-Anschluss |

Leuchte und Taste sind in Betrieb, sobald das ESP32-Board auf der Webseite gewählt ist. Dort zeigt eine Leuchte an GPIO 2 den Zustand. Viele Boards haben sie schon, sonst genügt eine Leuchtdiode mit 1 kΩ nach Masse.

| Leuchte | Bedeutung |
|---|---|
| blinkt einmal je Sekunde | eigenes WLAN offen, wartet auf die Einrichtung |
| leuchtet fünf Sekunden | mit dem Heimnetz verbunden |
| blinkt schnell | Störung am Bus, der Sender bleibt aus |
| aus | normaler Betrieb oder ohne Strom |

## Bauen

Mit ESP-IDF 5.5.7:

```bash
idf.py build
```

Dieselbe Firmware läuft auf dem ESP32-Board und auf dem M5Stack Core2. Den Core2 erkennt sie an seinem Strombaustein und dem Touch. Ein ESP32-Board hat kein solches Merkmal, deshalb fragt die Webseite einmal danach. Bis das Board feststeht, bleiben die Anschlüsse zum Bus unbenutzt und der Sender gesperrt.

Die Anschlüsse jedes Boards stehen in `components/kern/boards.def`. Ein weiteres Board mit demselben Chip ist dort eine Zeile.

### M5Stack Core2

Das COMMU-Modul des Core2 kann im Originalzustand nicht frei senden. Am SP3485 muss Pin 4 (DI) vom Lötpad getrennt und mit GPIO 19 verbunden sein. Der Empfang liegt an GPIO 13, die Umschaltung an GPIO 14. Ein Gerät mit Originalmodul darf nur mithören, der Sender bleibt dann aus.

Beim Senden hört dieses Modul nicht mit. Die Bridge erkennt daher weder einen defekten Sender noch einen Zusammenstoß auf dem Bus. Außerdem schaltet nur die Firmware den Sender ab, eine Zeitabschaltung in der Schaltung fehlt. Deshalb ist er nach jedem Neustart ausgeschaltet. Bleibt der Sender hängen, blockiert er den Bus und die Heizung kann auf Störung gehen. Deshalb zuerst nur mithören und beim ersten Senden danebenstehen. Der Bildschirm bleibt dunkel oder zeigt ein altes Bild, bedient wird die Bridge über ihre Webseite.

### Weitere Ziele

Eine Gegenstelle für den Tisch, die sich wie ein Kessel verhält und nie an eine Heizung gehört. Sie antwortet zusätzlich als Heizkreis auf Knoten 15, an dem sich „Behaglichkeit Korrekturwert“ schreiben und zurücklesen lässt:

```bash
idf.py -B build-pruefkessel -D SDKCONFIG=build-pruefkessel/sdkconfig -D LON_ZIEL=pruefkessel build
```

Mit `LON_ZIEL=emulator` entsteht ein Stand für QEMU, den `emulator_pruefen.py` startet und prüft.

Die Dateien zum Aufspielen stellt `paket.py` aus dem Bauordner zusammen: vier Teile und ein Manifest für ESP Web Tools, dazu die Fassung mit der Liste der Boards, die Lizenzen der fremden Bausteine und Prüfsummen. Fehlt zu einem Baustein der Lizenztext, bricht es ab. Gleicher Quelltext ergibt die gleichen Dateien.

```bash
python paket.py dateien build
```
