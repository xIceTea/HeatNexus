---
titel: Einstellungen und Sicherung der LON-Bridge
beschreibung: Was die LON-Bridge speichert, Sicherung, Aktualisieren und Zurücksetzen.
lonbridge: true
kennung: einstellungen
lang: de
---

# Einstellungen und Sicherung

Die Bridge speichert nur, was sie selbst braucht.

| Was | Seite der Bridge | HeatNexus | Backup von Home Assistant |
|---|---|---|---|
| WLAN | ändern | – | – |
| Passwort der Bridge | ändern | gespeichert | enthalten |
| Sender | ein- und ausschalten | – | – |
| Firmware | einspielen | herunterladen | – |
| Namen, Räume und Verlauf der Werte | – | ändern | enthalten |
| Datei für die Fehlersuche | „Diagnose laden“ | „Diagnose herunterladen“ am Eintrag | – |

Die Seite der Bridge öffnest du in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“.

### Passwort ändern

Das neue Passwort gilt für die Seite der Bridge, ihr eigenes WLAN und HeatNexus. Home Assistant
meldet danach, dass die Anmeldung nicht mehr stimmt. Gib es dort ebenfalls ein.

### Sichern und Wiederherstellen

„Sichern“ legt die Einstellungen der Bridge in einer Datei ab. Ohne Passwörter
übernimmt eine Bridge daraus nur, ob der Sender eingeschaltet war. Mit dem Haken „Mit Passwörtern, für ein
Ersatzgerät“ kommen WLAN und Passwort dazu, verschlüsselt mit dem jetzigen Passwort der Bridge. Notiere dieses
Passwort, denn „Wiederherstellen“ fragt danach.

Fehlt die Datei oder das Passwort dazu, richtest du die Ersatz-Bridge neu ein und koppelst sie wieder. Die Entitäten
in Home Assistant bleiben dieselben.

## Aktualisieren

Gibt es eine neuere Firmware, steht sie in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“. Lade sie dort herunter
und spiele die Datei auf der Seite der Bridge mit „Firmware einspielen“ auf. WLAN, Passwort und Kopplung bleiben
erhalten.

Lass die Bridge danach zwei Minuten am Strom. So lange prüft sie die neue Firmware und kehrt von selbst zur
vorigen zurück, wenn etwas nicht stimmt.

## Zurücksetzen

„Zurücksetzen“ auf der Seite der Bridge löscht alle Einstellungen, auch WLAN und Passwort. Am ESP32-Board geht das auch mit der Taste
BOOT, wenn du sie zehn Sekunden gedrückt hältst. Danach hat die Bridge ein neues Passwort,
und du richtest sie neu ein. HeatNexus braucht dann das neue Passwort.
