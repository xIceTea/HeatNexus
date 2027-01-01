---
titel: Anschluss am Kessel
beschreibung: LON-Bridge an die Klemmen des LON-Busses anschließen.
lonbridge: true
kennung: anschluss
lang: de
---

# Anschluss am Kessel

## Sicherheit

- **Im Kessel und in der Regelung liegt Netzspannung.** Arbeiten dort gehören in die Hand einer
  Elektrofachkraft oder des Heizungsbauers. Heizung und Bridge sind beim Anschließen stromlos.
- **Die Bridge hängt am Bus der Regelung.** Bleibt ein Sender hängen, kann er den Bus blockieren und die
  Heizung auf Störung bringen. Schalte den Sender das erste Mal nur ein, wenn du danebenstehst, und nicht an einem
  Frosttag. Läuft die Heizung damit normal, bleibt er am ESP32-Board eingeschaltet.
- **Der M5Stack Core2 ist nur zum Ausprobieren gedacht.** Ihm fehlt die Zeitabschaltung. Schalte den Sender wieder
  aus, bevor du gehst.
- **Im Zweifel abziehen.** Wenn die Heizung eine Störung meldet, nimm die Bridge vom Bus und starte die
  Heizung neu.
- **Garantie:** Umbauten durch nicht autorisierte Firmen können die Garantie kosten. Kläre das vorher mit
  Windhager oder dem Heizungsbauer.
- **Nur im Heimnetz:** Die Bridge überträgt unverschlüsselt. Gib sie nicht im Router nach außen frei.

## Klemmen

{% include lon_klemme.html %}

Maßgeblich sind der Anschlussplan deines Kessels und der Aufdruck an den Klemmen, nicht Nummer oder Aderfarbe. Ohne
Anschlussplan frag den Heizungsbauer, statt zu probieren.

| Kessel | Block | Klemmen |
|---|---|---|
| [PuroWIN](https://www.windhager.com/fileadmin/PDF_Documents/Bedienungsanleitungen/Montageanleitung_PuroWIN-DELUXE.pdf) | `-X5` | 1 12V, 2 GND, 3 LON A, 4 LON B |
| [BioWIN 2 Touch](https://documents.unidomo.de/de/Bedienungsanleitung/Windhager/Windhager-1090147860.pdf) | `-XB` | 1 +12V, 2 GND, 3 LON+, 4 LON− |
| [BioWIN 2 DELUXE 382 bis 632](https://www.windhager.com/fileadmin/user_upload/023963_06_MA_BioWIN2_DELUXE_382-632_DE_7pdf.pdf) | `-XB1` | 1 +12V, 2 GND, 3 LON A, 4 LON B |
| FireWIN | `-XV`, mit Saugturbine `-XZ` | 7 GND, 8 LON+, 9 LON−, 10 12V |

Für alle anderen Kessel sind die Klemmen hier noch offen. Die Angaben stammen aus den Montageanleitungen, ausprobiert sind
sie nicht.

- **ModA und ModB:** Diese Klemmen führen Modbus. Dort wird die Bridge nicht angeschlossen, auch wenn der Block gleich
  heißt.
- **Widerstand mit 120 Ω:** Zwischen LON A und LON B sitzt oft einer ab Werk. Laut Windhager muss er heraus, sobald an den
  Klemmen etwas angeschlossen wird. Ob das auch für die kurze Leitung der Bridge gilt, ist noch offen. Kläre das mit
  dem Heizungsbauer.

## Anschließen

1. Schalte die Heizung stromlos und ziehe das Netzteil der Bridge.
2. Verbinde die drei Adern wie gezeichnet. Die Klemme mit 12 V bleibt frei.
3. Versorge die Bridge aus einem USB-Netzteil, weder aus den 12 V des Busses noch von einem Computer.
4. Schalte die Heizung ein und sieh nach, ob sie ohne Störung startet.

## Sender einschalten

1. Öffne die Seite der Bridge, etwa `http://heatnexus-lon-1a2b.local`. Unter „Zustand“ muss „Empfangen“ hochzählen. Der
   Sender ist ab Werk aus, bis dahin
   hört die Bridge nur zu.
2. Läuft die Heizung normal, schalte den Sender ein. Beim ersten Mal hört die Bridge noch zehn Minuten mit, bevor sie
   fragt.
3. Klicke unter „Geräte am Bus“ auf „Suchen“. Dort steht danach, wer antwortet.

Kommt nichts an oder findet „Suchen“ kein Gerät, hilft die [Fehlersuche](fehlersuche#am-lon-bus).
