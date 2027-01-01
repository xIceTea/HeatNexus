---
titel: LON-Bridge installieren
beschreibung: Firmware der LON-Bridge im Browser auf einen ESP32 aufspielen und die Bridge ins WLAN bringen.
lonbridge: true
lang: de
andere_sprache: /lon-bridge/en/
---

<section id="installation" class="teil" markdown="1">

# LON-Bridge installieren

Die LON-Bridge ist ein kleines Board mit einem ESP32. Sie liest am LON-Bus der Heizung mit und gibt die
Werte im Heimnetz an HeatNexus weiter. Gedacht ist sie für Kessel, deren Bediengerät keinen
Netzwerkanschluss hat. Einstellungen der Heizung kann sie nicht ändern.

> **Die Firmware ist noch an keiner Heizung erprobt.** Ob dein Kessel antwortet, zeigt erst der Anschluss.

## Bevor du anfängst

- Sieh in der Tabelle [Welcher Kessel passt?](anleitung#welcher-kessel-passt) nach, ob du die Bridge brauchst.
- Lies [Sicherheit](anleitung#sicherheit), bevor du etwas an die Heizung anschließt.
- Du brauchst einen Computer mit Chrome, Edge oder Firefox ab 151 und ein USB-Kabel, das auch Daten überträgt.
  Reine Ladekabel reichen nicht.
- Der Router muss WLAN mit 2,4 GHz anbieten, ein Netz nur mit 5 GHz genügt nicht.
- Das Board bleibt bei der Installation von der Heizung getrennt.

## 1. Firmware aufspielen
{: #firmware-aufspielen}

Schließe das Board per USB an den Computer an und wähle es hier aus. Der Browser fragt danach, an welchem
Anschluss es hängt. Die Fenster der Installation erscheinen auf Englisch.

{% include lon_installer.html %}

Fragt das Fenster nach „Erase device“, setze beim ersten Mal den Haken. Auf einer Bridge, die schon
eingerichtet ist, löscht er WLAN und Passwort.

## 2. Name und Passwort notieren
{: #name-und-passwort-notieren}

Jede Bridge erzeugt beim ersten Start ihr eigenes Passwort. Es steht nur am USB-Anschluss:

1. Öffne nach der Installation im selben Fenster **Logs & Console**. Hast du es schon geschlossen, führt
   die Taste „Installieren“ wieder dorthin.
2. Klicke auf **Reset Device**. Das Board startet neu und gibt eine Zeile wie diese aus:

   ```text
   heatnexus-lon-1a2b, Benutzer: admin, Passwort: …
   ```

3. Notiere Name und Passwort. Du brauchst beides für das WLAN, die Seite der Bridge und Home Assistant.

## 3. Ins Heimnetz bringen
{: #ins-heimnetz-bringen}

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

Weiter geht es in der Anleitung mit dem [Anschluss an die Heizung](anleitung#anschließen) und dem
[Koppeln mit Home Assistant](anleitung#mit-home-assistant-koppeln).

</section>
