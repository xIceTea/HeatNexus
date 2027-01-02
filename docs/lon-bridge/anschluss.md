---
titel: Anschluss am Kessel
beschreibung: LON-Bridge an die Klemmen des LON-Busses anschließen.
lonbridge: true
kennung: anschluss
sprache: de
---

# Anschluss am Kessel

Die Bridge schließt eine Fachkraft an. Danach schaltest du den Sender ein und bleibst dabei am Kessel.

## Sicherheit

- **Im Kessel und in der Regelung liegt Netzspannung.** Arbeiten dort gehören in die Hand einer
  Elektrofachkraft oder des Heizungsbauers. Heizung und Bridge sind beim Anschließen stromlos.
- **Die Bridge hängt am Bus der Regelung.** Bleibt ein Sender hängen, kann er den Bus blockieren und die Heizung auf Störung
  bringen. Schalte den Sender das erste Mal nur ein, wenn du danebenstehst, und nicht an einem Frosttag. Läuft die Heizung
  damit normal, darf er am ESP32-Board eingeschaltet bleiben.
- **Der M5Stack Core2 ist nur zum Ausprobieren gedacht.** Ihm fehlt die Zeitabschaltung. Schalte den Sender wieder aus,
  bevor du gehst. Ist das COMMU-Modul nicht umgebaut, lass den Sender aus. Beim Core2 muss der [Boden mit dem
  Akku](bridge#m5stack-core2) ab sein, sonst läuft die Bridge ohne Netzteil weiter.
- **Im Zweifel abziehen.** Wenn die Heizung eine Störung meldet, ziehe das Netzteil der Bridge. Geh dann
  nach der Bedienungsanleitung des Kessels vor. Schalte ihn nicht stromlos, solange er brennt. Bleibt die Störung, muss
  die Fachkraft die Bridge vom Bus nehmen.
- **Garantie:** Umbauten durch nicht autorisierte Firmen können die Garantie kosten. Kläre das vorher mit
  Windhager oder dem Heizungsbauer.
- **Nur im Heimnetz:** Die Bridge überträgt unverschlüsselt. Gib sie nicht im Router nach außen frei.

## Vor dem Termin

- Frag bei Windhager, ob der [Widerstand mit 120 Ω](#klemmen) bei deinem Kessel heraus muss und ob er wieder hinein muss,
  wenn die Bridge später wegkommt. Sag dazu, dass die Bridge an einer Leitung unter 30 cm hängt und keinen eigenen
  Abschlusswiderstand hat. Ist das nicht geklärt, darf die Bridge nicht angeschlossen werden.
- Lege den Anschlussplan des Kessels, das [Netzteil](bridge#esp32-board) und Name und Passwort der Bridge bereit.
- Zeig der Fachkraft diese Seite.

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

- **LogWIN Klassik:** Der [Anschlussplan auf
  Französisch](https://www.windhager.com/fileadmin/PDF_Documents/Bedienungsanleitungen/Franz%C3%B6sisch/BA_FR_LogWIN-Klassik_11.2024.pdf)
  zeigt für LON nur Stecker und keine freie Klemme.
- **ModA und ModB:** Diese Klemmen führen Modbus. Dort wird die Bridge nicht angeschlossen, auch wenn der Block gleich
  heißt.
- **Widerstand mit 120 Ω:** Zwischen LON A und LON B sitzt oft einer ab Werk. Laut Windhager muss er heraus, sobald an den
  Klemmen etwas angeschlossen wird. Ob das auch für die kurze Leitung der Bridge gilt, ist noch offen. Ist dort
  schon eine Regelung angeschlossen und kein Widerstand vorhanden, bleibt alles, wie es ist.

## Beim Termin
{: #anschliessen}

Diese Schritte macht die Fachkraft.

1. Den Kessel nach seiner Bedienungsanleitung außer Betrieb nehmen und warten, bis das Feuer aus ist.
   - **PuroWIN:** „Serviceausbrand“ auswählen. Das dauert bis zu einer Stunde.
   - **LogWIN und andere Kessel für Scheitholz:** Nicht mehr nachlegen und erst ausschalten, wenn „Standby“ angezeigt wird.
     Beim LogWIN bleibt das Gebläse sonst sofort stehen, und der Kessel kann Schaden nehmen, siehe seine
     [Bedienungsanleitung, Seite
     14](https://www.windhager.com/fileadmin/PDF_Documents/Produktprospekte/Bedienungsanleitung_Logwin_Klassik.pdf).
2. Alle Zuleitungen abschalten: Kessel, Module der Regelung, Rührwerk oder Saugzuführung und jeden weiteren Kessel am selben
   Bus. Gegen Wiedereinschalten sichern und prüfen, dass keine Spannung anliegt. Auch das Netzteil der Bridge ziehen.
3. Das Gehäuse außen am Kessel befestigen, nicht neben Netzspannung oder heißen Teilen. Reichen 30 cm nicht bis nach
   außen, die Bridge nicht anschließen.
4. Den Widerstand mit 120 Ω entfernen, wenn er laut Windhager heraus muss, und beim Kessel aufbewahren.
5. Die drei Adern nach dem Aufdruck verbinden: GND an GND, A an LON A oder LON+, B an LON B oder LON−. Passt der Aufdruck
   nicht zum Anschlussplan, nicht anschließen. An 12 V kommt keine Ader der Bridge. Vorhandene Adern bleiben angeschlossen.
   Die Bridge kommt nur dazu, wenn die Klemme für zwei Adern zugelassen ist.
6. Die Leitung getrennt von 230 V führen, an der Durchführung vor scharfen Kanten schützen und an beiden Enden gegen Zug
   sichern.
7. Die Verkleidung des Kessels schließen.
8. Die Bridge aus ihrem eigenen USB-Netzteil versorgen, nicht aus den 12 V des Busses und nicht über Computer, Router oder
   USB-Hub.
9. Die Heizung einschalten und nachsehen, ob sie ohne Störung startet.

## Sender einschalten

1. Öffne im Heimnetz die Seite der Bridge, etwa `http://heatnexus-lon-1a2b.local`, und melde dich als `admin` mit ihrem
   Passwort an.
2. Warte, bis unter „Heizung“ „LON-Bus erkannt“ steht. Läuft die Heizung dabei ohne Störung, klicke auf „Sender
   einschalten“. Beim ersten Mal hört die Bridge noch zehn Minuten mit und sendet erst danach.
3. Bleib am Kessel, bis der Sender läuft. Die Restzeit steht unter „Sender“, und die Seite darfst du zwischendurch
   schließen. Ist sie danach offen, sucht sie nach Geräten. Fertig ist es, wenn „Heizung“ abgehakt ist und dein Kessel daneben
   steht. Geh erst, wenn die Heizung weiter ohne Störung läuft.

{% include bild.html name="lon-seite" breite=420 hoehe=567 alt="Seite der Bridge: LON-Bus erkannt, darunter die Taste „Sender einschalten“" %}

Empfängt die Bridge nichts oder findet sie kein Gerät, hilft die [Fehlersuche](fehlersuche#am-lon-bus).
