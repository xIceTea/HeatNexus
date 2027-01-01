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

Fragt das Fenster nach „Erase device“, setze beim ersten Mal den Haken. Auf einer Bridge, die schon
eingerichtet ist, löscht er WLAN und Passwort.

## 2. Passwort
{: #passwort}

Jede Bridge erzeugt beim ersten Start ihr eigenes Passwort. Es steht nur am USB-Anschluss:

1. Öffne nach der Installation im selben Fenster **Logs & Console**. Hast du es schon geschlossen, führt
   die Taste „Installieren“ wieder dorthin.
2. Klicke auf **Reset Device**. Das Board startet neu und gibt eine Zeile wie diese aus:

   ```text
   heatnexus-lon-1a2b, Benutzer: admin, Passwort: …
   ```

3. Notiere Name und Passwort. Du brauchst beides für das WLAN, die Seite der Bridge und Home Assistant.

## 3. WLAN
{: #wlan}

1. Verbinde Handy oder Computer mit dem WLAN, das so heißt wie die Bridge. Das WLAN-Passwort ist das
   Passwort der Bridge. Meldet das Handy, dass es dort kein Internet gibt, bleib verbunden.
2. Öffne im Browser ihren Namen mit `.local` am Ende, etwa `http://heatnexus-lon-1a2b.local`, und melde dich
   als `admin` mit demselben Passwort an. Findet das Handy den Namen nicht, zeigen die Details dieses WLANs die
   Adresse unter „Router“ oder „Gateway“. Auch damit öffnet sich die Seite.
3. Wähle unter „WLAN“ dein Netz aus, gib dessen Passwort ein und klicke auf „Verbinden“. Die Seite zeigt, ob es
   geklappt hat, und nennt sonst den Grund.
4. Notiere die Adresse, die danach dort steht. Im Heimnetz öffnet sich die Seite der Bridge unter dieser Adresse
   und unter ihrem Namen.

Ihr eigenes WLAN schließt die Bridge fünf Minuten nach der Verbindung.

## Weiter

[Anschluss an die Heizung](anleitung#anschluss), danach [Home Assistant](anleitung#home-assistant).

</section>
