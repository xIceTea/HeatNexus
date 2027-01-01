# Fehlersuche

Die Fälle, die in den Diskussionen immer wieder auftauchen — nach Symptom
sortiert.

## Die Einrichtung schlägt fehl

**„Anmeldung abgelehnt"** — gefragt ist der Zugang der Weboberfläche der
Anlage, nicht der eines Portals. Ab Werk sind das `USER` und `Service`, beide
mit dem Passwort `123`. Wurde es einmal geändert, gilt das neue sofort auch
hier — dann in Home Assistant über *Neu anmelden* nachziehen. HeatNexus versucht
beide Namen. Lehnt die Steuerung beide ab, erscheint das Feld „Benutzername“.

Wie man ein unbekanntes Passwort wiederfindet — am Gerät, in der
Weboberfläche oder über Windhager Connect — steht mit allen Schritten unter
[Passwort herausfinden](#passwort-herausfinden).

**„Keine Antwort von …“** — vorher im Browser prüfen: Unter
`http://192.0.2.10` (die IP der eigenen Anlage) muss die Weboberfläche des
InfoWIN Touch erscheinen. Kommt dort nichts, liegt es nicht an HeatNexus.
Häufigste Ursachen: Die Steuerung hängt in einem anderen Netzsegment, oder das
Netzwerkmodul ist nicht freigeschaltet. Hat das Bediengerät gar keinen
Netzwerkanschluss, hilft vielleicht die
[LON-Bridge](lon-bridge/anleitung). Sie ist noch an keiner Heizung erprobt.

**„Einrichtung noch nicht bereit"** — der erste Durchlauf liest Struktur und
Kernwerte und darf dafür bis zu vier Minuten brauchen. Bricht er ab, versucht
Home Assistant es von selbst erneut. Bleibt es dabei, antwortet die Steuerung
zu langsam — meist, weil parallel noch etwas anderes auf sie zugreift. Sind
mehrere Steuerungen eingerichtet und eine antwortet nicht, starten die übrigen
ohne sie. Sie kommt von selbst dazu, sobald sie wieder antwortet.

## Es fehlen Entitäten

**Erst die deaktivierten einblenden.** Die Serviceebene wird gelesen, ihre
Entitäten entstehen aber deaktiviert. In der Geräteansicht steht dafür ein
Filter *Deaktivierte Entitäten anzeigen*. Wer sie dauerhaft aktiv haben will,
wählt in den Einstellungen unter „Werte“ den Umfang „Auch Fachparameter“. Zum
Nachsehen genügt auch die [Menüansicht](#ebene-auf-zeit) im Panel.

**Dann die Bedienebenen prüfen.** Die Werksebene ist ab Werk aus. Was in keiner
Ebene der mitgelieferten Datenbank steht, gilt als Werksebene und erscheint nur
mit dieser Auswahl.

**Einen Umbau an der Heizung**, etwa einen neuen Heizkreis oder ein neues Modul,
erkennt HeatNexus von selbst. Soll es sofort gehen, liest die Aktion
`heatnexus.rediscover` alles neu ein.

**Nach einer Aktualisierung ist nichts zu tun.** Der gespeicherte Stand wird
sofort hergestellt und im Hintergrund abgeglichen. Neue Entitäten melden sich
von selbst.

## Ein Gerät fehlt nach dem Einlesen

HeatNexus zeigt die Geräte, die das Bediengerät meldet. Sieh deshalb zuerst in der
Weboberfläche der Anlage unter `http://<IP der Anlage>` nach, ob das Gerät dort steht.

- **Es steht dort:** Rufe in Home Assistant die Aktion „Anlage neu erkennen“
  (`heatnexus.rediscover`) auf. Sie liest die Anlage sofort neu ein und meldet, was
  gefunden wurde.
- **Es fehlt auch dort:** Am InfoWIN Touch liest „Anlage einlesen“ in den
  Grundeinstellungen den Kessel und alle Module neu ein. HeatNexus erkennt das neue
  Gerät danach von selbst. Bleibt es verschwunden, prüft der Heizungsbauer den
  Anschluss.

Steht das Gerät in Home Assistant, liefert aber keine Werte, nennt es ein Eintrag unter
*Einstellungen → System → Reparaturen*.

## Entitäten ohne Datenpunkt

Liefert die Anlage einen Wert nicht mehr, werden die betroffenen Entitäten
abgeschaltet und bleiben stehen. Name, Symbol, Bereich und Verlauf bleiben damit
erhalten. Kommt der Wert zurück, sind sie sofort wieder da.

Sollen sie ganz verschwinden, steht unter *Einstellungen → System →
Reparaturen* ein Eintrag mit ihrer Anzahl. Er löscht sie samt Verlauf oder
behält sie; behaltene Entitäten meldet er nicht erneut.

Eine **abgewählte Bedienebene** ist etwas anderes: Das ist eine Entscheidung,
ihre Entitäten werden gleich entfernt und beim Wiederdazuwählen neu angelegt.

## Die Zirkulationspumpe läuft nicht

Zeit- und Impulssteuerung folgen den Schaltzeiten im Zeitprogramm der
Zirkulation. Jede Schaltzeit steht dort auf Ein oder Aus. Stehen alle auf Aus,
läuft die Pumpe nie.

HeatNexus meldet das unter *Einstellungen → System → Reparaturen* und im Reiter
Zeitprogramme. Der Eintrag verschwindet, sobald eine Schaltzeit auf Ein steht
oder die Pumpe eine andere Steuerungsart nutzt.

## Zeitprogramme laufen zur falschen Zeit

Jedes Modul führt eine eigene Uhr. Zeitprogramme, Freigabezeiten und Absenkung
laufen nach ihr, nicht nach der Uhr des Displays. Weicht sie mehr als 5 Minuten
von Home Assistant ab, steht unter *Einstellungen → System → Reparaturen* ein
Eintrag mit den betroffenen Modulen.

Der InfoWIN Touch gibt seine Uhrzeit nur weiter, wenn unter Grundeinstellungen →
Uhrzeit / Datum das „Sendeintervall Uhrzeit/Datum“ über 0 min steht. HeatNexus
prüft die Uhren alle 6 Stunden; danach verschwindet der Eintrag von selbst.

## Ein Wert bleibt leer

Antwortet die Steuerung auf einen Datenpunkt mit `404` oder mit `409` und
„invalid Identifier", gibt es ihn auf dieser Anlage nicht — die Entität wird
gar nicht erst angelegt. Das ist kein Fehler, sondern die Antwort der Anlage.

Bleibt eine vorhandene Entität leer, steht dort `None` und nicht `0`. Das ist
Absicht: Eine fehlende Messung ist keine Null. Wer in einer Automation darauf
prüft, prüft auf `unavailable` oder `unknown`, nicht auf den Zahlenwert.

Schreibbare Datenpunkte, die sich **nicht** lesen lassen, bleiben trotzdem
bedienbar. Sie zeigen keinen Zustand an, nehmen aber Befehle an.

## Etwas lässt sich nicht verstellen

**Der Datenpunkt ist schreibgeschützt.** Meldet die Steuerung `writeProt`, legt
HeatNexus statt des Bedienelements den lesenden Zwilling an. Das ist eine
Auskunft der Anlage, keine Entscheidung der Integration.

**Die Ebene ist nicht freigegeben.** Entitäten der Service- und Werksebene sind
ohne den Haken *Service-/Werksebene bedienbar machen* nur lesbar. Einen
Einstellwert der Serviceebene ändert man auch in der
[Menüansicht](#ebene-auf-zeit) im Panel, ohne den Haken.

**Der Heizkreis ist aus.** Eine Solltemperatur startet in *Standby* und
*WW-Betrieb* die Heizung: HeatNexus schaltet für die Dauer der Vorgabe in ein
Heizprogramm und danach zurück.

**Die Änderung springt zurück.** Geschriebene Werte erscheinen sofort, danach
liest HeatNexus sie bei der Steuerung nach. Nimmt die Anlage den Wert nicht an,
fällt die Anzeige nach kurzer Zeit auf den echten Stand zurück.

## Eine Änderung am Bediengerät erscheint spät

Im Profil „Schongang“ liest HeatNexus Einstellwerte seltener, bei einem
Abfrageintervall von 60 Sekunden alle 15 Minuten. An einem InfoWIN Touch hängt
der Abstand zusätzlich an der gewählten Laufzeit bis zum Neustart-Hinweis.
Wie oft welche Werte an der Reihe sind, zeigt die aufgeklappte Karte
[„Abruf“](#abruf-im-reiter-wartung) im Reiter „Wartung“. Kürzere Abstände
bringt das Profil „Standard“ oder, am Touch, eine kürzere Laufzeit; beides
steht in den Einstellungen unter „Abruf“. Werte, die in Home Assistant gestellt
werden, liest HeatNexus in jedem Profil sofort nach.

## Die Anzeige des InfoWIN Touch bleibt schwarz

Das InfoWIN Touch ab Software 2 führt ein Protokoll aller Abfragen. Wird der
Speicher knapp, bleibt die Anzeige schwarz. Leer wird das Protokoll nur, wenn das
Gerät stromlos war, in der Regel über den Hauptschalter des Kessels und nach
dessen Anleitung. „Neu Starten“ im Menü des Touch genügt nicht.

Steht unter *Einstellungen → System → Reparaturen* ein Hinweis zum Protokoll,
bestätige ihn nach dem Neustart, damit HeatNexus von vorn zählt. Wie sich das
planen lässt, steht unter [InfoWIN Touch](#infowin-touch).

## Dashboard oder Oberfläche fehlen

Beide sind Schalter in den Einstellungen unter „Erweitert“. Fehlt das Panel,
öffnet das Zahnrad am Eintrag dafür einen Dialog. Das Dashboard ist nach einer neuen
Einrichtung ausgeschaltet. Es wird bei jedem Öffnen neu gebaut und lässt sich
deshalb nicht bearbeiten. Wer ein eigenes will, ruft die Aktion
`heatnexus.dashboard_ausgeben` auf, legt ein neues Dashboard an und fügt den Text
im Rohkonfigurations-Editor ein.

## Meldungen stehen noch da

Die Anzeige einer Störung wird **gelesen, nicht zurückgesetzt**. Verschwindet die
Meldung an der Anlage, verschwindet auch die Anzeige. Führt das Bediengerät eine
Meldungsliste, löscht `heatnexus.meldungen_loeschen` dort die erledigten Einträge.
Sonst leert die Aktion nur die von HeatNexus geführte Liste in Home Assistant.

## Etwas melden

Zum Melden gehören zwei Dinge:

1. **Der Diagnose-Export.** In der Geräteansicht der Integration unter den drei
   Punkten → *Diagnose herunterladen*. Darin steht, was HeatNexus gefunden hat,
   ohne Passwort.
2. **Was die Anlage ist** — Baureihe des Kessels und welche Module dranhängen.

Beides in ein [Issue](https://github.com/xIceTea/HeatNexus/issues) oder in die
[Diskussionen](https://github.com/xIceTea/HeatNexus/discussions).

Für Anlagen, die noch nicht abgedeckt sind, gibt es ein Sondenwerkzeug. Es ist
eine einzelne Python-Datei, braucht nichts außer der Standardbibliothek,
verändert nichts an der Anlage und läuft im Betrieb nicht mit:

```bash
python tools/heatnexus_probe.py all 192.0.2.10
```

Ohne Argument startet es geführt; unter Windows genügt ein Doppelklick auf
`tools/probe.cmd`. Die Sonde fragt IP-Adresse und Passwort, liest die Anlage aus
und legt am Ende eine ZIP-Datei an, die sich direkt an ein Issue hängen lässt.
Seriennummer, Netzangaben wie IP- und MAC-Adresse und die Kennungen der Regler
sind darin geschwärzt, die Namen der Heizkreise bleiben stehen. Einen älteren
Abzug schwärzt sie nachträglich, wenn man den Ordner `probe` auf `probe.cmd`
zieht. Die Ausgabe folgt der Systemsprache, Deutsch oder Englisch.

Die Sonde braucht dieselbe IP-Adresse und dasselbe Passwort wie die
Integration, nicht das Passwort von Windhager Connect. Scheitert das Lesen der
Struktur, nennt sie den Grund:

| Meldung | Bedeutung |
|---|---|
| Passwort prüfen | Die Steuerung lehnt die Anmeldung ab. |
| Unter dieser Adresse antwortet keine Windhager-Steuerung | Ein anderes Gerät hat geantwortet, etwa der Router. Die IP-Adresse aus der Integration verwenden. |
| keine Verbindung | Unter der Adresse antwortet nichts. |
