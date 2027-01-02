"""Reparaturabläufe für die Hinweise, die HeatNexus setzt."""

from __future__ import annotations

from dataclasses import replace
import logging
import re
from typing import Any

from homeassistant.components.repairs import RepairsFlow
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import issue_registry as ir

from . import protokoll, verwaiste
from .const import DOMAIN
from .erkennungsstand import anlagenname, ausstehend, laufzeitdaten, systems
from .hinweise import ADRESSE_IM_TEXT, hinweis_kennung, schluessel_laden

_LOGGER = logging.getLogger(__name__)

# Hinweise zu einer Adresse des Eintrags.
ADRESSHINWEISE = (
    "energy_pilot_gescheitert",
    "lon_zurueckgelesen",
    "moduluhren",
    "modul_stumm",
    "nicht_erreichbar",
    "protokoll",
    "protokoll_dringend",
    "protokoll_unbekannt",
    "sparbestand_angebot",
    "sparbestand_ohne_touch",
    "sprache_neustart",
    "stromtarif_pruefung",
    "stumme_teile",
    "zirkulation_ohne_ein",
)
MIT_EINTRAG = (*ADRESSHINWEISE, "hybridpreis_alter_tarif", "verbindung")
OHNE_EINTRAG = (
    "automatik_kalt",
    "automatik_nur_ww",
    "automatik_prognose",
    "automatik_ruecknahme",
    "automatik_sicherheit",
    "automatik_start",
    "ruecksprung",
)


def _arten(arten: tuple[str, ...]) -> str:
    # Die längere Art zuerst und ohne Rückgriff auf die kürzere: „protokoll_dringend“ beginnt
    # mit „protokoll“, und seine neue Kennung gälte sonst als alte mit dem Eintrag „dringend“.
    return f"(?>{'|'.join(sorted(arten, key=len, reverse=True))})"


_KENNUNG = re.compile(
    rf"(?:({_arten(MIT_EINTRAG)})_([0-9A-Za-z]+)|({_arten(OHNE_EINTRAG)}))_(?![0-9a-f]{{10}}$)(.+)"
)


async def kennungen_umstellen(hass: HomeAssistant) -> None:
    """Hinweise mit Adresse oder Seriennummer in der Kennung umbenennen; ignorierte bleiben ignoriert."""
    await schluessel_laden(hass)
    register = ir.async_get(hass)
    for (domaene, alt), hinweis in list(register.issues.items()):
        treffer = _KENNUNG.fullmatch(alt) if domaene == DOMAIN else None
        if treffer is None:
            continue
        art, entry_id, merkmal = treffer[1] or treffer[3], treffer[2] or "", treffer[4]
        neu = hinweis_kennung(art, merkmal, entry_id)
        if (DOMAIN, neu) not in register.issues or hinweis.dismissed_version:
            register.issues[(DOMAIN, neu)] = replace(
                hinweis,
                issue_id=neu,
                translation_placeholders=_ohne_adresse(hass, hinweis, entry_id, merkmal),
            )
        # Das Löschen speichert das Register samt der neuen Kennung.
        ir.async_delete_issue(hass, DOMAIN, alt)


def _ohne_adresse(
    hass: HomeAssistant, hinweis: ir.IssueEntry, entry_id: str, merkmal: str
) -> dict[str, str] | None:
    """Die Platzhalter eines bleibenden Hinweises, mit dem Namen der Anlage statt ihrer Adresse."""
    eintrag = hass.config_entries.async_get_entry(entry_id) if entry_id else None
    hosts = {s[CONF_HOST] for s in systems(eintrag)} if eintrag else set()

    def name(wert: str) -> str:
        if wert in hosts:
            return anlagenname(hass, eintrag, wert)
        if wert != merkmal and not ADRESSE_IM_TEXT.search(wert):
            return wert
        return anlagenname(hass, eintrag, merkmal) if eintrag else "HeatNexus"

    platzhalter = hinweis.translation_placeholders
    return platzhalter and {k: name(v) for k, v in platzhalter.items()}


def adresshinweise_entfernen(hass: HomeAssistant, entry_id: str, host: str = "") -> None:
    """Die Hinweise einer Adresse des Eintrags löschen; ohne Adresse die aller Adressen."""
    if host:
        for art in ADRESSHINWEISE:
            ir.async_delete_issue(hass, DOMAIN, hinweis_kennung(art, host, entry_id))
        return
    anfaenge = tuple(f"{art}_{entry_id}_" for art in ADRESSHINWEISE)
    for domaene, kennung in list(ir.async_get(hass).issues):
        if domaene == DOMAIN and kennung.startswith(anfaenge):
            ir.async_delete_issue(hass, DOMAIN, kennung)


class VerwaisteFlow(RepairsFlow):
    """Fragt nach, ob Entitäten ohne Datenpunkt gelöscht oder behalten werden."""

    def __init__(self, entry_id: str) -> None:
        self._entry_id = entry_id
        self._gezeigt: set[str] = set()

    def _bestand(self) -> tuple[ConfigEntry, dict] | None:
        """Eintrag und Koordinatoren; None, solange nicht jede Anlage geladen ist."""
        eintrag = self.hass.config_entries.async_get_entry(self._entry_id)
        if eintrag is not None and ausstehend(eintrag):
            return None
        daten = laufzeitdaten(eintrag) if eintrag else None
        koordinatoren = (daten or {}).get("coordinators") or {}
        return (eintrag, koordinatoren) if koordinatoren else None

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if (bestand := self._bestand()) is None:
            # Ohne geladene Anlage steht nicht fest, welche Datenpunkte es
            # gibt – und damit auch nicht, was fehlt.
            return self.async_abort(reason="nicht_geladen")
        eintrag, koordinatoren = bestand
        gefunden = verwaiste.finden(self.hass, eintrag, koordinatoren)
        if not gefunden:
            # Der Hinweis zählte vor einem späteren Abruf; inzwischen fehlt nichts mehr.
            verwaiste.hinweis_pflegen(self.hass, eintrag, 0)
            return self.async_abort(reason="nichts_verwaist")
        self._gezeigt = {e.entity_id for e in gefunden}
        # Die Beschriftung steht übersetzt zwischen den beiden Platzhaltern; das HTML kommt von hier.
        return self.async_show_menu(
            step_id="confirm",
            menu_options=["loeschen", "behalten"],
            description_placeholders={
                "anzahl": str(len(gefunden)),
                "liste_anfang": "<details><summary>",
                "liste_ende": f"</summary>\n\n{verwaiste.liste(gefunden)}\n\n</details>",
            },
        )

    async def async_step_loeschen(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if (bestand := self._bestand()) is None:
            return self.async_abort(reason="nicht_geladen")
        # Löschen lässt sich nicht zurücknehmen: nur, was der Dialog gezeigt hat.
        verwaiste.entfernen(self.hass, *bestand, nur=self._gezeigt)
        return self.async_create_entry(title="", data={})

    async def async_step_behalten(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if (bestand := self._bestand()) is None:
            return self.async_abort(reason="nicht_geladen")
        eintrag, koordinatoren = bestand
        # Nur, was der Dialog gezeigt hat und noch immer fehlt.
        gefunden = verwaiste.finden(self.hass, eintrag, koordinatoren)
        verwaiste.merken(self.hass, [e for e in gefunden if e.entity_id in self._gezeigt])
        return self.async_create_entry(title="", data={})


class ProtokollFlow(RepairsFlow):
    """Bestätigt den Neustart des InfoWIN Touch, für jeden Hinweis dazu; danach zählt HeatNexus neu."""

    def __init__(self, entry_id: str, host: str, anlage: str) -> None:
        self._entry_id = entry_id
        self._host = host
        self._anlage = anlage

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, Any] | None = None) -> FlowResult:
        if user_input is None:
            return self.async_show_form(
                step_id="confirm",
                description_placeholders={
                    "anlage": self._anlage,
                    "hinweis_mb": str(protokoll.HINWEIS_BYTE // protokoll.BYTE_JE_MB),
                    "dringend_mb": str(protokoll.DRINGEND_BYTE // protokoll.BYTE_JE_MB),
                },
            )
        await protokoll.zuruecksetzen(self.hass, self._entry_id, self._host)
        return self.async_create_entry(title="", data={})


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, str | int | float | None] | None
) -> RepairsFlow:
    """Den Ablauf zu einem Hinweis erzeugen.

    Die Kennung entscheidet, welcher Ablauf startet: Ein zweiter Hinweis darf
    nicht in diesem hier landen und Entitäten löschen.
    """
    if issue_id.startswith("protokoll_"):
        daten = data or {}
        return ProtokollFlow(
            str(daten.get("entry_id", "")),
            str(daten.get("host", "")),
            str(daten.get("anlage", "")),
        )
    if not issue_id.startswith(verwaiste.SCHLUESSEL):
        raise ValueError(f"Kein Reparaturablauf für {issue_id}")
    entry_id = str((data or {}).get("entry_id", ""))
    if not entry_id:
        _LOGGER.warning("Hinweis %s ohne Zuordnung zu einer Anlage", issue_id)
    return VerwaisteFlow(entry_id)
