# Die Oberfläche

HeatNexus bringt eine eigene Seite in der Seitenleiste von Home Assistant mit.
Hier steht, was darauf zu sehen ist — damit man es beurteilen kann, ohne die
Integration erst installieren zu müssen.

<p align="center">
  <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/panel_rundgang.gif?v=6" alt="Rundgang durch die Oberfläche: Übersicht, Störung, Steuerung, Automatik, Wartung, Zeitprogramme" width="900">
</p>

<p align="center">
  <em>Alle Werte im Bild sind erfunden, der Aufbau ist echt: Aufgenommen wird
  die ausgelieferte Oberfläche selbst.</em>
</p>

## Was der Rundgang zeigt

**Übersicht.** Oben steht das Anlagenschaubild mit den wichtigsten
Temperaturen, etwa der Kesseltemperatur, den Temperaturen im Puffer und dem
Vorlauf der Heizkreise.

Die Außentemperatur steht oben in der Kopfzeile. Neben dem Schaubild steht der
Systemstatus mit Betriebszustand, Abgastemperatur, Brennstoff,
Vorratsbehälter und den Restlaufzeiten. Was das Schaubild schon zeigt, fehlt dort,
denn jeder Wert steht nur einmal auf der Seite. Plaketten zeigen, ob die Anlage in
Ordnung ist und wie die Verbindung zur Steuerung steht. Auch ein Sonderbetrieb des
Kessels wie Serviceausbrand oder Kaminkehrer erscheint dort, ebenso eine Meldung,
sobald die Steuerung nicht erreichbar ist. Für Automationen
meldet der Sensor **Anlagenzustand** je Steuerung Störung, Sonderbetrieb und
Ausfall.

**Heizkreise und Warmwasser** stehen als Kacheln in einer Karte. An einem Heizkreis
verschieben „−“ und „+“ die Raumtemperatur auf Zeit, am Warmwasser startet „Jetzt laden“
eine Ladung. Im Standby steht dort stattdessen „Betriebswahl ändern“.

Der Schnellzugriff zeigt ohne eigene Wahl bis zu zwölf Tasten der Anlage, darunter
Kaminkehrer und Reinigung. Tasten, die schon an einer Kachel stehen, fehlen dort.

Unter „Anordnung“ passt du die Seite je Anlage an. Die Zeilen und Erzeuger des
Systemstatus ordnest du mit den Pfeilen oder durch Ziehen, ebenso die Tasten des
Schnellzugriffs. Mit „+ Taste“ wählst du aus, welche Tasten dort erscheinen, mit
„+ Wert“, was im Systemstatus und an den Kacheln steht.
„Standard wiederherstellen“ im selben Fenster verwirft die eigene Wahl. Am Handy
steht das Schaubild ganz oben.

<a id="im-blick"></a>

**Im Blick.** Die Karte „Im Blick“ zeigt ausgewählte Kennwerte aus Auswertung und
Wartung. Ohne eigene Wahl stehen dort ein eingetragener Vorrat, die nächste Pflege und jeder
Kennwert mit Hinweis. Im Fenster eines Kennwerts legt der Schalter „In Übersicht
zeigen“ ihn in die Karte oder nimmt ihn wieder heraus. Unter „Anordnung“ fügt
„+ Wert“ weitere hinzu, bis zu 24 je Anlage. „Standard wiederherstellen“ im
Fenster von „+ Wert“ verwirft die eigene Wahl. Die Wahl gilt je Benutzer und
Anlage.

**Schaubild in Bewegung.** Die Pumpen drehen sich, solange sie fördern, und
die Bänder auf Vor- und Rücklauf zeigen die Richtung. Im Rundgang läuft neben
Kessel, Puffer und Heizkreis auch die Zirkulation — an den senkrechten
Stichleitungen sieht man, wohin die Wärme gerade geht.

<a id="stoerung"></a>

**Meldungen.** Liegt eine Meldung an, wechselt die Plakette
von „Anlage in Ordnung" auf die Art der Meldung, wie Windhager sie nennt: „Info-Meldung
anliegend" in Blau, „Fehler-Meldung anliegend" in Gelb, „Alarm-Meldung
anliegend" in Rot. Die Karte „Meldungen" nennt den Klartext des Herstellers
samt Abhilfe. Verschwindet die Meldung an der Anlage, verschwindet auch die
Anzeige.

<a id="stoerspeicher"></a>

**Meldungsliste.** Führt das Bediengerät eine Meldungsliste, steht sie in der
Karte „Meldungen“ und in der Wartung unter „Meldungsliste öffnen“. Es ist dieselbe Liste wie am Bediengerät: Jede
Zeile nennt den Klartext, darunter Gerät, Art, Code und Zeit. Ein Tippen öffnet das
Detail mit den Tasten, die für den Eintrag gelten.

| Taste | Wann | Wirkung |
|---|---|---|
| Zurücksetzen | Der Eintrag ist neu. | Die Meldung gilt als erledigt und schließt sich am Bediengerät. Eine Störung am Kessel bleibt bestehen, solange ihre Ursache anliegt. |
| Löschen | Die Störung liegt nicht mehr an. | Der Eintrag verschwindet aus der Liste des Bediengeräts. |
| Störung am Kessel zurücksetzen | Die Störung liegt an, und die Option ist eingeschaltet. | Steuerungen ab Fassung 2 heben damit die Störung am Kessel auf, wie mit der Taste „Zurücksetzen“ an ihrem Bediengerät. |

Das Zurücksetzen am Kessel ist ab Werk ausgeschaltet. Die Option „Störungen am Kessel
zurücksetzen erlauben“ steht in den
[Einstellungen](#einstellungen-im-panel) unter „Oberfläche“. Sie gilt für die ganze Anlage und bleibt über Updates
erhalten. Zurücksetzen sollte nur, wer die Ursache kennt und behoben hat. Jede
Aktion steht mit dem auslösenden Benutzer im Logbuch.

**Steuerung.** Was man an der Anlage wirklich verstellt: Sollwert des
Heizkreises, Eco und Comfort als befristete Übersteuerung, die Betriebswahl
von Heizkreis und Puffermodul, Warmwasser mit Sollwert und Einmalladung, dazu die Tasten am Kessel. Wo ein
Fehlgriff Arbeit macht oder Brennstoff kostet, kommt vorher eine Rückfrage.
Die [Behaglichkeitskorrektur](#behaglichkeitskorrektur) am Heizkreis verschiebt den
Raumsollwert dauerhaft um bis zu 3 K nach oben oder unten.

Im Bild läuft dabei beides mit: Am Heizkreis steht „Vorgabe noch bis 10:09"
samt „abbrechen" — ein von Hand verschobener Sollwert überstimmt das
Zeitprogramm nur auf Zeit. Und die Warmwasserkarte zeigt eine **laufende
Einmalladung**: Die Betriebsart meldet „Warmwasser Einmalladung", die Taste
heißt so lange „Warmwasser laden abbrechen". Erkannt wird das an der
Betriebsart oder an der Freigabe der Einmalladung. Die Freigabe steht bis zum
Ende der Ladung auf Ja, auch wenn eine Vorgabe auf Zeit die Betriebsart belegt.
Steht der Heizkreis auf Standby, Absenkbetrieb oder im Urlaubsprogramm, nennt die
Karte, dass die Steuerung kein Warmwasser lädt.

**Automatik.** Ein Sonnentag im Winter: Die Automatik hat am Morgen die
Sonnenquote geprüft und den Sollwert bis zum Nachmittag abgesenkt. Die Kacheln
zeigen Außentemperatur, Sonne und die Räume gegen ihr Ziel. Darunter steht der
Tagesverlauf mit Stundenraster und Vorschau auf morgen und übermorgen.

**Wartung.** Steht etwas an, nennt es oben die Karte „Zu tun“: fällige Pflege, einen
knappen Vorrat, eine anliegende Meldung, einen fälligen Neustart des InfoWIN
Touch oder einen Ausfall von Modbus TCP. An der BioWIN 2 steht dort auch, wenn die Freigabezeit die Saugzuführung
länger sperrt, als eine Füllung bei Nennleistung reicht. Die Taste in der Zeile
öffnet das passende Fenster oder die Übersicht. Darunter stehen Pflege,
Brennstoff, Meldungen und Zählerstände. **Meldungen** zählt je Störung, wie oft sie
in den letzten zwölf Monaten kam, auch wenn die Liste am Bediengerät leer ist.
„Meldungsliste öffnen“ zeigt die einzelnen Einträge.
Die Zählerstände sind anfangs offen, Abruf und Menüansicht zugeklappt. Der Kopf nennt den Stand, ein Tipp darauf klappt
die Karte auf oder zu. So bleibt sie, bis der Browser-Tab geschlossen wird.

<a id="lager"></a>

Die Karte **Pflege** zeigt, wann Reinigung, Wartung und Entleerung fällig sind.
Der farbige Teil des Balkens zeigt, wie viel Zeit noch bleibt. Im Fenster einer
Kachel stehen unter „Zuletzt erledigt“ die erledigten Tage, neueste zuerst, je mit dem Vermerk
„automatisch“ oder „von Hand“. Dort lässt sich ein Tag wieder löschen.
„Datum nachtragen“ fügt einen weiteren Tag hinzu oder ändert den letzten. An einer AeroWIN steht dort der Tag der letzten
Verdampferreinigung. „Verdampfer gereinigt“ trägt den heutigen Tag ein. Unter
„Läuft von selbst“ nennt die Karte an der BioWIN 2 den Tag der nächsten
Ascheaustragung.

Die Karte **Brennstoff** zeigt den Vorrat im Lager, den Vorratsbehälter und den
Brennstoff. Der Verbrauch steht bei den Zählerständen. Der Sensor „Brennstoffenergie“
zählt ihn in kWh; im Energie-Dashboard lässt er sich als Gasquelle eintragen. Im Fenster des Vorrats klappt „Lieferungen“ die Liste auf, neueste zuerst, mit
Tasten zum Bearbeiten und Löschen. Darunter stehen die Kosten je Kalenderjahr,
gesamt und je Einheit. Unter „Details“ steht der Tag, bis zu dem der Vorrat reicht. Er rechnet im
Herbst den kommenden Winter mit ein. Von September bis April steht daneben, sobald
genug Heiztage vorliegen, eine Spanne für kaltes und mildes Wetter.

Unter „Anpassen“ stehen drei Eingaben:

- **Geliefert:** hält eine Lieferung oder eine eigene Befüllung fest, mit
  Menge, auf Wunsch dem Rest davor, Preis, Lieferant und Liefertag. Führt das Lager
  Tonnen, lässt sich die Menge auch in Säcken angeben, mit 15 kg, 12,5 kg oder
  eigenem Gewicht je Sack.
- **Im Lager:** trägt ein, was gerade im Lager liegt.
- **Verbrauch:** gleicht die Berechnung in Prozent an den tatsächlichen Verbrauch an.

An einem Kessel oder Ofen, der als Wärmequelle eingerichtet ist, steht in der
Karte Brennstoff je Sackgröße eine Taste. Ein Tipp bucht einen eingefüllten
Sack, und der Pfeil daneben nimmt einen Sack von heute zurück, etwa nach einem
Fehldruck. Die Karte Pflege zählt für eine solche Quelle die Betriebsstunden bis
zur Reinigung selbst. Im Fenster „Reinigung
eintragen“ übernimmt „Reststunden“ den Stand vom Gerät. „Erledigt“ setzt den
Rest wieder auf das Intervall.

<a id="zeitprogramme"></a>

**Zeitprogramme.** Je Heizkreis, Warmwasser und Puffer steht groß, was gerade gilt
und bis wann. Der Balken darunter zeigt den heutigen Tag. Gleiche Temperaturen haben
überall dieselbe Farbe.

Darunter steht je Block wie „Mo–Fr“ oder „Sa, So“ eine Zeile. Ein Tipp klappt ihre
Schaltzeiten auf, dort stehen auch „Bearbeiten“ und „Umbenennen“. Mehrere Programme
lassen sich im Auswahlfeld ansehen. Umgestellt wird erst mit „Aktivieren“ und nach
einer Rückfrage.

Bearbeitet wird in Blöcken und gespeichert als ganzes Programm, so wie die Anlage
es führt. Dabei lässt sich eine eigene Bezeichnung wie „Übergangszeit“ vergeben.
Sie steht hinter dem Namen des Programms.
Sind die Fachparameter aktiv, steht beim Programm der Zirkulation auch, wie lange die Pumpe jeweils läuft und pausiert.

**Hilfe.** Themen wie „Raumtemperatur“, „Warmwasser“ oder „Wartung“ führen direkt zur
passenden Karte. Bei mehreren Heizkreisen fragt HeatNexus vorher, welcher gemeint ist.
Angezeigt wird nur, was die Anlage hat. Die Suche findet Aufgaben auch mit Wörtern aus
dem Alltag, zum Beispiel „duschen“ oder „Asche“. Unter „Begriffe“ stehen die Erklärungen
aller Werte.

Am Handy wechselt ein Wisch nach links oder rechts den Reiter.

<a id="automatik"></a>

## Automatik

Der Reiter **Automatik** zeigt je Heizkreis Zustand, Begründung, Tagesverlauf,
Protokoll und Einstellungen. Wie sie entscheidet und was sie an die Steuerung
schreibt, steht unter [Automatik](#automatik).
Bei mehreren Heizkreisen wählst du den Kreis oben wie die Anlage. Die Wahl
bleibt für deinen Benutzer gespeichert.

## Auswertung

Der Reiter **Auswertung** zeigt, wie Heizkreise und Kessel über die Tage
arbeiten. Jeder Kennwert nennt sein Ergebnis und wie verlässlich es ist. Solange
zu wenige Tage vorliegen, steht dort „Sammelt noch Tage.“ Beim ersten Start
rechnet HeatNexus die vergangenen Tage aus der Langzeitstatistik nach.

| Teil | Kennwerte |
|---|---|
| Heizkreis | Wärmespeicher, gemessene Heizgrenze, Räume am Ziel, Nachtabsenkung, Vorlauf unter Soll |
| Kessel | Brennerläufe, Wirkung der Automatik, Energie je Heizgradtag, höchste Kesseltemperatur (ab BioWIN 2, PuroWIN) |

Kennwerte ohne Ergebnis stehen zugeklappt am Ende der Karte. Die Zeile darüber
nennt ihre Zahl, ein Tipp klappt sie auf.

Die Kachel **Brennerläufe** zeigt, wie lange der Brenner je Start im Mittel
läuft, und darunter die letzten Läufe; je breiter ein Stück, desto länger der
Lauf. Das Fenster zeigt die Betriebsstunden je Tag. Unter „Letzte Läufe“ steht die Liste mit Beginn, Dauer und, soweit bekannt,
Zündphase, Ausbrand, Anforderung und dem Grund für das Ende. An der BioWIN 2 ist ein Lauf unter 60 Minuten gelb, wenn keine Ursache
bekannt ist.

Jedes Fenster ist gleich aufgebaut: Wert, Bild und darunter die Einzelheiten.
Ein Tipp auf eine Überschrift klappt sie zu.
Vergleichswerte, Quelle und Verlässlichkeit stehen unter „Details“.

Jeder Kennwert steht auch als Sensor bereit. Auffällige Ergebnisse lassen sich
auf Wunsch als Hinweis in der Seitenleiste melden.

Die Spur unter einer Zahl trennt Menge und Bewertung. Mengen wie Laufzeit oder
Starts stehen in einer Farbe; je kräftiger, desto mehr. Grün und Gelb bewerten
wie der Punkt neben dem Namen: Grün liegt im Ziel, Gelb zeigt einen Hinweis.
Im Windhager-Stil stehen Mengen in Grau, weil Rot dort die Auswahl zeigt.

Oben in der Karte stehen die Kennwerte mit Hinweis, je mit Ort und kurzem
Grund. Ein Tipp auf eine Zeile führt zur Kachel. Einen Hinweis kannst du für
deinen Benutzer ausblenden; er zählt dann nicht mehr mit, bis du ihn unter
„ausgeblendet“ wieder zeigst. Sobald der Hinweis nicht mehr ansteht, endet das
Ausblenden, und ein späterer Hinweis erscheint wie neu.

Unter „Ansicht bearbeiten“ stellst du Kacheln breiter oder schmaler. Eine breite
Kachel nennt unter der Spur den Zeitraum; „Brennerläufe“ ist von Anfang an breit.

### Strompreis und Heizkosten

Die Karte „Strom und Heizkosten“ steht an Anlagen mit Wärmepumpe oder Hybridmanager und braucht
einen eingetragenen [Strompreis](#strompreis). Gibt es erst einen der beiden Teile, trägt sie dessen
Namen. „Heizkosten“ erscheint, sobald die ersten Werte gezählt sind. „Strompreis“ erscheint an einer Wärmepumpe ohne Hybridmanager nur mit einem Preis aus
einer Entität, am Hybridmanager auch mit einem festen Preis.

**Strompreis** zeigt den Endpreis, bei einem Preis aus einer Entität je Stunde für heute und morgen. An einer Wärmepumpe sind günstige
und teure Stunden gefärbt, dazu steht das nächste günstige Fenster. An einem Hybridmanager zeigt der
Teil den Preis, bis zu dem Strom günstiger heizt als Pellets. Weitere Tage erscheinen als Prognose,
wenn die Quelle sie liefert.

**Heizkosten** zeigt, was Wärmepumpe und Pellets heute, im Monat und im Jahr gekostet haben, samt
Preis je kWh Wärme. Den Strom rechnet HeatNexus mit dem Preis der Stunde ab. Die AeroWIN DELUXE
zählt ihn selbst; an der BioWIN Hybrid lässt sich in den Einstellungen ein Stromzähler wählen. Ohne
Zähler rechnet HeatNexus den Strom aus Wärmemenge und COP und schreibt „geschätzt“ dazu. Für Pellets
gilt der Preis, der am Hybridmanager eingestellt ist. Ohne ihn gilt der Preis der letzten Lieferung
aus dem Reiter „Wartung“.

### So rechnet die Auswertung

Die Hilfe an den Kacheln sagt, was ein Wert bedeutet. Hier steht, wie er entsteht.

| Kennwert | Rechenweg |
|---|---|
| Wärmespeicher | Zeitkonstante des Hauses aus Stunden ohne Heizung. Eine Messung über wenige Stunden erfasst vor allem die schnellen Anteile, deshalb liegt der Wert nach DIN V 18599-2 meist höher. |
| Gemessene Heizgrenze | Ob der Heizkreis heizt, zeigt der Vorlauf-Sollwert. Absenkzeiten, Eco/Comfort, geänderte Sollwerte und Tage mit Eingriffen der Automatik zählen nicht, ebenso alles vor der letzten Änderung von `TA Heizbetrieb`. |
| Nachtabsenkung | Es zählen Nächte mit 5 bis 15 °C außen, jeweils am Ende der Absenkung. |
| Brennerläufe, Laufzeit je Start | Zähler der Steuerung für Brennerstarts und Betriebsstunden. Tage mit Notbetrieb oder Störung zählen nicht. Den Richtwert von einer Stunde nennt Paradigma, eine Norm gibt es nicht. |
| Brennerläufe, einzelne Läufe | Ein Lauf dauert von der Flammenstabilisierung bis zum Ende des Ausbrands. Läufe mit bekannter Ursache zählen nicht zum Anteil unter der Minimalen Laufzeit. Einige Gründe und Zeiten erscheinen nur, wenn die nötigen Werte abgerufen werden. |
| Höchste Kesseltemperatur | Höchster Wert je Heiztag in Modulation. An der BioWIN 2 erscheint ein Hinweis, wenn nach sieben Heiztagen kein Lauf 60 °C erreicht hat. An BioWIN 2 und PuroWIN erscheint er mit freigegebener Werksebene auch, wenn der Kessel in den letzten sieben Tagen am Stück länger als die halbe Zeit aus `37/20` Kesselminimaltemperatur wird nicht erreicht weniger als 5 K über `37/46` Sollwert für Error 3980 lag. |
| Energie je Heizgradtag | Wärme aus Kesselleistung und Nennleistung, ohne den Sockel an Tagen ohne Heizen. Gradtage nach VDI 3807: 20 °C minus Tagesmittel, unter 15 °C in Deutschland und unter 12 °C in Österreich und der Schweiz. Ein Heiztag einer mitversorgten Anlage zählt mit. |
| Wirkung der Automatik | Brennerstarts je Gradtag in Wochen mit und ohne Eingriffe. Ein Ergebnis erscheint, wenn die 95-%-Spanne die Null ausschließt; in den ersten Wochen kann es trotzdem Zufall sein. |
| Abgastemperatur | Abgas- minus Kesseltemperatur bei ruhiger Modulation, je Leistungsstufe. Mit O2-Signal kommt der Mehrverlust nach Siegert dazu. Ohne Fühler im Heizraum gelten 20 °C Raumluft. |
| Wärmepumpe | Der Gütegrad vergleicht die Arbeitszahl mit einer idealen Maschine (Carnot). Verglichen werden je 5 K Lufttemperatur die letzten 28 Tage mit den Tagen nach der Reinigung. Es zählen Tage mit mindestens 4 Stunden Heizbetrieb, ein Hinweis braucht sieben Tage je Stufe. Abtauen zählt mit. Warmwasser zählt nur mit, wenn die Wärmepumpe den Strom nicht getrennt erfasst. |
| Puffer | Schwelle: Puffertemperatur-Sollwert minus halbe Hysterese. Ohne Sollwert gilt die Solltemperatur der externen Wärmeanforderung plus halbe Hysterese. Steigt der Sollwert über die Temperatur oben, beginnt die Anforderung sofort. |
| Vorrat | BioWIN und LogWIN zählen Verbrauch oder Anheizvorgänge selbst. Ab Werk gilt für den LogWIN der Füllraum des LogWIN Premium. Sonst rechnet HeatNexus aus erzeugter Wärme, Heizwert nach LWF-Merkblatt 12 und 80 % Wirkungsgrad. |
| Pflegetermin | Mit einem Jahr Verlauf aus den Betriebsstunden des Vorjahrs, sonst aus der Abnahme der letzten 14 Tage. Zählt HeatNexus selbst, gilt nur die Zeit, in der die Quelle Wärme liefert. |
| Ascheaustragung | BioWIN 2 mit freigegebener Serviceebene: Rest laut Steuerung geteilt durch den Verbrauch je Tag aus den letzten 14 Tagen. |

## Abruf im Reiter Wartung

Die Karte **Abruf** im Reiter „Wartung“ zeigt, wie HeatNexus die Steuerung
abfragt. Sie nennt das [Profil](#profil-standard-schongang-oder-individuell) und wie oft
HeatNexus Messwerte, Betriebswerte und Einstellwerte liest.

Zugeklappt nennt der Kopf das Profil und, ob Werte über Modbus TCP kommen. Ein
Ausfall von Modbus TCP und ein fälliger Neustart des InfoWIN Touch stehen dort als
Hinweis. Sobald ein Neustart fällig wird, öffnet sich die Karte von selbst.

Aufgeklappt steht darin außerdem:

- **[Modbus TCP](#modbus-tcp):** was zu tun ist, wenn es einen Vorteil bringt und
  noch nicht nutzbar ist.
- **[InfoWIN Touch](#infowin-touch):** die gezählten Abfragen und das
  voraussichtliche Datum des Neustart-Hinweises.
- **Tabelle je Gerät:** wie viele Abfragen ein Durchlauf kostet. Daran ist
  abzulesen, wo das Abschalten nicht gebrauchter Entitäten am meisten spart.
- **[Menüansicht](#ebene-auf-zeit):** wie oft heute eine neue Sitzung begann, auch
  nach „Schließen“; die Rückkehr in eine laufende Sitzung zählt nicht. Zu Beginn
  jeder Sitzung fragt HeatNexus alle Menüs des Geräts einmal ab.

An einem InfoWIN Touch mit Software 2.x lassen sich dort im Abschnitt
„Sparbestand“ Thermostat, Automatik, Auswertung und Brennstoff abwählen. Eine
Tabelle rechnet bei jedem Häkchen Abfragen, Abstand der Werte und Tage bis zum
Hinweis vor. Übernehmen können nur Administratoren; die Entitäten werden
deaktiviert, nicht gelöscht.

<a id="ebene-auf-zeit"></a>

## Menüansicht

Die Menüansicht zeigt die Bedienebenen eines Geräts wie das Bediengerät: Info-,
Betreiber-, Service- und Werksebene. Service- und Werksebene enthalten
Fachparameter wie Heizkurve, Grenzwerte, Verbrennung und Antriebe; ihre
Entitäten sind ab Werk deaktiviert. Zum Nachsehen oder für eine einzelne
Änderung öffnet das Panel die Ebenen auf Zeit, ohne Entitäten anzulegen.
Änderungen an Service- und Werksebene gehören in die Hand von Fachkundigen,
weil falsch gesetzte Werte den Betrieb der Anlage stören können.

**Öffnen.** Im Reiter „Wartung“ steht die Karte „Menüansicht“, aufgeklappt mit
einer Zeile je Gerät. Sie öffnet Info- und Betreiberebene wie am Bediengerät, für alle
Nutzer. Service- und Werksebene sehen nur Administratoren; vor dem ersten
Wechsel dorthin steht eine Warnung. Alternativ hält man den Reiter „Wartung“
drei Sekunden gedrückt und öffnet direkt die Serviceebene. „Neu lesen“ holt die
Werte des gezeigten Menüs sofort von der Anlage; danach ruht die Taste zehn
Sekunden.

**Aufnehmen.** Administratoren übernehmen einzelne Werte mit „Aufnehmen“ als
Entität in Home Assistant und nehmen sie ebenso wieder heraus. Neben jedem Wert
steht, wie viele Abfragen je Durchlauf er kostet. Die Wahl gilt mit dem Ende
der Sitzung; Herausgenommenes bleibt aus, auch wenn der Sparbestand neu
abgleicht. Werte der Werksebene bleiben nur lesbar.

**Lesen.** Die Menüansicht erscheint als eigener Reiter „Menüs“, und jeder Wert
erscheint, sobald HeatNexus sein Menü gelesen hat. Liefert die Steuerung nach
fünf Minuten nicht alle Menüs, erscheint eine Meldung, und die fehlenden liest
HeatNexus beim nächsten Auffrischen nach. Solange die Ansicht offen ist, liest
HeatNexus die gewählte Ebene alle 30 Sekunden neu, je Menü eine Abfrage. Ist
die Ansicht verlassen, fragt die Sitzung nichts mehr ab. Hat die Anlage mehrere
Geräte, wechselt man oben über eine Leiste zum nächsten.

**Ändern.** Einstellwerte der Betreiberebene ändern alle Nutzer, die der
Serviceebene nur Administratoren. Ein Tipp auf einen Wert öffnet die Eingabe mit
dem Bereich, den die Steuerung erlaubt, und eine Rückfrage nennt den bisherigen
und den neuen Wert.

Danach liest HeatNexus den Wert zurück, und jede Änderung steht mit dem Benutzer
im Logbuch. Lehnt die Steuerung einen Wert ab, nennt die Meldung ihren Grund.
Meldet sie den neuen Wert beim Zurücklesen nicht, steht am Wert „Nicht
bestätigt“, bis HeatNexus ihn neu liest. Eine Entität desselben Werts zeigt die
Änderung mit ihrem nächsten Abruf.

Nur lesbar bleiben:

- Werte der Infoebene
- Werte mit Schreibschutz der Steuerung oder ohne Bereichsangabe
- die Werte des Estrichprogramms
- die ganze Werksebene; sie trägt dafür das Abzeichen „Nur lesen“

**Dauer.** Die Sitzung endet mit „Schließen“ in der letzten offenen Ansicht,
15 Minuten nachdem die Ansicht verlassen wurde, und spätestens 60 Minuten nach
dem Öffnen. „Verlängern“ setzt diese 60 Minuten neu. Ohne aufgenommene Werte
bleiben danach weder Entitäten noch zusätzliche Abfragen zurück. Liefert eine
Steuerung keine Menüs, lässt sich die Menüansicht dort nicht öffnen.

## Fenster „Darstellung“

Das Fenster gilt nur für den eigenen Benutzer. Ein Klick zeigt die Wahl sofort,
„Übernehmen“ speichert sie.

Eine Vorschau zeigt jede Wahl an Kopfzeile, Reitern, einem Zeitprogramm, einer
Kachel und den Tasten. Bei genug Platz steht sie rechts neben der Auswahl und
bleibt beim Blättern stehen. Die runde Taste am Rand klappt sie ein, und sie
bleibt eingeklappt, bis derselbe Benutzer sie wieder öffnet. In einem schmalen
Fenster, etwa am Handy, steht oben ein Streifen mit Kopfzeile, Wert, Haupttaste
und Zeitprogramm.

- **Farbsatz und Helligkeit:** Der Farbsatz färbt Oberfläche und Schaubild,
  die Helligkeit wählt seine dunkle oder helle Fassung. `Automatisch` folgt
  Home Assistant. Beim Farbsatz „Home Assistant“ gelten dessen Farben, die
  Helligkeit ist dann ausgegraut.
- **Schaubild:** Bei wenig Platz brechen die Anlagenteile in Reihen um oder
  werden kleiner. Die Größe je Anlagenteil lässt sich wählen.
- **Werte:** Die Zahlen stehen im Bild oder in Kästen darunter. `Automatisch`
  wählt die Kästen, sobald ein Anlagenteil schmaler als 100 px steht.
- **Beschriftung:** Farbfelder legen Hintergrund und Schrift fest, das Feld mit
  der Pipette nimmt jede andere Farbe. Sind beide kaum zu unterscheiden, erscheint ein
  Hinweis.
- **Zeitprogramme, Farben:** Vier Skalen färben die Balken nach der Temperatur.
  Bei „Eigene Farben“ wählst du je eine Farbe für kühl, normal und warm. Sie
  erscheinen wie gewählt und gehen nur kurz ineinander über.

## Eigene Werte über Labels

Auch Werte, die nicht von der Heizung stammen, lassen sich anzeigen. Vergib der
Entität in Home Assistant ein Label (Einstellungen → Bereiche, Labels & Zonen)
und wähle dieses Label in den Einstellungen der Integration unter „Labels in
der Oberfläche zeigen". Jedes gewählte Label wird zu einer eigenen Karte in der
Übersicht. Sie lässt sich verschieben, verbreitern und ausblenden wie jede
andere Karte.

Jede Person sieht in einer Karte nur, was ihre Rechte in Home Assistant
erlauben: Werte ohne Leserecht fehlen darin.

Der Reiter **Verlauf** fehlt im Rundgang. Er benutzt die Verlaufskarte von
Home Assistant, und die zeichnet nur mit einer laufenden Anlage dahinter. Eine
leere Karte im Bild würde also etwas Falsches zeigen.

## Wie das Bild entsteht

Es ist **kein Nachbau**. Aufgenommen wird `frontend/heatnexus-panel.js` selbst,
mit `frontend/stil.js` und seinen Teilen unter `frontend/stil/`, in einem kopflosen Browser:

- Die Aufteilung rechnet `panel.panel_daten` über eine Beispielanlage
  (`tools/beispielanlage.py`) — dieselbe, aus der auch das Anlagenschaubild im
  README entsteht.
- Die Zustandstabelle von Home Assistant wird nachgebildet. Je Auftritt lassen
  sich einzelne Zustände überschreiben; so entsteht die Störung.
- Die Oberfläche hängt an genau einem fremden Element, `ha-icon`. Es wird mit
  den Symbolpfaden bedient, die das installierte Home-Assistant-Frontend
  mitbringt — die Symbole sind also die echten, nicht nachgezeichnet.

```bash
python tools/build_panel_rundgang.py
```

Damit kann das Bild nicht veralten wie ein von Hand gemachter Bildschirmabzug:
Ändert sich die Oberfläche, ändert sie sich beim nächsten Lauf mit.

**Erfundene Werte, echte Struktur.** Kein Datenpunkt im Bild stammt von einer
Anlage; Namen und Adressen sind die der Geräte-Datenbank, die Zahlen sind
gewählt.
