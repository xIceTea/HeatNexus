---
titel: Anleitung zur LON-Bridge
beschreibung: Welcher Kessel die LON-Bridge braucht, wie sie angeschlossen und mit Home Assistant gekoppelt wird und was bei Problemen hilft.
lonbridge: true
lang: de
andere_sprache: /lon-bridge/en/guide
---

<section id="anleitung" class="teil" markdown="1">

# Anleitung zur LON-Bridge

HeatNexus fragt die Steuerung sonst über das Heimnetz ab. Ältere Kessel haben dafür keinen Anschluss,
tauschen ihre Werte aber über den LON-Bus mit Bediengerät und Modulen aus. Dort liest die Bridge mit, fragt
Werte ab und reicht sie an HeatNexus weiter. Einstellungen ändert sie nicht, bedient wird die Heizung
weiterhin am Gerät.

> **Die Firmware ist noch an keiner Heizung erprobt.** Die Angaben auf dieser Seite beschreiben, wofür sie
> gebaut ist. Ob dein Kessel antwortet, zeigt erst der Anschluss.

## Welcher Kessel passt?

Am Bediengerät entscheidet sich, ob du die Bridge brauchst. Lässt sich die Weboberfläche eines InfoWIN Touch
oder InfoWIN Plus im Browser öffnen, genügt das Netzwerk. Dann bringt die Bridge nichts, und du richtest
HeatNexus [direkt über das Netzwerk](../ANLEITUNG#einrichtung) ein.

Für Kessel, deren Bediengerät keinen Netzwerkanschluss hat, gilt diese Tabelle. Dazu zählt auch ein
InfoWIN Touch ohne Webserver, wie ihn eine PuroWIN ohne die Regelung MES INFINITY hat.

| Kessel ohne Netzwerkanschluss | Weg zu HeatNexus |
|---|---|
| BioWIN, BioWIN XL | LON-Bridge |
| BioWIN 2, ältere Ausführung | LON-Bridge |
| VarioWIN, FireWIN, LogWIN | LON-Bridge |
| SilvaWIN | LON-Bridge, weniger Werte |
| JetWIN | LON-Bridge, nur wenige Werte |
| PuroWIN ohne die Regelung MES INFINITY | LON-Bridge |
| BioWIN 2, LogWIN 2, DuoWIN 2 mit neuem Feuerungsautomaten | nur über das Netzwerk, ein LON-Bus fehlt |

„LON-Bridge“ heißt hier: Nach den Unterlagen hat der Kessel einen LON-Bus, und HeatNexus kennt seine Werte.

## Was dazugehört

Die Firmware gibt es für zwei Aufbauten. Beide sind noch nicht an einer Heizung geprüft, deshalb ist die
Liste keine Kaufempfehlung.

**ESP32-Board:** ein ESP32 mit WROOM-32E und 4 MB Speicher, etwa das ESP32-DevKitC, dazu ein
RS-485-Baustein für 3,3 V. So sind sie verbunden:

| ESP32 | RS-485-Baustein |
|---|---|
| GPIO 34 | RO |
| GPIO 25 | DI |
| GPIO 26 | DE, über eine Zeitabschaltung |
| 3V3 | VCC |
| GND | GND und /RE |

Die Zeitabschaltung nimmt den Sender vom Bus, falls das Board hängen bleibt. Sie besteht aus 1 kΩ und
1 µF (X7R, mindestens 16 V) in Reihe zwischen GPIO 26 und DE. Von DE nach Masse gehen außerdem 22 kΩ und
eine Diode 1N5817, deren Kathode an DE liegt.

**M5Stack Core2** mit COMMU-Modul: Mit dem Modul im Originalzustand kann die Bridge nur mithören, der
Sender bleibt dann aus. Zum Abfragen muss am SP3485 der Pin 4 (DI) vom Lötpad getrennt und mit GPIO 19
verbunden sein. Der Bildschirm bleibt dunkel.

Dazu kommen ein USB-Netzteil und eine kurze zweiadrige Leitung mit Masse.

## Sicherheit

- **Im Kessel und in der Regelung liegt Netzspannung.** Arbeiten dort gehören in die Hand einer
  Elektrofachkraft oder des Heizungsbauers. Heizung und Bridge sind beim Anschließen stromlos.
- **Die Bridge hängt am Bus der Regelung.** Bleibt ein Sender hängen, kann er den Bus blockieren und die
  Heizung auf Störung bringen. Beim M5Stack Core2 fehlt die Zeitabschaltung. Schalte den Sender deshalb nur ein,
  wenn du danebenstehst, und nicht an einem Frosttag.
- **Im Zweifel abziehen.** Wenn die Heizung eine Störung meldet, nimm die Bridge vom Bus und starte die
  Heizung neu.
- **Garantie:** Umbauten durch nicht autorisierte Firmen können die Garantie kosten. Kläre das vorher mit
  Windhager oder dem Heizungsbauer.
- **Nur im Heimnetz:** Die Bridge überträgt unverschlüsselt. Gib sie nicht im Router nach außen frei.

## Anschließen

Spiele zuerst die [Firmware](./) auf und bringe die Bridge ins WLAN. Erst danach kommt sie an die Heizung.

1. Schalte die Heizung stromlos und ziehe das Netzteil der Bridge.
2. Suche im Anschlussplan des Kessels die Klemmen des LON-Busses. Verbinde **A mit LON+**, **B mit LON−** und
   die Masse der Bridge mit der Masse des Busses.
3. Halte die Leitung kürzer als 30 cm. Auf dem RS-485-Baustein darf kein Abschlusswiderstand mit 120 Ω sitzen,
   denn der Bus hat meist schon zwei.
4. Versorge die Bridge aus einem USB-Netzteil, weder aus den 12 V des Busses noch von einem Computer.
5. Schalte die Heizung ein und sieh nach, ob sie ohne Störung startet.

Öffne dann die Seite der Bridge. Unter „Zustand“ muss „Empfangen“ hochzählen. Der Sender ist ab Werk aus,
bis dahin hört die Bridge nur zu. Zählt „Empfangen“ und läuft die Heizung normal, schalte den Sender ein. Beim
ersten Mal hört die Bridge noch zehn Minuten mit, bevor sie fragt. „Suchen“ unter „Geräte am Bus“ zeigt danach,
wer antwortet.

## Mit Home Assistant koppeln

Home Assistant findet die Bridge von selbst. Unter *Einstellungen → Geräte & Dienste* steht sie als
„LON-Bridge“ bei den entdeckten Geräten. Klicke auf *Hinzufügen* und gib ihr Passwort ein.

Erscheint sie dort nicht, füge die Integration HeatNexus von Hand hinzu. Als IP-Adresse gilt die Adresse der
Bridge, als Passwort ihr Passwort. Dafür muss der Sender eingeschaltet sein, denn HeatNexus sucht dabei nach
Geräten am Bus.

## Aktualisieren

Öffne in HeatNexus oben rechts im Menü *Einstellungen* und schalte „LON-Bridge“ ein. Dort lädst du die
Firmware für dein Board herunter. Auf der Seite der Bridge spielst du die Datei mit „Firmware einspielen“ auf.
WLAN, Passwort und Kopplung bleiben dabei erhalten. Kommt die Bridge mit der neuen Firmware nicht
zurecht, kehrt sie von selbst zur vorigen zurück.

## Zurücksetzen

„Zurücksetzen“ auf der Seite der Bridge löscht WLAN und Passwort. Am ESP32-Board geht das auch mit der Taste
BOOT, wenn du sie zehn Sekunden gedrückt hältst. Danach gibt die Bridge ein neues Passwort am USB-Anschluss aus,
und du richtest sie neu ein.

## Fehlersuche

| Was du siehst | Was hilft |
|---|---|
| Der Browser zeigt bei der Installation keinen Anschluss | Anderes USB-Kabel nehmen, das Daten überträgt. Unter Windows und macOS fehlt manchmal der Treiber für den USB-Baustein (CP210x oder CH34x). |
| Die Installation bleibt bei „Preparing“ oder „Connecting“ stehen | Taste BOOT am Board gedrückt halten und noch einmal starten. |
| Das WLAN der Bridge fehlt | Die Bridge ist schon im Heimnetz. Nach drei Minuten ohne Verbindung öffnet sie ihr eigenes WLAN wieder. |
| `heatnexus-lon-….local` lässt sich nicht öffnen | Die Adresse der Bridge im Router nachsehen und damit öffnen. |
| „Am Bus ist nichts zu hören“ | Anschluss von A, B und Masse prüfen. A und B können vertauscht sein. |
| „Der LON-Bus läuft mit 78 kbit/s“ | An diesem Bus hört die Bridge nur mit. Werte liest sie dort nicht. |
| „Ein anderes Gerät benutzt die Nummer der Bridge“ | Am Bus hängt ein Gerät mit der Nummer 127. Der Sender bleibt aus, damit sich beide nicht stören. |
| „Beim Senden trat ein Fehler auf“ | Stromlos machen, Verdrahtung und Baustein prüfen, dann den Sender wieder einschalten. |
| Es kommt etwas an, aber „Suchen“ findet kein Gerät | Der Kessel antwortet nicht auf Fragen. Melde dich in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) mit Kesseltyp und „Mitschnitt laden“. |
| Home Assistant lehnt das Passwort ab | Es steht beim Start am USB-Anschluss, siehe [Name und Passwort notieren](./#name-und-passwort-notieren). |

</section>
