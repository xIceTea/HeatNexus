---
titel: Fehlersuche zur LON-Bridge
beschreibung: Hilfe zu Installation, WLAN, LON-Bus und Home Assistant.
lonbridge: true
kennung: fehlersuche
sprache: de
---

# Fehlersuche

> **Die Heizung meldet eine Störung?** Ziehe das Netzteil der Bridge. Läuft ein M5Stack Core2 mit Akku weiter, halte seine
> linke Taste gedrückt, bis er ausgeht. Geh dann nach der Bedienungsanleitung des Kessels vor. Schalte ihn nicht stromlos,
> solange er brennt. Bleibt die Störung, muss die Fachkraft die Bridge vom Bus nehmen.

## Installation und WLAN

| Was du siehst | Was hilft |
|---|---|
| „Nicht erreichbar“, nachdem „Fehler beim Senden“ dort stand | Netzteil der Bridge gezogen lassen, bis die Verdrahtung geprüft ist. |
| HeatNexus zeigt „Nicht erreichbar“ | Prüfen, ob das Netzteil der Bridge steckt und das WLAN läuft. Nach einem Wechsel des Routers hat sie oft eine neue Adresse, siehe [WLAN ändern](einstellungen#wlan-aendern). |
| Die Bridge bleibt „Nicht erreichbar“ | Netzteil kurz ziehen, wieder einstecken und einige Minuten warten. Ist die Bridge danach weder im Router noch als eigenes WLAN zu sehen, ein anderes Netzteil nehmen. Siehst du ihr eigenes WLAN, trage dein WLAN [darüber neu ein](firmware-und-wlan#wlan-ohne-usb). Hilft beides nicht, die [Bridge ersetzen](einstellungen#sichern-und-bridge-ersetzen). |
| Der Browser zeigt bei der Installation keinen Anschluss | Anderes USB-Kabel nehmen, das Daten überträgt. Unter Windows und macOS fehlt manchmal der Treiber für den USB-Baustein (CP210x oder CH34x). |
| Das Fenster bleibt bei „Connecting“ stehen | Fenster schließen, USB-Kabel neu einstecken und noch einmal starten. |
| Die Installation bleibt bei „Preparing installation“ stehen | Noch einmal starten und die Taste BOOT am Board erst beim Klick auf „Install“ drücken. Loslassen, sobald es weitergeht. Zehn Sekunden BOOT löschen sonst die Einstellungen einer Bridge, die schon läuft. |
| „Unable to connect“ im Fenster der Installation | WLAN-Passwort prüfen. Das WLAN muss mit 2,4 GHz laufen. Hilft das nicht, nennt die Seite der Bridge den genauen Grund, siehe [WLAN ohne USB](firmware-und-wlan#wlan-ohne-usb). |
| Nach einem Update steht die alte Version da | Die Bridge hat das Update zurückgenommen. Datei neu herunterladen und noch einmal versuchen. Klappt es wieder nicht, in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) nachfragen. |
| Das WLAN der Bridge fehlt | Die Bridge ist schon im Heimnetz. Nach drei Minuten ohne Verbindung öffnet sie ihr eigenes WLAN wieder. |
| „… wurde nicht gefunden“ | Die Bridge braucht WLAN mit 2,4 GHz. Im Router einschalten oder die Bridge näher heranrücken. |
| „Die Anmeldung bei … ist fehlgeschlagen“ | WLAN-Passwort noch einmal eingeben, auf Groß- und Kleinschreibung achten. |
| `heatnexus-lon-….local` lässt sich nicht öffnen | Die Adresse der Bridge im Router nachsehen und damit öffnen. |
| „Die Stromversorgung ist zu schwach“ | Anderes Netzteil oder kürzeres USB-Kabel nehmen. |
{: .faelle}

## Am LON-Bus

An die Klemmen im Kessel darf nur eine Fachkraft, und die Heizung ist dabei stromlos.

| Was du siehst | Was hilft |
|---|---|
| „Sender ausgeschaltet“ | Auf der Seite der Bridge einschalten, siehe [Sender einschalten](anschluss#sender-einschalten). |
| „Sender startet“ | Warten. Beim ersten Mal hört die Bridge zehn Minuten mit, nach einem Neustart eine Minute. |
| „Kein Empfang am LON-Bus“, oder nach dem Anschließen steht weiter „Bridge anschließen“ da | Prüfen, ob die Heizung Strom hat. Auf der Seite der Bridge mit „Board ändern“ nachsehen, ob das richtige Board ausgewählt ist. Wer es umstellt, muss den Sender danach wieder einschalten. Dann den Anschluss von A, B und Masse prüfen lassen. Stimmt er, [nachfragen](#nachfragen). |
| „Empfang gestört“ | Die Bridge empfängt nur unlesbare Daten. Den Anschluss von A, B und Masse prüfen lassen. Stimmt er, [nachfragen](#nachfragen). |
| „LON-Bus wird nicht unterstützt“ | Der Bus läuft mit 78 kbit/s. Die Bridge kann dort nur mithören, und daran lässt sich nichts einstellen. Du kannst sie [entfernen](einstellungen#bridge-entfernen). |
| „Busadresse doppelt vergeben“ | Ein anderes Gerät am LON-Bus benutzt dieselbe Adresse. Eine zweite Bridge von der Fachkraft abklemmen lassen, dann den Sender [wie beim ersten Mal](anschluss#sender-einschalten) einschalten. Gibt es keine zweite, den Sender ausgeschaltet lassen und in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) nachfragen. Geräte der Heizung bleiben angeschlossen. |
| „Fehler beim Senden“ | Netzteil der Bridge ziehen, Verdrahtung und Baustein prüfen lassen. Danach den Sender [wie beim ersten Mal](anschluss#sender-einschalten) einschalten und am Kessel bleiben. |
| „Suchen“ fehlt | Der Sender ist aus oder hört noch mit. Die Zeit steht unter „Sender“. |
| „Keine Geräte gefunden“ | Prüfen, ob die Heizung eingeschaltet ist, dann auf der Seite der Bridge „Suchen“ wählen. Findet sie wieder nichts, die Verdrahtung des Senders prüfen lassen. Hilft das nicht, [nachfragen](#nachfragen). |
{: .faelle}

### Nachfragen
{: #nachfragen}

Schreib in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions), welchen Kessel du hast und was die Bridge
anzeigt. Hänge die Datei aus „Diagnose herunterladen“ von der Seite der Bridge an. Passwörter und Seriennummern stehen darin
nicht.

## In Home Assistant

| Was du siehst | Was hilft |
|---|---|
| Die Bridge fehlt bei den entdeckten Geräten | HeatNexus muss installiert sein, und Bridge und Home Assistant müssen im selben Netz liegen. Sonst von Hand hinzufügen. |
| Das Passwort wird abgelehnt | Gemeint ist das Passwort der Bridge, nicht das des WLANs. Nach einer Änderung gilt das neue, nach dem Wiederherstellen einer Sicherung mit Passwörtern das alte. |
| Du hast das Passwort der Bridge vergessen | Die Bridge zeigt es über USB wieder an, siehe [Passwort vergessen](firmware-und-wlan#passwort-vergessen). |
| „Neu konfigurieren“ oder ein neues Passwort wird nicht angenommen | HeatNexus sucht dabei nach den Geräten am Bus. Dafür muss der Sender eingeschaltet sein und das Mithören beendet haben. |
| „HeatNexus ist nicht verbunden“ | Läuft Home Assistant, und hat HeatNexus das aktuelle Passwort der Bridge? |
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
