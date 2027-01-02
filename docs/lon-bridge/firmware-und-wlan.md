---
titel: Firmware und WLAN
beschreibung: Firmware der LON-Bridge aufspielen und die Bridge ins WLAN bringen.
lonbridge: true
kennung: firmware
sprache: de
---

# Firmware und WLAN

Das Board bleibt dabei von der Heizung getrennt. Die Fenster der Installation erscheinen auf Englisch.

{% include lon_installer.html %}

1. Schließe das Board per USB an den Computer an.
2. Klicke auf „Installieren“ und wähle den Anschluss des Boards. Stehen dort mehrere, zieh das Kabel kurz ab und sieh
   nach, welcher verschwindet.
3. Starte die Installation. Fragt das Fenster nach „Erase device“, setze den Haken.
4. Unter **Configure Wi-Fi** wählst du dein WLAN, gibst dessen Passwort ein und klickst auf **Connect**. Es muss mit
   2,4 GHz laufen.
5. Steht die Verbindung, klicke auf **Skip**. Das Fenster zeigt jetzt Name und Passwort der Bridge:
   `Connected to heatnexus-lon-1a2b, User: admin, Password: …`<br>
   **Notiere beides.** Du brauchst es für die Seite der Bridge und für Home Assistant.
6. **Visit Device** öffnet die Seite der Bridge. Melde dich als `admin` mit diesem Passwort an. Fragt die Seite, welches
   Board die Bridge ist, wähle es aus.
7. Zieh das USB-Kabel vom Computer ab.

Home Assistant meldet die Bridge danach vielleicht schon. Füge sie erst hinzu, wenn sie [am Kessel angeschlossen](anschluss)
ist und ihr Sender läuft.

## Passwort vergessen
{: #passwort-vergessen}

Die Bridge zeigt ihr Passwort über USB wieder an. Die Firmware musst du dafür nicht neu aufspielen.

1. Hängt die Bridge schon am Kessel, lass sie von der Fachkraft abklemmen. Am Kessel darf sie nicht an einen Computer.
2. Schließe sie per USB an, klicke oben auf „Installieren“ und wähle ihren Anschluss.
3. Das Fenster zeigt das Passwort in der Zeile, die mit `Connected to` beginnt. Erscheint zuerst die Frage nach dem WLAN,
   klicke auf **Skip** oder **Back**.
4. Notiere es und zieh das USB-Kabel ab. War die Bridge am Kessel, lass sie wieder [anschließen](anschluss#anschliessen). War der
   Sender eingeschaltet, startet er von selbst wieder, manchmal sofort beim ersten Empfang. Bleib dabei, bis die Heizung
   ohne Störung läuft.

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
