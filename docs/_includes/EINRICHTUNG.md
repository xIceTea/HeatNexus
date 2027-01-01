# Einrichtung

Was beim Hinzufügen abgefragt wird, was sich später in den
[Einstellungen](#einstellungen-im-panel) ändern lässt, und was die einzelnen
Schalter bewirken.

## Ablauf

Die Einrichtung hat zwei Schritte. Der erste fragt Adresse und Passwort
der Steuerung. Der zweite zeigt, was HeatNexus gefunden und gewählt
hat: die Software und die Funktionen der Steuerung, die Verbindung und den
Abruf. Einzutragen gibt es dort wenig:

- **Name der Steuerung** steht vor jedem Gerät, etwa „Keller · Pufferspeicher“.
  Vorbelegt ist „Anlage 1“; ein Ort wie „Keller“ sagt mehr.
- **Energy Pilot aktivieren** erscheint nur an einer Wärmepumpe, an der er noch
  nicht läuft, siehe [Energy Pilot](#energy-pilot-der-wärmepumpe).
- **Weitere Steuerung hinzufügen** führt zum ersten Schritt zurück, etwa für ein
  Nebengebäude mit eigener Steuerung.

Alles andere hat eine Vorgabe und lässt sich später in den Einstellungen
ändern: Umfang der Werte, Abruf, LON-Bus, Modbus TCP und Dashboard.

## Einstellungen im Panel

Die Seite „Einstellungen“ steht im Menü oben rechts im HeatNexus-Panel. Auch das
Zahnrad am Eintrag unter *Einstellungen → Geräte & Dienste → HeatNexus* führt
dorthin. Ändern dürfen nur Administratoren.

Je Steuerung gibt es die Bereiche „Verbindung“, „Abruf“, „Werte“ und
„Wärmequellen“. „Strompreis“, „Oberfläche“ und „Erweitert“ gelten für alle Steuerungen,
einzelne Felder unter „Erweitert“ nur für eine. „Strompreis“ erscheint an Anlagen mit
Wärmepumpe oder Hybridmanager. Vor dem Speichern nennt die Seite die Folge,
etwa ein neues Einlesen.

Die Karte „HeatNexus vervollständigen“ oben auf der Seite nennt, was sich noch einrichten lässt.
Was du nicht brauchst, lässt sich dort ignorieren.

- **Adresse oder Passwort ändern:** Geräte, Entitäten und Verlauf bleiben erhalten.
- **Steuerung hinzufügen:** bis zu sechs je Eintrag.
- **Steuerung entfernen:** Mit ihr entfernt HeatNexus ihre Geräte und Entitäten.
- **Wärmequellen:** hinzufügen, ändern und entfernen, siehe
  [Weitere Wärmequellen](#wärmequellen-ohne-anschluss-an-die-steuerung).
- **LON-Bridge:** Der Schalter öffnet ein Menü mit Anleitung und Firmware der
  [LON-Bridge](lon-bridge/anleitung). Erst dann fragt der Browser auf der Projektseite nach, ob es
  eine Firmware gibt.
- **Sondereinstellungen:** Beginnt ein Gesamtzähler nach einer Reparatur wieder bei
  null, lässt sich hier der alte Stand nachtragen, etwa bei Betriebsstunden und
  Brennerstarts. Das geschieht auf eigene Gefahr: Der neue Stand steht dauerhaft in der
  Steuerung und lässt sich nicht zurückdrehen.

Ist das Panel ausgeschaltet oder antwortet die Steuerung nicht, öffnet das Zahnrad
einen Dialog mit denselben Einstellungen. Das Panel schaltest du dort unter
*Allgemein* wieder ein.

## Zugang

Gebraucht werden die **IP der Steuerung** und das Passwort ihrer
Weboberfläche. Es ist derselbe Zugang, mit dem man sich auch im Browser an der
Anlage anmeldet — kein Konto bei Windhager, kein Portal.

Ob der Weg frei ist, zeigt ein Blick in den Browser: Unter
`http://<IP der Anlage>` muss die Weboberfläche von InfoWIN Touch oder InfoWIN Plus
erscheinen.
Kommt sie, stimmt die IP.

### Port

Die Weboberfläche des Bediengeräts liegt auf Port 80. Im Heimnetz ist deshalb
nichts einzutragen. Das Feld „Port“ steht zugeklappt unter „Anderer Port“.

Anders ist es, wenn zwischen Home Assistant und dem Bediengerät ein Router
steht, der Port 80 nicht durchlässt. Dann richtet man an diesem Router eine
Portweiterleitung von einem freien Port, etwa 8080, auf Port 80 des
Bediengeräts ein. Ins Feld „IP-Adresse der Steuerung“ gehört dann die Adresse
des Routers, unter „Anderer Port“ ins Feld „Port“ der gewählte Port. Das Passwort
bleibt dasselbe. Im Browser erscheint die Weboberfläche dann unter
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

### Kessel ohne Netzwerkanschluss

Ältere Kessel haben oft ein Bediengerät ohne Netzwerkanschluss. Viele davon haben stattdessen einen
LON-Bus, den die [LON-Bridge](lon-bridge/anleitung) mitlesen soll. Sie ist noch an keiner Heizung erprobt.

### Geräte ohne InfoWIN

HeatNexus liest nur, was an einem InfoWIN Touch oder InfoWIN Plus hängt. Diese
Geräte haben eine eigene Regelung ohne InfoWIN und lassen sich nicht auslesen:

- AeroWIN Evolution und AeroWIN XP EDEL
- FreshWIN
- Solarregler der SolarWIN
- REG-Standardregelung

Die BioWIN Ultegra lässt sich nur mit einem InfoWIN Touch auslesen, nicht über die
App-Bedienung ohne InfoWIN. Liefert eine andere Integration in Home Assistant
Werte dieser Geräte, kann HeatNexus sie als
[Wärmequelle](#wärmequellen-ohne-anschluss-an-die-steuerung) mitführen.

### Welches Passwort

Ab Werk kennt die Steuerung zwei Zugänge:

| Zugang | Passwort ab Werk |
|---|---|
| `USER` | `123` |
| `Service` | `123` |

An der geprüften Anlage sehen **beide über die Schnittstelle dasselbe**, auch
die Fachparameter. Die Trennung in Bedienebenen gilt am Bediengerät; was in
Home Assistant erscheint, entscheiden die Bedienebenen weiter unten. `USER`
genügt also, und HeatNexus fragt nur das Passwort ab. Lehnt die Steuerung `USER`
ab, versucht HeatNexus es einmal mit `Service`. Lehnt sie beide ab, erscheint das
Feld „Benutzername“ für einen geänderten Namen.

### Passwort herausfinden

Wurde das Passwort einmal geändert, gilt das neue sofort auch für die
Schnittstelle. Drei Wege, es wiederzufinden:

1. **Am Gerät nachsehen.** Am InfoWIN Touch unter *Passwort*. Dort steht es im
   Klartext.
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

   Auf der Einstellungsseite steht das Webserver-Passwort im Klartext.

### Passwort ändern

Am InfoWIN Touch oder in dessen Weboberfläche unter *Passwort* — beide Wege
führen zum selben Parameter. Ein dort gesetztes Passwort gilt sofort auch für
die Schnittstelle. Danach muss es in Home Assistant über **Neu anmelden**
nachgezogen werden, sonst meldet die Integration eine abgelehnte Anmeldung.

> **Anlage bei Windhager Connect registriert? Dann das Passwort nur ablesen, nicht
> ändern.** Connect meldet sich mit demselben Passwort an der Steuerung an und erreicht
> die Anlage nach einer Änderung am Gerät nicht mehr. Auch die App funktioniert dann
> nicht.

> **Nach dem Verbinden mit Windhager Connect oder myComfort geht nichts mehr?**
> Windhager vergibt beim ersten Verbinden ein eigenes Passwort, und die Werksangabe
> gilt nicht mehr. Lies das neue Passwort auf einem der drei Wege oben ab und trage es
> in Home Assistant über *Neu anmelden* ein. Danach laufen App und HeatNexus
> nebeneinander.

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

In den [Einstellungen](#einstellungen-im-panel) unter „Werte“ wählst du den Umfang:

- **Für den Alltag** ist die Vorgabe aus der Tabelle.
- **Auch Fachparameter** legt die Serviceebene sofort aktiv an. An einem
  InfoWIN Touch kostet das rund ein Drittel mehr Abfragen.
- **Auch Herstellerparameter** nimmt die Werksebene dazu.

Der Schalter **Service-/Werksebene bedienbar machen** erlaubt das Schreiben auf
diesen Ebenen. Ohne ihn bleiben sie lesbar, aber unveränderlich.

Wer nur gelegentlich nachsieht oder einen Einstellwert der Serviceebene ändert,
braucht beides nicht. Dafür öffnet das Panel die
[Menüansicht](#ebene-auf-zeit), ohne Entitäten anzulegen.

**Eine abgewählte Ebene wird gelöscht, nicht deaktiviert.** Wer die Werksebene
wieder abwählt, hat sich entschieden — die Einträge verschwinden aus der
Registrierung, statt als deaktivierte Zeilen liegen zu bleiben. Anders liegt
der Fall, wenn die Anlage einen Datenpunkt nicht mehr liefert: Dann wird die
Entität nur deaktiviert, damit Name, Bereich und Verlauf erhalten bleiben.

## Abruf

HeatNexus fragt die Steuerung in Durchläufen ab. Das **Abfrageintervall** legt
fest, wie oft ein Durchlauf beginnt: einstellbar zwischen **60 und 300
Sekunden**, Vorgabe 60. Ein gespeicherter kleinerer Wert steigt beim Laden auf
60 Sekunden. Das Feld steht in den Einstellungen unter
„Erweitert“.

Nicht jeder Wert wird in jedem Durchlauf gelesen. Jeder Wert gehört zu einer
Klasse, und die Klasse bestimmt, wie oft er an der Reihe ist:

| Klasse | Ziel | Was dazugehört |
|---|---|---|
| schnell | jeder Durchlauf, im Schongang ohne Touch 2 min | Thermostate, Temperaturen, Pumpen, Betriebsphase, Meldungen |
| mittel | 2 min, im Schongang ohne Touch 5 min | Einstellwerte im Profil „Standard“ und alles Übrige |
| träge | 15 min | Zähler, Laufzeiten, träge Einheiten, deaktiviert angelegte Werte, in den Profilen „Schongang“ und „Individuell“ auch die Einstellwerte |

Welcher Klasse ein Wert zufällt, entscheidet die Art des Werts: Plattform,
Name, Zustandsklasse und Einheit. Die Bedienebene spielt dabei keine Rolle,
denn Betriebsstunden ändern sich nicht in einer Minute, egal wo sie stehen.
Softwarestand und Gerätetyp liest HeatNexus beim Start und danach einmal am
Tag.

Ein kürzeres Intervall bringt wenig und kostet: Die Steuerung beantwortet
Anfragen nacheinander, mehr Gleichzeitigkeit verkürzt einen Durchlauf nicht.
Eine deaktivierte Entität kostet dagegen keine einzige Abfrage. Wer weniger
abfragen will, schaltet deshalb ab, was er nicht braucht.

### Profil: Standard, Schongang oder Individuell

Jede Steuerung hat ein eigenes Profil. Es steht in den Einstellungen unter
„Abruf“ und lässt sich jederzeit wechseln, ohne dass HeatNexus die Anlage
neu einliest.

- **Standard** liest Einstellwerte im mittleren Takt, beim Abfrageintervall
  von 60 Sekunden also alle 2 Minuten.
- **Schongang** liest Messwerte alle 2, Betriebswerte alle 5 und Einstellwerte
  alle 15 Minuten. Am InfoWIN Touch gilt stattdessen ein fester Takt, den der
  Abschnitt [Laufzeit bis zum Hinweis](#laufzeit-bis-zum-hinweis) beschreibt.
  Berechnete Sollwerte und die Nennleistung liest er ebenfalls
  seltener. Den Alarmcode des Kessels übernimmt er aus der Meldungsliste des
  Bediengeräts, sofern es eine führt.
- **Individuell** nimmt eigene Minuten: 1 bis 30 für Messwerte, bis 60 für
  Betriebswerte und bis 180 für Einstellwerte. Betriebswerte liest HeatNexus
  höchstens so oft wie Messwerte und Einstellwerte höchstens so oft wie
  Betriebswerte. Ein kürzerer Wert wird beim Speichern angehoben.

Ab 2 Minuten für Messwerte entfällt in der Auswertung die Dauer von Zündphase und
Ausbrand, weil der Abstand dafür zu groß ist.

Auch im Schongang bleiben die Werte des Thermostats und die Werte, aus denen
die Automatik entscheidet, im Takt der Messwerte. Einstellwerte, die auch die
Steuerung oder ihr Programm umstellt, bleiben im mittleren Takt: Betriebswahl,
Freigabe der Warmwasser-Einmalladung, Urlaubsprogramm, Eco/Comfort-Temperatur,
Modus der Zirkulationspumpe und an der BioWIN die Sonden 1 bis 8.

Ohne eigene Wahl gilt an einem [InfoWIN Touch](#infowin-touch) der Schongang,
an jeder anderen Steuerung der Standard. An einer Steuerung, die kein Touch
ist, nennen die Einstellungen beim Schongang, wie viele Abfragen er an der eigenen
Anlage spart.

### Nach dem Stellen

Wird ein Wert in Home Assistant gestellt, zeigt HeatNexus ihn sofort an und
liest ihn danach bei der Steuerung nach, bis zu sechsmal im Abstand von drei
Sekunden, bis sie ihn bestätigt. Die Werte derselben Gruppe liest HeatNexus
einmal mit, etwa zur Temperatur von Eco/Comfort die Dauer. Das gilt für jeden
Weg, auf dem HeatNexus schreibt: Entität, Thermostat, Automatik und Aktionen.
Ein Wert, der in Home Assistant gestellt wird, steht deshalb auch im Schongang
sofort richtig da.

Eine Änderung am Bediengerät oder in der Windhager-App erscheint dagegen erst
mit dem nächsten Durchlauf ihrer Klasse, im Schongang also bis zu 15 Minuten
später. An einem InfoWIN Touch im Schongang kann es länger dauern; wie lange,
nennt die Liste im nächsten Abschnitt.

## InfoWIN Touch

Das InfoWIN Touch ab Software 2 schreibt jede Abfrage von außen in ein
Protokoll im Arbeitsspeicher. Das Protokoll wächst mit jeder Abfrage, und von
außen lässt es sich nicht leeren. Sobald der Speicher knapp wird, bleibt die
Anzeige schwarz oder die Steuerung fällt aus. HeatNexus erkennt das Gerät bei
der Einrichtung an der Auskunft der Steuerung, zählt seine eigenen Abfragen
mit und meldet, wann ein Neustart fällig ist. Den Abruf hält HeatNexus dabei
nie von selbst an.

### Neustart

Leer wird das Protokoll erst, wenn das Touch stromlos war. „Neu Starten“ im
Menü des Touch genügt nicht, weil es nur die Anzeige neu startet. Ein
eingebautes Touch wird über den Hauptschalter des Kessels stromlos; für das
Aus- und Einschalten gilt die Anleitung des Kessels.

Ab etwa 20 MB gezählter Protokollgröße erscheint unter *Einstellungen →
System → Reparaturen* der Hinweis „Protokoll des InfoWIN Touch wird voll“, ab
etwa 30 MB ein zweiter, dringender. Sobald das Touch stromlos war, bestätigt
man den Hinweis dort, und HeatNexus zählt von vorn. Auch nach dem Hinweis
fragt HeatNexus weiter ab. Wer ihn übergeht, riskiert, dass die Anzeige
ausfällt.

Nach einer neuen Einrichtung ist nicht bekannt, wie voll das Protokoll schon
ist, weil HeatNexus nur die eigenen Abfragen zählt. Deshalb bittet dort ein
weiterer Hinweis darum, das Touch einmal stromlos zu machen und das zu
bestätigen.

Der Sensor **Neustart-Hinweis** am Gerät „Steuerung“ nennt das voraussichtliche
Datum des Hinweises, etwa für eine Erinnerung per Automation.

> **Software 2.x:** Ein InfoWIN Touch mit Software 2.x startet nicht
> verlässlich von selbst neu. Nach dem Hinweis muss die Heizung deshalb kurz
> stromlos gemacht werden, auch wenn die Anzeige noch läuft. Die Einrichtung nennt den
> Softwarestand und weist an einem solchen Gerät eigens darauf hin. Auch bei
> neuerer Software verlässt sich HeatNexus nicht darauf, dass das Gerät von
> selbst neu startet.

### Laufzeit bis zum Hinweis

Am Touch gilt nach der Einrichtung der Schongang mit 60 Tagen bis zum Hinweis.
Der letzte Schritt der Einrichtung nennt, wie viele Abfragen ein Durchlauf
braucht und wie oft HeatNexus damit Messwerte und Einstellwerte liest. Diese
Zahlen sind aus den Funktionen der Anlage geschätzt.

Ändern lässt sich das in den Einstellungen unter „Abruf“. Eine Liste verbindet
dort Profil und Laufzeit: Schongang mit 7, 14, 30, 60 oder 120 Tagen,
Standard oder Individuell. Jede Zeile nennt, wie oft
HeatNexus damit Messwerte, Betriebswerte und Einstellwerte liest. Dort stehen auch die bisher gezählten Abfragen und das
Datum des Hinweises.

Im Schongang wählt man die Laufzeit, und der Abstand der Durchläufe folgt.
HeatNexus streckt ihn so weit, dass die gezählten Abfragen bis zum gewählten
Tag unter der Schwelle des Hinweises bleiben. Das Abfrageintervall gilt dabei nur
als Untergrenze. Messwerte liest HeatNexus dann in jedem Durchlauf,
Betriebswerte in jedem vierten und Einstellwerte in jedem dreißigsten.

Je kürzer die Laufzeit, desto frischer sind die Werte: 14 statt 60 Tage machen
sie rund viermal so frisch. Der Abstand wächst höchstens auf eine Stunde. Reicht
das für die gewählte Laufzeit nicht, nennt die Liste, wie viele Tage erreichbar
sind.

Einrichtung, Einlesen, Schreiben und Nachlesen zählen mit, strecken den
Abstand aber nicht. Einen Wert, der in Home Assistant gestellt wird, liest
HeatNexus deshalb sofort nach, auch wenn Einstellwerte sonst selten an der
Reihe sind.

Im Standard gilt das Abfrageintervall wie an jeder anderen Steuerung.
HeatNexus zählt auch dann mit und meldet den Neustart, streckt aber nichts. Die
Liste nennt, nach wie vielen Tagen der Hinweis dann ungefähr kommt.

Welches Gerät wie viele Abfragen braucht, zeigt die Karte
[„Abruf“](#abruf-im-reiter-wartung) im Reiter „Wartung“.

### Modbus TCP

Ein InfoWIN Touch ab Software 3.3.0 bietet neben HTTP auch Modbus TCP an. Für die
Versionen 3.1.0 bis 3.2.0 gibt es dafür bei Windhager eine eigene Software. Für
einen Teil der Werte sieht Windhager dort ein Register vor. HeatNexus liest diese
Werte über Modbus, sobald der Server am Touch läuft. Damit braucht jeder Abruf
weniger Abfragen über HTTP, und im Schongang kommen die Werte öfter. Erkennung,
Texte, Menüs und das Schreiben bleiben bei HTTP.

So schaltest du den Server am Touch ein:

1. Unter *Grundeinstellungen → Modbus TCP* den Server einschalten.
2. Beim ersten Mal „Register-Mapping initialisieren“ wählen. Dabei vergibt das
   Touch alle Register neu. Ein anderes Gerät, das schon über Modbus liest, muss
   danach neu eingestellt werden.

HeatNexus erkennt den Server innerhalb einer Stunde. Ob Modbus läuft oder was
noch fehlt, steht in der Karte [„Abruf“](#abruf-im-reiter-wartung) und in den
Einstellungen unter „Verbindung“. Zwei Felder gehören dazu:

- **Werte über Modbus TCP lesen:** Mit „Automatisch“ nutzt HeatNexus den Server,
  sobald er läuft. Mit „Aus“ kommen alle Werte über HTTP.
- **Port für Modbus TCP:** Das Feld steht unter „Erweitert“ und bleibt leer, wenn Home Assistant das Touch
  direkt erreicht. Bei einer Weiterleitung im Router gehört hier der Port hinein,
  den der Router für Modbus TCP weiterleitet.

Ist Modbus nicht erreichbar, liest HeatNexus die Werte über HTTP.

## Die erste Minute

Nach dem Einrichten entsteht zuerst ein Grundstock an Entitäten. Danach liest
HeatNexus die Anlage im Hintergrund ein; je nach Anlage dauert das 30 bis 120
Sekunden, und in dieser Zeit kommen laufend Entitäten dazu. Direkt nach dem
Einrichten sind also erst wenige Werte zu sehen. Der Stand wird gespeichert und
ist nach einem Neustart sofort da.

## Was zusätzlich angelegt wird

| Schalter | Vorgabe | Wirkung |
|---|---|---|
| Dashboard | aus | Legt das mitgelieferte Dashboard an. Es wird bei jedem Öffnen neu gebaut. |
| HeatNexus-Panel | an | Die HeatNexus-Seite in der Seitenleiste. |
| Erklärungen | an | Die „?"-Knöpfe in der eigenen Oberfläche. |
| Systemuhr und Systemdatum | aus | Uhrzeit und Datum der Steuerung als eigene Entitäten. |
| Meldung beim Einlesen | aus | Benachrichtigung, während die Anlage gelesen wird. |
| Werte vom LON-Bus lesen | je nach Gerät | Liest einen zweiten Adressraum mit. Bringt nur dort zusätzliche Werte, wo die Steuerung auf dem normalen Weg wenig meldet. |
| Zusatzwerte | Laufzeit, Zähler | Abgeleitete Werte, gruppenweise an- und abwählbar. |
| Automations-Vorlagen | alle | Welche Blueprints mitgeliefert werden. |

## Wärmequellen ohne Anschluss an die Steuerung

Eine Solaranlage, ein Heizstab oder eine Fernwärmeübergabe meldet der
Windhager-Steuerung nichts. Wer solche Werte in Home Assistant hat, legt sie in
den [Einstellungen](#einstellungen-im-panel) unter „Wärmequellen“ an, bis zu acht
je Steuerung. Dort lassen sie sich auch ändern und entfernen. Jede Quelle wird ein
eigenes Gerät. Derselbe Weg besteht unter *Einstellungen → Geräte & Dienste →
HeatNexus → Gerät hinzufügen*.

Je Quelle werden angegeben:

- **Name** und **Bauart** (Solaranlage, Heizstab, Wärmepumpe, Kessel, Fernwärme oder
  sonstige Quelle, Ofen). Die Bauart wählt das Symbol und den Platz im Schaubild:
  - **Heizstab:** liegt auf der Pufferzeichnung. Alles Übrige bekommt einen
    eigenen Kasten.
  - **Ofen:** ein Kachel-, Kamin- oder Scheitholzofen, der den Raum heizt und nicht
    den Puffer. Er steht deshalb ganz hinten, ohne Leitung. Ein wasserführender
    Ofen gibt seine Wärme an den Puffer ab und gehört zu „Fernwärme oder sonstige
    Quelle“.
  - **Wärmepumpe:** erscheint wie die AeroWIN, mit Lüfter und Betriebslampe. Das
    gilt auch für eine sonstige Quelle mit „Wärmepumpe“ im Namen.
  - **Kessel:** für einen Kessel, den die Steuerung nicht als eigenes Gerät führt,
    etwa hinter dem Pufferlademodul. Die Zeichnung folgt der Kesselart in den
    Einstellungen der Steuerung, sofern die Anlage keinen eigenen Kessel hat. Als Bedingung
    eignet sich der Ausgang „Brenner“ des Pufferspeichers. Er meldet die
    Anforderung an den Kessel, nicht dessen Betrieb. Als Rücklauf eignet sich die
    Rücklauftemperatur des Pufferspeichers.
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

Bei Kessel und Ofen fragt der zweite Schritt zusätzlich zwei freiwillige Angaben
ab:

- **Säcke zählen** nimmt die Sackgrößen in kg, getrennt durch Strichpunkt, etwa
  `15; 12,5`. Für jede Größe legt HeatNexus eine Taste „Sack … kg eingefüllt“
  an. Ein Druck bucht einen Sack als Verbrauch, und der Vorrat im Lager sinkt um
  sein Gewicht.
- **Reinigung nach Betriebsstunden** nimmt das Intervall bis zur Reinigung, wie
  es das Gerät angibt. HeatNexus zählt dafür nur die Zeit, in der die
  Wärmelieferung an ist; Zeiten ohne Home Assistant fehlen. Neuere FireWIN
  rechnen die Reinigung aus der Brennstoffmenge, deshalb ist der Zähler dort
  eine Näherung.

Daraus entsteht je Quelle ein eigenes Gerät mit einer Entität
*Wärmelieferung*. Sie erscheint im Schaubild, in der Übersicht der eigenen
Oberfläche und lässt sich wie jede andere Entität in Automationen verwenden.

## Strompreis

An einer Wärmepumpe oder einem Hybridmanager rechnet HeatNexus mit deinem Strompreis. Trage
ihn in den Einstellungen unter „Strompreis“ ein, als festen Preis oder als Entität. Er gilt für
alle Anlagen. Welche Karten damit in der Auswertung erscheinen, steht unter
[Strompreis und Heizkosten](#strompreis-und-heizkosten).

Für einen Preis, der sich stündlich ändert, eignen sich diese Quellen:

| Quelle | Was du einträgst |
|---|---|
| Nord Pool, Tibber | den Preissensor der Integration; die Preise des Tages holt HeatNexus dort selbst |
| EPEX Spot | den Sensor mit dem Marktpreis |
| andere | einen Sensor mit dem Attribut `data` und den Preisen des ganzen Tages in ct/kWh, €/kWh oder €/MWh |

Liefert die Entität den Marktpreis, kommen Zuschlag und Steuer dazu. Bei Tibber ist es schon der
Endpreis.

### Preis an den Hybridmanager übergeben

Der Hybridmanager der BioWIN Hybrid vergleicht im Eco-Betrieb, ob Strom oder Pellets günstiger
sind. Mit „Strompreis an den Hybridmanager übergeben (Vorschau)“ schreibt HeatNexus dafür einmal
am Tag das Mittel des Tages als Tarif in die Steuerung. Ab Werk ist das aus. Das Zeitprogramm
Stromtarife muss die ganze Woche denselben Tarif nutzen.

Die Ersparnis liegt meist unter 1 %, und der Kessel startet öfter. Beim Ausschalten und beim
Entfernen der Steuerung stellt HeatNexus den alten Preis wieder ein. Gelingt das nicht, nennt ihn
ein Hinweis unter *Einstellungen → System → Reparaturen*.

## Energy Pilot der Wärmepumpe

Mit dem Energy Pilot läuft die Wärmepumpe bevorzugt, wenn Strom günstig ist,
etwa bei PV-Überschuss oder niedrigem Strompreis. Ist er an der Wärmepumpe
noch nicht aktiv, steht im letzten Schritt der Einrichtung der Haken „Energy
Pilot aktivieren“. Die Umstellung beginnt, sobald die Einrichtung abgeschlossen
ist. HeatNexus schaltet die Wärmepumpe dafür kurz aus und wieder ein, sie steht
dabei bis zu 20 Minuten.
Ist der Energy Pilot schon aktiv, ändert HeatNexus daran nichts. Später zeigt
und startet die Entität „Energy Pilot aktivieren“ die Umstellung.

Strompreise aus Home Assistant liefert HeatNexus unter diesen Voraussetzungen:

- In den Einstellungen unter „Erweitert“ ist „Strompreise an den Energy Pilot liefern
  (Vorschau)“ eingeschaltet. Ohne diesen Haken schreibt HeatNexus nichts.
- Unter „Preis-Entität“ steht die Quelle, am besten ein Marktpreis. Geeignete
  Quellen nennt der Abschnitt [Strompreis](#strompreis).
- „Energy Pilot aktivieren“ steht auf „Ja“ und „Betriebswahl Energy Pilot“ auf
  „Variable Stromtarife“ oder „PV-Überschuss und variable Stromtarife“.

HeatNexus schreibt dann jede Minute den Preis der laufenden Stunde, die
Preiskategorie und das Tagesminimum. Nimmt die Wärmepumpe den Preis nicht an,
liefert HeatNexus keine Preise mehr, stellt die Preiskategorie auf „Mittel“ und
meldet das unter *Einstellungen → System → Reparaturen*.

Der Sensor **Preisquelle** am Gerät der Wärmepumpe nennt, woher sie ihre
Preise hat: „Home Assistant“, „Bediengerät“, „Keine“ oder „Lieferung aus“.
Hat das Bediengerät selbst einen Tarif oder keinen Tarifdienst, liefert
HeatNexus keine Preise.

Preise der Anlage, etwa je kWh, tragen die Währung, die die Anlage unter
„Währung“ führt. Nennt sie keine, gilt die Währung von Home Assistant.

## Darstellung

- **Sprache** wirkt auf zweierlei. Die Namen der Datenpunkte kommen dann aus
  dem Textwerk der Steuerung oder aus den Herstellerdaten. Die eigene
  Oberfläche, das Dashboard, das Schaubild und die Störungstexte gibt es auf
  Deutsch, Englisch und Niederländisch; in jeder anderen Sprache von Home
  Assistant erscheinen sie englisch. `Automatisch` richtet beides nach Home
  Assistant.

  Zwei Dinge ändern sich dabei nicht. Die Bezeichner der Entitäten
  (`sensor.kesseltemperatur_ist`) vergibt Home Assistant einmal und behält sie;
  daran hängen Verlauf und Automationen. Wer einen davon übersetzt haben will,
  ändert ihn einzeln in den Entitätseinstellungen. Und die neuen Namen der
  Datenpunkte erscheinen erst nach einem Neustart — die Oberfläche dagegen
  sofort.
- **Außentemperatur** — welche Entität in der Kopfzeile der eigenen Oberfläche
  gilt. Leer heißt: HeatNexus sucht sie sich in der Anlage. Nötig, weil der
  Außenfühler oft an einem anderen Gerät hängt als an dem, das ihn meldet.
- **Wärmeerzeuger (Schaubild)** wirkt nur auf die Zeichnung im Schaubild und gilt für die
  Kessel dieser Steuerung. `Automatisch erkennen` leitet sie je Kessel aus Brennstoff und
  Funktionsnamen ab. Mit der Auswahl lässt sich eine falsch erkannte Zeichnung
  korrigieren.
- **Kesselwert (Schaubild)** legt den zweiten Wert am Kessel fest: Kesselleistung
  oder Brennkammertemperatur.

## Eco und Comfort

Beides ist dieselbe befristete Übersteuerung, die auch das Bediengerät
schreibt. Die Anlage kennt nur **einen** Übersteuerungswert; ob er Eco oder
Comfort heißt, entscheidet sie daran, ob er unter oder über dem Sollwert des
Zeitprogramms liegt. In den Einstellungen unter „Oberfläche“ sind je eine Temperatur
und eine Dauer einstellbar, Vorgabe 10 °C und 22 °C, jeweils 180 Minuten.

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
