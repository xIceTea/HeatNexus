---
titel: Firmware und WLAN
beschreibung: Firmware der LON-Bridge aufspielen und die Bridge ins WLAN bringen.
lonbridge: true
kennung: firmware
sprache: de
---

# Firmware und WLAN

Das Board bleibt dabei von der Heizung getrennt.

## Firmware

Schließe das Board per USB an. Die Fenster der Installation erscheinen auf Englisch.

{% include lon_installer.html %}

Fragt das Fenster nach „Erase device“, setze den Haken. Auf einer Bridge, die schon eingerichtet ist, heißt die Taste
„Update“. WLAN und Passwort bleiben dann erhalten.

## Unterstützte Boards
{: #unterstuetzte-boards}

Die Datei ist für alle Boards dieselbe. Keines ist bisher an einer Heizung geprüft.

{% include lon_boards.html %}

## WLAN

Nach dem Aufspielen erscheint im selben Fenster **Configure Wi-Fi**. Wähle dein WLAN, gib sein Passwort ein und klicke
auf **Connect**. Steht dort „Unable to connect“, prüfe das Passwort und ob das WLAN mit 2,4 GHz läuft.

## Passwort

Jede Bridge hat ihr eigenes Passwort. Klicke nach dem WLAN-Schritt auf **Skip**, dann steht es in der Übersicht des
Fensters:
`Connected to heatnexus-lon-1a2b, User: admin, Password: …`

Hat es mit dem WLAN nicht geklappt, führt **Skip** oder **Back** ebenfalls dorthin.

Notiere Name und Passwort. Du brauchst sie für die Seite der Bridge und für Home Assistant. Hast du das Fenster schon
geschlossen, öffnet die Taste „Installieren“ es wieder.
Solange die Bridge am Kessel hängt, darf sie nicht an einen Computer angeschlossen werden. Die Fachkraft muss sie vorher
vom Kessel abklemmen.

**Visit Device** führt zur Seite der Bridge. Melde dich dort als `admin` mit diesem Passwort an. Fragt die Seite, welches
Board die Bridge ist, wähle es aus.

Danach fordert die Seite dazu auf, die Bridge an den LON-Bus anzuschließen. **Das macht die Fachkraft**, siehe
[Anschluss am Kessel](anschluss). Ziehe vorher das USB-Kabel vom Computer ab.

## WLAN ohne USB
{: #wlan-ohne-usb}

Das brauchst du nur, wenn die Bridge nicht im Heimnetz ist. Sie öffnet dann ein eigenes WLAN.

1. Verbinde das Handy mit dem WLAN, das so heißt wie die Bridge. Das WLAN-Passwort ist das Passwort der Bridge.
   Meldet das Handy, dass es dort kein Internet gibt, bleib verbunden.
2. Öffne im Browser ihren Namen mit `.local` am Ende, etwa `http://heatnexus-lon-1a2b.local`. Findet das Handy den
   Namen nicht, zeigen die Details dieses WLANs die Adresse unter „Router“ oder „Gateway“.
3. Wähle unter „WLAN“ dein Netz aus, gib dessen Passwort ein und klicke auf „Verbinden“. Klappt es nicht, nennt die
   Seite den Grund.

Ihr eigenes WLAN schließt die Bridge fünf Minuten nach der Verbindung.
