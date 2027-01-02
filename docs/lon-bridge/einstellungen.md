---
titel: Einstellungen und Sicherung der LON-Bridge
beschreibung: Was die LON-Bridge speichert, Sicherung, Aktualisieren und Zurücksetzen.
lonbridge: true
kennung: einstellungen
sprache: de
---

# Einstellungen und Sicherung

Die Seite der Bridge öffnest du in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“. Melde dich mit dem
Passwort der Bridge an. Kennst du es nicht mehr, hilft [Passwort vergessen](firmware-und-wlan#passwort-vergessen).

| Was | Wo änderst du es | In Backups von Home Assistant |
|---|---|---|
| WLAN der Bridge | Seite der Bridge | nein |
| Passwort der Bridge | Seite der Bridge, danach Home Assistant | ja |
| Sender | Seite der Bridge | nein |
| Namen, Räume und Verlauf der Werte | Home Assistant | ja |

## WLAN ändern
{: #wlan-aendern}

Hat der neue Router denselben WLAN-Namen und dasselbe Passwort, verbindet sich die Bridge meist von selbst.

Ist das alte WLAN noch da, wählst du auf der Seite der Bridge unter „WLAN“ das neue aus. Ist es schon weg, öffnet die Bridge nach
drei Minuten ihr eigenes WLAN. Darüber trägst du das neue ein, siehe [WLAN ohne USB](firmware-und-wlan#wlan-ohne-usb).

Zeigt HeatNexus danach „Nicht erreichbar“, hat die Bridge vermutlich eine neue Adresse. Sie steht im Router unter dem Namen der
Bridge. Trage sie in HeatNexus unter *Einstellungen* ein: In der Karte „LON-Bridge“ steht dafür „Adresse oder Passwort ändern“.

Lege danach eine neue [Sicherung](#sichern-und-bridge-ersetzen) an, denn in der alten steht das alte WLAN.

## Passwort ändern
{: #passwort-aendern}

Das neue Passwort gilt für die Seite der Bridge, ihr eigenes WLAN und HeatNexus. Die Bridge startet danach neu und hört eine
Minute mit. Home Assistant meldet, dass die Anmeldung nicht mehr stimmt. Gib dort nach dieser Minute das neue Passwort ein.
Der Sender muss dabei eingeschaltet sein.

Eine ältere Sicherung öffnet sich weiter nur mit dem alten Passwort. Lege deshalb eine neue an.

## Sichern und Bridge ersetzen
{: #sichern-und-bridge-ersetzen}

„Sicherung herunterladen“ legt die Einstellungen der Bridge in einer Datei ab. Lass den Haken „Passwörter in die Sicherung
aufnehmen“ gesetzt: Dann kommen WLAN und Passwort mit. Die Passwörter sind mit dem jetzigen Passwort der Bridge verschlüsselt.
Notiere dieses Passwort, denn beim Wiederherstellen fragt die Bridge danach.

Ohne den Haken stellt die Datei nur wieder her, ob der Sender eingeschaltet war. Der Name deines WLANs steht immer lesbar in der
Datei.

So ersetzt du eine Bridge:

1. [Verdrahte das neue Board](bridge). Die Buchse für das LON-Kabel muss genauso belegt sein wie an der alten Bridge, miss das
   nach. [Spiele die Firmware](firmware-und-wlan) auf,
   richte das WLAN ein, melde dich auf der Seite der Bridge an und wähle das Board aus, falls sie danach fragt. Lass das
   USB-Kabel noch am Computer.
2. Öffne dort „Einstellungen und Sicherung“ und lade die Datei mit „Sicherung wiederherstellen“. Enthält sie Passwörter, gelten
   danach WLAN und Passwort aus der Datei. Hast du seitdem das WLAN gewechselt, lass diesen Schritt aus.
   Warte danach eine halbe Minute und zieh dann das USB-Kabel vom Computer ab.
3. Zieh Netzteil und LON-Kabel der alten Bridge ab. Steck das LON-Kabel und danach das Netzteil an die neue. War der Sender
   beim Sichern eingeschaltet, hört die neue zehn Minuten mit und sendet dann von selbst.
4. Warte, bis der Sender läuft. Die alte Bridge bleibt ohne Strom. Die neue steht dann in Home Assistant unter
   *Einstellungen → Geräte & Dienste* als „LON-Bridge“ bei den entdeckten Geräten. Klicke auf *Hinzufügen* und gib ihr
   Passwort ein. HeatNexus erkennt den Kessel und stellt die vorhandene Anlage um. Geräte, Entitäten und Verlauf bleiben
   erhalten. Hat der Router der neuen Bridge die Adresse der alten gegeben, fehlt sie bei den entdeckten Geräten. HeatNexus
   verbindet sich dann von selbst oder fragt nach ihrem Passwort.

Ohne Schritt 2 gilt das Passwort, das die Installation angezeigt hat, und der Sender ist aus. Schalte ihn nach dem
Anschließen [wie beim ersten Mal](anschluss#sender-einschalten) ein.

## Aktualisieren

Gibt es eine neuere Firmware, steht sie in HeatNexus unter *Einstellungen*, Karte „LON-Bridge“. Lade sie dort herunter und
wähle sie auf der Seite der Bridge unter „Firmware“ mit „Datei auswählen“ aus. Bestätige mit „Ersetzen“. WLAN, Passwort
und die Einstellung des Senders bleiben erhalten. War der Sender eingeschaltet, hört die Bridge eine Minute mit und sendet
dann von selbst weiter, wie nach einem Stromausfall.

Lass die Bridge danach am Strom, bis in HeatNexus wieder „Verbunden“ steht, mindestens aber zwei Minuten. So lange prüft sie
die neue Firmware, in HeatNexus steht zeitweise „Nicht erreichbar“, und Neustart, neues Passwort, Wiederherstellen und
Zurücksetzen sind gesperrt. Stürzt die neue Firmware ab oder ist die Bridge nach zehn Minuten weder im Heimnetz noch über ihr eigenes WLAN
erreichbar, startet von selbst wieder die vorige.

## Zurücksetzen
{: #zuruecksetzen}

„Zurücksetzen“ auf der Seite der Bridge löscht alle Einstellungen, auch WLAN und Passwort. Danach zeigt die Seite das neue
Passwort einmal an. Notiere es sofort. Die Bridge öffnet ihr [eigenes WLAN](firmware-und-wlan#wlan-ohne-usb), darüber richtest du
sie neu ein. Wähle dann das Board aus. Der Sender ist aus.
Schalte ihn [wie beim ersten Mal](anschluss#sender-einschalten) ein und gib das neue Passwort danach in HeatNexus ein.

Kommst du nicht mehr auf die Seite, halte am ESP32-Board die Taste BOOT zehn Sekunden gedrückt. Das geht, sobald das Board
ausgewählt ist. Das neue Passwort zeigt dann nur das Fenster der Installation, siehe [Passwort
vergessen](firmware-und-wlan#passwort-vergessen).

## Bridge entfernen
{: #bridge-entfernen}

1. Schalte auf der Seite der Bridge den Sender aus und ziehe ihr Netzteil.
2. Zieh das LON-Kabel ab. Sollen auch die Adern aus den Klemmen, nimm den Kessel vorher
   außer Betrieb und schalte alles stromlos, siehe [Anschließen](anschluss#anschliessen), Schritt 1 und 2.
3. Entferne sie in Home Assistant bei HeatNexus über *Konfigurieren → Steuerung entfernen*. Ist sie die einzige Steuerung,
   lösche den Eintrag von HeatNexus. Ihre Geräte und Entitäten verschwinden dabei.
