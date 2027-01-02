<p align="center">
  <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/banner_small.png?v=2" alt="HeatNexus" width="760">
</p>

<p align="center"><b>Die ganze Windhager-Heizung in Home Assistant. Lokal, ohne Cloud, ohne Konto.</b></p>

<p align="center">Für PuroWIN, BioWIN, LogWIN, DuoWIN und AeroWIN mit InfoWIN Touch oder InfoWIN Plus.</p>

<!-- ha-marketplace:exclude-start -->

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=xIceTea&repository=HeatNexus&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Im Marketplace öffnen"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=heatnexus"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Integration hinzufügen"></a>
</p>

<p align="center">
  <a href="https://github.com/xIceTea/HeatNexus/actions/workflows/validate.yml"><img src="https://github.com/xIceTea/HeatNexus/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="https://github.com/xIceTea/HeatNexus/actions/workflows/tests.yml"><img src="https://github.com/xIceTea/HeatNexus/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://analytics.home-assistant.io/"><img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.heatnexus.total&label=Installationen" alt="Installationen"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.6%2B-03a9f4" alt="Home Assistant 2025.6+">
  <a href="https://github.com/xIceTea/HeatNexus/blob/main/LICENSE"><img src="https://img.shields.io/badge/Lizenz-GPL--3.0-blue" alt="Lizenz: GPL-3.0"></a>
</p>

<!-- ha-marketplace:exclude-end -->

<p align="center">
  <b>Deutsch</b> · <a href="https://github.com/xIceTea/HeatNexus/blob/main/README.en.md">English</a> · <a href="https://xicetea.github.io/HeatNexus/ANLEITUNG">Anleitung</a> · <a href="https://xicetea.github.io/HeatNexus/#anlagen">Passt das zu meiner Anlage?</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_animation_hell.gif?v=3">
    <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_animation.gif?v=3" alt="Anlagenschaubild in Bewegung: der Kessel startet, der Puffer lädt, Heizkreis und Warmwasser werden warm" width="860">
  </picture>
</p>

## So hängt es zusammen

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/verbindung_hell.svg">
    <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/verbindung.svg" alt="Home Assistant mit HeatNexus spricht im eigenen Netz mit dem Bediengerät InfoWIN Touch oder InfoWIN Plus. Das Bediengerät führt Kessel, Wärmepumpe und Module." width="860">
  </picture>
</p>

Du brauchst ein Bediengerät **InfoWIN Touch** oder **InfoWIN Plus** mit Netzwerkanschluss. Öffne `http://<IP der Anlage>` im Browser. Wenn die Weboberfläche erscheint, passt es.

## Die Oberfläche

<table>
<tr>
<td width="50%" valign="top">
<img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/reiter_uebersicht.png?v=2" alt="Reiter Übersicht mit Heizungsübersicht, Schaubild und Systemstatus"><br>
<b>Übersicht.</b> Je Anlagenteil steht ein Leitwert, daneben das Schaubild und der Systemstatus.
</td>
<td width="50%" valign="top">
<img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/reiter_steuerung.png?v=3" alt="Reiter Steuerung mit Heizkreis, Warmwasser und Kessel"><br>
<b>Steuerung.</b> Sollwert, Eco und Comfort, Betriebswahl und Warmwasser liegen auf einer Seite.
</td>
</tr>
<tr>
<td valign="top">
<img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/reiter_automatik.png?v=3" alt="Reiter Automatik mit Sonnenquote, Räumen und Tagesverlauf"><br>
<b>Automatik.</b> Der Tagesverlauf zeigt, wann die Automatik absenkt, mit Vorschau auf morgen und übermorgen.
</td>
<td valign="top">
<img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/reiter_zeitprogramme.png?v=2" alt="Reiter Zeitprogramme mit dem Programm von heute"><br>
<b>Zeitprogramme.</b> Heizung, Warmwasser und Zirkulation bearbeitest du in Blöcken wie „Mo–Fr“.
</td>
</tr>
</table>

<details>
<summary>Rundgang in Bewegung</summary>
<p align="center">
  <a href="https://xicetea.github.io/HeatNexus/ANLEITUNG#oberflaeche"><img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/panel_rundgang.gif?v=6" alt="Rundgang durch die Oberfläche: Übersicht, Störung, Steuerung, Automatik, Wartung, Zeitprogramme" width="860"></a>
</p>
</details>

<details>
<summary>Alle Funktionen</summary>

- **Erkennung:** HeatNexus liest alle Funktionen der Anlage ein, mit Wertebereichen und Auswahlwerten vom Gerät.
- **Schaubild:** Es entsteht aus den erkannten Teilen und steht auch als Karte für eigene Dashboards bereit.
- **Thermostat je Heizkreis:** Die befristete Vorgabe arbeitet wie in der Windhager-App.
- **Automatik je Heizkreis:** Sie legt an milden Tagen eine Heizpause ein, senkt bei Sonne ab und lernt das Haus. Die adaptive Heizkurve folgt den Raumthermostaten.
- **Auswertung und Wartung:** Sie zeigen Pflegetermine, melden wärmeres Abgas seit der Reinigung und nennen, bis wann der Brennstoff reicht. An der Wärmepumpe vergleicht die Auswertung den Gütegrad mit dem Stand nach der Verdampferreinigung.
- **Brennerläufe:** An BioWIN und PuroWIN steht jeder Lauf mit Dauer und, soweit bekannt, dem Grund für das Ende.
- **Strompreis und Heizkosten:** An AeroWIN und BioWIN siehst du günstige Stunden und die Kosten der Wärme je Erzeuger.
- **Lieferungen:** Im Reiter „Wartung“ trägst du Lieferungen ein, auch in Säcken. Daraus ergeben sich Vorrat, Verbrauch und Kosten je Jahr. Mit einer Entität für den Pelletpreis kommt der letzte Bestelltag dazu.
- **Wärmepumpe und Hybrid:** AeroWIN und Hybridmanager liefern Leistung, COP, SG Ready, Silentmode und Kostenvergleich. Der Energy Pilot nimmt die Strompreise aus Home Assistant (Vorschau).
- **Menüansicht:** Sie zeigt die Bedienebenen eines Geräts wie am Bediengerät, auch die Service- und Werksebene auf Zeit.
- **Schonender Abruf am InfoWIN Touch:** Im Schongang wählst du die Laufzeit bis zum Neustart-Hinweis. Die Karte „Abruf“ zeigt die Abfragen je Gerät. Ab Software 3.3.0 kommen viele Werte über Modbus TCP, wenn der Modbus-Server eingeschaltet ist.
- **Störungen:** Sie erscheinen im Klartext mit Abhilfe, dazu die Meldungsliste des Bediengeräts.
- **Überwachung:** Sensoren melden Anlagenzustand, Verbindung und Antwortzeit je Steuerung. Reparaturen nennen eine gestörte Steuerung, Anlagenteile ohne Werte und Module, deren Uhr falsch geht.
- **Dashboard und Vorlagen:** Ein Dashboard und sieben Automations-Vorlagen entstehen aus dem, was die Anlage liefert. Das Dashboard schaltest du in den Einstellungen ein.
- **Sprachen:** Oberfläche, Datenpunkte und Störungstexte gibt es auf Deutsch, Englisch und Niederländisch.

</details>

## Was erkannt wird

Diese Baureihen sind unterstützt:

<table>
<tr>
<td width="20%" align="center"><b>PuroWIN</b><br>Hackgut, Pellets</td>
<td width="20%" align="center"><b>BioWIN</b><br>Pellets</td>
<td width="20%" align="center"><b>LogWIN</b><br>Scheitholz</td>
<td width="20%" align="center"><b>DuoWIN</b><br>Pellets und Scheitholz</td>
<td width="20%" align="center"><b>AeroWIN</b><br>Wärmepumpe</td>
</tr>
</table>

<details>
<summary>Alle Baureihen und Module</summary>

| Gerät | Art | Stand |
|---|---|---|
| **InfoWIN Touch** | Bediengerät mit Touchscreen | Unterstützt |
| **InfoWIN Plus** | Bediengerät mit Tasten | Unterstützt |
| **PuroWIN** | Hackgut, Pellets | Unterstützt |
| **BioWIN**, BioWIN 2, BioWIN 2 Deluxe | Pellets | Unterstützt |
| **LogWIN** Klassik und Premium | Scheitholz | Unterstützt |
| **DuoWIN** | Pellets und Scheitholz | Unterstützt |
| **AeroWIN** Klassik, Premium, Deluxe | Wärmepumpe | Unterstützt |
| **BioWIN Hybrid** | Hybridmanager für BioWIN und AeroWIN | Unterstützt |
| **UML/UMLZ**, B-PLMi, ZSP, Umschaltung | Heizkreis, Pufferladung, Pumpen und Relais | Unterstützt |
| **Infinity PLUS Wall**, Puffer am Kessel | Heizkreis, Warmwasser, Puffer | Unterstützt |
| **Infinity PLUS** | Heizkreis, Warmwasser | Vorbereitet |
| **BioWIN Alpha** | Pellets | Vorbereitet |
| **FireWIN**, VarioWIN, BioWIN XL | Pellets | Vorbereitet |
| **SilvaWIN** | Scheitholz | Vorbereitet |
| **MultiWIN** | Gas-Brennwert | Vorbereitet |
| Kaskade, andere Wärmepumpen, Gas- und Ölkessel, E-Heizung | | Vorbereitet |

</details>

**Unterstützt:** an echten Anlagen geprüft, mit vollständigem Abzug oder Diagnose-Export. Das gilt für die Baureihe, nicht für jede Ausführung einzeln. **Vorbereitet:** in der Gerätedatenbank beschrieben, noch an keiner Anlage geprüft. Geräte, die hier fehlen, erkennt HeatNexus, sobald ihre Bauart in der Gerätedatenbank steht.

**Nicht auslesbar** sind Geräte ohne InfoWIN: AeroWIN Evolution, AeroWIN XP EDEL, FreshWIN, der Solarregler der SolarWIN und die REG-Standardregelung. Die BioWIN Ultegra braucht ein InfoWIN Touch.

## Installation

1. Unter *Einstellungen → Marketplace* nach **HeatNexus** suchen und herunterladen. Bis Home Assistant 2026.10 heißt der Katalog HACS. Mit HACS startest du Home Assistant nach dem Herunterladen neu.
2. Unter *Einstellungen → Geräte & Dienste* die Integration **HeatNexus** hinzufügen. Meist bietet Home Assistant die Steuerung schon als gefunden an.
3. Die Adresse der Steuerung als IP oder Hostname und das Passwort eintragen, ab Werk `123`. Ist es geändert, hilft [Passwort herausfinden](https://xicetea.github.io/HeatNexus/ANLEITUNG#passwort-herausfinden). Der Port bleibt auf 80. Ein anderer gilt nur bei einer Portweiterleitung, siehe [Port](https://xicetea.github.io/HeatNexus/ANLEITUNG#port).
4. Der letzte Schritt zeigt, was HeatNexus gefunden und gewählt hat. Ändern lässt sich das später im HeatNexus-Panel unter *Einstellungen*.

Der erste Durchlauf liest die ganze Anlage ein und dauert bis zu zwei Minuten. HeatNexus schreibt auf eine Heizungsanlage. Service- und Werksparameter sind ab Werk abgeschaltet. Du nutzt HeatNexus auf eigene Verantwortung.

Das InfoWIN Touch ab Software 2 schreibt jede Abfrage in ein Protokoll, das erst ein Neustart ohne Strom leert. HeatNexus zählt mit, fragt dort ab Werk im Schongang ab und meldet, wann der Neustart fällig ist. Mit Software 2.x startet das Gerät nicht verlässlich von selbst neu. Mehr dazu unter [InfoWIN Touch](https://xicetea.github.io/HeatNexus/ANLEITUNG#infowin-touch).

<!-- ha-marketplace:exclude-start -->

<details>
<summary>Ohne Marketplace oder HACS</summary>

Kopiere `custom_components/heatnexus` aus dem [Release](https://github.com/xIceTea/HeatNexus/releases/latest) in den Konfigurationsordner.

</details>

<!-- ha-marketplace:exclude-end -->

## Weiterlesen

| Thema | Seiten der Anleitung |
|---|---|
| Einstieg | [Einrichtung](https://xicetea.github.io/HeatNexus/ANLEITUNG#einrichtung) · [Fehlersuche](https://xicetea.github.io/HeatNexus/ANLEITUNG#fehlersuche) |
| Bedienung | [Oberfläche](https://xicetea.github.io/HeatNexus/ANLEITUNG#oberflaeche) · [Automatik](https://xicetea.github.io/HeatNexus/ANLEITUNG#automatik) · [Schaubild als Karte](https://xicetea.github.io/HeatNexus/ANLEITUNG#karte) · [Vorlagen und Aktionen](https://xicetea.github.io/HeatNexus/ANLEITUNG#vorlagen) |
| Referenz | [Regelung](https://xicetea.github.io/HeatNexus/ANLEITUNG#regelung) · [Datenpunkte](https://xicetea.github.io/HeatNexus/ANLEITUNG#datenpunkte) · [Änderungen](https://github.com/xIceTea/HeatNexus/blob/main/CHANGELOG.md) |
| Mitmachen | [Diskussionen](https://github.com/xIceTea/HeatNexus/discussions) · [Fehler melden](https://github.com/xIceTea/HeatNexus/issues) · [Werkzeuge und Tests](https://github.com/xIceTea/HeatNexus/blob/main/tools/README.md) |

Deine Anlage steht unter „Vorbereitet“ oder fehlt? Mit einem [Abzug deiner Anlage](https://github.com/xIceTea/HeatNexus/issues/new?template=anlage.yml) kann sie unterstützt werden. Bei Fehlern hilft der Diagnose-Export am meisten.

<a href="https://buymeacoffee.com/xicetea"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="40"></a>

HeatNexus ist ein unabhängiges Projekt. Windhager entwickelt und unterstützt es nicht.

[GPL-3.0](https://github.com/xIceTea/HeatNexus/blob/main/LICENSE). Name und Logo sind ausgenommen, siehe [`NOTICE`](https://github.com/xIceTea/HeatNexus/blob/main/NOTICE).
