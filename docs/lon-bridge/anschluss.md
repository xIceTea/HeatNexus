---
titel: Anschluss am Kessel
beschreibung: LON-Bridge an die Klemmen des LON-Busses anschließen.
lonbridge: true
kennung: anschluss
sprache: de
---

# Anschluss am Kessel

## Sicherheit

- **Im Kessel und in der Regelung liegt Netzspannung.** Den Anschluss macht eine Elektrofachkraft oder der Heizungsbauer.
  Heizung und Bridge sind dabei stromlos.
- **Die Bridge hängt am Bus der Regelung.** Bleibt ein Sender hängen, kann er den Bus blockieren und die Heizung auf Störung
  bringen. Schalte den Sender das erste Mal nicht an einem Frosttag ein. Läuft die Heizung damit normal, kann er am ESP32-Board eingeschaltet bleiben.
- **Der M5Stack Core2 ist nur zum Ausprobieren gedacht.** Ihm fehlt die Zeitabschaltung, deshalb bleibt sein Sender nicht
  unbeaufsichtigt eingeschaltet. Ohne [Umbau](bridge#m5stack-core2) schaltest du ihn gar nicht ein.
- **Meldet die Heizung eine Störung,** ziehe das Netzteil der Bridge und dann ihr LON-Kabel. Schalte den Kessel nicht
  stromlos, solange er brennt.
- **Garantie:** Umbauten durch nicht autorisierte Firmen können die Garantie kosten. Du baust und betreibst die Bridge auf
  eigene Verantwortung.
- **Nur im Heimnetz:** Die Bridge überträgt unverschlüsselt. Gib sie nicht im Router nach außen frei.

## Klemmen

{% include lon_klemme.html %}

Maßgeblich sind der Anschlussplan deines Kessels und der Aufdruck an den Klemmen, nicht Nummer oder Aderfarbe.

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
- **Widerstand mit 120 Ω:** Ab Werk sitzt oft einer zwischen LON A und LON B. Lass ihn eingebaut, wenn du die Bridge
  anschließt. Fehlt er, rüste keinen nach.
  - Er schließt das Ende des LON-Busses ab. Kommt eine Regelung dazu, liegt das Ende an ihrem Modul, und der Widerstand am
    Kessel wird laut Montageanleitung entfernt. Die kurze Leitung der Bridge verlegt das Ende nicht.
  - Das ist aus den Montageanleitungen abgeleitet und noch an keinem Kessel erprobt.
- **Belegte Klemmen:** Eine Klemme, in der schon eine Ader oder der Widerstand steckt, muss für zwei Leiter zugelassen sein.
  In den Montageanleitungen steht das nicht, es ergibt sich aus dem Datenblatt der Klemme. Ist sie es nicht, schließe
  die Bridge nicht an.

## Anschließen
{: #anschliessen}

Lege den Anschlussplan des Kessels, das beschriftete LON-Kabel, das [Netzteil](bridge#esp32-board) und Name und Passwort der
Bridge bereit.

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
4. Die drei Adern nach dem Aufdruck verbinden: GND an GND, A an LON A oder LON+, B an LON B oder LON−. Passt der Aufdruck
   nicht zum Anschlussplan, nicht anschließen. An 12 V kommt keine Ader der Bridge. Vorhandene Adern und der Widerstand
   bleiben, wo sie sind.
5. Die Leitung getrennt von 230 V führen, an der Durchführung vor scharfen Kanten schützen und an beiden Enden gegen Zug
   sichern.
6. Die Verkleidung des Kessels schließen.
7. Das LON-Kabel an der Bridge einstecken, danach ihr eigenes USB-Netzteil. Die 12 V des Busses, Computer, Router und USB-Hub
   eignen sich nicht als Stromquelle.
8. Die Heizung einschalten und nachsehen, ob sie ohne Störung startet.
9. Auf der [Seite der Bridge](#sender-einschalten) nachsehen, ob unter „Heizung“ „LON-Bus erkannt“ steht.

## Sender einschalten

1. Öffne im Heimnetz die Seite der Bridge, etwa `http://heatnexus-lon-1a2b.local`, und melde dich als `admin` mit ihrem
   Passwort an.
2. Warte, bis unter „Heizung“ „LON-Bus erkannt“ steht. Läuft die Heizung dabei ohne Störung, klicke auf „Sender
   einschalten“. Beim ersten Mal hört die Bridge noch zehn Minuten mit und sendet erst danach.
3. Die Restzeit steht unter „Sender“. So lange kannst du die Seite schließen. Öffne sie danach wieder, dann sucht sie nach
   Geräten. Sobald „Heizung“ abgehakt ist und dein Kessel daneben steht, sieh am Kessel nach, ob er ohne Störung läuft.

{% include bild.html name="lon-seite" breite=420 hoehe=567 alt="Seite der Bridge: LON-Bus erkannt, darunter die Taste „Sender einschalten“" %}

Empfängt die Bridge nichts oder findet sie kein Gerät, hilft die [Fehlersuche](fehlersuche#am-lon-bus).
