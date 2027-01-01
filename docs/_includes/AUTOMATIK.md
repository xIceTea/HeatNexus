# Automatik

Der Außenfühler hängt meist auf der Nordseite. An einem sonnigen Tag misst er
wenig, während die Räume nach Süden warm werden, und der Heizkreis heizt weiter.
Die Automatik nimmt deshalb Raumfühler aus Home Assistant, die Wetterprognose
und auf Wunsch eine PV-Prognose dazu. Sie greift auf vier Wegen ein:

- **Sonnentag.** Scheint genug Sonne und ist der Raum warm genug, senkt sie den
  Sollwert befristet ab, auf demselben Weg wie Eco in der Steuerung. Die
  Absenkung endet spätestens zwei Stunden vor Sonnenuntergang, oder früher,
  sobald der Raum unter die Rückkehrschwelle fällt. Je kälter es ist, desto
  kleiner fällt sie aus: ab 10 °C gedämpfter Außentemperatur gilt der volle
  Wert, an der Frostgrenze nur 0,5 K. Bleibt der Heizkreis während der Absenkung
  ganz aus und brauchen die Räume Wärme, endet sie, und am selben Tag beginnt
  keine neue.
- **Übergangszeit.** Ist es laut Prognose heute und morgen mild genug, schaltet
  sie den Heizkreis auf nur Warmwasser. Das gilt auch, wenn die gedämpfte
  Außentemperatur um die Hysterese über der Heizgrenze liegt. Die Nacht muss
  ebenfalls mild bleiben, sonst bräuchte der Heizkreis am Morgen wieder Wärme.
  Wird es kühler und kühlen die Räume aus, geht es zurück ins Programm. Fordern
  die Thermostate bei Kälte Wärme an, geschieht das sofort.
- **Heizpause.** An milden Tagen schreibt sie einen befristeten Raumsollwert,
  der unter der Außentemperatur und nicht über dem Wert für den Absenkbetrieb
  liegt. Die Steuerung schaltet den Heizkreis damit ab, allerdings nur, wenn es
  draußen mehr als 1 K wärmer ist als `TA Absenkbetrieb`. Sonst beginnt keine
  Heizpause. Anlass sind mildes Wetter, starke Sonne oder laufende Fremdwärme.
  Kühlen die Räume aus oder sinkt die Außentemperatur knapp unter die
  Heizgrenze, beendet die Automatik die Heizpause. Begann sie bei kühlerem
  Wetter, endet sie 2,5 K unter dem wärmsten Moment der Pause.
- **Abwesenheit und Fenster** sind freiwillig. Sind alle Personen weg, senkt
  sie ab. Ein offenes Fenster setzt die Entscheidungen aus.
  Meldet ein Kontakt länger als 30 Minuten offen, endet „Nur Warmwasser“
  trotzdem, sobald die Räume zu kalt werden.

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
das der Sonnenaufgang. Unter „Einstellungen“ → „Zeitplan“ lässt sich eine feste
Uhrzeit oder „Ohne Sperre“ wählen. Andere Anlässe, etwa eine milde Außentemperatur, gelten zu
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

Unter „Einstellungen“ lässt sich jeder Wert einzeln ändern; eigene Werte gehen der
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
  für das Verlängern eines Sonnentags oder einer Heizpause. Die Rückkehr ins
  Programm und Eingriffe zur Sicherheit schreibt sie ohne Rückfrage.

  Die Empfehlung erscheint im Reiter Automatik und als Sensor. „Übernehmen“
  führt sie aus. „Verwerfen“ lehnt sie ab; derselbe Vorschlag kommt am Tag nicht
  wieder.

  Solange eine Empfehlung offen ist, trägt der Reiter Automatik einen Punkt, und
  in der Seitenleiste von Home Assistant steht eine Benachrichtigung. Sie lässt
  sich in den Einstellungen unter „Manuell mit Empfehlung“ abschalten. Der
  Blueprint „Empfehlung der Automatik melden“ schickt die Empfehlung an ein
  Mobilgerät, mit den Aktionen „Übernehmen“ und „Verwerfen“.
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
  einstellen. Die Rückkehr ins Programm und Schritte der Heizkurve zählen nicht mit.
- Eine Heizpause gilt an der Steuerung höchstens 400 Minuten und lässt sich
  zweimal verlängern. Danach beginnt am selben Tag keine neue. Sagt die Prognose
  einen Kälteeinbruch voraus, ist die Dauer kürzer. Der Heizkreis heizt dann auch
  wieder, wenn Home Assistant inzwischen ausgefallen ist. Mit Hausmodell
  verlängert sie sich auch öfter, bis dessen Vorhersage endet.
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
Versatz, zum Beispiel „Außen −1,4 K“. Mit einem Zähler für den
tatsächlichen PV-Ertrag vergleicht sie ebenso die PV-Prognose mit dem Ertrag
und bildet einen Faktor, etwa „Sonne −12 %“. Das Verfahren entspricht
der Prognoseanpassung von evcc.

- Die Korrektur wirkt nach sieben Tagen mit Daten. Unter „Einstellungen“ →
  „Schutz und Prognose“ lässt sich das Lernfenster auf 3, 7 oder 14 Tage stellen; bei 3 Tagen wirkt sie nach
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

Die Automatik lernt je Heizkreis, wie schnell das Haus ohne Heizen auskühlt, wie
stark die Sonne es erwärmt und wie viel der Vorlauf bewirkt. Mit der
Stundenprognose berechnet sie daraus, wie warm die Räume bis zum Ende der
Komfortzeit bleiben.

**Was sie dafür braucht**

- Räume mit Thermostat oder Temperaturfühler, die das Haus typisch abbilden.
  Keller, Bad oder Wintergarten verfälschen das Mittel.
- Außentemperatur und Vorlauf oder Heizkreispumpe in der Aufzeichnung von Home
  Assistant.
- Mindestens zwölf Stunden ohne Heizen in den letzten zwei Wochen. Heizt der
  Heizkreis fast rund um die Uhr, behält sie die zuletzt gelernte Auskühlzeit.
  Ohne gelernte Auskühlzeit entsteht im Winter noch kein Modell.

Fehlt etwas, nennt die Kachel „Haus“ den Grund. Gelernt wird einmal am Tag kurz
nach Mitternacht. Stunden, in denen ein gewählter Ofen liefert, zählen nicht.
Die Lernstunden liegen in einer eigenen Datei und bleiben erhalten, auch wenn
die Aufzeichnung sie löscht.

**Wann das Modell mitentscheidet**

Zuerst vergleicht die Automatik nur ihre Vorhersage mit dem gemessenen Raum. Das
Modell entscheidet erst mit, wenn es an mindestens 14 Vergleichstagen im Mittel
höchstens 0,5 K daneben lag und deutlich besser war als die Annahme, dass der
Raum gleich bleibt. Bis dahin gelten die Regeln für Sonnentag und Heizpause.

Danach wählt sie die sparsamste Stufe, bei der die Räume warm genug bleiben:
zuerst die Heizpause, dann die Absenkung, sonst das Programm. Schaltet die
Steuerung den Heizkreis für eine Heizpause nicht ab, senkt die Automatik
stattdessen den Raumsollwert. Wie weit ein Raum
unter sein Ziel fallen darf, legt die Ausrichtung fest: Eco 0,5 K, Ausgewogen
0,2 K, Komfort 0 K. Der mittlere Fehler des Modells verkleinert diesen
Spielraum. Unter „Spielraum unter Ziel“ lässt er sich anpassen.

Wird ein Raum kälter als erlaubt oder als vorhergesagt, kehrt der Heizkreis ins
Programm zurück. Ohne Prognose oder Freigabe verlängert die Automatik keine
Stufe. „Hausmodell neu lernen“ in den Einstellungen verwirft das Modell und die
Lernstunden. Dasselbe geschieht, wenn du andere Räume oder ein anderes Wetter
wählst.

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
  abgesenktem Sollwert nur weiter. Unter „Einstellungen“ →
  „Sonnentag“ lässt er sich einschalten.

Die Raum-Kachel zeigt dann die Abweichung der Räume von ihrem Ziel, im Mittel
oder für den kältesten Raum.

## Adaptive Heizkurve

Mit Raumthermostaten lässt sich je Heizkreis die „Adaptive Heizkurve“
einschalten, im Dialog „Einrichtung ändern“ unter Punkt 6. Ab Werk ist sie aus.
Die Automatik liest dann, wie stark jedes Thermostat Wärme anfordert, und
verschiebt den Raumsollwert des Heizkreises in Schritten von 0,5 K:

- **Senken**, solange alle Räume ihr Ziel halten und auch der Raum mit dem
  höchsten Bedarf über zwei Stunden weniger als 60 % anfordert. Höchstens zwei
  Schritte am Tag, höchstens 2 K unter das Programm.
- **Heben**, sobald ein Raum über zwei Stunden mindestens 90 % anfordert und
  unter seinem Ziel bleibt. Danach senkt die Automatik zwei Tage lang nicht
  unter diese Stufe.
- **Zurück auf das Programm**, sobald ein Raum seit einer halben Stunde mehr als
  0,5 K unter seinem Ziel liegt und Wärme anfordert. Bis Mitternacht bleibt die
  Heizkurve dann gesperrt.

**Welche Räume zählen.** Jeder Raum zählt gegen sein eigenes Ziel; ein kühles
Schlafzimmer bremst nicht. Räume mit offenem Fenster und Thermostate, die aus
oder nicht erreichbar sind, zählen nicht. Nach dem Lüften und nach einer
Zielerhöhung wartet die Automatik zwei Stunden mit dem Senken. Haben nicht alle
Räume ein Thermostat in der Liste, oder ist es nur eines, senkt sie höchstens
um 1 K. Das gilt auch in der ersten Woche.

**Räume mit Ofen.** Ein gewählter Ofen (siehe Fremdwärme) wärmt nur seinen Raum,
die übrigen brauchen deshalb nicht weniger. Gib dem Ofen in Home Assistant
denselben Bereich wie dem Thermostat seines Raums. Dann lässt die Automatik
diesen Raum außen vor, solange der Ofen liefert und nachwärmt, höchstens zwölf
Stunden.

Hatte der Ofenraum in den letzten 24 Stunden den höchsten Bedarf oder bleibt
weniger als die Hälfte der Räume übrig, senkt sie nicht. Ohne Bereich gelten alle
Räume als Ofenräume, und sie senkt nicht, solange der Ofen liefert und nachwärmt.

**Was geschrieben wird.** Jede Vorgabe gilt höchstens drei Stunden und nie über
den nächsten Schaltpunkt des Zeitprogramms hinaus. Fällt Home Assistant aus,
kehrt die Steuerung also von selbst zur Heizkurve zurück. Im Absenkbetrieb
schreibt die Automatik nichts, und jeder andere Eingriff geht vor.

**Der Start.** Beim Einschalten spielt die Automatik die sieben Tage davor aus
dem Rekorder nach; das Protokoll zeigt diese Schritte als vorberechnet. Für
jeden fehlenden Tag beobachtet sie einen Tag lang. Danach schreibt sie im Modus
„Automatisch“, außer in einer Rechenwoche der Messung.

Die Kachel „Adaptive Heizkurve“ zeigt die Verschiebung und den Raum mit dem
höchsten Bedarf. Fordert ein Raum voll an und wird nicht warm, prüfe Heizkörper
und Ventil. Ist ein Raum kalt und fordert nichts an, prüfe das Thermostat.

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
- Hat eine gewählte Quelle die Absenkung ausgelöst und liefert vier Stunden danach
  keine mehr Wärme, beendet die Automatik die Absenkung.
- Die Sonnen-Kachel nennt, ob eine Quelle liefert oder wie lange heute schon.
  Im Stundenraster tragen diese Stunden oben einen Strich.

Die Auswahl zeigt zu jedem Fühler den aktuellen Wert. Ein ausgefallener Fühler
meldet in Home Assistant oft weiter seinen letzten Wert. Zeigt ein Raumfühler
über Stunden denselben Wert, gilt er als veraltet und zählt nicht zum Raumwert;
die Raum-Kachel nennt ihn dann ausdrücklich.

## Wirkung messen

Ob die Automatik dem Kessel Starts erspart, zeigt erst ein Vergleich. Den
Schalter „Wirkung messen“ findest du in den Einstellungen des Reiters Automatik
unter „Wirkung“. Er wirkt nur im Modus „Automatisch“. Die Automatik greift dann
eine Woche lang ein und rechnet in der nächsten nur, im Wechsel nach dem
Kalender. Zu Beginn einer Rechenwoche nimmt sie laufende Eingriffe zurück.
Eingriffe zur Sicherheit schreibt sie auch dann.

Die Kachel „Wirkung der Automatik“ in der Auswertung vergleicht die
Brennerstarts je Gradtag beider Arten von Wochen. Kennt jede Woche ihren
PV-Ertrag, ist er herausgerechnet. Eine Woche zählt mit mindestens fünf
Heiztagen. Ein Ergebnis erscheint, wenn der Unterschied größer ist als die übliche
Schwankung (95-%-Spanne). Weil die Kachel jede Woche neu rechnet, kann ein
frühes Ergebnis trotzdem Zufall sein. Ab vier Wochen je Art gilt es als
belastbar. Heizt ein Ofen, Solar oder ein zweiter Kessel mit, verfälscht das den
Vergleich.

Das Fenster der Kachel zeigt außerdem die letzten vier Wochen mit ihren
Eingriffen, wie weit die Räume unter ihrem Ziel lagen und, sobald gesichert, die
Laufzeit je Gradtag. Als Sensor heißt der Kennwert „Auswertung Starts mit
Automatik“, die Grenzen der Spanne stehen als Attribute daran.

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
  **Heizgrenze** (die der Steuerung samt Ausrichtung), **Abstand zum Raumziel**,
  **Sonnenquote heute**,
- **Eingriffe heute** mit dem Budget als Attribut, **Letzter Eingriff** mit
  dem Grund, **Frühester Beginn**,
- **Störung**: an, solange die Steuerung Eingriffe ablehnt oder die
  Sicherheitsregel greift.

Damit lässt sich die Automatik auch in Automationen und Dashboards verwenden.
Der Diagnose-Export der Integration enthält je Automatik Einstellungen,
wirksame Werte, die letzte Lage, das Protokoll, den Regellauf und den Verlauf
des Tages.
