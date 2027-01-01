---
titel: Einstellungen und Sicherung der LON-Bridge
beschreibung: Was die LON-Bridge speichert, Sicherung, Aktualisieren und Zurücksetzen.
lonbridge: true
kennung: einstellungen
lang: de
---

# Einstellungen und Sicherung

Die Seite der Bridge öffnest du in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“.

| Was | Wo änderst du es | Im Backup von Home Assistant |
|---|---|---|
| WLAN der Bridge | Seite der Bridge | nein |
| Passwort der Bridge | Seite der Bridge, danach Home Assistant | ja |
| Sender | Seite der Bridge | nein |
| Namen, Räume und Verlauf der Werte | Home Assistant | ja |

## WLAN ändern
{: #wlan-aendern}

Ist das alte WLAN noch da, wählst du auf der Seite der Bridge unter „WLAN“ das neue aus. Ist es schon weg, öffnet die Bridge nach
drei Minuten ihr eigenes WLAN. Darüber trägst du das neue ein, siehe [WLAN ohne USB](firmware-und-wlan#wlan-ohne-usb).

## Passwort ändern
{: #passwort-aendern}

Das neue Passwort gilt für die Seite der Bridge, ihr eigenes WLAN und HeatNexus. Home Assistant
meldet danach, dass die Anmeldung nicht mehr stimmt. Gib es dort ebenfalls ein.

## Sichern und Bridge ersetzen
{: #sichern-und-bridge-ersetzen}

„Sichern“ legt die Einstellungen der Bridge in einer Datei ab. Ohne Passwörter
übernimmt eine Bridge daraus nur, ob der Sender eingeschaltet war. Mit dem Haken „Mit Passwörtern, für ein
Ersatzgerät“ kommen WLAN und Passwort dazu, verschlüsselt mit dem jetzigen Passwort der Bridge. Notiere dieses
Passwort, denn „Wiederherstellen“ fragt danach.

**Bridge ersetzen:** Spiele die Firmware auf das neue Board auf und lade die Datei dort mit „Wiederherstellen“. Fehlt die
Datei oder das Passwort dazu, richtest du die neue Bridge wie beim ersten Mal ein. Wähle danach in Home Assistant am Eintrag
von HeatNexus *Neu konfigurieren* und gib die Adresse und das Passwort der neuen Bridge ein. Die Entitäten bleiben
dieselben.

## Aktualisieren

Gibt es eine neuere Firmware, steht sie in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“. Lade sie dort herunter
und spiele die Datei auf der Seite der Bridge mit „Firmware einspielen“ auf. WLAN, Passwort und Kopplung bleiben
erhalten.

Lass die Bridge danach zwei Minuten am Strom. So lange prüft sie die neue Firmware und kehrt von selbst zur
vorigen zurück, wenn etwas nicht stimmt.

## Zurücksetzen
{: #zuruecksetzen}

„Zurücksetzen“ auf der Seite der Bridge löscht alle Einstellungen, auch WLAN und Passwort. Am ESP32-Board geht das auch mit der Taste
BOOT, wenn du sie zehn Sekunden gedrückt hältst. Danach hat die Bridge ein neues Passwort,
und du richtest sie neu ein. HeatNexus braucht dann das neue Passwort.
