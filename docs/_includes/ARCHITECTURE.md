# Architektur

![Aufbau: die Heizung liefert über HTTP an das Paket client/, das die Descriptor-Liste erzeugt; __init__.py richtet ein, coordinator.py fragt ab, erkennungsstand.py hält den Stand; die Plattformen filtern die Liste nach dem Feld type](assets/aufbau.svg)

## Descriptor-Liste als zentrale Schnittstelle

Das Paket `client/` kapselt das gesamte Gerätewissen und erzeugt flache Beschreibungen:

```python
{
    "id": "0702bb000002-0-0-7-0",  # unique_id: <neuronId>-<fctId>-<gn>-<mn>-<idx>
    "alt_id": "…",  # frühere Kennung, nur für die Umstellung
    "oid": "/1/60/0/0/7/0",
    "name": "Kesseltemperatur Ist",
    "type": "temperature",  # bestimmt die Plattform
    "unit": "°C",
    "device_class": None,
    "state_class": None,
    "category": None,
    "icon": None,
    "min": None,
    "max": None,
    "step": None,
    "write_prot": True,
    "device_id": "0702bb000002-0",  # HA-Gerät
    "device_name": "PuroWIN",
    "fct_type": 25,
}  # Funktionstyp, ordnet das Dashboard
```

Die Kennung hängt an der **`neuronId`** – der Seriennummer des Bausteins, die
jeder Knoten in der Struktur meldet. Sie übersteht einen Adresswechsel der
Anlage; nur wenn ein Knoten keine meldet, tritt die Adresse als Notnagel ein.
Das `alt_id` jedes Deskriptors trägt die frühere, adressgebundene Kennung, mit
der `migration.py` bestehende Registrierungseinträge umschreibt.

Jede Plattform filtert `coordinator.data["devices"]` nach `type`. Eine neue
Plattform benötigt daher nur einen neuen `type` im Client, ein Modul, das darauf
filtert, und den Eintrag in `PLATFORMS`.

Die Felder und ihre Vorgaben stehen an **einer** Stelle
(`client.DESKRIPTOR_VORGABE`); die drei Quellen — kuratierte Tabelle,
Menü-Erkennung, LON-Adressraum — bauen ihre Beschreibung über
`client._deskriptor()`.

## Ablauf beim Start

1. **Cache** – RAM (Reload) → Platte (`Store`, Neustart) → vollständige Discovery.
   Verworfen wird der Stand bei geändertem Umfang (Bedienebenen, Zugang,
   Schalter), bei einem Alter über 30 Tagen oder durch die Aktion
   `heatnexus.rediscover`.

   Eine **neue Fassung der Integration verwirft ihn bewusst nicht**: Das kostete
   nach jeder Aktualisierung einen vollen Neuabzug von 30 bis 120 Sekunden. Der
   gespeicherte Stand wird sofort hergestellt, ein vollständiger Abzug läuft im
   Hintergrund nach und ergänzt, was neu ist.

   Deskriptoren laufen beim Wiederherstellen durch `helpers.messgroesse`.
   Geänderte Einheiten und Geräteklassen wirken damit ohne Neuabzug, eine
   geänderte Plattformauflösung nicht.
2. **Discovery** – `/1` liefert Knoten und Funktionen. Je Funktion entstehen
   Entities aus den kuratierten Tabellen der Gerätemodule (`geraete/`) und aus
   der Geräte-Datenbank (`device_db.json`, Ebenen `info`/`operate`/`service`).
   Heizkreise erhalten zusätzlich eine Climate-Entity, Knoten mit `FE01msg`
   je einen Meldungs- und Klartextsensor.
3. **Metadaten** – jeder Datenpunkt wird einmal gelesen: Typauflösung,
   Wertebereiche, Einheiten und Enum-Listen kommen vom Gerät. Nicht vorhandene
   Datenpunkte werden entfernt, schreibgeschützte als Nur-Lese-Entity angelegt.
4. **Poll-Set** – standardmäßig aktive Entities plus die Climate-Datenpunkte.
   Entities der Serviceebene sind deaktiviert und melden ihre OID erst beim
   Aktivieren zum Polling an.

Die Einrichtung wartet nur auf die Grunddaten (`async_init_basic()`, eigenes
Zeitlimit `INIT_TIMEOUT`, getrennt vom Zeitlimit des Pollings). Der Vollabzug
läuft danach als Hintergrundaufgabe und meldet die zusätzlich gefundenen
Entities nach. Scheitert er oder bleibt er lückenhaft, stellt er den bekannten
Stand wieder her und versucht es nach einer Pause erneut, insgesamt dreimal
(`einlesen.VOLLABZUG_PAUSEN`). Die Meldung „vollständig eingelesen“ erscheint
nur nach einem vollständigen Lauf.

Wird eine Bedienebene abgewählt, werden ihre Entities entfernt und beim
Wiederdazuwählen neu angelegt. Eigene Namen und Bereiche gehen dabei verloren.

## LON-Netzwerkvariablen

Jeder Knoten meldet neben seinen Funktionen einen Bereich `NV's` mit
`fctType -1`: den LON-Adressraum unter `/1/<knoten>/32`. Dort **deutet die
Steuerung die Adresse um** – der Member ist der `nvIndex`, die Gruppe fällt
weg, und die Einträge führen keine `OID`. Deshalb läuft er nicht durch die
gewöhnliche Erkennung, sondern über `client._lese_nv`.

Was ihn wertvoll macht: Die Namen kommen aus den Funktionsblöcken des Bus
(`WET` Wärmeerzeuger, `LX` Kreis, `M` Mischer, `GB` Gebläse, `PMX`
Verbrennungsregler, `OXY` Lambdasonde, `FS` Förderung, `FWN` Wartung) und
bedeuten an jeder Baureihe dasselbe. Eine Anlage, für die es keine kuratierte
Adresstabelle gibt, bekommt darüber trotzdem benannte Werte.

`lon.py` hält die Zuordnung Name → Klarname, Klassen und kanonischer
Schlüssel. Was dort nicht steht, wird trotzdem angelegt: mit dem Namen der
Anlage und ab Werk deaktiviert.

**Die Größe kommt vom Standard, der Begriff aus der Tabelle.** Jeder Eintrag
führt einen `snvtName` – den LonMark-Typ. Er sagt Einheit und Statistikklasse,
ohne dass der Name bekannt sein muss: `SNVT_temp_p` ist eine Temperatur,
`SNVT_count` ein Zählerstand. Damit bekommt auch ein unbenannter Wert eine
brauchbare Anzeige. `SNVT_address` und `SNVT_obj_request` sind Innenleben des
Bus und werden gar nicht erst angelegt; `SNVT_obj_status` bleibt als Diagnose,
weil er an manchen Knoten die einzige Auskunft ist.

Welche Blöcke eine Anlage führt, hängt an der Baureihe, etwa `BUF`
Pufferladung, `RLH` Rücklaufanhebung, `WZP` Zirkulation oder `TVSTPT`
Raumtemperatur. Ein Wert, dessen kanonischer Schlüssel schon
von einem Datenpunkt belegt ist, bleibt ebenfalls deaktiviert – entschieden
wird nach `_apply_metadata`, weil erst dann feststeht, welche Datenpunkte die
Anlage wirklich führt.

Geschrieben wird nichts: `nvi`-Variablen sind Eingänge der Regelung zwischen
den Knoten.

Ein Knoten ohne brauchbare Funktion besteht nur aus diesem Bereich – das
Bedienteil (`MB6611 LOP`) ist so einer. Er bekommt sein eigenes Gerät; Knoten
mit Funktion hängen ihre Netzwerkvariablen an deren Gerät.

## Zeichensatz

Die Steuerung antwortet nicht durchgängig in UTF-8. Eine Antwort, die kein
UTF-8 ist, liest `client._decode` als `cp1252` und als `cp850` (DOS-Codepage)
und nimmt die Deutung mit den meisten Umlauten, bei Gleichstand `cp1252`.
CP1252 liest die Umlaute von CP850 sonst ohne Fehler als Satzzeichen.

## Dashboard

Das Paket `dashboard/` baut die Lovelace-Konfiguration **in Home Assistant** aus der
Geräte- und Entitätsregistrierung und liefert sie fertig aus; bei jedem Öffnen
neu. Die Reihenfolge der Abschnitte kommt aus dem Funktionstyp (`FCT_RANG`:
Kessel, Puffer, Heizkreis, Warmwasser, Zirkulation), unbekannte Typen stehen
hinten. Ein Frontend-Modul gibt es bewusst nicht: Eine Strategie im Browser
steht erst zur Verfügung, wenn die Seite sie geladen hat – nach einem Neustart
ist das nicht der Fall.

## Anlagenschaubild

Das Paket `schema/` setzt das Schaubild aus **SVG-Dateien** in `anlagenteile/`
zusammen und übergibt es als `data:`-URL an eine `picture-elements`-Karte; die
Live-Werte liegen als eigene Marken darüber.

Jede Datei zeichnet ein Bauteil in ein Feld von 200 × 392 mit der Mitte bei
x = 100, dem Vorlauf auf y = 92 und dem Rücklauf auf y = 318. Farben stehen darin
als Platzhalter ({% raw %}`{{korpus}}`, `{{glut}}`{% endraw %}, …) und werden beim
Zusammensetzen eingesetzt. Kennungen bekommen je Anlagenteil einen eigenen
Präfix, damit zwei Puffer sich nicht denselben Verlauf teilen. Fehlt eine Datei,
greift eine schlichte gezeichnete Ersatzform.

Für den Kessel entscheidet die **Kesselart** über die Datei
(`kessel-<art>.svg`, Rückfall `kessel.svg`). Sie gilt je Kessel, zwei Kessel
einer Anlage werden also verschieden gezeichnet. Die Option `kesselart` einer
Steuerung gilt für deren Kessel; steht sie auf „automatisch“, wird die Art aus
dem Funktionstyp, dem gemeldeten Brennstoff (`38/126`, `38/127`) und sonst aus
dem Funktionsnamen abgeleitet.

Die Kesselart wirkt **nur auf die Zeichnung**. Sie steht bewusst nicht im
Umfangs-Fingerabdruck, ein Wechsel liest die Anlage also nicht neu ein.

`schema/` importiert nichts aus Home Assistant und ist ohne HA testbar.

Die Bewegung steckt **nicht** in der Zeichnung: Sie liegt als eigene Ebene
darüber (`frontend/teile/schaubild.js` mit den Regeln aus `frontend/stil/schaubild.js`) –
strömende Bänder auf den Leitungen, drehende Pumpen, das Glutbett nach
Kesselleistung, die Schichtung des Puffers zwischen seinen beiden Fühlern.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_beispiel.svg">
    <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_beispiel_hell.svg" alt="Anlagenschaubild als Standbild" width="760">
  </picture>
</p>

Die Bilder für README und Dokumentation entstehen aus derselben Quelle wie das
Schaubild der Anlage, nicht von Hand:

| Werkzeug | Ergebnis |
|---|---|
| `tools/build_schaubild_beispiel.py` | Standbild je Farbsatz (`assets/anlagenschema_beispiel*.svg`) |
| `tools/build_schaubild_animation.py` | Bewegtbild je Farbsatz (`assets/anlagenschema_animation*.gif`) |
| `tools/build_farbsaetze_animation.py` | alle Farbsätze als Bewegtbild (`assets/anlagenschema_farbsaetze.gif`) |
| `tools/build_panel_rundgang.py` | Rundgang durch die Oberfläche (`assets/panel_rundgang*.gif`) |
| `tools/build_seitenbilder.py` | Bilder der Oberfläche für die Projektseite (`docs/assets/bilder/`) |
| `tools/build_verbindung.py` | „So hängt es zusammen“ der README (`assets/verbindung*.svg`) |
| `tools/build_zeichen.py` | Zeichen, Icon, Logo und Banner aus `assets/zeichen.svg` |

`build_schaubild_beispiel.py` und `build_schaubild_animation.py` beschreiben dieselbe Beispielanlage (`tools/beispielanlage.py`). Das
Bewegtbild hält die Bewegung der Oberfläche an und stellt sie Bild für Bild
weiter (`animation-delay` plus `animation-play-state: paused`); aufgenommen
wird mit einem kopflosen Browser, zusammengelegt mit Pillow. Es benutzt dabei
**dasselbe Stylesheet** wie die Oberfläche – ändert sich dort die Bewegung,
ändert sie sich beim nächsten Lauf im Bild mit.

## Automations-Vorlagen

`blueprints.py` legt die mitgelieferten Vorlagen aus
`blueprints/automation/heatnexus/` unter `<config>/blueprints/automation/heatnexus/`
ab und frischt sie beim Versionswechsel auf.

## Automatik

Das Paket `automatik/` arbeitet je Heizkreis. Die Regel in `regel.py` ist eine
reine Funktion: Aus einer Momentaufnahme (`Lage`) und dem Gedächtnis des letzten
Laufs entsteht eine Entscheidung mit Begründung. `eingaben.py`, `konfig.py`,
`profile.py` und `korrektur.py` kommen ebenfalls ohne Home Assistant aus.

- `laufzeit.py` sammelt die Eingänge und stößt die Regel im Fünf-Minuten-Takt
  an. `dynamik.py` lässt einen Wechsel erst nach mehreren gleichen Takten
  gelten; `bewertung.py` und `regellauf.py` halten fest, was geprüft wurde.
- `steller.py` schreibt an die Steuerung. Er prüft Budget, Beobachtungsmodus
  und Handeingriffe.
- `verwaltung.py` hält Einstellungen und Zustand im Store `heatnexus.automatik`.
  Subeinträge scheiden aus, weil ihre Änderung den ganzen Eintrag neu lädt.
- `websocket.py` liefert den Reiter „Automatik“ der Oberfläche.

Jeder Raum zählt gegen sein eigenes Ziel. Ein Thermostat liefert es selbst, für
einen Temperaturfühler gilt die Wunschtemperatur der Einrichtung. Der
Raumsollwert des Heizkreises verschiebt ohne Raumfühler nur die Heizkurve.

## Auswertung

Das Paket `befund/` misst Haus, Heizkreis, Kessel und Wärmepumpe und zeigt Werte.
Es schreibt nichts an die Steuerung, mit einer Ausnahme: `lagerraum.py` gibt nach
einer eingetragenen Lieferung das Warnlevel des Lagerraums weiter.

- `laufzeit.py` sammelt je Anlage alle fünf Minuten, verdichtet stündlich und
  speichert. Gelesen wird fast nur, was der Abruf ohnehin holt.
- `archiv.py` hält 5-Minuten-Werte, Stunden und Tage. `auswertung.py` baut daraus
  die Abschnitte des Reiters „Auswertung“, `form.py` gibt die gemeinsame Form vor.
- Die Rechnungen kommen ohne Home Assistant aus: `haus.py`, `heizkreis.py`,
  `kessel.py`, `kessellauf.py`, `gradtage.py`, `abgas.py`, `brennstoff.py`,
  `pflege.py`, `pufferlage.py`, `waermepumpe.py`, `waermepumpe_grenzen.py`, `wirkung.py`.
- Module mit der Endung „lauf“ verbinden je eine Rechnung mit dem Takt. Die Endung
  „ziele“ steht für die Wahl der Geräte, „entitaeten“ für das Anlegen der Entitäten.
- `messgrundlage.py` erkennt Umstellungen, `aenderungen.py` bringt sie ins Logbuch.
- `websocket.py` liefert die Reiter „Auswertung“ und „Wartung“.

## Zyklisches Polling

`fetch_all()` liefert:

```python
{
    "devices": [...],  # Descriptor-Liste
    "oids": {"/1/60/0/0/7/0": "59.4"},  # Rohwerte als String, None = kein Wert
    "objects": {oid: [blöcke]},  # Zeitprogramme
    "status": {"15": "PCM 00  OK"},
}  # Gerätemeldungen je Knoten
```

Werte bleiben Strings und werden von den Entities selbst geparst. Fehlende Werte
sind `None`, nie `0`.

### Gestaffelter Takt

Nicht jeder Wert bewegt sich gleich schnell. Jeder Datenpunkt bekommt eine
Poll-Klasse, der Coordinator zählt seine Durchläufe und nimmt die trägen
Klassen nur jeden *n*-ten mit:

| Klasse | Ziel | Inhalt |
|---|---|---|
| `fast` | jeder Durchlauf | Climate, Ist- und Solltemperaturen, Pumpen, Betriebsphase, Meldungen |
| `normal` | 2 min | alles ohne besonderes Merkmal |
| `befund` | 5 min | Werte, die nur die Auswertung braucht und keine Entität zeigt |
| `slow` | 15 min | Zähler und Restlaufzeiten, `total`/`total_increasing`, träge Einheiten, deaktiviert angelegte Fachparameter |
| `taeglich` | 24 h | Geräteinfo wie Versionen und Kennungen |

Eingestuft wird nach dem, was der Wert **ist** – Plattform, Name, `state_class`
und Einheit –, nicht danach, in welcher Bedienebene er steht. Im Zweifel bleibt
es beim mittleren Takt: eine Anfrage zu viel ist harmloser als eine Anzeige,
die nachhinkt. Die Ziele sind Sollwerte; der tatsächliche Takt ergibt sich aus
dem eingestellten Abfrageintervall, das mindestens 60 s beträgt
(`poll_takte`: Ziel durch Intervall, gerundet, mindestens 1). Bei 60 s kommt
`normal` also in jedem zweiten und `slow` in jedem fünfzehnten Durchlauf.

Das Profil je Steuerung verschiebt die Klassen. Im Profil `schongang` laufen
Einstellwerte in `slow` statt in `normal`, außer Werten, die die Steuerung selbst
umstellt, und den Werten von Thermostat und Automatik. Ohne InfoWIN Touch gelten
dort die Ziele 120, 300 und 900 s. Im Profil `individuell` kommen die Ziele aus
den eingetragenen Minuten je Klasse. Am InfoWIN Touch zählt
`protokoll.py` die Abfragen; im Schongang streckt es den Abstand nach der
gewählten Laufzeit, und die Klassen laufen fest in jedem 1., 4. und 30. Durchlauf.

Nach jedem Schreiben liest der Coordinator den Wert samt Gruppe nach. Die
Menüansicht liest in einer eigenen Sitzung, außerhalb des Abrufplans.

### Blöcke und Ausfall
{: #blcke-und-ausfall}

Ein Durchlauf liest in Blöcken. Wie groß der nächste Block ist, richtet sich
nach der zuletzt gemessenen Dauer je Wert und der verbleibenden Zeit
(`_blockgroesse`). Gelesenes geht blockweise in den Bestand; eine
Zeitüberschreitung verwirft also nichts, was schon gelesen ist.

Scheitert jede Lesung eines Durchlaufs, gilt der Durchlauf als gescheitert.
Der Coordinator fragt dann seltener, schreibt den Ausfall einmal ins Protokoll
und meldet nach drei Fehlschlägen in Folge eine Reparatur „nicht erreichbar“.
Ein einzelner Fehlschlag lässt die zuletzt gelesenen Werte stehen.

### Modbus TCP

Am InfoWIN Touch liest `client/modbus.py` Werte mit bekanntem Register über
Modbus TCP, sobald dessen Server läuft. Alles andere und jedes Schreiben bleiben
bei der HTTP-Schnittstelle. Fällt Modbus aus, übernimmt sie auch diese Werte.

## Enums

Enum-Tabellen sind `dict[int, str]`, da die Wertebereiche Lücken enthalten
können. Quellenreihenfolge: kuratierte Tabelle in `const.py`, danach
`device_db.get_enum()`; die vom Gerät gemeldete `enum`-Liste schränkt die
auswählbaren Werte zusätzlich ein.

## Climate

- Der Sollwert wird als befristeter Komfort-Override geschrieben:
  `3/4` (Temperatur) und `2/10` (Dauer in Minuten).
- Angezeigt wird der aktive Raum-Sollwert `1/1`.
- In den Betriebsarten Standby (0) und WW-Betrieb (6) heizt der Heizkreis nicht;
  ein Sollwert schaltet dort für seine Dauer in ein Heizprogramm und danach zurück.
- Nach einer Bedienung wird der eingestellte Wert sofort angezeigt und beim
  nächsten Poll bestätigt; zusätzlich lädt ein kurzer Burst gezielt die
  Climate-Datenpunkte nach.

## Datendateien

| Datei | Inhalt |
|---|---|
| `device_db.json` | Datenpunktnamen, Enum-Tabellen und Ebenenlisten je Funktionstyp |
| `error_texts_de.json` | Störungstexte und Handlungsempfehlungen je Code |
| `error_texts_en.json` | dieselben Texte auf Englisch, für Steuerungen ohne eigene Textdateien |
| `error_texts_nl.json` | dieselben Texte auf Niederländisch |

Alle vier werden aus den offiziellen Windhager-Parameterdateien erzeugt und nicht
von Hand gepflegt.

## Module

| Datei | Aufgabe |
|---|---|
| `client/` | Zugriff auf die Anlage, nach Aufgaben geschnitten (siehe unten) |
| `__init__.py` | Einrichtung, Entladen, Optionswechsel, Migration eines Eintrags |
| `coordinator.py` | zyklischer Abruf einer Anlage, Takt bei Störungen |
| `erkennungsstand.py` | gespeicherte Erkennung je Anlage: Ablage, Umfang, Gültigkeit; Laufzeitdaten |
| `einlesen.py` | Vollabzug im Hintergrund und die Meldungen dazu |
| `stilllegung.py` | Entitäten stilllegen oder löschen, die aus dem Umfang gefallen sind |
| `dienste.py` | die Aktionen der Integration, etwa `rediscover` und `dashboard_ausgeben`; alle stehen in `services.yaml` |
| `dashboard/` | mitgeliefertes Dashboard, serverseitig gebaut: `anlagen` (die Teile aus den Registrierungen), `muster` (Rang und Namensmuster), `auswahl` (welcher Wert wohin), `karten` (Kartenbausteine), `badges` (Badges der Kopfzeile), `kesselzustand` (Sonderzustände des Kessels für Kopf und Kopfzeile), `uebersicht` (Reiter Übersicht), `kacheln` (Karten der Übersicht je Anlagenteil nach Rolle), `anlage` (Arbeitsseite je Anlage), `details` (Unteransicht je Anlagenteil), `wartung` (Wartung und Statistik), Zusammenbau und Anmeldung in `__init__` |
| `panel/` | eigener Eintrag in der Seitenleiste: Anmeldung, `daten` (Aufteilung je Anlage), je Reiter `uebersicht`, `steuerung`, `programme`, `wartung`; `suche` (Entitäten nach Muster), `muster`, `hilfe`, `marken` |
| `frontend/` | die Oberfläche selbst (siehe unten) |
| `schema/` | Anlagenschaubild: `farben`, `werte`, `bauteile`, `zeichnung`, `ebenen` (Überlagerungen je Bauteil), `karte` – aus den Bauteildateien in `anlagenteile/` |
| `automatik/` | Automatik je Heizkreis (siehe oben) |
| `befund/` | Auswertung und Pflege (siehe oben) |
| `abrufwahl.py`, `abruflage.py`, `sparbestand.py`, `sparbestand_befehle.py` | Umfang und Takt des Abrufs: Wahl, Anzeige, Funktionen abwählen |
| `verbindung.py`, `verbindung_lauf.py` | Antwortzeiten einer Steuerung bewerten und melden |
| `steuerungen.py`, `registrierung.py`, `verwaiste.py`, `verweise.py` | Steuerungen, Geräte und Entitäten eines Eintrags verwalten |
| `ebene_auf_zeit.py`, `aufnehmen.py` | Menüansicht: Ebenen auf Zeit öffnen, einzelne Werte aufnehmen |
| `schreibfolge.py`, `freigabe.py`, `ferienprogramm.py`, `zirkulation.py` | was vor und nach einer Bedienung gilt |
| `energy_pilot.py`, `energy_pilot_lauf.py`, `stromtarif.py`, `stromtarif_lauf.py`, `stromtarif_takt.py` | Energy Pilot und lokaler Stromtarif der Wärmepumpe |
| `strompreis.py`, `strompreis_stand.py`, `preisabruf.py`, `hybridpreis.py` | Strompreis und seine Quellen, Karte „Strom und Heizkosten“, Übergabe an den Hybridmanager |
| `waermequelle.py` | Wärmequellen ohne Windhager-Steuerung |
| `moduluhren.py`, `repairs.py`, `hinweise.py` | Reparaturhinweise; ihre Kennungen kommen ohne Adresse und Seriennummer aus |
| `auslieferung.py`, `karte.py` | Frontend-Dateien und die Lovelace-Karte ausliefern |
| `texte.py`, `geraetetexte.py`, `symbole.py`, `rechte.py` | Sprache, Texte der Steuerung, Symbole, Leserechte |
| `blueprints.py` | Automations-Vorlagen bereitstellen |
| `diagnose_nachfrage.py`, `diagnose_verlauf.py` | was der Diagnoseexport zusätzlich liest |
| `diagnostics.py` | Diagnosedaten für Fehlerberichte |
| `entity.py` | Basisklasse: unique_id, Gerätezuordnung, Poll-Registrierung |
| `const.py` | Enums, Zeitkonstanten, Einstellungsnamen |
| `geraete/` | ein Modul je Baureihe: Name, Rang, Symbol, Schaubildteil, Datenpunkte |
| `device_db.py` | Zugriff auf die Geräte-Datenbank |
| `error_texts.py` | Dekodierung der Gerätemeldungen |
| `helpers.py` | Wertparsing, Messgrößen (Einheit, Geräteklasse, Zustandsklasse) |
| `kanonisch.py` | herstellerunabhängige Schlüssel je Datenpunkt (`boiler_temperature`, …) |
| `migration.py` | schreibt Registrierungseinträge auf das aktuelle Kennungsschema um, gleicht Gerätenamen an |
| `anordnung.py` | Anordnung der Karten je Nutzer, über WebSocket gespeichert |
| `bezeichnung.py` | Bezeichnung eines Zeitprogramms, in den Registry-Optionen, über WebSocket gespeichert |
| `config_flow.py` | die Abläufe: Einrichtung, erneute Anmeldung, Optionen |
| `formulare.py` | was ein Schritt anzeigt und wie seine Eingabe geprüft wird |
| `waermequelle_flow.py` | der Subeintrag für eine Wärmequelle ohne Windhager-Steuerung |
| `climate.py` … `date.py` | Plattformen; `sensor/` ist ein Paket: Grundsensoren, `ableitungen`, `meldungen`, `zeitprogramm` |

## Das Paket `client/`

Eine Klasse, `WindhagerHttpClient`, zusammengesetzt aus Mixins – dasselbe
Muster wie im Frontend. Jedes Modul trägt eine Aufgabe; der Zustand liegt in
`kern.py`, alles andere greift über `self` darauf zu. Nach außen zählt nur
`from .client import WindhagerHttpClient`.

| Datei | Aufgabe |
|---|---|
| `kern.py` | Zustand, Aufbau aus den Mixins, `async_init_basic` und `async_init` |
| `transport.py` | Sitzung, Digest-Anmeldung, Dekodierung, die drei Endpunkte |
| `menues.py` | Sammel-Lesezugriff über die Menü-Ebenen einer Funktion |
| `netzwerkvariablen.py` | Netzwerkvariablen des LON-Adressraums als Deskriptoren |
| `kennungen.py` | dauerhafte Kennungen aus `neuronId` und Adresse – eingefroren |
| `erkennung.py` | Geräte und Datenpunkte ermitteln, `DESKRIPTOR_VORGABE`, Discovery-Cache |
| `metadaten.py` | Metadaten je Adresse lesen, Plattform auflösen, Namen vereindeutigen |
| `ableitungen.py` | Schaltpunkte, Abstände, Zählerzuwächse, Laufzeiten |
| `abruf.py` | Poll-Klassen, Fälligkeit, Zeitbudget, Zeitprogramme, Meldungen |
| `modulstille.py` | Module am Bus, die nicht mehr antworten |
| `abrufumfang.py`, `antwortzeit.py` | Kosten und Dauer eines Durchlaufs |
| `modbus.py` | Modbus TCP neben HTTP, nur lesen |
| `ebene_auf_zeit.py`, `instanzen.py` | Menü-Ebenen eines Geräts lesen und stellen |
| `schreibsperre.py` | Datenpunkte, die nur angezeigt werden |
| `stoerspeicher.py`, `systemzeit.py` | Meldungsliste und Uhr des Bediengeräts |
| `gemeinsam.py` | was mehrere Module brauchen |

## Die Oberfläche
{: #die-oberflche}

Ausgeliefert wird der Ordner `frontend/`, ohne Bauschritt und ohne Framework —
was dort steht, lädt der Browser genau so.

| Datei | Aufgabe |
|---|---|
| `heatnexus-panel.js` | das Element selbst: Lebenszyklus, Werte-Zugriff, Aufbau, Kopf- und Reiterleiste |
| `stil.js` | setzt das CSS aus den Teilen in `stil/` in fester Reihenfolge zusammen |
| `stil/*.js` | das CSS, je Bereich ein Teil (Grund, Raster, Karten, Dialog, …) |
| `ordnung.js` | Reihenfolge der Karten und Zeitkonstanten – dieselbe Rechnung wie `anordnung.py` auf dem Server |
| `zeitprogramm.js` | Zeitprogramme: Abschnitte, Farbskala, nächster Wechsel, Prüfung, Nutzlast, Wochenraster, Editor |
| `zeitprogrammseite.js` | Reiter Zeitprogramme: Gruppen je Anlagenteil, Lagezeile, Tabelle und Zeitmarken je Block, Tagesspur, Block einsetzen |
| `zeileneditor.js` | Editor unter einer Tageszeile: Schaltzeiten und Wochentage eines Blocks |
| `zeichen.js` | das HeatNexus-Zeichen als SVG für Kopfzeile und Fenster „Darstellung“ |
| `teile/*.js` | die Abschnitte der Oberfläche, je einer als Mixin |

Ein Web-Component ist **eine** Klasse. Um sie trotzdem auf mehrere Dateien zu
verteilen, bringt jede Datei unter `teile/` ihren Abschnitt als Mixin mit
(`(Basis) => class extends Basis { … }`), und `heatnexus-panel.js` setzt sie
zusammen. Die Methoden bleiben dadurch Methoden derselben Klasse; es gibt kein
durchgereichtes `this` und keine geänderten Aufrufstellen.

`tests/test_oberflaeche.py` baut die Oberfläche in Node gegen eine schmale
DOM-Attrappe einmal komplett auf – mit der Aufteilung, die die echte
Serverseite liefert.
