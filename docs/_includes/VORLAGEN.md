# Vorlagen und Aktionen

HeatNexus liefert sieben Automations-Vorlagen und sechzehn Aktionen mit. Die
Vorlagen landen bei der Einrichtung unter
`blueprints/automation/heatnexus/` und werden mit jeder neuen Fassung
aufgefrischt; welche mitkommen, steht in den Einstellungen unter „Erweitert“.

## Automations-Vorlagen

### Störung melden

Meldet sich, sobald die Anlage eine Störung anzeigt, wiederholt die Meldung auf
Wunsch und meldet die Entwarnung.

Ausgewertet wird der Sensor **Störung gemeldet**, nicht der angezeigte Text.
Damit hängt die Automation nicht an einer Formulierung und läuft auch bei
mehreren gleichzeitigen Meldungen richtig. Jeder Anlagenteil hat einen eigenen
Sensor dieser Art; für den Kessel genügt meist einer.

In der Aktion stehen `stoerungstext`, `anzahl` und `anlagenteil` bereit.

### Wartungswarnung mit Erinnerung

Dreistufige Warnung für eine Restlaufzeit: Vorwarnung bei der ersten Schwelle,
Warnung bei der zweiten, danach Erinnerung in festem Abstand. Erledigt ist die
Sache, sobald die Restlaufzeit wieder über der Rückstellschwelle liegt — den
Zähler setzt die Anlage nach der Arbeit selbst zurück.

Je Zähler eine Automation. Am PuroWIN sind das *Laufzeit bis Ascheentleerung*,
*Laufzeit bis Hauptreinigung* und *Laufzeit bis Wartung*. Helfer werden keine
gebraucht, den Zustand hält die Automation selbst.

### Brennstoffvorrat niedrig

Meldet sich, wenn der Vorratsbehälter leer ist, und erinnert daran, solange
sich nichts ändert.

Ausgewertet wird der Sensor **Vorratsbehälter Status**. Er ist keine
Füllstandszahl, sondern eine Zustandsmeldung. Am PuroWIN meldet er *voll*,
*teilgefüllt*, *leer* und *Fehler*. Welche davon eine Meldung wert sind, wird
aus einer Liste gewählt; die Auswahl gilt in jeder Sprache. In der Aktion steht
der Zustand als `vorrat_zustand` in der Sprache des Nutzers bereit. Der
Schlüssel steht in `vorrat_schluessel`, der Name des Anlagenteils in
`anlagenteil`.

### Heizkreis bei Abwesenheit absenken

Senkt einen Heizkreis ab, sobald niemand mehr zu Hause ist, und stellt bei der
Rückkehr den vorherigen Betrieb wieder her. Die Betriebsart wird vor dem
Absenken gemerkt. Zur Auswahl stehen Absenkbetrieb, Standby und Heizbetrieb.

### Betriebsdauer erfassen

Misst, wie lange ein Anlagenteil ununterbrochen läuft. Am Kessel wählst du dafür
den Sensor „Betriebsphase“, am Heizkreis „Betriebsart“, und dazu die Zustände, die
als Stillstand gelten. Vorher legst du drei Helfer an: einen Ein-/Ausschalter,
ein Datum mit Uhrzeit und eine Zahl.

### Legionellenschutz nachbilden

Führt den Warmwasserspeicher in festem Turnus auf eine erhöhte Temperatur,
indem die Einmalladung dafür benutzt wird. Gedacht für Anlagen, deren Regler
die eingebaute Funktion nicht führt — dort gibt es keinen Datenpunkt, den man
einschalten könnte. Nach dem Lauf wird alles zurückgestellt: Ladung aus,
Ladetemperatur zurück, Betriebswahl zurück.

> **Verbrühungsgefahr.** Wasser mit 60 °C verbrüht die Haut in wenigen
> Sekunden. Diese Vorlage nur einsetzen, wenn hinter dem Speicher eine
> thermostatische Verbrühschutz-Armatur sitzt und die Zapftemperatur begrenzt.
> Nachtstunden als Vorgabe sind kein Ersatz dafür.

> **Kein zertifizierter Legionellenschutz.** Die Vorlage ahmt nach, was der
> Regler sonst selbst täte. Sie prüft nicht, ob jede Leitung die Temperatur
> erreicht, und ersetzt keine Anlage nach DVGW W 551.

### Empfehlung der Automatik melden

Meldet eine Empfehlung der Automatik an ein Mobilgerät der Home-Assistant-App.
Die Mitteilung enthält die Begründung und die Aktionen „Übernehmen“ und
„Verwerfen“. „Übernehmen“ führt die Empfehlung aus. „Verwerfen“ lehnt sie ab;
derselbe Vorschlag kommt am Tag nicht wieder.

Die Vorlage gehört zum Modus „Manuell mit Empfehlung“. Gemeldet werden nur
Eingriffe, die weniger heizen. Die Rückkehr ins Programm und Eingriffe zur
Sicherheit schreibt die Automatik ohne Rückfrage. Antwortet niemand innerhalb
der eingestellten Wartezeit, bleibt die Empfehlung offen. Sie lässt sich im
Reiter Automatik oder mit den Tasten **Empfehlung übernehmen** und
**Empfehlung verwerfen** beantworten.

## Aktionen

| Aktion | Ziel | Wofür |
|---|---|---|
| `rediscover` | — | Verwirft den Erkennungsstand und liest die Anlage neu ein. Nach Umbauten. |
| `set_vorgabe` | Thermostat | Befristete Raumtemperatur, dieselbe, die die Anlage „Eco / Comfort" nennt. |
| `set_current_temp_compensation` | Thermostat | Verschiebt den Raumsollwert und damit die Heizkurve um einen festen Betrag. |
| `set_time_program` | Zeitprogramm-Sensor | Schreibt ein Wochenprogramm. |
| `meldungen_loeschen` | Sensor | Leert die Meldungsliste; am Bediengerät löscht sie die erledigten Einträge. |
| `stoerung_quittieren` | Sensor | Setzt einen Eintrag der Meldungsliste zurück. |
| `stoerung_loeschen` | Sensor | Löscht einen erledigten Eintrag aus der Meldungsliste. |
| `stoerung_zuruecksetzen` | Sensor | Setzt eine anliegende Störung am Kessel zurück; nur mit eingeschalteter Option. |
| `zaehler_nachtragen` | Sensor | Trägt einen verlorenen Stand eines Gesamtzählers nach, als Endstand oder als Zuschlag. Nur ein höherer Stand, und nur wenn die Anlage den Zähler als beschreibbar meldet. |
| `heizkreis_umbenennen` | Thermostat | Schreibt den Namen des Heizkreises in die Steuerung, höchstens 20 Byte. |
| `dashboard_ausgeben` | — | Gibt das mitgelieferte Dashboard als YAML zurück. |
| `brennstoff_geliefert` | Brennstoffvorrat | Trägt eine Lieferung oder Befüllung ein, wahlweise mit Preis, Notiz, Liefertag und Anzahl der Säcke. Mit dem Rest davor ergibt sich der tatsächliche Verbrauch. |
| `brennstoff_lieferung_aendern` | Brennstoffvorrat | Ändert Menge, Preis, Notiz oder Liefertag einer Lieferung. Ihre Kennung nennt das Attribut `lieferungen` des Sensors „Brennstoff reicht bis“. |
| `brennstoff_lieferung_loeschen` | Brennstoffvorrat | Löscht eine Lieferung. Der Vorrat sinkt um ihre Menge, sofern danach kein Rest eingetragen und kein Vorrat gezählt wurde. |
| `brennstoff_verbrauch_anpassen` | Brennstoffvorrat | Erhöht oder senkt den gerechneten Verbrauch um eine Angabe in Prozent, von −50 bis +100. |
| `brennstoff_sack_zuruecknehmen` | Sacktaste | Nimmt einen heute gebuchten Sack dieser Größe zurück, etwa nach einem Fehldruck. |
| `pflege_erledigung_aendern` | Datum der letzten Pflege | Ersetzt einen falschen Tag in der Liste der Erledigungen durch den richtigen. Das Datum selbst zu setzen trägt eine weitere Erledigung ein. |
| `pflege_erledigung_loeschen` | Datum der letzten Pflege | Löscht einen Tag aus der Liste der Erledigungen. Das Datum folgt dem jüngsten verbleibenden Tag. |

### Befristete Vorgabe

Temperatur zwischen 10 und 30 °C, Dauer bis 400 Minuten. `0` beendet eine
laufende Vorgabe sofort. Danach stellt die Anlage von selbst auf die
Betriebswahl zurück, die Zeitprogramme bleiben unverändert. Steht der Kreis auf
Standby oder WW-Betrieb, wird für die Dauer in ein Heizprogramm geschaltet und
anschließend zurückgesprungen.

```yaml
action: heatnexus.set_vorgabe
target:
  entity_id: climate.heizkreis_erdgeschoss
data:
  temperature: 21.5
  duration: 180
```

### Behaglichkeitskorrektur

Für Fühler, die dauerhaft zu warm oder zu kalt messen, weil sie ungünstig
hängen. Der Betrag liegt zwischen −3 und +3 K und wird auf den Raumsollwert
aufgeschlagen: Ein positiver Wert heizt wärmer. Zeigt der Fühler 1 K zu viel an,
bleibt der Raum zu kühl; dann gehört +1 K hinein.

### Zeitprogramm setzen

Zwei Wege. Vereinfacht über `switch_points`: Mit `weekdays` ändern sich nur die
genannten Tage, ohne `weekdays` gilt das Programm täglich:

```yaml
action: heatnexus.set_time_program
target:
  entity_id: sensor.heizkreis_erdgeschoss_zeitprogramm
data:
  weekdays: ["Mo", "Di", "Mi", "Do", "Fr"]
  switch_points:
    - { time: "06:00", value: 21 }
    - { time: "22:00", value: 18 }
```

Oder über `blocks`. Das ersetzt das ganze Programm mit allen Wochentag-Gruppen:

```yaml
action: heatnexus.set_time_program
target:
  entity_id: sensor.heizkreis_erdgeschoss_zeitprogramm
data:
  blocks:
    - weekdays: ["Mo", "Di", "Mi", "Do", "Fr"]
      switch_points:
        - { time: "06:00", value: 21 }
        - { time: "22:00", value: 18 }
    - weekdays: ["Sa", "So"]
      switch_points:
        - { time: "07:00", value: 21 }
        - { time: "23:00", value: 18 }
```

`blocks` überschreibt `switch_points` und `weekdays`, wenn beides angegeben ist.
Geschrieben wird nur der Inhalt: HeatNexus liest das Objekt vorher, tauscht den
Wert aus und lässt die Hülle der Anlage unangetastet.

### Dashboard ausgeben

Das mitgelieferte Dashboard wird bei jedem Öffnen neu gebaut und ist deshalb
nicht bearbeitbar. Die Aktion gibt es als YAML zurück — damit lässt sich ein
eigenes Dashboard anlegen: neues Dashboard erstellen, Rohkonfigurations-Editor
öffnen, Text einfügen. Ab da gehört es dir und ändert sich nicht mehr mit.
Links und Zurück-Pfeile der Kopie führen weiter zu `/heatnexus/`. Liegt die
Kopie unter einer anderen Adresse, ersetze `/heatnexus/` im Text durch diese
Adresse.

## Mit Bordmitteln von Home Assistant

### Warmwasserladungen zählen

Die Steuerung zählt nicht, wie oft sie vom Heizen auf Warmwasser umschaltet.
Dafür gibt es in Home Assistant den Helfer **Verlaufsstatistik**. Er wertet die
Entität **WW-Ladepumpe** des Heizkreises aus: wie oft sie anläuft oder wie
lange sie läuft.

Angelegt wird er unter *Einstellungen → Geräte & Dienste → Helfer → Helfer
erstellen → Verlaufsstatistik*:

- Entität: die WW-Ladepumpe des Heizkreises
- Zustand: *An* (`on`)
- Typ: *Anzahl* für die Zahl der Ladungen, *Zeit* für die Ladedauer
- Start {% raw %}`{{ today_at() }}`{% endraw %} und Ende {% raw %}`{{ now() }}`{% endraw %} für die Ladungen des Tages

Nicht jede Anlage meldet die Ladepumpe. Fehlt die Entität, lässt sich nichts
zählen.
