# Mitwirken

Danke für das Interesse an HeatNexus.

## Entwicklungsumgebung

```bash
pip install -r requirements_test.txt   # Python 3.14
pytest
ruff check custom_components tests tools
ruff format custom_components tests tools
mypy
python tools/strukturregel.py
python tools/importpruefung.py
python tools/kommentarregel.py --bereich origin/main...HEAD
python tools/changelogregel.py --bereich origin/main...HEAD
```

Dieselben Prüfungen laufen auf GitHub.

`tools/strukturregel.py` begrenzt Komplexität und Länge jeder Funktion. Neue
Funktionen bleiben unter der Grenze. Ältere Funktionen darüber stehen in
`tools/strukturregel.json` und dürfen nicht wachsen. Nach einer Verkleinerung
schreibt `--aktualisieren` den neuen Stand fest.

`mypy` prüft die Typangaben. Module mit offenen Meldungen stehen in der Liste in
`pyproject.toml`. Wer ein Modul davon bereinigt, streicht es dort. Neue Module
kommen nicht hinzu.

Die Logiktests laufen ohne Home-Assistant-Installation. Tests, die Home
Assistant benötigen, werden ohne installierte Umgebung übersprungen; die
Kopfzeile des Laufs weist darauf hin. Mit `requirements_test.txt` läuft die
gesamte Suite – auch unter Windows: `tests/conftest.py` nimmt dort die
Socket-Sperre der Home-Assistant-Testumgebung zurück, an der sonst jeder
einzelne Test schon beim Anlegen der Ereignisschleife scheitert.

Die Tests der Oberfläche unter `tests/js` brauchen `node`. Fehlt es, werden sie
übersprungen. Den vollständigen Lauf macht die Prüfung auf GitHub.

## Grundsätze

- **Nichts blind schreiben.** Jeder Schreibpfad wird an einer echten Anlage
  verifiziert, bevor er als bedienbare Entität angeboten wird. Parameter der
  Service- und Werksebene sind standardmäßig nur lesbar.
- **Bestehende Entitäten bleiben stabil.** Die `unique_id` einer Entität wird
  nie geändert; Anzeigenamen und Übersetzungen dürfen sich ändern.
- **Fehlende Werte sind `None`, nie `0`.** Ein nicht gelieferter Messwert darf
  nicht wie ein gültiger aussehen.
- **Werte bleiben Text.** Der Client gibt sie so weiter, wie die Steuerung sie
  liefert. Erst die Entität wandelt sie um, sonst gehen Nachkommastellen verloren.
- **Auswahlwerte haben Lücken.** Sie stehen als `dict[int, str]`, nie als Liste
  mit Index.
- **Adressen gelten je Funktion.** Eine OID hat die Form
  `/1/<Knoten>/<Funktion>/<Gruppe>/<Wert>/0`. Die Funktion ist nicht immer 0 und
  kommt deshalb aus der Erkennung.
- **Eine Solltemperatur ist eine befristete Vorgabe.** Der Heizkreis schreibt
  Temperatur (`3/4`) und Dauer (`2/10`), wie die Windhager-App. Die dauerhafte
  Comfort-Temperatur (`3/51`) bleibt unberührt.
- **Texte gibt es auf Deutsch, Englisch und Niederländisch.** Sie stehen in
  `translations/` und `sprachen/` unter `custom_components/heatnexus/`. Fehlt dir
  eine Sprache, schreib es in den Pull Request.
- **Benutzeroberfläche auf Deutsch**, Code und Kommentare gemischt
  deutsch/englisch – dem umgebenden Modul folgen.

## Änderungen an der Erkennung

Nach Änderungen an `const.py`, `device_db.json` oder der Discovery muss der
gespeicherte Erkennungsstand verworfen werden – über die Aktion
`heatnexus.rediscover`. Eine höhere Version im `manifest.json` genügt **nicht**:
Sie verwirft den Stand bewusst nicht, sonst kostete jede Aktualisierung beim
Nutzer einen vollen Neuabzug.

## Anlage auslesen

```bash
python tools/heatnexus_probe.py            # geführter Modus
```

Die erzeugten Dateien enthalten Anlagendaten (IP-Adressen, Messwerte) und
gehören nicht ins Repository.

## Commits

Kurze, sachliche Betreffzeile im Imperativ. Ein Commit pro abgeschlossener
Änderung. Änderungen mit sichtbarer Wirkung bekommen einen Eintrag in
`CHANGELOG.md` (Nutzersicht, keine Implementierungsdetails).

## So läuft ein Pull Request

1. Bei größeren Änderungen vorher ein Issue oder eine Diskussion eröffnen. So
   entsteht nichts doppelt.
2. Ein Thema je Pull Request, mit einem Test, der ohne die Änderung fehlschlägt.
3. Die Prüfungen auf GitHub müssen grün sein. `pytest (neueste HA)` darf
   fehlschlagen, wenn die Ursache in Home Assistant liegt.
4. Ich fasse den Pull Request beim Übernehmen zu einem Commit zusammen. Dein Name
   bleibt als Autor erhalten.
