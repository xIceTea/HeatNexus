---
titel: Anschluss am Kessel
beschreibung: LON-Bridge an die Klemmen des LON-Busses anschließen.
lonbridge: true
kennung: anschluss
sprache: de
---

# Anschluss am Kessel

Halte den Anschlussplan des Kessels und Name und Passwort der Bridge bereit.

## Sicherheit

- **Im Kessel und in der Regelung liegt Netzspannung.** Arbeiten dort gehören in die Hand einer
  Elektrofachkraft oder des Heizungsbauers. Heizung und Bridge sind beim Anschließen stromlos.
- **Die Bridge hängt am Bus der Regelung.** Bleibt ein Sender hängen, kann er den Bus blockieren und die
  Heizung auf Störung bringen. Schalte den Sender das erste Mal nur ein, wenn du danebenstehst, und nicht an einem
  Frosttag. Läuft die Heizung damit normal, darf er am ESP32-Board eingeschaltet
  bleiben.
- **Der M5Stack Core2 ist nur zum Ausprobieren gedacht.** Ihm fehlt die Zeitabschaltung. Schalte den Sender wieder
  aus, bevor du gehst. Ist das COMMU-Modul nicht umgebaut, lass den Sender aus.
- **Im Zweifel abziehen.** Wenn die Heizung eine Störung meldet, ziehe das Netzteil der Bridge. Geh dann
  nach der Bedienungsanleitung des Kessels vor. Schalte ihn nicht stromlos, solange er brennt. Bleibt die Störung, muss
  die Fachkraft die Bridge vom Bus nehmen.
- **Garantie:** Umbauten durch nicht autorisierte Firmen können die Garantie kosten. Kläre das vorher mit
  Windhager oder dem Heizungsbauer.
- **Nur im Heimnetz:** Die Bridge überträgt unverschlüsselt. Gib sie nicht im Router nach außen frei.

## Klemmen

{% include lon_klemme.html %}

Maßgeblich sind der Anschlussplan deines Kessels und der Aufdruck an den Klemmen, nicht Nummer oder Aderfarbe. Ohne
Anschlussplan frag den Heizungsbauer, statt zu probieren.

| Kessel | Block | Klemmen |
|---|---|---|
| [PuroWIN](https://www.windhager.com/fileadmin/PDF_Documents/Bedienungsanleitungen/Montageanleitung_PuroWIN-DELUXE.pdf) | `-X5` | 1: 12V<br>2: GND<br>3: LON A<br>4: LON B |
| [BioWIN 2 Touch](https://documents.unidomo.de/de/Bedienungsanleitung/Windhager/Windhager-1090147860.pdf) | `-XB`, in neueren Plänen `-XB1` | 1: +12V<br>2: GND<br>3: LON+<br>4: LON− |
| [BioWIN 2 DELUXE 382 bis 632](https://www.windhager.com/fileadmin/user_upload/023963_06_MA_BioWIN2_DELUXE_382-632_DE_7pdf.pdf) | `-XB1` | 1: +12V<br>2: GND<br>3: LON A<br>4: LON B |
| FireWIN | `-XV` im Kessel<br>`-XZ` an der Saugturbine | 6 und 7: GND<br>8: LON+<br>9: LON−<br>10 und 11: 12V |

Für alle anderen Kessel fehlen die Klemmen hier noch. Die Angaben stammen aus den Montageanleitungen, ausprobiert sind
sie nicht.

- **ModA und ModB:** Diese Klemmen führen Modbus. Dort wird die Bridge nicht angeschlossen, auch wenn der Block gleich
  heißt.
- **Widerstand mit 120 Ω:** Zwischen LON A und LON B sitzt oft einer ab Werk. Laut Windhager muss er heraus, sobald an den
  Klemmen etwas angeschlossen wird. Ob das auch für die kurze Leitung der Bridge gilt, ist noch offen.

## Anschließen
{: #anschliessen}

1. Frag vor dem Termin bei Windhager, ob der Widerstand mit 120 Ω bei deinem Kessel heraus muss. Ist das nicht geklärt,
   schließe die Bridge nicht an. Frag auch, ob er wieder hinein muss, wenn die Bridge später wegkommt.
2. Schalte den Kessel an seiner Bedienung aus und warte, bis der Ausbrand beendet ist. Das dauert je nach Kessel bis zu einer
   Stunde, seine Bedienungsanleitung beschreibt den Ablauf.
3. Schalte die Heizung stromlos, sichere sie gegen Wiedereinschalten und prüfe, dass keine Spannung anliegt. Ziehe auch
   das Netzteil der Bridge.
4. Befestige das Gehäuse außen am Kessel, nicht neben Netzspannung oder heißen Teilen. Reichen 30 cm nicht bis nach
   außen, schließe die Bridge nicht an.
5. Muss der Widerstand laut Windhager heraus, entfernt ihn die Fachkraft jetzt. Bewahre ihn beim Kessel auf.
6. Verbinde die drei Adern wie gezeichnet. Klemmen mit 12 V bleiben frei.
7. Schließe die Verkleidung des Kessels.
8. Versorge die Bridge aus einem USB-Netzteil, weder aus den 12 V des Busses noch von einem Computer.
9. Schalte die Heizung ein und sieh nach, ob sie ohne Störung startet.

## Sender einschalten

1. Öffne im Heimnetz die Seite der Bridge, etwa `http://heatnexus-lon-1a2b.local`, und melde dich als `admin` mit ihrem
   Passwort an. Unter „Heizung“ steht, ob sie den LON-Bus empfängt.
2. Wenn die Bridge den LON-Bus empfängt und die Heizung ohne Störung läuft, klicke auf „Sender einschalten“. Beim ersten Mal hört die Bridge noch zehn Minuten mit
   und sendet erst danach.
3. Bleib am Kessel und lass die Seite offen, bis der Sender läuft. Die Seite sucht dann nach Geräten, und neben „Heizung“
   steht dein Kessel. Geh erst, wenn die Heizung weiter ohne Störung läuft.

Empfängt die Bridge nichts oder findet sie kein Gerät, hilft die [Fehlersuche](fehlersuche#am-lon-bus).
