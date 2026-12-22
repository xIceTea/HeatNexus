# Automatik

Der Außenfühler der Anlage hängt meist auf der Nordseite. An einem sonnigen
Tag in der Übergangszeit misst er wenig, während die Räume nach Süden warm
werden – und der Heizkreis heizt weiter. Die Automatik nimmt dafür
Temperaturfühler aus Home Assistant, die Wetterprognose und auf Wunsch eine
PV-Prognose dazu. Sie regelt nicht selbst, sondern verschiebt, was die Anlage
ohnehin tut:

- **Sonnentag.** Ab dem frühesten Beginn prüft sie die Sonnenquote des Tages. Ist
  sie hoch genug und der Raum warm genug, senkt sie den Sollwert befristet ab,
  auf demselben Weg wie Eco in der Steuerung. Die Absenkung endet an der Anlage
  von selbst, spätestens zwei Stunden vor Sonnenuntergang. Fällt der Raum unter
  die Rückkehrschwelle, beendet die Automatik sie vorher. Je kälter es ist, desto
  kleiner fällt die Absenkung aus. Ab 10 °C gedämpfter Außentemperatur gilt der
  volle Wert, an der Frostgrenze nur 0,5 K.
- **Übergangszeit.** Sagt die Prognose für heute und morgen im Mittel
  mindestens die Heizgrenze voraus, oder liegt die gedämpfte Außentemperatur
  um die Hysterese darüber, schaltet sie den Heizkreis auf nur Warmwasser.
  Voraussetzung ist eine milde Nacht: Weder die aktuelle Außentemperatur noch
  die Stundenprognose bis 9 Uhr am nächsten Morgen darf unter die
  Einschaltschwelle fallen. Sonst bräuchte der Heizkreis am Morgen wieder Wärme.
  Zurück geht es, wenn es kühler wird und die Räume auskühlen. Eine Hysterese
  und eine Mindestdauer verhindern häufiges Umschalten. Liegt die aktuelle
  Außentemperatur unter der Einschaltschwelle der Steuerung und fordern die
  Thermostate Wärme an, geht der Heizkreis sofort zurück ins Programm.
- **Heizpause.** An milden Tagen schreibt die Automatik einen befristeten
  Raumsollwert knapp unter die Außentemperatur der Steuerung. Die Steuerung
  schaltet den Heizkreis damit ab und nimmt ihn bei Kälte wieder in Betrieb.
  Auslöser sind eine gedämpfte Außentemperatur über der Heizgrenze, ein
  Tagesmittel ab der Heizgrenze, eine Prognose, nach der die Steuerung in den
  nächsten zwei Stunden selbst abschaltet, starke Sonne oder laufende
  Fremdwärme. Die Vorgabe läuft ab. Die Automatik erneuert sie nur,
  solange die Pause passt.
- **Abwesenheit und Fenster** sind freiwillig. Sind alle Personen weg, senkt
  sie ab. Ein offenes Fenster setzt die Entscheidungen aus.

## Takt und Ruhe

Die Automatik prüft alle fünf Minuten. Ein Eingriff beginnt erst, wenn mehrere
Prüfungen in Folge dasselbe ergeben. Er endet ebenso erst nach mehreren gleichen
Prüfungen. Nach jedem Wechsel bleibt der neue Zustand eine Mindestzeit bestehen.
Kalte Räume, fordernde Thermostate und die Sicherheitsregel wirken sofort.

| Profil | Beginn nach | Ende nach | Halten |
|---|---|---|---|
| Schnell | 2 Prüfungen | 4 Prüfungen | 30 min |
| Standard | 3 Prüfungen | 6 Prüfungen | 60 min |
| Träge | 4 Prüfungen | 8 Prüfungen | 90 min |

Die Sonne löst einen Eingriff erst ab dem **frühesten Beginn** aus. Ab Werk ist
das der Sonnenaufgang. Unter „Erweitert“ lässt sich eine feste Uhrzeit oder
„Ohne Sperre“ wählen. Andere Anlässe, etwa eine milde Außentemperatur, gelten zu
jeder Zeit.

Zwischen zwei Einträgen im **Protokoll** steht eine aufklappbare Zeile mit den
Läufen der Regel. Sie zeigt jede Prüfung, bei der sich etwas ändert: die
Bedingungen mit Wert und Haken, den Zählerstand und das Ergebnis. Die Läufe der
letzten 24 Stunden liegen im Speicher; nach einem Neustart beginnen sie leer.
Unter der Begründung des Heizkreises stehen die Bedingungen, die gerade
entscheiden. Bei einem Eingriff ist das der Anlass, der ihn auslöste, und
die Bedingungen, die ihn zulassen.

## Die Heizgrenze der Steuerung

Die Automatik führt keine eigene Heizgrenze. Sie liest `TA Heizbetrieb` der
Steuerung und richtet sich danach, an jedem Heizkreis und mit jedem Kessel.
Die Steuerung selbst schaltet nach der aktuellen Außentemperatur; die
Automatik schaltet nach Prognose und gedämpfter Außentemperatur und ist damit
vorausschauend. Liefert ein Heizkreis die Heizgrenze nicht, rechnet sie mit
17 °C und sagt das in der Außen-Kachel.

Unter den Kacheln stehen die **Heizgrenzen der Steuerung** für Heiz- und
Absenkbetrieb. Sie lassen sich dort ändern; das ist eine Einstellung von Hand,
kein Eingriff der Automatik, und zählt nicht zum Budget.

## Einrichten

Eingerichtet wird im Reiter **Automatik** je Heizkreis: Heizflächen, Räume,
Wetter und optional PV-Prognose, Personen und Fenster. Die Art der Heizflächen
wählt eines von drei Profilen – Schnell für Heizkörper, Standard für gemischt,
Träge für Fußboden- und Wandheizung. Die **Ausrichtung** verschiebt diese Werte
und legt fest, wie weit die Automatik von der Heizgrenze der Steuerung abweicht:

- **Eco** greift früher und kräftiger ein: 2 K unter der Heizgrenze der
  Steuerung, Sonnentag ab
  15 % weniger Sonnenquote, 0,5 K mehr Absenkung, „sehr sonnig“ schon ab 0,5 K
  über Ziel, Räume nach einer Stunde ohne Wärmeanforderung ruhig.
- **Ausgewogen** nimmt die Werte der Heizflächen unverändert.
- **Komfort** greift später und sanfter ein: 1 K über der Heizgrenze der
  Steuerung, Sonnentag
  erst ab 10 % mehr Sonnenquote, 0,5 K weniger Absenkung, kein „sehr sonnig“,
  Räume erst nach drei Stunden ruhig.

Unter „Erweitert“ lässt sich jeder Wert einzeln ändern; eigene Werte gehen der
Ausrichtung vor. Ein Wechsel von Profil, Ausrichtung oder Heizflächen ändert nur
Werte ohne eigene Vorgabe. „Profilwerte wiederherstellen“ nimmt alle eigenen
Werte zurück.

## Modus und Grenzen

Der Modus bestimmt, was die Automatik mit ihrer Entscheidung tut:

- **Aus** schaltet die Automatik ab. Der zuletzt gewählte Modus bleibt
  gespeichert.
- **Beobachten** ist die Voreinstellung. Die Automatik schreibt nichts an die
  Steuerung, und das Protokoll zeigt, was sie getan hätte.
- Im Modus **Manuell mit Empfehlung** schreibt die Automatik nur, was nicht
  weniger heizt. Eingriffe, die weniger heizen, schlägt sie vor; das gilt auch
  für das Verlängern eines Sonnentags oder einer Heizpause. Die Empfehlung
  erscheint im Reiter Automatik und als Sensor, und erst „Übernehmen“ führt sie
  aus. „Verwerfen“ lehnt sie ab; derselbe Vorschlag kommt am Tag nicht wieder.
  Die Rückkehr ins Programm und Eingriffe zur Sicherheit schreibt die Automatik
  ohne Rückfrage. Der Blueprint „Empfehlung der Automatik melden“ schickt die
  Empfehlung an ein Mobilgerät, mit den Aktionen „Übernehmen“ und „Verwerfen“.
  Solange eine Empfehlung offen ist, trägt der Reiter Automatik einen Punkt,
  und in der Seitenleiste von Home Assistant steht eine Benachrichtigung. Die
  Benachrichtigung lässt sich in den Einstellungen unter „Manuell mit
  Empfehlung“ abschalten.
- **Automatisch** schreibt jede Entscheidung selbst.

Ein Wechsel weg von „Automatisch“ nimmt laufende Eingriffe der Automatik
zurück, und die Regel rechnet sofort neu. Eine Empfehlung oder ein
vorgemerkter Eingriff folgt nach den nötigen Prüfungen.

Weitere Regeln:

- Eine Bedienung von Hand hat Vorrang und pausiert die Automatik bis 05:00 am
  nächsten Morgen.
- Fährt die Steuerung ein eigenes Programm – Urlaub, Estrich, Hand-, Test- oder
  Kaminkehrerbetrieb –, greift die Automatik nicht ein.
- Höchstens vier Eingriffe am Tag gehen an die Steuerung; die Zahl lässt sich
  einstellen.
- Unter 16 °C im Raum nimmt sie jeden eigenen Eingriff sofort zurück. Unter
  3 °C außen schaltet sie „Nur Warmwasser“ sofort zurück. Den Frostschutz der
  Anlage ersetzt sie nicht.
- Ohne Pufferspeicher wartet die Automatik mit „Nur Warmwasser“, Heizpause und
  starker Absenkung, bis der Brennerlauf zu Ende ist.
- Wird die Automatik ausgeschaltet, nimmt sie ihre eigenen Eingriffe zurück.
- „Nur Warmwasser“ stellt die Betriebswahl des Heizkreises auf WW-Betrieb. Diese
  Einstellung bleibt an der Steuerung stehen, bis jemand sie ändert. Fällt Home
  Assistant aus, während „Nur Warmwasser“ gilt, bleibt der Heizkreis im
  WW-Betrieb, auch wenn es kälter wird. Bei einem längeren Ausfall lässt sich
  die Betriebswahl am Bediengerät auf das gewohnte Programm zurückstellen, meist
  Programm 1. Sobald Home Assistant wieder läuft, entscheidet die Automatik
  wieder selbst.

## Wenn die Wettervorhersage fehlt

Die Automatik merkt sich die letzte Vorhersage, auch über einen Neustart hinweg,
und rechnet bis zu sechs Stunden damit weiter. Liefert die Wetter-Entität nichts,
fragt sie alle zwei Minuten neu nach.

Ist die Vorhersage älter, steht die Automatik auf **Keine Daten** und beginnt
keinen neuen Eingriff. Ein laufender Eingriff endet weiter, wenn die Messwerte es
verlangen, etwa bei kalten Räumen oder zum Sonnenuntergang. Nur Warmwasser endet
spätestens nach zwei Stunden. Drei Stunden nach dem Ablauf erscheint eine
Reparaturmeldung.

## Prognose an den Standort anpassen

Die Wetterprognose gilt für den Ort, nicht für den Fühler an der Nordwand. Die
Automatik vergleicht deshalb jede Stunde, was die Prognose vorhergesagt hat,
mit dem Messwert des Außenfühlers. Aus der Abweichung je Tageszeit wird ein
Versatz, zum Beispiel „Außen angepasst −1,4 K“. Mit einem Zähler für den
tatsächlichen PV-Ertrag vergleicht sie ebenso die PV-Prognose mit dem Ertrag
und bildet einen Faktor, etwa „Sonne angepasst −12 %“. Das Verfahren entspricht
der Prognoseanpassung von evcc.

- Die Korrektur wirkt nach sieben Tagen mit Daten. Unter „Erweitert“ lässt sich
  das Lernfenster auf 3, 7 oder 14 Tage stellen; bei 3 Tagen wirkt sie nach
  drei Tagen.
- Der Schalter **Prognose anpassen** schaltet die Korrektur für Anzeige und
  Entscheidung ab. Gelernt wird weiter.
- Als PV-Prognose dient immer der Ertrag des ganzen Tages. Ein Wert für den
  Rest des Tages schrumpft im Lauf des Tages und wird nicht angeboten.

## Heute, morgen, übermorgen

Das Stundenraster zeigt je Stunde von 06 bis 22 Uhr das Wetter, die angepasste
Außentemperatur, was die Automatik in dieser Stunde tut, und den Raum gegen das
Soll. Darunter zeigt ein Diagramm die Sonne, die Außentemperatur gemessen und
laut Prognose, die gedämpfte Außentemperatur und die Heizgrenze. Die schon
vergangenen Stunden von heute liest die Automatik beim Start aus der
Aufzeichnung von Home Assistant nach.

Für morgen und übermorgen rechnet sie mit derselben Regel vor, was sie
voraussichtlich tun wird. Dabei nimmt sie an, dass die Räume ihr Ziel halten.

## Vorausschau

Die Automatik lernt je Heizkreis, wie schnell das Haus ohne Heizen auskühlt und
wie stark die Sonne es erwärmt. Grundlage sind die Stunden der letzten zwei
Wochen, in denen der Heizkreis nicht geheizt hat, aus der Aufzeichnung von Home
Assistant. Aus den Heizstunden lernt sie zusätzlich, wie viel der Vorlauf
bewirkt. Mit der Stundenprognose rechnet sie daraus den Raumverlauf bis zum
Horizont. Der Horizont ist das Ende der Komfortzeit laut Zeitprogramm des
Heizkreises.

Für das Lernen braucht sie:

- Räume mit Thermostat oder Temperaturfühler. Thermostate sind nicht nötig.
  Die Räume sollen das Haus typisch abbilden; Keller, Bad oder Wintergarten
  verfälschen das Mittel.
- Die Außentemperatur und den Vorlauf oder die Heizkreispumpe der Steuerung in
  der Aufzeichnung.

Für die Auskühlzeit braucht sie mindestens zwölf Stunden ohne Heizen in den
zwei Wochen. Heizt der Heizkreis fast rund um die Uhr, etwa im Winter, behält
sie die zuletzt gelernte Auskühlzeit und lernt nur die Heizwirkung nach. Ohne
gelernte Auskühlzeit entsteht dann noch kein Modell. Neue Vergleichstage kommen
erst mit Stunden ohne Heizen dazu. Fehlt etwas, nennt die Kachel „Haus“ den
Grund.

Gelernt wird einmal am Tag kurz nach Mitternacht. Ein Neustart von Home
Assistant lernt nur, wenn an diesem Tag noch kein Modell entstanden ist. Die
Automatik legt die Lernstunden in einer eigenen Datei ab. So bleiben auch Tage
im Lernfenster, die die Aufzeichnung schon gelöscht hat. Fehlen der
Aufzeichnung Stunden eines Tages, gilt der vollständige Tag aus der Ablage.
Stunden, in denen ein gewählter Ofen liefert, zählen nicht zum Lernen: Seine
Wärme erreicht den Raum, ohne dass der Vorlauf des Heizkreises sie zeigt.
Eine neue Auskühlzeit gilt erst, wenn die bisherige die neuen Stunden um mehr
als 10 % schlechter trifft. Der Fehler ändert sich über die Auskühlzeit nur wenig; ohne diese
Schwelle wechselt sie mit jedem Lernlauf.

Zuerst beobachtet sie nur. Sie vergleicht ihre Vorhersage für die Stunden ohne
Heizen mit dem gemessenen Raum und mit der Annahme, dass der Raum gleich bleibt.
Beim ersten Lernen rechnet sie die vergangenen Tage nach: Jeder Tag zählt gegen
ein Modell aus den Tagen davor. Das Hausmodell entscheidet erst mit, wenn es an
mindestens 14 Vergleichstagen im Mittel höchstens 0,5 K daneben lag. Sein
Fehler darf dabei höchstens 80 % des Fehlers ohne Modell betragen. Bis dahin
gelten die bisherigen Regeln für Sonnentag und Heizpause. Die Kachel „Haus“ im
Reiter Automatik zeigt den Stand, der Tagesverlauf die vorhergesagte Raumkurve.

Ist das Modell freigegeben, wählt die Automatik die tiefste Stufe, bei der die
Räume bis zum Horizont nicht unter die Grenze fallen: zuerst die Heizpause,
dann die Absenkung, sonst das Programm. Die Grenze ist das Raumziel abzüglich
des Spielraums. Der mittlere Fehler des Modells hebt sie an. Den Spielraum legt
die Ausrichtung fest: Eco 0,5 K, Ausgewogen 0,2 K, Komfort 0 K. Unter
„Spielraum unter Ziel“ lässt er sich anpassen.

Fällt der Raum unter die Grenze oder deutlich unter die Vorhersage, kehrt der
Heizkreis ins Programm zurück. Fehlt die Prognose oder verliert das Modell die
Freigabe, verlängert die Automatik keine Stufe. Sie prüft die Räume dann wie
bei der bisherigen Heizpause. „Hausmodell neu lernen“ in den Einstellungen
verwirft das Modell und die abgelegten Stunden und lernt aus der Aufzeichnung
neu. Dasselbe geschieht, wenn in der Einrichtung andere Räume oder ein anderes
Wetter gewählt werden.

## Räume und ihr Ziel

Ohne Raumfühler am Heizkreis regelt die Steuerung nur nach der
Außentemperatur. Der Raumsollwert verschiebt dann nur die Heizkurve und sagt
nichts darüber, wie warm ein Raum sein soll. Die Automatik vergleicht deshalb
jeden Raum mit seinem eigenen Ziel:

- **Thermostate** wie tado lassen sich direkt als Raum wählen. Sie liefern Ist,
  Ziel und ob sie gerade heizen. Senkt ein Thermostat nachts ab, sinkt das Ziel
  mit.
- Ein ausgeschaltetes Thermostat, etwa beim Lüften oder im Sommer, zählt als
  Raum ohne Bedarf: Es fordert keine Wärme an und geht nicht in die Abweichung
  ein. Sein Ist-Wert zählt weiter für die Sicherheit unter 16 °C. Ein nicht
  erreichbares Thermostat zählt gar nicht.
- Für reine **Temperaturfühler** gilt die Wunschtemperatur aus der Einrichtung.
  Bleibt das Feld leer, gilt der Raumsollwert des Heizkreises. Das passt nur,
  wenn der Heizkreis selbst einen Raumfühler hat.
- **Nur Warmwasser** setzt mit Thermostaten zusätzlich voraus, dass seit zwei
  Stunden kein Raum Wärme angefordert hat.
- Mit Thermostaten ist der **Sonnentag** ab Werk aus. Die Thermostate öffnen bei
  abgesenktem Sollwert nur weiter. Unter „Erweitert“ lässt er sich einschalten.

Die Raum-Kachel zeigt dann die Abweichung der Räume von ihrem Ziel, im Mittel
oder für den kältesten Raum.

## Adaptive Heizkurve

Mit Raumthermostaten lässt sich je Heizkreis die Option „Adaptive Heizkurve“
einschalten, im Dialog „Einrichtung ändern“ unter Punkt 6. Ab Werk ist sie aus.
Die Automatik liest dann, wie stark jedes Thermostat Wärme anfordert, und
verschiebt den Raumsollwert des Heizkreises in Schritten von 0,5 K:

- **Senken**, solange alle gewählten Räume ihr Ziel halten und auch der Raum mit
  dem höchsten Bedarf über zwei Stunden weniger als 60 % anfordert. Höchstens
  zwei Schritte am Tag, höchstens 2 K unter das Programm.
- **Heben**, sobald ein Raum über zwei Stunden mindestens 90 % anfordert und
  unter seinem Ziel bleibt. Nach einem Heben senkt die Automatik zwei Tage lang
  nicht unter diese Stufe.
- **Zurück auf das Programm**, sobald ein Raum seit einer halben Stunde mehr als
  0,5 K unter seinem Ziel liegt und Wärme anfordert. Bis Mitternacht bleibt die
  Heizkurve dann gesperrt.

Jeder Raum zählt gegen sein eigenes Ziel; ein kühles Schlafzimmer bremst nicht.
Ein Raum mit offenem Fenster, ein ausgeschaltetes oder nicht erreichbares
Thermostat zählen nicht. Nach einer Zielerhöhung und nach dem Lüften heizt ein
Raum zwei Stunden auf; in dieser Zeit senkt die Automatik nicht.

Ein gewählter Ofen (siehe Fremdwärme) wärmt nur seinen Raum, die übrigen Räume
am Heizkreis brauchen deshalb nicht weniger. Ein Raum im Bereich des Ofens gilt
als Ofenraum, solange der Ofen liefert. Ein Kachelofen wärmt nach dem Abschalten
weiter; der Raum bleibt deshalb Ofenraum, bis er wieder Wärme anfordert,
höchstens zwölf Stunden. Die Automatik senkt nicht, wenn ein Ofenraum in den
letzten 24 Stunden den höchsten Bedarf hatte oder wenn ohne die Ofenräume
weniger als die Hälfte aller Räume zählt. Dafür braucht der Ofen in Home
Assistant denselben Bereich wie das Thermostat seines Raums; der Bereich kann an
der Entität oder an ihrem Gerät stehen. Hat der Ofen keinen Bereich, gelten alle
Räume als Ofenräume, und die Automatik senkt nicht, solange er liefert und
nachwärmt.

Geschrieben wird eine befristete Vorgabe wie beim Sonnentag, höchstens drei
Stunden lang und nie über den nächsten Schaltpunkt des Zeitprogramms hinaus.
Fällt Home Assistant aus, kehrt die Steuerung danach von selbst zur Heizkurve
zurück. Jeder andere Eingriff der Automatik geht vor. Wird nur Warmwasser bald
möglich, oder geht die Heizkurve wegen eines kalten Raums auf null, beendet die
Automatik ihre Vorgabe sofort. Im Absenkbetrieb des Programms schreibt sie
nichts. Beim Einschalten spielt die Automatik die sieben Tage davor aus dem
Rekorder nach. Sie rechnet dabei nach denselben Regeln, und das Protokoll zeigt
jeden Schritt als nachgespielt. Für jeden Tag, der im Rekorder fehlt, rechnet
sie danach einen Tag lang nur. Dann schreibt sie im Modus „Automatisch“, außer
in einer Woche der Messung, in der sie nur rechnet. Haben nicht alle Räume des
Heizkreises ein Thermostat in der Liste, oder ist es nur eines, senkt sie
höchstens um 1 K. Das gilt auch, bis sie zum ersten Mal schreibt, und eine
Woche danach.

Die Kachel „Adaptive Heizkurve“ zeigt die Verschiebung, den Raum mit dem
höchsten Bedarf und Hinweise: Ein Raum, der voll anfordert und nicht warm wird,
braucht einen Blick auf Heizkörper oder Ventil. Ein Raum, der kalt ist und
nichts anfordert, braucht einen Blick auf das Thermostat.

## Fremdwärme

Fremdwärme ist Wärme, die nicht vom Kessel kommt: eine Solaranlage, ein Heizstab
am PV-Überschuss oder ein Kachel-, Kamin- oder Scheitholzofen im Wohnraum. In der
Einrichtung lassen sich dafür Wärmequellen von HeatNexus wählen; ab Werk ist
keine gewählt. Die Automatik sperrt dabei nichts und schaltet keinen Kessel.
Liefert eine Quelle, nutzt sie die Wege von Sonnentag, Heizpause und nur
Warmwasser:

- Liefert eine gewählte Quelle, gilt der Tag als Sonnentag, auch wenn die
  Prognose vorsichtiger ist. Der früheste Beginn gilt dafür nicht. Die übrigen
  Bedingungen des Sonnentags bleiben: Er muss eingeschaltet sein, die gedämpfte
  Außentemperatur darf nicht unter „Sonnentag ohne Hausmodell ab“ liegen, und
  bis Sonnenuntergang müssen noch drei Stunden bleiben.
- Liefert eine Quelle seit einer Stunde, ist an milden Tagen eine Heizpause
  möglich.
- Hat eine Quelle an zwei der letzten drei Tage geliefert, genügt für nur
  Warmwasser eine Prognose 1 K unter der Heizgrenze.
- Beginnt eine gewählte Quelle zu liefern, prüft die Automatik sofort, statt
  bis zur nächsten Prüfung im Takt zu warten.
- Hat vier Stunden nach Beginn einer Absenkung keine gewählte Quelle Wärme
  geliefert, beendet die Automatik die Absenkung.
- Die Sonnen-Kachel nennt, ob eine Quelle liefert oder wie lange heute schon.
  Im Stundenraster tragen diese Stunden oben einen Strich.

Die Auswahl zeigt zu jedem Fühler den aktuellen Wert. Ein ausgefallener Fühler
meldet in Home Assistant oft weiter seinen letzten Wert. Zeigt ein Raumfühler
über Stunden denselben Wert, gilt er als veraltet und zählt nicht zum Raumwert;
die Raum-Kachel nennt ihn dann ausdrücklich.

## Wirkung messen

Ob die Automatik dem Kessel Starts erspart, zeigt erst ein Vergleich. Dafür
gibt es in den Einstellungen des Reiters Automatik unter „Wirkung“ den Schalter
„Wirkung messen“. Er wirkt nur im Modus „Automatisch“. Die Wochen wechseln dann
nach dem Kalender ab: In einer Woche schreibt die Automatik, in der nächsten
rechnet sie nur und schreibt nichts. Zu Beginn einer solchen Rechenwoche nimmt
sie ihre laufenden Eingriffe zurück. Eingriffe zur Sicherheit und die Rücknahme
schreibt sie auch dann.

Die Auswertung vergleicht beide Arten von Wochen in der Kachel „Wirkung der
Automatik“. Eine Woche zählt erst mit mindestens fünf Heiztagen. Verglichen
werden die Brennerstarts je Gradtag, wo jede Woche einen PV-Ertrag kennt,
bereinigt um diesen Ertrag. Die Kachel nennt den Unterschied in Prozent der
Rechenwochen und dazu die Spanne mit 95 % Sicherheit. Ein Wert erscheint erst,
wenn die Spanne die Null ausschließt; bis dahin sammelt die Kachel Wochen. Ab
vier Wochen je Art gilt das Ergebnis als belastbar. Im Fenster der Kachel
stehen außerdem die letzten vier Wochen mit ihren Eingriffen, die Kelvinstunden
unter dem Raumziel je Art der Woche und, sobald auch ihre Spanne die Null
ausschließt, die Laufzeit je Gradtag. Als Sensor
heißt der Kennwert „Auswertung Starts mit Automatik“; die Grenzen der Spanne
stehen als Attribute daran.

## Geräte und Sensoren

Mit der ersten Automatik entsteht das Gerät **HeatNexus Automatik**. Es
bündelt alle Automatiken des Eintrags:

- **Status**: aus, beobachten, aktiv, Eingriff aktiv, pausiert oder Störung,
  der schwerste Zustand aller Heizkreise; je Heizkreis als Attribut,
- **Automatiken**, **Eingriffe heute**, **Letzter Eingriff** mit Grund und
  Heizkreis, **Frühester Beginn**,
- **Störung** und **Wetterprognose** (an, solange jede Automatik eine
  Prognose hat, die jünger als sechs Stunden ist).

Darunter steht je Heizkreis das Gerät **Automatik <Heizkreis>**. Es führt:

- die Auswahl **Automatik-Modus** mit „Aus“ und den drei Modi sowie die
  Auswahl **Automatik-Ausrichtung**,
- den Sensor **Automatik-Zustand** mit der Begründung als Attribut,
- den Sensor **Empfehlung** und die Tasten **Empfehlung übernehmen** und
  **Empfehlung verwerfen**,
- die Werte, mit denen sie rechnet: **Gedämpfte Außentemperatur**,
  **Heizgrenze** (die der Steuerung samt Ausrichtung), **Räume zum Ziel**,
  **Sonnenquote heute**,
- **Eingriffe heute** mit dem Budget als Attribut, **Letzter Eingriff** mit
  dem Grund, **Frühester Beginn**,
- **Störung**: an, solange die Steuerung Eingriffe ablehnt oder die
  Sicherheitsregel greift.

Damit lässt sich die Automatik auch in Automationen und Dashboards verwenden.
Der Diagnose-Export der Integration enthält je Automatik Einstellungen,
wirksame Werte, die letzte Lage, das Protokoll, den Regellauf und den Verlauf
des Tages.
