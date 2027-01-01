---
titel: LON-Bridge installieren
beschreibung: Firmware der LON-Bridge im Browser auf einen ESP32 aufspielen und die Bridge ins WLAN bringen.
lonbridge: true
lang: de
andere_sprache: /lon-bridge/en/
---

<section id="installation" class="teil" markdown="1">

# LON-Bridge

Für Kessel ohne Netzwerkanschluss.

> **Die Firmware ist noch an keiner Heizung erprobt.** Ob dein Kessel antwortet, zeigt erst der Anschluss.

## Voraussetzungen

- Ein [Kessel mit LON-Bus](anleitung#kessel), dessen Bediengerät keinen Netzwerkanschluss hat
- Ein Computer mit Chrome, Edge oder Firefox ab 151
- Ein USB-Kabel, das auch Daten überträgt
- WLAN mit 2,4 GHz

Das Board bleibt bei der Installation von der Heizung getrennt. Lies vor dem Anschluss [Sicherheit](anleitung#sicherheit).

## 1. Firmware
{: #firmware}

Schließe das Board per USB an und wähle es aus. Die Fenster der Installation erscheinen auf Englisch.

{% include lon_installer.html %}

Fragt das Fenster nach „Erase device“, setze den Haken. Auf einer Bridge, die schon eingerichtet ist, heißt die Taste
„Update“. WLAN und Passwort bleiben dann erhalten.

## 2. WLAN
{: #wlan}

Nach dem Aufspielen erscheint im selben Fenster **Configure Wi-Fi**. Wähle dein WLAN, gib sein Passwort ein und klicke
auf **Connect**. Steht dort „Unable to connect“, prüfe das Passwort und ob das WLAN mit 2,4 GHz läuft.

## 3. Passwort
{: #passwort}

Jede Bridge hat ihr eigenes Passwort. Es steht nach dem WLAN-Schritt in der Übersicht des Fensters:

```text
Connected to heatnexus-lon-1a2b, User: admin, Password: …
```

Notiere Name und Passwort. Du brauchst sie für die Seite der Bridge und für Home Assistant. Hast du das Fenster schon
geschlossen, öffnet die Taste „Installieren“ es wieder.

**Visit Device** führt zur Seite der Bridge. Melde dich dort als `admin` mit diesem Passwort an.

## WLAN ohne USB
{: #wlan-ohne-usb}

Ohne Zugang zum Heimnetz öffnet die Bridge ein eigenes WLAN. Darüber änderst du das WLAN später auch ohne Computer.

1. Verbinde das Handy mit dem WLAN, das so heißt wie die Bridge. Das WLAN-Passwort ist das Passwort der Bridge.
   Meldet das Handy, dass es dort kein Internet gibt, bleib verbunden.
2. Öffne im Browser ihren Namen mit `.local` am Ende, etwa `http://heatnexus-lon-1a2b.local`. Findet das Handy den
   Namen nicht, zeigen die Details dieses WLANs die Adresse unter „Router“ oder „Gateway“.
3. Wähle unter „WLAN“ dein Netz aus, gib dessen Passwort ein und klicke auf „Verbinden“. Klappt es nicht, nennt die
   Seite den Grund.

Ihr eigenes WLAN schließt die Bridge fünf Minuten nach der Verbindung.

## Weiter

[Anschluss an die Heizung](anleitung#anschluss), danach [Home Assistant](anleitung#home-assistant).

</section>
