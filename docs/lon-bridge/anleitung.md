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
| BioWIN 2 mit LON-Anschluss | LON-Bridge |
| VarioWIN, FireWIN, LogWIN | LON-Bridge |
| SilvaWIN | LON-Bridge, weniger Werte |
| JetWIN | LON-Bridge, nur wenige Werte |
| PuroWIN ohne die Regelung MES INFINITY | LON-Bridge |

„LON-Bridge“ heißt hier: Der Kessel hat einen LON-Bus, und HeatNexus kennt seine Werte. Ob er der Bridge antwortet,
zeigt erst der Anschluss.

Neuere BioWIN 2, LogWIN 2 und DuoWIN 2 haben keinen LON-Bus mehr. Dort führt nur ein Bediengerät mit
Netzwerkanschluss zu HeatNexus. Welche Ausführung du hast, zeigt der Anschlussplan des Kessels: Sind darin Klemmen
für LON+ und LON− eingezeichnet, gibt es einen LON-Bus.

## Was dazugehört

Die Firmware ist für zwei Aufbauten gedacht. Beide sind noch nicht an einer Heizung geprüft, deshalb ist die
Liste keine Kaufempfehlung und die Schaltung keine fertige Bauanleitung. Die Masse der Bridge ist mit der Masse des
Busses verbunden, eine galvanische Trennung gibt es nicht.

**ESP32-Board:** ein ESP32 mit WROOM-32E und 4 MB Speicher, etwa das ESP32-DevKitC, dazu ein
RS-485-Baustein für 3,3 V, der DE und /RE auf getrennten Anschlüssen hat. So sind sie verbunden:

| ESP32 | RS-485-Baustein |
|---|---|
| GPIO 34 | RO |
| GPIO 25 | DI |
| GPIO 26 | DE, über eine Zeitabschaltung |
| 3V3 | VCC |
| GND | GND und /RE |

Die Zeitabschaltung nimmt den Sender vom Bus, falls das Board hängen bleibt. Sie besteht aus 1 kΩ und
1 µF (X7R, mindestens 16 V) in Reihe zwischen GPIO 26 und DE. Von DE nach Masse gehen außerdem 22 kΩ und
eine Diode 1N5817, deren Kathode an DE liegt. Auf dem Baustein darf **kein Widerstand von DE nach Plus** sitzen, sonst
trennt die Zeitabschaltung den Sender nicht zuverlässig.

Eine Leuchte an GPIO 2 zeigt, was die Bridge tut. Viele Boards haben sie schon.

| Leuchte | Bedeutung |
|---|---|
| blinkt einmal je Sekunde | wartet auf die Einrichtung des WLANs |
| leuchtet fünf Sekunden | mit dem Heimnetz verbunden |
| blinkt schnell | Störung am Bus, der Sender bleibt aus |
| aus | normaler Betrieb oder kein Strom |

**M5Stack Core2** mit COMMU-Modul: Mit dem Modul im Originalzustand kann die Bridge nur mithören. Lass
den Sender dann ausgeschaltet, denn die Bridge erkennt den Umbau nicht von selbst. Zum Abfragen muss am SP3485 der Pin 4 (DI) vom Lötpad getrennt und mit GPIO 19
verbunden sein. Der Bildschirm bleibt dunkel.

Dazu kommen ein USB-Netzteil und eine kurze zweiadrige Leitung mit Masse. Die Bridge sitzt direkt am Kessel und
braucht dort eine Steckdose und WLAN mit 2,4 GHz. Prüfe beides vorher.

## Sicherheit

- **Im Kessel und in der Regelung liegt Netzspannung.** Arbeiten dort gehören in die Hand einer
  Elektrofachkraft oder des Heizungsbauers. Heizung und Bridge sind beim Anschließen stromlos.
- **Die Bridge hängt am Bus der Regelung.** Bleibt ein Sender hängen, kann er den Bus blockieren und die
  Heizung auf Störung bringen. Schalte den Sender das erste Mal nur ein, wenn du danebenstehst, und nicht an einem
  Frosttag. Läuft die Heizung damit normal, bleibt er am ESP32-Board eingeschaltet.
- **Der M5Stack Core2 ist nur zum Ausprobieren gedacht.** Ihm fehlt die Zeitabschaltung. Schalte den Sender wieder
  aus, bevor du gehst.
- **Im Zweifel abziehen.** Wenn die Heizung eine Störung meldet, nimm die Bridge vom Bus und starte die
  Heizung neu.
- **Garantie:** Umbauten durch nicht autorisierte Firmen können die Garantie kosten. Kläre das vorher mit
  Windhager oder dem Heizungsbauer.
- **Nur im Heimnetz:** Die Bridge überträgt unverschlüsselt. Gib sie nicht im Router nach außen frei.

## Anschließen

Spiele zuerst die [Firmware](./) auf und bringe die Bridge ins WLAN. Erst danach kommt sie an die Heizung.

1. Schalte die Heizung stromlos und ziehe das Netzteil der Bridge.
2. Suche im Anschlussplan des Kessels die Klemmen des LON-Busses. Verbinde **A mit LON+**, **B mit LON−** und
   die Masse der Bridge mit der Masse des Busses. Daneben liegt oft eine Klemme mit 12 V, sie bleibt frei. Ohne
   Anschlussplan frag den Heizungsbauer, statt zu probieren.
3. Halte die Leitung kürzer als 30 cm. Auf dem RS-485-Baustein darf kein Abschlusswiderstand mit 120 Ω sitzen,
   denn der Bus hat meist schon zwei. Auch ein Widerstand von DE nach Plus muss weg.
4. Versorge die Bridge aus einem USB-Netzteil, weder aus den 12 V des Busses noch von einem Computer.
5. Schalte die Heizung ein und sieh nach, ob sie ohne Störung startet.

Öffne dann die Seite der Bridge. Unter „Zustand“ muss „Empfangen“ hochzählen. Der Sender ist ab Werk aus,
bis dahin hört die Bridge nur zu. Zählt „Empfangen“ und läuft die Heizung normal, schalte den Sender ein. Beim
ersten Mal hört die Bridge noch zehn Minuten mit, bevor sie fragt. Danach zeigt „Suchen“ unter
„Geräte am Bus“, wer antwortet.

## Mit Home Assistant koppeln

Vorher muss zweierlei stimmen: HeatNexus ist in Home Assistant [installiert](../#installation), und „Suchen“ auf der
Seite der Bridge hat mindestens ein Gerät gefunden. Dafür ist der Sender eingeschaltet.

Home Assistant findet die Bridge dann von selbst. Unter *Einstellungen → Geräte & Dienste* steht sie als
„LON-Bridge“ bei den entdeckten Geräten. Klicke auf *Hinzufügen* und gib ihr Passwort ein.

Erscheint sie dort nicht, füge die Integration HeatNexus von Hand hinzu. Als IP-Adresse gilt die Adresse der
Bridge, als Passwort ihr Passwort.

## Was liegt wo?

Die Bridge speichert nur, was sie selbst braucht. Alles andere liegt in Home Assistant und ist in dessen Backup
enthalten.

| Was | Seite der Bridge | HeatNexus | Backup von Home Assistant |
|---|---|---|---|
| WLAN | ändern | – | – |
| Passwort der Bridge | ändern | gespeichert | enthalten |
| Sender | ein- und ausschalten | – | – |
| Firmware | einspielen | herunterladen | – |
| Namen, Räume und Verlauf der Werte | – | ändern | enthalten |
| Datei für die Fehlersuche | „Diagnose laden“ | „Diagnose herunterladen“ am Eintrag | – |

Die Seite der Bridge öffnest du in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“.

**Passwort ändern:** Das neue Passwort gilt für die Seite der Bridge, ihr eigenes WLAN und HeatNexus. Home Assistant
meldet danach, dass die Anmeldung nicht mehr stimmt. Gib es dort ebenfalls ein.

**Sichern und Wiederherstellen:** „Sichern“ legt die Einstellungen der Bridge in einer Datei ab. Ohne Passwörter
übernimmt eine Bridge daraus nur, ob der Sender eingeschaltet war. Mit dem Haken „Mit Passwörtern, für ein
Ersatzgerät“ kommen WLAN und Passwort dazu, verschlüsselt mit dem jetzigen Passwort der Bridge. Notiere dieses
Passwort, denn „Wiederherstellen“ fragt danach.

Fehlt die Datei oder das Passwort dazu, richtest du die Ersatz-Bridge neu ein und koppelst sie wieder. Die Entitäten
in Home Assistant bleiben dieselben.

## Aktualisieren

Öffne in HeatNexus oben rechts im Menü *Einstellungen* und schalte „LON-Bridge“ ein. Dort lädst du die
Firmware für dein Board herunter. Auf der Seite der Bridge spielst du die Datei mit „Firmware einspielen“ auf.
WLAN, Passwort und Kopplung bleiben dabei erhalten.

Sobald die erste Firmware veröffentlicht ist, zeigt Home Assistant eine neuere Fassung unter „Firmware“ am Gerät der
Bridge an. Aufgespielt wird sie immer über die Seite der Bridge.

Lass die Bridge danach zwei Minuten am Strom. So lange prüft sie die neue Firmware und kehrt von selbst zur
vorigen zurück, wenn etwas nicht stimmt.

## Zurücksetzen

„Zurücksetzen“ auf der Seite der Bridge löscht alle Einstellungen, auch WLAN und Passwort. Am ESP32-Board geht das auch mit der Taste
BOOT, wenn du sie zehn Sekunden gedrückt hältst. Danach gibt die Bridge ein neues Passwort am USB-Anschluss aus,
und du richtest sie neu ein. HeatNexus braucht dann das neue Passwort.

## Fehlersuche

**Installation und WLAN**

| Was du siehst | Was hilft |
|---|---|
| Der Browser zeigt bei der Installation keinen Anschluss | Anderes USB-Kabel nehmen, das Daten überträgt. Unter Windows und macOS fehlt manchmal der Treiber für den USB-Baustein (CP210x oder CH34x). |
| Die Installation bleibt bei „Preparing“ oder „Connecting“ stehen | Taste BOOT am Board gedrückt halten und noch einmal starten. |
| Das WLAN der Bridge fehlt | Die Bridge ist schon im Heimnetz. Nach drei Minuten ohne Verbindung öffnet sie ihr eigenes WLAN wieder. |
| „… wurde nicht gefunden“ | Die Bridge braucht WLAN mit 2,4 GHz. Im Router einschalten oder die Bridge näher heranrücken. |
| „Keine Verbindung mit …“ | WLAN-Passwort noch einmal eingeben, auf Groß- und Kleinschreibung achten. |
| `heatnexus-lon-….local` lässt sich nicht öffnen | Die Adresse der Bridge im Router nachsehen und damit öffnen. |
| „Die Stromversorgung war zu schwach“ | Anderes Netzteil oder kürzeres USB-Kabel nehmen. |

**Am LON-Bus**

| Was du siehst | Was hilft |
|---|---|
| „Am Bus ist nichts zu hören“ | Anschluss von A, B und Masse prüfen. A und B können vertauscht sein. |
| „Der LON-Bus läuft mit 78 kbit/s“ | An diesem Bus hört die Bridge nur mit. Werte liest sie dort nicht. |
| „Ein anderes Gerät benutzt die Nummer der Bridge“ | Am Bus hängt ein Gerät mit der Nummer 127. Der Sender bleibt aus, damit sich beide nicht stören. |
| „Beim Senden trat ein Fehler auf“ | Stromlos machen, Verdrahtung und Baustein prüfen, dann den Sender wieder einschalten. |
| „Suchen“ lässt sich nicht anklicken | Der Sender ist aus oder hört noch mit. Die Zeit steht unter „Sender“. |
| Es kommt etwas an, aber „Suchen“ findet kein Gerät | Der Kessel antwortet nicht, oder die Fragen der Bridge erreichen den Bus nicht. Verdrahtung des Senders prüfen. Hilft das nicht, melde dich in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) mit Kesseltyp und der Datei aus „Diagnose laden“. Passwörter und Seriennummern stehen darin nicht. |

**In Home Assistant**

| Was du siehst | Was hilft |
|---|---|
| Die Bridge fehlt bei den entdeckten Geräten | HeatNexus muss installiert sein, und Bridge und Home Assistant müssen im selben Netz liegen. Sonst von Hand hinzufügen. |
| Das Passwort wird abgelehnt | Es steht beim Start am USB-Anschluss, siehe [Name und Passwort notieren](./#name-und-passwort-notieren). |
| Der Sender ist ausgeschaltet oder wartet | Auf der Seite der Bridge einschalten. Beim ersten Mal hört sie zehn Minuten mit, nach einem Neustart eine Minute. |

</section>
