---
titel: Bridge bauen
beschreibung: Bauteile und Schaltung der LON-Bridge.
lonbridge: true
kennung: bridge
sprache: de
---

# Bridge bauen

> **Keine fertige Bauanleitung und keine Kaufempfehlung.** Beide Aufbauten sind noch nicht an einer Heizung geprüft.
> Die Masse der Bridge ist mit der Masse des Busses verbunden, eine galvanische Trennung gibt es nicht.

## Unterstützte Boards
{: #unterstuetzte-boards}

Die Firmware ist für beide Boards dieselbe.

{% include lon_boards.html %}

## ESP32-Board

| Bauteil | Anforderung |
|---|---|
| Board | ESP32 mit WROOM-32E und 4 MB Speicher, etwa das ESP32-DevKitC |
| RS-485-Baustein | Für 3,3 V, mit festem Pegel bei ruhendem Bus (im Datenblatt des Transceivers „fail-safe“), DE und /RE auf getrennten Anschlüssen. Ohne Abschlusswiderstand mit 120 Ω und ohne Widerstand von DE nach Plus |
| Kondensator | 1 µF, X7R, mindestens 16 V |
| Widerstände | 1 kΩ und 22 kΩ |
| Diode | 1N5817, der Ring zeigt zu DE |
| LON-Kabel zum Kessel | Schlauchleitung mit drei feindrähtigen Adern, kürzer als 30 cm. An der Bridge ein dreipoliger Stecker, der sich nicht verdreht einstecken lässt. Windhager nennt für den LON-Bus 0,6 mm² |
| Gehäuse | Geschlossen und aus Kunststoff, damit das WLAN durchkommt |
| Strom | Eigenes USB-Netzteil ohne Schutzkontakt (Schutzklasse II, Zeichen mit zwei Quadraten ineinander) |

Kondensator, Widerstände und Diode bilden eine Zeitabschaltung. Sie soll den Sender vom Bus nehmen, wenn das Board hängen
bleibt. Ihre Zeiten sind berechnet, aber noch nicht gemessen, auch nicht bei Wärme am Kessel. Ein Widerstand von DE nach
Plus würde die Zeitabschaltung außer Kraft setzen.

**Miss deshalb vor dem Verdrahten** zwischen DE und VCC, während der Baustein ohne Strom ist. Zeigt das Messgerät weniger
als 100 kΩ, sitzt dort vermutlich so ein Widerstand. Verwende den Baustein dann nicht.

Miss genauso zwischen A und B. Etwa 120 Ω bedeuten, dass ein Abschlusswiderstand sitzt. Auch dann ist der Baustein
ungeeignet.

{% include lon_aufbau.html %}

Das LON-Kabel kommt über den Stecker an A, B und GND des RS-485-Bausteins. Das Ende am Kessel bleibt bis zum [Anschluss am
Kessel](anschluss) frei.

### Verdrahtung messen
{: #verdrahtung-messen}

Miss nach dem Verdrahten noch einmal, ohne USB-Kabel und ohne Verbindung zum Kessel:

- Durchgang haben nur 3V3 und VCC, GPIO 34 und RO, GPIO 25 und DI sowie GND, /RE und GND am Baustein.
- Am LON-Kabel hat jede Ader nur mit ihrem eigenen Anschluss A, B oder GND Durchgang. Beschrifte die freien Enden danach.
  Ist das Kabel schon am Kessel angeschlossen, zieh es ab und miss an der Buchse der Bridge.
- Keinen Durchgang gibt es zwischen 3V3 und GND, zwischen GPIO 26 und DE und zwischen DE (rote Messspitze) und GND.
- Diode: Die Diodenprüfung zeigt mit der roten Messspitze an GND und der schwarzen an DE einen kleinen Wert um 0,2 V. Zeigt sie
  ihn andersherum, ist die Diode verkehrt eingebaut.

## M5Stack Core2

Die zweite Möglichkeit ist ein M5Stack Core2 mit COMMU-Modul. Er ist nur zum Ausprobieren gedacht, denn ihm fehlt die
Zeitabschaltung. Deshalb ist sein Sender nach jedem Neustart ausgeschaltet, auch nach einem Stromausfall oder einem Update
der Firmware. Schalte ihn dann auf der Seite der Bridge wieder ein.

**Nimm vor dem Aufstecken des Moduls den Boden mit dem Akku ab**, wie es [M5Stack](https://docs.m5stack.com/en/core/core2)
vorschreibt. Mit Akku läuft die Bridge nach dem Ziehen des Netzteils weiter und kann weiter senden. Prüfe es vor dem
Anschließen: Ziehe das USB-Kabel, dann darf die Seite der Bridge nicht mehr antworten.

Mit dem Modul im Originalzustand kann die Bridge nur mithören, und in Home Assistant kommen keine Werte an. Lass den Sender
dann ausgeschaltet, denn die Bridge erkennt den Umbau nicht von selbst. Wo A, B und GND am Modul liegen, ist hier noch nicht
beschrieben. Zum Abfragen muss am SP3485 der Pin 4 (DI) vom Lötpad getrennt und mit GPIO 19 verbunden sein. Der Bildschirm
zeigt nichts von der Bridge an.
