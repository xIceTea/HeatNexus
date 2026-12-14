"""Eine Feldhilfe, die Auswahlwerte aufzählt, nennt nur Werte, die das Feld kennt.

Jede Testanlage läuft auf Deutsch durch die volle Einrichtung. Eine Anlage bietet
oft nur einen Teil der Werte an; ein Wert aus der Herstellertabelle derselben
Adresse gilt deshalb auch.
"""

from __future__ import annotations

import re

import pytest

from .anlagenkatalog import anlagen
from .conftest import requires_frontend, requires_ha, requires_moderne_ha
from .test_anlagenkatalog_ha import _abbauen, _einrichten

pytestmark = [requires_ha(), requires_frontend(), requires_moderne_ha()]

# „• Standby — Heizung aus“: der Wert steht vor dem Gedankenstrich.
AUFZAEHLUNG = re.compile(r"^• (.+?) — ", re.MULTILINE)
SPANNE = re.compile(r"^(.*?)(\d+) bis (\d+)$")


@pytest.fixture(autouse=True)
def _eigene_integration(enable_custom_integrations):
    return enable_custom_integrations


def genannte_werte(text: str) -> list[str]:
    """Die Werte einer Aufzählung; „Programm 1 bis 3“ steht für drei Werte."""
    werte = []
    for wert in AUFZAEHLUNG.findall(text or ""):
        if spanne := SPANNE.match(wert):
            vorne, von, bis = spanne.group(1), int(spanne.group(2)), int(spanne.group(3))
            werte += [f"{vorne}{n}" for n in range(von, bis + 1)]
        else:
            werte.append(wert)
    return werte


def test_eine_spanne_steht_fuer_jeden_wert():
    text = "Wahl:\n\n• Standby — aus\n• Programm 1 bis 3 — nach Zeitprogramm\n"
    assert genannte_werte(text) == ["Standby", "Programm 1", "Programm 2", "Programm 3"]


def _fehlende(text: str, eintrag: dict, optionen: list[str]) -> list[str]:
    from custom_components.heatnexus.helpers import enum_texte

    bekannt = {o.casefold() for o in optionen}
    if eintrag.get("adresse"):
        bekannt |= {t.casefold() for t in enum_texte({"enum": eintrag["adresse"]}).values()}
    return [w for w in genannte_werte(text) if w.casefold() not in bekannt]


def _feldhilfen(nutzlast) -> list[tuple[str, str]]:
    """Jedes Paar aus Entität und Erklärung in der Nutzlast: `hilfe` zu `entity`, `x_hilfe` zu `x`."""
    paare = []
    if isinstance(nutzlast, dict):
        for schluessel, wert in nutzlast.items():
            if isinstance(wert, str) and schluessel.endswith("hilfe"):
                feld = "entity" if schluessel == "hilfe" else schluessel.removesuffix("_hilfe")
                if isinstance(nutzlast.get(feld), str):
                    paare.append((nutzlast[feld], wert))
            else:
                paare += _feldhilfen(wert)
    elif isinstance(nutzlast, list):
        for wert in nutzlast:
            paare += _feldhilfen(wert)
    return paare


@pytest.mark.parametrize("anlage", anlagen())
async def test_jede_aufzaehlung_passt_zu_den_optionen_ihres_felds(hass, anlage):
    from custom_components.heatnexus.dashboard.anlagen import anlagen_lesen
    from custom_components.heatnexus.panel import panel_daten
    from custom_components.heatnexus.panel.hilfe import hilfe_zu

    eintrag = await _einrichten(hass, anlage, "alles", sprache="de")
    try:
        falsch = []
        je_entitaet = {}
        for gelesen in anlagen_lesen(hass):
            for teil in gelesen["teile"]:
                for e in teil["entitaeten"]:
                    je_entitaet[e["entity_id"]] = e
                    optionen = list((e.get("optionen") or {}).values())
                    if fehlt := _fehlende(hilfe_zu(e), e, optionen):
                        falsch.append(f"{teil['name']} · {e['name']} ({e.get('adresse')}): {fehlt}")
        for entity, text in _feldhilfen(panel_daten(hass)["anlagen"]):
            zustand = hass.states.get(entity)
            optionen = list((zustand.attributes.get("options") if zustand else None) or [])
            if fehlt := _fehlende(text, je_entitaet.get(entity, {}), optionen):
                falsch.append(f"{entity}: {fehlt}")
        assert not falsch, falsch
    finally:
        await _abbauen(hass, eintrag)


@pytest.mark.parametrize("sprache", ["de", "en"])
async def test_der_silentmode_nennt_nur_die_stufen_seiner_auswahl(hass, sprache):
    from custom_components.heatnexus.panel import panel_daten

    eintrag = await _einrichten(hass, "aerowin-deluxe", "alles", sprache=sprache)
    try:
        anlagen = panel_daten(hass)["anlagen"]
        karte = next(k for a in anlagen for k in a["steuerung"]["waermepumpen"])
        optionen = hass.states.get(karte["silentmode"]).attributes["options"]
        assert ("Mode 2" in optionen) == ("Mode 2" in karte["silentmode_hilfe"]), optionen
    finally:
        await _abbauen(hass, eintrag)
