# Oberfläche
{: #oberflche}

HeatNexus hat eine eigene Seite in der Seitenleiste von Home Assistant. Am Handy wechselst
du mit einem Wisch nach links oder rechts den Reiter. Die Bilder zeigen Beispielwerte.

## Übersicht
{: #uebersicht}

<a id="was-der-rundgang-zeigt"></a>

{% include bild.html name="uebersicht-computer" breite=1280 hoehe=800 alt="Übersicht mit Schaubild, Systemstatus, Heizkreis und Warmwasser" %}

Neben dem Schaubild steht der Systemstatus mit Betriebszustand, Abgastemperatur,
Brennstoff, Vorratsbehälter und den Restlaufzeiten. Plaketten zeigen eine Störung, einen
Sonderbetrieb wie Kaminkehrer und die Verbindung zur Steuerung. Für Automationen meldet
das der Sensor **Anlagenzustand**.

An einem Heizkreis änderst du mit „−“ und „+“ die Raumtemperatur auf Zeit, am Warmwasser
startet „Jetzt laden“ eine Ladung. Im Standby steht dort stattdessen „Betriebswahl
ändern“.

### Anordnung
{: #anordnung}

Unter „Anordnung“ passt du die Seite je Anlage an. Die Zeilen und Erzeuger des
Systemstatus ordnest du mit den Pfeilen oder durch Ziehen, ebenso die Tasten des
Schnellzugriffs. Mit „+ Taste“ wählst du die Tasten aus, mit „+ Wert“ die Werte im
Systemstatus und an den Kacheln. „Standard wiederherstellen“ verwirft die eigene Wahl.

Ohne eigene Wahl zeigt der Schnellzugriff bis zu zwölf Tasten, darunter Kaminkehrer und
Reinigung.

### Im Blick

Die Karte „Im Blick“ zeigt ausgewählte Kennwerte aus Auswertung und Wartung. Ohne eigene
Wahl stehen dort ein eingetragener Vorrat, die nächste Pflege und jeder Kennwert mit
Hinweis. Im Fenster eines Kennwerts nimmt der Schalter „In Übersicht zeigen“ ihn auf oder
wieder heraus. Möglich sind bis zu 24 Werte je Anlage. Die Wahl gilt je Benutzer.

### Meldungen
{: #stoerung}

Liegt eine Meldung an, wechselt die Plakette von „Anlage in Ordnung“ auf „Info-Meldung
anliegend“ (Blau), „Fehler-Meldung anliegend“ (Gelb) oder „Alarm-Meldung anliegend“ (Rot).
Die Karte „Meldungen“ zeigt den Text des Herstellers und was zu tun ist. Verschwindet die
Meldung an der Anlage, verschwindet auch die Anzeige.

Eine Nachricht aufs Handy schickt die Vorlage [Störung melden](VORLAGEN#strung-melden).

### Meldungsliste
{: #stoerspeicher}

Führt das Bediengerät eine Meldungsliste, steht sie in der Karte „Meldungen“ und in der
Wartung unter „Meldungsliste öffnen“. Ein Tipp auf eine Zeile öffnet das Detail mit den
Tasten, die für den Eintrag gelten.

| Taste | Wann | Wirkung |
|---|---|---|
| Zurücksetzen | Der Eintrag ist neu. | Die Meldung gilt als erledigt und schließt sich am Bediengerät. Eine Störung am Kessel bleibt bestehen, solange ihre Ursache anliegt. |
| Löschen | Die Störung liegt nicht mehr an. | Der Eintrag verschwindet aus der Liste des Bediengeräts. |
| Störung am Kessel zurücksetzen | Die Störung liegt an, und die Option ist eingeschaltet. | Steuerungen ab Fassung 2 heben damit die Störung am Kessel auf, wie mit der Taste „Zurücksetzen“ an ihrem Bediengerät. |

Das Zurücksetzen am Kessel ist ab Werk ausgeschaltet. Die Option „Störungen am Kessel
zurücksetzen erlauben“ steht in den [Einstellungen](EINRICHTUNG#einstellungen-im-panel)
unter „Oberfläche“. Sie gilt für die ganze Anlage und bleibt über Updates erhalten. Setze
eine Störung nur zurück, wenn du die Ursache kennst und behoben hast. Jede Aktion steht
mit dem auslösenden Benutzer im Logbuch.

Löschen darf ab Werk jeder Benutzer. Unter „Meldungen löschen dürfen“ in den
[Einstellungen](EINRICHTUNG#einstellungen-im-panel) lässt es sich auf einzelne Benutzer
beschränken; Administratoren dürfen es immer. Das Feld erscheint, sobald es Benutzer ohne
Administratorrechte gibt.

## Steuerung
{: #steuerung}

{% include bild.html name="steuerung-handy" breite=390 hoehe=844 alt="Steuerung am Handy mit Raumtemperatur, Solltemperatur und Warmwasser" %}

Hier änderst du den Sollwert des Heizkreises, Eco und Comfort, die Betriebswahl von
Heizkreis und Puffermodul und das Warmwasser. Dazu kommen die Tasten am Kessel. Kostet ein
Fehlgriff Arbeit oder Brennstoff, fragt HeatNexus vorher nach.

Ein von Hand geänderter Sollwert gilt nur auf Zeit. Am Heizkreis steht dann „Vorgabe noch
bis …“ mit der Taste „abbrechen“. Dauerhaft verschiebt ihn die
[Behaglichkeitskorrektur](VORLAGEN#behaglichkeitskorrektur) um bis zu 3 K nach oben oder
unten.

Während einer Einmalladung heißt die Taste am Warmwasser „Warmwasser laden abbrechen“.
Steht der Heizkreis auf Standby, Absenkbetrieb oder im Urlaubsprogramm, lädt die Steuerung
kein Warmwasser; das steht dann auch auf der Karte.

## Automatik
{: #reiter-automatik}

{% include bild.html name="automatik-computer" breite=1280 hoehe=800 alt="Automatik mit Sonnenquote, Räumen und Tagesverlauf" %}

Der Reiter zeigt je Heizkreis Zustand, Begründung, Tagesverlauf, Protokoll und
Einstellungen. Bei mehreren Heizkreisen wählst du den Kreis oben. Wie die Automatik
entscheidet, steht im Kapitel [Automatik](AUTOMATIK).

## Auswertung
{: #auswertung}

Die Auswertung zeigt, wie Heizkreise und Kessel über die Tage arbeiten. Solange zu wenige
Tage vorliegen, steht dort „Sammelt noch Tage.“ Beim ersten Start rechnet HeatNexus die
vergangenen Tage aus der Langzeitstatistik nach.

| Teil | Kennwerte |
|---|---|
| Heizkreis | Wärmespeicher, gemessene Heizgrenze, Räume am Ziel, Nachtabsenkung, Vorlauf unter Soll |
| Kessel | Brennerläufe, Wirkung der Automatik, Energie je Heizgradtag, höchste Kesseltemperatur (ab BioWIN 2, PuroWIN) |

Ein Tipp auf eine Kachel öffnet die Einzelheiten. Vergleichswerte, Quelle und
Verlässlichkeit stehen dort unter „Details“. Kennwerte ohne Ergebnis stehen zugeklappt am
Ende. Wie ein Wert entsteht, steht unter [So rechnet die
Auswertung](REGELUNG#so-rechnet-die-auswertung).

Grün liegt im Ziel, Gelb zeigt einen Hinweis. Mengen wie Laufzeit oder Starts stehen in
einer Farbe; je kräftiger, desto mehr. Im Windhager-Stil sind sie grau, weil Rot dort die
Auswahl zeigt.

Die Kennwerte mit Hinweis stehen oben in der Karte. Einen Hinweis kannst du für deinen
Benutzer ausblenden und unter „ausgeblendet“ wieder zeigen. Steht er nicht mehr an, endet
das Ausblenden. Auf Wunsch meldet HeatNexus auffällige Ergebnisse auch in der
Seitenleiste. Jeder Kennwert steht außerdem als Sensor bereit.

**Brennerläufe** zeigt, wie lange der Brenner je Start im Mittel läuft, und darunter die
letzten Läufe. Im Fenster stehen die Betriebsstunden je Tag und eine Liste mit Beginn,
Dauer und, soweit bekannt, Zündphase, Ausbrand, Anforderung und dem Grund für das Ende. An
der BioWIN 2 ist ein Lauf unter 60 Minuten gelb, wenn keine Ursache bekannt ist.

Unter „Anordnung“ stellst du Kacheln breiter oder schmaler.

### Strompreis und Heizkosten

Die Karte „Strom und Heizkosten“ steht an Anlagen mit Wärmepumpe oder Hybridmanager und
braucht einen eingetragenen [Strompreis](EINRICHTUNG#strompreis). Gibt es erst einen der
beiden Teile, trägt sie dessen Namen. „Heizkosten“ erscheint, sobald die ersten Werte
gezählt sind. „Strompreis“ erscheint an einer Wärmepumpe ohne Hybridmanager nur mit einem
Preis aus einer Entität, am Hybridmanager auch mit einem festen Preis.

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

## Wartung
{: #wartung}

Oben steht unter „Zu tun“, was ansteht: fällige Pflege, ein knapper Vorrat, eine Meldung,
ein fälliger Neustart des InfoWIN Touch oder ein Ausfall von Modbus TCP. An der BioWIN 2
erscheint dort auch, wenn die Freigabezeit die Saugzuführung länger sperrt, als eine
Füllung bei Nennleistung reicht. Die Taste in der Zeile öffnet das passende Fenster.

**Meldungen** zählt je Störung, wie oft sie in den letzten zwölf Monaten kam, auch wenn die
Liste am Bediengerät leer ist.

### Pflege
{: #pflege}

{% include bild.html name="pflege" breite=352 hoehe=410 alt="Karte Pflege mit Tagen bis Asche, Hauptreinigung und Wartung" %}

Die Karte zeigt, wann Reinigung, Wartung und Entleerung fällig sind. Im Fenster einer
Kachel stehen unter „Zuletzt erledigt“ die erledigten Tage mit dem Vermerk „automatisch“
oder „von Hand“. Dort löschst du einen Tag oder trägst mit „Datum nachtragen“ einen nach.

An einer AeroWIN steht hier die letzte Verdampferreinigung; „Verdampfer gereinigt“ trägt
den heutigen Tag ein. An der BioWIN 2 nennt „Läuft von selbst“ den Tag der nächsten
Ascheaustragung.

### Brennstoff
{: #lager}

Die Karte zeigt den Vorrat im Lager, den Vorratsbehälter und den Brennstoff. Unter
„Anpassen“ stehen drei Eingaben:

- **Geliefert:** hält eine Lieferung oder eine eigene Befüllung fest, mit
  Menge, auf Wunsch dem Rest davor, Preis, Lieferant und Liefertag. Führt das Lager
  Tonnen, lässt sich die Menge auch in Säcken angeben, mit 15 kg, 12,5 kg oder
  eigenem Gewicht je Sack.
- **Im Lager:** trägt ein, was gerade im Lager liegt.
- **Verbrauch:** gleicht die Berechnung in Prozent an den tatsächlichen Verbrauch an.

Im Fenster des Vorrats stehen die Lieferungen und die Kosten je Kalenderjahr. Unter
„Details“ steht der Tag, bis zu dem der Vorrat reicht; im Herbst ist der kommende Winter
eingerechnet. Von September bis April kommt eine Spanne für kaltes und mildes Wetter dazu,
sobald genug Heiztage vorliegen.

Ist in den [Einstellungen](EINRICHTUNG#einstellungen-im-panel) eine Entität mit dem
Pelletpreis gewählt, kommen der heutige Preis, sein Abstand zur letzten Lieferung und die
Kosten einer gleich großen Lieferung dazu. „Bestellen bis“ nennt den letzten Tag, an dem du
für einen kalten Winter bestellen solltest.

Auch ein eigener Füllstandssensor lässt sich in den Einstellungen unter „Brennstofflager“
zuordnen. Ein messender Sensor ersetzt den gerechneten Vorrat. Ein Schalter für „Min“ oder
„Max“ gleicht ihn ab, sobald er zehn Minuten lang geschaltet ist.

Der Sensor „Brennstoffenergie“ zählt den Verbrauch in kWh. Im Energie-Dashboard trägst du
ihn als Gasquelle ein.

An einem Kessel oder Ofen, der als [Wärmequelle](EINRICHTUNG#waermequellen) eingerichtet
ist, bucht eine Taste je Sackgröße einen eingefüllten Sack. Der Pfeil daneben nimmt einen
Sack von heute zurück. Die Karte Pflege zählt dort die Betriebsstunden bis zur Reinigung
selbst. Im Fenster „Reinigung eintragen“ übernimmt „Reststunden“ den Stand vom Gerät,
„Erledigt“ setzt den Rest wieder auf das Intervall.

### Abruf
{: #abruf-im-reiter-wartung}

Die Karte **Abruf** im Reiter „Wartung“ zeigt, wie HeatNexus die Steuerung abfragt. Sie
nennt das [Profil](EINRICHTUNG#profil-standard-schongang-oder-individuell) und wie oft
HeatNexus Messwerte, Betriebswerte und Einstellwerte liest.

Zugeklappt nennt der Kopf das Profil und, ob Werte über Modbus TCP kommen. Ein
Ausfall von Modbus TCP und ein fälliger Neustart des InfoWIN Touch stehen dort als
Hinweis. Sobald ein Neustart fällig wird, öffnet sich die Karte von selbst.

Aufgeklappt steht darin außerdem:

- **[Modbus TCP](EINRICHTUNG#modbus-tcp):** was zu tun ist, wenn es einen Vorteil bringt und
  noch nicht nutzbar ist.
- **[InfoWIN Touch](EINRICHTUNG#infowin-touch):** die gezählten Abfragen und das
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

### Menüansicht
{: #menansicht}

Die Menüansicht zeigt die Bedienebenen eines Geräts wie das Bediengerät: Info-,
Betreiber-, Service- und Werksebene. Damit siehst du Werte nach oder änderst einen
einzelnen, ohne Entitäten anzulegen. Änderungen an Service- und Werksebene gehören in die
Hand von Fachkundigen, weil falsch gesetzte Werte den Betrieb der Anlage stören können.

**Öffnen.** Im Reiter „Wartung“ steht die Karte „Menüansicht“, aufgeklappt mit
einer Zeile je Gerät. Sie öffnet Info- und Betreiberebene wie am Bediengerät, für alle
Nutzer. Service- und Werksebene sehen nur Administratoren; vor dem ersten
Wechsel dorthin steht eine Warnung. Du kannst auch den Reiter „Wartung“ drei
Sekunden gedrückt halten, um direkt die Serviceebene zu öffnen. „Neu lesen“ holt die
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
Geräte, wechselst du über die Leiste oben zum nächsten.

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

## Zeitprogramme
{: #zeitprogramme}

{% include bild.html name="zeitprogramm" breite=582 hoehe=285 alt="Zeitprogramm eines Heizkreises mit Schaltzeiten je Wochentag" %}

Je Heizkreis, Warmwasser und Puffer steht oben, was gerade gilt und bis wann. Der Balken
zeigt den heutigen Tag. Darunter steht je Block wie „Mo–Fr“ oder „Sa, So“ eine Zeile. Ein
Tipp klappt ihre Schaltzeiten auf, dort stehen auch „Bearbeiten“ und „Umbenennen“.

Mehrere Programme siehst du dir im Auswahlfeld an. Umgestellt wird erst mit „Aktivieren“
und nach einer Rückfrage. Du kannst einem Programm eine eigene Bezeichnung wie
„Übergangszeit“ geben; sie steht hinter seinem Namen.

Sind die Fachparameter aktiv, steht beim Programm der Zirkulation auch, wie lange die Pumpe
jeweils läuft und pausiert.

## Verlauf
{: #verlauf}

Der Reiter zeigt die wichtigsten Werte in der Verlaufskarte von Home Assistant.

## Hilfe
{: #hilfe}

Themen wie „Raumtemperatur“, „Warmwasser“ oder „Wartung“ führen direkt zur passenden Karte.
Die Suche findet Aufgaben auch mit Wörtern aus dem Alltag, zum Beispiel „duschen“ oder
„Asche“. Unter „Begriffe“ stehen die Erklärungen aller Werte.

## Darstellung
{: #fenster-darstellung}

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
{: #eigene-werte-ber-labels}

Auch Werte, die nicht von der Heizung stammen, lassen sich anzeigen. Vergib der
Entität in Home Assistant ein Label (Einstellungen → Bereiche, Labels & Zonen)
und wähle dieses Label in den Einstellungen der Integration unter „Labels in
der Oberfläche zeigen“. Jedes gewählte Label wird zu einer eigenen Karte in der
Übersicht. Sie lässt sich verschieben, verbreitern und ausblenden wie jede
andere Karte.

Jede Person sieht in einer Karte nur, was ihre Rechte in Home Assistant
erlauben: Werte ohne Leserecht fehlen darin.
