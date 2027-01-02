# Regelung

So rechnet die Steuerung, und das bewirken die wichtigsten Einstellungen.

Alle Zahlen sind Werkseinstellungen. Den Wert deiner Anlage zeigt HeatNexus als
Entität; die Adresse steht jeweils dabei.

## Der Sollwert wird aus dem Bedarf berechnet

Für den Pufferspeicher ist keine feste Temperatur eingestellt. Die Regelung
berechnet seinen Sollwert aus dem aktuellen Bedarf, meist aus dem Warmwasserkreis
oder einem Heizkreis. Auf diesen Bedarf kommen zwei Aufschläge:

```
Warmwasser-Sollwert                50 °C
+ WW-Überhöhung        16/5/1     +10 K
= Puffer-Sollwert      16/1/15     60 °C

+ Hysterese            16/9/35     +16 K
= Kessel-Sollwert      14/1/7      76 °C
```

Der erste Aufschlag hält den Puffer wärmer als das Warmwasser. Ohne ihn ließe
sich der Boiler nicht aufheizen. Der zweite hebt die Kesseltemperatur darüber
hinaus an, damit nicht bei jeder kleinen Abweichung nachgeheizt werden muss.

**Ohne Bedarf beträgt der Puffer-Sollwert 0.** Dann findet keine Ladung statt,
unabhängig von der Speichertemperatur. Das ist der häufigste Grund für die
Frage, warum die Anlage nicht anspringt.

## Wann geladen wird

Die Ladung beginnt nicht beim Sollwert, sondern eine halbe Hysterese darunter:

```
Puffer-Sollwert  60 °C
− Hysterese/2    − 8 K
= Einschaltpunkt 52 °C   am oberen Fühler (TPE)
```

Sinkt der obere Fühler unter diesen Wert, wird Wärme angefordert. Der untere
Fühler (TPA) hat auf den Beginn der Ladung keinen Einfluss.

HeatNexus legt beide Größen als eigene Werte an: **Einschaltpunkt** ist die
Temperatur aus der Rechnung oben, **Einschaltpunkt Delta** der Abstand des
Fühlers dahin in Kelvin. Nutze das Delta für Automationen, etwa um zwei Kelvin vor
der Anforderung zu reagieren.

## Wann die Ladung endet

Die Ladung endet, sobald der Bedarf gedeckt ist, auch wenn der Puffer noch nicht voll ist.

Erreicht das Warmwasser seine Solltemperatur, sinkt der Puffer-Sollwert auf 0
und die Ladung endet. Im unteren Speicherbereich kann es dann noch kalt sein.

**Im Automatikbetrieb wird der Puffer nie durchgeladen.** Die Regelung richtet sich
nur nach dem aktuellen Bedarf, ein Vorratsziel gibt es nicht.

## Wann der Brenner startet

Der Brenner startet, sobald die Kesseltemperatur unter den Sollwert minus
Hysterese sinkt:

```
Kessel-Sollwert                 76 °C
+ Hysterese Brenner EIN  9/21   − 5 K
= Brenner startet bei           71 °C
```

An der Steuerung steht diese Hysterese als negativer Wert.

Zwei Werte begrenzen das Ergebnis nach oben:

| Adresse | Bedeutung | ab Werk an der PuroWIN | ab Werk an der BioWIN |
|---|---|---|---|
| `12/39` | Maximalwert der Solltemperatur | 80 °C | 75 °C |
| `9/57` | Solltemperatur bei externer Wärmeanforderung | 80 °C | 70 °C |

Der Maximalwert der Solltemperatur (`12/39`) ist eine feste Obergrenze. Liegt sie unter
dem berechneten Sollwert, gilt sie. Eine höhere Überhöhung oder Hysterese bleibt dann
wirkungslos.

## Was welche Einstellung bewirkt

| Einstellung | Wirkung |
|---|---|
| **WW-Überhöhung** `16/5/1` | Bei gleichem Warmwasserbedarf steigt der Puffer-Sollwert. Wirkt nur bei Warmwasser-Anforderung. |
| **Hysterese** `16/9/35` | Ein größerer Wert erhöht die Kesseltemperatur und verzögert den Beginn der Ladung. Beides zugleich, denn die Hysterese wirkt nach oben und nach unten. |
| **Puffer Minimaltemperatur** `16/9/32` | Untergrenze für den Speicher. |
| **Puffer Maximaltemperatur** `16/10/31` | Obergrenze für den Speicher. |
| **Betriebswahl** `16/20/15` | Bestimmt, ob der Bedarf oder das Zeitprogramm den Sollwert liefert. |
| **Minimale Laufzeit** `16/20/28` | Eine begonnene Ladung läuft mindestens so lange weiter, auch wenn der Bedarf vorher entfällt. |

## Betriebswahl am Puffer
{: #die-betriebswahl-entscheidet-ber-alles}

Die Betriebswahl am Pufferspeicher (`16/20/15`) hat diese Werte:

| Wert | Bedeutung | Wirkung |
|---|---|---|
| 0 | Standby | keine Anforderung, der Speicher bleibt kalt |
| 1 | Automatikbetrieb | der Bedarf bestimmt den Sollwert, das Zeitprogramm wirkt **nicht** |
| 2 | Festbrennstoffbetrieb | nur der Festbrennstoffkessel und der Puffer sind in Betrieb, der Automatikkessel ist gesperrt |
| 3 | Pufferbetrieb | nur der Puffer und, falls vorhanden, der Festbrennstoffkessel sind in Betrieb, der Automatikkessel ist gesperrt |
| 4 | **Auto mit Zeitprogramm** | das Zeitprogramm des Puffers bestimmt den Sollwert |
| 6 | Handbetrieb | der Automatikkessel ist gesperrt, die Kesselkreispumpe läuft, die **Frostschutzfunktion des Kessels ist aus** |
| 7 | Kaminkehrerfunktion | für die Abgasmessung |

Bei `1` bleibt das Zeitprogramm des Puffers ohne Wirkung. Einstellen lässt es
sich, ausgewertet wird es nicht. Erst bei `4` bestimmt es den Sollwert, und zwar
unabhängig vom aktuellen Bedarf.

## Die Heizgrenze des Heizkreises

Der Heizkreis schaltet sich über die Außentemperatur selbst ab. Maßgeblich ist
`TA Heizbetrieb` (Werkseinstellung 20 °C) mit 1 K Hysterese:

- Liegt die **aktuelle** Außentemperatur 1 K über dem eingestellten Wert, geht
  der Heizkreis auf Standby.
- Fällt sie 1 K darunter, heizt er wieder. Eine gedämpfte oder gemittelte
  Außentemperatur verwendet die Steuerung dafür nicht.
- Nach dem Abschalten läuft die Heizkreispumpe noch einige Minuten nach. Der
  Mischer regelt in dieser Zeit weiter auf den letzten Vorlauf-Sollwert; das gilt
  auch beim Wechsel auf WW-Betrieb.

An einem warmen Tag in der Übergangszeit schaltet der Heizkreis deshalb mittags
ab und abends wieder ein, sobald es kühler wird.

## Anwendungsfälle
{: #anwendungsflle}

### Puffer gezielt durchladen

Zum Beispiel abends, wenn für den nächsten Tag wenig Sonne gemeldet ist und von
der Solaranlage kein Beitrag zu erwarten ist.

1. Stelle die Betriebswahl `16/20/15` auf **4, Auto mit Zeitprogramm**.
2. Trage im Zeitprogramm des Puffers die gewünschte Temperatur ein, in der
   Oberfläche oder mit der Aktion `heatnexus.set_time_program`.
3. Stelle am nächsten Morgen zurück auf **1, Automatikbetrieb**.

Damit richtet sich die Ladung nach dem Plan statt nach dem Bedarf. Für eine
Automation, die eine Solarprognose auswertet und die Betriebswahl umstellt,
genügt ein einziger Schreibvorgang.

### Anforderung unterbinden

Stelle die Betriebswahl auf **0, Standby**. Der Puffer fordert dann keine Wärme mehr
an.

Damit entfällt allerdings auch die Notversorgung. Um lediglich die Ladung zu
begrenzen, eignen sich die WW-Überhöhung oder die Maximaltemperatur besser.

### Warmwasser wärmer, ohne den Puffer stärker zu heizen
{: #warmwasser-wrmer-ohne-den-puffer-strker-zu-heizen}

Getrennt geht das nicht. Der Puffer-Sollwert wird aus dem Warmwasser-Bedarf
berechnet und steigt bei gleichbleibender Überhöhung mit. Für einen wärmeren
Boiler bei gleicher Puffertemperatur muss die Überhöhung im selben Zug gesenkt
werden.

### Wärme von Hand anfordern
{: #wrme-von-hand-anfordern}

Einen Datenpunkt „jetzt anfordern“ gibt es nicht. Du änderst stattdessen die
Bedingungen, unter denen die Regelung anfordert:

| Ziel | Weg |
|---|---|
| jetzt laden | Betriebswahl auf `4`, dazu ein Zeitprogramm mit hoher Temperatur |
| nie laden | Betriebswahl auf `0` |
| tiefer laden | Puffer Minimaltemperatur anheben |
| heißer liefern | Solltemperatur ext. Wärmeanforderung anheben, an der liefernden Seite |

## Zwei Anlagen im Verbund

Steht der Kessel im Nebengebäude und versorgt beide Häuser, arbeiten zwei
Regelkreise zusammen. Die Verständigung läuft über ein Pumpen- und Relaismodul,
bei Windhager ZSP genannt.

**Auf der anfordernden Seite** schaltet der Brenner-Ausgang `16/1/100`, sobald
die Puffertemperatur unter die Schaltschwelle sinkt. Das ist ein Relais und kein
Messwert; in HeatNexus erscheint es als Ja/Nein-Sensor.

**Auf der liefernden Seite** nimmt das ZSP die Anforderung an. Die
Kesseltemperatur wird daraus mit der **vollen** Hysterese berechnet:

```
Solltemperatur ext. Wärmeanforderung   16/9/57    60 °C
+ Hysterese                            16/9/35   +16 K
= Analog-Sollwert am ZSP               20/0/95    76 °C
```

Beide Seiten rechnen also unterschiedlich. Auf der anfordernden Seite beginnt
die Ladung bei Sollwert minus **halber** Hysterese, auf der liefernden gilt
Sollwert plus **voller** Hysterese.

Dazwischen liegt eine dritte Stufe: Die Anforderung
wird zuerst aus dem Vorrat des liefernden Puffers gedeckt. Erst wenn dessen
oberer Fühler unter Sollwert minus halbe Hysterese sinkt, wird der Kessel
angefordert.

Die vollständige Kette hat damit vier Stufen:

```
Verbraucher meldet Bedarf
  → anfordernder Puffer schaltet seinen Brenner-Ausgang
    → ZSP überträgt den Sollwert
      → liefernder Puffer fordert den Kessel an
        → Brenner startet
```

## Das Pumpen- und Relaismodul

Ein ZSP ist ein Schaltgerät ohne feste Aufgabe. Vier Ja/Nein-Schalter legen
fest, was es tut, und sie schließen einander nicht aus:

| Adresse | Rolle |
|---|---|
| `29/0` | Sammelalarm |
| `29/1` | Pumpensteuerung, regelt eine Pumpe über die Drehzahl |
| `29/2` | Ext. Wärmeanforderung, nimmt eine Anforderung von außen an |
| `29/3` | Relaisfunktion, schaltet einen Kontakt |

HeatNexus wertet diese Schalter aus. Steht `29/1` Pumpensteuerung auf Nein, erscheinen
Pumpendrehzahl und Kesseltemperatur des Moduls gar nicht erst. Diese
Abhängigkeit steht in den Herstellerunterlagen und wird beim Einlesen
ausgewertet. Was an einer Anlage keine Aufgabe hat, wird also auch nicht als
Entität angelegt.

### Drei Sollwerte für drei Anforderungsarten
{: #drei-sollwerte-fr-drei-anforderungsarten}

Steht `29/2` Ext. Wärmeanforderung auf Ja, führt das Modul drei Sollwerte nebeneinander:

| Adresse | Name | gilt für |
|---|---|---|
| `9/57` | Solltemperatur ext. Wärmeanforderung | digitale Anforderung Heizung |
| `20/23` | Digital-Sollwert WWK | digitale Anforderung Warmwasser |
| `0/95` | Analog-Sollwert | stufenlose Anforderung über 0–10 V |

Welcher davon gilt, hängt an der Verdrahtung; das Modul hat getrennte Eingänge
für Heizung und Warmwasser. Im Betrieb zeigt `0/95` Analog-Sollwert den gerade angeforderten
Wert und ist damit der zuverlässigste Anzeiger für eine anliegende Anforderung.

### Der Pumpenausgang

Bei aktiver Pumpensteuerung (`29/1`) gibt das Modul eine Drehzahl aus. Eine eigene Regelgröße
liegt dabei nicht vor, deshalb läuft die Pumpe mit der eingestellten
Mindestdrehzahl (`20/14`). Sie schaltet mit der Anforderung ein und aus, ohne zu
modulieren.

Zusätzlich führt das Modul einen eigenen Fühler (`0/7`). Er sitzt an der
Übergabestelle und steigt, sobald gefördert wird.

## So rechnet die Auswertung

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
