# Unterstützte Anlagen
{: #untersttzte-anlagen}

Nötig sind ein **InfoWIN Touch** oder **InfoWIN Plus** mit Netzwerkanschluss und das
[Passwort der Steuerung](EINRICHTUNG#welches-passwort). Öffne `http://<IP der Anlage>` im
Browser. Erscheint die Weboberfläche, kann HeatNexus die Anlage lesen.

Kessel ohne Netzwerkanschluss haben oft einen LON-Bus, den die [LON-Bridge](lon-bridge/) mitlesen soll. Sie ist noch an
keiner Heizung erprobt.

„Unterstützt“ heißt: an echten Anlagen geprüft. Das gilt für die Baureihe, nicht für jede
Ausführung einzeln. „Vorbereitet“ heißt: HeatNexus erkennt das Gerät mit Namen, Einheiten
und Auswahlwerten, geprüft ist es noch an keiner Anlage.

## Wärmeerzeuger
{: #wrmeerzeuger}

| Baureihe | Brennstoff | Stand |
|---|---|---|
| PuroWIN | Hackgut, wahlweise Pellets | Unterstützt |
| BioWIN, BioWIN 2, BioWIN 2 Deluxe | Pellets | Unterstützt |
| LogWIN Klassik und Premium | Scheitholz | Unterstützt |
| DuoWIN | Pellets und Scheitholz | Unterstützt |
| AeroWIN Klassik, Premium, Deluxe | Strom | Unterstützt |
| BioWIN Alpha | Pellets | Vorbereitet |
| FireWIN, VarioWIN, BioWIN XL | Pellets | Vorbereitet |
| SilvaWIN | Scheitholz | Vorbereitet |
| Andere Wärmepumpen | Strom | Vorbereitet |
| MultiWIN | Gas | Vorbereitet |
| Andere Gas- und Ölkessel, Brennwerttherme | Gas, Öl | Vorbereitet |
| E-Heizung, Automatik- und Zusatzkessel | | Vorbereitet |

## Bediengeräte, Module und Kreise
{: #bediengerte-module-und-kreise}

| Anlagenteil | Stand |
|---|---|
| InfoWIN Touch | Unterstützt |
| InfoWIN Plus | Unterstützt |
| UML / UMLZ Heizkreismodul | Unterstützt |
| B-PLMi Pufferlademodul | Unterstützt |
| ZSP Pumpen- und Relaismodul | Unterstützt |
| Infinity PLUS Wall | Unterstützt |
| Infinity PLUS | Vorbereitet |
| Pufferspeicher am Kessel | Unterstützt |
| Hybridmanager der BioWIN Hybrid | Unterstützt |
| Umschaltung | Unterstützt |
| Solar, Kaskade, weitere Puffer | Vorbereitet |

## Geräte ohne InfoWIN
{: #geraete-ohne-infowin}

Diese Geräte haben eine eigene Regelung und lassen sich nicht auslesen:

- AeroWIN Evolution und AeroWIN XP EDEL
- FreshWIN
- Solarregler der SolarWIN
- REG-Standardregelung

Die BioWIN Ultegra lässt sich nur mit einem InfoWIN Touch auslesen, nicht über die
App-Bedienung ohne InfoWIN. Liefert eine andere Integration in Home Assistant Werte
dieser Geräte, kann HeatNexus sie als [Wärmequelle](EINRICHTUNG#waermequellen)
mitführen.

## Dein Gerät ist nicht dabei
{: #dein-gert-ist-nicht-dabei}

HeatNexus nimmt auch andere Geräte an einem InfoWIN auf und zeigt jeden Datenpunkt, den
die Steuerung führt. Schreib in den
[Diskussionen](https://github.com/xIceTea/HeatNexus/discussions), welches Gerät du hast.
Mit dem [Sondenwerkzeug](FEHLERSUCHE#sonde) liest du die Anlage aus, ohne etwas zu
verändern.
