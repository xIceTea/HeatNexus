---
titel: LON-Bridge
beschreibung: Werte eines Windhager-Kessels ohne Netzwerkanschluss in Home Assistant.
lonbridge: true
kennung: start
sprache: de
---

# LON-Bridge

Die LON-Bridge liest die Werte eines Windhager-Kessels ohne Netzwerkanschluss und gibt sie im Heimnetz an HeatNexus
weiter. Einstellungen ändert sie nicht.

Vorgesehen sind unter anderem Betriebsphase, Kesseltemperatur, Störungen und Betriebsstunden, je nach Kessel auch
Abgastemperatur, Leistung und Pelletverbrauch.

LON ist die Datenleitung, über die der Kessel mit Bediengeräten und Modulen der Regelung spricht. Die Bridge hört dort mit
und fragt Werte ab. Für das Abfragen braucht sie ihren Sender, der ab Werk ausgeschaltet ist.

> **Die Firmware ist noch nicht veröffentlicht und an keiner Heizung erprobt.** Ob dein Kessel antwortet, zeigt erst der
> Anschluss.

## Kessel

Es gilt die erste Zeile, die auf deinen Kessel zutrifft.

| Dein Kessel | Verbindung |
|---|---|
| InfoWIN Touch oder InfoWIN Plus mit Weboberfläche im Browser | [Netzwerk](../EINRICHTUNG), ohne Bridge |
| BioWIN, BioWIN XL, BioWIN 2 mit LON-Bus | LON-Bridge |
| FireWIN, LogWIN, VarioWIN | LON-Bridge |
| PuroWIN ohne die Regelung MES INFINITY | LON-Bridge |
| SilvaWIN, JetWIN | LON-Bridge, mit weniger Werten |
| Neuere BioWIN 2, LogWIN 2, DuoWIN 2 | Bediengerät mit Netzwerkanschluss, denn sie haben keinen LON-Bus |

Ob dein Kessel einen LON-Bus hat, zeigt sein Anschlussplan: Dort sind Klemmen mit LON+ und LON− oder LON A und LON B
eingezeichnet. Frag vor dem Bau Windhager oder den Heizungsbauer danach. Auf diesen Seiten stehen die
[Klemmen](anschluss#klemmen) bisher nur für PuroWIN,
BioWIN 2 und FireWIN.

## Vor dem Bau klären
{: #vor-dem-bau}

Jeder dieser Punkte kann das Vorhaben beenden:

- Kostet der Umbau die [Garantie](anschluss#sicherheit)? Das beantwortet Windhager oder der Heizungsbauer.
- Muss der [Widerstand mit 120 Ω](anschluss#klemmen) heraus? Das beantwortet Windhager.
- Gibt es eine freie LON-Klemme, oder ist die belegte für zwei Adern zugelassen? Das prüft die Fachkraft. Beim LogWIN
  Klassik zeigt der Anschlussplan nur Stecker.
- Reicht eine Leitung mit weniger als 30 cm von den Klemmen bis außen an den Kessel? Das misst die Fachkraft.
- Läuft der LON-Bus mit 78 kbit/s? Dann kann die Bridge nur mithören und keine Werte abfragen. Welche Kessel das betrifft, ist
  nicht bekannt. Das zeigt erst der Anschluss.

## Voraussetzungen

- [Bauteile](bridge#esp32-board), Lötkolben, Multimeter und der Anschlussplan deines Kessels
- Am Kessel: eine Steckdose und WLAN mit 2,4 GHz
- Ein Computer mit Chrome, Edge oder Firefox ab 151 und ein USB-Kabel, das auch Daten überträgt
- HeatNexus ist in Home Assistant [heruntergeladen](../EINRICHTUNG#installation). Hinzugefügt wird es erst in Schritt 4
- Eine Fachkraft für den Anschluss, denn im Kessel liegt Netzspannung

## Ablauf

{% include lon_ablauf.html %}
