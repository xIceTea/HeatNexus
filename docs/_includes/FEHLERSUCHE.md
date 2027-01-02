# Fehlersuche

## Die Einrichtung schlägt fehl
{: #die-einrichtung-schlgt-fehl}

**„Anmeldung abgelehnt“:** Gib das Passwort der Weboberfläche der Anlage ein, nicht
das von Windhager Connect. Ab Werk ist es `123`. Kennst du es nicht, hilft
[Passwort herausfinden](EINRICHTUNG#passwort-herausfinden).

**„Keine Antwort von …“:** Öffne `http://192.0.2.10` mit der IP-Adresse deiner
Anlage im Browser. Erscheint die Weboberfläche von InfoWIN Touch oder InfoWIN Plus
nicht, prüfe zuerst das Netzwerk. Meist hängt die Steuerung in einem anderen
Netzsegment, oder das Netzwerkmodul ist nicht freigeschaltet. Hat das
Bediengerät gar keinen Netzwerkanschluss, hilft vielleicht die [LON-Bridge](lon-bridge/). Sie ist noch
an keiner Heizung erprobt.

**„Einrichtungsfehler, wird erneut versucht“:** Der erste Durchlauf liest die Anlage
ein und kann bis zu vier Minuten dauern. Bricht er ab, versucht Home Assistant es
von selbst erneut. Bleibt es dabei, antwortet die Steuerung zu langsam, meist weil
noch etwas anderes auf sie zugreift. Sind mehrere Steuerungen eingerichtet und eine
antwortet nicht, starten die übrigen ohne sie.

## Es fehlen Entitäten
{: #es-fehlen-entitten}

**Deaktivierte Entitäten einblenden.** In der Geräteansicht stehen die Werte der
Serviceebene unter „deaktivierte Entitäten“. Aktiviere dort, was du brauchst.

**Bedienebenen prüfen.** Die Werksebene ist ab Werk aus. Was in keiner Ebene der
mitgelieferten Datenbank steht, gilt als Werksebene. Den Umfang wählst du in den
Einstellungen unter „Werte“, siehe [Bedienebenen](EINRICHTUNG#bedienebenen).

## Ein Gerät fehlt nach dem Einlesen
{: #ein-gert-fehlt-nach-dem-einlesen}

HeatNexus zeigt die Geräte, die das Bediengerät meldet. Sieh deshalb zuerst in der
Weboberfläche der Anlage unter `http://<IP der Anlage>` nach, ob das Gerät dort steht.

- **Es steht dort:** Rufe in Home Assistant die Aktion „Anlage neu erkennen“
  (`heatnexus.rediscover`) auf. Sie liest die Anlage sofort neu ein und meldet, was
  gefunden wurde.
- **Es fehlt auch dort:** Am InfoWIN Touch liest „Anlage einlesen“ in den
  Grundeinstellungen den Kessel und alle Module neu ein. HeatNexus erkennt das neue
  Gerät danach von selbst. Bleibt es verschwunden, prüft der Heizungsbauer den
  Anschluss.

Steht das Gerät in Home Assistant, liefert aber keine Werte, erscheint ein Eintrag
unter *Einstellungen → System → Reparaturen*.

## Entitäten ohne Werte
{: #entitten-ohne-werte}

Liefert die Anlage einen Wert nicht mehr, deaktiviert HeatNexus die Entität. Sobald der
Wert zurückkommt, ist auch die Entität wieder da.

Sollen solche Entitäten ganz verschwinden, steht unter *Einstellungen → System →
Reparaturen* ein Eintrag mit ihrer Anzahl. Er löscht sie samt Verlauf oder
behält sie; behaltene Entitäten meldet er nicht erneut.

## Ein Modul antwortet nicht
{: #ein-modul-antwortet-nicht}

Die Steuerung ist erreichbar, aber ein Teil der Anlage liefert keine Werte mehr, etwa das
Funktionsmodul eines Heizkreises. Nach 15 Minuten ohne Antwort zeigt HeatNexus seine
Entitäten als „nicht verfügbar“ und nimmt für sie keine Einstellungen mehr an. Unter
*Einstellungen → System → Reparaturen* steht dann, welches Modul betroffen ist.

Prüfe die Stromversorgung und die Busleitung des Moduls. Sobald es antwortet, kommen die
Werte von selbst zurück. Hast du das Modul ausgebaut, führe die Aktion *Anlage neu
erkennen* aus.

## Die Zirkulationspumpe läuft nicht
{: #die-zirkulationspumpe-luft-nicht}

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

Das InfoWIN Touch gibt seine Uhrzeit nur weiter, wenn unter *Grundeinstellungen →
Uhrzeit / Datum* das „Sendeintervall Uhrzeit/Datum“ über 0 min steht. HeatNexus
prüft die Uhren alle 6 Stunden; danach verschwindet der Eintrag von selbst.

## Ein Wert bleibt leer

Gibt es einen Datenpunkt auf deiner Anlage nicht, legt HeatNexus keine Entität dafür
an.

Fehlt ein Messwert, steht die Entität auf „Unbekannt“ oder „Nicht verfügbar“, nicht
auf 0. Prüfe in Automationen deshalb auf `unavailable` oder `unknown`.

Manche Werte lassen sich nur setzen und nicht lesen. Sie zeigen keinen Zustand,
lassen sich aber bedienen.

## Etwas lässt sich nicht verstellen
{: #etwas-lsst-sich-nicht-verstellen}

**Der Datenpunkt ist schreibgeschützt.** Lässt die Steuerung keine Änderung zu,
zeigt HeatNexus den Wert nur an.

**Die Ebene ist nicht freigegeben.** Entitäten der Service- und Werksebene sind
ohne den Haken *Service- und Werksebene bedienbar machen* nur lesbar. Einen
Einstellwert der Serviceebene kannst du auch ohne den Haken in der
[Menüansicht](OBERFLAECHE#ebene-auf-zeit) ändern.

**Der Heizkreis ist aus.** Eine Solltemperatur startet in *Standby* und
*WW-Betrieb* die Heizung: HeatNexus schaltet für die Dauer der Vorgabe in ein
Heizprogramm und danach zurück.

**Die Änderung springt zurück.** Nimmt die Anlage einen Wert nicht an, fällt die Anzeige
nach kurzer Zeit auf den echten Stand zurück.

## Eine Änderung am Bediengerät erscheint spät
{: #eine-nderung-am-bediengert-erscheint-spt}

Im Profil „Schongang“ liest HeatNexus Einstellwerte seltener. Wie oft welche Werte an der
Reihe sind, zeigt die aufgeklappte Karte [„Abruf“](OBERFLAECHE#abruf-im-reiter-wartung) im
Reiter „Wartung“. Kürzere Abstände bringt das Profil „Standard“ oder, am Touch, eine
kürzere Laufzeit, siehe [Abruf](EINRICHTUNG#abruf).

## Die Anzeige des InfoWIN Touch bleibt schwarz

Meist ist das Protokoll des Touch voll. Leer wird es nur, wenn das Gerät stromlos war, in
der Regel über den Hauptschalter des Kessels und nach dessen Anleitung. „Neu Starten“ im
Menü des Touch genügt nicht. Bestätige danach den Hinweis unter *Einstellungen → System →
Reparaturen*. Wie sich das planen lässt, steht unter
[InfoWIN Touch](EINRICHTUNG#infowin-touch).

## Dashboard oder Oberfläche fehlen
{: #dashboard-oder-oberflche-fehlen}

Beide sind Schalter in den Einstellungen unter „Erweitert“. Das Dashboard ist nach einer
neuen Einrichtung ausgeschaltet. Fehlt das Panel, öffnet das Zahnrad am Eintrag
HeatNexus einen Dialog, in dem du es wieder einschaltest.

Das Dashboard lässt sich nicht bearbeiten. Für ein eigenes gibt es die Aktion
[Dashboard ausgeben](VORLAGEN#dashboard-ausgeben).

## Erledigte Meldungen entfernen
{: #meldungen-stehen-noch-da}

HeatNexus zeigt eine Störung so lange an, wie die Anlage sie meldet. Erledigte Einträge
löschst du in der [Meldungsliste](OBERFLAECHE#stoerspeicher) oder alle zusammen mit der
Aktion `heatnexus.meldungen_loeschen`. Führt das Bediengerät keine Meldungsliste, leert
die Aktion nur die Liste in Home Assistant.

## Etwas melden

Schreibe in ein [Issue](https://github.com/xIceTea/HeatNexus/issues) oder in die
[Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) und hänge an:

1. **Den Diagnose-Export.** In der Geräteansicht der Integration über die drei
   Punkte → *Diagnosedaten herunterladen*. Darin steht, was HeatNexus gefunden hat,
   ohne Passwort.
2. **Die Anlage:** Baureihe des Kessels und angeschlossene Module.

### Anlage mit der Sonde auslesen
{: #sonde}

Für Anlagen, die noch nicht abgedeckt sind, gibt es ein Sondenwerkzeug. Es ist eine
einzelne Python-Datei, braucht nur die Standardbibliothek und verändert nichts an
der Anlage:

```bash
python tools/heatnexus_probe.py all 192.0.2.10
```

Ohne Argument startet es geführt; unter Windows genügt ein Doppelklick auf
`tools/probe.cmd`. Die Sonde fragt IP-Adresse und Passwort, liest die Anlage aus
und legt am Ende eine ZIP-Datei an, die du an ein Issue hängen kannst.
Seriennummer, Netzangaben wie IP- und MAC-Adresse und die Kennungen der Regler
sind darin geschwärzt, die Namen der Heizkreise bleiben stehen. Einen älteren
Abzug schwärzt sie nachträglich, wenn du den Ordner `probe` auf `probe.cmd`
ziehst.

Scheitert das Lesen, nennt die Sonde den Grund:

| Meldung | Bedeutung |
|---|---|
| Passwort prüfen | Die Steuerung lehnt die Anmeldung ab. Gefragt ist das Passwort der Steuerung, nicht das von Windhager Connect. |
| Unter dieser Adresse antwortet keine Windhager-Steuerung | Ein anderes Gerät hat geantwortet, etwa der Router. Die IP-Adresse aus der Integration verwenden. |
| keine Verbindung | Unter der Adresse antwortet nichts. |
