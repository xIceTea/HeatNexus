---
titel: LON-Bridge in Home Assistant
beschreibung: LON-Bridge mit HeatNexus koppeln.
lonbridge: true
kennung: home-assistant
lang: de
---

# Home Assistant

Der Sender ist eingeschaltet, und „Suchen“ auf der Seite der Bridge hat mindestens ein Gerät gefunden.

1. Öffne in Home Assistant *Einstellungen → Geräte & Dienste*. Die Bridge steht als „LON-Bridge“ bei den entdeckten
   Geräten.
2. Klicke auf *Hinzufügen* und gib ihr Passwort ein.

Danach liest HeatNexus den Kessel ein. In den *Einstellungen* des HeatNexus-Panels steht die Bridge solange auf „Wird
eingelesen“, danach auf „Verbunden“, und die Werte erscheinen im Panel.

## Sicherung

Lege jetzt auf der Seite der Bridge eine [Sicherung](einstellungen#sichern-und-bridge-ersetzen) mit Passwörtern an. Geht die
Bridge kaputt, übernimmt ein Ersatzgerät daraus WLAN und Passwort.

## Die Bridge erscheint nicht

Füge die Integration HeatNexus von Hand hinzu. Als IP-Adresse gilt die Adresse der
Bridge. Sie steht im Router unter `heatnexus-lon-…`. Als Passwort gilt das Passwort der Bridge.
