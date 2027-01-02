---
titel: LON-Bridge in Home Assistant
beschreibung: LON-Bridge mit HeatNexus koppeln.
lonbridge: true
kennung: home-assistant
sprache: de
---

# Home Assistant

Fang hier erst an, wenn auf der Seite der Bridge der Schritt „Heizung“ abgehakt ist. Sonst fehlt noch
[Sender einschalten](anschluss#sender-einschalten).

1. Öffne in Home Assistant *Einstellungen → Geräte & Dienste*. Die Bridge steht als „LON-Bridge“ bei den entdeckten
   Geräten.
2. Klicke auf *Hinzufügen* und gib ihr Passwort ein.
3. Gib der Steuerung einen Namen, etwa „Keller“, und schließe die Einrichtung ab.

Danach liest HeatNexus den Kessel ein. In den *Einstellungen* des HeatNexus-Panels steht die Bridge solange auf „Wird
eingelesen“, danach auf „Verbunden“, und die Werte erscheinen im Panel.

## Sicherung

Lege jetzt auf der Seite der Bridge eine [Sicherung](einstellungen#sichern-und-bridge-ersetzen) mit Passwörtern an. Geht die
Bridge kaputt, übernimmt ein Ersatzgerät daraus WLAN und Passwort. Notiere das jetzige Passwort zur Datei, denn das
Ersatzgerät fragt danach. Ändert sich WLAN oder Passwort, lege eine neue Sicherung an.

## Die Bridge erscheint nicht

Füge die Integration HeatNexus von Hand hinzu. Als IP-Adresse gilt die Adresse der
Bridge. Sie steht im Router unter `heatnexus-lon-…`. Als Passwort gilt das Passwort der Bridge.
