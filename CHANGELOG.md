# Changelog

Format nach [Keep a Changelog](https://keepachangelog.com/de/1.1.0/),
Versionierung nach [Semantic Versioning](https://semver.org/lang/de/).

Vorabversionen tragen ein Suffix (`0.1.0-beta.1`) und erscheinen in HACS nur,
wenn dort Vorabversionen zugelassen sind.

## [1.18.0] - 2027-01-01

### Highlight: Einstellungen im Panel, Brennerläufe und Modbus TCP

Im Panel lassen sich jetzt alle Einstellungen ändern, auch Steuerungen und Wärmequellen. An BioWIN und PuroWIN zeigt die Auswertung die letzten Brennerläufe mit Dauer und, soweit bekannt, der Anforderung. An AeroWIN und BioWIN ist zu sehen, wann Strom günstig ist und was die Wärme kostet. Am InfoWIN Touch ab Software 3.3.0 kommen viele Werte über Modbus TCP, wenn der Modbus-Server eingeschaltet ist. Für die Einrichtung reichen Adresse und Passwort.

### Beim Aktualisieren

- BioWIN: „Beginn Sperrzeit“ und Startzeiten der Ascheverdichtung sind jetzt Uhrzeitfelder mit neuer Entität.
- BioWIN: Die alten Sensoren dafür werden gelöscht. Automationen damit bitte umstellen.
- BioWIN, DuoWIN: Restmengen und Sollwerte in kg haben kein „heute“ und „seit Start“ mehr.
- BioWIN, DuoWIN: Die alten Sensoren dafür werden gelöscht.
- BioWIN, LogWIN: „Betriebswahl“ zeigt jetzt, was der Kessel gerade macht. Automationen mit „Serviceausbrand“ bitte prüfen.
- BioWIN, PuroWIN: „Laufzeit je Start“ heißt in der Auswertung jetzt „Brennerläufe“.
- Betriebsstunden, Brennerstarts, Anheizvorgänge und Brennstoffverbrauch gesamt lassen sich nur noch erhöhen ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).
- „Mischventil vorhanden“ und „Hydraulikschema Solar“ lassen sich nur noch ablesen.
- Die alten Auswahlfelder dafür stehen unter „Reparaturen“.
- Eine neue Betriebswahl beendet eine laufende Vorgabe auch an der Steuerung.
- Das Zahnrad am Eintrag in Home Assistant öffnet jetzt die Einstellungen im Panel.
- Abruf und Menüansicht sind im Reiter „Wartung“ jetzt zugeklappt.
- „Bearbeiten“ und „Umbenennen“ stehen bei den Zeitprogrammen jetzt unter den aufgeklappten Schaltzeiten.
- Selbst geänderte Blueprints werden beim Update nicht angepasst.
- Damit neue Fassungen der Blueprints gelten, die Automationen nach dem Update einmal neu laden.

### Neu

**Abruf**
- InfoWIN Touch: Ab Software 3.3.0 wird ein eingeschalteter Modbus-Server automatisch genutzt ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- InfoWIN Touch: Ein weitergeleiteter Port lässt sich unter „Port für Modbus TCP“ eintragen.
- InfoWIN Touch: Auf der Karte „Abruf“ stehen Werte und Ausfälle von Modbus TCP.
- Im Profil „Individuell“ lässt sich selbst festlegen, wie oft die Werte abgerufen werden.
- Schongang ohne InfoWIN Touch: Messwerte werden alle 2 Minuten abgerufen, Betriebswerte alle 5.

**Einstellungen**
- Administratoren können die Optionen direkt im Panel ändern, im Menü unter „Einstellungen“.
- Dort lassen sich auch Adresse und Passwort ändern sowie Steuerungen hinzufügen und entfernen.
- Auch Wärmequellen wie Solar oder Ofen lassen sich dort verwalten.
- Nach der Einrichtung lassen sich unter „Erster Start“ Umfang und Abruf der Werte wählen.
- „HeatNexus vervollständigen“ zeigt, was sich noch einrichten lässt.
- Neue Einstellungen haben für Administratoren einen gelben Punkt, bis sie gelesen sind.
- In den Einstellungen steht die Version. Ein grüner Punkt heißt, dass es ein Update gibt.

**Auswertung**
- BioWIN, DuoWIN, PuroWIN: Dort ist, soweit bekannt, auch zu sehen, wer die Wärme angefordert hat.
- BioWIN, PuroWIN: Unter „Brennerläufe“ steht bei besonderen Ereignissen der Grund für das Ende, etwa Störung.
- BioWIN, PuroWIN: Bei jedem Brennerlauf steht die Dauer von Zündphase und Ausbrand (ab BioWIN 2).
- BioWIN, PuroWIN: Starts durch den Frostschutz sind bei den Brennerläufen gekennzeichnet (ab BioWIN 2).
- BioWIN, PuroWIN: Abgerufene Blockade- und Abbruchzähler stehen je Woche unter „Brennerläufe“ (ab BioWIN 2).
- BioWIN, PuroWIN: Neue Kachel mit der höchsten Kesseltemperatur der letzten Heiztage (ab BioWIN 2).
- AeroWIN: Starts je Stunde, zu geringer Volumenstrom und die E-Heizung sind jetzt auch zu sehen.
- AeroWIN, BioWIN: „Strompreis“ zeigt günstige Stunden, mit Hybridmanager auch im Vergleich zu Pellets.
- AeroWIN, BioWIN: „Heizkosten“ zeigt Wärme und Kosten je Erzeuger für heute, Monat und Jahr.
- Änderungen an Anlage oder App stehen mit altem und neuem Wert da.
- Hat ein Modul neue Software, steht das auch da.
- „Räume am Ziel“ gibt es auch als Sensor in ganzen Prozent.

**Kessel**
- BioWIN: Ein neuer Sensor zeigt, wann die nächste Ascheaustragung ansteht (BioWIN 2).
- BioWIN: Eine Warnung erscheint, wenn der Kessel bei keinem Brennerlauf 60 °C erreicht (BioWIN 2).
- BioWIN: Eine Warnung erscheint, wenn die Freigabezeit die Pelletzuführung zu lange sperrt (BioWIN 2).
- BioWIN: Weitere Werte der Werksebene tragen einen Namen, etwa „Brennstoffmenge bis Reinigung“.
- BioWIN, LogWIN, PuroWIN: „Brenner in Betrieb“ zeigt, ob im Kessel gerade eine Flamme brennt.
- BioWIN, PuroWIN: Eine Warnung erscheint bei langem Lauf nahe der Mindesttemperatur (ab BioWIN 2).
- PuroWIN: Unter „Befüllung anfordern“ steht, wann der Lagerraum zuletzt befüllt wurde.
- Ein verlorener Zählerstand lässt sich unter „Sondereinstellungen“ oder per Aktion nachtragen ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).
- Ein Nachtrag lässt sich dort wieder rückgängig machen ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).

**Strompreis**
- BioWIN: HeatNexus gibt dem Hybridmanager auf Wunsch jeden Tag den aktuellen Strompreis weiter (Vorschau).
- AeroWIN, BioWIN: Der Strompreis lässt sich in den Einstellungen eintragen, fest oder aus einer Entität.
- Nord Pool und Tibber liefern alle Preise des Tages, auch für den Energy Pilot.
- Weitere Tage sind als Prognose zu sehen, wenn die Quelle sie liefert.

**Wärmequellen**
- Ein Kessel am Pufferlademodul lässt sich als Wärmequelle anlegen, mit Temperatur und Leistung ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).
- Kessel und Ofen: Eingefüllte Säcke lassen sich per Taste zählen, auch für den Vorrat ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).
- Die Reinigung von Kessel und Ofen richtet sich nach den Betriebsstunden ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).

**Wartung**
- AeroWIN: Es lässt sich eintragen, wann der Verdampfer zuletzt gereinigt wurde.
- Unter „Zu tun“ stehen fällige Pflege, Meldungen und knapper Vorrat.
- Beim Kaminkehrer stehen auch frühere Einsätze aus der Langzeitstatistik.
- Ein falsches Datum einer Erledigung lässt sich ändern, auch über eine neue Aktion.
- Unter „Meldungen“ steht, wie oft eine Störung im letzten Jahr kam.
- Die ausführliche Abhilfe zu Störungen gibt es auch auf Englisch und Niederländisch.
- Ohne Meldungsliste öffnet der kurze Rat in der Übersicht die ausführliche Abhilfe.
- Bei „Vorrat im Lager“ steht, wie lange er bei kaltem und mildem Wetter reicht.
- Vorrat: Eine Korrektur in Prozent gleicht die Verbrauchsberechnung an den tatsächlichen Verbrauch an.

**Oberfläche**
- Die Suche in der Hilfe findet auch Alltagswörter wie „Urlaub“ oder „duschen“.
- Die Hilfe führt über Themen wie „Warmwasser“ oder „Wartung“ direkt zur passenden Karte.
- Am Handy wechselt ein Wisch nach links oder rechts den Reiter.
- Übersicht: Systemstatus, „Im Blick“ und Heizkreise lassen sich mit „+ Wert“ selbst zusammenstellen.
- Übersicht: Kacheln der Heizkreise lassen sich nach der gemessenen Temperatur einfärben.
- Bei Heizkreis und Warmwasser ist zu sehen, wenn die Betriebswahl die Warmwasserladung sperrt.
- Steuerung: Bei einem eigenen Warmwassermodul ist jetzt auch die Betriebswahl zu sehen.
- Steuerung: Die Behaglichkeitskorrektur verschiebt einen Heizkreis dauerhaft um bis zu 3 K.
- Zeitprogramme: Unter „Darstellung“ lassen sich drei eigene Farben für die Balken wählen.

**Home Assistant**
- Im Logbuch steht, was an der Anlage oder in der App umgestellt wurde.
- Mit „Brennstoffenergie“ lässt sich der Verbrauch in kWh im Energie-Dashboard anzeigen.
- Im Diagnose-Export steht, ob eine IP-Adresse oder ein Name eingetragen ist.
- Im Diagnose-Export stehen die Kesselwerte bei den letzten zehn Störungen.
- Solar ES und IO5500 erscheinen mit den Werten je Kollektor, Speicher und Energiezählkreis.
- Ein Hinweis erscheint, wenn die Uhr eines Moduls mehr als 5 Minuten falsch geht ([#140](https://github.com/xIceTea/HeatNexus/discussions/140)).

### Geändert

**Einrichtung**
- Für die Einrichtung reichen Adresse und Passwort. Am Ende steht die getroffene Auswahl.
- Abrufprofil und LON-Bus stellen sich automatisch ein. Eine eigene Wahl bleibt erhalten.
- Bei einer neuen Einrichtung sind die vorgeschlagenen Namen in der Sprache von Home Assistant.
- Das Dashboard „Heizung“ ist bei neuen Einrichtungen aus. Bei bestehenden ändert sich nichts.
- Zurück auf „Für den Alltag“ schaltet Fachparameter wieder ab. Eigene Namen bleiben erhalten.
- „Passwort erneuern“ weist darauf hin, dass die Reset-Taste am InfoWIN Touch die Werksanmeldung zurückholt.
- Auch ältere Steuerungen und das InfoWIN Plus erscheinen mit Produktnamen statt mit Gerätekennung.

**Automatik**
- In den Begründungen steht „Außentemperatur“ statt „AT“.
- Die adaptive Heizkurve nutzt vorhandene Daten der letzten Woche und ist damit sofort einsatzbereit.
- Ohne Puffer warten „Nur Warmwasser“, Heizpause und starke Absenkung das Ende des Brennerlaufs ab.
- Lange Listen im Dialog „Automatik einrichten“ haben ein Suchfeld, Gewähltes steht oben.
- Eine Heizpause beginnt nur noch bei Außentemperaturen über „TA Absenkbetrieb“.
- Ohne Hausmodell verlängert sich eine Heizpause höchstens zweimal; am selben Tag folgt keine neue.
- Schaltet die Steuerung für eine Heizpause nicht ab, senkt das Hausmodell stattdessen den Raumsollwert.

**Auswertung**
- BioWIN, PuroWIN: „Erledigt“ setzt nach Bestätigung den Zähler für Reinigung, Asche oder Hauptreinigung zurück.
- PuroWIN: Beim Vorratsbehälter steht nur noch der Stand, etwa „Teilgefüllt“.
- Zu kalte Räume und Nächte sind blau, zu warme orange ([#182](https://github.com/xIceTea/HeatNexus/discussions/182)).
- Die Fenster für Räume, Strompreis und Heizkosten passen sich der Bildschirmbreite an ([#182](https://github.com/xIceTea/HeatNexus/discussions/182)).
- Kennwerte ohne Ergebnis stehen zugeklappt am Ende der Karte.
- „Brennstoff reicht bis“ berücksichtigt im Herbst schon den kommenden Winter.
- „Anpassen“ und „Erledigt“ stehen direkt an der Kachel ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).
- Auswertung und Wartung: Alle Fenster sind gleich aufgebaut, Listen klappen darunter auf.
- Auswertung: Verlässlichkeit, Vergleichswerte und Quelle stehen im Fenster unter „Details“.
- Auswertung und Wartung: Die Kacheln zeigen nur noch Name, Wert und Balken.
- Vorrat: Ist noch keiner bekannt, heißt die Taste „Lieferung eintragen“.
- Wartung: Unter „Meldungen“ steht „Fehler 346“ statt „FE 346“.
- Pflege und Vorrat: Der farbige Teil des Balkens zeigt, was noch übrig ist.
- Dashboard: Die Badge des Vorratsbehälters heißt jetzt „Vorratsbehälter“ statt „Vorrat“.
- Auswertung: „In Übersicht zeigen“ ist im Fenster eines Kennwerts jetzt ein Schalter.
- Vorrat: Lieferung und gezählter Bestand stehen in einem Fenster, samt neuem Stand.
- Kennwerte ohne Ergebnis zeigen, wie viele Tage schon gezählt sind.
- Tage mit Notbetrieb oder Störung zählen nicht mehr zur Laufzeit je Start.

**Oberfläche**
- Rot sind nur noch Tasten, die löschen, zurücksetzen, abbrechen oder die Heizung abschalten.
- Eingabefelder, Kästchen und kleine Tasten sehen in allen Reitern gleich aus.
- Hinweise nennen den Weg zu den Einstellungen im Panel statt „Optionen“.
- Die Aktion „Dashboard als YAML ausgeben“ heißt jetzt „Dashboard-Vorlage ausgeben“.
- Tasten, Schalter, Überschriften und Hinweise sehen in allen Reitern gleich aus.
- Farbig sind nur noch Zustände von Kessel und Automatik. Fehlende Werte sind blasser.
- Zahlen haben in Steuerung, Automatik und Zeitprogrammen große Tasten „−“ und „+“.
- Zeitprogramme stehen auf breiten Bildschirmen zu zweit nebeneinander.
- Zeitprogramme: Groß steht, was gerade gilt und bis wann; Schaltzeiten lassen sich aufklappen.
- Zeitprogramme: Laufzeit und Pause der Zirkulationspumpe lassen sich mit aktiven Fachparametern direkt einstellen.
- Zeitprogramme: Die Balken laufen von Grau bis Orange; unter „Darstellung“ gibt es weitere Farben.
- Übersicht: Heizkreise und Warmwasser stehen als Kacheln in einer Karte, mit Tasten und Symbol.
- Übersicht: Der Schnellzugriff wiederholt ab Werk keine Tasten der Kacheln mehr.
- Übersicht und Wartung: Kurze Karten stehen übereinander, dadurch bleibt weniger Fläche leer.
- Schriften wachsen in allen Reitern mit der Schriftgröße von Home Assistant.
- Hilfetexte, Einrichtung und Reparaturmeldungen sind kürzer.
- Die Übersicht reagiert nach dem Öffnen früher; der Verlauf lädt erst beim Aufklappen.
- Die Hilfe warnt bei „Brenner sperren“ vor Frost, beim Handbetrieb vor heißem Vorlauf.
- Wartung: Neben dem Termin einer Pflege steht auch, wie viele Stunden noch bleiben.
- Wartung: Der Brennstoffverbrauch steht bei den Zählerständen, der Befüllgrad beim Vorrat.
- Menüansicht: Wer in Home Assistant nur Leserechte hat, kann keine Werte mehr ändern.
- Auf Niederländisch heißt die Steuerung überall „regelaar“, zur Unterscheidung von der Automatik.
- Wartung: Unter „Brennstoff“ stehen die Werte der Steuerung untereinander wie bei den Zählerständen ([#352](https://github.com/xIceTea/HeatNexus/discussions/352)).

### Behoben

**Abruf**
- AeroWIN: Nach einem Neustart von Home Assistant wird der Energy Pilot fertig umgestellt.
- Kommt von der Anlage eine unlesbare Antwort, bleibt der letzte Wert stehen.
- Geänderte Werte und Zeitprogramme springen nicht mehr zurück, wenn gerade ein Abruf läuft.
- Zwei schnelle Änderungen hintereinander kommen in der richtigen Reihenfolge an der Anlage an.
- Die Aktion „Zeitprogramm setzen“ ändert nur noch die angegebenen Wochentage.
- Bestätigt die Anlage ein Zeitprogramm nicht, wird es beim nächsten Abruf noch einmal gelesen.
- Ein Wert wird nach einer einzelnen Ablehnung durch die Anlage weiter abgerufen.
- Bei fehlendem oder defektem Fühler erscheint nach einem Neustart kein alter Wert mehr.
- Jeder Schreibversuch wartet höchstens 20 Sekunden auf die Anlage.
- HeatNexus startet auch, wenn eine von mehreren Steuerungen nicht antwortet.
- Lehnt eine Steuerung das Passwort ab, laufen die übrigen weiter.
- Menüansicht: Bestätigt die Anlage einen Wert nicht, wird er beim nächsten Abruf neu gelesen.
- Menüansicht: Lange Ebenen sind vollständig, auch wenn die Steuerung keine Länge nennt.
- Menüansicht: Aufgenommene Werte bleiben beim Wechsel des Umfangs eingeschaltet.
- Unlesbare Zahlen wie `inf` gelten als fehlender Wert.
- Nach einem Fehler wird die Steuerung nicht mehr öfter gefragt als im gewählten Takt.
- InfoWIN Touch: Ein Software-Update wird beim nächsten Start von Home Assistant erkannt.
- Home Assistant 2027.1: Die Einrichtung gelingt auch bei voller Festplatte.
- Bei voller Festplatte werden Energy Pilot und Strompreis am Hybridmanager nicht mehr umgestellt.
- LON-Werte bleiben erhalten, wenn die Steuerung beim Einlesen einmal nicht antwortet.
- Eine Adresse ohne Antwort hält die übrigen Werte nicht mehr auf.
- Werte eines Moduls kommen zurück, sobald es sie wieder liefert.
- Zeitprogramme bleiben sichtbar, wenn beim Start einzelne Abfragen scheitern.
- Die Aktion „Zeitprogramm setzen“ lehnt eine leere Tagesliste ab.

**Anlagenteile**
- BioWIN: „Beginn Sperrzeit“ lässt sich auch ohne eingestellten Wert als Uhrzeit setzen.
- BioWIN, FireWIN, JetWIN, LogWIN, SilvaWIN, VarioWIN: Kessel nur mit LON-Bus sind im Schaubild zu sehen.
- PuroWIN: Mit reiner Direktschnecke erscheint kein Vorratsbehälter und kein Behälterfehler mehr.
- PuroWIN: Der Vorrat bleibt bei Pellets, wenn die Steuerung den Brennstoff gerade nicht meldet.
- AeroWIN: Im Schaubild ist die E-Heizung ein Heizstab mit Vorlauftemperatur.
- Umlaute in den Namen von Heizkreisen werden jetzt richtig übertragen.
- LON-Bus: Messwerte mit Namen, etwa die Brennkammertemperatur, sind nach dem Einlesen eingeschaltet.
- Infinity PLUS: Das Kühlprogramm steht jetzt bei den Zeitprogrammen.
- Schaubild: Das Rohr am Mischer hat jetzt die Farbe der Vorlauftemperatur.
- Geräte ohne Namen heißen nach der Bauart statt „-“; Entitäts-IDs bleiben gleich.
- Zeitprogramme: Nach dem Update erscheinen auch Programme, die eine Störung dauerhaft ausgeblendet hatte ([#443](https://github.com/xIceTea/HeatNexus/discussions/443)).
- Zeitprogramme: Scheitert das Einlesen eines Programms an der Steuerung, folgt ein neuer Versuch ([#443](https://github.com/xIceTea/HeatNexus/discussions/443)).
- Zeitprogramme: Der offene Reiter zeigt neu gelesene Programme ohne Reiterwechsel ([#443](https://github.com/xIceTea/HeatNexus/discussions/443)).
- Zeitprogramme: Sind sie noch nicht gelesen, steht das jetzt so im Reiter ([#443](https://github.com/xIceTea/HeatNexus/discussions/443)).
- Zeitprogramme und Softwarestand erscheinen auch, wenn der Name der Steuerung Umlaute enthält ([#443](https://github.com/xIceTea/HeatNexus/discussions/443)).
- Schaubild: Ohne Transferpumpe zeigt der Puffer in der Mitte nicht mehr 0 °C.
- Schaubild: Der Puffer zeigt „lädt“ auch, wenn ein zweiter Kessel oder die Wärmepumpe heizt.
- Schaubild: „lädt“ am Puffer stimmt auch, wenn die Kesseltemperatur im Bild abgewählt ist.
- Schaubild: „lädt“ erscheint auch an einem Puffer, den die Pumpe des Kessels lädt.
- Schaubild: An der Wärmepumpe verdecken sich selbst gewählte Werte nicht mehr.
- Schaubild: Die Option „Wärmeerzeuger (Schaubild)“ ändert nur noch die Zeichnung.
- Schaubild: In schmalen Karten verdecken Werte und Pumpen die Zeichnung nicht mehr.
- Wärmequellen: Eine laufende Quelle gilt nach kurzem Fühlerausfall nicht mehr als aus.
- Wärmequellen: Die Fühler im Schaubild folgen jetzt einer geänderten Entitäts-ID.

**Automatik**
- Ein gelöschter oder deaktivierter Eintrag verstellt danach nichts mehr an der Heizung.
- „Nur Warmwasser“ schreibt nichts mehr, wenn die Betriebswahl nicht gelesen werden konnte.
- Beim Ausschalten bleibt eine von Hand gesetzte Vorgabe am Bediengerät stehen.
- Klappt das Zurückstellen nicht, wird es auch bei „Beobachten“ und „Empfehlen“ wiederholt.
- Eine von Hand geänderte Betriebswahl wird dabei nicht überschrieben.
- Die Automatik behält alle Räume, wenn mehrere Entitäten zugleich umbenannt werden.
- Nach dem Umbenennen eines Raums bleiben Hausmodell und Heizkurve erhalten.
- Der Start gelingt auch, wenn der eigene Außenfühler keinen gültigen Messwert liefert.
- Beim erneuten Einrichten wird ein stehengebliebenes „Nur Warmwasser“ zurückgenommen.
- Die Heizpause endet, wenn es draußen wieder kühl wird.
- Eine milde Nacht allein löst keine Heizpause mehr aus.
- Bei Abwesenheit bleibt der Heizkreis nach einem Neustart abgesenkt.
- Kommt jemand heim, endet die Absenkung auch ohne Wettervorhersage.
- Beginnt die Abwesenheit nachts, senkt sie am Tag nicht mehr zu tief ab.
- Eine fehlende Antwort der Steuerung gilt nicht mehr als Eingriff von Hand.
- Ein anderes Heizprogramm von Hand beendet auch eine automatische Absenkung oder Heizpause.
- Eingriffe von Hand werden auch bei deaktivierter Thermostat-Entität richtig erkannt.
- Eine Meldung erscheint, wenn unklar ist, wer auf „nur Warmwasser“ gestellt hat.
- Die Anzeige läuft weiter, wenn der Browser-Tab länger im Hintergrund war.
- Adaptive Heizkurve: Mit nur einem Thermostat wird der Raumsollwert höchstens um 1 K gesenkt.
- Absenkziele bleiben bei mindestens 6 °C und in Schritten von 0,5 K.
- Ein gescheiterter Abruf gilt nicht mehr als Eingriff von Hand.
- Fallen viele Raumfühler aus, endet „Nur Warmwasser“ jetzt nach zwei Stunden.
- Ein dauerhaft offener Fensterkontakt hält „Nur Warmwasser“ nicht mehr fest.
- Der Frostschutz beachtet neben dem eigenen Außenfühler auch den der Anlage.
- Unmögliche Temperaturen defekter Fühler, etwa 85 °C, zählen als fehlender Messwert.
- „Nur Warmwasser“ geht bei einem Stromausfall kurz nach dem Umschalten nicht mehr verloren.
- Nach einem Ausfall der Steuerung beginnt ein Eingriff erst mit frischen Werten.
- Nach einem Ausfall des Außenfühlers stimmt die gedämpfte Außentemperatur schneller wieder.
- Antwortet die Steuerung nicht, steht im Kopf, seit wann und was das bedeutet.
- Ein nicht angenommener Eingriff steht als geplant da, mit Grund und nächstem Versuch.
- Bei offenem Fenster nennt die Begründung den Kontakt und den Beginn.
- Ein fehlender Raumfühler steht mit Namen und Abhilfe an der Kachel.
- Heizpausen berücksichtigen die höhere Zieltemperatur am Tag und verlängern sich nicht mehr von selbst.
- „Nur Warmwasser“ rechnet nicht mehr mit der Absenktemperatur der Nacht.
- Ein einzelner kalter Messwert nach Mitternacht beendet „Nur Warmwasser“ nicht mehr.
- Laufzeiten stimmen auch nach einem Neustart und am Tag der Zeitumstellung.
- Die gedämpfte Außentemperatur beginnt auch bei einem Tagesmittel von 0 °C richtig.
- Beim Ausschalten kurz nach Beginn von „Nur Warmwasser“ kommt das Heizprogramm zurück.
- Nach einer Vorgabe am Thermostat bleibt „Nur Warmwasser“ nicht mehr dauerhaft stehen.
- PV-Zähler, die erst morgens auf null springen, verfälschen die Sonnenprognose nicht mehr.
- Ein einzelner Schritt eines groben Raumfühlers gilt nicht mehr als offenes Fenster.
- Ein vom Ofen gewärmter Raum verdeckt kalte Räume nicht mehr.
- Bleibt der Heizkreis während einer Absenkung aus, endet sie, außer bei warmen Räumen.
- Eine schon eingestellte Behaglichkeitskorrektur gilt bei einer Absenkung nicht mehr als Handeingriff.
- Ging die Uhr von Home Assistant vor, rechnet die Automatik danach normal weiter.
- Im Modus „Beobachten“ erscheinen kalte Räume nicht mehr als Störung.
- Der Abstand der Räume zum Ziel ragt nicht mehr über den Kartenrand.
- Ofenwärme senkt auch mit gelerntem Hausmodell wieder ab.
- Die Werte unter der Begründung passen jetzt zur Entscheidung.
- „Eingriffe heute“ zeigt nach dem Ausschalten nicht mehr den Stand vom Vortag.
- Die Vorschau für morgen und übermorgen berücksichtigt kalte Stunden.
- „Wieder übernehmen“ erscheint nur noch, wenn die Taste etwas bewirkt.
- Adaptive Heizkurve: Räume mit Better Thermostat lösen kein falsches Senken mehr aus.
- Adaptive Heizkurve: Nach dem Absenkbetrieb heizt sie erst auf und senkt danach.
- Adaptive Heizkurve: „Heizkreis prüfen“ erscheint nicht mehr beim morgendlichen Aufheizen.
- Adaptive Heizkurve: Ein ausgefallenes Thermostat im kühlsten Raum stoppt weiteres Senken.
- Adaptive Heizkurve: Wird von Hand wärmer gestellt, senkt sie danach weniger ab.
- Hausmodell: Ohne stündliche Wettervorhersage greift weiter die bisherige Regel statt keiner.
- Hausmodell: Senken Thermostate nachts ab, bleibt die Heizpause am Tag möglich.
- Hausmodell: Heizfreie Winternächte verfälschen den gelernten Sonnengewinn nicht mehr.
- Stromtarif: Nach dem Ändern der Einstellungen läuft kein alter Tarif mehr weiter.

**Auswertung**
- BioWIN: Mit Messwerten aus dem LON-Bus steht der Kessel nicht mehr doppelt da.
- BioWIN: Termine für Reinigung und Wartung liegen bei niedriger Kesselleistung nicht mehr zu früh.
- PuroWIN: Ohne Aschetonne stimmt der Termin der Hauptreinigung, auch wenn der Kessel sie vorzieht.
- AeroWIN Klassik, Premium: Die Auswertung nennt den mittleren COP nicht mehr Arbeitszahl.
- AeroWIN ab Software 1.20: Der Hinweis zur E-Heizung kommt erst nach 12 Stunden.
- Tageswerte und Laufzeiten bleiben beim Neustart erhalten, auch wenn die Anlage nicht antwortet.
- „Laufzeit“ und „Laufzeit heute“ zählen Ausfälle und Neustarts nicht mehr mit.
- Bleibt die Auswertung offen, werden die Werte alle fünf Minuten aktualisiert.
- Lässt sich ein Teil der Auswertung nicht berechnen, erscheinen die übrigen weiterhin.
- Tageswerte von Zählern enthalten auch den Zuwachs rund um Mitternacht.
- Der Brennstoffvorrat stimmt auch, wenn die letzte Lieferung über 400 Tage zurückliegt.
- Zähler „heute“ und „seit Start“ lassen sich ohne Fehler einschalten.
- Meldet die Steuerung für einen Gesamtzähler einmal 0, bleiben „heute“ und die Langzeitstatistik richtig.
- Beginnt ein Zählwerk neu, bleibt der Zuwachs des Tages in der Langzeitstatistik erhalten.
- Die Nachrechnung aus der Langzeitstatistik wartet, bis die Anlage vollständig eingelesen ist.
- Zählerstände können nur noch Administratoren nachtragen.
- Starts und Stunden stehen nach einem Ausfall nicht mehr alle an einem Tag.
- Der Vorrat zieht jetzt auch den Verbrauch am Tag der Befüllung ab.
- „Räume am Ziel“ zeigt in Zahl und Balken denselben Anteil.
- „Nachtabsenkung“ rechnet nur noch mit den heute gewählten Räumen.
- „Wirkung der Automatik“ zählt gleiche Eingriffe mehrerer Heizkreise nicht mehr doppelt.
- Hybridmanager: Ohne Pelletpreis entfällt der Kostenvergleich.
- Zahlen ab 1.000 haben auch bei Restlaufzeiten einen Tausenderpunkt.

**Einrichtung**
- Beim Entfernen einer Steuerung bleiben auch bei nicht geladenem HeatNexus keine Geräte übrig.
- Bei „Neu konfigurieren“ lässt sich keine andere Steuerung derselben Heizung mehr eintragen.
- Dieselbe Adresse lässt sich nicht mehr mit zwei verschiedenen Ports einrichten.
- Eine neue Wärmequelle übernimmt Namen und Bereich einer entfernten nicht mehr.
- „Löschen“ in den Reparaturen entfernt nur noch die Entitäten, die im Dialog aufgelistet sind.
- HeatNexus startet auch mit einer unlesbaren Nebendatei.
- Eine Steuerung wird auch mit neuem oder getauschtem Modul wiedererkannt.
- Nach einem Adresswechsel übernimmt HeatNexus die neue Adresse beim Anmelden.
- Eine weitere Steuerung übernimmt abgewählte Funktionen und Kesselart der ersten nicht mehr.
- Eine selbst geänderte Entitäts-ID bleibt auch nach dem ersten Neustart.
- „Entitäts-IDs anpassen“ bricht nicht mehr ab, wenn eine ID schon vergeben ist.

**Kessel und Meldungen**
- BioWIN, LogWIN: „Betriebswahl“ steht nicht mehr auf „AUS“, während der Kessel läuft ([#236](https://github.com/xIceTea/HeatNexus/issues/236)).
- LogWIN: Bei AL68 und AL81 steht jetzt, wie sich die Störung beheben lässt.
- LogWIN: Bei zu heißem Kessel nennt die Brennerphase „Gebläse aus“ statt „Standby“.
- Beim Ausschalten des Kessels wird jetzt gewarnt, dass der Frostschutz dann auch aus ist.
- Bei FE323 und FE330 steht jetzt der richtige Hinweis, bei AL188 der deutsche Text.
- Vier weitere Störcodes erscheinen mit Text und einem Hinweis zur Abhilfe.
- Eine Info-Meldung mit führender Null im Code gilt nicht mehr als Fehler.
- Liefert die Steuerung keine Meldungen, werden Störungen am Alarmcode des Kessels erkannt ([#134](https://github.com/xIceTea/HeatNexus/discussions/134)).
- „Energie je Heizgradtag“ nennt jetzt genau, welche Angabe des Kessels noch fehlt.
- Mehrere Abhilfetexte sind berichtigt, etwa bei Übertemperatur, offener Brennraumtür und blockierter Ascheaustragung.
- Störungen am Kessel lassen sich auch nach einem kurzen Aussetzer beim Start zurücksetzen.
- Eine Störung bleibt sichtbar, auch wenn das Gerät einmal in der Geräteliste fehlt.
- „Meldungen leeren“ löscht auch die übrigen Einträge, wenn sich einer nicht löschen lässt.
- Eine behobene Störung endet auch, wenn die Meldungsliste gerade nicht antwortet.
- Die gesammelte Meldungsliste übersteht einen Neustart während eines Ausfalls.
- Ohne Meldungen und Alarmcode der Steuerung steht der Anlagenzustand nicht mehr auf „in Ordnung“.
- Eine Abgastemperatur um 164 °C fällt nicht mehr kurz aus.
- „Laufzeit Zyklus“ zeigt nach einem Ausfall wieder den letzten Lauf statt 0.
- „Brenner gesperrt“ erscheint auch, wenn „Laufzeit Zyklus“ eingeschaltet ist.

**Oberfläche**
- AeroWIN: Durchgehend eingeschaltet steht der Silentmode als „ganztägig“ da.
- AeroWIN: Vor Tagen ohne Schaltzeiten warnt das Fenster des Silentmodes.
- Ausschalten am Thermostat oder eine neue Betriebswahl beendet auch eine laufende Vorgabe.
- Eine Vorgabe am Thermostat endet auch richtig, wenn die Anlage beim Neustart fehlte.
- Wird eine Vorgabe am Thermostat abgebrochen, bleibt der Heizkreis nicht mehr im Heizprogramm stehen.
- Eine sofort wiederholte Vorgabe heizt auch, wenn ein Skript die erste abgebrochen hat.
- „Warmwasser laden abbrechen“ stellt den Heizkreis nicht mehr auf eine veraltete Betriebswahl zurück.
- Ein geleertes Zahlenfeld schreibt keine 0 mehr an die Anlage.
- Ändern zwei Personen gleichzeitig dasselbe Zeitprogramm, bleiben beide Änderungen erhalten.
- Zeitprogramme: Zweimal kurz hintereinander gespeichert, geht die erste Änderung nicht mehr verloren.
- Scheitert das Speichern eines Zeitprogramms, öffnet sich der Editor wieder mit den Eingaben.
- Steuerung: Beim Heizkreis steht jetzt das Zeitprogramm, das in der Betriebswahl gewählt ist.
- Steuerung: Beim Warmwasser steht jetzt der Sollwert des Heizkreises, an dem der Speicher hängt.
- Steuerung: Bei zwei Kesseln steht an gleichnamigen Tasten, zu welchem sie gehören.
- Steuerung: Ein zweites Warmwassermodul und ein zweiter Kessel mit Lagerraumbefüllung haben eigene Karten.
- „Brenner gesperrt“ ist im Systemstatus nicht mehr grün.
- Ohne Verbindung zur Steuerung steht bei „Meldungen“ nicht mehr „Keine Störung“.
- Die Anordnung bleibt gespeichert, wenn sich zwei Reiter kurz nacheinander ändern.
- Fenster im Panel stehen am Computer nicht mehr über der Seitenleiste.
- Antwortet die Steuerung nicht, steht das jetzt auch in den leeren Reitern.
- Ein lange ungenutztes Fenster lädt ohne Fehlermeldung neu.
- Nach einem Ladefehler bleibt die eigene Anordnung erhalten.
- Raumtemperaturen im Panel stehen in °F, wenn Home Assistant in °F rechnet.
- Das Panel lässt sich besser mit Tastatur und Vorleser bedienen.
- Neben einer breiten Karte verschwindet in schmalen Fenstern nichts mehr.
- Vor dem Umstellen des Brennstoffs kommt jetzt eine Rückfrage.
- Bei einer Eingabe außerhalb der Grenzen bleibt das Fenster mit dem erlaubten Bereich offen.
- Ein gerade geänderter Sollwert geht beim Schließen der Seite nicht mehr verloren.
- Im Schnellzugriff sind lange Auswahlwerte auch am Handy vollständig zu lesen.
- Im Schaubild bewegt sich die Übergabepumpe nur noch, wenn sie läuft, auch im Nebengebäude.
- Bei vielen Heizkreisen fehlen im Panel keine Tasten, Verlaufslinien und Warmwasserzeilen mehr.
- Ausgewählte Reiter und Stunden der Automatik haben mit der Tastatur wieder einen vollständigen Rahmen.
- Helle Beschriftungen im Schaubild bleiben unter dem Mauszeiger lesbar.
- Beim Anordnen mit der Tastatur bleiben bewegte Karten und Reiter ausgewählt.
- Eine in einem zweiten Fenster entfernte Steuerung hinterlässt keine Optionen mehr.
- Ist im Betriebssystem weniger Bewegung eingestellt, ruhen Pfeile, Pumpen und Mischer.
- Bei mehreren Kesseln steht in der Wartung über den Werten, zu welchem sie gehören.
- Ein gedrückt gehaltenes Enter bestätigt eine Rückfrage nicht mehr im selben Zug.
- Die Erklärungen im Reiter „Hilfe“ gibt es jetzt auch auf Englisch und Niederländisch.
- Dashboard: Die Kacheln der Übersicht lassen sich mit der Tastatur öffnen.
- Dashboard: Das Schaubild bleibt bei einem Ladefehler stehen und lädt kurz darauf neu.
- Dashboard: Im Karteneditor bleibt die Reihenfolge von Anlagenwerten und eigenen Sensoren erhalten.
- Dashboard: Die Kartenformulare gibt es jetzt auch auf Englisch und Niederländisch.
- Dashboard: Kartenauswahl und Fehlermeldungen der Karten sind ebenfalls übersetzt.
- Haken und Datumsfelder sind im dunklen Erscheinungsbild jetzt ebenfalls dunkel.
- Übersicht, Wartung und Dashboard: Ein Ausfall der Steuerung steht mit Beginn und Abhilfe da.
- Übersicht: Lehnt die Steuerung das Passwort ab, sagt „Meldungen“, wo es neu einzugeben ist.
- Schnellzugriff: Tasten und Auswahlfelder sind gesperrt, solange die Steuerung nicht antwortet.
- Einrichtung und Reparaturen: Die Hinweise zur Adresse sagen jetzt, wie es weitergeht.
- Zeitprogramme und Softwarestand erscheinen auch bei einem Rechnernamen mit Großbuchstaben.
- Panel: „wird ausgeführt …“ bleibt auch bei zwei Befehlen kurz nacheinander stehen.
- Hilfe: Der Suchtext bleibt beim Einlesen der Anlage stehen.
- Einrichtung: Eine neue Steuerung unter alter Adresse zeigt nicht mehr die Werte der vorigen.
- Einrichtung: Ein Kessel ohne eigenen Namen erscheint mit der Bauart statt mit „-“.
- Einstellungen: Unter „Verbindung“ steht auch ein eigener Port.
- Thermostat: „Aus“ schaltet einen Kreis im WW-Betrieb nicht mehr in Standby.
- Heizkreise ohne lesbare Betriebswahl stehen nicht mehr auf „aus“.
- Das Ende einer Vorgabe wandert zwischen zwei Abrufen nicht mehr nach hinten.
- Steuerung: Ohne gemeldeten Sollwert sind die Tasten „−“ und „+“ gesperrt.
- Steuerung: „−“ und „+“ schalten einen ausgeschalteten Heizkreis nicht mehr versehentlich ein.
- Übersicht: Ein Abbruch beendet eine gleich danach gestartete Warmwasserladung nicht mehr.
- Übersicht: Scheitert „Warmwasser laden“ im Standby, kommt die bisherige Betriebswahl zurück.
- Warmwasser: Der Hinweis zum Beginn der Ladung rechnet auch mit °F richtig.
- Zahlen ab 1.000, Minusgrade und Uhrzeiten stehen überall in derselben Schreibweise.
- Verlauf: Am Handy ist in der Legende zu lesen, welche Linie welcher Wert ist.
- Verlauf: Gleichnamige Linien nennen den Heizkreis oder Kessel.
- Zeitprogramme: Unter „Gilt für“ abgewählte Tage behalten die bisherigen Schaltzeiten.
- Zeitprogramme: Uhrzeiten lassen sich tippen; gerundet wird erst beim Verlassen des Feldes.
- Zeitprogramme: Das Warmwasserprogramm gilt bei „Standby“ und „Absenkbetrieb“ nicht mehr als aktiv.
- Dashboard: Mit zwei Kesseln erscheinen Wartung und Vorrat für jeden einzeln.
- Dashboard: Die Statistik zeigt wieder Vorlauf- und Pufferfühler statt Programmen und Sollwerten.
- Dashboard: Der Reiter „Wartung“ zeigt keine Einstellwerte mehr als Restlaufzeit.
- Dashboard: Bei Heizkreisen mit Pufferwerten bleibt der Thermostat in der Übersicht stehen.
- Labels: Abgeschaltete Entitäten erscheinen nicht mehr als leere Zeile.
- Am Handy sind „×“ im Verlauf, Pumpen und Mischer leichter zu treffen.
- Bildschirmleser nennen an Pfeilen, „Entfernen“ und Feldtiteln, wozu sie gehören.

**Energy Pilot**
- AeroWIN: Ist der Strompreis der Anlage zu hoch, wird der größte zulässige Wert übergeben.
- AeroWIN: Kostet der Strom den ganzen Tag gleich viel, gilt er nicht mehr als teuer.
- AeroWIN: Werden Strompreise für den Energy Pilot gleich wieder abgeschaltet, wird nichts mehr geliefert.
- Strompreise in der Währung von Home Assistant werden erkannt, etwa in SEK oder CHF.
- Ein Strompreis in einer anderen Währung zählt nicht mehr als eigene.

**Blueprints**
- „Störung melden“ gibt keine Entwarnung mehr, wenn nur die Verbindung abreißt.
- „Störung melden“ meldet auch eine weitere Störung, die dazukommt, solange die erste noch ansteht.
- „Heizkreis bei Abwesenheit absenken“ stellt auch nach einem Verbindungsausfall wieder zurück.
- „Betriebsdauer erfassen“ erkennt den Stillstand auch auf Englisch und Niederländisch.
- Abgewählte Vorlagen kommen bei mehreren Einträgen nicht mehr zurück.
- Benutzte Vorlagen bleiben auch ohne `automations.yaml` erhalten.

**Diagnose und Sonde**
- Im Diagnose-Export stehen keine Personen aus der Automatik mehr.
- In den Reparaturhinweisen des Exports stehen Adresse und Seriennummer nicht mehr.
- Die Sonde schwärzt auch Seriennummern, Benutzernamen und die Adressen anderer Geräte.
- Beim Aufruf mit `all` entsteht jetzt auch eine geschwärzte ZIP.
- Bricht die Sonde ab, werden die bisher gelesenen Dateien geschwärzt und gepackt.
- Die Sonde liest weiter, auch wenn eine Ausgabedatei in Excel geöffnet ist.
- Im Protokoll steht ein bleibender interner Fehler einmal statt bei jedem Abruf.
- Auch die Seriennummern früherer Module sind im Diagnose-Export geschwärzt.

## [1.18.0-beta.3] - 2026-12-27

### Highlight: Neue Übersicht, Hilfe nach Themen und eine verlässlichere Automatik

Die Übersicht ist neu gestaltet: Heizkreise und Warmwasser stehen jetzt zusammen in einer Karte. Die Werte in der Übersicht lassen sich selbst auswählen. Zeitprogramme zeigen jetzt die aktuelle Einstellung und den nächsten Wechsel. In der Hilfe führen Themen wie Warmwasser oder Wartung direkt zur passenden Karte. Nach einem Ausfall der Steuerung greift die Automatik erst mit frischen Werten wieder ein.

### Neu

- BioWIN: Weitere Werte der Werksebene haben jetzt einen Namen, etwa „Brennstoffmenge bis Reinigung“.
- BioWIN, DuoWIN, PuroWIN: Bei Brennerläufen steht, wofür der Kessel geheizt hat, sofern bekannt.
- Panel: Am Handy lässt sich mit einem Wisch zwischen den Reitern wechseln.
- Hilfe: Themen wie „Raumtemperatur“ oder „Warmwasser“ führen direkt zur passenden Karte.
- Hilfe: Die Suche findet neben Begriffen auch Aufgaben, zum Beispiel „duschen“ oder „Asche“.
- Vorrat: Weicht der berechnete Verbrauch ab, lässt er sich in Prozent korrigieren.
- Steuerung: Mit der Behaglichkeitskorrektur lässt sich die Raumtemperatur dauerhaft um bis zu 3 K anpassen.
- Der Diagnose-Export enthält die Kesselwerte bei den letzten zehn Störungen.
- Auswertung: „Räume am Ziel“ gibt es auch als Sensor.

### Geändert

**Übersicht**
- Kurze Karten stehen jetzt übereinander, damit weniger Platz leer bleibt.
- Heizkreise und Warmwasser stehen jetzt zusammen in einer Karte.
- Heizkreise ohne Raumfühler zeigen an der Kachel die Vorlauftemperatur.
- Heizkreise: Im Standby lässt sich statt der Temperatur die Betriebswahl ändern.
- Heizkreise und Warmwasser: Unter „Anordnung“ lassen sich Werte hinzufügen und Kacheln entfernen.
- Der Schnellzugriff zeigt ab Werk keine Tasten mehr, die es schon an einer Kachel gibt.
- Am Handy passen lange Texte wie „Automatikbetrieb“ besser in die Auswahltasten.
- Reinigung und Hauptreinigung haben jetzt verschiedene Symbole.
- Darstellung: Kacheln der Heizkreise lassen sich nach der gemessenen Temperatur einfärben.
- Systemstatus: Unter „Anordnung“ lassen sich Werte mit „+ Wert“ hinzufügen und entfernen.
- Pflege, Vorrat und Außentemperatur stehen nicht mehr doppelt im Systemstatus.
- Wärmepumpe: Starts je Stunde, E-Heizung und Volumenstrom stehen auch ohne Hinweis in „Im Blick“.
- Anordnung: Im Schnellzugriff ist zu sehen, welche Tasten hinzugefügt oder entfernt wurden.

**Zeitprogramme**
- Dort stehen jetzt auch die aktuelle Einstellung und der nächste Wechsel.
- Die Schaltzeiten lassen sich aufklappen, darunter stehen „Bearbeiten“ und „Umbenennen“.
- Die Balken laufen von Grau bis Orange; unter „Darstellung“ gibt es weitere Farben.

**Auswertung und Vorrat**
- BioWIN, PuroWIN: „Erledigt“ an der Kachel bestätigt die Reinigung jetzt auch am Kessel.
- PuroWIN: Beim Vorratsbehälter steht nur noch der Füllstand, etwa „Teilgefüllt“.
- Übersicht, Auswertung und Wartung: „Anpassen“ und „Erledigt“ stehen jetzt direkt an der Kachel ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).
- Auswertung und Wartung: Alle Fenster sind gleich aufgebaut, Listen klappen darunter auf.
- Auswertung: Verlässlichkeit, Vergleichswerte und Quelle stehen im Fenster unter „Details“.
- Auswertung und Wartung: Die Kacheln zeigen nur noch das Wichtigste, Einzelheiten stehen im Fenster.
- Vorrat: Ist noch keiner bekannt, heißt die Taste „Lieferung eintragen“.
- Wartung: Unter „Meldungen“ steht „Fehler 346“ statt „FE 346“.
- Pflege und Vorrat: Der farbige Teil des Balkens zeigt, was noch übrig ist.
- Dashboard: Das Badge des Vorratsbehälters heißt jetzt „Vorratsbehälter“ statt „Vorrat“.
- Auswertung: „In Übersicht zeigen“ ist im Fenster eines Kennwerts jetzt ein Schalter.
- Vorrat: Lieferung und gezählter Bestand lassen sich im selben Fenster eintragen.
- Vorrat und Erledigungen: Beim Eintragen und Löschen wird nicht mehr doppelt nachgefragt.
- Wartung: Ein falsches Datum einer Erledigung lässt sich ändern, auch über eine neue Aktion.
- Nach „Erledigt“ ist an der Kachel zu sehen, wann der neue Stand vom Kessel kommt.
- Auswertung: Kennwerte ohne Ergebnis zeigen, wie viele Tage schon gezählt sind.
- Wartung: Die Karte „Zu tun“ erscheint nur noch, wenn etwas ansteht.

**Bedienung und Texte**
- Rot sind nur noch Tasten zum Löschen, Zurücksetzen, Abbrechen und Abschalten der Heizung.
- Eingabefelder, Kästchen und kleine Tasten sehen in allen Reitern gleich aus.
- Automatik: In den Begründungen steht „Außentemperatur“ statt „AT“.
- Hinweise verweisen jetzt auf die Einstellungen im Panel statt auf „Optionen“.
- Die Aktion „Dashboard als YAML ausgeben“ heißt jetzt „Dashboard-Vorlage ausgeben“.

**Zählerstand nachtragen**
- „Zählerstand nachtragen“ steht jetzt in den Einstellungen unter „Sondereinstellungen“, mit Warnung.
- Lässt sich ein Nachtrag nicht rückgängig machen, steht das vor dem Bestätigen im Fenster.
- Ein nachgetragener Zählerstand lässt sich dort wieder rückgängig machen ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).

### Behoben

**Übersicht und Eingaben**
- PuroWIN: „Erledigt“ bei „Asche entleeren“ setzt den Zähler am Kessel zurück.
- AeroWIN: Die Balken bei Starts und E-Heizung sind leer, wenn der Wert 0 ist.
- Nach dem Einrichten ohne InfoWIN Touch bleibt die Übersicht nicht mehr leer.
- Einstellungen: „Erste Brennstofflieferung“ gilt als eingerichtet, sobald ein Vorrat eingetragen ist.
- Wärmequellen: Eine ungültige Zahl wird jetzt gemeldet, der gespeicherte Wert bleibt erhalten.
- Panel: In Listen steht bei Zeitprogrammen die aktuelle Einstellung statt der ganzen Woche.
- Automatik und Auswertung: Nach einem Verbindungsabbruch lädt der Reiter nach wenigen Sekunden neu.
- Panel: Ein lange ungenutztes Fenster lädt ohne Fehlermeldung neu.
- Panel: Nach einem Ladefehler bleibt die eigene Anordnung erhalten, auch „Im Blick“ und Schnellzugriff.
- Werte aus der Menüansicht bleiben eingeschaltet, wenn sich der gewählte Umfang ändert.
- Einstellungen: Offene Änderungen an Zusatzwerten bleiben auch bei langem Einlesen erhalten.
- Auswertung: „Wirkung der Automatik“ zeigt wieder die passende Erklärung.
- Strompreis: „Zum Tarif“ fehlt, wenn der Reiter „Steuerung“ ausgeblendet ist.
- Schnellzugriff und Steuerung: Das Umstellen des Brennstoffs muss jetzt bestätigt werden.
- Vorrat: Ein berichtigter Bestand verfälscht die Verbrauchsberechnung nicht mehr.
- Bei einer Eingabe außerhalb der Grenzen bleibt das Fenster offen und nennt den erlaubten Bereich.
- Im Schnellzugriff sind lange Auswahlwerte auch am Handy vollständig zu lesen.
- Ein eben geänderter Sollwert geht beim Schließen der Seite nicht mehr verloren.

**Abruf**
- HeatNexus startet auch, wenn eine von mehreren eingelesenen Steuerungen nicht antwortet.
- Eine neue Steuerung, die noch nicht antwortet, hält die übrigen nicht mehr auf.
- Die übrigen Steuerungen laufen weiter, wenn eine das Passwort ablehnt.
- Menüansicht: Bestätigt die Anlage einen Wert nicht, wird er beim nächsten Abruf neu gelesen.
- Menüansicht: Lange Ebenen sind vollständig, auch wenn die Steuerung keine Länge nennt.
- Nord Pool, Tibber: Die Preise werden in anderen Zeitzonen nicht mehr halbstündlich abgefragt.
- Liefert die Steuerung eine ungültige Zahl, gilt der Wert als fehlend.
- Nach einem Fehler wird die Steuerung nicht mehr öfter gefragt als im gewählten Takt.
- HeatNexus startet auch, wenn eine gespeicherte Datei beschädigt ist.
- InfoWIN Touch: Ein Software-Update wird beim nächsten Start von Home Assistant erkannt.

**Automatik**
- AeroWIN: Nach einem Neustart von Home Assistant wird der Energy Pilot fertig umgestellt.
- Beim Ausschalten bleibt eine von Hand gesetzte Vorgabe am Bediengerät stehen.
- Der Start gelingt auch, wenn der eigene Außenfühler keinen gültigen Messwert liefert.
- Nach dem Umbenennen eines Raums bleiben Hausmodell und Heizkurve erhalten.
- Beim erneuten Einrichten wird ein hängengebliebenes „Nur Warmwasser“ aufgehoben.
- Die Anzeige läuft weiter, wenn der Browser-Tab länger im Hintergrund war.
- Die Heizpause endet, wenn es draußen wieder kühl wird.
- Eine milde Nacht allein löst keine Heizpause mehr aus.
- Bei Abwesenheit bleibt der Heizkreis nach einem Neustart abgesenkt.
- Kommt jemand heim, endet die Absenkung auch ohne Wettervorhersage.
- Beginnt die Abwesenheit nachts, senkt sie am Tag nicht mehr zu tief ab.
- Eine fehlende Antwort der Steuerung gilt nicht mehr als Eingriff von Hand.
- Ein anderes Heizprogramm von Hand beendet auch eine automatische Absenkung oder Heizpause.
- Eingriffe von Hand werden auch bei deaktivierter Thermostat-Entität richtig erkannt.
- Eine Meldung erscheint, wenn unklar ist, wer auf „nur Warmwasser“ gestellt hat.
- Zwei Änderungen kurz nacheinander lösen keine gleichzeitigen Abrufe mehr aus.
- Schaltpunkte mit halben Grad stehen auf der Skala der Außentemperatur nicht mehr gerundet.
- Bei der Außentemperatur steht ohne gedämpften Wert kein unvollständiger Text mehr.
- Das Wort „Ziel“ unter der Skala bricht in schmalen Fenstern nicht mehr um.
- Fallen viele Raumfühler aus, endet „Nur Warmwasser“ jetzt nach zwei Stunden.
- Ein dauerhaft offener Fensterkontakt hält „Nur Warmwasser“ nicht mehr fest.
- Der Frostschutz beachtet neben dem eigenen Außenfühler auch den der Anlage.
- Unmögliche Temperaturen defekter Fühler, etwa 85 °C, zählen als fehlender Messwert.
- „Nur Warmwasser“ geht bei einem Stromausfall kurz nach dem Umschalten nicht mehr verloren.
- Nach einem Ausfall der Steuerung beginnt ein Eingriff erst mit frischen Werten.
- Nach einem Ausfall des Außenfühlers stimmt die gedämpfte Außentemperatur schneller wieder.
- Antwortet die Steuerung nicht, steht ganz oben, seit wann und was das bedeutet.
- Lehnt die Steuerung einen Eingriff ab, stehen Grund und nächster Versuch dabei.
- Bei offenem Fenster stehen Kontakt und Uhrzeit in der Begründung.
- Fehlt ein Raumfühler, ist zu sehen, welcher es ist und was hilft.
- Adaptive Heizkurve: Fehlwerte eines defekten Außenfühlers verfälschen die Vorberechnung nicht mehr.
- Home Assistant 2027.1: Die Einrichtung gelingt auch bei voller Festplatte.
- Bei voller Festplatte werden Energy Pilot und Strompreis am Hybridmanager nicht mehr umgestellt.

**Auswertung und Zähler**
- BioWIN 2: Der Termin der Ascheaustragung stimmt auch, wenn die eingestellte Menge verringert wurde.
- BioWIN mit Hybridmanager: „Brennstoffenergie“ verliert nach einem Neustart um Mitternacht keinen Tag mehr.
- BioWIN, DuoWIN: Restmengen und Sollwerte in kg haben kein „heute“ und „seit Start“ mehr.
- BioWIN, PuroWIN: Eine versehentlich eingetragene Wartung verschiebt nach dem Löschen die Frist nicht mehr.
- LogWIN: Weiterlaufende Betriebsstunden stehen im Logbuch nicht mehr als geänderte Einstellung.
- AeroWIN Klassik, Premium: Die Auswertung nennt den mittleren COP nicht mehr Arbeitszahl.
- Wartung: Beim Kaminkehrer erscheinen auch frühere Einsätze aus der Langzeitstatistik.
- Wartung: Nach dem Löschen einer Erledigung stimmen auch die Stunden bis zur nächsten Reinigung.
- „Zählerstand nachtragen“ rechnet richtig, wenn der Sensor eine andere Einheit anzeigt.
- Bei Steuerungen mit Software 0.x rechnet „Zählerstand nachtragen“ immer mit dem aktuellen Stand.
- „Zählerstand nachtragen“ nennt den Grund, wenn die Steuerung zu langsam antwortet.
- „Zählerstand nachtragen“ nimmt Eingaben wie „18.200“ an und lehnt unklare ab.
- Hilfe: Die Suche findet das Nachtragen von Zählerständen, und die Erklärung nennt den Ort.
- Tageswerte von Zählern enthalten auch den Zuwachs rund um Mitternacht.
- Der Brennstoffvorrat stimmt auch, wenn die letzte Lieferung über 400 Tage zurückliegt.
- Strompreise in der Währung von Home Assistant werden erkannt, etwa in SEK oder CHF.
- Ein Strompreis in einer anderen Währung zählt nicht mehr als eigene.
- „Letzte Befüllung“ springt nach einem Neustart nicht mehr auf die Startzeit.
- Lässt sich ein Teil der Auswertung nicht berechnen, erscheinen die übrigen weiterhin.
- Meldet die Steuerung für einen Gesamtzähler einmal 0, bleiben „heute“ und die Langzeitstatistik richtig.
- Beginnt ein Zähler wieder bei 0, bleibt der Tageswert in der Langzeitstatistik erhalten.
- Die Nachrechnung aus der Langzeitstatistik wartet, bis die Anlage vollständig eingelesen ist.
- Zählerstände können nur noch Administratoren nachtragen.

**Strompreis und Heizkosten**
- AeroWIN: Nach dem Abschalten des Stromtarifs wird die Preiskategorie auch nach einem Neustart neutral gestellt.
- AeroWIN: Antwortet die Anlage beim ersten Stromtarif nicht, wird die Preiskategorie später neutral gestellt.
- AeroWIN: Eine von Hand geänderte Preiskategorie bleibt beim Abschalten des Stromtarifs stehen.
- AeroWIN: Eine alte Preiskategorie bleibt nach einem Lesefehler höchstens eine Stunde stehen.
- Preise und Heizkosten stehen in der Währung von Home Assistant statt immer in Euro.
- Kessel ohne Brennstoffzähler zählen bei den Heizkosten schon am laufenden Tag.
- Eine gelernte Lieferkorrektur verändert die erzeugte Wärme nicht mehr.
- Nach einem Ausfall des Stromzählers erscheint keine Wärme mehr ohne Kosten.
- Ein zurückgenommener Sack zählt bei den Heizkosten nicht mehr mit.
- Ein kurz fehlender Kesselwert bucht bei den Heizkosten keine zu hohen Beträge mehr.
- Wärmepumpe: „Starts je Stunde“ stimmt auch in der Nacht der Umstellung auf Winterzeit.

**Steuerung**
- Thermostat: Eine Vorgabe endet auch richtig, wenn die Anlage beim Neustart nicht erreichbar war.
- Thermostat: Eine abgebrochene Vorgabe lässt den Heizkreis nicht mehr im Heizprogramm stehen.
- Thermostat: Eine sofort wiederholte Vorgabe heizt auch, wenn ein Skript die erste abgebrochen hat.
- Zeitprogramme: Ein zweites Speichern überschreibt eine noch laufende Änderung nicht mehr.
- Zeitprogramme: Scheitert das Speichern, öffnet sich der Editor wieder mit den Eingaben.
- Ein zweites Warmwassermodul und ein zweiter Kessel mit Lagerraumbefüllung haben eigene Karten.
- Vier weitere Störcodes erscheinen mit Text und einem Hinweis zur Abhilfe.
- Eine Info-Meldung mit führender Null im Code gilt nicht mehr als Fehler.
- Meldungen: Der Hinweis zum Schließen am Bediengerät gilt nur noch für das InfoWIN Touch.

**Oberfläche**
- „Räume am Ziel“: Blau, Grün, Gelb und Orange sind deutlicher zu unterscheiden ([#182](https://github.com/xIceTea/HeatNexus/discussions/182)).
- Die Fenster für Räume, Strompreis und Heizkosten passen sich der Bildschirmbreite an ([#182](https://github.com/xIceTea/HeatNexus/discussions/182)).
- Fenster im Panel stehen am Computer nicht mehr über der Seitenleiste.
- Antwortet die Steuerung nicht, steht das jetzt auch in sonst leeren Reitern.
- Preise: Eine ungültige Zahl wird jetzt gemeldet, der gespeicherte Wert bleibt erhalten.
- Raumtemperaturen stehen in °F, wenn Home Assistant in °F rechnet.
- Der Fokus der Tastatur geht beim Neuaufbau und nach Fenstern nicht mehr verloren.
- Vorleser nennen zu Zahlen, Tasten und Feldern den Namen und zu Rückfragen den Text.
- Per Tastatur markierte Elemente liegen nicht mehr unter der oberen Leiste.
- Mit der Tastatur bleibt der Fokus im Verlauf und beim Nachtragen an derselben Stelle.
- Neben einer breiten Karte verschwindet in schmalen Fenstern nichts mehr.
- Schaubild: Die Übergabepumpe bewegt sich nur noch, wenn sie läuft, auch im Nebengebäude.
- Bei vielen Heizkreisen fehlen im Panel keine Tasten, Verlaufslinien und Warmwasserzeilen mehr.
- Passen nicht alle Tasten in den Schnellzugriff, steht darunter, wie viele fehlen.
- Verlauf: Gleichnamige Linien nennen den Heizkreis oder Kessel.
- Schaubild: Das Laufrad am Pumpenmodul folgt der Drehzahl der Pumpe statt der Anforderung.
- Schaubild: Ohne Messwert heißt es an einer Pumpe „kein Wert“ statt „Pumpe steht“.
- Schaubild: Lange Namen werden in der Mitte gekürzt, das letzte Wort bleibt lesbar.
- Schaubild: Der Füllgrad des Vorratsbehälters ist im hellen Design lesbar.
- Lange Namen von Heizkreisen brechen in „Im Blick“ seltener mitten im Wort um.
- Ausgewählte Reiter und Stunden der Automatik haben mit der Tastatur wieder einen vollständigen Rahmen.
- Schaubild: Helle Beschriftungen bleiben unter dem Mauszeiger lesbar.
- Beim Anordnen mit der Tastatur bleibt der Fokus auf der bewegten Karte oder dem Reiter.
- Eine in einem zweiten Fenster entfernte Steuerung hinterlässt keine Optionen mehr.
- Ist im Betriebssystem weniger Bewegung eingestellt, ruhen Pfeile, Pumpen und Mischer.
- Bei mehreren Kesseln steht in der Wartung über den Werten, zu welchem sie gehören.
- Karteneditor: Ein Wert steht nicht mehr doppelt, und das Symbol folgt der Anlage.
- Auch ältere Steuerungen und das InfoWIN Plus erscheinen mit Produktnamen statt mit Gerätekennung.
- Wird Enter gedrückt gehalten, bestätigt das nicht mehr gleich die nächste Rückfrage.
- Zugeklappte Karten in der Übersicht sind flach und lassen keinen leeren Kasten stehen.
- Anordnung: Der Hinweis an der Spaltenwahl lautet „1 Spalte“ und ist übersetzt.
- Einstellungen: Nach „Abbrechen“ geht es mit der Tastatur an derselben Stelle weiter.
- Karteneditor: Ein geleertes Feld blendet die Überschrift über Bild oder Liste aus.
- Karteneditor: Die Liste „Anordnung“ zeigt nach einem Wechsel der Anlage die richtigen Namen.
- Kartenauswahl, Karteneditor und Fehlermeldungen der Karten gibt es auch auf Englisch und Niederländisch.
- Haken und Datumsfelder sind im dunklen Erscheinungsbild jetzt ebenfalls dunkel.
- Übersicht, Wartung und Dashboard: Bei einem Ausfall der Steuerung steht, seit wann und was hilft.
- Übersicht: Lehnt die Steuerung das Passwort ab, sagt „Meldungen“, wo es neu einzugeben ist.
- Schnellzugriff: Tasten und Auswahlfelder sind gesperrt, solange die Steuerung nicht antwortet.
- Einrichtung und Reparaturen: Die Hinweise zur Adresse sagen jetzt, wie es weitergeht.
- Zeitprogramme und Softwarestand erscheinen auch bei einem Rechnernamen mit Großbuchstaben.
- Einrichtung: Eine neue Steuerung unter alter Adresse zeigt nicht mehr die Werte der vorigen.
- Einrichtung: Ein Kessel ohne eigenen Namen erscheint mit der Bauart statt mit „-“.
- Einstellungen: Unter „Verbindung“ steht auch ein eigener Port.
- Übersicht: Der Vorrat erscheint erst, sobald einer eingetragen ist.
- Übersicht: Beim ersten Einlesen ist zu sehen, dass es noch läuft.
- Schnellzugriff: Der gewählte Wert steht mittig wie die Beschriftung der Tasten.
- Einrichtung, Hinweise und Automatik: Viele Texte sind kürzer und verständlicher.
- Wartung: Restlaufzeiten wie bei „Asche entleeren“ erscheinen gleich nach dem Einlesen.
- Panel: Lange Namen auf Kacheln werden mit Trennstrich getrennt.
- Niederländisch: Stunden sind überall mit „u“ abgekürzt.
- Panel: „wird ausgeführt …“ bleibt auch bei zwei Befehlen kurz nacheinander stehen.
- Hilfe: Der Suchtext bleibt beim Einlesen der Anlage stehen.
- Einstellungen: Der Port für Modbus TCP steht jetzt im Abschnitt „Verbindung“.

**Diagnose**
- Im Diagnose-Download stehen Adresse und Seriennummer nicht mehr in den Reparaturhinweisen.
- Ein dauerhafter interner Fehler steht nur noch einmal im Protokoll statt bei jedem Abruf.

**Blueprints**
- „Störung melden“ meldet auch eine weitere Störung, die dazukommt, solange die erste noch ansteht.
- „Störung melden“ schickt dieselbe Meldung nach einem kurzen Verbindungsausfall nicht noch einmal.

## [1.18.0-beta.2] - 2026-12-24

### Highlight: Einstellungen im Panel, Brennerläufe und Heizkosten

Im Panel lassen sich jetzt alle Einstellungen ändern, auch Steuerungen und Wärmequellen. An BioWIN und PuroWIN steht jeder Brennerlauf mit Dauer und Grund für das Ende in der Auswertung. An AeroWIN und BioWIN ist zu sehen, wann Strom günstig ist und was die Wärme kostet. Im Reiter „Wartung“ steht ganz oben, was gerade zu tun ist. Für die Einrichtung reichen Adresse und Passwort.

### Neu

**Abruf**
- InfoWIN Touch: Auf der Karte „Abruf“ steht, wie viele Werte über Modbus TCP kommen.
- InfoWIN Touch: Ein weitergeleiteter Port lässt sich unter „Port für Modbus TCP“ eintragen.
- Im Profil „Individuell“ lässt sich selbst festlegen, wie oft die Werte abgerufen werden.
- Schongang ohne InfoWIN Touch: Messwerte werden alle 2 Minuten abgerufen, Betriebswerte alle 5.
- Kommen Messwerte nur alle 2 Minuten oder seltener, fehlt die Dauer von Zündphase und Ausbrand.

**Home Assistant**
- Im Marketplace steht HeatNexus jetzt in der Kategorie für Thermostate und Heizung.
- Im Logbuch steht, was an der Anlage oder in der App umgestellt wurde.
- Auswertung: Dort stehen diese Änderungen mit altem und neuem Wert.
- Hat ein Modul neue Software, steht das im Logbuch und in der Auswertung.
- Mit „Brennstoffenergie“ lässt sich der Verbrauch in kWh im Energie-Dashboard anzeigen.
- „Brennstoff reicht bis“ berücksichtigt im Herbst schon den kommenden Winter.
- Bei „Vorrat im Lager“ steht, wie lange er bei kaltem und mildem Wetter reicht.

**Kessel**
- BioWIN, LogWIN, PuroWIN: „Brenner in Betrieb“ zeigt, ob im Kessel gerade eine Flamme brennt.
- BioWIN, PuroWIN: Unter „Brennerläufe“ stehen die letzten Läufe mit dem Grund für das Ende.
- BioWIN, PuroWIN: Bei jedem Brennerlauf steht die Dauer von Zündphase und Ausbrand (ab BioWIN 2).
- BioWIN, PuroWIN: Starts durch den Frostschutz sind bei den Brennerläufen gekennzeichnet (ab BioWIN 2).
- BioWIN, PuroWIN: Abgerufene Blockade- und Abbruchzähler stehen je Woche unter „Brennerläufe“ (ab BioWIN 2).
- BioWIN, PuroWIN: Neue Kachel mit der höchsten Kesseltemperatur der letzten Heiztage (ab BioWIN 2).
- BioWIN: Eine Warnung erscheint, wenn der Kessel bei keinem Brennerlauf 60 °C erreicht (BioWIN 2).
- BioWIN: Ein neuer Sensor zeigt, wann die nächste Ascheaustragung ansteht (BioWIN 2).
- BioWIN, PuroWIN: Die nächste Wartung ist jetzt spätestens nach zwölf Monaten fällig.
- BioWIN: Eine Warnung erscheint, wenn die Freigabezeit die Pelletzuführung zu lange sperrt (BioWIN 2).
- BioWIN, PuroWIN: Eine Warnung erscheint bei langem Lauf nahe der Mindesttemperatur (ab BioWIN 2).
- PuroWIN: Unter „Befüllung anfordern“ steht, wann der Lagerraum zuletzt befüllt wurde.

**Oberfläche**
- Die Suche in der Hilfe findet auch Alltagswörter wie „Urlaub“ oder „duschen“.
- Wartung: Unter „Zu tun“ stehen fällige Pflege, Meldungen und knapper Vorrat.
- Wartung: Unter „Meldungen“ steht, wie oft eine Störung im letzten Jahr kam.
- Bei Heizkreis und Warmwasser ist zu sehen, wenn die Betriebswahl die Warmwasserladung sperrt.
- Steuerung: Bei einem eigenen Warmwassermodul ist jetzt auch die Betriebswahl zu sehen.
- Zeitprogramme: Unter „Darstellung“ lassen sich drei eigene Farben für die Balken wählen.
- Administratoren können die Optionen direkt im Panel ändern, im Menü unter „Einstellungen“.
- Dort lassen sich auch Adresse und Passwort ändern sowie Steuerungen hinzufügen und entfernen.
- Auch Wärmequellen wie Solar oder Ofen lassen sich jetzt unter „Einstellungen“ verwalten.
- Das Zahnrad am Eintrag in Home Assistant öffnet die Einstellungen im Panel.
- Nach der Einrichtung lassen sich unter „Erster Start“ Umfang und Abruf der Werte wählen.
- „HeatNexus vervollständigen“ in den Einstellungen zeigt, was sich noch einrichten lässt.
- Mit „Alle als gelesen markieren“ verschwinden in den Einstellungen alle gelben Punkte auf einmal.
- Neue Einstellungen haben für Administratoren einen gelben Punkt, bis sie gelesen sind.
- In den Einstellungen steht die Version. Ein grüner Punkt heißt, dass es ein Update gibt.
- AeroWIN, BioWIN: Der Strompreis lässt sich in den Einstellungen eintragen, fest oder aus einer Entität.
- Nord Pool und Tibber liefern die Preise des ganzen Tages, auch für den Energy Pilot.
- Auswertung: Bei „Strompreis“ sind weitere Tage als Prognose zu sehen, wenn die Quelle sie liefert.
- BioWIN: Der Strompreis lässt sich täglich an den Hybridmanager übergeben (Vorschau).
- AeroWIN, BioWIN: Auswertung: „Strompreis“ zeigt günstige Stunden, mit Hybridmanager auch im Vergleich zu Pellets.
- AeroWIN, BioWIN: Auswertung: „Heizkosten“ zeigt Wärme und Kosten je Erzeuger für heute, Monat und Jahr.

**Wärmepumpe**
- AeroWIN: Im Reiter „Wartung“ lässt sich eintragen, wann der Verdampfer zuletzt gereinigt wurde.

### Geändert

**Abruf**
- Wartung: Zählerstände, Abruf und Menüansicht sind zugeklappt. Das Wichtigste steht in der Kopfzeile.
- InfoWIN Touch: Unter „Abruf“ stehen Ausfälle von Modbus TCP und ein fälliger Neustart.
- InfoWIN Touch: Ein eingeschalteter Modbus-Server wird automatisch genutzt. Im Schongang kommen die Werte dann öfter.
- InfoWIN Touch: Das Datum im Neustart-Hinweis berücksichtigt jetzt auch Werte über Modbus TCP.

**Automatik**
- Ohne Puffer warten „Nur Warmwasser“, Heizpause und starke Absenkung, bis der Brennerlauf zu Ende ist.

**Einrichtung**
- Für die Einrichtung reichen Adresse und Passwort. Am Ende steht die getroffene Auswahl.
- Bei einer neuen Einrichtung sind die vorgeschlagenen Namen in der Sprache von Home Assistant.
- Das Dashboard „Heizung“ ist bei neuen Einrichtungen aus. Bei bestehenden ändert sich nichts.
- Abrufprofil und LON-Bus stellen sich automatisch ein. Eine eigene Wahl bleibt erhalten.
- Der Port steht zugeklappt unter „Anderer Port“, solange er 80 ist.
- Wärmequellen: In der Hilfe steht jetzt, was Ein- und Ausschaltwert einer Schwelle bedeuten.
- Eine neue Steuerung übernimmt Profil, LON-Bus und Modbus TCP nicht mehr von der ersten.
- Zurück auf „Für den Alltag“ schaltet Fachparameter wieder ab. Eigene Namen bleiben erhalten.

**Oberfläche**
- Tasten, Schalter, Überschriften und Hinweise sehen in allen Reitern gleich aus.
- Bei Bedienung mit der Tastatur ist das gewählte Element überall gleich gut zu erkennen.
- Farbig sind nur noch Zustände von Kessel und Automatik. Fehlende Werte sind blasser.
- Auf Niederländisch heißt die Steuerung überall „regelaar“, zur Unterscheidung von der Automatik.
- Zahlen haben in Steuerung, Automatik, Zeitprogrammen und Einstellungen große Tasten „−“ und „+“.
- BioWIN, PuroWIN: „Laufzeit je Start“ heißt jetzt „Brennerläufe“ und zeigt die letzten Läufe.
- Auswertung: Kennwerte ohne Ergebnis stehen zugeklappt am Ende der Karte.
- Automatik: Bei der Auswertung stehen nur Kennwerte mit Ergebnis, sobald es welche gibt.
- In der Hilfe zur Betriebsphase stehen mögliche Gründe für „Brenner gesperrt“.
- Die Hilfe warnt bei „Brenner sperren“ vor Frost und beim Handbetrieb vor zu heißem Vorlauf.
- Ein zweiter Tipp auf den offenen Reiter springt nach oben.
- Wartung: Neben dem Termin einer Pflege steht auch, wie viele Stunden noch bleiben.
- Die „Dashboard-Vorlage“ ist jetzt eine eigene Karte unter „Einstellungen“.
- Auf breiten Bildschirmen sind die Einstellungen zweispaltig.
- Wartung: Der Brennstoffverbrauch steht bei den Zählerständen, der Befüllgrad beim Vorrat.
- Menüansicht: Wer in Home Assistant nur Leserechte hat, kann keine Werte mehr ändern.

**Home Assistant**
- Hilfetexte, Einrichtung und Reparaturmeldungen sind kürzer.
- In der Anleitung steht jetzt, wie die Auswertung rechnet.

### Behoben

**Anlagenteile**
- Umlaute in den Namen von Heizkreisen werden jetzt richtig übertragen.
- LON-Bus: Messwerte mit Namen, etwa die Brennkammertemperatur, sind nach dem Einlesen eingeschaltet.

**Automatik**
- „Nur Warmwasser“ schreibt nichts mehr, wenn die Betriebswahl nicht gelesen werden konnte.
- „Automatik einrichten“ schlägt von HeatNexus nur noch Raumtemperaturen als Räume vor.
- Adaptive Heizkurve: Mit nur einem Thermostat wird der Raumsollwert höchstens um 1 K gesenkt.
- Ist der Sensor der Automatik abgeschaltet, steht in der Übersicht kein Zustand mehr dafür.
- Die Automatik läuft weiter, wenn Home Assistant HeatNexus nicht entladen kann.
- Wird ein Eintrag gelöscht oder deaktiviert, wird danach nichts mehr automatisch an der Heizung verstellt.
- Die Automatik behält alle Räume, wenn mehrere Entitäten zugleich umbenannt werden.
- Konnte beim Entfernen der Automatik etwas nicht zurückgestellt werden, bleibt die Reparaturmeldung stehen.
- Klappt das Zurückstellen nicht, wird es auch bei „Beobachten“ und „Empfehlen“ wiederholt.
- Eine von Hand geänderte Betriebswahl wird dabei nicht überschrieben.
- Modus und Stil sind sofort aktuell, auch bei einer offenen Eingabe.
- Beim Speichern in den Einstellungen werden nur geänderte Werte gesendet, auch bei den Heizgrenzen.
- Eingaben während des Speicherns oder nach dem Zuklappen gehen nicht mehr verloren.
- Ungültige Eingaben werden jetzt gemeldet und nicht mehr als gespeichert angezeigt.
- Eine gespeicherte Heizgrenze ist sofort zu sehen, nicht erst nach der nächsten Prüfung.
- Nach „Automatik entfernen“ werden die übrigen Heizkreise auch bei offener Eingabe wieder aktualisiert.
- Klappt der Wechsel des Profils nicht, steht in der Auswahl wieder das bisherige.

**Auswertung**
- Nach einem Ladefehler bleiben die Kacheln stehen und werden kurz darauf aktualisiert.
- BioWIN: Bei „Brennerläufe“ zählen jetzt auch Tage mit der Meldung „Wartung“.
- BioWIN: Mit Messwerten aus dem LON-Bus steht der Kessel nicht mehr doppelt da.
- Bei „Laufzeit“ und „Laufzeit heute“ zählt ein Verbindungsausfall nicht mehr mit.
- Ist die Verbindung zur Anlage weg, wird mit den letzten Werten nicht mehr weitergerechnet.
- Bleibt die Auswertung offen, werden die Werte alle fünf Minuten aktualisiert.
- Auf Englisch und Niederländisch ist das Datum jetzt so geschrieben, wie es dort üblich ist.
- AeroWIN: Der Hinweis zur E-Heizung kommt ab Software 1.20 erst nach 12 Stunden am Tag.
- BioWIN, PuroWIN: Ein nachgetragenes früheres Datum verschiebt eine gemeldete Wartung nicht mehr.
- Die Auswertung lädt auch dann, wenn HeatNexus gerade neu startet.
- Tageswerte und Laufzeiten bleiben beim Neustart erhalten, auch wenn die Anlage nicht antwortet.

**Einrichtung**
- Eine neue Wärmequelle übernimmt Namen und Bereich einer entfernten nicht mehr.
- Geleerte Felder einer Wärmequelle bleiben leer, auch nach einem Eingabefehler.
- Dieselbe Adresse lässt sich nicht mehr mit zwei verschiedenen Ports einrichten.
- Nach dem Anpassen der Entitäts-IDs bleiben Strompreis und Stromzähler der Wärmepumpe ausgewählt.
- Bei „Neu konfigurieren“ lässt sich keine andere Steuerung derselben Heizung mehr eintragen.
- Beim Entfernen einer Steuerung bleiben keine Geräte mehr übrig, auch wenn HeatNexus nicht geladen ist.
- Wird ein Dialog während der Prüfung geschlossen, wird nichts mehr gespeichert.
- Nach einem Adresswechsel stehen in der Auswertung keine Daten einer entfernten Steuerung mehr.
- Beim Adresswechsel bleiben auch Antwortzeiten und Tagespreise des Stromtarifs erhalten.
- „Anlage neu erkennen“ liest die übrigen Einträge auch ein, wenn einer nicht neu lädt.

**Oberfläche**
- „Brenner gesperrt“ ist im Systemstatus nicht mehr grün.
- Im Systemstatus steht jeder Heizkreis in einer eigenen Zeile.
- Nach einer mit Dauer 0 beendeten Vorgabe steht sofort wieder der Sollwert der Anlage da.
- Ausschalten am Thermostat oder eine neue Betriebswahl beendet auch eine laufende Vorgabe.
- Eine ausgewählte Betriebswahl bleibt nach einer Vorgabe am Thermostat stehen.
- Ändern zwei Personen gleichzeitig dasselbe Zeitprogramm, bleiben beide Änderungen erhalten.
- Vorleseprogramme lesen in Steuerung und Automatik jetzt auch die Namen der Auswahlfelder vor.
- Automatik: Die vorhergesagten Temperaturen im Tagesverlauf sind im hellen Design besser lesbar.
- Bei gleichnamigen Warmwasserwerten steht in der Übersicht, zu welchem Heizkreis sie gehören.
- Steuerung: Beim Heizkreis steht jetzt das Zeitprogramm, das in der Betriebswahl gewählt ist.
- Steuerung: Auch auf Englisch steht beim Warmwasser das WW-Programm und nicht die Zirkulation.
- Steuerung: Beim Warmwasser steht jetzt der Sollwert des Heizkreises, an dem der Speicher hängt.
- Steuerung: Bei zwei Kesseln steht an gleichnamigen Tasten, zu welchem sie gehören.
- Sind die Erklärungen ausgeschaltet, ist auch das „?“ an Puffer und Silentmode weg.
- Die Anordnung bleibt gespeichert, wenn sich zwei Reiter kurz nacheinander ändern.
- Das gilt auch, wenn zwei Geräte sie direkt nach dem Start ändern.
- Mit dunklem Farbsatz ist unter kurzen Reitern kein heller Streifen mehr.
- Beim Laden steht im Schaubild des Dashboards nicht mehr, dass keine Anlage eingelesen ist.
- Gibt es keine Zeitprogramme, steht über dem Hinweis „Zeitprogramme“ statt „HeatNexus“.
- Das „?“ lässt sich am Handy leichter treffen.
- Die Erklärungen im Reiter „Hilfe“ gibt es jetzt auch auf Englisch und Niederländisch.
- Die Erklärungen in der Hilfe sind in jeder Sprache alphabetisch sortiert.
- Das „?“ an laufenden Zeitprogrammen und das „×“ im Verlauf sind besser lesbar.
- Ist die gewählte Außentemperatur abgeschaltet, wird stattdessen die der Anlage angezeigt.
- Dashboard: Die Kacheln der Übersicht lassen sich mit der Tastatur öffnen.
- Dashboard: Kann der Karteneditor die Anlagen nicht laden, zeigt er das an und lädt erneut.
- Dashboard: Im Karteneditor bleibt die Reihenfolge von Anlagenwerten und eigenen Sensoren erhalten.
- Dashboard: Eine neue Schaubild-Karte bleibt nach dem Bearbeiten bei der ersten Anlage.
- Dashboard: Die Kartenformulare gibt es jetzt auch auf Englisch und Niederländisch.
- Ein geleertes Zahlenfeld schreibt keine 0 mehr an die Anlage.
- Lehnt die Anlage eine Zahl ab, steht im Feld gleich wieder der gültige Wert.
- Lässt sich eine Ladung nicht abbrechen, steht der Grund jetzt in der gewählten Sprache da.
- Dashboard: Das Schaubild bleibt bei einem Ladefehler stehen und lädt kurz darauf neu.
- Wartung: Ein fehlendes Pflegedatum ist jetzt auch neben anderen Terminen zu sehen.
- Ohne Verbindung zur Steuerung steht bei „Meldungen“ nicht mehr „Keine Störung“.
- Ist im Verlauf keine Linie gewählt, erscheint keine Fehlerkarte mehr.
- Eco, Comfort, Erklärungen und Außentemperatur gelten bei mehreren Einträgen jetzt überall gleich.
- Automatik: „+“ an einer leeren Heizgrenze trägt nicht mehr den kleinsten Wert ein.
- „Warmwasser laden abbrechen“ stellt den Heizkreis nicht mehr auf eine veraltete Betriebswahl zurück.
- Steuerung: Änderungen mit „−“ und „+“ gehen beim schnellen Verlassen der Seite nicht mehr verloren.
- Dashboard: Nach dem ersten Einlesen erscheint das Schaubild ohne Neuladen der Seite.
- Dashboard: Das Schaubild rechnet nur noch neu, wenn sich ein gezeigter Wert ändert.
- Einstellungen: „Speichern“ bleibt nach dem Berichtigen einer Eingabe nicht mehr gesperrt.
- Einstellungen: Fehler- und Erfolgsmeldungen erscheinen nur noch, wenn sie zutreffen.
- Einstellungen: Eine halb getippte Entität bleibt stehen, während eine Steuerung eingelesen wird.

**Kessel**
- BioWIN, PuroWIN: Fällt die Steuerung aus, wird ein Brennerlauf nicht mehr zu lang angezeigt.
- BioWIN, LogWIN: „Betriebswahl“ steht nicht mehr auf „AUS“, während der Kessel läuft ([#236](https://github.com/xIceTea/HeatNexus/issues/236)).
- Beim Ausschalten des Kessels wird jetzt gewarnt, dass der Frostschutz dann auch aus ist.
- In der Hilfe steht nicht mehr, dass jede Bestätigungstaste nur einen Zähler zurücksetzt.

**Meldungen**
- Bei FE323 und FE330 steht jetzt der richtige Hinweis, bei AL188 der deutsche Text.
- LogWIN: Bei AL68 und AL81 steht jetzt, wie sich die Störung beheben lässt.
- Störungen am Kessel lassen sich auch nach einem kurzen Aussetzer beim Start zurücksetzen.
- Nach einem kurzen Aussetzer beim Start fehlt die Meldungsliste nicht mehr für längere Zeit.
- Eine Störung bleibt sichtbar, auch wenn das Gerät einmal in der Geräteliste fehlt.
- „Meldungen leeren“ löscht auch die übrigen Einträge, wenn sich einer nicht löschen lässt.
- Fehlt in der Meldungsliste die Verbindung, steht der Hinweis jetzt in der eigenen Sprache da.

**Wärmepumpe**
- AeroWIN: Ist der Strompreis der Anlage zu hoch, wird der größte zulässige Wert übergeben.
- AeroWIN: Kostet der Strom den ganzen Tag gleich viel, gilt er nicht mehr als teuer.
- AeroWIN: Werden Strompreise für den Energy Pilot gleich wieder abgeschaltet, wird nichts mehr geliefert.
- Nord Pool: Die Preise von heute bleiben erhalten, wenn der Abruf für morgen scheitert.

**Abruf**
- InfoWIN Touch: Der Abruf läuft weiter, auch wenn sich die Modbus-Zuordnung gerade ändert.
- InfoWIN Touch: Fällt nur die Weboberfläche aus, wird das jetzt auch mit Modbus TCP erkannt.
- Bestätigt die Anlage ein Zeitprogramm nicht, wird es beim nächsten Abruf noch einmal gelesen.
- Ein gespeichertes Zeitprogramm erscheint auch, wenn die Anlage nicht gleich antwortet.
- Die Aktion „Zeitprogramm setzen“ ändert nur noch die angegebenen Wochentage.
- Geänderte Werte und Zeitprogramme springen nicht mehr zurück, wenn gerade ein Abruf läuft.
- Eine zurückgesetzte Störung erscheint nicht erneut, wenn gerade ein Abruf läuft.
- Antwortzeiten bleiben erhalten, wenn beim Start eine von mehreren Steuerungen nicht antwortet.
- Kommt von der Anlage eine unlesbare Antwort, bleibt der letzte Wert stehen.
- Zwei schnelle Änderungen hintereinander kommen in der richtigen Reihenfolge an der Anlage an.

**Blueprints**
- „Störung melden“ gibt keine Entwarnung mehr, wenn nur die Verbindung abreißt.
- „Heizkreis bei Abwesenheit absenken“ stellt auch nach einem Verbindungsausfall wieder zurück.
- „Betriebsdauer erfassen“ erkennt den Stillstand auch auf Englisch und Niederländisch.

**Diagnose**
- Im Diagnose-Export stehen keine Personen aus der Automatik mehr.

**Reparaturen**
- InfoWIN Touch: Nach einer neuen Einrichtung bittet ein Hinweis, das Gerät kurz stromlos zu machen.
- „Löschen“ entfernt nur noch die Entitäten, die im Dialog aufgelistet sind.
- Beim Entfernen einer Steuerung verschwinden auch die Hinweise zu Moduluhren und Energy Pilot.

**Sonde**
- Private IP-Adressen und MAC-Adressen anderer Geräte werden jetzt auch im Freitext geschwärzt.
- Auch die Seriennummer des Geräts, IPv6-Adressen und Windows-Benutzernamen werden geschwärzt.
- Beim Aufruf mit `all` entsteht jetzt auch eine geschwärzte ZIP.
- Bricht die Sonde ab, werden die bisher gelesenen Dateien trotzdem geschwärzt.
- Die Sonde liest weiter, auch wenn eine Ausgabedatei in Excel geöffnet ist.
- Antwortet die Steuerung mitten im Lauf nicht mehr, wird das bisher Gelesene gepackt.

**Verbindung**
- InfoWIN Touch: Für den Hinweis zum Protokoll zählen auch Abfragen einer gescheiterten Einrichtung.

## [1.18.0-beta.1] - 2026-12-21

### Highlight: Modbus TCP am InfoWIN Touch und Heizkurve ohne Wartewoche

Am InfoWIN Touch ab Software 3.3.0 liest HeatNexus Werte mit Register über Modbus TCP. Damit sinkt die Zahl der HTTP-Anfragen an das Touch. Die adaptive Heizkurve spielt beim Einschalten die Woche davor aus dem Rekorder nach und schreibt danach sofort. Ein Kessel am Pufferlademodul lässt sich als Wärmequelle anlegen und zeigt Temperatur und Leistung. An Kessel und Ofen ohne Anschluss an die Steuerung zählt HeatNexus eingefüllte Säcke und die Reinigung nach Betriebsstunden. Ein verlorener Gesamtzähler lässt sich nachtragen.

### Neu

**Anlagenteile**
- Solar ES und IO5500 erscheinen mit den Werten je Kollektor, Speicher und Energiezählkreis.
- Temperatur und Leistung eines am Pufferlademodul gebundenen Kessels erscheinen am Modul ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).

**Automatik**
- Beim Einschalten der Heizkurve spielt die Automatik die Woche davor aus dem Rekorder nach.
- Lange Listen im Dialog „Automatik einrichten“ haben ein Suchfeld, Gewähltes steht oben.

**Einrichtung**
- Ein Kessel hinter dem Pufferlademodul lässt sich als Wärmequelle „Kessel“ anlegen ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).
- Die Wärmequelle „Kessel“ übernimmt ohne eigene Auswahl die Kesseltemperatur vom Modul ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).

**Reparaturen**
- Ein Hinweis meldet Module, deren Uhr mehr als 5 Minuten falsch geht ([#140](https://github.com/xIceTea/HeatNexus/discussions/140)).

**Verbindung**
- Am InfoWIN Touch ab 3.3.0 liest HeatNexus Werte mit Register wahlweise über Modbus TCP ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Der Diagnose-Export zeigt Zustand und Zähler von Modbus TCP.
- AeroWIN: Wärmemenge Heizen und Energiemenge Kühlen kommen ab Touch 3.6.2 über Modbus TCP.

**Auswertung**
- AeroWIN: Die Auswertung zeigt Starts je Stunde, Volumenstrom unter Minimum und E-Heizung.

**Kessel**
- Die Aktion „Zählerstand nachtragen“ stellt einen verlorenen Gesamtzähler wieder her, als Endstand oder Zuschlag ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).
- Im Reiter „Wartung“ öffnet ein Stift am Gesamtzähler das Fenster „Zählerstand nachtragen“ ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).

**Wärmequellen**
- Kessel und Ofen zählen eingefüllte Säcke per Taste und führen den Vorrat ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).
- Kessel und Ofen zählen die Reinigung nach Betriebsstunden, solange sie Wärme liefern ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).
- Ein neuer Kessel am Pufferlademodul nimmt die Kesselleistung als Bedingung ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).
- Im Reiter „Wartung“ stehen Sacktasten, Rest und „Reinigung erledigt“ der Quelle ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).

### Geändert

**Auswertung**
- Tage mit Notbetrieb oder Störung zählen nicht zur Laufzeit je Start.
- BioWIN 2: Die Laufzeit je Start zeigt unter einer Stunde einen Hinweis.
- Zu kalte Räume und Nächte erscheinen blau, zu warme orange ([#182](https://github.com/xIceTea/HeatNexus/discussions/182)).
- Das Fenster eines Kennwerts ist breiter ([#182](https://github.com/xIceTea/HeatNexus/discussions/182)).

**Automatik**
- Modus und Stil zeigen mit einem Punkt, was gilt, etwa „Beobachten“ in einer Rechenwoche.
- Die Kachel „Adaptive Heizkurve“ beschriftet den Wert als Verschiebung des Raumsollwerts.

**Oberfläche**
- Tasten, Felder, Karten und Umschalter tragen in allen Reitern dieselben runden Ecken.
- Umschalter in Auswertung und Darstellung heben die Auswahl wie die Zeitprogramme hervor.
- Tooltips erscheinen in allen Reitern in umgekehrten Farben.
- Gesperrte Tasten erscheinen in allen Reitern gleich blass.
- Schriften sind in allen Reitern einheitlich und wachsen mit der Schriftgröße von Home Assistant.
- Karten haben in allen Reitern denselben Innenabstand.
- Der farbige Schriftzug trägt die Farben des Zeichens.
- Im ganzen Panel bleiben Zahl und Einheit beim Zeilenumbruch zusammen.
- Zeitprogramme stehen auf breiten Bildschirmen zu zweit nebeneinander, ohne leere Spalte daneben.

**Einrichtung**
- Der Hilfetext zum Panel nennt, was sonst fehlt.
- Ohne Antwort aus 10.254.253.x, 10.8.x.x oder 10.9.x.x nennt die Einrichtung diese intern belegten Bereiche.
- „Passwort erneuern“ erinnert daran, dass die Reset-Taste am InfoWIN Touch die Werksanmeldung zurückholt.

**Werte**
- „Mischventil vorhanden“ und „Hydraulikschema Solar“ sind nur noch Anzeige; die alte Auswahl meldet die Reparatur.

**Kessel**
- Betriebsstunden, Brennerstarts, Anheizvorgänge und Brennstoffverbrauch gesamt lassen sich nur erhöhen ([#183](https://github.com/xIceTea/HeatNexus/discussions/183)).

**Diagnose**
- Der Diagnose-Export nennt die Produktkennung des Bediengeräts.

### Behoben

**Anlagenteile**
- BioWIN, FireWIN, JetWIN, SilvaWIN, VarioWIN: Kessel ohne gemeldete Funktion heißen wie die Baureihe.
- BioWIN, JetWIN, LogWIN: Weitere Kessel nur mit LON-Bus tragen den Namen der Baureihe.
- Die Funktion für einen fremden Kessel heißt „Externer Wärmeerzeuger“.

**Anzeige**
- BioWIN, FireWIN, JetWIN, LogWIN, SilvaWIN, VarioWIN: Reine LON-Kessel stehen vorn, mit Flammensymbol und Statuszeilen.

**Befund**
- BioWIN, FireWIN, JetWIN, LogWIN, SilvaWIN, VarioWIN: Ein Kessel nur mit LON-Bus zählt als eigener Wärmeerzeuger.
- Eine angelegte Wärmequelle der Art Wärmepumpe, Kessel oder Fernwärme zählt als eigener Wärmeerzeuger.
- Die Auswertung misst jede Anlage nur einmal je Takt, auch wenn mehrere eingerichtet sind.

**Oberfläche**
- „Ansicht bearbeiten“ und die Tasten für Breite, Spalten, Ausblenden springen nicht mehr nach oben.
- Meldungen über misslungenes Laden oder Speichern erscheinen in der eingestellten Sprache.
- Scheitert „Übernehmen“ oder „Verwerfen“ an einem Vorschlag der Automatik im Schaubild, erscheint eine Meldung.

**Schaubild**
- BioWIN, FireWIN, JetWIN, LogWIN, SilvaWIN, VarioWIN: Kessel nur mit LON-Bus erscheinen als Wärmeerzeuger.
- LogWIN, SilvaWIN: Kessel nur mit LON-Bus zeigen die Kesseltemperatur.
- VarioWIN: Das Schaubild zeichnet den Kessel als Pelletskessel.
- AeroWIN: Das Schaubild zeichnet die E-Heizung als Heizstab mit Vorlauftemperatur.

**Sonde**
- Die Sonde schwärzt auch die Kennung des Bediengeräts ([#159](https://github.com/xIceTea/HeatNexus/discussions/159)).

**Werte**
- BioWIN, FireWIN, LogWIN, VarioWIN: Die Sperre für zwei Kessel gilt auch mit einem reinen LON-Kessel.
- Zahlenfelder ohne gemeldeten Bereich nehmen auch Werte unter 0 und über 100 an.
- Ein Wert bleibt nach einer einzelnen Ablehnung durch die Anlage im Abruf.
- Umlaute und ß in Namen aus der DOS-Codepage CP850 erscheinen richtig.
- Ohne Uhr der Steuerung rechnet HeatNexus das Alter der Startwerte in Ortszeit.
- Ein Fühler, der nach einem Neustart fehlt oder defekt ist, zeigt keinen alten Wert mehr.

**Automatik**
- Absenkziele der Automatik bleiben bei mindestens 6 °C und im 0,5-K-Raster der Steuerung.

**Einrichtung**
- Die Umstellung auf dauerhafte Kennungen bricht bei doppelter Zielkennung den Start nicht mehr ab.
- Neuere Fassungen von Home Assistant schreiben bei der Gerätesuche keine Abkündigungswarnung mehr ins Protokoll.

**Thermostat**
- Eine Reparaturmeldung erscheint, wenn sich die Betriebswahl nach einer befristeten Vorgabe nicht zurückstellen lässt.

**Verbindung**
- Jeder Schreibversuch wartet höchstens 20 Sekunden auf die Anlage.
- Ein abgewiesenes Passwort beim Schreiben erscheint als Anmeldefehler.

**Kessel**
- Zähler „heute“ und „seit Start“ lassen sich ohne Fehler einschalten.

## [1.17.0] - 2026-12-14

### Highlight: Schonender Abruf am InfoWIN Touch, Menüansicht und Lager

HeatNexus fragt das InfoWIN Touch so sparsam ab, dass das Zugriffsprotokoll klein bleibt, und warnt, bevor es vollläuft. Die Menüansicht öffnet alle vier Bedienebenen eines Geräts wie das Bediengerät. Lieferungen, Säcke und erledigte Pflege stehen im Reiter „Wartung“. Die Automatik führt mit der adaptiven Heizkurve den Raumsollwert nach den Thermostaten.

### Beim Aktualisieren

- Das Abfrageintervall beträgt mindestens 60 Sekunden; ein kleinerer Wert steigt beim Laden auf 60.
- Der Sensor „Vorratsbehälter Status“ meldet in jeder Sprache dieselben Zustände; Automationen brauchen die neuen.
- Manche niederländischen Auswahlwerte heißen anders; Automationen mit dem alten Text brauchen den neuen.
- AeroWIN: Zähler ab dem Heizstart heißen „… seit Heizstart“, die Entitäts-ID zieht mit.
- AeroWIN: Der Zusatzwert „Anzahl Starts seit Start“ entfällt und wird beim Update gelöscht.
- BioWIN: Eine Taste ersetzt das Eingabefeld „Vorratsbehälter befüllt?“; Automationen müssen angepasst werden.
- PuroWIN: Der bisherige „Alarmcode“ heißt „Anlage Sollwert Warmwasserbetrieb“, „Alarmtext“ entfällt.

### Neu

**Abruf**
- InfoWIN Touch: HeatNexus fragt so selten ab, dass das Zugriffsprotokoll klein bleibt ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: Zwei Hinweise melden, bevor das Protokoll vollläuft und die Anzeige ausfallen kann ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: Der Sensor „Neustart-Hinweis“ nennt das voraussichtliche Datum des Hinweises ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- Einrichtung und Optionen legen das Profil des Abrufs fest, am Touch samt Laufzeit ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- Die Karte „Abruf“ im Reiter „Wartung“ zeigt Profil, Abfrageintervall und Abfragen je Gerät ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: In der Karte „Abruf“ lassen sich Funktionen für einen Sparbestand abwählen ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).

**Menüansicht**
- Die Menüansicht öffnet alle vier Bedienebenen auf Zeit; Info- und Betreiberebene stehen allen offen.
- Werte der Menüansicht lassen sich in Home Assistant aufnehmen und herausnehmen.
- „Neu lesen“ ruft die Werte des gezeigten Menüs sofort ab.
- Die Karte „Abruf“ zählt, wie oft die Menüansicht heute geöffnet wurde.

**Automatik**
- Die Automatik führt mit der adaptiven Heizkurve den Raumsollwert nach den Thermostaten.
- Eine Wärmequelle lässt sich als Ofen anlegen; Hausmodell und Heizkurve rechnen ohne Ofenwärme ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Auf Wunsch misst die Automatik die eigene Wirkung; eine Kachel zählt Eingriffe je Woche.

**Energy Pilot**
- Der Sensor „Preisquelle“ zeigt, ob die Preise vom Bediengerät oder aus Home Assistant kommen.
- AeroWIN: HeatNexus liefert dem Energy Pilot Strompreise aus Home Assistant, als Vorschau ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Der Energy Pilot lässt sich in der Einrichtung und ohne Serviceebene schalten.
- AeroWIN: Marktpreis, Preiskategorie und Tagesminimum des Energy Pilot erscheinen als Sensoren.
- AeroWIN: Beim Stopp von Home Assistant und beim Ausschalten steht die Preiskategorie neutral.
- AeroWIN: Die Meldung E384 gilt nicht als Störung, solange HeatNexus Strompreise liefert.

**Wartung**
- Lieferungen lassen sich mit Liefertag und Preis eintragen, ändern und löschen ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- Eine Lieferung lässt sich in Säcken eintragen; die Liste nennt dann die Anzahl ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- Die Einzelheiten zum Brennstoff listen Lieferungen und die Kosten je Jahr ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- Die Einzelheiten einer Pflege listen die erledigten Tage; jeder lässt sich korrigieren und löschen ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- BioWIN: Eine Taste quittiert die Befüllung des Tages- oder Wochenbehälters ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- BioWIN: Lieferungen stellen das Warnlevel Lagerraum ein; die Karte Brennstoff zeigt den Befüllgrad ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- BioWIN, PuroWIN: Der Kaminkehrer-Einsatz erscheint im Reiter Wartung.

**Auswertung**
- Oben in der Auswertung stehen die Hinweise; einzelne lassen sich je Nutzer ausblenden.
- Kennwerte aus Auswertung und Wartung lassen sich in der Übersicht unter „Im Blick“ anheften.
- Kacheln der Auswertung lassen sich breiter stellen und zeigen dann den Zeitraum.
- Die Auswertung zeigt je Puffer den Abstand zur nächsten Anforderung und den Trend.
- Die Auswertung zeichnet Zustand der Automatik, Brennerläufe und Umstellungen an der Steuerung auf.
- Eine abweichende Heizgrenze nennt, was die Windhager-Anleitung prüfen lässt.

**Oberfläche**
- Unter „Anordnung“ stellt jeder Nutzer Schnellzugriff, „Im Blick“ und Systemstatus je Anlage zusammen.
- „Standard wiederherstellen“ verwirft die eigene Wahl für Schnellzugriff und „Im Blick“.
- Unter „Anordnung“ lassen sich Gruppen der Auswertung je Nutzer ausblenden.
- Das Fenster „Darstellung“ zeigt jede Wahl sofort in einer Vorschau.
- Heizen, Warmwasser und Zirkulation lassen sich im Fenster „Darstellung“ auf eigene Karten trennen.
- Die Farbskala der Zeitprogramme lässt sich im Fenster „Darstellung“ wählen.
- Die Steuerung zeigt je Puffermodul eine Karte mit Betriebswahl und Werten.
- Das Schaubild zeigt an einer Wärmequelle die gewählten Temperaturen ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Ohne Raumfühler als Entität am Heizkreis zeigt das Schaubild die Raumtemperatur des Thermostats.
- Eine Auswahl nennt einen nicht angebotenen Wert der Steuerung im Panel und als Attribut.
- Der Karteneditor nennt, was die Karte aus der Darstellung in HeatNexus übernimmt.
- Die Hilfe erklärt „Anordnung“, „Darstellung“ und die Menüansicht.

**Werte**
- Einrichtung und „Neu konfigurieren“ fragen den Port ab, etwa für eine Portweiterleitung ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Alarmcode, COP aktuell und die Zustände von PV-Eingang und Silentmode erscheinen.
- AeroWIN: Der Sensor „E-Heizung“ zeigt, ob die E-Heizung läuft.
- AeroWIN: Die Anlagenkonfiguration nennt das Schema der Wärmepumpe als Text.
- BioWIN, DuoWIN, AeroWIN: Die Währung der Anlage lässt sich auswählen.
- BioWIN, LogWIN: Die Restlaufzeit bis zur Messung im Kaminkehrerbetrieb erscheint.
- BioWIN, PuroWIN: Der Betriebszustand nennt Betriebsweise, Brennstoffzuführung und Brennerphase als Attribute.
- LogWIN: „Türen schließen“ meldet wie am Touch eine offene Tür bei heißem Kessel.
- PuroWIN, BioWIN, DuoWIN: „Wartungsintervall neu starten“ startet die Laufzeit bis Wartung neu, auch am Hybrid.
- PuroWIN, BioWIN, LogWIN, DuoWIN: Der Betriebszustand nennt die Sonderbetriebsart als Text.
- PuroWIN: Die Werksebene zeigt die Mindestflammenstabilisierung von Thermocontrol.

**Diagnose**
- Der Diagnose-Export nennt Profil, Abfragen je Durchlauf, Gerät und Klasse sowie Antworten je Status.
- Der Diagnose-Export nennt je Gerät Verbindung, Paketverlust und den Gang der Moduluhr.
- Der Diagnose-Export nennt, welche Werte nach den Einstellungen der Anlage entfallen und warum.
- InfoWIN Touch: Der Diagnose-Export nennt Abstand und Tage bis zum Hinweis.
- Die Sonde liest eine Anlage auch über Modbus TCP ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).

### Geändert

**Abruf**
- Abgeschaltete Entitäten fragt HeatNexus nicht ab ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- Nach einer Änderung aus Home Assistant ruft HeatNexus auch die zugehörigen Werte sofort ab.
- Nach einer geänderten Einstellung erscheinen und entfallen passende Werte ohne „Anlage neu erkennen“.
- HeatNexus ruft Software- und Hardwarestand nur beim Start und einmal am Tag ab.
- InfoWIN Touch: HeatNexus liest Betriebswerte bei jedem 4., Einstellwerte bei jedem 30. Abruf ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: Viele Abfragen verlängern den Abstand der Abrufe über den eingestellten Wert hinaus ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: HeatNexus übernimmt den Alarmcode aus der Meldungsliste des Bediengeräts ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).

**Automatik**
- Wärmequellen mit Vorrang heißen in der Automatik Fremdwärme ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Die Automatik zeigt einen Heizkreis; mehrere stehen zur Wahl wie die Anlagen.
- „Starts mit Automatik“ zeigt erst einen Wert, sobald die Messung der Wirkung belastbar ist.
- Hausmodell und Diagnose-Export der Automatik rechnen ohne Wind.
- Auskühlzeit und Befund „Wärmespeicher“ bleiben leer, bis das Hausmodell freigegeben ist.

**Auswertung**
- Die Auswertung zeigt jeden Kennwert als Kachel; ein Tipp öffnet die Einzelheiten.
- Pflege und Brennstoff stehen im Reiter Wartung, mit „Lieferung eintragen“ und „Vorrat zählen“.
- Die gemessene Heizgrenze prüft Ein- und Ausschaltpunkt aus Stunden mit und ohne Heizen.
- Die Heizgrenze gilt ab der letzten Änderung von TA Heizbetrieb; Hinweise ab 3 K.
- Tage mit weniger als 21 Stundenwerten zählen in der Auswertung nicht.
- „Vorlauf unter Soll“ zählt die letzten 28 Heiztage.
- „Räume am Ziel“ zählt Abweichungen bis 1 K als am Ziel.
- Die Nachtabsenkung meldet nur Nächte mit Heizen; Kachel und Hinweis gelten ab 1 K.
- Der Vorrat rechnet ohne Angabe der Anlage mit 80 % Wirkungsgrad.
- Versorgt ein Kessel eine zweite Anlage, zählt für die Gradtage das kältere Tagesmittel außen.
- Ein Kennwert ohne Ergebnis nennt den Grund, etwa einen zu warmen Außenfühler.
- Die Auswertung nennt jeden Heizkreis wie in der Geräteliste.
- Die Auswertung zeigt Mengen in einer Farbe; Grün und Gelb stehen für die Bewertung.
- Ein Strich in jeder Spur der Auswertung zeigt den Wert unter Maus oder Finger.
- AeroWIN: Der Gütegrad vergleicht erst ab sieben Tagen je Band.

**Oberfläche**
- Die Übersicht zeigt jeden Wert einmal; am Handy steht das Schaubild oben.
- Zustand, Sonderbetrieb und Verbindung stehen als Plaketten im Systemstatus, auf Wunsch über dem Schaubild.
- Der Schnellzugriff fasst bis zu zwölf Bedienungen; Tasten am Kessel stehen in der Steuerung.
- „Ansicht bearbeiten“ heißt im Werkzeugmenü „Anordnung“ und zeigt jeden Reiter in einem Rahmen.
- Den Reiter „Wartung“ hält man drei Sekunden; ein abgebrochener Druck wechselt ihn nicht.
- Alle Farbsätze zeigen Werte und Hinweise neutral; im Windhager-Stil markiert Rot Auswahl und Tasten.
- Dunkle Farbsätze heben Karten deutlicher ab; der Windhager-Stil nutzt dort ein neutrales Anthrazit.
- „Aktivieren“ und „Übernehmen“ stehen als gefüllte Taste im Akzent des Farbsatzes.
- Im Reiter Zeitprogramme stehen laufende Programme vorn; Kopf und Symbol tragen die Akzentfarbe.
- Raum und Wasser haben in den Zeitprogrammen je eine eigene Farbspanne.
- Eine Zeile im Zeitprogramm teilt sich nach dem Wert vom Vortag und nennt ihn.
- Der Abschnitt Regelung im Systemstatus erscheint auch mit einem oder ohne eigenen Erzeuger.
- Die Wahl für Anlagenteile bei wenig Platz heißt im Fenster „Darstellung“ „Bei wenig Platz“.
- Am Handy zeigt ein Schatten am Rand der Reiterleiste, dass sie rollt.
- Eine geöffnete Meldung zeigt neben „Schließen“ nur eine weitere Taste.
- In Automatik, Auswertung und Zeitprogrammen bleibt °C beim Zeilenumbruch bei der Zahl.
- Bei Heizpause und Nur Warmwasser trägt nur der Punkt die Farbe des Zustands.
- Modus und Stil der Automatik heben die Auswahl wie die Zeitprogramme hervor.
- Die Hilfe fasst gleiche Erklärungen zusammen und beschreibt Tasten, Ansichten und Modi.

**Einrichtung**
- Neue Einträge legen das Panel ab Werk an.
- Die Einrichtung fragt nach dem Passwort des gewählten Zugangs.
- Zur Wahl stehen nur Service- und Werksebene; Info- und Betreiberebene sind immer dabei.
- Die Geräteliste nennt das InfoWIN Touch beim Namen.

**Werte**
- Die MAC-Adresse steht unter Diagnose und ist ab Werk ausgeschaltet.
- Vier Datenpunkte der Werksebene heißen wie in Windhagers Modbus-Anleitung, etwa „Softwareversion dezimal“.
- Am Puffermodul heißt der Aktorentest der Pumpe „Aktorentest Puffertransferpumpe“.
- Netzwerkvariablen vom LON-Bus tragen den Namen des Herstellers; Zustände bleiben ab Werk aus.
- AeroWIN: Wärmemenge Heizen und Energiemenge Kühlen gehen in die Langzeitstatistik ein.
- AeroWIN: Werte von E-Heizung und EVO tragen eigene Namen wie beim Hersteller.
- AeroWIN: Die Einstellungen des Energy Pilot erscheinen nur, wenn er aktiviert ist.
- AeroWIN: „Fernzugriff aktivieren“ lässt sich nur am Bediengerät schalten.
- AeroWIN, BioWIN: Betriebsart, Betriebswahl Grundzustand und SGR-Anforderung heißen wie am Touch.
- BioWIN, FireWIN, VarioWIN, SilvaWIN: Kessel nur mit LON-Bus tragen den Namen der Baureihe.
- BioWIN, PuroWIN, AeroWIN: Weitere Datenpunkte tragen einen Namen statt der Adresse.
- PuroWIN: Das Zuführsystem heißt wie am Touch und nennt Direktschnecke oder Saugzuführung als Text.

### Behoben

**Abruf**
- Messwerte zeigen so viele Nachkommastellen wie die Anlage; Leistungen werden schneller abgefragt ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Datenpunkte, die eine Menüseite beim Einlesen auslässt, werden einzeln nachgelesen.
- Werte bleiben sichtbar, wenn eine Einstellung unlesbar ist oder einen unbekannten Wert meldet.
- Ein unvollständiger Abgleich nach einem Update wird beim nächsten Start wiederholt.
- Ein Sensor ist nicht verfügbar, sobald der Fühler nach dem ersten Wert ausfällt.
- Ein Temperaturfühler, der −51 °C meldet, gilt als defekt und zeigt keinen Wert.
- Zähler wie „Grenztemperatur in Modulation unterschritten“ zeigen Werte über 1 ([#67](https://github.com/xIceTea/HeatNexus/issues/67)).
- Fehlt die Gerätemeldung, zeigen die Meldungssensoren den Stand des Störspeichers.
- Ein Programmfehler beim Abruf steht mit Traceback im Protokoll und meldet keine Störung ([#126](https://github.com/xIceTea/HeatNexus/discussions/126)).

**Einrichtung**
- Unter Home Assistant 2026.12 erscheinen keine Warnungen zu `DeviceInfo` und `UNDEFINED` ([#127](https://github.com/xIceTea/HeatNexus/issues/127)).
- Eine Adresse mit Port im Adressfeld bleibt erreichbar und erscheint nicht als neuer Fund ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Die Einrichtung meldet eine nicht erreichbare Adresse und einen unbekannten Hostnamen eigens ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Die Einrichtung behält nach einem Fehler die Eingaben und nennt Adresse oder Eintrag.
- Dieselbe Steuerung lässt sich nur einmal einrichten, auch über IP und Hostname zugleich.
- Panel und Dashboard bleiben, solange ein Eintrag sie eingeschaltet hat, auch ohne erreichbare Steuerung.
- Panel und Dashboard verschwinden, sobald der letzte Eintrag mit dieser Wahl deaktiviert ist.
- Eco und Comfort lassen sich unter „Allgemein“ einstellen und wirken im Panel ohne Neuladen.
- Der Schritt „Umfang festlegen“ beschriftet und erklärt Kesselart, Kesselwert und Modulpumpe.
- Der Schritt „Umfang festlegen“ kündigt keine Benachrichtigung an, die ab Werk aus ist.
- Das erste Speichern der Optionen nach der Einrichtung lädt den Eintrag nicht neu.
- Neu konfigurieren ohne Änderung meldet „unverändert“ und lädt nicht neu.
- Neu anmelden wählt die Steuerung vor, die die Anmeldung abgewiesen hat.
- Neu konfigurieren und Neu anmelden behalten bei mehreren Steuerungen den Zugang der gewählten.
- Die Rückfrage beim Entfernen einer Steuerung nennt die Rücknahme von Eingriffen nur bei Automatik.
- Aktionen wie „Störung quittieren“ weisen einen unpassenden Sensor mit einer Meldung ab.

**Thermostat**
- Das Einschalten behält eine heizende Betriebswahl und stellt sonst die vorige wieder her.
- Der Heizkreis schaltet nach einer Vorgabe zurück, auch wenn die Betriebswahl kurz fehlt.
- Eine Temperatur aus einer Automation stellt zuerst den mitgegebenen Modus ein.
- Eine neue Betriebswahl am Heizkreis beendet ein anstehendes Ferienprogramm, wie am Touch.
- Ein Name, den die Anlage bestätigt, aber nicht übernimmt, meldet einen Fehler.

**Automatik**
- Die Automatik zeigt „Heizkreis aus“, solange die Steuerung den Heizkreis abgeschaltet hat.
- Die Übersicht zeigt die Automatik nur bei der Anlage, deren Heizkreis sie führt.
- Der Einrichtungsdialog der Automatik zeigt Zustände und Temperaturen in der Sprache der Oberfläche.
- Nach einem Neustart erscheint das Prognose-Tagesmittel der Automatik innerhalb weniger Minuten.
- Beim Entladen beendet Home Assistant jede Arbeit der Automatik im Hintergrund ([#126](https://github.com/xIceTea/HeatNexus/discussions/126)).

**Zeitprogramme**
- „Zeitprogramm setzen“ nimmt höchstens sieben Blöcke an und schreibt nur nach erfolgreichem Lesen.
- „Zeitprogramm setzen“ weist Wochentage ab, die in mehreren Blöcken stehen.
- Der Programmdialog speichert nicht über einen neueren Stand der Anlage.
- An einem Tag ohne Block gilt in Panel und Automatik der Wert davor.
- Sammelzeilen und Zeitfenster der Wärmepumpe zeigen „je nach Vortag“, wenn die Vortage abweichen.
- Ein Wert außerhalb des Bereichs erscheint gerundet, mit Einheit und Dezimalzeichen der Sprache.
- Ein Schaltprogramm zeigt einen unbekannten Wert als „–“.
- Ein Zeitprogramm, das die Anlage bestätigt, aber nicht übernimmt, meldet einen Fehler.
- Die Warnung zur Zirkulation ohne Schaltzeit erscheint nur bei gewählter Zeitsteuerung.
- Unter Warmwasser steht nur das Zirkulationsprogramm, das bei der Steuerungsart der Pumpe gilt.

**Auswertung**
- Die Heizgrenze lässt Tage mit Standby und Tage mit Warmwasser durch die Automatik aus.
- „Außentemperatur über Heizgrenze“ zeigt auch direkt nach einem Neustart einen Zustand.
- Energie je Heizgradtag bleibt positiv und zeigt die Einheit kWh/Kd.
- Energie je Heizgradtag und Brennstoffverbrauch zählen nur Tage, deren Wärme zu den Betriebsstunden passt.
- Der Brennstoffverbrauch verteilt sich über Tage ohne Zählerstand.
- Der Abgaswächter wertet die letzten sieben vollen Tage aus.
- Die Spur am Abgas zeigt den Anstieg gegenüber dem Bezug; Achsen nennen die Einheit.
- Die Auswertung des Vorlaufs zählt Stunden mit abgeschaltetem Heizkreis nicht mit.
- Die Auswertung der Räume sammelt weiter, solange Ist- oder Zielwerte fehlen.
- Eine Quittung am Kessel erscheint gleich unter „Im Blick“ und in der Wartung.
- Ein unlesbares Archiv der Auswertung wird gesichert, bevor es neu entsteht.
- Die Hilfe zu „Laufzeit je Start“ nennt die Minimale Laufzeit der Steuerung.
- Die Hilfe zum Wärmespeicher beschreibt eine gemessene Auskühlzeit.
- AeroWIN: Die Auswertung erkennt Tage mit E-Heizung auch ohne gemeldete Stufe ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- LogWIN, AeroWIN: Die Auswertung erkennt den eigenen Wärmeerzeuger der Anlage.
- LogWIN: Die Hilfe zum Vorrat nennt den Füllraum von Klassik und Premium.

**Oberfläche**
- Warmwasser und Zirkulation heißen in der Übersicht wie im Schaubild, nicht wie das Modul.
- Die Übersicht zeigt die Pumpe am Wärmeerzeuger nicht als Kessel.
- Bei mehreren Heizkreisen startet „Warmwasser laden“ in der Steuerung am Warmwasserkreis.
- Erklärungen stehen nur am passenden Datenpunkt; die Hilfe nennt nur vorhandene Karten.
- Schrift, Zustände und Fragezeichen halten in jedem Farbsatz 4,5:1 Kontrast.
- Fenster lassen am Handy die Statusleiste und den unteren Rand frei.
- Am Handy schneidet eine geöffnete Meldung keine Taste ab.
- Die Werte im Schaubild schrumpfen mit der Zeichnung und überdecken sich am Handy nicht.
- Dauern mit und ohne Nachkommastelle stehen gleich, mit Leerzeichen vor der Einheit.
- Das Datum unter einer Taste nennt immer das Jahr.
- „Alle Reiter zurücksetzen“ behält Farben und Kopfzeile der Darstellung.
- Der Karteneditor zeigt „Anordnung“ nur, wenn Werte gewählt sind.
- AeroWIN: Die Hilfe zum Silentmode nennt nur die Stufen, die die Wärmepumpe anbietet.

**Sprache**
- Panel, Karte und Dashboard schreiben Zahlen, Datum und Zustände in der Sprache von HeatNexus.
- Eigene Entitäten wie Auswertung und Automatik heißen in der Sprache der Anlage.
- Werte ohne eigenen Namen tragen den Bereichsnamen in der Sprache von HeatNexus.
- Gleichnamige Werte tragen den Menünamen statt der Adresse.
- Auf Englisch und Niederländisch heißt die Betriebswahl wie beim Hersteller, ohne angehängte Adresse.
- Niederländische Namen und Zustände erscheinen ohne Tippfehler und englische Reste.
- Englisch und Niederländisch nennen das Feld „Zugang“ in jedem Schritt gleich.
- „Sonne heute“ nennt das Wetter in der Sprache der Oberfläche.
- Einrichtung und Optionen erscheinen in der Sprache des Nutzers, unabhängig von der Anlage.
- Die englische Erklärung zu den Zusatzwerten nennt die Auswahl „Custom“.
- BioWIN: Der Vorratsbehälter heißt auf Niederländisch nach dem Brennstoff.

**Werte**
- An Anlagen mit zwei Kesseln stellt nur das Bediengerät Kombikessel, Uhrzeit und Anlagenkonfiguration ein.
- Preise am Hybridmanager tragen die Währung der Anlage, sonst die aus Home Assistant.
- Störung 333 und Info 604 erscheinen mit Text.
- Ein LON-Wert heißt „Kesselpumpe“ statt „Leistungsvorgabe Kesselkreis“.
- AeroWIN: „Laufzeit E-Heizung“ zählt nur die Zeit, in der sie heizt ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Betriebsstunden Heizen und Kühlen zeigen auch heute und seit Start ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Die Werte „seit Start“ zählen ab dem passenden Startzähler.
- AeroWIN: Die Betriebswahl bietet keinen Aktorentest an, auch am Hybridmanager.
- AeroWIN: Gleichnamige Werte wie Vorlauftemperatur und Wärmemenge tragen eigene Namen.
- AeroWIN: Der Zustand der Bivalenz erscheint als Text.
- BioWIN, LogWIN: Zwei Werte vom LON-Bus tragen den Namen aus der Anlage.
- BioWIN, PuroWIN: Der Betriebszustand zeigt Ausgeschaltet, Abschaltvorgang und die Vorbereitung von Aktorentest und Inbetriebnahme.
- LogWIN: Der Zündmodus „Zünden per App“ erscheint mit Namen und lässt sich abbrechen.
- LogWIN, DuoWIN: Puffertemperaturen und Beladegrad am Kessel bleiben, wenn das Puffermodul sie nicht liefert.
- PuroWIN, BioWIN, LogWIN: Die Betriebswahl des Kessels nennt den Wert 8 „Grundeinstellungen“ wie der Touch.
- PuroWIN: „Kaminkehrer starten“ ist im Festbrennstoff-/Pufferbetrieb gesperrt, wie am Touch.
- PuroWIN: Der Alarmcode erscheint auch an Anlagen, die den bisherigen Wert nicht liefern.
- PuroWIN: Schalter und Betriebswahl des Kessels zeigen eine Bedienung am Gerät schneller.

**Vorlagen**
- „Abwesenheit“ senkt auch in einer anderen Zone ab, bei fehlender Ortung nicht.
- „Vorrat niedrig“ meldet den leeren Behälter in jeder Sprache.
- Unveränderte Automations-Vorlagen werden beim Update erneuert, statt als selbst geändert zu gelten.

**Sonde**
- Die Sonde liest ein InfoWIN Touch schneller und mit allen Einzelwerten ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Die Sonde schwärzt Adressen, DNS-Server, MAC, Seriennummer und Ordnerpfade auch in Protokoll und Dateinamen ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).

## [1.17.0-beta.2] - 2026-12-06

### Highlight: Schonung des InfoWIN Touch, Menüansicht und adaptive Heizkurve

HeatNexus fragt das InfoWIN Touch so sparsam ab, dass sein Zugriffsprotokoll klein bleibt, und warnt, bevor es vollläuft. Am InfoWIN Touch mit Software 2.x lassen sich Funktionen für einen Sparbestand abwählen. Die Menüansicht öffnet alle Bedienebenen eines Geräts wie das Bediengerät. Die Automatik führt den Raumsollwert nach den Thermostaten, und an der AeroWIN liefert HeatNexus dem Energy Pilot Strompreise aus Home Assistant.

### Neu

**Automatik**
- Die Automatik führt mit der adaptiven Heizkurve den Raumsollwert nach den Thermostaten.
- Eine Wärmequelle lässt sich als Ofen anlegen; das Schaubild zeigt ihn ohne Leitung ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Stunden, in denen ein Ofen liefert, zählen nicht zum Lernen des Hausmodells ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Die adaptive Heizkurve senkt nicht wegen eines Raums, den ein Ofen heizt oder nachwärmt ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Auf Wunsch misst die Automatik die eigene Wirkung im Wechsel von Schreib- und Rechenwochen.
- Die Kachel „Wirkung der Automatik“ zählt die Eingriffe je Woche.
- „Starts mit Automatik“ führt die Grenzen der Spanne als Attribute.

**Energy Pilot**
- AeroWIN: HeatNexus liefert dem Energy Pilot Strompreise aus Home Assistant, als Vorschau ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Der Energy Pilot lässt sich samt Betriebswahl ohne Serviceebene schalten.
- AeroWIN: Die Einrichtung fragt, ob der Energy Pilot laufen soll.
- AeroWIN: Marktpreis, Preiskategorie und Tagesminimum des Energy Pilot erscheinen als Sensoren.
- AeroWIN: Die Meldung E384 gilt nicht als Störung, solange HeatNexus Strompreise liefert.
- AeroWIN: HeatNexus stellt die Preiskategorie neutral, sobald Home Assistant stoppt oder neu startet.
- AeroWIN: Vor dem Ausschalten des Energy Pilot stellt HeatNexus die Preiskategorie neutral.
- AeroWIN: HeatNexus wiederholt die Selbstprüfung des Stromtarifs bei vorübergehenden Fehlern, statt sofort zu stoppen.

**Auswertung**
- Oben in der Auswertung stehen die Hinweise; einzelne lassen sich je Nutzer ausblenden.
- Kacheln der Auswertung lassen sich breiter stellen und zeigen dann den Zeitraum.
- Die Auswertung zeigt je Puffer den Abstand zur nächsten Anforderung und den Trend.
- Die Auswertung zeichnet Zustand der Automatik, Brennerläufe und Umstellungen an der Steuerung auf.
- Eine abweichende Heizgrenze nennt, was die Windhager-Anleitung prüfen lässt.

**Kessel**
- PuroWIN, BioWIN, DuoWIN: „Wartungsintervall neu starten“ startet die Laufzeit bis Wartung neu, auch am Hybrid.
- BioWIN, LogWIN: Die Restlaufzeit bis zur Messung im Kaminkehrerbetrieb erscheint.
- LogWIN: „Türen schließen“ meldet wie am Touch eine offene Tür bei heißem Kessel.
- PuroWIN, BioWIN, LogWIN, DuoWIN: Der Betriebszustand nennt die Sonderbetriebsart als Text, etwa Grundeinstellungen.

**Oberfläche**
- Das Fenster „Darstellung“ zeigt jede Wahl sofort in einer Vorschau.
- Unter „Anordnung“ lassen sich Gruppen der Auswertung je Nutzer ausblenden.
- Unter „Anordnung“ öffnet eine leere Kachel in „Im Blick“ die Auswahl.
- Die Hilfe erklärt „Anordnung“ und „Darstellung“.
- Die Menüansicht öffnet alle vier Bedienebenen auf Zeit; Info- und Betreiberebene stehen allen offen.
- Werte der Menüansicht lassen sich in Home Assistant aufnehmen und herausnehmen, samt Abfragen je Durchlauf.
- „Neu lesen“ holt die Werte des gezeigten Menüs sofort von der Anlage.
- Den Reiter „Wartung“ hält man drei Sekunden; ein abgebrochener Druck wechselt ihn nicht.
- Der Karteneditor nennt, was die Karte aus der Darstellung in HeatNexus übernimmt.
- Die Steuerung zeigt je Puffermodul eine Karte mit Betriebswahl und Werten.

**Abruf**
- InfoWIN Touch: Ein Hinweis meldet, bevor das Zugriffsprotokoll vollläuft ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: Ein zweiter, dringender Hinweis folgt, sobald die Anzeige ausfallen kann ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: Die Einrichtung fragt Profil und Laufzeit bis zum Neustart-Hinweis ab ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: Der Sensor „Neustart-Hinweis“ nennt das voraussichtliche Datum des Hinweises ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- Die Optionen der Steuerung zeigen das Profil, am Touch mit Laufzeit und gezählten Abfragen ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- Die Karte „Abruf“ im Reiter „Wartung“ zeigt Profil, Abfrageintervall und Abfragen je Gerät ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: Die Karte „Abruf“ zeigt die gezählten Abfragen und das Datum des Neustart-Hinweises ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: In der Karte „Abruf“ lassen sich Funktionen für einen Sparbestand abwählen ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).

**Diagnose**
- Der Diagnose-Export zählt Antworten wie 502 und 504 je Status.
- Der Diagnose-Export nennt je Anlage das Profil des Abrufs.
- Der Diagnose-Export nennt die Abfragen je Durchlauf, je Gerät und je Klasse.
- InfoWIN Touch: Der Diagnose-Export nennt Abstand und Tage bis zum Hinweis.
- Der Diagnose-Export nennt je Gerät Verbindung und Paketverlust, wenn die Steuerung sie meldet.
- Der Diagnose-Export vergleicht die Uhr jedes Moduls mit Home Assistant.

### Geändert

**Automatik**
- Wärmequellen mit Vorrang heißen in der Automatik Fremdwärme ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Die Automatik zeigt einen Heizkreis; mehrere stehen zur Wahl wie die Anlagen.
- „Starts mit Automatik“ zeigt erst einen Wert, sobald die Messung der Wirkung belastbar ist.
- Hausmodell und Diagnose-Export der Automatik führen keinen Wind mehr.
- Die Hilfe zur Automatik beschreibt den WW-Betrieb nach einem Ausfall von Home Assistant.

**Auswertung**
- Die Auswertung zeigt Mengen in einer Farbe; Grün und Gelb stehen für die Bewertung.
- BioWIN: Ändern oder Löschen einer älteren Lieferung lässt das Warnlevel Lagerraum stehen ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- BioWIN: Der Lieferdialog nennt, dass der Befüllgrad Lagerraum wieder bei 100 % beginnt ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).

**Wärmepumpe**
- AeroWIN: Der Sensor „E-Heizung läuft“ heißt wie beim Hersteller „E-Heizung“.
- AeroWIN: Wärmeleistung, Umwälzpumpe, WW-Normaltemperatur und Comfort Modus der EVO tragen eindeutige Namen.
- AeroWIN, BioWIN: Betriebsart, Betriebswahl Grundzustand und SGR-Anforderung heißen wie am Touch.
- AeroWIN: „Fernzugriff aktivieren“ lässt sich nur am Bediengerät schalten.

**Puffer**
- Am Puffermodul heißt der Aktorentest der Pumpe „Aktorentest Puffertransferpumpe“.

**Oberfläche**
- „Anordnung“ zeigt jeden Reiter in einem Rahmen und „Fertig“ als Haupttaste.
- „Anordnung“ zeigt Kacheln in „Im Blick“ mit Pfeilen und Entfernen in einem Rahmen.
- Die Übersicht zeigt jeden Wert einmal; am Handy steht das Schaubild oben.
- Zustand, Sonderbetrieb und Verbindung stehen als Plaketten im Systemstatus, auf Wunsch über dem Schaubild.
- Der Eintrag zum Umstellen der Karten heißt im Werkzeugmenü „Anordnung“.
- Die Wahl für Anlagenteile bei wenig Platz heißt im Fenster „Darstellung“ „Bei wenig Platz“.
- Der Schnellzugriff zeigt bis zu zwölf Bedienungen; die Tasten am Kessel stehen in der Steuerung.
- Den Schnellzugriff stellt jeder Nutzer je Anlage unter „Anordnung“ selbst zusammen.
- Alle Farbsätze zeigen Werte und Hinweise neutral wie der Windhager-Stil.
- In hellen Farbsätzen bleiben Hinweise und Zustände auch auf grauen Flächen gut lesbar.
- In Automatik, Auswertung, Zeitprogrammen und Messwerten bleibt °C beim Zeilenumbruch bei der Zahl.
- Die Automatik zeigt Messwerte mit schmalem Leerzeichen vor jeder Einheit.
- Bei Heizpause und Nur Warmwasser trägt nur der Punkt die Farbe des Zustands.
- Modus und Stil der Automatik heben die Auswahl wie die Zeitprogramme hervor.
- Die Hilfe fasst gleiche Erklärungen zu einem Eintrag zusammen.
- Die Hilfe zu Meldungen, Zählerständen, Automatik und Darstellung beschreibt Tasten, Ansichten und Modi.

**Abruf**
- InfoWIN Touch: Viele Abfragen verlängern den Abstand der Abrufe über den eingestellten Wert hinaus ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: HeatNexus fragt Einstellwerte seltener ab als Messwerte, höchstens alle 15 Minuten ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- HeatNexus liest Software- und Hardwarestand nur beim Start und einmal am Tag.
- InfoWIN Touch: HeatNexus fragt berechnete Sollwerte und die Nennleistung seltener ab ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: HeatNexus übernimmt den Alarmcode aus der Meldungsliste des Bediengeräts ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: Auch Aufforderungen zur Anmeldung zählen für das Zugriffsprotokoll ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: HeatNexus liest Betriebswerte bei jedem 4., Einstellwerte bei jedem 30. Abruf ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- Das Abfrageintervall beträgt mindestens 60 Sekunden; ein kleinerer Wert steigt beim Laden auf 60.
- Nach einer Änderung aus Home Assistant liest HeatNexus auch die zugehörigen Werte sofort nach.

**Diagnose**
- Die MAC-Adresse steht unter Diagnose und ist ab Werk ausgeschaltet.
- Vier Datenpunkte der Werksebene heißen wie in Windhagers Modbus-Anleitung, etwa „Softwareversion dezimal“.

### Behoben

**Automatik**
- Die Automatik zeigt „Heizkreis aus“, solange die Steuerung den Heizkreis abgeschaltet hat.
- Die Übersicht zeigt die Automatik nur bei der Anlage, deren Heizkreis sie führt.
- Der Einrichtungsdialog der Automatik zeigt Zustände und Temperaturen in der Sprache der Oberfläche.

**Abruf**
- Neue Einrichtungen fragen alle 60 Sekunden ab, abgeschaltete Entitäten gar nicht mehr ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- InfoWIN Touch: HeatNexus fragt so selten, dass das Zugriffsprotokoll klein bleibt ([#70](https://github.com/xIceTea/HeatNexus/issues/70)).
- Messwerte zeigen so viele Nachkommastellen wie die Anlage; Leistungen werden schneller abgefragt ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Datenpunkte, die eine Menüseite beim Einlesen auslässt, werden einzeln nachgelesen.

**Kessel**
- PuroWIN, BioWIN, LogWIN: Die Betriebswahl des Kessels nennt den Wert 8 „Grundeinstellungen“ wie der Touch.
- PuroWIN: „Kaminkehrer starten“ ist im Festbrennstoff-/Pufferbetrieb gesperrt, wie am Touch.
- An Anlagen mit zwei Kesseln stellt nur das Bediengerät Kombikessel, Uhrzeit und Anlagenkonfiguration ein.
- PuroWIN: Der Alarmcode erscheint auch an Anlagen, die den bisherigen Wert nicht liefern.
- PuroWIN: Der bisherige „Alarmcode“ heißt wie am Touch „Anlage Sollwert Warmwasserbetrieb“, „Alarmtext“ entfällt.
- LogWIN: Der Zündmodus „Zünden per App“ erscheint mit Namen und lässt sich abbrechen.
- Eine neue Betriebswahl am Heizkreis beendet ein anstehendes Ferienprogramm, wie am Touch.
- PuroWIN: Schalter und Betriebswahl des Kessels zeigen eine Bedienung am Gerät schneller.

**Auswertung**
- Die Spur am Abgas zeigt den Anstieg gegenüber dem Bezug; Achsen nennen die Einheit.
- Brennstoffzähler stehen in der Wartung einmal; ein Satz erklärt den Befüllgrad Lagerraum.
- LogWIN, AeroWIN: Die Auswertung meldet nicht mehr, die Anlage habe keinen eigenen Wärmeerzeuger.
- Die Heizgrenze lässt Tage aus, an denen die Automatik auf Warmwasser stellt.
- Die Heizgrenze meldet erst ab 3 K Abstand; die Steuerung schaltet ±1 K.
- Die Heizgrenze zählt erst ab der letzten Änderung von TA Heizbetrieb.
- Tage mit weniger als 21 Stundenwerten zählen in der Auswertung nicht.
- „Vorlauf unter Soll“ zählt die letzten 28 Heiztage.
- „Räume am Ziel“ zählt Abweichungen bis 1 K als am Ziel.
- Die Nachtabsenkung meldet nur Nächte mit Heizen; Kachel und Hinweis gelten ab 1 K.
- AeroWIN: Der Gütegrad vergleicht erst ab sieben Tagen je Band.
- Energie je Heizgradtag zeigt die Einheit kWh/Kd.
- Der Vorrat rechnet ohne Angabe der Anlage mit 80 % Wirkungsgrad.
- Die Hilfe zu „Laufzeit je Start“ nennt die Minimale Laufzeit der Steuerung.
- Die Hilfe zum Wärmespeicher beschreibt eine gemessene Auskühlzeit.
- LogWIN: Die Hilfe zum Vorrat nennt den Füllraum von Klassik und Premium.

**Oberfläche**
- Warmwasser und Zirkulation heißen in der Übersicht wie im Schaubild, nicht wie das Modul.
- Am Handy lassen sich Kacheln in „Im Blick“ per Taste verschieben.
- Die Leitwert-Karte zeigt den aktiven Zustand auch auf hellem Grund lesbar.
- Das Fragezeichen der Hilfe bleibt beim Überfahren mit der Maus gut lesbar.
- Die gewählte Stufe in der Automatik ist auch im dunklen Windhager-Stil gut lesbar.
- Fenster lassen am Handy die Statusleiste und den unteren Rand frei.
- Erklärungen zu Betriebswahl, Betriebsphase, Mischer, Einmalladung und Eco/Comfort stehen nur am passenden Datenpunkt.
- Die Erklärung zur Heizkurve steht nur an der gemessenen Außentemperatur.
- „Warmwasser laden“ hat auch am Warmwassermodul eine Erklärung zur Einmalladung.
- Bei mehreren Heizkreisen startet „Warmwasser laden“ in der Steuerung am Warmwasserkreis.
- AeroWIN: Die Hilfe zum Silentmode nennt nur die Stufen, die die Wärmepumpe anbietet.
- Die Hilfe nennt nur Karten, die es an der Anlage gibt.
- Der Karteneditor zeigt „Anordnung“ nur, wenn Werte gewählt sind.

**Sprache**
- Eigene Entitäten wie Auswertung und Automatik heißen in der Sprache der Anlage.
- „Sonne heute“ nennt das Wetter in der Sprache der Oberfläche.
- BioWIN: Der Vorratsbehälter heißt auf Niederländisch nach dem Brennstoff.

## [1.17.0-beta.1] - 2026-12-02

### Neu

- Heizen, Warmwasser und Zirkulation lassen sich im Fenster „Darstellung“ auf eigene Karten trennen.
- Einrichtung und „Neu konfigurieren“ fragen den Port ab, etwa für eine Portweiterleitung ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Das Schaubild zeigt an einer Wärmequelle die gewählten Temperaturen, am Handy die erste vorhandene ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Der Diagnose-Export nennt, welche Werte nach den Einstellungen der Anlage entfallen und warum.
- Eine Lieferung lässt sich in Säcken eintragen; die Liste nennt dann die Anzahl ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- Kennwerte aus Auswertung und Wartung lassen sich in der Übersicht anzeigen.
- Unter „Ansicht bearbeiten“ lassen sich Kennwerte in „Im Blick“ mit „+ Kennwert“ anheften und entfernen.
- Kacheln in „Im Blick“ lassen sich mit den Pfeiltasten verschieben.
- Die Farbskala der Zeitprogramme lässt sich im Fenster „Darstellung“ wählen.
- Die Einzelheiten einer Pflege listen die erledigten Tage, automatisch erkannt oder von Hand eingetragen ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- Ein erledigter Pflegetag lässt sich korrigieren und aus der Liste löschen.
- Die Einzelheiten zum Brennstoff listen Lieferungen mit Preis und die Kosten je Jahr ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- Lieferungen lassen sich mit Liefertag eintragen, nachträglich ändern und löschen ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- Eine Auswahl nennt einen nicht angebotenen Wert der Steuerung im Panel und als Attribut.
- Die Sonde liest eine Anlage auch über Modbus TCP ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Alarmcode, COP aktuell und die Zustände von PV-Eingang und Silentmode erscheinen.
- AeroWIN: Ein Sensor zeigt, ob die E-Heizung läuft.
- AeroWIN: Die Anlagenkonfiguration nennt das Schema der Wärmepumpe als Text.
- BioWIN: Eine Taste quittiert die Befüllung des Tages- oder Wochenbehälters, auch im Reiter Wartung ([#61](https://github.com/xIceTea/HeatNexus/issues/61)).
- BioWIN: Eintragen, Ändern und Löschen einer Lieferung stellen das Warnlevel Lagerraum ein.
- BioWIN: Die Karte Brennstoff zeigt den Befüllgrad Lagerraum.
- BioWIN, PuroWIN: Der Kaminkehrer-Einsatz erscheint im Reiter Wartung.
- PuroWIN: Die Werksebene zeigt die Mindestflammenstabilisierung von Thermocontrol.

### Geändert

- Karten heben sich in den dunklen Farbsätzen deutlicher vom Hintergrund ab.
- Raum und Wasser haben in den Zeitprogrammen je eine eigene Farbspanne.
- Der Abschnitt Regelung im Systemstatus erscheint auch mit einem oder ohne eigenen Erzeuger.
- „Aktivieren“ und „Übernehmen“ stehen als gefüllte Taste im Akzent des Farbsatzes.
- Der Windhager-Stil zeigt Werte und Hinweise neutral; Rot markiert Auswahl, Tasten und Laufendes.
- Der dunkle Windhager-Stil nutzt ein tieferes, neutrales Anthrazit.
- Die Auswertung zeigt jeden Kennwert als Kachel; ein Tipp öffnet die Einzelheiten.
- Ein Strich in jeder Spur der Auswertung zeigt den Wert unter Maus oder Finger.
- Pflege und Brennstoff stehen im Reiter Wartung; die Tasten am Lager sind immer da.
- Die Auswertung nennt jeden Heizkreis wie in der Geräteliste.
- Versorgt ein Kessel eine zweite Anlage, zählt für die Gradtage das kältere Tagesmittel außen.
- Ein Kennwert ohne Ergebnis nennt den Grund, etwa einen zu warmen Außenfühler.
- Am Handy zeigt ein Schatten am Rand der Reiterleiste, dass sie rollt.
- Im Reiter Zeitprogramme stehen laufende Programme vorn; Kopf und Symbol tragen die Akzentfarbe.
- Die Einrichtung fragt nach dem Passwort des gewählten Zugangs.
- Die Tasten im Lager heißen „Lieferung eintragen“ und „Vorrat zählen“.
- Nach einer geänderten Einstellung erscheinen und entfallen passende Werte ohne „Anlage neu erkennen“.
- Auskühlzeit und Befund „Wärmespeicher“ bleiben leer, bis das Hausmodell freigegeben ist.
- Gleichnamige Werte an Umschaltung und Pumpe Wärmeerzeuger tragen eigene Namen statt der Adresse.
- Eine Zeile im Zeitprogramm teilt sich nach dem Wert vom Vortag und nennt ihn.
- Der Sensor „Vorratsbehälter Status“ meldet in jeder Sprache dieselben Zustände.
- Eigene Automationen, die den alten Zustandstext vergleichen, müssen auf die neuen Zustände umgestellt werden.
- Manche niederländischen Auswahlwerte heißen anders; Automationen mit dem alten Text brauchen den neuen.
- Eine geöffnete Meldung zeigt neben „Schließen“ nur noch eine weitere Taste.
- AeroWIN: Der Zusatzwert „Anzahl Starts seit Start“ entfällt und wird beim Update gelöscht.
- AeroWIN: Wärmemenge Heizen und Energiemenge Kühlen gehen in die Langzeitstatistik ein.
- AeroWIN: Die Werte der E-Heizung tragen eigene Namen.
- AeroWIN: Zähler ab dem Heizstart heißen „… seit Heizstart“, die Entitäts-ID zieht mit.
- AeroWIN: Die Einstellungen des Energy Pilot erscheinen nur, wenn er aktiviert ist.
- AeroWIN: Die Laufzeiten aus der Betriebsphase E-Heizung heißen „Laufzeit E-Heizung Zyklus“ und „… heute“.
- BioWIN: Die Taste ersetzt das Eingabefeld „Vorratsbehälter befüllt?“.
- PuroWIN: Das Zuführsystem heißt wie am Touch und nennt Direktschnecke oder Saugzuführung als Text.

### Behoben

- Akzentschrift, Fragezeichen und gewählte Anlage halten in jedem Farbsatz 4,5:1 Kontrast.
- Dauern wie Betriebsstunden stehen mit Leerzeichen vor der Einheit.
- Nach einem Neustart erscheint das Prognose-Tagesmittel der Automatik innerhalb weniger Minuten.
- Auf Englisch und Niederländisch heißt die Betriebswahl wie beim Hersteller, ohne angehängte Adresse.
- Gleichnamige Werte weiterer Funktionen tragen den Menünamen statt der Adresse.
- AeroWIN: Gleichnamige Werte wie Vorlauftemperatur und Wärmemenge tragen eigene Namen statt der Adresse.
- Die Tasten zum Anordnen nennen den Reiter in der Sprache von HeatNexus.
- Panel und Karte nennen Zustände wie „Außer Betrieb“ in der Sprache von HeatNexus.
- Zahlen, Datum und Uhrzeit folgen der Sprache von HeatNexus; ein gewähltes Format geht vor.
- Dashboard-Kacheln schreiben Zahlen sowie Ein und Aus in der Sprache von HeatNexus.
- Die Warnung zur Zirkulation ohne Schaltzeit erscheint nur noch bei gewählter Zeitsteuerung.
- Zähler wie „Grenztemperatur in Modulation unterschritten“ zeigen Werte über 1 ([#67](https://github.com/xIceTea/HeatNexus/issues/67)).
- Eine gespeicherte Adresse mit Port im Adressfeld bleibt erreichbar ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Eine gespeicherte Adresse mit Port im Adressfeld erscheint nicht als neuer Fund.
- AeroWIN: „Laufzeit E-Heizung“ zählt nur die Zeit, in der sie heizt ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Betriebsstunden Heizen und Kühlen zeigen auch heute und seit Start ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Die Auswertung erkennt Tage mit E-Heizung auch ohne gemeldete Stufe ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- AeroWIN: Die Betriebswahl bietet keinen Aktorentest an, auch am Hybridmanager.
- Im hellen Erscheinungsbild hebt sich farbige und kleine Schrift deutlich vom Grund ab.
- Die Werte im Schaubild schrumpfen mit der Zeichnung und überdecken sich am Handy nicht.
- Die Einrichtung meldet eine nicht erreichbare Adresse als fehlgeschlagene Verbindung ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Die Einrichtung behält nach einem Fehler die Eingaben und nennt Adresse oder Eintrag.
- Das Einschalten eines Heizkreises behält eine heizende Betriebswahl.
- Das Einschalten stellt die Betriebswahl wieder her, die vor dem Ausschalten galt.
- Werte bleiben sichtbar, wenn eine Einstellung unlesbar ist oder einen unbekannten Wert meldet.
- Ein unvollständiger Abgleich nach einem Update wird beim nächsten Start wiederholt.
- Dieselbe Steuerung lässt sich nur einmal einrichten, auch über IP und Hostname zugleich.
- Aktionen wie „Störung quittieren“ weisen einen unpassenden Sensor mit einer Meldung ab.
- Die Sonde schwärzt im Protokoll auch die Adresse einer gescheiterten Anlage.
- Die Sonde schwärzt auch mehrere DNS-Server der Anlage.
- Nachträglich geschwärzte Abzüge nennen Adresse und Seriennummer nicht im Dateinamen.
- Ein leerer Vorrat im Lager zeigt den Hinweis „Lager leer?“.
- Die Sonde liest ein InfoWIN Touch schneller und mit allen Einzelwerten ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Die Sonde schwärzt MAC, Seriennummer und Ordnerpfad auch in Objektabfrage und Protokoll ([#60](https://github.com/xIceTea/HeatNexus/discussions/60)).
- Niederländische Namen und Zustände erscheinen ohne Tippfehler und englische Reste.
- Hinweise und Beschriftungen im Panel erscheinen in der Sprache von HeatNexus.
- Die Auswertung des Vorlaufs zählt Stunden mit abgeschaltetem Heizkreis nicht mit.
- Die Karte Energie je Heizgradtag zeigt keinen negativen Wert mehr.
- Energie je Heizgradtag und Brennstoffverbrauch zählen nur Tage, deren Wärme zu den Betriebsstunden passt.
- Das Datum unter einer Taste nennt immer das Jahr.
- „Außentemperatur über Heizgrenze“ zeigt auch direkt nach einem Neustart einen Zustand.
- Fehlt die Gerätemeldung, zeigen die Meldungssensoren den Stand des Störspeichers.
- Werte ohne eigenen Namen tragen den Bereichsnamen in der Sprache von HeatNexus.
- Die Übersicht zeigt die Pumpe am Wärmeerzeuger nicht als Kessel.
- Am Handy schneidet eine geöffnete Meldung keine Taste mehr ab.
- AeroWIN: Die Werte „seit Start“ zählen ab dem passenden Startzähler.
- LogWIN, DuoWIN: Puffertemperaturen und Beladegrad am Kessel bleiben, wenn das Puffermodul sie nicht liefert.

**Zeitprogramme**
- „Zeitprogramm setzen“ nimmt höchstens sieben Blöcke an und schreibt nur nach erfolgreichem Lesen.
- „Zeitprogramm setzen“ weist Wochentage ab, die in mehreren Blöcken stehen.
- Ein Wert außerhalb des Bereichs erscheint gerundet, mit Einheit und Dezimalzeichen der Sprache.
- Der Programmdialog speichert nicht über einen neueren Stand der Anlage.
- An einem Tag ohne Block gilt in Panel und Automatik der Wert davor.
- Sammelzeilen und Zeitfenster der Wärmepumpe zeigen „je nach Vortag“, wenn die Vortage abweichen.
- Mit mehreren Programmen steht „Aktivieren“ direkt unter den Reitern.
- Der Rand zeigt das gewählte Programm; das laufende trägt Tönung und Punkt.
- Bei laufendem Programm ist nur der Kopf der Karte getönt und durch eine Linie abgetrennt.
- „Ansicht bearbeiten“ zeigt die Zeitprogramme in derselben Folge wie die Ansicht.
- Nach einem Wechsel des Reiters zeigen die Zeitprogramme wieder das laufende Programm.

**Auswertung**
- Der Abgaswächter wertet die letzten sieben vollen Tage aus.
- Der Brennstoffverbrauch verteilt sich über Tage ohne Zählerstand.
- Ein unlesbares Archiv der Auswertung wird gesichert, bevor es neu entsteht.

**Vorlagen**
- „Abwesenheit“ senkt auch in einer anderen Zone ab, bei fehlender Ortung nicht.
- „Vorrat niedrig“ meldet den leeren Behälter in jeder Sprache.
- Unveränderte Automations-Vorlagen werden beim Update erneuert, statt als selbst geändert zu gelten.

## [1.16.0] - 2026-11-21

### Highlight: Pflege, Abgas und Brennstoff im Blick

Die Auswertung zeigt fällige Pflege, wärmeres Abgas seit der Reinigung und wie lange der Brennstoff reicht. An der AeroWIN vergleicht sie den Gütegrad mit dem Stand nach der Verdampferreinigung.

### Neu

- Sensoren und eine Plakette zeigen Verbindung und Antwortzeit jeder Steuerung.
- Ein Reparatureintrag meldet eine überlastete oder gestörte Steuerung.
- Farbsatz und Helligkeit sind getrennt wählbar.
- Der Farbsatz „Windhager-Stil“ kommt hinzu.
- Erledigte Meldungen lassen sich gesammelt löschen.
- Der Diagnose-Export enthält den Verlauf der letzten 24 Stunden.
- Für die Sonde genügen Adresse und Passwort.
- Kennungen und Netzangaben im Sondenabzug sind geschwärzt.

**Auswertung**
- Die Auswertung zeigt, wann Reinigung, Hauptreinigung und Wartung fällig sind.
- Ein Abgaswächter meldet steigende Abgastemperatur, mit O2-Signal auch den Mehrverlust.
- Ein Brennstoffvorrat je Kessel zeigt die Reichweite.
- Die Aktion „Brennstoff nachgefüllt“ trägt Lieferungen ein.
- AeroWIN, LogWIN: Tasten tragen Verdampferreinigung, Ascheentleerung und Jahresreinigung ein.

**Anlagenteile**
- Am Puffer erscheinen mittlere Temperatur und Beladegrad ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Kaskade, Umschaltung und Solar zeigen Pumpen, Ventile und Zusatzkessel einzeln.
- Betriebszustand, PV-Überschuss, Energy Pilot und Saugzugdrehzahl erscheinen als Werte.
- LogWIN: Mit elektrischer Zündung lässt sich der Zündzeitpunkt wählen.

### Geändert

- Der Reiter „Zeitprogramme“ ist neu gestaltet; Schaltzeiten stehen als Tabelle oder im Balken.
- Die Aktion „Zeitprogramm setzen“ rundet Zeiten auf 15 Minuten und Werte auf 0,5.
- Die Aktion lehnt doppelte Schaltzeiten und Werte außerhalb der Grenzen ab.
- Kühlprogramme erscheinen nur, wenn die Kühlung eingestellt ist.
- Der Zustand eines Zeitprogramms fasst Tage zusammen und nennt Temperaturen mit Einheit.
- Gleich benannte Geräte tragen in Zeitprogrammen das Modell im Titel.
- Der Kopf des Panels ist am Handy eine Zeile kürzer.
- Jedes Feld der Einrichtung und der Optionen trägt eine Erklärung.
- Die Kaskade erscheint nicht mehr als eigener Kasten im Schaubild.
- Pufferwerte erscheinen nur am Puffermodul, mit den Namen des Herstellers ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Umschaltventile erscheinen am Puffermodul nur noch mit Automatikkessel.
- Der LON-Wert „Pufferladung“ heißt „Beladegrad (Bus)“.
- Zirkulation und Infinity-Heizkreis zeigen nur Werte, die zur Betriebsart passen.
- Mischermotor und Mischerlaufzeit am Infinity-Heizkreis lassen sich nur noch ablesen.
- Ein Reparatureintrag nennt Entitäten, die nach dem Update keinen Datenpunkt mehr haben.
- Die Thermostat-Attribute zur Vorgabe bleiben leer, solange die Steuerung keine Restzeit meldet.
- AeroWIN, BioWIN, LogWIN: Die Geräteseite nennt das Modell, auch für Infinity PLUS.

### Behoben

- Im Panel bleiben beim Zurückgehen Reiter und Anlage erhalten.
- Nach einem Update zeigen Dashboard-Karten die neue Fassung ohne Neuladen der Seite ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Am Puffermodul mit Kesselumschaltung zeigen Schaubild und Kachel Ladung und Ladepumpe ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Nach einem Update bleiben Entitäten aktiv, auch wenn ein Abruf beim Einlesen scheitert.
- Deaktivierte Einträge der Integration erscheinen nicht mehr als neu entdeckt.
- Beim Neuladen oder Entladen der Integration erscheinen keine falschen Warnungen mehr.
- Mit mehreren Anlagen erneuert ein Update die Automations-Vorlagen vollständig.
- An Pufferspeicher und Kaskade lässt sich das Pufferprogramm über die Betriebswahl aktivieren.
- Schaltprogramme nehmen über die Aktion nur 0 und 1 an.
- Der aktuelle Wert vor der ersten Schaltzeit eines Tages folgt dem Vortag.
- Nach dem Einlesen erscheint die Meldung „HeatNexus ist bereit“ ohne Fehler im Protokoll.
- Fehler- und Warntexte sind auf hellem Grund lesbar.
- Die Automatik lässt eine befristete Vorgabe aus App oder Bediengerät unverändert.
- „Nur Warmwasser“ endet nach Neustart, Ausschalten, Deaktivieren und Entfernen des Eintrags.
- Der Reiter Automatik zeigt Texte und Zahlen in der Sprache der Anlage.
- Temperaturen in Übersicht und Steuerung stehen mit dem Dezimalzeichen der Sprache.
- Am Handy rollt die Hilfe unter „Alle“ nicht mehr waagerecht.
- Störung 107 erscheint im Klartext.
- AeroWIN: Zeitprogramme mit Zeitfenstern zeigen die Fenster und sind nur lesbar.
- AeroWIN: Der Silentmode-Dialog bietet nur Ein und Aus an.
- BioWIN: Die Stromtarife am Hybridmanager zeigen Tarif 1 bis 5 und sind nur lesbar.

## [1.16.0-beta.3] - 2026-11-15

### Neu

**Puffer**
- Der Systemstatus zeigt den Beladegrad des Puffers, wo die Anlage ihn meldet ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Die Puffer-Kachel im Dashboard zeigt den Beladegrad ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Die Entität „Pufferladung“ zeigt am Puffermodul mit Kesselumschaltung, ob der Puffer lädt.

**Meldungen**
- Eine Taste in der Karte „Meldungen“ löscht alle erledigten Einträge auf einmal.

**Diagnose**
- Der Diagnose-Export enthält den Verlauf der letzten 24 Stunden.

### Geändert

- Umschaltventile erscheinen am Puffermodul nur noch mit Automatikkessel.

### Behoben

- Das Schaubild zeigt am Puffermodul mit Kesselumschaltung Ladung und laufende Ladepumpe ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Die Schaubild-Karte im Dashboard folgt der Einstellung unter „Darstellung“ ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Am Puffer erscheint der Tooltip wieder, und ein Klick öffnet die Details ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).

## [1.16.0-beta.2] - 2026-11-13

### Highlight: Verbindung zur Steuerung im Blick

Zwei Sensoren und eine Plakette im Panel zeigen, wie schnell jede Steuerung antwortet. Ein Reparatureintrag meldet eine überlastete oder gestörte Steuerung. Die Sonde fragt nur noch Adresse und Passwort und schwärzt den Abzug selbst.

### Neu

**Verbindung**
- Die Sensoren Verbindung und Antwortzeit zeigen, wie gut jede Steuerung antwortet.
- Die Antwortzeit erscheint als Mittel über 15 Minuten und für den letzten Abruf.
- Ein Reparatureintrag meldet eine überlastete oder gestörte Steuerung.
- Eine Plakette im Panel zeigt den Zustand der Verbindung und die Antwortzeit.
- Unter „Darstellung“ lässt sich die Plakette auf Probleme beschränken.
- Die Antwortzeit auf der Plakette lässt sich abschalten.

**Puffer**
- Unter „Darstellung“ lässt sich am Puffer auch die mittlere Temperatur einblenden ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Die Farbe des Puffers folgt auch dem mittleren Fühler.
- Der Tooltip am Puffer nennt die mittlere Temperatur und den Beladegrad.
- Das Puffermodul zeigt Betriebsart, Kesselsoll und Drehzahl der Pufferladepumpe.

**Kessel**
- Automatik- und Zusatzkessel zeigen die Istdrehzahl des Saugzuggebläses.

**Sonde**
- Die Sonde fragt nur IP-Adresse und Passwort und liest dann alles aus.
- Die Sonde schwärzt Kennungen im Abzug und legt ein fertiges ZIP an.
- Ein vorhandener Abzug lässt sich nachträglich schwärzen.
- Die Sonde folgt der Sprache des Systems, Deutsch oder Englisch.
- Eine Statuszeile zeigt während des Laufs den Fortschritt.
- Fehlt Python, bietet die Sonde die Installation über winget an.
- Die Sonde liest auch Adressen außerhalb der Menüs.
- Der Sondenbericht nennt abgebrochene Schritte.

### Geändert

- Das Fenster „Darstellung“ ordnet die Einstellungen in drei Gruppen.
- Die Kaskade erscheint nicht mehr als eigener Kasten im Schaubild.

### Behoben

- Die Kopfleiste des Panels erscheint nach der Rückkehr in die App sofort.
- Das Puffermodul im Kesselregler erscheint im Schaubild als Puffer mit Ladepumpe ([#58](https://github.com/xIceTea/HeatNexus/issues/58)).
- Die Diagramme im Verlauf erscheinen auch beim ersten Öffnen des Panels.
- Beim Neuladen der Integration erscheint keine Warnung über nicht lesbare Werte.
- Das Entladen der Integration meldet keinen Ausfall der Anlage.
- Die Sonde bricht bei einer unvollständigen Antwort der Steuerung nicht mehr ab.
- Die Sonde wiederholt nur vorübergehende Fehler.

## [1.16.0-beta.1] - 2026-11-08

### Highlight: Pflege, Abgas und Brennstoff im Blick

Die Auswertung zeigt, wann Reinigung, Hauptreinigung und Wartung fällig sind. Sie meldet wärmeres Abgas seit der letzten Reinigung und sagt, bis wann der Brennstoff im Lager reicht. An der AeroWIN vergleicht sie den Gütegrad mit dem Stand nach der Verdampferreinigung.

### Neu

**Pflege**
- Die Auswertung zeigt, wann Reinigung, Hauptreinigung und Wartung fällig sind.
- Ein Datum je Pflege hält fest, wann sie zuletzt erledigt wurde.
- AeroWIN: Die Auswertung meldet, wenn der Gütegrad seit der Verdampferreinigung sinkt.
- AeroWIN: Datum und Taste halten die Reinigung des Verdampfers fest.
- LogWIN: Tasten tragen das Entleeren der Asche und die Jahresreinigung ein.

**Abgas**
- Die Auswertung meldet, wenn das Abgas seit der letzten Reinigung wärmer wird.
- Mit O2-Signal zeigt sie den Mehrverlust durch den Kamin.
- In den Optionen lässt sich ein Fühler im Heizraum für den Abgasverlust wählen.
- Mit aktivierter Entität „O2 Signal“ entsteht der Bezug des Abgaswächters auch aus der Langzeitstatistik.

**Brennstoff**
- Ein Brennstoffvorrat je Kessel zeigt, bis wann der Brennstoff im Lager reicht.
- Der Dienst „Brennstoff nachgefüllt“ trägt Lieferungen ein und lernt den tatsächlichen Verbrauch.
- In der Auswertung lassen sich Befüllung, Bestand und die letzte Pflege eintragen.

**Anlagenteile**
- An Kaskade und Umschaltung erscheinen Pumpen, Ventile und Zusatzkessel einzeln.
- Solar zeigt, ob und wohin die Anlage gerade lädt.
- Neue Werte erscheinen: Betriebszustand, PV-Überschuss, Einfluss des Energy Pilot und Aktorentest-Freigabe.
- LogWIN: Mit elektrischer Zündung lässt sich der Kessel sofort, automatisch oder zeitgesperrt zünden.

### Geändert

- Die Geräteseite nennt das Modell auch für BioWIN 2, AeroWIN, LogWIN und Infinity PLUS.
- Zirkulationswerte erscheinen nur, wenn die Betriebsart der Zirkulationspumpe sie nutzt.
- Am Infinity-Heizkreis erscheinen Heiz- oder Vorlaufprogramme passend zur Regelart.
- Mischermotor und Mischerlaufzeit am Infinity-Heizkreis lassen sich nur noch ablesen.

### Behoben

- Mit mehreren Anlagen werden die Automations-Vorlagen beim Update vollständig erneuert.

## [1.15.1] - 2026-11-08

### Neu

- AeroWIN: Silentmode, Faktor und Zeitfenster lassen sich in der Steuerung einstellen ([#53](https://github.com/xIceTea/HeatNexus/issues/53)).

### Geändert

- Die Reparaturen nennen Anlagenteile, die keine Werte liefern.
- Panel und Home Assistant zeigen das neue HeatNexus-Zeichen.

### Behoben

- Auf Mobilgeräten bleibt das Panel nach einem geschlossenen Dialog nicht teilweise schwarz.
- Das Schaubild zeigt keinen Automatik-Hinweis, solange der Heizkreis nach Programm läuft.
- Bei der Farbwahl im Fenster „Darstellung“ verrutscht der Hintergrund nicht.
- BioWIN: Der Schnellzugriff einer Hybridanlage zeigt nur die Betriebswahl des Hybridmanagers ([#54](https://github.com/xIceTea/HeatNexus/issues/54)).

## [1.15.0] - 2026-11-05

### Highlight: Wärmepumpen, Hybridsysteme und ein neues Schaubild

HeatNexus liest Wärmepumpen und den Hybridmanager des BioWIN Hybrid ein und zeigt sie im Systemstatus und im Schaubild. Das Schaubild bricht bei wenig Platz in Reihen um. Panel und Dashboard melden Sonderzustände des Kessels und eine nicht erreichbare Steuerung.

### Neu

**Schaubild**
- Bei wenig Platz bricht das Schaubild in Reihen um, die Werte stehen in Kästen darunter.
- Das Fenster „Darstellung“ stellt Größe der Anlagenteile sowie Lage und Farben der Beschriftung ein.
- Das Schaubild zeigt Zustand und Begründung der Automatik, mit Tasten für Empfehlungen.
- Wärmepumpen erscheinen wie die AeroWIN, bei mehreren Erzeugern mit den Werten jedes Geräts.
- Der Vorratsbehälter zeigt den Brennstoff in Holzfarbe und den Füllstand des Lagerraums.
- BioWIN: Der Hybridmanager erscheint als Ventilgruppe und zeigt den Erzeuger, der gerade heizt.

**Panel**
- Panel und Dashboard zeigen Sonderzustände des Kessels und eine nicht erreichbare Steuerung.
- Der Systemstatus zeigt je Wärmeerzeuger eine Kopfzeile und den SG-Ready-Zustand ([#34](https://github.com/xIceTea/HeatNexus/issues/34)).
- BioWIN: Eine Karte „Hybridmanager“ zeigt Kosten und Tarife, der Verlauf das Hybridsystem ([#25](https://github.com/xIceTea/HeatNexus/issues/25)).

**Home Assistant**
- Ein Sensor „Anlagenzustand“ meldet je Steuerung Störung, Sonderbetrieb und Ausfall.
- Home Assistant findet die Steuerung im Netz und folgt nach Rückfrage einem Adresswechsel.
- HeatNexus übernimmt neue und entfernte Anlagenteile ohne Neustart.
- Alte Geräte lassen sich löschen, Entitäten ohne Datenpunkt auch behalten.
- Reparaturen und Zeitprogramme warnen, wenn alle Schaltzeiten der Zirkulation auf Aus stehen.
- Wärmepumpen, Infinity PLUS und AeroWIN zeigen Leistung, Temperaturen, Wärmemengen, Starts und COP.
- Ein Dienst benennt Heizkreise um, ein Diagnose-Sensor zeigt die Uhrabweichung der Steuerung.

### Geändert

- Sensoren von Schaltprogrammen zeigen Ein und Aus statt Grad.
- Wärmepumpen stehen im Schaubild hinter den Kesseln.
- Ein Wechsel von Profil, Ausrichtung oder Heizflächen behält eigene Werte der Automatik.
- Das Zeichen in der Kopfzeile entspricht dem Logo.

### Behoben

**Anzeige**
- Die Heizungsübersicht zeigt das Abzeichen der Automatik am Heizkreis.
- Das Schaubild bricht lange Namen um und zeigt in Firefox keine Bruchstücke.
- Der Reiter Zeitprogramme erkennt die Zirkulation auch bei Impulssteuerung als aktiv.
- Werte in L/h, g und ms zeigen die Einheit und erscheinen in der Langzeitstatistik.
- Fehler und Alarm mit gleicher Nummer erscheinen beide, die Meldungsliste behält höchstens 50.
- Alle Datenpunktnamen erscheinen auf Englisch und Niederländisch übersetzt.
- BioWIN: Der Hybridmanager heißt richtig und erscheint nicht mehr als dritter Wärmeerzeuger.
- BioWIN: Heizwert der Pellets und Tageswerte der AeroWIN erscheinen ohne falsche Zähler.

**Automatik**
- Abgelehnte Eingriffe, abgebrochene Lernläufe und gescheiterte Neustarts halten die Automatik nicht mehr an.
- Ein gescheiterter Start erscheint als Reparaturmeldung und hinterlässt keine Reste.
- Zwei Änderungen der Einstellungen zugleich gehen beide ein.
- Mehr als 20 eigene Werte der Automatik lassen sich speichern.
- An den Tagen der Zeitumstellung stimmen die Minuten je Modus.
- Nach einem Neustart gilt die letzte Wettervorhersage bis zu sechs Stunden weiter.
- Fehlt die Wettervorhersage, fragt die Automatik alle zwei Minuten neu nach.
- Auch ohne Wettervorhersage endet ein Eingriff, sobald die Messwerte es verlangen.

**Home Assistant**
- Ab Home Assistant 2026.11 meldet das Protokoll keine Abkündigung der Thermostate mehr.
- Viele Zeitprogramme und vereinzelt abgewiesene Abfragen lassen den Abruf nicht mehr scheitern.
- Scheitert das Zurückschalten nach einer befristeten Vorgabe, folgt ein neuer Versuch.
- Schaubild und Wartungsdienste beachten die Rechte des Benutzers ([#33](https://github.com/xIceTea/HeatNexus/issues/33)).
- Der Diagnose-Export schwärzt MAC-Adresse und Seriennummer der Steuerung ([#33](https://github.com/xIceTea/HeatNexus/issues/33)).
- Werte gehen auf die Schrittweite gerundet an die Steuerung, Schreibfehler erscheinen übersetzt.
- Die Einrichtung nennt ein abgewiesenes Passwort und verträgt jeden Zeichensatz der `automations.yaml`.

## [1.15.0-beta.2] - 2026-11-02

### Highlight: Mehrere Wärmeerzeuger und ein neues Schaubild

Bei mehreren Wärmeerzeugern zeigt der Systemstatus je Gerät eine aufklappbare Kopfzeile und unten die Regelung. Das Schaubild bricht bei wenig Platz um. Größe und Lage der Werte lassen sich einstellen.

### Neu

**Systemstatus**
- Bei mehreren Wärmeerzeugern zeigt der Systemstatus je Gerät eine aufklappbare Kopfzeile.
- Bei mehreren Wärmeerzeugern zeigt der Systemstatus unten einen Abschnitt „Regelung“.
- An der Wärmepumpe zeigt der Systemstatus COP, Vorlauf, Starts und Zähler für das Heizen.
- Der Systemstatus zeigt den SG-Ready-Zustand, wo die Anlage ihn meldet.

**Schaubild**
- Bei wenig Platz bricht das Schaubild in die nächste Reihe um.
- Die Darstellung legt die Größe der Anlagenteile im Schaubild fest.
- Die Darstellung legt Größe und Lage der Werte im Schaubild fest.
- Bei schmalen Anlagenteilen stehen die Werte mit Namen unter dem Bild.
- Das Fenster „Darstellung“ zeigt jede Wahl sofort als Vorschau.
- Pellets und Hackgut liegen in Holzfarbe im Vorratsbehälter.
- Am Heizkreis stehen „Vorlauf“ und „Raum“ vor den Temperaturen.
- Vor der Leistungszahl der Wärmepumpe steht „COP“.
- Der Lüfter der Wärmepumpe leuchtet und dreht, solange sie läuft.
- BioWIN: Am Hybridmanager leuchtet der Erzeuger, der gerade heizt.
- BioWIN: Die Lampe des liefernden Erzeugers am Hybridmanager pulsiert grün.
- BioWIN: Die Pumpe des Hybridmanagers dreht im Rücklauf.
- BioWIN: Ein Klick auf das Ventil zeigt die Betriebsart des Hybridmanagers.
- BioWIN: BioWIN und AeroWIN strömen nur, solange sie heizen.
- BioWIN: Die Werte der AeroWIN stehen über dem Lüfter und im Anzeigefeld.
- BioWIN: Über dem Vorratsbehälter steht der Befüllgrad des Lagerraums.
- PuroWIN: Der Vorratsbehälter füllt sich in drei Stufen.

**Panel**
- BioWIN: Die Steuerung zeigt eine Karte „Hybridmanager“ mit Pelletpreis, Stromtarifen, SG Ready und Kostenvergleich.
- BioWIN: Der Verlauf zeigt Temperaturen, Leistung, COP und Wärmemenge je Tag des Hybridsystems.
- Die Wartung trennt die Werte nach Anlagenteil, sobald eine Karte mehrere mischt.

**Dashboard**
- Bei mehreren Wärmeerzeugern zeigt die Schaubild-Karte die Werte jedes Geräts.
- BioWIN: Das Schaubild zeichnet die AeroWIN mit Vorlauf und Leistungszahl.

**Home Assistant**
- Der COP gilt als Messwert und erscheint im Verlauf als Kurve.
- BioWIN: Der Hybridmanager zeigt Wärmepreis der Pellets und Grenz-COP.
- BioWIN: Der SG-Ready-Zustand des Hybridmanagers heißt etwa „Normalbetrieb“ statt „Zustand 2“.

### Geändert

**Schaubild**
- BioWIN: Der Hybridmanager erscheint als Ventilgruppe statt als Umschaltung.

### Behoben

**Automatik**
- Nach vielen abgelehnten Eingriffen in Folge scheitert nicht mehr jeder Lauf.
- Ein abgebrochener Lernlauf hält das Hausmodell nicht mehr bis zum Neuladen an.
- Zwei Änderungen der Einstellungen zugleich gehen beide ein.
- Eine entfernte Automatik hinterlässt keine Reparaturmeldungen mehr.
- Eine gescheiterte Einrichtung hinterlässt weder System-Gerät noch Untereintrag.
- Ein früh gescheiterter Start erscheint im Log und als Reparaturmeldung.
- An den Tagen der Zeitumstellung stimmen die Minuten je Modus.

**Home Assistant**
- Viele Zeitprogramme lassen den Abruf nicht mehr nach einer Viertelstunde dauerhaft scheitern.
- Scheitert das Zurückschalten nach einer befristeten Vorgabe, folgt beim nächsten Abruf ein neuer Versuch.
- Die eigene Meldungsliste behält höchstens 50 Einträge, die erledigten ältesten fallen weg.
- Zahlenwerte gehen auf die Schrittweite der Anlage gerundet an die Steuerung.
- Fehlt beim Schreiben die Verbindung, erscheint eine übersetzte Meldung.
- Ein Fehlertext der Steuerung mit Umlauten verdeckt den Schreibfehler nicht mehr.
- Ein abgewiesenes Passwort geht bei mehreren Steuerungen nicht mehr hinter anderen Fehlern unter.
- Eine `automations.yaml` mit fremdem Zeichensatz lässt die Einrichtung nicht mehr scheitern.
- Alle Datenpunktnamen erscheinen auf Englisch und Niederländisch übersetzt.
- BioWIN: Der Heizwert der Pellets am Hybridmanager gilt nicht mehr als Zählerstand.

## [1.15.0-beta.1] - 2026-11-01

### Highlight: Zustand von Kessel und Anlage

Panel und Dashboard zeigen Sonderzustände des Kessels wie Serviceausbrand oder Kaminkehrer. Ein Sensor „Anlagenzustand“ meldet je Steuerung Störung, Sonderbetrieb und Ausfall. Home Assistant findet die Steuerung im Netz, und nach einem Adresswechsel stellt HeatNexus selbst um.

### Neu

**Panel**
- Die Übersicht zeigt Serviceausbrand, Kaminkehrer und andere Sonderzustände des Kessels.
- Die Übersicht meldet, wenn die Steuerung nicht erreichbar ist.
- Ein Klick auf den Zustand der Übersicht öffnet den Anlagenzustand mit Verlauf.

**Dashboard**
- Die Kopfzeile zeigt Sonderzustände des Kessels und eine nicht erreichbare Steuerung.
- Auch Anlagen ohne Kessel melden in der Kopfzeile eine nicht erreichbare Steuerung.
- Das Schaubild wählt die Kesselart nach der Geräteklasse, wenn kein Brennstoff gemeldet wird.

**Home Assistant**
- Ein Sensor „Anlagenzustand“ meldet je Steuerung Störung, Sonderbetrieb und Ausfall.
- Home Assistant findet die Steuerung im Netz und bietet sie zur Einrichtung an.
- Nach einem Adresswechsel stellt HeatNexus die Anlage selbst auf die neue Adresse um.
- HeatNexus übernimmt neu angeschlossene und entfernte Anlagenteile ohne Neustart.
- Ein Gerät, das die Anlage nicht mehr meldet, lässt sich löschen.
- Wärmepumpen zeigen Leistung, Betriebsphase, Wärmemengen, Betriebsstunden, Starts und COP.
- Infinity PLUS und AeroWIN zeigen Temperaturen, Betriebsart und Zähler auch ohne Menüeintrag.
- Ein Dienst benennt einen Heizkreis in der Steuerung um.
- Ein Diagnose-Sensor zeigt, wie weit die Uhr der Steuerung von Home Assistant abweicht.
- Die Geräteseite der Steuerung nennt auch die Fassung von Stack und LON-Anwendung.

### Behoben

**Dashboard**
- BioWIN: Das Schaubild zeigt den Hybridmanager als Umschaltung statt als dritten Wärmeerzeuger.

**Home Assistant**
- Eine vereinzelt abgewiesene Abfrage wird wiederholt und erzeugt keine Warnung mehr.
- Werte in L/h, g und ms zeigen die Einheit und erscheinen in der Langzeitstatistik.
- Fehler und Alarm mit gleicher Nummer erscheinen beide in den Meldungen.
- Neben den Tageswerten der AeroWIN entsteht kein zweites „heute“ mehr.
- BioWIN: Der Hybridmanager heißt nicht mehr „Wärmepumpe (Energiemanagement)“.

## [1.14.2] - 2026-11-02

### Behoben

**Home Assistant**
- Selbst geänderte Blueprints bleiben bei einem Update erhalten.

## [1.14.1] - 2026-10-25

### Behoben

**Panel**
- Während einer Warmwasserladung nach Programm lässt sich eine Einmalladung starten.
- Tasten nennen beim letzten Auslösen das Datum, nicht nur die Uhrzeit.

**Home Assistant**
- Die Auslieferung der Kartendateien blockiert Home Assistant nicht mehr.
- Entitäts-IDs werden nach dem Start ohne Fehlermeldung an das Namensschema angeglichen.

## [1.14.0] - 2026-10-19

### Highlight: Automatik mit Hausmodell

Die Automatik lernt, wie schnell das Haus auskühlt und wie die Sonne es wärmt. Damit sagt sie den Raumverlauf des Tages voraus und legt an milden Tagen eine Heizpause ein. Im Modus „Manuell mit Empfehlung“ schlägt sie Eingriffe nur vor.

### Beim Aktualisieren

- Kaminkehrer und Lagerraumbefüllung haben Tasten statt Schalter; Automationen müssen angepasst werden.
- Der Schalter „Automatik“ entfällt; der Automatik-Modus enthält dafür „Aus“.
- Service- und Werksparameter der festen Tabellen sind ohne Freigabe nur Anzeige; die Eingabefelder entfallen.
- Die Meldungsliste führt keine Einheit mehr; Home Assistant fragt einmal nach der Statistik.

### Neu

**Automatik**
- Eine Heizpause hält den Heizkreis an milden Tagen aus; bei Kälte heizt die Steuerung.
- „Manuell mit Empfehlung“ schlägt Eingriffe vor, auch in der Seitenleiste und per Blueprint.
- Das Hausmodell sagt den Raumverlauf voraus und entscheidet mit, sobald es besser trifft.
- Beim ersten Lernen rechnet die Automatik die vergangenen zwei Wochen nach.
- Die Automatik prüft alle fünf Minuten; ein Wechsel braucht mehrere gleiche Prüfungen.
- Begründung und Protokoll nennen die entscheidenden Bedingungen in Worten.
- Die Ausrichtung legt fest, wie weit die Räume unter das Ziel sinken dürfen.
- Der Einrichtungsdialog empfiehlt Räume; fehlende Werte und Vorhersagen werden gemeldet.

**Auswertung**
- Der Reiter Auswertung zeigt Kennwerte von Haus, Heizkreis und Kessel, auch als Sensoren.
- Hinweise der Auswertung, etwa zu warme Räume, lassen sich in der Seitenleiste melden.

**Meldungen**
- Die Meldungsliste des Bediengeräts steht im Panel, mit Abhilfe aus den Anleitungen.
- Einträge lassen sich zurücksetzen und löschen, Störungen am Kessel auf Wunsch auch.

**Panel**
- Das Fenster „Darstellung“ stellt Farbsatz, Kopfzeile und Seitenleiste ein.
- Die Übersicht zeigt eigene Karten für Kessel, Puffer, Heizkreis und Warmwasser.
- „Alle“ fasst auf Wunsch gleiche Karten aller Anlagen zusammen.
- Linien im Verlauf lassen sich suchen und bleiben gespeichert ([#16](https://github.com/xIceTea/HeatNexus/issues/16)).
- Das Panel lässt sich vollständig mit der Tastatur bedienen.

**Sprache**
- Die Sprache lässt sich gemeinsam oder für jede Anlage einzeln wählen.

**Kessel**
- BioWIN: Zwei Tasten quittieren Reinigung und Wartung.

### Geändert

- „Frühester Beginn“ ersetzt die Entscheidungszeit des Sonnentags.
- Der Sonnentag senkt bei Kälte weniger ab, ohne Hausmodell unter einer Grenze gar nicht.
- Zeitprogramme haben je Anlagenteil eine Karte mit Wochenraster und Streifen „Heute“.
- „Warmwasser laden“ fragt vor dem Start nach und zeigt die Ladetemperatur.
- Das Panel lädt schneller und folgt dem hellen und dunklen Theme.
- Die Dashboard-Ansicht Auswertung heißt jetzt Statistik.

### Behoben

**Verbindung**
- Abfragen und Schreibvorgänge werden nach einem Gateway-Fehler wiederholt ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Bei Fehlerantworten bleiben die letzten Werte sichtbar; ein Ausfall erscheint als Störung.
- Ein Anlagenteil ohne Antwort beim Einlesen gilt nicht mehr als entfernt.

**Einrichtung**
- Neu konfigurieren lehnt fremde Steuerungen ab und behält die Wärmequellen.
- Ein falsches Passwort beim Start öffnet die Passwortabfrage.

**Bedienung und Thermostat**
- Nach einem Eingriff erscheinen die neuen Werte sofort.
- Das Thermostat zeigt während einer Vorgabe die gewählte Betriebsart statt „Handbetrieb“.
- Eine Vorgabe mit Dauer 0 oder ein Schreibfehler ändert die Betriebsart nicht mehr.

**Automatik**
- Die Automatik meldet keinen Handeingriff ohne Grund ([#22](https://github.com/xIceTea/HeatNexus/issues/22)).
- Die Sonnenquote zählt nur die restlichen Stunden und endet nicht ohne Solarwärme.
- Ein Moduswechsel in der Nacht schreibt keine Vorgabe über den Komfortbeginn hinaus.

**Anzeige und Sprache**
- Das Schaubild im Dashboard erscheint zuverlässig ([#21](https://github.com/xIceTea/HeatNexus/discussions/21)).
- Kopfleiste, Fenster und Reiter bleiben am Telefon beim Blättern sichtbar.
- Hilfetexte und Meldungen erscheinen auf Englisch und Niederländisch ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Beide Zirkulationsprogramme bleiben sichtbar und lassen sich aktivieren.
- Die Dienstbeschreibung der Behaglichkeitskorrektur nennt die Wirkung auf Raumsollwert und Heizkurve.

**Kessel**
- DuoWIN: Die Werte des LogWIN der ersten Generation am InfoWIN Plus erscheinen ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- PuroWIN: Schalter „Kessel“ und Panel zeigen Kaminkehrer und Lagerraumbefüllung an.

## [1.14.0-beta.4]

### Neu

**Panel**
- Das Werkzeugmenü öffnet das Fenster „Darstellung“ mit Farbsatz, Kopfzeile und Seitenleiste.
- Die Kopfzeile zeigt das HeatNexus-Zeichen in vier Stilen, wahlweise ohne Hersteller.
- Ein Klick auf das Zeichen öffnet die Seitenleiste; eine eigene Menütaste ist wählbar.
- „Alle“ fasst auf Wunsch gleiche Karten aller Anlagen in einem Rahmen zusammen.
- Die Übersicht zeigt am Heizkreis Sonnentag, Heizpause und andere Eingriffe der Automatik.

**Zeitprogramme**
- Der Streifen „Heute“ zeigt je Anlagenteil den geltenden Wert und den nächsten Wechsel.

**Automatik**
- Die Automatik prüft alle fünf Minuten statt einmal am Morgen.
- Ein Wechsel beginnt erst nach mehreren gleichen Prüfungen und hält danach eine Weile.
- „Frühester Beginn“ legt fest, ab wann die Sonne einen Eingriff auslöst.
- Eine Heizpause beginnt auch, wenn die Steuerung laut Prognose bald selbst abschaltet.
- Unter der Begründung stehen die Bedingungen, die gerade entscheiden.
- Das Protokoll zeigt die Läufe der Regel aufklappbar zwischen den Einträgen.
- Die Bedingungen erscheinen in Worten, etwa „Sonnenfenster bis 16:16“.
- Die Kachel „Sonne heute“ zeigt das aktuelle Wetter, nachts „Nacht“.
- Das Protokoll zeigt, wenn ein Sonnentag oder eine Heizpause an der Steuerung endet.

**Reparaturen**
- „Entitäten ohne Datenpunkt“ listet die betroffenen Entitäten aufklappbar.

### Geändert

**Panel**
- „Warmwasser laden“ fragt vor dem Start nach und zeigt die Ladetemperatur.
- Die Hilfe unter „Alle“ nennt jede Erklärung nur einmal.

**Zeitprogramme**
- Jeder Anlagenteil hat eine Karte; das geltende Programm erscheint als Wochenraster.
- Gleiche Temperaturen tragen in allen Programmen dieselbe Farbe.

**Automatik**
- Die Automatik legt die Lernstunden des Hausmodells selbst ab und behält zwei Wochen.
- Eine neue Auskühlzeit gilt erst, wenn die bisherige deutlich schlechter passt.
- Das Hausmodell lernt die Auskühlzeit schon ab zwölf Stunden ohne Heizen.
- Die Bedingungen nennen den Betrieb des Heizkreises, etwa „Heizkreis im Normalbetrieb“.
- Die Einstellungen fassen beide Benachrichtigungen in einer Gruppe zusammen.
- Die feste Uhrzeit ist nur bedienbar, wenn sie als frühester Beginn gewählt ist.
- Die Karte der Automatik ist ab Werk drei Spalten breit.
- Ein gespeichertes Hausmodell wird einmal neu gelernt.

**Einstellungen**
- Service- und Werksparameter der festen Tabellen sind nur mit Freigabe einstellbar.

### Behoben

**Panel**
- Die Menütaste steht wieder in jeder Ansicht und öffnet die Seitenleiste.
- Die Kopfleiste bleibt am iPhone beim Blättern unter der Statusleiste sichtbar.
- Die Linienwahl im Verlauf zeigt alle verfügbaren Linien auch ohne Suchbegriff.
- Fenster öffnen oben im Bild; die Fußleiste bleibt beim Blättern sichtbar.
- Der gewählte Reiter bleibt am Telefon in der Reiterleiste sichtbar.

**Zeitprogramme**
- Beide Zirkulationsprogramme bleiben sichtbar und lassen sich aktivieren.
- Vorlaufprogramme ohne Optionstexte zeigen richtig an, wann sie gelten.

**Automatik**
- Ein Neustart von Home Assistant ändert die gelernte Auskühlzeit nicht mehr.
- Die Auskühlzeit springt nicht mehr auf über 100 Stunden, wenn fast durchgehend geheizt wird.
- Ein Moduswechsel in der Nacht schreibt keine Vorgabe über den Komfortbeginn hinaus.
- Die Sonnenquote löst vor Sonnenaufgang keine Heizpause mehr aus.
- „Räume zum Ziel“ misst ohne Programm nicht mehr gegen den Frostschutz-Sollwert.
- Skalenbeschriftungen bleiben in schmalen Kacheln innerhalb des Rahmens.
- Nach einem eigenen Eingriff oder Neustart meldet die Automatik keinen Handeingriff ohne Grund ([#22](https://github.com/xIceTea/HeatNexus/issues/22)).
- Das Hausmodell behält im Winter seinen gelernten Sonnenwert.
- Antwortet die Steuerung nicht, schreibt die Automatik nach fünf Minuten erneut.

**Thermostat**
- Während einer Vorgabe zeigt das Thermostat die gewählte Betriebsart statt „Handbetrieb“.
- Die Abwesenheitsvorlage stellt nach einer Vorgabe die Betriebsart von davor wieder ein.
- Eine Vorgabe mit Dauer 0 schaltet einen ausgeschalteten Heizkreis nicht mehr ein.
- Scheitert eine Vorgabe, kehrt der Heizkreis in die Betriebsart davor zurück.

**Verbindung**
- Die letzten Werte bleiben sichtbar, wenn die Anlage eine Abfrage mit einem Fehler beantwortet.
- Ein Schreibvorgang wird nach einem Gateway-Fehler wiederholt.
- Ein Anlagenteil ohne Antwort beim Einlesen gilt nicht mehr als entfernt.
- Nach einer neuen Adresse bleiben Wärmequellen und Auswertung erhalten.

**Reparaturen**
- Ein überholter Hinweis „Entitäten ohne Datenpunkt“ verschwindet beim Öffnen.

**Kessel**
- PuroWIN: Schalter „Kessel“ und Panel zeigen an, ob Kessel, Kaminkehrer oder Lagerraumbefüllung laufen.

## [1.14.0-beta.3]

### Highlight: Meldungsliste des Bediengeräts

HeatNexus zeigt die Meldungsliste des InfoWIN Touch im Panel wie am Display. Wortlaut und Farben folgen Windhager, zu jeder Meldung steht die Abhilfe aus den Anleitungen. Einträge lassen sich zurücksetzen und löschen.

### Neu

**Meldungen**
- Die Meldungsliste des Bediengeräts steht im Panel; Einträge lassen sich zurücksetzen und löschen.
- Das Detail einer Meldung zeigt die Abhilfe aus den Bedienungsanleitungen.
- Die Karte „Meldungen“ zeigt Info, Fehler und Alarm in Wortlaut und Farben von Windhager.
- Eine Option erlaubt, Störungen am Kessel zurückzusetzen; ab Werk ist sie aus.

**Auswertung**
- Die Auswertung vergleicht Kesselstarts je Gradtag mit und ohne Eingriff der Automatik.
- Die Auswertung meldet Räume, die meist über dem Ziel liegen, samt Abhilfe.

**Diagnose**
- Die Diagnose nennt, was die Steuerung anbietet.

### Geändert

**Meldungen**
- Die Meldungsliste eines Geräts zeigt die Einträge des Bediengeräts, sofern es eine führt.
- „Meldungsliste leeren“ löscht erledigte Einträge auch am Bediengerät.

**Automatik**
- Die Automatik pausiert an milden trüben Tagen, wenn die Räume deutlich zu warm sind.

### Behoben

**Meldungen**
- Störungsmeldungen eines Geräts fehlen nicht mehr, wenn die Steuerung sie beim Einlesen auslässt.

**Bedienung**
- Nach einer Quittung oder einem Eingriff am Kessel erscheinen die neuen Werte sofort.
- Behaglichkeitskorrektur und Zeitprogramme warten nach dem Schreiben nicht mehr auf einen vollen Abruf.
- Die Warmwasser-Taste rechnet mit der eingestellten Einschalthysterese statt mit 5 K.

**Automatik**
- Die Sonnenquote zählt nur die restlichen Stunden und rechnet die Jahreszeit heraus.
- Die Automatik meldet bei langem Abfrageintervall keinen Handeingriff mehr ohne Grund ([#22](https://github.com/xIceTea/HeatNexus/issues/22)).

**Sprache**
- Hilfetexte, Rückfragen und Prüfmeldungen erscheinen auf Englisch und Niederländisch ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).

## [1.14.0-beta.2]

### Neu

- Der Reiter Auswertung zeigt Kennwerte von Haus, Heizkreis und Kessel, auch als Sensoren.
- Hinweise der Auswertung lassen sich in der Seitenleiste melden.
- Linien im Verlauf lassen sich suchen und entfernen und bleiben gespeichert ([#16](https://github.com/xIceTea/HeatNexus/issues/16)).
- Das Panel lässt sich vollständig mit der Tastatur bedienen.

### Geändert

- Kaminkehrer und Lagerraumbefüllung haben Tasten statt Schalter; Automationen müssen angepasst werden.
- Der Automatik-Modus enthält „Aus“; der Schalter „Automatik“ entfällt.
- Die Automatik zeigt die Auswertung statt der Optimierungshinweise.
- Der Sonnentag senkt bei kalter Außentemperatur weniger ab.
- Die Dashboard-Ansicht Auswertung heißt jetzt Statistik.
- Automatik-Geräte und -Werte tragen sprechende Namen.
- Das Panel lädt schneller und folgt dem hellen und dunklen Theme.
- Die Meldungsliste führt keine Einheit mehr; Home Assistant fragt einmal nach der Statistik.

### Behoben

- Abgebrochene Abfragen werden wiederholt; ein großer Abruf verliert keine Werte ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).
- Eine nicht erreichbare Anlage erscheint als Störung statt mit eingefrorenen Werten.
- Neu konfigurieren lehnt fremde Steuerungen ab; eine Abwahl löscht nur den abgewählten Umfang.
- Ein falsches Passwort beim Start öffnet die Passwortabfrage.
- Zeitprogramme bleiben nach einem Verbindungsfehler erhalten und nehmen Wochentage jeder Sprache an.
- Das Schaubild im Dashboard erscheint, sobald die HeatNexus-Oberfläche geöffnet wurde ([#21](https://github.com/xIceTea/HeatNexus/discussions/21)).
- Die Abwesenheitsvorlage behält Handänderungen; die Legionellenvorlage findet den WW-Betrieb in jeder Sprache.
- Die Automatik übersteht Zeitumstellung, Speicherfehler und den Ausfall einzelner Heizkreise.
- DuoWIN: Die Werte des LogWIN der ersten Generation am InfoWIN Plus erscheinen ([#4](https://github.com/xIceTea/HeatNexus/discussions/4)).

## [1.14.0-beta.1] - 2026-10-12

### Neu

#### Automatik: Heizpause und Empfehlung

- Eine Heizpause hält den Heizkreis an milden Tagen aus; bei Kälte heizt die Steuerung.
- Der Modus „Manuell mit Empfehlung“ schlägt Eingriffe vor, die weniger heizen.
- Eine offene Empfehlung erscheint in der Seitenleiste und als Punkt am Reiter „Automatik“.
- Eine verworfene Empfehlung kommt am selben Tag nicht wieder.
- Ein Blueprint meldet Empfehlungen der Automatik mit den Aktionen „Übernehmen“ und „Verwerfen“.
- Der Wechsel weg von „Automatisch“ beendet laufende Eingriffe und rechnet sofort neu.
- Die Ausrichtung legt fest, wie weit die Räume unter das Ziel sinken dürfen.
- Ja/Nein-Einstellungen der Automatik sind jetzt Schalter.

#### Automatik: Hausmodell und Vorhersage

- Die Automatik lernt das Haus und sagt den Raumverlauf des Tages voraus.
- Beim ersten Lernen rechnet die Automatik die vergangenen zwei Wochen nach.
- Heizt der Heizkreis durchgehend, lernt das Hausmodell aus den Heizstunden.
- Trifft die Vorhersage über Wochen besser als ohne Modell, entscheidet sie mit.
- Mit Hausmodell senkt die Automatik bei Sonne früh ab oder legt eine Heizpause ein.
- Ohne Hausmodell senkt der Sonnentag unter einer einstellbaren Außentemperatur nicht ab.
- Der Reiter Automatik zeigt die gelernten Hauswerte und den vorhergesagten Raumverlauf.
- Die Kachel „Haus“ ordnet die Auskühlzeit als schnell, mittel oder träge ein.
- Die Auskühlzeit des Hauses steht als eigener Sensor bereit.
- Außentemperatur und Auskühlzeit im Reiter Automatik öffnen per Klick den Verlauf.
- „Hausmodell neu lernen“ steht in den Einstellungen der Automatik.

#### Automatik: Räume und Wetter

- Der Einrichtungsdialog empfiehlt Räume, die das Haus typisch abbilden.
- Die Automatik nennt, ob Raumtemperatur, Außentemperatur oder Wettervorhersage fehlen.
- Fehlt die Wettervorhersage länger, erscheint eine Reparaturmeldung.
- Die Wetterauswahl zeigt nur Entitäten mit Vorhersage.
- Die Automatik nutzt auch Vorhersagen, die nur zweimal täglich kommen.

#### Optimierung

- Auf Wunsch zeigt die Automatik Hinweise zu Heizkurve, Raumsollwert und Vorhaltezeit.
- Die Optimierung lässt sich im Einrichtungsdialog und in der Kachel „Optimierung“ einschalten.
- Beim Einschalten rechnet die Optimierung die vergangenen zwei Wochen aus der Historie nach.
- Beim Einschalten werden die Parameter der Heizkurve aktiviert.
- Ein Rahmen zeigt je Auswertung den Fortschritt und das Ergebnis.
- Ab vier Tagen erscheint eine vorläufige Tendenz, ab sieben eine Empfehlung.
- Die Ergebnisse nennen den aktuellen Wert der Heizkurve.
- Ergebnisse der Optimierung lassen sich täglich in der Seitenleiste melden.
- Die Optimierung berät nach den Einstellungen, die die Steuerung tatsächlich anbietet.
- Die Optimierung berücksichtigt Fußbodenheizung und Heizkreise ohne Heizkurve.
- Die Optimierung bewertet Räume gegen den Sollwert ohne Behaglichkeit.
- Tage, an denen der Vorlauf den Sollwert nicht erreicht, zählen nicht.
- Den Morgen misst die Optimierung ab dem Anstieg des Raumziels.
- Bei Thermostaten rät die Optimierung, die Temperatur früher zu erhöhen.

#### Sprache und Übersicht

- Die Sprache lässt sich gemeinsam oder für jede Anlage einzeln wählen.
- Panel, Dashboard und Schaubild erscheinen in der Sprache der jeweiligen Anlage.
- Die Übersicht zeigt eigene Karten für Kessel, Puffer, Heizkreis und Warmwasser.
- Die Übersicht erscheint auch bei einer einzelnen Anlage.

#### Kessel

- BioWIN: Zwei Tasten quittieren Reinigung und Wartung.

### Behoben

#### Automatik

- Liefert weniger als die Hälfte der Räume Werte, endet eine Absenkung nach einstellbarer Wartezeit.
- „Absenkbetrieb bis“ steht nach einem Neustart sofort im Reiter Automatik.
- Die Automatik zeigt, wenn der Heizkreis an der Steuerung aus ist.
- Ein Sonnentag aus der Sonnenquote endet nicht mehr ohne Wärme der Solaranlage.
- Nach einer Heizpause beginnt bei Sonne direkt ein Sonnentag.
- Bei Kälte endet nur Warmwasser früher.

#### Sprache und Anzeige

- Meldungssensoren erscheinen in der Sprache der Anlage.
- Das Schaubild erkennt die Kesselart auch auf Englisch und Niederländisch.
- Die Zustände einer Wärmequelle erscheinen übersetzt.
- Zustandslisten zeigen keinen Platzhalter für Werte ohne Text.
- Die Anlagenseite zeigt das Schaubild bei einer einzelnen Anlage nur einmal.

#### Einrichtung

- Entitäts-IDs mit einer Ziffer am Namensende erhalten den richtigen Namen.
- Ein neuer Untereintrag lädt die Integration auch bei gleichen Optionen neu.

#### Kessel

- BioWIN: Der Befüllgrad des Lagerraums ist nur noch eine Anzeige.

## [1.13.1] - 2026-10-10

### Behoben

- Die Automatik zeigt Heizkreise mit Umlaut unter dem Namen aus der Geräteliste.
- Am Handy bleiben die Werte im Tagesverlauf nach einem Tipp sichtbar.
- Langes Drücken im Tagesverlauf markiert am Handy keinen Text.
- Umbenannte Entitäts-IDs gelten auch in Automatik, Wärmequellen und Außentemperatur.
- Eine nur teilweise angenommene Umschaltung der Automatik gilt nicht als Handeingriff.
- Ein Tipp auf die Vorrangquelle im Reiter Automatik öffnet den Verlauf der Quelle.
- Hinweise im Reiter Automatik stehen am Handy hinter einem Fragezeichen.
- Ein Tipp auf den Sollwert im Reiter Steuerung öffnet den Heizkreis.
- „Warmwasser laden“ erkennt eine laufende Einmalladung auch während Eco / Comfort.
- „Warmwasser laden“ liest Betriebsart und Ladepumpe nur aus dem Heizkreis der Ladung.
- An der DuoWIN erscheint die Taste „Warmwasser laden“.
- Quittungstasten erscheinen nur für Arbeiten, die die Steuerung anbietet.
- Die Funktionsliste der BioWIN erzeugt keinen Fehler im Protokoll mehr.
- Die Restzeit einer Vorgabe am Heizkreis erscheint in der eingestellten Sprache.
- Der Verlauf zeigt auch die mittlere Puffertemperatur.
- Die Betriebsart des Heizkreises zeigt an der Heizgrenze „Standby Heizgrenze“.
- Die Betriebswahl von BioWIN und LogWIN steht nur noch auf der Werksebene ([#19](https://github.com/xIceTea/HeatNexus/issues/19)).

## [1.13.0] - 2026-10-03

Eine Automatik je Heizkreis nutzt Sonne und Wetterprognose: Sie senkt an
sonnigen Tagen ab und schaltet in der Übergangszeit auf nur Warmwasser. Die
Oberfläche gibt es auf Englisch und Niederländisch.

Darunter führen die Vorabversionen jede Änderung einzeln auf; dieser Abschnitt
nennt die Neuerungen gegenüber 1.12.0.

### Neu

- Eine Automatik je Heizkreis senkt an sonnigen Tagen den Sollwert ab.
- In der Übergangszeit schaltet die Automatik auf nur Warmwasser, sofern die Nacht mild bleibt.
- Die Automatik beginnt im Beobachtungsmodus und schreibt erst nach Freigabe an die Steuerung.
- Liefert eine Wärmequelle mit Vorrang, senkt die Automatik den Heizkreis ab.
- Der Reiter „Automatik“ zeigt Zustand, Begründung, Tagesverlauf, Protokoll und Einstellungen.
- Das Gerät „HeatNexus Automatik“ bündelt Sensoren zu Modus, Laufzeiten und Prognose.
- Die Heizgrenzen der Steuerung lassen sich im Reiter „Automatik“ einstellen.
- Oberfläche, Dashboard, Einrichtung und Störungstexte gibt es auf Englisch und Niederländisch ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Das mitgelieferte Dashboard zeigt Reiter mit Namen, eine Seite je Anlage und das Schaubild.
- Die Kopfzeile des Dashboards zeigt Kennwerte, fällige Wartung und laufende Eingriffe der Automatik.
- Dashboard und Panel zeigen zu jeder Störung die Handlungsempfehlung von Windhager.
- Steuerungen lassen sich in den Optionen hinzufügen, entfernen und umbenennen.
- Beim Umbenennen einer Steuerung lassen sich die Entitäts-IDs mit anpassen.
- Zeitprogramme lassen sich aktivieren und benennen; das gültige ist hervorgehoben.
- Für Heizkreise Infinity PLUS entsteht ein Thermostat.
- Werte der Übersicht im Windhager-Portal erscheinen auch ohne freigeschaltete Serviceebene.
- Für den Brennstoffzähler seit Befüllung gibt es eine Taste zum Zurücksetzen.
- Einstellungen, die einen Neustart der Steuerung auslösen, tragen das Attribut `neustart_erforderlich`.
- Die Reiter des Panels lassen sich je Benutzer verschieben und ausblenden.

### Geändert

- Französisch und Italienisch entfallen als Sprache; eine solche Wahl erscheint englisch.
- Die Vorlaufprogramme am Infinity-Heizkreis tragen eigene Namen und neue Entitäts-IDs.
- Der LogWIN erscheint als „LogWIN Holzvergaserkessel“ statt als Automatikkessel.
- Der Alarmcode des BioWIN steht unter Diagnose statt in der Übersicht.
- Gleichnamige Einträge im Schnellzugriff nennen zusätzlich den Anlagenteil.
- Nach einer Bedienung gehen weniger Anfragen an die Anlage.

### Behoben

- BioWIN 2 mit InfoWIN Touch zeigt auch Werte außerhalb der Menü-Ebenen ([#17](https://github.com/xIceTea/HeatNexus/issues/17)).
- Werte einer beim Einlesen ausgefallenen Menü-Ebene fehlen nicht mehr ([#17](https://github.com/xIceTea/HeatNexus/issues/17)).
- Heiz- und Warmwasserprogramme am BioWIN 2 werden erkannt ([#13](https://github.com/xIceTea/HeatNexus/issues/13)).
- Die Betriebsart Zuführung am BioWIN erscheint als Text und lässt sich einstellen ([#11](https://github.com/xIceTea/HeatNexus/issues/11)).
- Dashboard, Panel und Schaubild-Karte laden auch bei ungewöhnlichen Gerätekennungen anderer Integrationen ([#11](https://github.com/xIceTea/HeatNexus/issues/11)).
- Zeitprogramme mit leerem Wertfeld erscheinen als Programm, nicht als Text ([#9](https://github.com/xIceTea/HeatNexus/issues/9)).
- Automatikkessel, LogWIN und mehrere Kessel einer Anlage erscheinen im Schaubild ([#8](https://github.com/xIceTea/HeatNexus/issues/8)).
- Kesselpumpe und Kesselmischer erscheinen im Schaubild ([#14](https://github.com/xIceTea/HeatNexus/issues/14)).
- Gas- und Ölkessel erscheinen im Schaubild mit eigener Zeichnung.
- Der Warmwasserspeicher erscheint in der Heizungsübersicht nur einmal ([#15](https://github.com/xIceTea/HeatNexus/issues/15)).
- Home Assistant 2026.9 meldet keine Warnung zur Gerätezuordnung mehr ([#12](https://github.com/xIceTea/HeatNexus/issues/12)).
- Ganzzahlige Werte wie Alarmcode und Brennerstarts erscheinen ohne „.0“.
- Meldungen bleiben stehen, wenn eine Abfrage der Anlage scheitert.
- Der Diagnose-Export schwärzt auch die Seriennummer des Bediengeräts.
- Die Pumpenräder im Schaubild drehen sich in Safari und auf dem iPhone gleichmäßig.
- Die Schaubild-Karte lädt auch auf einer Seite, die während des Starts geöffnet wurde.
- Eco und Comfort erscheinen wieder im Reiter Steuerung.
- Eine gescheiterte Einrichtung lässt keine offene Verbindung zurück.

## [1.13.0-beta.5] - 2026-09-30

### Neu

- Die Oberfläche gibt es auf Niederländisch, samt Datenpunkten und Störungstexten.
- Das mitgelieferte Dashboard zeigt Reiter mit Namen, eine Seite je Anlage und Details je Anlagenteil.
- Die Kopfzeile des Dashboards zeigt beschriftete Kennwerte, fällige Wartung und laufende Eingriffe der Automatik.
- Bei nur einer Anlage steht eine anliegende Störung oben auf der Anlagenseite.
- Der Dialog zur Dashboard-Vorlage erklärt, wohin die Links der Kopie führen.
- Steuerungen lassen sich in den Optionen hinzufügen und entfernen.
- Die Anlagenbezeichnung lässt sich in den Optionen ändern.

### Geändert

- Der Automatik-Status „Bereit“ heißt jetzt „Aktiv“.
- Die Felder einer Steuerung heißen in Einrichtung und Optionen gleich.

### Behoben

- Dashboard, Einrichtung, Dienste und Fehlermeldungen erscheinen auf Englisch ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Englische Namen tragen nur dort einen Adressanhang, wo auch die deutschen gleich heißen ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Die Überschriften der Schaubild-Karte erscheinen übersetzt.
- Englische Sätze der Automatik schreiben Zahlen mit Dezimalpunkt.
- Das Protokoll nennt bei laufender Absenkung das geschriebene Ziel.
- Die Automatik nutzt nach dem Start gleich die zuletzt bekannte Heizgrenze.
- Die Summen der Automatik erscheinen gleich nach dem Start.
- Ein gelöschter Automatik-Untereintrag entfernt auch die Automatiken.
- Der Optionsdialog liest die Vorlagenliste, ohne Home Assistant zu blockieren.
- Dienstbeschreibungen zeigen keine geschweiften Klammern mehr.

## [1.13.0-beta.4] - 2026-09-29

### Neu

- Datenpunkte tragen englische Namen, auch wenn die Steuerung keine Textdateien liefert.
- Störungstexte und Handlungsempfehlungen erscheinen auf Englisch.
- Eine Automatik je Heizkreis senkt an sonnigen Tagen den Sollwert ab.
- In der Übergangszeit schaltet die Automatik den Heizkreis auf nur Warmwasser.
- Die Automatik beginnt im Beobachtungsmodus und schreibt erst nach Freigabe an die Steuerung.
- Der Reiter „Automatik“ zeigt Zustand, Begründung, Tagesverlauf, Protokoll und Einstellungen.
- Die Automatik gleicht die Wetterprognose an den Standort an und zeigt die Abweichung.
- Liefert eine Wärmequelle mit Vorrang, senkt die Automatik den Heizkreis ab.
- Das Gerät „HeatNexus Automatik“ bündelt Sensoren zu Modus, Laufzeiten und Prognose.
- Die Heizgrenzen der Steuerung lassen sich im Reiter „Automatik“ einstellen.
- Die Reiter lassen sich je Benutzer verschieben und ausblenden.

### Geändert

- Gleichnamige Einträge im Schnellzugriff nennen zusätzlich den Anlagenteil.
- Auf Englisch zeigt der Klartext-Sensor „No fault“ statt „Keine Störung“.

### Behoben

- Kesselpumpe und Kesselmischer erscheinen im Schaubild ([#14](https://github.com/xIceTea/HeatNexus/issues/14)).
- Der Warmwasserspeicher erscheint in der Heizungsübersicht nur einmal ([#15](https://github.com/xIceTea/HeatNexus/issues/15)).
- Die englische Oberfläche zeigt keine deutschen Texte mehr, auch nicht in Schaltprogrammen ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Bei englischen Namen bleiben Schaubild, Übersicht und Symbole vollständig ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Bei englischen Namen stimmen Abfragetakt und Langzeitstatistik der Datenpunkte.
- „Warmwasser laden“ schaltet auch mit englischer Betriebswahl aus Standby um.
- Wochentage der Zeitprogramme und die Art einer Störung erscheinen auf Englisch ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Gleichnamige Datenpunkte tragen auf Englisch eigene Namen statt einer Adresse ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Abgeleitete Werte, Tasten und unbekannte Auswahlwerte erscheinen auf Englisch ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Die Tooltips im Schaubild erscheinen auf Englisch ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Die Leiste „Ansicht bearbeiten“ bleibt beim Blättern oben stehen.
- Auf Französisch und Italienisch tragen abgeleitete Werte Zusätze in der eigenen Sprache.

## [1.13.0-beta.3] - 2026-09-26

### Neu

- Ein Zeitprogramm lässt sich in der Oberfläche aktivieren.
- Für Zeitprogramme lässt sich eine eigene Bezeichnung vergeben, etwa „Übergangszeit“.
- Die Leseansicht eines Zeitprogramms hebt den gerade gültigen Abschnitt hervor.
- Für Heizkreise Infinity PLUS entsteht ein Thermostat.

### Geändert

- Die Vorlaufprogramme am Infinity-Heizkreis tragen eigene Namen und neue Entitäts-IDs.
- Der LogWIN erscheint als „LogWIN Holzvergaserkessel“ statt als Automatikkessel.
- Die Sonde nennt den Grund, wenn sie die Anlage nicht lesen kann.

### Behoben

- Mehrere Kessel einer Anlage erscheinen im Schaubild mit eigener Zeichnung ([#8](https://github.com/xIceTea/HeatNexus/issues/8)).
- Gas- und Ölkessel erscheinen im Schaubild mit eigener Zeichnung.
- Die Sonde umgeht einen in Windows eingestellten Proxy.
- Die Sonde bricht die Gegenprobe bei Funktionen ohne Funktionstyp nicht mehr ab.
- Alle Texte der Oberfläche erscheinen in der englischen Fassung übersetzt.

## [1.13.0-beta.2] - 2026-09-24

### Neu

- Dashboard und Panel zeigen zu jeder Störung die Handlungsempfehlung von Windhager.
- Die Sonde prüft auch die Zeitprogramm-Adressen des Herstellers.

### Geändert

- Die Meldungskarten im Dashboard tragen Anlage und Anlagenteil im Titel.
- Der Alarmcode des BioWIN steht unter Diagnose statt in der Übersicht.
- Nach einer Bedienung gehen weniger Anfragen an die Anlage.

### Behoben

- Heiz- und Warmwasserprogramme am BioWIN 2 werden erkannt ([#13](https://github.com/xIceTea/HeatNexus/issues/13)).
- Die Betriebsart Zuführung am BioWIN erscheint als Text und lässt sich einstellen ([#11](https://github.com/xIceTea/HeatNexus/issues/11)).
- Ganzzahlige Werte wie Alarmcode und Brennerstarts erscheinen ohne „.0“.
- Auswahlwerte ohne hinterlegten Text lassen sich wählen.
- Meldungen bleiben stehen, wenn eine Abfrage der Anlage scheitert.
- Der Diagnose-Export schwärzt auch die Seriennummer des Bediengeräts.
- Das aktive Heizprogramm hebt sich auch bei schreibgeschützter Betriebswahl ab.
- Nach einer abgelehnten Betriebswahl verschwindet „lädt …“ sofort.

## [1.13.0-beta.1] - 2026-09-22

### Neu

- Oberfläche, Dashboard und Schaubild erscheinen auf Englisch ([#10](https://github.com/xIceTea/HeatNexus/issues/10)).
- Werte der Übersicht im Windhager-Portal erscheinen auch ohne freigeschaltete Serviceebene.
- Zeitprogramme weiterer Baureihen werden erkannt, auch wenn das Menü der Steuerung sie nicht aufführt.
- „Automatisch" folgt der Sprache von Home Assistant; die Datenpunktnamen bleiben deutsch.
- Für den Brennstoffzähler seit Befüllung gibt es eine Taste zum Zurücksetzen.
- Einstellungen, die einen Neustart der Steuerung auslösen, tragen das Attribut `neustart_erforderlich`.
- Das gerade gültige Zeitprogramm trägt einen Rahmen in der Akzentfarbe und die Marke „aktiv“.

### Geändert

- Kessel-, Puffer- und Solarpumpe erscheinen im Schaubild auch ohne deutschen Namen.
- Das mitgelieferte Dashboard zeigt das Schaubild als bewegliche Karte.

### Behoben

- Die Pumpenräder im Schaubild drehen sich in Safari und auf dem iPhone gleichmäßig.
- Die stehende Pumpe bleibt im hellen Farbsatz erkennbar.
- Die Schaubild-Karte erscheint auch, wenn die Seite während des Starts von Home Assistant lädt.
- Der Automatikkessel erscheint im Schaubild ([#8](https://github.com/xIceTea/HeatNexus/issues/8)).
- Zeitprogramme mit leerem Wertfeld erscheinen als Programm, nicht als Text ([#9](https://github.com/xIceTea/HeatNexus/issues/9)).
- Dashboard, Panel und Schaubild-Karte laden auch bei ungewöhnlichen Gerätekennungen anderer Integrationen ([#11](https://github.com/xIceTea/HeatNexus/issues/11)).
- Unter Home Assistant 2026.9 erscheint keine Warnung zur Gerätesuche mehr ([#12](https://github.com/xIceTea/HeatNexus/issues/12)).
- Nach einer geänderten Betriebswahl zeigt der Sollwert „lädt …“, bis der neue Wert vorliegt.
- Eco und Comfort erscheinen wieder im Reiter Steuerung.
- Die Kacheln für Reinigung, Wartung und Kaminkehrer funktionieren auch bei abweichenden Datenpunktnamen.
- Die Sonde kennzeichnet einen fehlgeschlagenen Vollabzug im Dateinamen.
- Das Laufrad im Schaubild dreht sich ohne Bildreste.

## [1.12.0] - 2026-09-13

Wärmequellen, die nicht an der Windhager-Steuerung hängen, lassen sich anlegen
und erscheinen im Schaubild. Der Kaminkehrer fragt vor dem Start nach Leistung
und Laufzeit und vor dem Ende noch einmal nach.

Darunter führt die Vorabversion jede Änderung einzeln auf; dieser Abschnitt
nennt die Neuerungen gegenüber 1.11.0.

### Neu

- Solaranlage, Heizstab oder Fernwärme lassen sich als eigene Wärmequelle anlegen.
- Jede Wärmequelle steht als eigenes Gerät und erscheint im Schaubild und in der Übersicht.
- Als Bedingung dient eine Schwelle, eine Differenz oder ein Text wie „Solaranlage aktiv".
- Eine Entität je Wärmequelle meldet, ob sie liefert.
- Liefert eine Wärmequelle, strömt die Leitung und die Fläche wird warm.
- Der Puffer zeigt „lädt", solange eine Wärmequelle liefert.
- Das Schaubild zeichnet auf Wunsch die Pumpe einer Wärmequelle.
- Der Kaminkehrer startet mit einer Rückfrage nach Leistung und Laufzeit.
- Kaminkehrer und Lagerraumbefüllung lassen sich erst nach einer Rückfrage beenden.

### Behoben

- Ein geschalteter Wert erscheint sofort statt erst beim nächsten Abruf.
- Betriebswahl und Restlaufzeit des Kaminkehrers werden häufiger abgerufen.
- Während der Kaminkehrer läuft, heißt der Knopf auf der Kachel „Beenden".
- Die Anschlüsse des Warmwasserspeichers sitzen am Speicher statt daneben.
- Die Diagnose zeigt die Optionen jeder Anlage getrennt.

## [1.12.0-beta.1] - 2026-08-27

### Neu

- Solaranlage, Heizstab oder Fernwärme lassen sich als eigene Wärmequelle anlegen.
- Als Bedingung dient auch ein Text wie „Solaranlage aktiv".
- Jede Wärmequelle erscheint im Schaubild und in der Übersicht.
- Liefert eine Wärmequelle, strömt die Leitung und die Fläche wird warm.
- Das Schaubild zeichnet auf Wunsch die Pumpe einer Wärmequelle.
- Der Puffer zeigt „lädt", solange eine Wärmequelle liefert.
- Kaminkehrer und Lagerraumbefüllung lassen sich erst nach einer Rückfrage beenden.
- Der Kaminkehrer startet mit einer Rückfrage nach Leistung und Laufzeit.

### Geändert

- Jede Wärmequelle steht als eigenes Gerät und wird dort geändert.
- Beim Aktualisieren bleiben vorhandene Wärmequellen erhalten.

### Behoben

- Ein geschalteter Wert erscheint sofort statt erst beim nächsten Abruf.
- Betriebswahl und Restlaufzeit des Kaminkehrers werden häufiger abgerufen.
- Während der Kaminkehrer läuft, heißt der Knopf auf der Kachel „Beenden".
- Die Anschlüsse des Warmwasserspeichers sitzen am Speicher statt daneben.
- Die Stichleitung des Puffers strömt, solange eine Wärmequelle liefert.
- Im Verlauf einer Wärmequelle stehen nur echte Wechsel.
- Ein Solarkreis der Steuerung erscheint nicht mehr als eigene Wärmequelle.
- Die Auswahllisten der Wärmequelle erscheinen in der eingestellten Sprache.
- Beim Aktualisieren bleibt auch die Pumpenwahl einer Wärmequelle erhalten.
- Das Gerät einer entfernten Wärmequelle verschwindet aus der Übersicht.
- Die Diagnose zeigt die Optionen jeder Anlage getrennt.

## [1.11.0] - 2026-08-24

Der Pelletskessel liefert zusätzliche Werte über den LON-Bus, Labels aus Home
Assistant erscheinen als eigene Karten, und die Eingriffe in die Betriebswahl
lassen sich wieder beenden.

Darunter führen die drei Vorabversionen jede Änderung einzeln auf; dieser
Abschnitt nennt die Neuerungen gegenüber 1.10.1.

### Beim Aktualisieren

- Kaminkehrer und Lagerraumbefüllung sind Schalter statt Tasten.
- Automationen darauf brauchen `switch.turn_on` statt `button.press`.
- Die alten Tasten entfernt der Reparatureintrag auf Wunsch.

### Neu

- Der Pelletskessel liefert Brennkammertemperatur, Gebläsedrehzahl und Pelletsvorrat über den LON-Bus.
- Betriebswahl, Alarmcode und Aschetonne des Pelletskessels sind ohne Werksebene sichtbar.
- Pumpe und Mischer werden auch über den LON-Bus erkannt.
- Neue Einstellung „Grundumfang aus dem LON-Bus ergänzen", ab Werk eingeschaltet.
- Die Einstellungen nennen die Werte, die nur der LON-Bus liefert.
- Labels aus Home Assistant werden je Anlage zu eigenen Karten in der Oberfläche.
- Werte eines Labels lassen sich auch in den Systemstatus legen.
- Solar ES und IO5500 heißen jetzt wie beim Hersteller.
- Der Kaminkehrer ist ein Schalter: einschalten und wieder ausschalten.
- Die Lagerraumbefüllung ist ein Schalter: anfordern und wieder beenden.
- Von der Geräteseite der Steuerung führt ein Verweis zur Weboberfläche.
- Der Diagnoseexport nennt die Fassung von HeatNexus und von Home Assistant.

### Geändert

- Im Text zum Kopieren steht das Schaubild als Lovelace-Karte, nicht als fertiges Bild.
- Schaubild und Werteliste nutzen die volle Breite der Ansicht.
- Jeder sieht in der Oberfläche nur Werte, die er in Home Assistant lesen darf.
- Gewöhnliche Bedienung schreibt keine Warnungen mehr ins Protokoll.
- Zwischenstände der Zähler- und Laufzeitsensoren landen nicht in der Datenbank.
- Meldungen im Protokoll stehen durchgehend auf Deutsch.

### Behoben

- Softwareversion, Hardwareversion und Gerätetyp der Steuerung erscheinen wieder ([#7](https://github.com/xIceTea/HeatNexus/issues/7)).
- Versionen anderer Baureihen erscheinen als Text statt als Messwert.
- Kopfzeile und Systemstatus zeigen wieder die gemessene Außentemperatur ([#7](https://github.com/xIceTea/HeatNexus/issues/7)).
- Die Karte erscheint nach einer Aktualisierung ohne Leeren des Zwischenspeichers ([#7](https://github.com/xIceTea/HeatNexus/issues/7)).
- Die Schaubild-Karte erscheint beim Öffnen sofort vollständig.
- Auch das Schaubild greift den Messwert ab, nicht den gleichnamigen Einsteller.
- Geänderte Schaubildoptionen wirken sofort in der eigenen Oberfläche.
- Die Oberfläche öffnet sofort im gewählten Farbsatz.
- Nach einer Unterbrechung zeigt die Oberfläche den aktuellen Stand statt des alten.
- Auf dem Telefon bricht die Farbauswahl um und bleibt erreichbar.
- Die Kennungen der Entitäten stimmen schon nach dem ersten Neustart.
- Gewählte Zusatzwerte gehen beim Öffnen der Einstellungen nicht mehr verloren.
- Schaltpunkte und Abstände beziehen sich wieder auf den gemessenen Wert.
- Ein eingeschalteter Wert erscheint sofort statt erst im nächsten trägen Takt.
- Ein von der Anlage abgelehnter Wert erscheint als Meldung an der Entität.
- Eine unbekannte Auswahl wird gemeldet statt stillschweigend verworfen.
- Die Frostschutzgrenzen des Heizkreises tragen einen eigenen Namen.
- Parameter des Pelletskessels heißen nicht mehr nur „Bereich" oder „Istwert".
- Namen von Datenpunkten enden nicht mehr auf einem Leerzeichen.
- Ein nicht angeschlossener Temperaturfühler zeigt keinen Messwert mehr an.
- „Reinigung bestätigen" erscheint im Schnellzugriff und in der Kesselbedienung.

## [1.11.0-beta.3] - 2026-08-23

### Neu

- Labels aus Home Assistant werden je Anlage zu eigenen Karten in der Oberfläche.
- Werte eines Labels lassen sich auch in den Systemstatus legen.
- Die Einstellungen nennen die Werte, die nur der LON-Bus liefert.
- Solar ES und IO5500 heißen jetzt wie beim Hersteller.
- Der Kaminkehrer ist ein Schalter: einschalten und wieder ausschalten.

### Geändert

- Jeder sieht in der Oberfläche nur Werte, die er in Home Assistant lesen darf.

### Behoben

- Die Softwareversion des Kessels erscheint wieder ([#7](https://github.com/xIceTea/HeatNexus/issues/7)).
- Versionen anderer Baureihen erscheinen als Text statt als Messwert.
- Die Kennungen der Entitäten stimmen schon nach dem ersten Neustart.
- Die Schaubild-Karte erscheint beim Öffnen sofort vollständig.
- Gewählte Zusatzwerte gehen beim Öffnen der Einstellungen nicht mehr verloren.
- Schaltpunkte und Abstände beziehen sich wieder auf den gemessenen Wert.
- Auf dem Telefon bricht die Farbauswahl um und bleibt erreichbar.

## [1.11.0-beta.2] - 2026-08-23

### Behoben

- Softwareversion, Hardwareversion und Gerätetyp werden wieder angezeigt ([#7](https://github.com/xIceTea/HeatNexus/issues/7)).
- Die Karte erscheint nach einer Aktualisierung ohne Leeren des Zwischenspeichers ([#7](https://github.com/xIceTea/HeatNexus/issues/7)).

## [1.11.0-beta.1] - 2026-08-22

### Neu

- Der Pelletskessel liefert Brennkammertemperatur, Gebläsedrehzahl und Pelletsvorrat über den LON-Bus.
- Betriebswahl, Alarmcode und Aschetonne des Pelletskessels sind ohne Werksebene sichtbar.
- Pumpe und Mischer erscheinen auch dort, wo die Anlage sie nur über den Bus meldet.
- Neue Einstellung „Grundumfang aus dem LON-Bus ergänzen", ab Werk eingeschaltet.

### Geändert

- Im Text zum Kopieren steht das Schaubild als Lovelace-Karte, nicht als fertiges Bild.
- Schaubild und Werteliste nutzen die volle Breite der Ansicht.

### Behoben

- Ein eingeschalteter Wert erscheint sofort statt erst im nächsten trägen Takt.
- Kopfzeile und Systemstatus zeigen wieder die gemessene Außentemperatur ([#7](https://github.com/xIceTea/HeatNexus/issues/7)).
- Auch das Schaubild greift den Messwert ab, nicht den gleichnamigen Einsteller.
- Die Frostschutzgrenzen des Heizkreises tragen einen eigenen Namen.
- Namen von Datenpunkten enden nicht mehr auf einem Leerzeichen.
- Parameter des Pelletskessels heißen nicht mehr nur „Bereich" oder „Istwert".
- Ein nicht angeschlossener Temperaturfühler zeigt keinen Messwert mehr an.
- „Reinigung bestätigen" erscheint im Schnellzugriff und in der Kesselbedienung.
- Geänderte Schaubildoptionen wirken sofort in der eigenen Oberfläche.
- Die Oberfläche öffnet sofort im gewählten Farbsatz.
- Nach einer Unterbrechung zeigt die Oberfläche den aktuellen Stand statt des alten.
- Der Gerätetyp des Kessels erscheint als eigener Wert.

## [1.10.1] - 2026-08-21

### Neu

- Betriebslampe am Wärmeerzeuger im Schaubild, sichtbar solange er läuft.
- Einstellung, ob am ZSP eine Pumpe angeschlossen ist.

### Geändert

- Am ZSP steht die Pumpe erst nach Bestätigung im Schaubild.
- Einstellungen zum Schaubild wirken ohne Neuladen der Anlage.

### Behoben

- Ein einzelner Fehler beim Abrufen lässt die zuletzt gelesenen Werte stehen.
- Das Laufrad der Pumpen dreht auf Mobilgeräten rund.
- Die Ladeanzeige am Puffer bleibt bis zum Ende der Ladung stehen.

## [1.10.0] - 2026-08-20

Die Werteliste der Karte lässt sich frei aufbauen, die Schaltpunkte der
Regelung gibt es als eigene Werte, und nach einem Neustart stehen die Zahlen
sofort.

Darunter führen die drei Vorabversionen jede Änderung einzeln auf; dieser
Abschnitt nennt die Neuerungen gegenüber 1.9.1.

### Beim Aktualisieren

- Mehrere Werte heißen neu; die Entitäts-IDs ändern sich beim ersten Start mit.
- Automationen und Karten mit einer alten ID funktionieren danach nicht mehr.
- Eine selbst benannte Entität behält die bisherige ID.
- Der Kaminkehrer ist jetzt ein Sensor statt eines Schalters.
- Entitäten ohne Datenpunkt lassen sich über den Reparatureintrag entfernen.
- Neue Schaltpunkte und Abstände erscheinen, wenn die Optionen einmal bestätigt werden.

### Neu

- Lovelace-Karte: Werteliste mit Name links, Wert rechts und Anlagenteil darunter.
- Lovelace-Karte: Zeilenaufbau wählbar, auch kompakt nebeneinander.
- Lovelace-Karte: Name, Anlagenteil, Symbol, Farbe, Einheit und Klick je Wert einstellbar.
- Lovelace-Karte: beliebige Sensoren in einem zusätzlichen Abschnitt der Werteliste.
- Lovelace-Karte: Reihenfolge der Werte per Ziehen änderbar.
- Lovelace-Karte: Überschriften änderbar oder ausblendbar.
- Lovelace-Karte: Pumpen und Mischer im Schaubild abschaltbar.
- Lovelace-Karte: Bauteilzeichnung je Anlagenteil wählbar.
- Im Schaubild ist zu sehen, welcher Wärmeübergabepunkt Wärme abgibt.
- Neu je Puffer: Einschaltpunkt, Anforderungstemperatur und der Abstand dazu.
- Neu je Warmwasserkreis: WW-Einschaltpunkt und der Abstand dazu.
- Schaltpunkte und Abstände lassen sich in den Optionen dazuwählen.
- Neue Taste für die Kaminkehrerfunktion, mit Abfrage der Leistung.
- Reparatureintrag entfernt auf Wunsch Entitäten ohne Datenpunkt.
- Nach einem Neustart stehen die Werte sofort, sofern sie jung genug sind.
- Einstellbar, wie alt übernommene Startwerte höchstens sein dürfen.
- Bei der Brennstoffart steht zusätzlich Hackgut trocken zur Wahl.

### Geändert

- Lovelace-Karte: die Höhe richtet sich nach dem Inhalt.
- Lovelace-Karte: alle Zeilen der Werteliste sind gleich hoch.
- Lovelace-Karte: Pumpenmarke und Leitung bleiben auf schmalen Anzeigen im Verhältnis.
- Vom Puffermodul erscheint nur noch, was die eingestellte Modulfunktion schaltet.
- Schaltausgänge erscheinen als Ja/Nein statt als Zahl 0 oder 1.
- Datenpunkte ohne Aufgabe an der Anlage werden nicht mehr angelegt.
- Die Anleitung erklärt die Regelungslogik mit Beispielen.
- „Karten anordnen" heißt „Ansicht bearbeiten" und regelt auch Spalten und Farben.
- „Mischer Kessel" heißt „Rücklaufhochhaltung Stellwert", die Entitäts-ID folgt.
- „Laufzeit aktuell" heißt „Laufzeit Zyklus" und zeigt auch den letzten Lauf.
- „Hysterese Ein" heißt „WW-Hysterese Ein", die Entitäts-ID folgt.
- „Dauer" und „Temperatur" heißen nach der Funktion Eco/Comfort.

### Behoben

- Der Karteneditor zeigt nach einer Aktualisierung die neue Fassung.
- Abschnitte im Karteneditor schließen sich nicht mehr von selbst.
- Bei einem Ladefehler nennt die Schaubild-Karte den Fehler statt „noch nichts eingelesen".
- Misslingt das Speichern der Ansicht, erscheint eine Meldung.
- Die Klemmenreihe des Pumpenmoduls sitzt mittig über dem Bauteil.
- Datenpunkte aus mehreren Bedienebenen erscheinen in der zugänglichsten.
- „Brennerkammertemperatur" heißt richtig „Brennkammertemperatur".
- Bei Störung 338 steht jetzt auch die Abhilfe.
- Beim Kaminkehrer steht die Restlaufzeit in Minuten.
- Tageswerte, Zähler und Laufzeiten behalten den Bezugspunkt.
- Wartungszähler behalten Tages- und Startwerte.
- Tageswerte stehen im Panel bei den Zählerständen.
- Wechselt ein Wert die Plattform, wird die alte Zeile als verwaist erkannt.
- Die Diagnose zählt verwaiste Zeilen wie der Reparatureintrag.
- Dazugewählte Werte erscheinen sofort, nicht erst beim nächsten Laden.
- Eine teilweise gewählte Gruppe verliert beim Bestätigen nichts mehr.
- Der Einschaltpunkt bleibt stehen, wenn nichts angefordert wird.
- Beide Abstände zählen gleich herum; negativ heißt überschritten.
- Die Abstände stehen nicht mehr anstelle der Temperaturen im Panel.
- Die Angleichung der Entitätskennungen läuft auf jeder HA-Fassung.

## [1.10.0-beta.3] - 2026-08-19

### Neu

- Nach einem Neustart stehen die Werte sofort, sofern sie jung genug sind.
- Einstellbar, wie alt übernommene Startwerte höchstens sein dürfen.
- Brennstoffart kennt zusätzlich Hackgut trocken.
- Neuer Wert je Puffer: Abstand bis zur nächsten Ladung in Kelvin.
- Neuer Wert je Warmwasserkreis: WW-Einschaltpunkt und sein Delta.
- Neue Taste: Kaminkehrerfunktion starten, mit Abfrage der Leistung.
- Schaltpunkte und Abstände lassen sich in den Optionen dazuwählen.

### Geändert

- „Karten anordnen" heißt „Ansicht bearbeiten" und nennt Spalten und Farben.
- Die Schaltpunkte heißen Einschaltpunkt, Delta und Anforderungstemperatur.
- „Laufzeit aktuell" heißt „Laufzeit Zyklus" und zeigt auch den letzten Lauf.
- „Hysterese Ein" heißt „WW-Hysterese Ein", die Entitäts-ID folgt.
- „Dauer" und „Temperatur" heißen jetzt nach ihrer Funktion Eco/Comfort.

### Behoben

- Die Schaubild-Karte nennt einen Ladefehler, statt „noch nichts eingelesen".
- Misslingt das Speichern der Ansicht, erscheint eine Meldung.
- Störung 338 nennt jetzt auch die Abhilfe.
- Tageswerte, Zähler und Laufzeiten verlieren ihren Bezugspunkt nicht mehr.
- Der Kaminkehrer zeigt seine Restlaufzeit in Minuten.
- Wechselt ein Wert die Plattform, wird die alte Zeile als verwaist erkannt.
- Tageswerte stehen im Panel bei den Zählerständen.
- Der Reparatureintrag findet auch Zeilen, die die Plattform gewechselt haben.
- Dazugewählte Werte erscheinen sofort, nicht erst beim nächsten Laden.
- Eine teilweise gewählte Gruppe verliert beim Bestätigen nichts mehr.
- Wartungszähler behalten ihre Tages- und Startwerte.
- Der Einschaltpunkt bleibt stehen, wenn nichts angefordert wird.
- Beide Abstände zählen gleich herum; negativ heißt überschritten.
- Die Angleichung der Entitätskennungen läuft auf jeder HA-Fassung.
- Die Abstände stehen nicht mehr anstelle der Temperaturen im Panel.
- Die Diagnose zählt verwaiste Zeilen wie der Reparatureintrag.

## [1.10.0-beta.2] - 2026-08-18

### Neu

- Der Wärmeübergabepunkt zeigt im Schaubild an, dass er Wärme abgibt.
- Zwei Werte je Puffer: ab welcher Temperatur geladen und was geliefert wird.
- Reparatureintrag entfernt auf Wunsch Entitäten ohne Datenpunkt.

### Geändert

- Pumpenmarke und Leitung behalten auf schmalen Anzeigen ihr Größenverhältnis.
- Das Puffermodul zeigt nur noch, was seine Modulfunktion auch schaltet.
- Schaltausgänge erscheinen als Ja/Nein statt als Zahl 0 oder 1.
- Datenpunkte ohne Aufgabe an der Anlage werden nicht mehr angelegt.
- Die Anleitung erklärt die Regelungslogik mit Beispielen.
- „Mischer Kessel" heißt „Rücklaufhochhaltung Stellwert", die Entitäts-ID folgt.

### Behoben

- Die Klemmenreihe des Pumpenmoduls sitzt mittig über dem Bauteil.
- Datenpunkte aus mehreren Bedienebenen erscheinen in der zugänglichsten.
- „Brennerkammertemperatur" heißt richtig „Brennkammertemperatur".

## [1.10.0-beta.1] - 2026-08-17

### Neu

- Werteliste der Karte: Name links, Wert rechts, Anlagenteil darunter.
- Aufbau der Zeilen wählbar, auch kompakt in einer Zeile.
- Je Wert Name, Anlagenteil, Symbol, Farbe, Einheit und Klick einstellbar.
- Eigene Sensoren in der Werteliste, in einem eigenen Abschnitt.
- Reihenfolge der Werte per Ziehen änderbar.
- Pumpen und Mischer im Schaubild abschaltbar.
- Bauteilzeichnung je Anlagenteil wählbar.
- Überschriften der Karte änderbar oder ausblendbar.

### Geändert

- Die Karte richtet die Höhe nach dem Inhalt.
- Alle Zeilen der Werteliste sind gleich hoch.

### Behoben

- Der Karteneditor zeigt nach einer Aktualisierung die neue Fassung.
- Abschnitte im Karteneditor schließen sich nicht mehr von selbst.

## [1.9.1] - 2026-08-16

### Neu

- Projektseite mit allen Anleitungen: https://xicetea.github.io/HeatNexus/

### Geändert

- Werte im Schaubild der Oberfläche stehen größer.

### Behoben

- Pumpen und Glutbett blichen beim Überfahren aus.
- Stehende Pumpen und der Ladezustand des Puffers waren kaum zu erkennen.
- Kessel und Solar zeigten die Strömungsrichtung verkehrt.

## [1.9.0] - 2026-08-15

Der LON-Bus als zweite Quelle, ein Anlagenschaubild als eigene Lovelace-Karte
und ein sparsamerer Abruf. Die Abschnitte der beiden Vorabversionen darunter
führen jede Änderung einzeln auf; hier stehen die Neuerungen gegenüber 1.8.1.

### Neu

- Das Anlagenschaubild gibt es als Lovelace-Karte für eigene Dashboards.
- Die Karte zeigt eine Anlage oder alle, mit Werteliste daneben oder darunter.
- Werte und Anlagenteile im Schaubild lassen sich einzeln wählen.
- Fünf Farbsätze für Oberfläche und Schaubild: Dunkel, Hell, Terrakotta, Petrol, Pflaume.
- Die Schriftgröße im Schaubild ist in der Karte einstellbar.
- Das mitgelieferte Dashboard lässt sich als YAML ausgeben und kopieren.
- LON-Netzwerkvariablen werden erkannt und benannt, je Anlage zuschaltbar.
- Das Bedienteil erscheint als eigenes Gerät.
- Pufferladung, Rücklaufanhebung und Zirkulation werden über den Bus erkannt.
- Jedes Anlagenteil meldet seine Störung als eigenen Sensor.
- Je Anlagenteil eine Taste, die die Werte sofort neu abruft.
- Neue Zusatzwerte, in den Optionen wählbar: Tageswert, Wert seit dem letzten Start, Laufzeiten.
- Die Übersicht der Oberfläche zeigt Laufzeit und Tageswerte des Kessels.
- Automations-Vorlagen lassen sich einzeln abwählen.
- Beim BioWIN erscheint die Betriebsart der Zuführung.
- Die Diagnose nennt je Datenpunkt den Takt und ob er abgerufen wird.

### Geändert

- Einstellwerte werden alle zwei Minuten gelesen statt laufend.
- Tasten werden nicht mehr zyklisch abgefragt.
- Nach einem Neustart stehen die Werte sofort statt nach dem ersten Abruf.
- Karten anordnen und Dashboard-Vorlage stehen im Werkzeugmenü der Kopfzeile.
- Datenpunkte, die beim Einlesen keinen Wert liefern, entstehen abgeschaltet.
- Das Abfrageintervall beginnt bei 30 Sekunden und erklärt sich im Dialog.

### Behoben

- Die Laufräder der Pumpen sitzen mittig und drehen rund.
- Werte im Schaubild bleiben in jeder Kartenbreite lesbar.
- Der Betriebszustand zeigt wieder die Betriebsphase statt einer Laufzeit.
- Ein Anlagenteil, das nicht antwortet, hält die Einrichtung nicht mehr auf.
- Nach einem abgebrochenen Einlesen werden wieder alle Werte abgerufen.
- Zählerstände und Restlaufzeiten stehen gleich nach dem Einlesen.
- Ein misslungener Abruf löscht den gelesenen Wert nicht mehr.
- Die Meldungsliste ist wieder verfügbar.
- Eine abgewählte Option kommt nach einem Neustart nicht zurück.
- Ein unvollständiger Erkennungslauf überschreibt den bekannten Stand nicht mehr.
- Systemuhr und Systemdatum erscheinen nicht mehr ungefragt.

## [1.9.0-beta.2] - 2026-08-15

### Neu

- Die Übersicht der Oberfläche zeigt Laufzeit und Tageswerte des Kessels.
- Die Diagnose nennt je Datenpunkt den Takt und ob er abgerufen wird.

### Geändert

- Einstellwerte werden alle zwei Minuten gelesen statt laufend.
- Nach einem Neustart stehen die Werte sofort statt nach dem ersten Abruf.
- Tasten werden nicht mehr zyklisch abgefragt.

### Behoben

- Der Betriebszustand zeigt wieder die Betriebsphase statt einer Laufzeit.
- Ein Anlagenteil, das nicht antwortet, hält die Einrichtung nicht mehr auf.
- Nach einem abgebrochenen Einlesen werden wieder alle Werte abgerufen.
- Systemuhr und Systemdatum erscheinen nicht mehr ungefragt.

## [1.9.0-beta.1] - 2026-08-14

### Neu

- LON-Netzwerkvariablen werden erkannt und benannt.
- Die Werte vom LON-Bus lassen sich je Anlage einschalten.
- Unbenannte Netzwerkvariablen bekommen Einheit und Langzeitverlauf aus dem LonMark-Typ.
- Das Bedienteil erscheint als eigenes Gerät.
- Beim BioWIN erscheint die Betriebsart der Zuführung.
- Pufferladung, Rücklaufanhebung und Zirkulation werden über den Bus erkannt.
- Je Anlagenteil eine Taste, die seine Werte sofort neu abruft.
- Automations-Vorlagen lassen sich einzeln abwählen.
- Jedes Anlagenteil meldet seine Störung als eigenen Sensor.
- Neue Zusatzwerte, in den Optionen wählbar: Tageswert, Wert seit dem letzten Start, Laufzeiten.
- Die Oberfläche hat drei Farbsätze: Dunkel, Hell und Terrakotta.
- Die Diagnose nennt die Zahl der geführten und der abgeschalteten Entitäten.

### Geändert

- Die Vorlage „Störung melden" bietet nur noch den Störungssensor zur Auswahl.
- Das undekodierte Statusregister des Kessels heißt nicht mehr „Störung aktiv".
- Datenpunkte, die beim Einlesen keinen Wert liefern, entstehen abgeschaltet.
- Das Abfrageintervall beginnt bei 30 Sekunden und erklärt sich im Dialog.

### Behoben

- Die Sonde bricht nicht mehr ab, wenn eine Menü-Ebene keine Datenpunkte führt.
- Zählerstände und Restlaufzeiten stehen gleich nach dem Einlesen.
- Ein misslungener Abruf und eine Leermarke löschen den gelesenen Wert nicht mehr.
- Ungültige Marken vom Bus gelten nicht mehr als Messwert.
- Die Meldungsliste ist wieder verfügbar.
- Eine abgewählte Option kommt nach einem Neustart nicht zurück.
- Ein abgeschalteter Bus lässt keine abgeschalteten Zeilen zurück.
- Ein unvollständiger Erkennungslauf überschreibt den bekannten Stand nicht mehr.

## [1.8.1] - 2026-08-14

### Geändert

- Bezeichnungen bleiben deutsch, bis eine andere Sprache gewählt wird.
- Kürzere Erklärungen in den allgemeinen Einstellungen.

### Behoben

- Abgewählte Optionen lassen keine abgeschalteten Zeilen mehr zurück.

## [1.8.0] - 2026-08-14

Bezeichnungen in der Sprache von Home Assistant und eine Erkennung, die auch
Anlagenteile findet, die sich nicht selbst ankündigen. Die Abschnitte der fünf
Vorabversionen darunter führen jede Änderung einzeln auf; hier stehen die
Neuerungen gegenüber 1.7.0.

### Neu

- Bezeichnungen folgen der Sprache von Home Assistant: Deutsch, Englisch, Französisch, Italienisch.
- Die Sprache der Bezeichnungen lässt sich in den Einstellungen festlegen.
- Datenpunkte ohne Namen in der Datenbank heißen jetzt wie an der Anlage.
- Anlagenteile, die sich nicht selbst ankündigen, werden trotzdem erkannt.

### Geändert

- Ein Sprachwechsel ändert auch die Zustandstexte von Aufzählungen.
- Nach einem Sprachwechsel meldet HeatNexus den nötigen Neustart.

### Behoben

- Anlagen mit vielen Datenpunkten hörten dauerhaft auf, Werte zu lesen ([#2](https://github.com/xIceTea/HeatNexus/issues/2)).
- Abgelehnte Datenpunkte standen nach einem Neustart wieder im Abruf ([#2](https://github.com/xIceTea/HeatNexus/issues/2)).
- Der Brennstoffverbrauch in Tonnen löste beim Start eine Warnung aus ([#3](https://github.com/xIceTea/HeatNexus/issues/3)).
- Werte in Litern je Stunde lösten dieselbe Warnung aus.
- Beim Automatik-/Zusatzkessel fehlten Betriebswahl und Alarmcode.
- Bei nur einer Anlage fehlte der Zugang zu den allgemeinen Einstellungen.
- Die Anordnung der Karten im Reiter „Hilfe" wurde nicht gespeichert.

## [1.8.0-beta.5] - 2026-08-13

### Behoben

- Der Brennstoffverbrauch in Tonnen löste beim Start eine Warnung aus ([#3](https://github.com/xIceTea/HeatNexus/issues/3)).
- Werte in Litern je Stunde lösten dieselbe Warnung aus.

### Geändert

- Die Protokollzeile zum Zeitfenster sagt jetzt, dass der Rest zuerst nachgeholt wird.

## [1.8.0-beta.4] - 2026-08-13

### Behoben

- Abgelehnte Datenpunkte standen nach einem Neustart wieder im Abruf ([#2](https://github.com/xIceTea/HeatNexus/issues/2)).

## [1.8.0-beta.3] - 2026-08-13

### Behoben

- Anlagen mit vielen Datenpunkten hörten dauerhaft auf, Werte zu lesen ([#2](https://github.com/xIceTea/HeatNexus/issues/2)).
- Datenpunkte, die die Anlage ablehnt, wurden in jedem Durchlauf erneut abgefragt ([#2](https://github.com/xIceTea/HeatNexus/issues/2)).

## [1.8.0-beta.2] - 2026-08-13

### Neu

- Datenpunkte ohne Namen in der Datenbank heißen jetzt wie an der Anlage.
- Bezeichnungen folgen der Sprache von Home Assistant: Deutsch, Englisch, Französisch, Italienisch.
- Die Sprache der Bezeichnungen lässt sich in den Einstellungen festlegen.

### Geändert

- Ein Sprachwechsel ändert auch die Zustandstexte von Aufzählungen.
- Nach einem Sprachwechsel meldet HeatNexus den nötigen Neustart.

### Behoben

- Beim Automatik-/Zusatzkessel fehlten Betriebswahl und Alarmcode.
- Bei nur einer Anlage fehlte der Zugang zu den allgemeinen Einstellungen.

## [1.8.0-beta.1] - 2026-08-13

### Neu

- Anlagenteile, die sich nicht selbst ankündigen, werden trotzdem erkannt.

### Behoben

- Die Anordnung der Karten im Reiter „Hilfe" wurde nicht gespeichert.

## [1.7.0] - 2026-08-13

Ein eigener Hilfe-Reiter, Geräteseiten, die sagen womit man es zu tun hat, und
eine Erkennung, die auch Datenpunkte außerhalb der Menü-Ebenen findet. Die
Abschnitte der beiden Vorabversionen darunter führen jede Änderung einzeln
auf; hier stehen die Neuerungen gegenüber 1.6.0.

### Neu

- Neuer Reiter „Hilfe" im Panel, durchsuchbar.
- Datenpunkte außerhalb der Menü-Ebenen werden erkannt.
- Systemuhr und Systemdatum lassen sich per Haken anlegen.
- Die Steuerung zeigt Modell und Firmwarestand.
- Unbekannte Anlagenteile zeigen die Bezeichnung ab Werk als Modell.
- Anlagenteile ohne bekanntes Muster bekommen ihren Leitwert in der Übersicht.
- Zählerstände ohne Einheit bekommen einen Langzeitverlauf.

### Geändert

- Zeitfelder außer Systemuhr und Systemdatum sind nicht mehr vorab deaktiviert.
- Systemuhr und Systemdatum entfallen ab Werk — weniger Abfragen und Verlaufsdaten.
- Eine nicht erreichbare Anlage wird nur noch einmal protokolliert.

### Behoben

- Zeitprogramme sind gleich nach der Einrichtung verfügbar.
- 29 fehlende Datenpunktnamen ergänzt.
- Seriennummer und Softwarestand standen nur an Heizkreisen.
- Der Dienst „Behaglichkeitskorrektur" war englisch beschriftet.

## [1.7.0-beta.2] - 2026-08-13

### Neu

- Neuer Reiter „Hilfe" im Panel, durchsuchbar.

### Behoben

- 29 fehlende Datenpunktnamen ergänzt.

## [1.7.0-beta.1] - 2026-08-12

### Neu

- Datenpunkte außerhalb der Menü-Ebenen werden erkannt.
- Systemuhr und Systemdatum lassen sich per Haken anlegen.

### Geändert

- Nur noch Systemuhr und Systemdatum sind vorab deaktiviert.

### Behoben

- Zeitprogramme sind gleich nach der Einrichtung verfügbar.

## [1.6.0] - 2026-08-06

Bedienen, das ankommt: Eco und Comfort wirken jetzt auch aus dem Warmwasser-
und Standby-Betrieb heraus, die Warmwasserladung lässt sich wieder abbrechen,
und das Schaubild zeigt, wohin die Wärme gerade fließt. Dazu der Wechsel auf
die GPL-3.0.

### Neu

- **Ein übergangener Abbruch wird nachgesetzt.** Ging der Befehl an der Anlage
  vorbei, lief die Warmwasserladung weiter und man musste ein zweites Mal
  drücken. Jetzt wird nachgesehen und, falls nötig, noch einmal geschickt —
  nur die Freigabe, höchstens zweimal.

### Behoben

- **Eco und Comfort aus dem Warmwasser- oder Standby-Betrieb heraus.** Die
  Vorgabe wurde übertragen, eine Sekunde später aber wieder zurückgenommen: Die
  Anzeige sprang auf den alten Wert, und an der Anlage änderte sich nichts.
- Die senkrechte Leitung am Puffer bewegt sich jetzt auch beim **Entladen**.
  Sie hing allein an der Ladepumpe, und die dreht nur beim Laden — der Strang
  stand still, während daneben „entlädt" stand und die Wärme nach oben abfloss.
- Der senkrechte Strang am Kessel bewegt sich mit, solange der Puffer geladen
  wird. Bisher stand er still, während daneben alles strömte.
- Die Beschriftung „Warmwasser laden abbrechen" war auf dunklem Grund kaum zu
  lesen. Sie hebt sich jetzt ab und zeigt in eigener Farbe, dass ein Druck den
  laufenden Auftrag beendet.
- **Warmwasserladung abbrechen wirkt wieder.** Hinter der zurückgenommenen
  Freigabe ging noch eine Betriebswahl an die Anlage, und die Ladung lief
  weiter. Zurückgestellt wird die Betriebswahl jetzt nur noch, wenn die Ladung
  aus dem Standby heraus gestartet wurde und dafür umgeschaltet werden musste.
- Nach einer Bedienung wurde nur einmal nachgelesen. Betriebsart und Pumpe
  ziehen aber nicht gleichzeitig nach — im Schaubild lief die Ladepumpe
  dadurch bis zum nächsten Durchlauf weiter. Jetzt wird mehrfach nachgefasst.
- Der Wartezeiger auf einer gedrückten Taste sah nach Hängen aus. Dass etwas
  läuft, sagt die Zeile darunter.
- Nach einem Druck blieb eine Taste bis zu dreiviertel Minuten gesperrt, wenn
  die Anlage den Auftrag nicht übernahm — der Mauszeiger stand auf
  „beschäftigt", weitere Drucke fielen wortlos weg. Die Sperre dauert jetzt nur
  noch, solange der Befehl unterwegs ist.

### Geändert

- **HeatNexus steht jetzt unter der GNU General Public License v3.0.** Wer die
  Integration abwandelt und weitergibt, gibt sie unter derselben Lizenz weiter —
  mit Quelltext. Bis einschließlich 1.5.0 galt die Apache License 2.0; ältere
  Fassungen bleiben unter den Bedingungen, unter denen sie erschienen sind. Für
  die Nutzung ändert sich nichts.

## [1.5.0] - 2026-08-06

Zeitprogramme lassen sich jetzt bedienen statt nur ablesen, die Anlage meldet
sich, wenn etwas nicht stimmt, und der Abruf holt ganze Menü-Fenster statt
einzelner Datenpunkte. Die Abschnitte der zehn Vorabversionen darunter führen
jede Änderung einzeln auf; hier stehen die Neuerungen gegenüber 1.4.2.

> **Diese Fassung setzt Home Assistant 2025.6 oder neuer voraus.** Die
> Anmeldung an der Anlage übernimmt Home Assistants eigene HTTP-Bibliothek;
> die dafür nötige Fassung liegt ab 2025.6 bei.

### Neu

- **Zeitprogramme bedienen.** Eigener Reiter, Wochenraster, Editor. Das
  Programm öffnet sich zum Lesen — die Zeiten stehen als *von – bis* wie im
  Bediengerät —, und *Bearbeiten* holt die Startpunkte.
- **Meldungsliste je Anlage** und eine Geräteseite, die sagt, was das Gerät ist.
- **Automations-Vorlage Legionellenschutz nachbilden** für Regler ohne eigene
  Legionellenschutzfunktion.
- Einschalthysterese und Ladetemperatur der Warmwasserladung sind in der
  Steuerung einstellbar.
- Der Puffer zeigt seine Schichtung, das Schaubild folgt dem Erscheinungsbild.
- Probleme melden sich in den Reparaturen, statt still zu bleiben.
- `heatnexus.rediscover` sagt, was dabei herausgekommen ist.

### Geändert

- Der Abruf holt Menü-Fenster statt einzelner Datenpunkte — deutlich weniger
  Anfragen an die Anlage.
- Uhrzeiten und Datumsfelder werden nicht mehr von selbst angelegt.
- Bei Störungen wird langsamer gefragt, statt die Anlage im gleichen Takt
  weiter zu belasten.

### Behoben

- Nach einem Neustart oder einem *Neu einlesen* standen alle Entitäten still
  und die Anlage zeigte keinen einzigen Wert mehr.
- *Warmwasser laden abbrechen* wirkte erst beim zweiten Druck, zeigte den
  Druck erst beim nächsten Abruf und hielt die nachlaufende Ladepumpe für eine
  laufende Ladung.
- Die Integration ließ sich unter Home Assistant 2026.7 nicht mehr laden.
- „wird ausgeführt …" blieb für immer stehen.
- Das Pumpen-/Relaismodul zeigte eine Wärmeanforderung, wo es nie eine gibt.

## [1.5.0-beta.10] - 2026-08-06

Vorabversion.

### Neu

- Automations-Vorlage **Legionellenschutz nachbilden**. Nicht jeder Regler
  führt die eingebaute Legionellenschutzfunktion; wo sie fehlt, fährt die
  Vorlage den Speicher in festem Turnus über die Einmalladung hoch und stellt
  hinterher alles zurück. Wochentage, Uhrzeit, Zieltemperatur und Haltezeit
  sind einstellbar. **Nur mit Verbrühschutz-Armatur einsetzen** — die Vorlage
  sagt im Einrichtungsdialog, warum.

### Behoben

- *Warmwasser laden abbrechen* wirkte erst beim zweiten Druck, wenn die Ladung
  am Gerät gestartet oder die Seite zwischendurch neu geladen wurde.
- Die Ladetaste zeigte den Druck erst beim nächsten Abruf — bis zu 30 Sekunden,
  in denen unverändert *läuft* dastand und es aussah, als sei nichts passiert.
  Sie zeigt den gedrückten Zustand jetzt sofort und bleibt so lange gesperrt,
  bis die Anlage ihn bestätigt.
- Das Estrich-Ausheizprogramm des Heizkreises heißt schlicht *Programm* und
  stand deshalb als Zeitprogramm in der Liste. Wer den Datenpunkt einschaltete,
  sah in der Steuerungsübersicht *beenden* statt seines Heizprogramms.
- Ein Zahlenfeld sprang nach der Eingabe erst auf den alten Wert zurück und
  Sekunden später auf den neuen. Der eingestellte Wert bleibt jetzt stehen, bis
  die Anlage ihn bestätigt.
- Die Taste am Zeitprogramm stand bei kurzen Programmen mitten in der Karte
  statt unten links.

### Geändert

- Das Zeitprogramm öffnet sich zuerst zum **Lesen**: Die Zeiten stehen als
  *von – bis*, so wie das Bediengerät sie zeigt. *Bearbeiten* holt den Editor,
  und der sagt jetzt über der Tabelle, dass dort der **Startpunkt** eingestellt
  wird — ein Punkt gilt, bis der nächste kommt. Übernommen oder verworfen wird
  unten.
- Uhrzeiten und Datumsfelder werden nicht mehr von selbst angelegt. Es sind
  Einstellwerte, die man einmal anfasst; sie kosteten in jedem Durchlauf eine
  Anfrage an die Anlage. Wer sie braucht, schaltet sie einzeln ein.
- Das Zahlenfeld der Ladeschwelle hat wieder Pfeile — eigene, die die
  Schrittweite der Anlage treffen und am Telefon zu bedienen sind.
- Die *Ladetemperatur* der Einmalladung lässt sich in der Steuerung direkt
  verstellen statt nur ablesen. Sie ist der Ausschaltpunkt der Ladung.
- Die Ladeschwelle heißt *Freigabe ab Abweichung* statt *Nachladen ab*: Gemeint
  ist der Abstand zum Sollwert, nicht eine Temperatur.

## [1.5.0-beta.9] - 2026-08-06

Vorabversion.

### Behoben

- Warmwasser- und Zirkulationsprogramm trugen im Reiter Zeitprogramme das
  Symbol des Heizkreises.
- Nach einem Neustart oder einem *Neu einlesen* standen alle Entitäten still
  und die Anlage zeigte keinen einzigen Wert mehr. Ein Abruf, der in die
  Zeitüberschreitung lief, galt als „Anlage meldet keine Datenpunkte mehr".
- Der erste Abruf nach dem Start liest jeden Wert auf einmal und passte auf
  größeren Anlagen nicht in sein Zeitfenster. Er bekommt jetzt mehr Zeit; der
  Takt danach bleibt unverändert.
- Ein Pumpen-/Relaismodul ohne Aufgabe stand mit einer Wärmeanforderung in der
  Heizungsübersicht, die es nie geben wird.
- Liegt keine Wärmeanforderung an, verschwand die Zeile ganz und mit ihr das
  Anlagenteil; jetzt steht dort ein Strich.
- Im Wochenraster standen Schaltzeit und Wert ohne Trennung nebeneinander
  („06:00 21,0 °C"); dazwischen steht jetzt ein Strich.
- Zahlenfelder übertrugen jede getippte Ziffer einzeln zur Anlage.
- Das Zahlenfeld trug eine fremde Schrift, die Pfeilchen lagen über der Einheit.
- Im Zeitprogramm-Editor fehlte „Uhr" hinter der Schaltzeit.


## [1.5.0-beta.8] - 2026-08-06

Vorabversion.

### Neu

- Einschalthysterese der Warmwasserladung unter *Steuerung* einstellbar
  (1–20 K, Werk 5 K). Sie entscheidet mit, ob ein Ladeauftrag angenommen wird.

### Geändert

- Ein neu eingeschalteter Wert steht sofort da statt erst nach bis zu 30 s.

## [1.5.0-beta.7] - 2026-08-06

Vorabversion.

### Behoben

- Im HACS-Fenster fehlten alle Bilder.

### Geändert

- Das Zeitprogramm des Puffers weist darauf hin, dass es nur in der
  Betriebswahl *Auto mit Zeitprogramm* wirkt.

## [1.5.0-beta.6] - 2026-08-06

Vorabversion.

### Behoben

- Ein zweiter Druck auf *Warmwasser laden abbrechen* stellte die Betriebswahl
  auf ein Programm, das nie jemand gewählt hatte.
- Der Modus der Zirkulationspumpe war standardmäßig abgeschaltet; ohne ihn
  standen beide Zirkulationsprogramme kommentarlos nebeneinander.

### Geändert

- Zeitprogramme tragen das Symbol ihres Anlagenteils.
- Im Zeitprogramm-Editor steht die Einheit hinter dem Wert.

## [1.5.0-beta.5] - 2026-08-06

Vorabversion.

### Behoben

- *Warmwasser laden abbrechen* startete die Ladung neu, statt sie zu beenden.
- Der Abbruch wartete auf die nachlaufende Ladepumpe und blieb auf
  „wird ausgeführt …" stehen.
- Anlagen, die ihre Zeitprogramme *Heizprogramm 1* nennen, wurden nicht erkannt.

### Geändert

- Von den beiden gleichnamigen Zirkulationsprogrammen steht nur noch das da,
  das zur eingestellten Steuerungsart passt.

## [1.5.0-beta.4] - 2026-08-06

Vorabversion.

> **Diese Fassung setzt Home Assistant 2025.6 oder neuer voraus.** Die
> Anmeldung an der Anlage übernimmt jetzt Home Assistants eigene
> HTTP-Bibliothek; die dafür nötige Fassung liegt ab 2025.6 bei. Auf älteren
> Installationen bitte bei 1.5.0-beta.3 bleiben.

### Neu

- Die Geräteseite sagt, was das Gerät ist.
- Probleme melden sich, statt still zu bleiben.
- `heatnexus.rediscover` schweigt nicht mehr.
- Das Schaubild passt sich dem Erscheinungsbild an.

### Geändert

- Bei Störungen wird langsamer gefragt.

### Behoben

- Die Integration ließ sich unter Home Assistant 2026.7 nicht mehr laden.
- Das Pumpen-/Relaismodul zeigte eine Wärmeanforderung, wo es nie eine gibt.

## [1.5.0-beta.3] - 2026-08-05

Vorabversion. Sie behebt, was an der Anlage aufgefallen ist, und schneidet die
Oberfläche in lesbare Teile.

### Behoben

- „wird ausgeführt …" blieb für immer stehen.
- Ein zweiter Eingriff löst den ersten ab.
- Ein geschriebenes Zeitprogramm steht sofort in der Karte.

### Geändert

- Das Wochenraster zeigt Blöcke statt sieben gleicher Zeilen.
- Entfernen im Zeitprogramm-Editor trägt einen Mülleimer statt eines „x".

## [1.5.0-beta.2] - 2026-08-05

Vorabversion. Sie bündelt alles seit `1.5.0-beta.1`: den Reiter für die
Zeitprogramme, die Meldungsliste, den sparsameren Abruf und die Färbung der
Speicher. Zwei Umbauten darin fassen die Oberfläche an – bitte an beiden
Anlagen prüfen, bevor daraus 1.5.0 wird.

### Neu

- Zeitprogramme bedienen statt nur ablesen.
- Meldungsliste je Anlage.

### Verbessert

- Der Abruf holt Menü-Fenster statt einzelner Datenpunkte.
- Puffer und Warmwasserboiler bekommen ihre Farbe aus den echten Fühlern.
- Unveränderte Werte lösen keinen Rundlauf mehr aus.

## [1.5.0-beta.1] - 2026-08-05

Vorabversion. Sie bündelt alles seit 1.4.1 – darunter den zweiten Anlauf beim
Heizkörper und die Schichtung des Puffers. Bitte an beiden Anlagen prüfen,
bevor daraus 1.5.0 wird.

### Neu

- Der Puffer zeigt seine Schichtung.

### Behoben

- An den Ecken des Heizkörpers schimmerte Rot durch.

### Werkzeug

- Die Sonde kennt den Zugang der Anlage (`--user USER|Service`); er war fest
  verdrahtet.
- Sie kann die Endpunkte der Steuerung **aufzählen** statt sie zu raten und
  unterscheidet dabei „vorhanden", „kennt sie nicht" und „unklar".
- Der Störspeicher-Suchlauf ist aus dem Quelltext der Weboberfläche abgeleitet
  statt geraten: zehn Einträge unter `/1/<node>/<fct>/2/96/<0…9>`, gelesen
  über `lookup`.

## [1.4.2] - 2026-08-04

### Behoben

- An den Ecken des Heizkörpers schimmerte Rot durch.

### Werkzeug

- Die Sonde kann die Endpunkte der Steuerung **aufzählen** statt sie zu raten:
  Auf einen unbekannten Namen antwortet die Anlage mit `503 endpoint <name>
  does not exist`.
- Neuer Suchlauf `stoerspeicher` über den SOAP-Dienst der Steuerung, rein
  lesend.

## [1.4.1] - 2026-08-04

### Behoben

- Der Heizkörper im Schaubild war blau-rot gestreift.

### Werkzeug

- Die Suche nach den statischen Navigationseinträgen sah aus, als hinge sie.

## [1.4.0] - 2026-08-04

Bedienen, was man täglich anfasst: Warmwasser, Heizkreis und Lagerraum. Drei
der vier Fehler darunter waren keine Anzeigefehler, sondern Vergleiche mit dem
falschen Wert – belegt an zwei Anlagen und den Sonden-Läufen.

### Neu

- Der Heizkörper im Schaubild färbt sich nach seiner Vorlauftemperatur.
- Das Menüband bleibt beim Blättern stehen.
- Die Lagerraumbefüllung zeigt endlich Freigabe und Restlaufzeit.
- Neuer Dienst `heatnexus.set_vorgabe`.
- Englische Fassung des README.

### Behoben

- Die Warmwasserladung verglich mit dem falschen Sollwert.
- Eco, Comfort und der Sollwert wirkten im WW-Betrieb und im Standby nicht.
- „Warmwasser laden" ist in Übersicht und Steuerung dieselbe Taste.
- Das Urlaubsprogramm zählt bei der Warmwasserladung wie Standby.
- Ein Pumpen-/Relaismodul ohne Aufgabe steht nicht mehr im Schaubild.
- Der Schriftzug der Integration hielt die Maße nicht ein.

### Werkzeug

- Die Sonde liest strukturierte Objekte einzeln (`objekt`), sucht die
  statischen Navigationseinträge der Steuerung (`statisch`) und legt ihre
  Ausgabe immer im Repository ab, egal aus welchem Ordner sie gestartet wird.
- Ein verbrauchter Digest-Nonce beantwortete jede folgende Anfrage mit 401 und
  ließ ganze Suchläufe wie „gibt es nicht" aussehen.

### Hinweis

Die neuen Datenpunkte der Lagerraumbefüllung erscheinen erst nach einem
Neueinlesen: Dienst `heatnexus.rediscover` aufrufen.

## [1.3.1] - 2026-08-04

### Neu

- Eine laufende Vorgabe lässt sich beenden.
- Die Warmwasserladung sagt, wenn die Anlage sie nicht annimmt.

### Behoben

- Am Pumpen-/Relaismodul steht im Schaubild keine Zahl mehr.
- In der Heizungsübersicht verschwindet die Wärmeanforderung ganz.
- Die Lampen des Moduls waren oval und zu blass.

## [1.3.0] - 2026-08-03

Die eigene Oberfläche lässt sich jetzt einrichten statt nur ablesen: Karten
selbst anordnen, das Schaubild zeigt Bewegung und Zustand, Eco und Comfort
sind einen Druck entfernt. Die Abschnitte der neun Vorabversionen darunter
führen jede Änderung einzeln auf; hier stehen die Neuerungen gegenüber 1.2.0
und alles, was seit 1.3.0-beta.9 dazugekommen ist.

### Neu

- Karten selbst anordnen.
- Das Schaubild bewegt sich und zeigt Zustand.
- Eco und Comfort je Heizkreis.
- Warmwasser und Zirkulation stehen in der Heizungsübersicht.
- Das Pumpen-/Relaismodul zeigt seine Wärmeanforderung im Bild.

### Behoben

- Der Rücklauf floss in der Stichleitung verkehrt herum.
- Eine laufende Warmwasserladung kehrt beim Abbrechen dorthin zurück, wo sie
  herkam.
- Am Pumpen-/Relaismodul steht keine fremde Temperatur mehr.

## [1.3.0-beta.9] - 2026-08-03

### Behoben

- In den Optionen stand „kesselwert" als roher Schlüssel.

## [1.3.0-beta.8] - 2026-08-03

### Behoben

- Der Analog-Sollwert ist wieder aus dem Schaubild verschwunden.
- Stattdessen steht die Anforderung in der Heizungsübersicht.
- Die Abbrechen-Taste ist rot.

## [1.3.0-beta.7] - 2026-08-03

### Neu

- Eco und Comfort je Heizkreis.
- Der zweite Wert am Kessel ist wählbar.
- Das Glutbett hat eine Ersatzskala.
- Das Pumpen-/Relaismodul zeigt seine Wärmeanforderung.

### Geändert

- Am Pumpen-/Relaismodul steht der Analog-Sollwert vorn.

## [1.3.0-beta.6] - 2026-08-03

### Neu

- Die Strömung zeigt, wohin die Wärme geht.

### Behoben

- Die Taste wechselte nicht auf „Warmwasser laden abbrechen".

## [1.3.0-beta.5] - 2026-08-03

### Behoben

- „übernommen ✓" blieb für immer stehen.
- Warmwasser laden schaltet vorher den Kreis ein.
- Eine laufende Warmwasserladung lässt sich abbrechen.
- Im Systemstatus heißt der Wert **Brennkammertemperatur** statt „Brennkammer".

### Neu

- Der Puffer sagt, was er tut.

### Geändert

- Die Übersicht kommt in einer aufgeräumten Standardanordnung.

## [1.3.0-beta.4] - 2026-08-03

Die Nummer 1.3.0-beta.3 wurde zurückgezogen: Sie enthielt denselben Stand wie
beta.2, gehörte inhaltlich aber dorthin. Eine bereits veröffentlichte Nummer
ein zweites Mal mit anderem Inhalt zu vergeben, verwirrt HACS und jeden, der
sie schon geholt hat.

### Neu

- Der Mischer zeigt seine Stellung.

### Geändert

- Der Temperaturwert des Pumpen-/Relaismoduls heißt wie beim Hersteller.
- Der Funktionstyp 20 heißt im Quelltext nicht mehr „Zirkulation", sondern
  **ZSP Pumpen-/Relaismodul**.

## [1.3.0-beta.2] - 2026-08-03

### Neu

- Das Schaubild bewegt sich.

### Behoben

- Der Kessel steht wieder mittig über seinem Anschluss.
- Keine Lücke mehr zwischen Leitung und Anlagenteil.
- Der Mischer sieht aus wie ein Ventil.
- Fehlende Messwerte erscheinen nicht mehr als Strich.
- Die Anordnung gilt je Anlage.
- Gleiche Breitenangabe heißt jetzt gleiche Breite.
- Die Breite lässt sich wieder verkleinern.
- Im Systemstatus heißt der Wert wieder **Abgastemperatur** statt „Abgas".
- HeatNexus hat wieder ein Symbol.

### Geändert

- Die Taste *Karten anordnen* steht in der Kopfzeile ganz außen.

## [1.3.0-beta.1] - 2026-08-03

### Neu

- Die Karten lassen sich selbst anordnen.
- Neue Anlagenteile bringen die Anordnung nicht durcheinander.
- Zurück zur Standardanordnung.

### Geändert

- Karten einer Zeile sind jetzt gleich hoch.
- Alle vier Reiter benutzen dasselbe Kartenraster.

## [1.2.0] - 2026-08-02

Erste ausgereifte Fassung der eigenen Oberfläche. Inhaltlich entspricht sie
`1.2.0-beta.5`; die Abschnitte der fünf Vorabversionen darunter führen jede
Änderung einzeln auf.

### Hinzugefügt

- Das Anlagenschaubild ist gezeichnet statt skizziert.
- Auswahl des Wärmeerzeugers je Anlage.
- 21 zusätzliche Datenpunkte.
- Alle Datenpunkte und Auswahlwerte stehen als Dokument bereit.

### Geändert

- Neue Anordnung der Übersicht.
- Die Oberfläche startet in der Ansicht „Alle".

### Behoben

- Die Oberfläche erschien nach einer Aktualisierung erst nach
  `Strg`+`Umschalt`+`R`.
- Die in den Optionen gewählte Außentemperatur überschrieb den Fühler jeder
  Anlage.
- Die Funktionsliste eines Knotens wurde als Zeitprogramm angelegt.
- Die Integration ließ sich zeitweise gar nicht mehr einrichten.
- Mehrere Funktionstypen waren falsch zugeordnet.

## [1.2.0-beta.5] - 2026-08-02

### Behoben

- Die Oberfläche erscheint nach einer Aktualisierung endlich von selbst.
- Keine Benachrichtigung mehr ohne Haken.
- Keine schwarze Lücke mehr in der Übersicht.

### Geändert

- Die Karte *Heizungsübersicht* zeigt Logo und Schriftzug nicht mehr ein
  zweites Mal – beides steht in der Kopfzeile darüber.

## [1.2.0-beta.4] - 2026-08-02

### Behoben

- Die gewählte Außentemperatur überschrieb jede Anlage.

### Geändert

- Die Oberfläche startet in der Ansicht „Alle".
- Neue Anordnung der Übersicht.
- Der Verlauf ist in der Übersicht zugeklappt.
- Der Störungshinweis steht nur noch zweimal statt dreimal.
- Die Namen der Anlagenteile im Schaubild sind größer.

### Hinzugefügt

- 21 Datenpunkte, die die Anlagen liefern, sind nicht mehr auf der Werksebene
  versteckt.

## [1.2.0-beta.3] - 2026-08-02

### Behoben

- Die Funktionsliste eines Knotens wurde als Zeitprogramm angelegt.

## [1.2.0-beta.2] - 2026-08-02

### Behoben

- Die Integration ließ sich nicht mehr einrichten.
- Die Bauteilzeichnungen des Schaubilds wurden beim ersten Aufbau von der
  Platte gelesen – mitten in der Ereignisschleife, was Home Assistant als
  „Detected blocking call to read_text" meldete.

## [1.2.0-beta.1] - 2026-08-02

### Hinzugefügt

- Das Anlagenschaubild ist gezeichnet statt skizziert.
- Auswahl des Wärmeerzeugers je Anlage.
- Ohne Auswahl **erkennt HeatNexus die Art selbst**: zuerst am Brennstoff, den
  die Anlage meldet, sonst am Namen der Funktion.
- Solaranlage und Pumpenmodul haben eigene Zeichnungen.
- Eine **Wärmepumpe** wird jetzt als Wärmeerzeuger gezeichnet und nicht mehr
  als namenloser Kasten.
- Alle Datenpunkte und Auswahlwerte stehen jetzt als Dokument bereit.

### Behoben

- Die Funktionstypen waren an mehreren Stellen falsch zugeordnet.
- Der Diagnose-Export listete unter *Geräte* zwanzigmal dasselbe Gerät statt
  der vorhandenen Anlagenteile.
- Die Gerätesonde (`tools/heatnexus_probe.py`) las Umlaute anders als die
  Integration und zerlegte damit von Hand vergebene Namen.

## [1.1.1] - 2026-08-02

### Behoben

- Die Oberfläche erscheint nach einem Update von selbst.
- Ohne das Neuladen fehlten auch die „?“ – die sind damit erledigt.
- Im Einstellungsmenü hieß der erste Punkt weiter *Allgemein
  (Abfrageintervall)*, obwohl dort längst mehr steht.
- Im Anlagenschaubild verdeckten die Pumpenkreise die Beschriftung darunter.

### Geändert

- Erklärungen nach dem Wortlaut der Anlagendokumentation.
- Das „?“ steht jetzt auch an den Auswahlfeldern – vor allem am Brennstoff,
  dem man die richtige Einstellung nicht ansieht.
- Die Tasten der Kesselkarte stehen nebeneinander.
- Gleichzeitige Anfragen an die Anlage wieder auf drei begrenzt.

## [1.1.0] - 2026-08-02

Die zehn Vorabversionen dieser Fassung sind hier zu einem Eintrag
zusammengefasst.

### Neu

- Die eigene Oberfläche hat Reiter.
- Reiter „Steuerung“.
- Kessel ein- und ausschalten.
- Reinigung, Hauptreinigung und Wartung als eigene Tasten.
- Lagerraum befüllen.
- Erklärungen per „?“.
- Pumpen im Anlagenschaubild.
- Verlauf mit wählbaren Linien.
- Außentemperatur frei wählbar.
- Rückfrage vor Eingriffen.
- Zugang wählbar.
- Abfragestatistik in der Diagnose.

### Geändert

- Messwerte tragen jetzt ihre Größe.
- Nach einem Neustart stehen die Werte sofort da.
- Eine Aktualisierung liest die Anlage nicht mehr komplett neu ein.
- Nicht mehr alles im selben Takt.
- Nach jeder Bedienung wird nachgefasst.
- Mehrere Anlagen werden gleichzeitig verbunden.
- Abgewählte Bedienebenen verschwinden wirklich.
- Der Diagnose-Export enthält keine Adresse und keine Seriennummer mehr.
- Die Benachrichtigung beim Einlesen ist abschaltbar und standardmäßig aus.
- Zeitprogramme: Mehr als sechs Schaltpunkte je Block werden abgelehnt, statt
  von der Anlage stillschweigend gekürzt zu werden.

### Behoben

- Warmwasser wurde angezeigt, wo es keines gibt.
- Der Warmwasserspeicher fehlte im Anlagenschaubild.
- Die Warmwasserladung meldete sich nicht zurück.
- Schreibgeschützte Temperaturen.
- Am Heizkreis stand die Kesseltemperatur.
- Die eigene Oberfläche zeigte nach einer Aktualisierung die alte Fassung.
- Die allgemeinen Einstellungen ließen sich nicht speichern.
- Lange Werte sprengten die Karten, Pumpen überdeckten die Beschriftungen, und
  der Heizkreis stand ohne Warmwasser verloren in der Mitte.
- Eine Warnung im Protokoll über eine abgekündigte Home-Assistant-Funktion.

---

## [1.0.0] - 2026-08-01

Erste öffentliche Fassung.

### Behoben

- Die eigene Oberfläche blieb halb leer.
- Warmwasser wurde nicht erkannt.
- Betriebsart des Heizkreises als Zahl.
- Das Dashboard erschien nur als Fehlermeldung.
- Umlaute in Gerätenamen.
- Abgewählte Bedienebenen löschten Entitäten.
- Ab der siebten Anlage.
- Der gespeicherte Erkennungsstand wird beim Entfernen einer Anlage
  mitgelöscht, statt dauerhaft liegenzubleiben.
- Beim Entladen einer Anlage lief das Einlesen im Hintergrund weiter und
  meldete „Connector is closed".
- Bedienebenen ohne Klartext.
- Eine unvollständige Aktualisierung legte die Integration lahm.
- „Betriebsart: Unbekannt".

### Geändert

- Kennungen hängen nicht mehr an der IP-Adresse.
- Adresse änderbar.
- Entitätsnamen nach Home-Assistant-Art.
- Reihenfolge im Dashboard.
- Das Dashboard baut sich bei jedem Öffnen neu auf und folgt damit einem
  geänderten Umfang ohne Zutun.
- Die Anlage steht jetzt überall dabei.
- Jeder Anlagenteil bekommt ein eigenes Symbol, und Werte ohne Inhalt („Nicht
  verfügbar") erscheinen nicht mehr in der Übersicht.
- Restlaufzeiten (Ascheentleerung, Hauptreinigung, Wartung) werden in die
  Langzeitstatistik aufgenommen; damit ist ihr Verlauf auswertbar.

### Neu

- Begleitung beim ersten Einlesen.
- Werte in der Oberfläche sind anklickbar.
- Eigene Oberfläche.
- Ansicht „Anlage".
- Ansicht „Wartung".
- Ansicht „Auswertung".
- Fünf Automations-Vorlagen.

## [0.1.0] – Erste Veröffentlichung

Erkennung, Anzeige und Bedienung von Windhager-Heizungen über die lokale
Geräte-API. Getestet an PuroWIN mit B-PLMi-Puffer, UML/UMLZ-Heizkreisen und
ZSP-Zirkulation.

### Enthalten

- Automatische Erkennung.
- Umfang wählbar.
- Thermostat je Heizkreis.
- Zeitprogramme.
- Störungen im Klartext.
- Mehrere Anlagen.
- Schneller Start.
- Werkzeug zum Auslesen einer Anlage.

### Bekannte Einschränkungen

- Ohne angeschlossenen Raumfühler regelt die Anlage über die Heizkurve; das
  Thermostat verschiebt dann den Raum-Sollwert befristet.
- In den Betriebsarten Standby und WW-Betrieb heizt der Heizkreis nicht; ein
  Sollwert wird dort mit einer Meldung abgelehnt.
- BioWIN-Anlagen werden über die allgemeine Erkennung eingebunden, sind aber
  noch nicht an echter Hardware geprüft.
