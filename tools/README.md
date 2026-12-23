# Werkzeuge

## Anlagen-Probe

Liest Struktur, Menü-Ebenen, alle Datenpunkte und Zeitprogramme einer oder
mehrerer Anlagen aus. Nur Python-Standardbibliothek, kein zusätzliches Paket.

**Windows:** `probe.cmd` doppelklicken. Es fragt nacheinander ab:

1. IP-Adressen (mehrere durch Komma oder Leerzeichen getrennt, werden für den
   nächsten Lauf gemerkt)
2. den Weg: automatisch, nur REST über Port 80 oder nur Modbus TCP über Port 502
3. Service-Passwort, sofern eine Anlage über REST gelesen wird. Die Eingabe
   bleibt verdeckt, gespeichert wird sie nie. Bei mehreren Anlagen gilt
   wahlweise ein Passwort für alle oder je Anlage eines

Danach laufen alle Aktionen. Am Ende liegt neben dem Ordner `probe` eine
geschwärzte `heatnexus-abzug-<Datum>.zip` mit allen Dateien und dem Protokoll
`sonde.log`.

`probe.cmd --experte` fragt zusätzlich nach den Aktionen (Mehrfachauswahl, z. B.
`2,4,5`, oder `a` für alle) und nach dem Zielordner und zeigt jede Zeile des
Protokolls. Eine ZIP entsteht dabei nicht; vor dem Weitergeben den Ordner
schwärzen. `--de` und `--en` wählen die Sprache.

Zum Schwärzen eines älteren Abzugs den Ordner auf `probe.cmd` ziehen oder dort
Punkt 2 wählen. Enthält der Pfad ein `&`, geht nur Punkt 2.

**Kommandozeile:**

```bash
python tools/heatnexus_probe.py                                   # geführter Modus
python tools/heatnexus_probe.py all 192.0.2.10 192.0.2.11
python tools/heatnexus_probe.py menus 192.0.2.10 -o probe
python tools/heatnexus_probe.py oid 192.0.2.10 /1/15/0/3/50/0
python tools/heatnexus_probe.py modbus 192.0.2.10
python tools/heatnexus_probe.py schwaerzen probe
```

Passwort über `--password`, über die Umgebungsvariable `HEATNEXUS_PW` oder per
Abfrage. Eine Anlage darf auch als `192.0.2.10:8080` angegeben werden.

### Aktionen

`<host>` ist die Adresse der Anlage; ein Port hängt mit `_` an.

| Aktion | Ergebnis |
|---|---|
| `structure` | Knoten, Funktionen, Gerätemeldungen → `<host>_structure.json` |
| `menus` | alle Menü-Ebenen mit Werten und Metadaten → `<host>_menus.json`, `<host>_datenpunkte.csv` |
| `objects` | wie `menus`, dazu Zeitprogramme und andere strukturierte Objekte → `<host>_objekte.json` |
| `compare` | wie `menus`, dazu der Abgleich mit der mitgelieferten Geräte-Datenbank in der Ausgabe |
| `report` | wie `menus`, dazu Zeitprogramme und ein Markdown-Bericht mit Kennzahlen und Abgleich → `<host>_objekte.json`, `<host>_bericht.md` |
| `diag` | wie `menus`, testet dazu, wie sich Menüs mit mehr als zehn Datenpunkten nachladen lassen → `<host>_seitenmodus.json` |
| `statisch` | sucht die statischen Positionen (Störspeicher, Sonderzeitprogramm) → `<host>_statisch.json` |
| `stoerspeicher` | liest den Störspeicher der Steuerung → `<host>_stoerspeicher.json` |
| `endpunkte` | zählt auf, welche Endpunkte die Steuerung kennt → `<host>_endpunkte.json` |
| `nv` | wie `menus`, liest dazu LON-Netzwerkvariablen einzeln aus → `<host>_nv.json` |
| `vollabzug` | holt `/api/1.0/datapoints`, den Cache der zuletzt gelesenen Werte → `<host>_vollabzug.json`, ohne lesbare Antwort `<host>_vollabzug-fehlgeschlagen.json` |
| `vergleich` | wie `nv`, stellt dazu die LON-Werte den Datenpunkten gegenüber: liefert LON etwas, das es als OID nicht gibt → `<host>_vergleich.json` |
| `stapel` | misst, ob `/api/1.0/datapoints?OID=` mehrere Adressen in einer Anfrage liest, und vergleicht Werte und Dauer mit Einzelabrufen → `<host>_stapel.json` |
| `einzeln` | wie `menus`, liest dazu die Adressen außerhalb der Menüs einzeln → `<host>_einzeln.json` |
| `oid` | zeigt einen einzelnen Datenpunkt an |
| `objekt` | liest ein strukturiertes Objekt → `<host>_objekt_<OID>.json`, ungeschwärzt |
| `all` | alles nacheinander, dazu die Suche nach den Namensdateien der Steuerung; packt am Ende dieselbe ZIP wie der geführte Lauf |
| `modbus` | tastet die Register über Modbus TCP ab, ohne Passwort → `<host>_modbus.json`, `<host>_modbus-uebersicht.md` |
| `auto` | wie `all`, aber ohne ZIP; Anlagen ohne Antwort auf Port 80 liest es über Modbus |
| `schwaerzen` | schwärzt einen vorhandenen Ordner nachträglich, Ordner statt Adresse angeben |

Der Zugang wählt sich über `--user`. An der geprüften Baureihe liefern `USER`
und `Service` denselben Umfang; der Schalter ist da, weil das für andere
Baureihen nicht belegt ist.

Die CSV ist mit Semikolon getrennt und öffnet sich direkt in Excel: OID, gn/mn,
Name aus der Datenbank, Wert, Einheit, Wertebereich, schreibbar, Enum, Typ.

### Hinweise

- Datenpunkte werden **menüweise** gelesen; ein Request liefert bis zu zehn
  Werte samt Metadaten. Meldet eine Ebene mehr, wird seitenweise nachgeladen –
  die dafür nötige Form ermittelt das Werkzeug selbst.
- Der Bericht stellt „erwartet" und „gelesen" gegenüber. Bleibt eine Lücke,
  zeigt die Aktion `diag`, woran es liegt.
- Standard sind drei parallele Anfragen mit 30 s Zeitlimit und zwei
  Wiederholungen. Mehr Parallelität bringt nichts: Die Steuerung beantwortet
  Anfragen der Reihe nach, zusätzliche Anfragen warten nur woanders.
- Antwortet die Steuerung mitten im Lauf nicht mehr, endet er vorzeitig und
  behält das bis dahin Gelesene.
- Seriennummern, MAC- und IP-Adressen, Netzangaben und Knotenkennungen schwärzt
  die Sonde schon beim Abzug, auch nach einem Abbruch mit Strg+C. Im Ordner
  tragen die Dateien die Adresse im Namen, in der ZIP und nach `schwaerzen`
  heißen sie `anlage<n>_…`.
- Die Namen der Heizkreise bleiben stehen, weil sie beim Zuordnen helfen.
- Messwerte bleiben im Abzug. Der Zielordner ist über die `.gitignore` vom
  Repository ausgeschlossen.
