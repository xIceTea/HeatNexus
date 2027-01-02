# Installation und Einrichtung

## Installation
{: #installation}

1. Öffne in Home Assistant *Einstellungen → Marketplace* und suche nach HeatNexus. Bis
   Home Assistant 2026.10 heißt der Katalog HACS.
2. Wähle **Herunterladen**. Mit HACS startest du Home Assistant danach neu.
3. Füge unter *Einstellungen → Geräte & Dienste* die Integration HeatNexus hinzu.
4. Gib die Adresse der Steuerung und ihr Passwort ein, ab Werk `123`.

Ohne Marketplace oder HACS kopierst du den Ordner `custom_components/heatnexus/` aus dem
[Release](https://github.com/xIceTea/HeatNexus/releases/latest) in den
Konfigurationsordner und startest Home Assistant neu.

Ob deine Heizung dabei ist, steht unter [Unterstützte Anlagen](ANLAGEN).

## Ablauf

Nach Adresse und Passwort zeigt HeatNexus, was es gefunden hat. Dort kannst du noch
festlegen:

- **Name der Steuerung** steht vor jedem Gerät, etwa „Keller · Pufferspeicher“.
  Vorbelegt ist „Anlage 1“, besser ist ein Ort wie „Keller“.
- **Energy Pilot aktivieren** erscheint nur an einer Wärmepumpe, an der er noch
  nicht läuft, siehe [Energy Pilot](#energy-pilot).
- **Weitere Steuerung hinzufügen** führt zum ersten Schritt zurück, etwa für ein
  Nebengebäude. Ein Eintrag kann bis zu sechs Steuerungen führen.

Alles andere hat eine Vorgabe und lässt sich später in den
[Einstellungen](#einstellungen-im-panel) ändern.

### Kessel ohne Netzwerkanschluss

Ältere Kessel haben oft ein Bediengerät ohne Netzwerkanschluss. Viele davon haben stattdessen einen
LON-Bus, den die [LON-Bridge](lon-bridge/) mitlesen soll. Sie ist noch an keiner Heizung erprobt.

<a id="die-erste-minute"></a>

HeatNexus legt zuerst einige Entitäten an und liest dann die Anlage im Hintergrund ein.
Das dauert meist bis zu zwei Minuten, bei älteren Steuerungen länger. In dieser Zeit
kommen laufend Entitäten dazu.

## Zugang

Du brauchst die **IP-Adresse der Steuerung** und das Passwort ihrer Weboberfläche. Öffne
`http://<IP der Anlage>` im Browser. Erscheint die Weboberfläche von InfoWIN Touch oder
InfoWIN Plus, stimmt die Adresse. Ein Konto bei Windhager ist nicht nötig.

### Welches Passwort

Ab Werk kennt die Steuerung zwei Zugänge:

| Zugang | Passwort ab Werk |
|---|---|
| `USER` | `123` |
| `Service` | `123` |

HeatNexus fragt nur das Passwort ab und meldet sich als `USER` an. Lehnt die Steuerung
`USER` ab, versucht HeatNexus es einmal mit `Service`. Lehnt sie beide ab, erscheint das
Feld „Benutzername“ für einen geänderten Namen.

### Passwort herausfinden

Wurde das Passwort an der Anlage geändert, findest du es so heraus:

1. **Am Gerät nachsehen.** Am InfoWIN Touch steht es unter *Passwort* im Klartext.
2. **In der Weboberfläche der Anlage.** Öffne `http://<IP der Anlage>`, melde dich
   an und sieh unter *Passwort* nach. Es ist dasselbe Passwort wie am Gerät.
3. **Über Windhager Connect**, falls die Anlage dort registriert ist. Melde dich an
   und wähle die Anlage aus. Die Adresse endet dann auf `/management`. Ersetze
   dieses Wort durch `settings`:

   ```text
   https://connect.windhager.com/systems/<Kennung der Anlage>/management
   https://connect.windhager.com/systems/<Kennung der Anlage>/settings
   ```

   Auf der Einstellungsseite steht das Webserver-Passwort im Klartext.

### Passwort ändern
{: #passwort-ndern}

Das Passwort änderst du am InfoWIN Touch oder in der Weboberfläche unter *Passwort*.
Trage es danach auch in Home Assistant ein: im Dialog „Passwort erneuern“ unter
*Einstellungen → Geräte & Dienste* oder in HeatNexus unter *Einstellungen →
Verbindung → Adresse und Zugang*. Sonst meldet die Integration eine abgelehnte
Anmeldung.

> **Anlage bei Windhager Connect registriert? Dann das Passwort nur ablesen, nicht
> ändern.** Connect meldet sich mit demselben Passwort an der Steuerung an und erreicht
> die Anlage nach einer Änderung am Gerät nicht mehr. Auch die App funktioniert dann
> nicht.

> **Anmeldung nach dem Verbinden mit Windhager Connect oder myComfort abgelehnt?**
> Windhager vergibt beim ersten Verbinden ein eigenes Passwort, und die Werksangabe
> gilt nicht mehr. Lies das neue Passwort auf einem der drei Wege oben ab und trage es
> in Home Assistant im Dialog „Passwort erneuern“ ein. Danach laufen App und HeatNexus
> nebeneinander.

### Port

Im Heimnetz ist nichts einzutragen, die Weboberfläche liegt auf Port 80.

Lässt ein Router zwischen Home Assistant und dem Bediengerät Port 80 nicht durch,
brauchst du dort eine Portweiterleitung. Richte sie von einem freien Port, etwa
8080, auf Port 80 des Bediengeräts ein. Trage dann bei „IP-Adresse der Steuerung“
die Adresse des Routers ein und unter „Anderer Port“ den gewählten Port. Im Browser
erscheint die Weboberfläche dann unter `http://<IP des Routers>:8080`.

Gehört der Router zur Heizungsanlage und kennst du seinen Zugang nicht, richtet der
Heizungsbauer die Weiterleitung ein.

### Was vom Bediengerät abhängt
{: #was-vom-bediengert-abhngt}

| | InfoWIN Touch 0.10 | InfoWIN Touch ab 2 | InfoWIN Plus |
|---|---|---|---|
| Meldungsliste lesen | geprüft | abgeleitet | abgeleitet |
| Zurücksetzen schließt die Meldung am Bediengerät | geprüft | abgeleitet | nein, eigene Anzeige |
| Störung am Kessel zurücksetzen | nein | abgeleitet | abgeleitet |
| Eine Anforderung aus Home Assistant öffnet die Seite am Bediengerät | nein | nein | nein |

„Geprüft“ ist es an einer Anlage. „Abgeleitet“ stammt aus der Bedienoberfläche des
Herstellers und ist an keiner Anlage geprüft.

Ohne Meldungsliste des Bediengeräts sammelt HeatNexus die Meldungen selbst. Fordert Home
Assistant die Lagerraumbefüllung oder den Kaminkehrer an, zeigt das Bediengerät nur die
neue Betriebsart in der Statuszeile. Du beendest den Vorgang dann in Home Assistant mit
der Taste „beenden“.

## Einstellungen
{: #einstellungen-im-panel}

Die Seite „Einstellungen“ steht im Menü oben rechts im HeatNexus-Panel. Auch das
Zahnrad am Eintrag unter *Einstellungen → Geräte & Dienste → HeatNexus* führt
dorthin. Ändern dürfen nur Administratoren.

Je Steuerung gibt es die Bereiche „Verbindung“, „Abruf“, „Werte“, „Wärmequellen“ und an
Kesseln mit Vorrat „Brennstofflager“.
„Strompreis“, „Pelletpreis“, „Oberfläche“ und „Erweitert“ gelten für alle Steuerungen,
einzelne Felder unter „Erweitert“ nur für eine. „Strompreis“ erscheint an Anlagen mit
Wärmepumpe oder Hybridmanager, „Pelletpreis“ an Pelletkesseln.

Die Karte „HeatNexus vervollständigen“ zeigt, was du noch einrichten kannst. Was du nicht
brauchst, kannst du dort ignorieren.

- **Adresse oder Passwort ändern:** Geräte, Entitäten und Verlauf bleiben erhalten.
- **Steuerung entfernen:** HeatNexus entfernt dabei auch die Geräte und Entitäten dieser
  Steuerung.
- **LON-Bridge:** Für die Einrichtung schaltest du die Karte ein, sie führt dann zur
  [Anleitung](lon-bridge/). Sobald eine Bridge gekoppelt ist, steht dort ohne Schalter ihr Zustand.
- **Sondereinstellungen:** Beginnt ein Gesamtzähler nach einer Reparatur wieder bei
  null, lässt sich hier der alte Stand nachtragen, etwa bei Betriebsstunden und
  Brennerstarts. Das geschieht auf eigene Gefahr: Der neue Stand steht dauerhaft in der
  Steuerung und lässt sich nur erhöhen. Unter dem Zähler steht, wer wann etwas
  nachgetragen hat; der neueste Nachtrag lässt sich dort rückgängig machen.

Ist das Panel ausgeschaltet oder antwortet die Steuerung nicht, öffnet das Zahnrad
einen Dialog mit denselben Einstellungen. Das Panel schaltest du dort unter
*Allgemein* wieder ein.

### Zusätzliche Funktionen
{: #was-zusaetzlich-angelegt-wird}

| Schalter | Vorgabe | Wirkung |
|---|---|---|
| Dashboard einrichten | aus | Legt das Dashboard „Heizung“ an. Es wird bei jedem Öffnen neu gebaut. |
| HeatNexus-Panel | an | Die HeatNexus-Seite in der Seitenleiste. |
| Erklärungen anzeigen | an | Die Fragezeichen neben Karten und Bedienungen. |
| Systemuhr und Systemdatum anlegen | aus | Uhrzeit und Datum der Steuerung als eigene Entitäten. |
| Beim Einlesen benachrichtigen | aus | Benachrichtigung, während die Anlage gelesen wird. |
| Werte vom LON-Bus lesen | je nach Gerät | Liest einen zweiten Adressraum mit. Bringt nur dort zusätzliche Werte, wo die Steuerung auf dem normalen Weg wenig meldet. |
| Zusatzwerte | Laufzeit, Zähler | Abgeleitete Werte, gruppenweise an- und abwählbar. |
| Automations-Vorlagen | alle | Welche Blueprints mitgeliefert werden. |

## Bedienebenen

Die Steuerung ordnet jeden Datenpunkt einer Ebene zu, wie am InfoWIN Touch:

| Ebene | Was darin steckt | Vorgabe |
|---|---|---|
| Infoebene | Messwerte und Zustände | an |
| Betreiberebene | Betriebswahl, Sollwerte, Zeitprogramme | an |
| Serviceebene | Heizkurve, Grenzwerte, Estrichprogramm | an, Entitäten deaktiviert |
| Werksebene | Verbrennungsregelung, Zündung, Antriebe | aus |

Deaktivierte Entitäten stehen in der Geräteübersicht und kosten keinen Abruf, bis du sie
aktivierst.

In den [Einstellungen](#einstellungen-im-panel) unter „Werte“ wählst du den Umfang:

- **Für den Alltag** ist die Vorgabe aus der Tabelle.
- **Auch Fachparameter** legt die Serviceebene sofort aktiv an. An einem
  InfoWIN Touch kostet das rund ein Drittel mehr Abfragen.
- **Auch Herstellerparameter** nimmt die Werksebene dazu.

Der Schalter **Service- und Werksebene bedienbar machen** erlaubt das Schreiben auf
diesen Ebenen. Ohne ihn sind sie nur lesbar.

Zum Nachsehen oder für eine einzelne Änderung an der Serviceebene brauchst du beides
nicht. Dafür gibt es im Panel die [Menüansicht](OBERFLAECHE#ebene-auf-zeit).

**Entitäten einer abgewählten Ebene löscht HeatNexus.** Liefert die Anlage einen
Datenpunkt nicht mehr, wird die Entität dagegen nur deaktiviert. Name, Bereich und
Verlauf bleiben dann erhalten.

## Abruf

HeatNexus fragt die Steuerung in Durchläufen ab. Das **Abfrageintervall** legt fest, wie
oft ein Durchlauf beginnt: einstellbar zwischen **60 und 300 Sekunden**, Vorgabe 60. Das
Feld steht in den Einstellungen unter „Erweitert“. Ein kürzeres Intervall bringt wenig,
weil die Steuerung Anfragen nacheinander beantwortet.

Nicht jeder Wert ist in jedem Durchlauf an der Reihe:

| Klasse | Ziel | Was dazugehört |
|---|---|---|
| schnell | jeder Durchlauf, im Schongang ohne Touch 2 min | Thermostate, Temperaturen, Pumpen, Betriebsphase, Meldungen |
| mittel | 2 min, im Schongang ohne Touch 5 min | Einstellwerte im Profil „Standard“ und alles Übrige |
| träge | 15 min | Zähler, Laufzeiten, träge Einheiten, deaktiviert angelegte Werte, in den Profilen „Schongang“ und „Individuell“ auch die Einstellwerte |

Softwarestand und Gerätetyp liest HeatNexus beim Start und danach einmal am Tag.
Deaktivierte Entitäten kosten keine Abfrage. Schalte deshalb ab, was du nicht brauchst.

### Profil: Standard, Schongang oder Individuell

Jede Steuerung hat ein eigenes Profil. Es steht in den Einstellungen unter „Abruf“. An
einem [InfoWIN Touch](#infowin-touch) gilt ab Werk der Schongang, an jeder anderen
Steuerung der Standard.

- **Standard** liest Einstellwerte im mittleren Takt, beim Abfrageintervall
  von 60 Sekunden also alle 2 Minuten.
- **Schongang** liest Messwerte alle 2, Betriebswerte alle 5 und Einstellwerte
  alle 15 Minuten. Am InfoWIN Touch richtet sich der Takt nach der
  [Laufzeit bis zum Hinweis](#laufzeit-bis-zum-hinweis). Berechnete Sollwerte und die
  Nennleistung liest er ebenfalls seltener. Den Alarmcode des Kessels übernimmt er aus
  der Meldungsliste des Bediengeräts, sofern es eine führt.
- **Individuell** nimmt eigene Minuten: 1 bis 30 für Messwerte, bis 60 für
  Betriebswerte und bis 180 für Einstellwerte. Betriebswerte liest HeatNexus
  höchstens so oft wie Messwerte und Einstellwerte höchstens so oft wie
  Betriebswerte. Ein kürzerer Wert wird beim Speichern angehoben.

Ab 2 Minuten für Messwerte entfällt in der Auswertung die Dauer von Zündphase und
Ausbrand, weil der Abstand dafür zu groß ist.

Auch im Schongang bleiben die Werte des Thermostats und die Werte, aus denen
die Automatik entscheidet, im Takt der Messwerte. Im mittleren Takt bleiben Einstellwerte,
die auch die Steuerung oder ihr Programm umstellt: Betriebswahl, Freigabe der
Warmwasser-Einmalladung, Urlaubsprogramm, Eco/Comfort-Temperatur, Modus der
Zirkulationspumpe und an der BioWIN die Sonden 1 bis 8.

### Nach dem Stellen

Stellst du einen Wert in Home Assistant, zeigt HeatNexus ihn sofort an und liest ihn bei
der Steuerung nach, bis zu sechsmal im Abstand von drei Sekunden. Das gilt in jedem Profil
und auch für Automatik und Aktionen.

Eine Änderung am Bediengerät oder in der Windhager-App erscheint erst mit dem nächsten
Durchlauf ihrer Klasse, im Schongang also bis zu 15 Minuten später, an einem InfoWIN Touch
auch noch später.

## InfoWIN Touch

Das InfoWIN Touch ab Software 2 schreibt jede Abfrage von außen in ein Protokoll im
Arbeitsspeicher. Von außen lässt es sich nicht leeren. Sobald der Speicher knapp wird,
bleibt die Anzeige schwarz oder die Steuerung fällt aus. HeatNexus zählt seine eigenen
Abfragen mit und meldet, wann ein Neustart fällig ist. Den Abruf hält HeatNexus nie von
selbst an.

### Neustart

Leer wird das Protokoll erst, wenn das Touch stromlos war. „Neu Starten“ im
Menü des Touch genügt nicht, weil es nur die Anzeige neu startet. Ein
eingebautes Touch wird über den Hauptschalter des Kessels stromlos; für das
Aus- und Einschalten gilt die Anleitung des Kessels.

Ab etwa 20 MB gezählter Protokollgröße erscheint unter *Einstellungen →
System → Reparaturen* der Hinweis „Protokoll des InfoWIN Touch wird voll“, ab
etwa 30 MB ein zweiter, dringender. Bestätige den Hinweis dort, sobald das Touch
stromlos war. HeatNexus zählt dann von vorn.

Nach einer neuen Einrichtung ist nicht bekannt, wie voll das Protokoll schon ist.
Deshalb bittet dort ein weiterer Hinweis darum, das Touch einmal stromlos zu machen und
das zu bestätigen.

Der Sensor **Neustart-Hinweis** am Gerät „Steuerung“ nennt das voraussichtliche
Datum des Hinweises, etwa für eine Erinnerung per Automation.

> **Software 2.x:** Ein InfoWIN Touch mit Software 2.x startet nicht
> verlässlich von selbst neu. Nach dem Hinweis muss die Heizung deshalb kurz
> stromlos gemacht werden, auch wenn die Anzeige noch läuft. Die Einrichtung nennt den
> Softwarestand und weist an einem solchen Gerät eigens darauf hin. Auch bei
> neuerer Software verlässt sich HeatNexus nicht darauf, dass das Gerät von
> selbst neu startet.

### Laufzeit bis zum Hinweis

Am Touch gilt nach der Einrichtung der Schongang mit 60 Tagen bis zum Hinweis. In den
Einstellungen unter „Abruf“ wählst du 7, 14, 30, 60 oder 120 Tage, Standard oder
Individuell. Jede Zeile nennt, wie oft HeatNexus damit die Werte liest. Dort stehen auch
die bisher gezählten Abfragen und das Datum des Hinweises.

Aus der Laufzeit berechnet HeatNexus den Abstand der Durchläufe. Bei 14 statt 60 Tagen
liest es rund viermal so oft. Der Abstand wächst höchstens auf eine Stunde. Reicht das
für die gewählte Laufzeit nicht, nennt die Liste, wie viele Tage erreichbar sind.
Messwerte liest HeatNexus in jedem Durchlauf, Betriebswerte in jedem vierten und
Einstellwerte in jedem dreißigsten.

Einrichtung, Einlesen, Schreiben und Nachlesen zählen mit, strecken den Abstand aber
nicht. Im Standard gilt das Abfrageintervall wie an jeder anderen Steuerung; HeatNexus
zählt auch dann mit und meldet den Neustart.

Wie viele Abfragen jedes Gerät braucht, zeigt die Karte
[„Abruf“](OBERFLAECHE#abruf-im-reiter-wartung) im Reiter „Wartung“.

### Modbus TCP

Ein InfoWIN Touch ab Software 3.3.0 bietet neben HTTP auch Modbus TCP an. Für die
Versionen 3.1.0 bis 3.2.0 gibt es dafür bei Windhager eine eigene Software. Einen Teil der
Werte liest HeatNexus dann über Modbus, sobald der Server am Touch läuft. Das spart
Abfragen über HTTP, und im Schongang kommen die Werte öfter.

So schaltest du den Server am Touch ein:

1. Unter *Grundeinstellungen → Modbus TCP* den Server einschalten.
2. Beim ersten Mal „Register-Mapping initialisieren“ wählen. Dabei vergibt das
   Touch alle Register neu. Ein anderes Gerät, das schon über Modbus liest, muss
   danach neu eingestellt werden.

HeatNexus erkennt den Server innerhalb einer Stunde. Lade HeatNexus nach einem
Software-Update des Touch einmal neu, damit die neue Version gilt. Ob Modbus läuft oder
was noch fehlt, steht in den Einstellungen unter „Verbindung“. Dort stehen auch zwei
Felder:

- **Werte über Modbus TCP lesen:** Mit „Automatisch“ nutzt HeatNexus den Server,
  sobald er läuft. Mit „Aus“ kommen alle Werte über HTTP.
- **Port für Modbus TCP:** Das Feld bleibt leer, wenn Home Assistant das Touch direkt
  erreicht. Bei einer Weiterleitung im Router gehört hier der Port hinein, den der Router
  für Modbus TCP weiterleitet.

Ist Modbus nicht erreichbar, liest HeatNexus die Werte über HTTP.

## Weitere Wärmequellen
{: #waermequellen}

Hängt eine Solaranlage, ein Heizstab oder eine Fernwärmeübergabe nicht an der
Windhager-Steuerung, kannst du die Werte aus Home Assistant übernehmen. Lege die
Quelle in den [Einstellungen](#einstellungen-im-panel) unter „Wärmequellen“ an, bis
zu acht je Steuerung. Jede Quelle wird ein eigenes Gerät mit der Entität
*Wärmelieferung*. Sie erscheint im Schaubild und in der Übersicht und lässt sich in
Automationen verwenden.

Je Quelle gibst du an:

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
- **Bedingung:** wann die Quelle Wärme liefert. Zur Wahl stehen ein Zustand („an“),
  eine Schwelle (ab diesem Wert) und die Differenz zweier Entitäten, etwa Kollektor
  minus Puffer. Dazu wählst du die Entität, die darüber entscheidet.

Der zweite Schritt fragt nur ab, was zur gewählten Bedingung gehört:

- Beim **Zustand** die Zustände, in denen die Quelle Wärme liefert. Meldet die
  Entität Text statt „an“ und „aus“, musst du sie auswählen. Mit „Solaranlage aktiv“
  gilt dann genau dieser Text als liefernd, jeder andere als aus. Fehlt ein Zustand
  in der Liste, kannst du ihn eintragen.
- Bei **Schwelle** und **Differenz** den Ein- und den Ausschaltwert getrennt.
  Bleibt der Ausschaltwert leer, gilt derselbe Wert für beides. Die Anzeige wechselt
  dann im Grenzbereich ständig.

Bei Kessel und Ofen kommen zwei freiwillige Angaben dazu:

- **Säcke zählen** nimmt die Sackgrößen in kg, getrennt durch Strichpunkt, etwa
  `15; 12,5`. Für jede Größe legt HeatNexus eine Taste „Sack … kg eingefüllt“
  an. Ein Druck bucht einen Sack als Verbrauch, und der Vorrat im Lager sinkt um
  sein Gewicht.
- **Reinigung nach Betriebsstunden** nimmt das Intervall bis zur Reinigung, wie
  es das Gerät angibt. HeatNexus zählt dafür nur die Zeit, in der die
  Wärmelieferung an ist; Zeiten ohne Home Assistant fehlen. Neuere FireWIN
  rechnen die Reinigung aus der Brennstoffmenge, deshalb ist der Zähler dort
  eine Näherung.

## Strompreis

An einer Wärmepumpe oder einem Hybridmanager rechnet HeatNexus mit deinem Strompreis.
Trage ihn in den Einstellungen unter „Strompreis“ ein, als festen Preis oder als Entität.
Er gilt für alle Anlagen und erscheint in der
[Auswertung](OBERFLAECHE#strompreis-und-heizkosten).

Für einen Preis, der sich stündlich ändert, eignen sich diese Quellen:

| Quelle | Was du einträgst |
|---|---|
| Nord Pool, Tibber | den Preissensor der Integration; die Preise des Tages holt HeatNexus dort selbst |
| EPEX Spot | den Sensor mit dem Marktpreis |
| andere | einen Sensor mit dem Attribut `data` und den Preisen des ganzen Tages in ct/kWh, €/kWh oder €/MWh |

Liefert die Entität den Marktpreis, kommen Zuschlag und Steuer dazu. Bei Tibber ist es
schon der Endpreis.

### Preis an den Hybridmanager übergeben
{: #preis-an-den-hybridmanager-bergeben}

Der Hybridmanager der BioWIN Hybrid vergleicht im Eco-Betrieb, ob Strom oder Pellets
günstiger sind. Mit „Strompreis an den Hybridmanager übergeben (Vorschau)“ schreibt
HeatNexus dafür einmal am Tag das Mittel des Tages als Tarif in die Steuerung. Ab Werk ist
das aus. Das Zeitprogramm Stromtarife muss die ganze Woche denselben Tarif nutzen.

Die Ersparnis liegt meist unter 1 %, und der Kessel startet öfter. Beim Ausschalten und
beim Entfernen der Steuerung stellt HeatNexus den alten Preis wieder ein. Gelingt das
nicht, nennt ihn ein Hinweis unter *Einstellungen → System → Reparaturen*.

## Energy Pilot der Wärmepumpe
{: #energy-pilot}

Mit dem Energy Pilot läuft die Wärmepumpe bevorzugt, wenn Strom günstig ist,
etwa bei PV-Überschuss oder niedrigem Strompreis. Du aktivierst ihn im letzten Schritt
der Einrichtung oder später mit der Entität „Energy Pilot aktivieren“. HeatNexus
schaltet die Wärmepumpe dafür kurz aus und wieder ein, sie steht dabei bis zu 20
Minuten.

Strompreise aus Home Assistant liefert HeatNexus unter diesen Voraussetzungen:

- In den Einstellungen unter „Erweitert“ ist „Strompreise an den Energy Pilot liefern
  (Vorschau)“ eingeschaltet. Ohne diesen Haken schreibt HeatNexus nichts.
- Unter „Preis-Entität“ steht die Quelle, am besten ein Marktpreis, siehe
  [Strompreis](#strompreis).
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

- **Sprache:** `Automatisch` folgt Home Assistant. Oberfläche, Dashboard, Schaubild
  und Störungstexte gibt es auf Deutsch, Englisch und Niederländisch, in jeder
  anderen Sprache erscheinen sie englisch. Die Namen der Datenpunkte kommen aus der
  Steuerung oder aus den Herstellerdaten.

  Nach einem Wechsel ist die Oberfläche sofort umgestellt, die Namen der Datenpunkte
  erst nach einem Neustart. Die Bezeichner der Entitäten
  (`sensor.kesseltemperatur_ist`) bleiben, weil Verlauf und Automationen daran
  hängen. Einzelne Bezeichner kannst du in den Entitätseinstellungen ändern.
- **Außentemperatur:** der Sensor für die Kopfzeile. Bleibt das Feld leer, sucht
  HeatNexus ihn in der Anlage. Wähle ihn selbst, wenn der Außenfühler an einem
  anderen Gerät hängt als an dem, das ihn meldet.
- **Wärmeerzeuger (Schaubild)** ändert nur die Zeichnung der Kessel dieser Steuerung.
  Nutze die Auswahl, wenn `Automatisch erkennen` eine falsche Zeichnung wählt.
- **Kesselwert (Schaubild)** legt den zweiten Wert am Kessel fest: Kesselleistung
  oder Brennkammertemperatur.

Farben und Schriftgrößen stellst du im Panel im Fenster
[„Darstellung“](OBERFLAECHE#fenster-darstellung) ein.

## Eco und Comfort

Eco und Comfort ändern den Sollwert für eine begrenzte Zeit, wie am Bediengerät. Die
Anlage kennt dafür nur **einen** Wert. Liegt er unter dem Sollwert des
Zeitprogramms, heißt er Eco, darüber Comfort. In den Einstellungen unter
„Oberfläche“ sind je eine Temperatur und eine Dauer einstellbar, Vorgabe 10 °C und
22 °C, jeweils 180 Minuten.

## Wenn sich die Anlage ändert
{: #wenn-sich-die-anlage-ndert}

**Nach einer Aktualisierung ist nichts zu tun.** HeatNexus startet mit dem
gespeicherten Stand und gleicht ihn im Hintergrund ab.

Einen **Umbau an der Heizung** erkennt HeatNexus von selbst: Neue und entfernte
Anlagenteile erscheinen ohne Neustart. Die Aktion `heatnexus.rediscover` liest die Anlage
sofort neu ein und meldet, was gefunden wurde.

**Ändert sich die Adresse der Steuerung**, findet Home Assistant sie im Netz und
fragt nach, ob HeatNexus der neuen Adresse folgen soll. Von Hand änderst du Adresse und
Port unter *Neu konfigurieren* im Menü der Integration. Geräte, Entitäten und Verlauf
bleiben dabei erhalten.
