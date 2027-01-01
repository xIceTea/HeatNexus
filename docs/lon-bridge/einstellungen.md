---
titel: Einstellungen und Sicherung der LON-Bridge
beschreibung: Was die LON-Bridge speichert, Sicherung, Aktualisieren und Zurücksetzen.
lonbridge: true
kennung: einstellungen
lang: de
---

# Einstellungen und Sicherung

Die Seite der Bridge öffnest du in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“.

| Was | Wo änderst du es | In Backups von Home Assistant |
|---|---|---|
| WLAN der Bridge | Seite der Bridge | nein |
| Passwort der Bridge | Seite der Bridge, danach Home Assistant | ja |
| Sender | Seite der Bridge | nein |
| Namen, Räume und Verlauf der Werte | Home Assistant | ja |

## WLAN ändern
{: #wlan-aendern}

Ist das alte WLAN noch da, wählst du auf der Seite der Bridge unter „WLAN“ das neue aus. Ist es schon weg, öffnet die Bridge nach
drei Minuten ihr eigenes WLAN. Darüber trägst du das neue ein, siehe [WLAN ohne USB](firmware-und-wlan#wlan-ohne-usb).

Bleibt die Bridge danach in Home Assistant getrennt, wähle dort am Eintrag von HeatNexus *Neu konfigurieren* und gib ihre
neue Adresse ein.

## Passwort ändern
{: #passwort-aendern}

Das neue Passwort gilt für die Seite der Bridge, ihr eigenes WLAN und HeatNexus. Home Assistant
meldet danach, dass die Anmeldung nicht mehr stimmt. Gib es dort ebenfalls ein.

## Sichern und Bridge ersetzen
{: #sichern-und-bridge-ersetzen}

„Sichern“ legt die Einstellungen der Bridge in einer Datei ab. Ohne Passwörter
übernimmt eine Bridge daraus nur, ob der Sender eingeschaltet war. Mit dem Haken „Passwörter
mit sichern“ kommen WLAN und Passwort dazu, verschlüsselt mit dem jetzigen Passwort der Bridge. Notiere dieses
Passwort, denn „Wiederherstellen“ fragt danach.

So ersetzt du eine Bridge:

1. Lass die alte Bridge von der Fachkraft abklemmen.
2. [Spiele die Firmware](firmware-und-wlan) auf das neue Board auf, richte das WLAN ein und melde dich auf seiner Seite an.
3. Lade dort die Datei mit „Wiederherstellen“. Enthält sie Passwörter, gilt danach wieder das alte Passwort.
4. Lass die neue Bridge wie beim ersten Mal [anschließen](anschluss). War der Sender der alten eingeschaltet, beginnt die
   neue nach dem Mithören von selbst zu senden. Bleib deshalb dabei.
5. Wähle in Home Assistant am Eintrag von HeatNexus *Neu konfigurieren* und gib Adresse und Passwort der neuen Bridge ein.
   Die Entitäten bleiben dieselben.

Ohne Datei lässt du Schritt 3 aus. Dann gilt das Passwort, das die Installation angezeigt hat.

## Aktualisieren

Gibt es eine neuere Firmware, steht sie in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“. Lade sie dort herunter
und spiele die Datei auf der Seite der Bridge unter „Firmware“ mit „Datei auswählen“ auf. WLAN, Passwort und Kopplung bleiben
erhalten.

Lass die Bridge danach zwei Minuten am Strom. So lange prüft sie die neue Firmware und kehrt von selbst zur
vorigen zurück, wenn etwas nicht stimmt.

## Zurücksetzen
{: #zuruecksetzen}

„Zurücksetzen“ auf der Seite der Bridge löscht alle Einstellungen, auch WLAN und Passwort. Am ESP32-Board geht das auch mit
der Taste BOOT, wenn du sie zehn Sekunden gedrückt hältst und das Board schon ausgewählt ist. Danach richtest du die
Bridge neu ein.

Das neue Passwort zeigt die Bridge nur über USB im Fenster der Installation. Lass sie deshalb vor dem Zurücksetzen von der
Fachkraft abklemmen. Gib das neue Passwort danach auch in HeatNexus ein.
