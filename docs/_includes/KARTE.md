# Schaubild als Karte

{% include bild.html name="schaubild-film" stand="schaubild-stand" breite=1200 hoehe=472 alt="Schaubild einer Anlage mit Kessel, Puffer, Heizkreis, Warmwasser und Zirkulation" %}

Das Anlagenschaubild gibt es auch als Karte für eigene Dashboards. Ein Klick auf einen
Wert öffnet die Entität.

## Einrichten

Die Karte ist verfügbar, sobald HeatNexus eingerichtet ist. Ein Eintrag unter
*Einstellungen → Dashboards → Ressourcen* ist nicht nötig.

Öffne das Dashboard zum Bearbeiten, wähle **Karte hinzufügen** und suche nach „HeatNexus“.

In YAML sieht sie so aus:

```yaml
type: custom:heatnexus-schaubild
```

## Einstellungen

| Feld | Bedeutung | Vorgabe |
|---|---|---|
| `anlage` | Kennung oder Name der Anlage, `alle` für sämtliche | die erste gefundene |
| `farbsatz` | `home_assistant`, `heatnexus`, `terrakotta`, `petrol`, `pflaume`, `windhager` | `home_assistant` |
| `helligkeit` | `auto`, `hell`, `dunkel`; ohne Wirkung bei `home_assistant` | `auto` |
| `schrift` | `klein`, `normal`, `gross`, `sehr_gross` | `normal` |
| `animation` | Pumpen und Leitungen bewegen sich | `true` |
| `pumpen` | Pumpen stehen als Marke im Bild | `true` |
| `mischer` | Mischerstellung steht im Bild | `true` |
| `zeichnungen` | je Anlagenteil eine andere Bauteilzeichnung | wie erkannt |
| `liste` | Platz der Werteliste: `rechts` oder `unten` | `rechts` |
| `zusatzwerte` | Entitäten für die Werteliste neben dem Bild | leer |
| `zeilen` | Aufbau der Zeilen in der Liste | siehe unten |
| `titel_bild` | Überschrift über dem Bild, leer blendet sie aus | `Anlagenübersicht` |
| `titel_liste` | Überschrift über der Liste, leer blendet sie aus | `Werte` |
| `teile_aus` | Anlagenteile, die nicht gezeichnet werden | leer |
| `werte` | je Anlagenteil die Werte, die im Bild stehen | Vorgabe der Anlage |

`auto` folgt dem Erscheinungsbild von Home Assistant. Die Schrift der Marken
wächst mit der Kartenbreite; `schrift` verschiebt das Maß nach oben oder unten.

![Dieselbe Anlage in jedem Farbsatz, dunkel und hell: HeatNexus, Terrakotta, Petrol, Pflaume, Windhager-Stil](https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_farbsaetze.gif?v=3)

Ein Farbsatz färbt Gehäuse, Rahmen und Schrift, die Helligkeit wählt seine
dunkle oder helle Fassung. Vor- und Rücklauf bleiben in jedem Farbsatz rot und blau.

Alle Felder stehen auch im Karteneditor. „Bei wenig Platz“, Werte und Beschriftung
übernimmt die Karte aus dem Fenster [„Darstellung“](OBERFLAECHE#fenster-darstellung) des
angemeldeten Benutzers.

Beispiel mit zwei Anlagen nebeneinander:

```yaml
type: horizontal-stack
cards:
  - type: custom:heatnexus-schaubild
    anlage: Kesselhaus
    farbsatz: petrol
  - type: custom:heatnexus-schaubild
    anlage: Altbau
    farbsatz: petrol
```

## Eigene Zeichnungen

Welche Zeichnung ein Anlagenteil bekommt, entscheidet die Erkennung. Jeder Kessel wird
einzeln erkannt: Hackgut, Pellets, Scheitholz, Gas/Öl, Wärmepumpe. Eine andere wählst du
im Editor unter *Werte im Schaubild → Zeichnungen*; Warmwasser und Zirkulation stehen dort
ebenfalls.

```yaml
zeichnungen:
  PuroWIN: kessel-pellets
  UML Heizkreis-zirkulation: modul
```

## Die Werteliste

Neben dem Bild steht eine Liste mit Werten der Anlage und beliebigen anderen Entitäten. Im
Karteneditor führt ein Klick auf eine Zeile zu ihren Einzelheiten: Name, Symbol, Aufbau
und wo das Anlagenteil steht. Sobald Werte gewählt sind, stehen sie unter „Anordnung“ und
lassen sich dort durch Ziehen in eine andere Reihenfolge bringen.

| Feld unter `zeilen` | Bedeutung | Vorgabe |
|---|---|---|
| `aufbau` | `name_links`, `wert_rechts` oder `kompakt` | `name_links` |
| `teil` | `unter_wert`, `unter_name` oder `aus` | `unter_wert` |
| `symbol` | `an` oder `aus` | `an` |

Je Eintrag lässt sich das überschreiben, dazu kommen `name`, `beschriftung`
(das Anlagenteil), `symbol`, `farbe`, `einheit` und `klick`. Ein Eintrag ist
entweder die Entität allein oder ein Satz eigener Angaben:

```yaml
type: custom:heatnexus-schaubild
zeilen:
  aufbau: name_links
  teil: unter_wert
zusatzwerte:
  - sensor.purowin_kesseltemperatur
  - entity: sensor.heizkreis_vorlauftemperatur
    name: Vorlauf oben
    symbol: mdi:radiator
    teil: aus
  - entity: sensor.pv_ertrag_heute
    name: PV heute
    beschriftung: Kesselhaus
    symbol: mdi:solar-power
    einheit: false
```

Das Symbol kommt ohne Angabe von HeatNexus: Flamme am Kessel, Heizkörper am
Vorlauf, Tank am Puffer. Fremde Entitäten behalten ihr eigenes.





## Wenn nichts erscheint

- **„Custom element doesn't exist: heatnexus-schaubild“:** Lade die Seite neu. Hilft
  das nicht, starte Home Assistant neu.
- **„Noch keine Anlage eingelesen.“:** HeatNexus liest die Anlage noch ein. Danach
  erscheint das Bild von selbst.
- **„Diese Anlage gibt es nicht mehr.“:** Der Wert unter `anlage` passt zu keiner
  vorhandenen Anlage. Ohne Angabe nimmt die Karte die erste.

Nach einer Aktualisierung von HeatNexus lädt eine bereits offene Seite die
neue Fassung der Karten selbst nach. Gelingt das nicht, steht über jeder Karte
der Hinweis „HeatNexus wurde aktualisiert.“ mit der Taste „Neu laden“.
