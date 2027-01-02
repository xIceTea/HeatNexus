---
titel: Fehlersuche zur LON-Bridge
beschreibung: Hilfe zu Installation, WLAN, LON-Bus und Home Assistant.
lonbridge: true
kennung: fehlersuche
sprache: de
---

# Fehlersuche

> **Die Heizung meldet eine Störung?** Zieh das Netzteil der Bridge und danach ihr LON-Kabel. Schalte den Kessel nicht
> stromlos, solange er brennt.

## Installation und WLAN

| Was du siehst | Was hilft |
|---|---|
| „Nicht erreichbar“, nachdem „Fehler beim Senden“ dort stand | Zieh Netzteil und LON-Kabel der Bridge ab und [miss die Verdrahtung nach](bridge#verdrahtung-messen), bevor du sie wieder einsteckst. |
| HeatNexus zeigt „Nicht erreichbar“ | Prüfe, ob das Netzteil der Bridge steckt und das WLAN läuft. Nach einem Wechsel des Routers hat sie oft eine neue Adresse, siehe [WLAN ändern](einstellungen#wlan-aendern). |
| Die Bridge bleibt „Nicht erreichbar“ | Zieh das Netzteil kurz, steck es wieder ein und warte einige Minuten. Siehst du danach das eigene WLAN der Bridge, trage dein WLAN [darüber neu ein](firmware-und-wlan#wlan-ohne-usb). Ist sie nirgends zu sehen, auch nicht im Router, nimm ein anderes Netzteil. Bleibt sie verschwunden, [ersetze die Bridge](einstellungen#sichern-und-bridge-ersetzen). |
| Der Browser zeigt bei der Installation keinen Anschluss | Nimm ein anderes USB-Kabel, das auch Daten überträgt. Unter Windows und macOS fehlt manchmal der Treiber für den USB-Baustein (CP210x oder CH34x). |
| Das Fenster bleibt bei „Connecting“ stehen | Schließe das Fenster, steck das USB-Kabel neu ein und starte noch einmal. |
| Die Installation bleibt bei „Preparing installation“ stehen | Starte noch einmal und drücke die Taste BOOT am Board erst beim Klick auf „Install“. Lass sie los, sobald es weitergeht. Zehn Sekunden BOOT löschen sonst die Einstellungen einer Bridge, die schon läuft. |
| „Unable to connect“ im Fenster der Installation | Prüfe das WLAN-Passwort. Das WLAN muss mit 2,4 GHz laufen. Klappt es nicht, klicke auf **Skip** oder **Back**. Das Fenster zeigt dann Name und Passwort der Bridge. Damit kommst du über [ihr eigenes WLAN](firmware-und-wlan#wlan-ohne-usb) auf ihre Seite, die den genauen Grund nennt. |
| Nach einem Update steht die alte Version da | Die Bridge hat das Update zurückgenommen. Lade die Datei neu herunter und versuche es noch einmal. Klappt es wieder nicht, frag in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) nach. |
| Das WLAN der Bridge fehlt | Meist ist die Bridge schon im Heimnetz. Sonst öffnet sie ihr WLAN nach drei Minuten ohne Verbindung. |
| „… wurde nicht gefunden“ | Die Bridge braucht WLAN mit 2,4 GHz. Schalte es im Router ein oder stell die Bridge näher an den Router. |
| „Die Anmeldung bei … ist fehlgeschlagen“ | Gib das WLAN-Passwort noch einmal ein und achte auf Groß- und Kleinschreibung. |
| `heatnexus-lon-….local` lässt sich nicht öffnen | Sieh im Router nach der Adresse der Bridge und öffne sie damit. |
| „Die Stromversorgung ist zu schwach“ | Nimm ein anderes Netzteil oder ein kürzeres USB-Kabel. |
{: .faelle}

## Am LON-Bus

Für Arbeiten an den Klemmen gelten die Hinweise zur [Sicherheit](anschluss#sicherheit).

| Was du siehst | Was hilft |
|---|---|
| „Sender ausgeschaltet“ | Schalte ihn auf der Seite der Bridge ein, siehe [Sender einschalten](anschluss#sender-einschalten). Beim M5Stack Core2 ist das nach jedem Neustart nötig. |
| „Sender startet“ | Warte ab. Beim ersten Mal hört die Bridge zehn Minuten mit, nach einem Neustart eine Minute. |
| „Kein Empfang am LON-Bus“, oder nach dem Anschließen steht weiter „Bridge anschließen“ da | Prüfe, ob die Heizung Strom hat. Sieh dann auf der Seite der Bridge unter „Board ändern“ nach, ob das richtige Board ausgewählt ist. Stellst du es um, schalte danach den Sender wieder ein. Liegt es daran nicht, zieh Netzteil und LON-Kabel der Bridge ab und [miss die Verdrahtung nach](bridge#verdrahtung-messen). Ist sie richtig, prüfe die [Adern an den Klemmen](anschluss#anschliessen), bei ausgeschaltetem Kessel wie in Schritt 1 und 2. Stimmen auch die, [frag nach](#nachfragen). |
| „Empfang gestört“ | Die Bridge empfängt nur unlesbare Daten. Zieh Netzteil und LON-Kabel der Bridge ab und [miss die Verdrahtung nach](bridge#verdrahtung-messen). Ist sie richtig, prüfe die [Adern an den Klemmen](anschluss#anschliessen), bei ausgeschaltetem Kessel wie in Schritt 1 und 2. Stimmen auch die, [frag nach](#nachfragen). |
| „LON-Bus wird nicht unterstützt“ | Der Bus läuft mit 78 kbit/s. Die Bridge kann dort nur mithören, und daran lässt sich nichts einstellen. Du kannst sie [entfernen](einstellungen#bridge-entfernen). |
| „Busadresse doppelt vergeben“ | Ein anderes Gerät am LON-Bus benutzt dieselbe Adresse. Sind zwei Bridges angeschlossen, zieh bei einer zuerst das Netzteil und dann das LON-Kabel ab. Schalte an der anderen den Sender [wie beim ersten Mal](anschluss#sender-einschalten) ein. Hast du nur eine, lass den Sender ausgeschaltet und [frag nach](#nachfragen). Geräte der Heizung bleiben angeschlossen. |
| „Fehler beim Senden“ | Zieh Netzteil und LON-Kabel der Bridge ab und [miss die Verdrahtung nach](bridge#verdrahtung-messen). Stimmt sie, tausche den RS-485-Baustein. Steck danach zuerst das LON-Kabel und dann das Netzteil wieder ein und schalte den Sender [wie beim ersten Mal](anschluss#sender-einschalten) ein. |
| „Suchen“ fehlt | Der Sender ist aus oder hört noch mit. Die Zeit steht unter „Heizung“ oder „Sender“. |
| „Keine Geräte gefunden“ | Prüfe, ob die Heizung eingeschaltet ist, und wähle auf der Seite der Bridge „Suchen“. Findet sie wieder nichts, zieh Netzteil und LON-Kabel ab und [miss die Verdrahtung nach](bridge#verdrahtung-messen). Ist sie richtig, [frag nach](#nachfragen). |
{: .faelle}

### Nachfragen
{: #nachfragen}

Schreib in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions), welchen Kessel du hast und was die Bridge
anzeigt. Hänge die Datei aus „Diagnose herunterladen“ von der Seite der Bridge an. Passwörter und Seriennummern stehen darin
nicht.

## In Home Assistant

| Was du siehst | Was hilft |
|---|---|
| Die Bridge fehlt bei den entdeckten Geräten | HeatNexus muss installiert sein, und Bridge und Home Assistant müssen im selben Netz liegen. Du kannst die Bridge auch [von Hand hinzufügen](home-assistant#die-bridge-erscheint-nicht). |
| Das Passwort wird abgelehnt | Gemeint ist das Passwort der Bridge, nicht das des WLANs. Nach einer Änderung gilt das neue, nach dem Wiederherstellen einer Sicherung mit Passwörtern das alte. |
| Du hast das Passwort der Bridge vergessen | Die Bridge zeigt es über USB wieder an, siehe [Passwort vergessen](firmware-und-wlan#passwort-vergessen). |
| „Neu konfigurieren“ oder ein neues Passwort wird nicht angenommen | HeatNexus sucht dabei nach den Geräten am Bus. Dafür muss der Sender eingeschaltet sein und das Mithören beendet haben. |
| „HeatNexus ist nicht verbunden“ | Prüfe, ob Home Assistant läuft und HeatNexus das aktuelle Passwort der Bridge hat. |
{: .faelle}

## Leuchtdiode am Board

An GPIO 2 zeigt eine Leuchtdiode, was die Bridge tut. Manche ESP32-Boards haben dort schon eine, das ESP32-DevKitC und der
M5Stack Core2 nicht. Am ESP32-Board lässt sie sich mit einem Widerstand von 1 kΩ nach GND nachrüsten.

| Leuchtdiode | Bedeutung |
|---|---|
| blinkt einmal je Sekunde | eigenes WLAN offen, nicht mit dem Heimnetz verbunden |
| leuchtet fünf Sekunden | mit dem Heimnetz verbunden |
| blinkt schnell | Störung am Bus, der Sender bleibt aus |
| aus | normaler Betrieb, Board noch nicht ausgewählt oder kein Strom |
