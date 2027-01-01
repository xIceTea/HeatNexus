---
titel: Fehlersuche zur LON-Bridge
beschreibung: Hilfe zu Installation, WLAN, LON-Bus und Home Assistant.
lonbridge: true
kennung: fehlersuche
sprache: de
---

# Fehlersuche

## Installation und WLAN

| Was du siehst | Was hilft |
|---|---|
| „Nicht erreichbar“, nachdem „Fehler beim Senden“ dort stand | Netzteil der Bridge gezogen lassen, bis die Verdrahtung geprüft ist. |
| HeatNexus zeigt „Nicht erreichbar“ | Prüfen, ob das Netzteil der Bridge steckt und das WLAN läuft. Hat die Bridge eine neue Adresse, in Home Assistant bei HeatNexus „Neu konfigurieren“ wählen. |
| Die Bridge bleibt „Nicht erreichbar“ | Netzteil kurz ziehen, wieder einstecken und einige Minuten warten. Ist die Bridge danach weder im Router noch als eigenes WLAN zu sehen, ein anderes Netzteil nehmen. Hilft das nicht, die [Bridge ersetzen](einstellungen#sichern-und-bridge-ersetzen). |
| Der Browser zeigt bei der Installation keinen Anschluss | Anderes USB-Kabel nehmen, das Daten überträgt. Unter Windows und macOS fehlt manchmal der Treiber für den USB-Baustein (CP210x oder CH34x). |
| Die Installation bleibt bei „Preparing“ oder „Connecting“ stehen | Taste BOOT am Board gedrückt halten und noch einmal starten. |
| „Unable to connect“ im Fenster der Installation | WLAN-Passwort prüfen. Das WLAN muss mit 2,4 GHz laufen. Hilft das nicht, nennt die Seite der Bridge den genauen Grund, siehe [WLAN ohne USB](firmware-und-wlan#wlan-ohne-usb). |
| Das WLAN der Bridge fehlt | Die Bridge ist schon im Heimnetz. Nach drei Minuten ohne Verbindung öffnet sie ihr eigenes WLAN wieder. |
| „… wurde nicht gefunden“ | Die Bridge braucht WLAN mit 2,4 GHz. Im Router einschalten oder die Bridge näher heranrücken. |
| „Die Anmeldung bei … ist fehlgeschlagen“ | WLAN-Passwort noch einmal eingeben, auf Groß- und Kleinschreibung achten. |
| `heatnexus-lon-….local` lässt sich nicht öffnen | Die Adresse der Bridge im Router nachsehen und damit öffnen. |
| „Stromversorgung zu schwach“ | Anderes Netzteil oder kürzeres USB-Kabel nehmen. |

## Am LON-Bus

An die Klemmen im Kessel darf nur eine Fachkraft, und die Heizung ist dabei stromlos.

| Was du siehst | Was hilft |
|---|---|
| Der Sender ist ausgeschaltet oder wartet | Auf der Seite der Bridge einschalten. Beim ersten Mal hört sie zehn Minuten mit, nach einem Neustart eine Minute. |
| „Kein Empfang am LON-Bus“, oder nach dem Anschließen steht weiter „Bridge anschließen“ da | Prüfen, ob die Heizung Strom hat. Dann den Anschluss von A, B und Masse prüfen lassen. |
| „Empfang gestört“ | Die Bridge empfängt nur unlesbare Daten. Den Anschluss von A, B und Masse prüfen lassen. |
| „LON-Bus wird nicht unterstützt“ | Der Bus läuft mit 78 kbit/s. Die Bridge kann dort nur mithören, und daran lässt sich nichts einstellen. |
| „Busadresse doppelt vergeben“ | Ein anderes Gerät am LON-Bus benutzt dieselbe Adresse. Eine zweite Bridge von der Fachkraft abklemmen lassen, dann den Sender einschalten. Gibt es keine zweite, den Sender ausgeschaltet lassen und in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) nachfragen. Geräte der Heizung bleiben angeschlossen. |
| „Fehler beim Senden“ | Netzteil der Bridge ziehen, Verdrahtung und Baustein prüfen lassen, dann den Sender wieder einschalten. |
| „Suchen“ fehlt | Der Sender ist aus oder hört noch mit. Die Zeit steht unter „Sender“. |
| „Keine Geräte gefunden“ | Der Kessel antwortet nicht, oder die Fragen der Bridge erreichen den Bus nicht. Verdrahtung des Senders prüfen lassen. Hilft das nicht, melde dich in den [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) mit Kesseltyp und der Datei aus „Diagnose herunterladen“. Passwörter und Seriennummern stehen darin nicht. |

## In Home Assistant

| Was du siehst | Was hilft |
|---|---|
| Die Bridge fehlt bei den entdeckten Geräten | HeatNexus muss installiert sein, und Bridge und Home Assistant müssen im selben Netz liegen. Sonst von Hand hinzufügen. |
| Das Passwort wird abgelehnt | Gemeint ist das Passwort der Bridge, nicht das des WLANs. Nach einer Änderung gilt das neue, nach dem Wiederherstellen einer Sicherung mit Passwörtern das alte. Ist es verloren, zeigt die Bridge es über USB im Fenster der Installation, siehe [Passwort](firmware-und-wlan#passwort). Vorher muss die Fachkraft sie vom Kessel abklemmen. |
| „HeatNexus ist nicht verbunden“ | Läuft Home Assistant, und hat HeatNexus das aktuelle Passwort der Bridge? |

## Leuchtdiode am Board

An GPIO 2 zeigt eine Leuchtdiode, was die Bridge tut. Manche ESP32-Boards haben dort schon eine, das ESP32-DevKitC und der
M5Stack Core2 nicht. Am ESP32-Board lässt sie sich mit einem Widerstand von 1 kΩ nach GND nachrüsten.

| Leuchtdiode | Bedeutung |
|---|---|
| blinkt einmal je Sekunde | eigenes WLAN offen, nicht mit dem Heimnetz verbunden |
| leuchtet fünf Sekunden | mit dem Heimnetz verbunden |
| blinkt schnell | Störung am Bus, der Sender bleibt aus |
| aus | normaler Betrieb, Board noch nicht ausgewählt oder kein Strom |
