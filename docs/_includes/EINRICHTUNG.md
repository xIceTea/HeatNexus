# Einrichtung

Was beim Hinzufügen abgefragt wird, was später unter *Konfigurieren* noch
umstellbar ist, und was die einzelnen Schalter bewirken.

## Zugang

Gebraucht werden die **IP der Steuerung** und der Zugang zu ihrer
Weboberfläche. Es ist derselbe Zugang, mit dem man sich auch im Browser an der
Anlage anmeldet — kein Konto bei Windhager, kein Portal.

Ob der Weg frei ist, zeigt ein Blick in den Browser: Unter
`http://<IP der Anlage>` muss die Weboberfläche von InfoWIN Touch oder InfoWIN Plus
erscheinen.
Kommt sie, stimmen IP und Zugang.

### Port

Die Weboberfläche des Bediengeräts liegt auf Port 80. Deshalb steht das Feld
„Port“ auf 80 und bleibt im Heimnetz unverändert.

Anders ist es, wenn zwischen Home Assistant und dem Bediengerät ein Router
steht, der Port 80 nicht durchlässt. Dann richtet man an diesem Router eine
Portweiterleitung von einem freien Port, etwa 8080, auf Port 80 des
Bediengeräts ein. Ins Feld „IP-Adresse der Steuerung“ gehört dann die Adresse
des Routers, ins Feld „Port“ der gewählte Port. Zugang und Passwort bleiben
dieselben. Im Browser erscheint die Weboberfläche dann unter
`http://<IP des Routers>:8080`.

Der Errichter der Anlage richtet die Weiterleitung ein, wenn der Router zur
Heizungsanlage gehört und sein Zugang nicht bekannt ist.

### Was vom Bediengerät abhängt

Nicht jedes Bediengerät bietet dasselbe an. HeatNexus fragt beim Start, was die
Steuerung kann, und zeigt nur das. Was erkannt wurde, steht im Diagnose-Export
unter `faehigkeiten`.

| | InfoWIN Touch 0.10 | InfoWIN Touch ab 2 | InfoWIN Plus |
|---|---|---|---|
| Meldungsliste lesen | 🟢 | ⚪ | ⚪ |
| Zurücksetzen schließt die Meldung am Bediengerät | 🟢 | ⚪ | – eigene Anzeige |
| Störung am Kessel zurücksetzen | – | ⚪ | ⚪ |
| Eine Anforderung aus Home Assistant öffnet die Seite am Bediengerät | – | – | – |

🟢 an der Anlage geprüft · ⚪ aus der Bedienoberfläche des Herstellers abgeleitet,
an der Anlage nicht geprüft · – gibt es nicht.

Ohne Meldungsliste des Bediengeräts sammelt HeatNexus die Meldungen selbst.
Fordert Home Assistant die Lagerraumbefüllung oder den Kaminkehrer an, zeigt das
Bediengerät die neue Betriebsart in der Statuszeile, öffnet aber keine eigene
Seite. Die Seite am Gerät beendet den Vorgang beim Verlassen; aus Home
Assistant beendet ihn die Taste „beenden“.

### Welches Passwort

Ab Werk kennt die Steuerung zwei Zugänge:

| Zugang | Passwort ab Werk |
|---|---|
| `USER` | `123` |
| `Service` | `123` |

An der geprüften Anlage sehen **beide über die Schnittstelle dasselbe**, auch
die Fachparameter. Die Trennung in Bedienebenen gilt am Bediengerät; was in
Home Assistant erscheint, entscheiden die Bedienebenen weiter unten. `USER`
genügt also. Für andere Baureihen ist das nicht belegt, deshalb bleibt der
Zugang wählbar — ein abweichender Benutzername lässt sich eintippen.

### Passwort herausfinden

Wurde das Passwort einmal geändert, gilt das neue sofort auch für die
Schnittstelle. Drei Wege, es wiederzufinden:

1. **Am Gerät nachsehen.** Am InfoWIN Touch unter *Passwort*. Dort steht es im
   Klartext und lässt sich auch neu setzen.
2. **In der Weboberfläche der Anlage.** `http://<IP der Anlage>` öffnen,
   anmelden, unter *Passwort* nachsehen. Führt zum selben Parameter wie der Weg
   über das Gerät.
3. **Über Windhager Connect**, falls die Anlage dort registriert ist. Anmelden,
   Anlage auswählen — die Adresse endet dann auf `/management`. Dieses Wort
   durch `settings` ersetzen:

   ```text
   https://connect.windhager.com/systems/<Kennung der Anlage>/management
   https://connect.windhager.com/systems/<Kennung der Anlage>/settings
   ```

   Auf der Einstellungsseite steht das Webserver-Passwort im Klartext und lässt
   sich dort auch ändern.

### Passwort ändern

Am InfoWIN Touch oder in dessen Weboberfläche unter *Passwort* — beide Wege
führen zum selben Parameter. Ein dort gesetztes Passwort gilt sofort auch für
die Schnittstelle. Danach muss es in Home Assistant über **Neu anmelden**
nachgezogen werden, sonst meldet die Integration eine abgelehnte Anmeldung.

> **Nach dem Verbinden mit myComfort geht nichts mehr?** Windhager vergibt dabei
> ein eigenes Passwort, die Werksangabe gilt dann nicht mehr. Kein dauerhafter
> Ausschluss: auf einem der drei Wege oben ablesen oder neu setzen, danach
> laufen App und HeatNexus wieder.

Ein Konfigurationseintrag kann **mehrere Anlagen** führen — bis zu sechs. Jede
bekommt eine eigene Bezeichnung, etwa `Kesselhaus` und `Altbau`. Diese
Bezeichnung erscheint überall dort, wo sonst zweimal dasselbe stünde: Zwei
Steuerungen melden beide ein `B-PLMi PUFFER`, und ohne Bezeichnung wäre nicht
zu erkennen, welcher gemeint ist.

## Bedienebenen

Die Steuerung ordnet jeden Datenpunkt einer Ebene zu — dieselben Ebenen, die
auch das InfoWIN Touch kennt. Die Auswahl entscheidet, was HeatNexus überhaupt
anlegt.

| Ebene | Was darin steckt | Vorgabe |
|---|---|---|
| Infoebene | Messwerte und Zustände | an |
| Betreiberebene | Betriebswahl, Sollwerte, Zeitprogramme | an |
| Serviceebene | Heizkurve, Grenzwerte, Estrichprogramm | an, Entitäten deaktiviert |
| Werksebene | Verbrennungsregelung, Zündung, Antriebe | aus |

Die Serviceebene ist ein Sonderfall: Sie wird mitgelesen, ihre Entitäten
entstehen aber **deaktiviert**. Sie tauchen in der Geräteübersicht auf, kosten
aber keinen einzigen Abruf, solange niemand sie einschaltet. Erst beim
Aktivieren meldet sich die Entität beim Abfragezyklus an.

Zwei Haken steuern diesen Sonderfall:

- **Fortgeschrittene Werte aktivieren** legt Service- und Werksebene sofort
  aktiv an, statt deaktiviert.
- **Fortgeschrittene Werte bedienbar machen** erlaubt das Schreiben auf diesen
  Ebenen. Ohne den Haken bleiben sie lesbar, aber unveränderlich.

**Eine abgewählte Ebene wird gelöscht, nicht deaktiviert.** Wer die Werksebene
wieder abwählt, hat sich entschieden — die Einträge verschwinden aus der
Registrierung, statt als deaktivierte Zeilen liegen zu bleiben. Anders liegt
der Fall, wenn die Anlage einen Datenpunkt nicht mehr liefert: Dann wird die
Entität nur deaktiviert, damit Name, Bereich und Verlauf erhalten bleiben.

## Abfrageintervall

Einstellbar zwischen **30 und 300 Sekunden**, Vorgabe 30. Der Wert ist die
Untergrenze, kein Multiplikator: Nicht jeder Datenpunkt wird in jedem Takt
gelesen.

| Klasse | Ziel | Was dazugehört |
|---|---|---|
| schnell | 30 s | Thermostate, Temperaturen, Pumpen, Betriebsphase, Meldungen |
| normal | 2 min | alles Übrige |
| langsam | 15 min | Zähler, Laufzeiten, träge Einheiten, deaktiviert angelegte Werte |

Welcher Klasse ein Wert zufällt, entscheidet die Art des Werts: Plattform,
Name, Zustandsklasse und Einheit. Die Bedienebene spielt dabei keine Rolle.
Betriebsstunden ändern sich nicht in dreißig Sekunden, egal wo sie stehen.

Ein kürzeres Intervall bringt deshalb wenig und kostet: Die Steuerung
beantwortet Anfragen nacheinander, mehr Gleichzeitigkeit verkürzt einen
Durchlauf nicht.

## Die erste Minute

Nach dem Einrichten entsteht zuerst ein Grundstock an Entitäten. Danach liest
HeatNexus die Anlage im Hintergrund ein; je nach Anlage dauert das 30 bis 120
Sekunden, und in dieser Zeit kommen laufend Entitäten dazu. Direkt nach dem
Einrichten sind also erst wenige Werte zu sehen. Der Stand wird gespeichert und
ist nach einem Neustart sofort da.

## Was zusätzlich angelegt wird

| Schalter | Vorgabe | Wirkung |
|---|---|---|
| Dashboard | an | Legt das mitgelieferte Dashboard an. Es wird bei jedem Öffnen neu gebaut. |
| Eigene Oberfläche | an | Die HeatNexus-Seite in der Seitenleiste. |
| Erklärungen | an | Die „?"-Knöpfe in der eigenen Oberfläche. |
| Systemuhr und Systemdatum | aus | Uhrzeit und Datum der Steuerung als eigene Entitäten. |
| Meldung beim Einlesen | aus | Benachrichtigung, während die Anlage gelesen wird. |
| LON-Adressraum | je nach Gerät | Liest einen zweiten Adressraum mit. Bringt nur dort zusätzliche Werte, wo die Steuerung auf dem normalen Weg wenig meldet. |
| Zusatzwerte | Laufzeit, Zähler | Abgeleitete Werte, gruppenweise an- und abwählbar. |
| Automations-Vorlagen | alle | Welche Blueprints mitgeliefert werden. |

## Wärmequellen ohne Anschluss an die Steuerung

Eine Solaranlage, ein Heizstab oder eine Fernwärmeübergabe meldet der
Windhager-Steuerung nichts. Wer solche Werte in Home Assistant hat, legt sie
unter *Einstellungen → Geräte & Dienste → HeatNexus → Gerät hinzufügen* an —
bis zu acht je Anlage. Jede Quelle wird ein eigenes Gerät; „Ändern" auf ihrer
Geräteseite öffnet dieselben Angaben wieder, „Löschen" entfernt sie.

Je Quelle werden angegeben:

- **Name** und **Bauart** (Solaranlage, Heizstab, Wärmepumpe, Fernwärme oder
  sonstige Quelle, Ofen). Die Bauart wählt das Symbol und den Platz im Schaubild: Der
  Heizstab liegt auf der Pufferzeichnung, alles Übrige bekommt einen eigenen
  Kasten. Ein Kachel-, Kamin- oder Scheitholzofen heizt den Raum, nicht den
  Puffer. Er steht deshalb ganz hinten, ohne Leitung. Ein wasserführender Ofen
  gibt seine Wärme an den Puffer ab und gehört deshalb zu „Fernwärme oder sonstige Quelle“.
  Eine Wärmepumpe erscheint wie die AeroWIN, mit Lüfter und
  Betriebslampe. Das gilt auch für eine sonstige Quelle mit „Wärmepumpe“ im Namen.
- **Bedingung**, wann die Quelle Wärme liefert — ein Zustand („an"), eine
  Schwelle (ab diesem Wert) oder die Differenz zweier Entitäten, etwa Kollektor
  minus Puffer — und die Entität, die darüber entscheidet.

Der zweite Schritt fragt nur ab, was zur gewählten Bedingung gehört:

- Beim **Zustand** die Zustände, die als an gelten. Meldet die Entität Klartext
  statt „an" und „aus", ist die Auswahl Pflicht: „Solaranlage aktiv" gilt dann
  als liefernd, jeder andere Text als aus. Fehlt ein Zustand in der Liste,
  lässt er sich eintragen.
- Bei **Schwelle** und **Differenz** den Ein- und den Ausschaltwert getrennt.
  Bleibt der Ausschaltwert leer, gilt derselbe Wert für beides; im Grenzbereich
  flattert die Anzeige dann.

Daraus entsteht je Quelle ein eigenes Gerät mit einer Entität
*Wärmelieferung*. Sie erscheint im Schaubild, in der Übersicht der eigenen
Oberfläche und lässt sich wie jede andere Entität in Automationen verwenden.

## Darstellung

- **Sprache** wirkt auf zweierlei. Die Namen der Datenpunkte kommen dann aus
  dem Textwerk der Steuerung oder aus den Herstellerdaten. Die eigene
  Oberfläche, das Dashboard, das Schaubild und die Störungstexte gibt es auf
  Deutsch, Englisch und Niederländisch; in jeder anderen Sprache von Home
  Assistant erscheinen sie englisch. `Automatisch` lässt die Datenpunkte
  deutsch und richtet die Oberfläche nach Home Assistant.

  Zwei Dinge ändern sich dabei nicht. Die Bezeichner der Entitäten
  (`sensor.kesseltemperatur_ist`) vergibt Home Assistant einmal und behält sie;
  daran hängen Verlauf und Automationen. Wer einen davon übersetzt haben will,
  ändert ihn einzeln in den Entitätseinstellungen. Und die neuen Namen der
  Datenpunkte erscheinen erst nach einem Neustart — die Oberfläche dagegen
  sofort.
- **Außentemperatur** — welche Entität in der Kopfzeile der eigenen Oberfläche
  gilt. Leer heißt: HeatNexus sucht sie sich in der Anlage. Nötig, weil der
  Außenfühler oft an einem anderen Gerät hängt als an dem, das ihn meldet.
- **Kesselart** wirkt nur auf die Zeichnung im Schaubild und gilt für die
  Kessel dieser Steuerung. `Automatisch` leitet sie je Kessel aus Brennstoff und
  Funktionsnamen ab. Mit der Auswahl lässt sich eine falsch erkannte Zeichnung
  korrigieren.
- **Zweiter Kesselwert** im Schaubild: Kesselleistung oder
  Brennkammertemperatur.

## Eco und Comfort

Beides ist dieselbe befristete Übersteuerung, die auch das Bediengerät
schreibt. Die Anlage kennt nur **einen** Übersteuerungswert; ob er Eco oder
Comfort heißt, entscheidet sie daran, ob er unter oder über dem Sollwert des
Zeitprogramms liegt. Einstellbar sind je eine Temperatur und eine Dauer —
Vorgabe 10 °C und 22 °C, jeweils 180 Minuten.

## Wenn sich die Anlage ändert

Der Erkennungsstand wird gespeichert und in dieser Reihenfolge wiederverwendet:
Arbeitsspeicher, dann Platte, dann vollständige Neuerkennung. Verworfen wird er
bei geändertem Umfang, bei einem Alter über 30 Tagen oder durch die Aktion
`heatnexus.rediscover`.

**Nach einer Aktualisierung ist nichts zu tun.** Eine neue Fassung verwirft den
Stand bewusst nicht — das kostete jedes Mal einen vollen Neuabzug. Stattdessen
wird der gespeicherte Stand sofort hergestellt und im Hintergrund abgeglichen;
neue Entitäten melden sich, sobald sie da sind.

Einen **Umbau an der Heizung** erkennt HeatNexus von selbst: Neue und entfernte
Anlagenteile erscheinen ohne Neustart. `heatnexus.rediscover` erzwingt das Einlesen
sofort und meldet je Anlage zurück, was gefunden wurde.

**Ändert sich die Adresse der Steuerung**, findet Home Assistant sie im Netz und
fragt nach, ob HeatNexus der neuen Adresse folgen soll. Von Hand lassen sich
Adresse und Port unter *Neu konfigurieren* im Menü der Integration ändern, etwa
für eine nachträgliche Portweiterleitung. Geräte, Entitäten und Verlauf bleiben
dabei erhalten.
