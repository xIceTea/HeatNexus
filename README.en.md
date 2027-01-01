<p align="center">
  <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/banner_small.png?v=2" alt="HeatNexus" width="760">
</p>

<p align="center"><b>Your whole Windhager heating system in Home Assistant. Local, no cloud, no account.</b></p>

<p align="center">For PuroWIN, BioWIN, LogWIN, DuoWIN and AeroWIN with an InfoWIN Touch or InfoWIN Plus.</p>

<!-- ha-marketplace:exclude-start -->

<p align="center">
  <a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=xIceTea&repository=HeatNexus&category=integration"><img src="https://my.home-assistant.io/badges/hacs_repository.svg" alt="Open in the Marketplace"></a>
  <a href="https://my.home-assistant.io/redirect/config_flow_start/?domain=heatnexus"><img src="https://my.home-assistant.io/badges/config_flow_start.svg" alt="Add integration"></a>
</p>

<p align="center">
  <a href="https://github.com/xIceTea/HeatNexus/actions/workflows/validate.yml"><img src="https://github.com/xIceTea/HeatNexus/actions/workflows/validate.yml/badge.svg" alt="Validate"></a>
  <a href="https://github.com/xIceTea/HeatNexus/actions/workflows/tests.yml"><img src="https://github.com/xIceTea/HeatNexus/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="https://analytics.home-assistant.io/"><img src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fanalytics.home-assistant.io%2Fcustom_integrations.json&query=%24.heatnexus.total&label=Installations" alt="Installations"></a>
  <img src="https://img.shields.io/badge/Home%20Assistant-2025.6%2B-03a9f4" alt="Home Assistant 2025.6+">
  <a href="https://github.com/xIceTea/HeatNexus/blob/main/LICENSE"><img src="https://img.shields.io/badge/License-GPL--3.0-blue" alt="License: GPL-3.0"></a>
</p>

<!-- ha-marketplace:exclude-end -->

<p align="center">
  <a href="https://github.com/xIceTea/HeatNexus/blob/main/README.md">Deutsch</a> · <b>English</b> · <a href="https://xicetea.github.io/HeatNexus/ANLEITUNG">Guide (German)</a> · <a href="https://xicetea.github.io/HeatNexus/en/#anlagen">Does it fit my system?</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_animation_en_hell.gif">
    <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_animation_en.gif" alt="Plant diagram in motion: the boiler starts, the buffer tank charges, heating circuit and hot water warm up" width="860">
  </picture>
</p>

## How it connects

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: light)" srcset="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/verbindung_en_hell.svg">
    <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/verbindung_en.svg" alt="Home Assistant with HeatNexus talks to the InfoWIN Touch or InfoWIN Plus control panel on your own network. The control panel runs the boiler, heat pump and modules." width="860">
  </picture>
</p>

You need an **InfoWIN Touch** or **InfoWIN Plus** control panel with a network connection. Open `http://<system IP>` in a browser. If the web interface appears, you are set.

## The panel

<table>
<tr>
<td width="50%" valign="top">
<img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/reiter_uebersicht_en.png?v=2" alt="Overview tab with plant overview, diagram and system status"><br>
<b>Overview.</b> A key value for each part of the system, next to it the diagram and the system status.
</td>
<td width="50%" valign="top">
<img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/reiter_steuerung_en.png?v=3" alt="Controls tab with heating circuit, hot water and boiler"><br>
<b>Controls.</b> Setpoint, eco and comfort, operating mode and hot water on one page.
</td>
</tr>
<tr>
<td valign="top">
<img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/reiter_automatik_en.png?v=3" alt="Automation tab with sun share, rooms and daily course"><br>
<b>Automation.</b> The daily course shows when the automation lowers the temperature, with a preview of tomorrow and the day after.
</td>
<td valign="top">
<img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/reiter_zeitprogramme_en.png?v=2" alt="Time programmes tab showing the programme for today"><br>
<b>Time programmes.</b> Edit heating, hot water and circulation in blocks such as Mon–Fri.
</td>
</tr>
</table>

<details>
<summary>Tour in motion</summary>
<p align="center">
  <a href="https://xicetea.github.io/HeatNexus/ANLEITUNG#oberflaeche"><img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/panel_rundgang_en.gif?v=6" alt="Tour of the panel: overview, fault, controls, automation, maintenance, time programmes" width="860"></a>
</p>
</details>

<details>
<summary>All features</summary>

- **Discovery:** HeatNexus reads every function of the system, with ranges and options from the device.
- **Diagram:** It is built from the discovered parts and is also available as a card for your own dashboards.
- **Thermostat per heating circuit:** The timed override works as in the Windhager app.
- **Automation per heating circuit:** It pauses heating on mild days, lowers the temperature in sunshine and learns the house. The adaptive heating curve follows the room thermostats.
- **Analysis and maintenance:** They show care dates, report warmer flue gas since cleaning and tell how long the fuel lasts. On the heat pump the analysis compares the efficiency grade with the state after the last evaporator cleaning.
- **Burner runs:** On BioWIN and PuroWIN every run is listed with its duration and, where known, the reason it ended.
- **Electricity price and heating costs:** On AeroWIN and BioWIN you see cheap hours and the cost of heat per heat source.
- **Deliveries:** On the “Maintenance” tab you enter deliveries, also in bags. They give stock, consumption and costs per year.
- **Heat pump and hybrid:** AeroWIN and hybrid manager provide power, COP, SG Ready, silent mode and a cost comparison. The Energy Pilot takes electricity prices from Home Assistant (preview).
- **Menu view:** It shows the operating levels of a device as on the control panel, including the service and factory level for a limited time.
- **Gentle polling on the InfoWIN Touch:** In gentle mode you choose the runtime until the restart notice. The “Polling” card shows the requests per device. From software 3.3.0, many values arrive via Modbus TCP when the Modbus server is switched on.
- **Faults:** They appear in plain text with remedies, plus the message list of the control panel.
- **Monitoring:** Sensors report the system state, connection and response time per controller. Repairs list a faulty controller, system parts without values and modules whose clock is wrong.
- **Dashboard and blueprints:** A dashboard and seven automation blueprints are built from what the system provides. Switch the dashboard on in the settings.
- **Languages:** Panel, datapoints and fault texts in German, English and Dutch.

</details>

## What is detected

These series are supported:

<table>
<tr>
<td width="20%" align="center"><b>PuroWIN</b><br>Wood chips, pellets</td>
<td width="20%" align="center"><b>BioWIN</b><br>Pellets</td>
<td width="20%" align="center"><b>LogWIN</b><br>Log wood</td>
<td width="20%" align="center"><b>DuoWIN</b><br>Pellets and log wood</td>
<td width="20%" align="center"><b>AeroWIN</b><br>Heat pump</td>
</tr>
</table>

<details>
<summary>All series and modules</summary>

| Device | Type | Status |
|---|---|---|
| **InfoWIN Touch** | Control panel with touchscreen | Supported |
| **InfoWIN Plus** | Control panel with buttons | Supported |
| **PuroWIN** | Wood chips, pellets | Supported |
| **BioWIN**, BioWIN 2, BioWIN 2 Deluxe | Pellets | Supported |
| **LogWIN** Klassik and Premium | Log wood | Supported |
| **DuoWIN** | Pellets and log wood | Supported |
| **AeroWIN** Klassik, Premium, Deluxe | Heat pump | Supported |
| **BioWIN Hybrid** | Hybrid manager for BioWIN and AeroWIN | Supported |
| **UML/UMLZ**, B-PLMi, ZSP, switchover | Heating circuit, buffer charging, pumps and relays | Supported |
| **Infinity PLUS Wall**, buffer at the boiler | Heating circuit, hot water, buffer | Supported |
| **Infinity PLUS** | Heating circuit, hot water | Prepared |
| **BioWIN Alpha** | Pellets | Prepared |
| **FireWIN**, VarioWIN, BioWIN XL | Pellets | Prepared |
| **SilvaWIN** | Log wood | Prepared |
| **MultiWIN** | Gas condensing | Prepared |
| Cascade, other heat pumps, gas and oil boilers, electric heating | | Prepared |

</details>

**Supported:** checked on real systems with a full probe dump or diagnostics export. This applies to the series, not to each variant. **Prepared:** described in the device database, not yet checked on any system. Devices not listed are detected as soon as their type is in the device database.

**Not readable** are devices without an InfoWIN: AeroWIN Evolution, AeroWIN XP EDEL, FreshWIN, the solar controller of the SolarWIN and the REG standard controller. The BioWIN Ultegra needs an InfoWIN Touch.

## Installation

1. Search for **HeatNexus** under *Settings → Marketplace* and download it. Up to Home Assistant 2026.10 the catalog is called HACS. With HACS, restart Home Assistant after the download.
2. Add the **HeatNexus** integration under *Settings → Devices & services*. Home Assistant usually offers the controller as discovered.
3. Enter the address of the controller as IP or host name and the password, factory default `123`. If it was changed, see [Passwort herausfinden](https://xicetea.github.io/HeatNexus/ANLEITUNG#passwort-herausfinden) (German). Leave the port at 80 unless a port forwarding is in place, see [Port](https://xicetea.github.io/HeatNexus/ANLEITUNG#port) (German).
4. The last step shows what HeatNexus has found and selected. You can change it later in the HeatNexus panel under *Settings*.

The first run reads the whole system and takes up to two minutes. HeatNexus writes to a heating system. Service and factory parameters are switched off by default. You use HeatNexus at your own risk.

The InfoWIN Touch from software 2 on writes every request to a log that only a restart without power clears. HeatNexus counts along, polls it in gentle mode by default and reports when the restart is due. With software 2.x the device does not reliably restart by itself. See [InfoWIN Touch](https://xicetea.github.io/HeatNexus/ANLEITUNG#infowin-touch) (German).

<!-- ha-marketplace:exclude-start -->

<details>
<summary>Without the Marketplace or HACS</summary>

Copy `custom_components/heatnexus` from the [release](https://github.com/xIceTea/HeatNexus/releases/latest) into your configuration folder.

</details>

<!-- ha-marketplace:exclude-end -->

## Further reading

The guide is in German; the integration itself speaks German, English and Dutch.

| Topic | Pages of the guide |
|---|---|
| Getting started | [Setup](https://xicetea.github.io/HeatNexus/ANLEITUNG#einrichtung) · [Troubleshooting](https://xicetea.github.io/HeatNexus/ANLEITUNG#fehlersuche) |
| Using it | [Panel](https://xicetea.github.io/HeatNexus/ANLEITUNG#oberflaeche) · [Automation](https://xicetea.github.io/HeatNexus/ANLEITUNG#automatik) · [Diagram card](https://xicetea.github.io/HeatNexus/ANLEITUNG#karte) · [Blueprints and services](https://xicetea.github.io/HeatNexus/ANLEITUNG#vorlagen) |
| Reference | [Control](https://xicetea.github.io/HeatNexus/ANLEITUNG#regelung) · [Datapoints](https://xicetea.github.io/HeatNexus/ANLEITUNG#datenpunkte) · [Changes](https://github.com/xIceTea/HeatNexus/blob/main/CHANGELOG.md) |
| Contributing | [Discussions](https://github.com/xIceTea/HeatNexus/discussions) · [Report a bug](https://github.com/xIceTea/HeatNexus/issues) · [Tools and tests](https://github.com/xIceTea/HeatNexus/blob/main/tools/README.md) |

Is your system listed as “Prepared”, or missing? A [probe dump of your system](https://github.com/xIceTea/HeatNexus/issues/new?template=anlage.yml) helps to get it supported. For bugs, the diagnostics export helps most.

<a href="https://buymeacoffee.com/xicetea"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="40"></a>

HeatNexus is an independent project. It is neither developed nor supported by Windhager.

[GPL-3.0](https://github.com/xIceTea/HeatNexus/blob/main/LICENSE). Name and logo are excluded, see [`NOTICE`](https://github.com/xIceTea/HeatNexus/blob/main/NOTICE).
