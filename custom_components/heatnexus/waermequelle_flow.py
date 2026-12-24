"""Der Subeintrag für eine Wärmequelle ohne Windhager-Steuerung.

Zwei Schritte: erst Name, Bauart und Bedingungsart, dann die Felder der
gewählten Art und, außer beim Ofen, die Leitung im Schaubild. Die Regel selbst prüft `bedingung.py`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
import math
import re
from typing import Any

from homeassistant.config_entries import ConfigSubentryFlow, SubentryFlowResult
from homeassistant.const import CONF_HOST
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)
import voluptuous as vol

from . import bedingung, waermequelle
from .befund.quellenziele import MIT_BUCH
from .const import (
    CONF_LABEL,
    CONF_SYSTEMS,
    QUELLE_IM_PUFFER,
    QUELLE_IM_RAUM,
    QUELLE_KESSEL,
    QUELLE_SOLAR,
    QUELLEN_ARTEN,
    QUELLEN_MAX,
    QUELLEN_TEMPERATUREN,
)
from .texte import woerterbuch_des_eintrags

# Zustände, die für sich schon an oder aus bedeuten. Alles andere ist
# Klartext: Dort entscheidet die Auswahl, welcher Text als liefernd gilt.
BINAERE_ZUSTAENDE = frozenset({"on", "off", "true", "false"})
# Wie Home Assistant die beiden Schaltzustände anzeigt; der Wert bleibt roh.
ZUSTANDSTEXTE = {"on": "Ein", "off": "Aus"}


# Ersatzzustände von Home Assistant. Als Bedingung gewählt stünde die Quelle
# auf einem Zustand, den sie im Betrieb nie meldet.
OHNE_WAHL = frozenset({"unavailable", "unknown", "none", ""})
# Was die Leitung zum Puffer zeigt; ein Ofen heizt den Raum und hat keine.
LEITUNG_TEMPERATUREN = ("vorlauf", "ruecklauf")
SACK_MAX_KG = 1000.0
SAECKE_MAX = 4
REINIGUNG_MAX_H = 10000.0
# Leistung am Bus in 0,5-%-Schritten; die Schwelle prüft „mindestens“, 0,5 heißt also „über 0“.
LEISTUNG_EIN = 0.5


def quellen_schema(vorhanden: Mapping[str, Any]) -> vol.Schema:
    """Der erste Schritt: Bauart der Quelle und woran man sie erkennt."""
    regel = dict(vorhanden.get("bedingung") or {})
    return vol.Schema(
        {
            vol.Required("name", default=vorhanden.get("name", "")): str,
            vol.Required("art", default=vorhanden.get("art", QUELLE_SOLAR)): SelectSelector(
                SelectSelectorConfig(
                    options=list(QUELLEN_ARTEN),
                    mode=SelectSelectorMode.DROPDOWN,
                    translation_key="quellenart",
                )
            ),
            # Freiwillig, auch aus fremden Integrationen; das Schaubild zeigt den Wert in der Quelle.
            vol.Optional(
                "temperatur", description={"suggested_value": vorhanden.get("temperatur")}
            ): _temperaturwahl(),
            vol.Required(
                "bedingung_art", default=regel.get("art", bedingung.ART_ZUSTAND)
            ): SelectSelector(
                SelectSelectorConfig(
                    options=list(bedingung.ARTEN),
                    mode=SelectSelectorMode.LIST,
                    translation_key="bedingungsart",
                )
            ),
            # Freiwillig: Ein Kessel am Modul bekommt ohne Wahl die Kesselleistung vom Bus.
            vol.Optional(
                "quelle", description={"suggested_value": regel.get("quelle")}
            ): EntitySelector(),
        }
    )


def _temperaturwahl() -> EntitySelector:
    return EntitySelector(EntitySelectorConfig(domain="sensor", device_class="temperature"))


def leitung_schema(vorhanden: Mapping[str, Any]) -> vol.Schema:
    """Pumpe, Vorlauf und Rücklauf der Leitung zum Puffer; nur für Quellen mit Leitung."""
    return vol.Schema(
        {
            vol.Required("pumpe", default=bool(vorhanden.get("pumpe", False))): bool,
            **{
                vol.Optional(feld, description={"suggested_value": vorhanden.get(feld)}): (
                    _temperaturwahl()
                )
                for feld in LEITUNG_TEMPERATUREN
            },
        }
    )


def saecke_lesen(roh: Any) -> tuple[float, ...] | None:
    """Sackgrößen in kg aus `15; 12,5`; leer heißt keine, `None` eine Angabe, die keine ist."""
    if isinstance(roh, list | tuple):
        teile = [str(teil) for teil in roh]
    else:
        teile = re.split(r"[;\s]+", str(roh or "").strip())
    groessen: list[float] = []
    for teil in (teil for teil in teile if teil):
        try:
            kg = float(teil.replace(",", "."))
        except ValueError:
            return None
        if not math.isfinite(kg) or not 0 < kg <= SACK_MAX_KG or round(kg * 1000) <= 0:
            return None
        # Auf ganze Gramm, denn die Kennung der Taste trägt das Gewicht in Gramm.
        kg = round(kg * 1000) / 1000
        if kg not in groessen:
            groessen.append(kg)
    return tuple(groessen) if len(groessen) <= SAECKE_MAX else None


def saecke_text(roh: Any) -> str | None:
    """Gespeicherte Sackgrößen als Text des Formulars; ein eingegebener Text bleibt, wie er ist."""
    if isinstance(roh, str) or not roh:
        return roh or None
    return "; ".join(f"{kg:g}".replace(".", ",") for kg in roh)


def buch_schema(vorhanden: Mapping[str, Any]) -> vol.Schema:
    """Säcke zählen und Reinigung nach Betriebsstunden; leer heißt aus."""
    return vol.Schema(
        {
            vol.Optional(
                "saecke", description={"suggested_value": saecke_text(vorhanden.get("saecke"))}
            ): TextSelector(),
            vol.Optional(
                "reinigung_h", description={"suggested_value": vorhanden.get("reinigung_h")}
            ): NumberSelector(
                NumberSelectorConfig(
                    min=1,
                    max=REINIGUNG_MAX_H,
                    step=1,
                    unit_of_measurement="h",
                    mode=NumberSelectorMode.BOX,
                )
            ),
        }
    )


def _buch(art: Any, user_input: Mapping[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    """Die Felder des Brennstoffbuchs; eine andere Bauart verliert beide."""
    if art not in MIT_BUCH:
        return dict.fromkeys(waermequelle.BUCH_FELDER), {}
    saecke = saecke_lesen(user_input.get("saecke"))
    if saecke is None:
        return {}, {"saecke": "saecke_ungueltig"}
    stunden = user_input.get("reinigung_h")
    return {"saecke": list(saecke) or None, "reinigung_h": float(stunden) if stunden else None}, {}


def hat_leitung(art: Any) -> bool:
    """Ob die Bauart eine Leitung zum Puffer hat; ein Ofen heizt den Raum, ein Heizstab sitzt im Puffer."""
    return art not in QUELLE_IM_RAUM | QUELLE_IM_PUFFER


def zustandsvorschlaege(hass: Any, entity_id: str | None) -> list[str]:
    """Die Zustände, die eine Entität kennt – als Vorschlag, nicht als Grenze."""
    zustand = hass.states.get(entity_id) if entity_id else None
    if zustand is None:
        return []
    # Nur eine Liste gilt: Unter `options` legen fremde Entitäten auch anderes ab.
    optionen = zustand.attributes.get("options")
    vorschlaege = [
        str(wert)
        for wert in (optionen if isinstance(optionen, (list, tuple)) else [])
        if str(wert).strip().lower() not in OHNE_WAHL
    ]
    jetzt = str(zustand.state)
    if jetzt.strip().lower() not in OHNE_WAHL and jetzt not in vorschlaege:
        vorschlaege.append(jetzt)
    return vorschlaege


def _zustandstext(wert: str, uebersetzt: Callable[[str], str]) -> str:
    """Schaltzustände in der Sprache der Oberfläche, fremder Klartext unverändert."""
    text = ZUSTANDSTEXTE.get(wert.strip().lower())
    return uebersetzt(text) if text else wert


def regel_schema(
    art: str,
    vorhanden: Mapping[str, Any],
    vorschlaege: list[str],
    uebersetzt: Callable[[str], str] = str,
) -> vol.Schema:
    """Der zweite Schritt: nur die Felder, die zur gewählten Bedingung gehören."""
    regel = dict(vorhanden.get("bedingung") or {})
    if art == bedingung.ART_ZUSTAND:
        gewaehlt = [str(wert) for wert in (regel.get("zustaende") or [])]
        optionen = list(dict.fromkeys([*vorschlaege, *gewaehlt]))
        # Meldet die Entität Klartext, ist die Auswahl Pflicht: Sonst gälte
        # jeder Text als an, auch einer, der „aus" bedeutet.
        klartext = any(wert.lower() not in BINAERE_ZUSTAENDE for wert in optionen)
        feld = vol.Required if klartext else vol.Optional
        return vol.Schema(
            {
                feld(
                    "zustaende", description={"suggested_value": regel.get("zustaende")}
                ): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(
                                value=wert,
                                label=_zustandstext(wert, uebersetzt),
                            )
                            for wert in optionen
                        ],
                        mode=SelectSelectorMode.DROPDOWN,
                        multiple=True,
                        custom_value=True,
                    )
                )
            }
        )
    felder: dict[Any, Any] = {}
    if art == bedingung.ART_DIFFERENZ:
        felder[vol.Required("gegen", description={"suggested_value": regel.get("gegen")})] = (
            EntitySelector()
        )
    felder[vol.Required("ein", description={"suggested_value": regel.get("ein")})] = NumberSelector(
        NumberSelectorConfig(mode=NumberSelectorMode.BOX, step="any")
    )
    felder[vol.Optional("aus", description={"suggested_value": regel.get("aus")})] = NumberSelector(
        NumberSelectorConfig(mode=NumberSelectorMode.BOX, step="any")
    )
    return vol.Schema(felder)


def _temperaturen(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Die gewählten Temperaturen; ein geleertes Feld steht als None."""
    return {feld: user_input.get(feld) or None for feld in QUELLEN_TEMPERATUREN}


def _leitung(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Die Felder der Leitung, soweit die Eingabe sie trägt; der erste Schritt fragt sie nicht ab."""
    stand: dict[str, Any] = {}
    if "pumpe" in user_input:
        stand["pumpe"] = bool(user_input["pumpe"])
    stand.update(
        {feld: user_input[feld] or None for feld in LEITUNG_TEMPERATUREN if feld in user_input}
    )
    return stand


def eingabe_als_stand(user_input: Mapping[str, Any]) -> dict[str, Any]:
    """Die Eingabe in die Form bringen, die das Formular als Vorgabe liest."""
    return {
        "name": user_input.get("name", ""),
        "art": user_input.get("art", QUELLE_SOLAR),
        "temperatur": user_input.get("temperatur") or None,
        **_leitung(user_input),
        **{feld: user_input[feld] for feld in waermequelle.BUCH_FELDER if feld in user_input},
        "bedingung": {
            "art": user_input.get("bedingung_art"),
            "quelle": user_input.get("quelle"),
            "gegen": user_input.get("gegen"),
            "ein": user_input.get("ein"),
            "aus": user_input.get("aus"),
            "zustaende": user_input.get("zustaende"),
        },
    }


def stand_zusammenfuehren(
    vorhanden: Mapping[str, Any], user_input: Mapping[str, Any]
) -> dict[str, Any]:
    """Die Eingabe über den bisherigen Stand legen, ohne ihn zu leeren.

    Der erste Schritt fragt die Grenzen nicht ab; beim Ändern stünden sie
    sonst leer im zweiten.
    """
    stand = {**vorhanden, **eingabe_als_stand(user_input)}
    stand["bedingung"] = {
        **dict(vorhanden.get("bedingung") or {}),
        **{name: wert for name, wert in stand["bedingung"].items() if wert is not None},
    }
    return stand


def stand_als_eingabe(stand: Mapping[str, Any]) -> dict[str, Any]:
    """Der gemerkte Stand in der flachen Form des Formulars."""
    regel = dict(stand.get("bedingung") or {})
    return {
        "name": stand.get("name", ""),
        "art": stand.get("art", QUELLE_SOLAR),
        "pumpe": bool(stand.get("pumpe", False)),
        **{feld: stand.get(feld) for feld in QUELLEN_TEMPERATUREN},
        **{feld: stand.get(feld) for feld in waermequelle.BUCH_FELDER},
        "bedingung_art": regel.get("art"),
        "quelle": regel.get("quelle"),
        "gegen": regel.get("gegen"),
        "ein": regel.get("ein"),
        "aus": regel.get("aus"),
        "zustaende": regel.get("zustaende"),
    }


def quelle_aus_eingabe(
    user_input: Mapping[str, Any],
    uebersetzt: Callable[[str], str] = str,
) -> tuple[dict[str, Any] | None, dict[str, str]]:
    """Die Eingabe zu einer Wärmequelle machen, oder die Fehler nennen."""
    regel = {
        "art": user_input.get("bedingung_art"),
        "quelle": user_input.get("quelle"),
        "gegen": user_input.get("gegen"),
        "ein": user_input.get("ein"),
        "aus": user_input.get("aus"),
        "zustaende": user_input.get("zustaende"),
    }
    if not bedingung.vollstaendig(regel):
        return None, {"base": "bedingung_unvollstaendig"}
    art = user_input.get("art", QUELLE_SOLAR)
    buch, fehler = _buch(art, user_input)
    if fehler:
        return None, fehler
    temperaturen = _temperaturen(user_input)
    if not hat_leitung(art):
        temperaturen.update(dict.fromkeys(LEITUNG_TEMPERATUREN))
    return {
        # Ein leerer Name ließe den Subeintrag ohne Titel in der Übersicht
        # stehen. Die Bauart benennt die Quelle dann für ihn.
        "name": (user_input.get("name") or "").strip()
        or uebersetzt(QUELLEN_ARTEN.get(art, "Wärmequelle")),
        "art": art,
        "pumpe": hat_leitung(art) and bool(user_input.get("pumpe", False)),
        **temperaturen,
        **buch,
        "bedingung": waermequelle.bedingung_pruefen(regel),
    }, {}


class WaermequelleSubentryFlow(ConfigSubentryFlow):
    """Eine Wärmequelle anlegen oder ändern.

    Sie gehört zu einer Anlage; steht nur eine im Eintrag, entfällt die Frage.
    """

    def __init__(self) -> None:
        """Anlage, Richtung des Ablaufs und was der erste Schritt ergab."""
        self._host: str = ""
        self._aendern: bool = False
        self._stand: dict[str, Any] = {}

    def _systeme(self) -> list[dict[str, Any]]:
        return self._get_entry().data.get(CONF_SYSTEMS, [])

    def _vorhandene_quellen(self) -> list[dict[str, Any]]:
        """Die schon angelegten Quellen – ihre Kennungen bleiben vergeben."""
        return [dict(sub.data or {}) for sub in waermequelle.subeintraege(self._get_entry())]

    def _quellen_der_anlage(self) -> list[dict[str, Any]]:
        """Die Quellen dieser Anlage – mehr fasst ihr Schaubild nicht."""
        return [q for q in self._vorhandene_quellen() if q.get(CONF_HOST) == self._host]

    def _bezeichnung(self, host: str) -> str:
        system = next((s for s in self._systeme() if s[CONF_HOST] == host), {})
        return system.get(CONF_LABEL) or host

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        """Zu welcher Anlage die neue Quelle gehört."""
        systeme = self._systeme()
        if len(systeme) == 1:
            self._host = systeme[0][CONF_HOST]
            return await self.async_step_quelle()
        if user_input is not None:
            self._host = user_input[CONF_HOST]
            return await self.async_step_quelle()
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(
                                    value=system[CONF_HOST],
                                    label=self._bezeichnung(system[CONF_HOST]),
                                )
                                for system in systeme
                            ],
                            mode=SelectSelectorMode.LIST,
                        )
                    )
                }
            ),
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Eine vorhandene Quelle ändern."""
        self._aendern = True
        self._host = str(self._get_reconfigure_subentry().data.get(CONF_HOST) or "")
        return await self.async_step_quelle(user_input)

    async def async_step_quelle(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Bauart der Quelle und die Entität, an der man sie erkennt."""
        vorhanden: dict[str, Any] = {}
        if self._aendern:
            sub = self._get_reconfigure_subentry()
            vorhanden = {"name": sub.title, **(sub.data or {})}
        elif len(self._quellen_der_anlage()) >= QUELLEN_MAX:
            return self.async_abort(reason="zu_viele")

        errors: dict[str, str] = {}
        if user_input is not None:
            self._stand = stand_zusammenfuehren(vorhanden, user_input)
            # Ein geleertes Feld fehlt in der Eingabe; die bisherige Entität bliebe sonst stehen.
            self._stand["bedingung"]["quelle"] = user_input.get("quelle")
            # Nur beim Anlegen: Beim Ändern bleibt ein bewusst geleertes Feld leer.
            if (
                not self._aendern
                and self._stand.get("art") == QUELLE_KESSEL
                and not self._stand.get("temperatur")
            ):
                self._stand["temperatur"] = waermequelle.kessel_am_bus(
                    self.hass, self._get_entry(), self._host
                )
            errors = self._quelle_pruefen()
            if not errors:
                return await self.async_step_regel()
            vorhanden = self._stand

        return self.async_show_form(
            step_id="quelle",
            data_schema=quellen_schema(vorhanden),
            errors=errors,
            description_placeholders={"anlage": self._bezeichnung(self._host)},
        )

    def _quelle_pruefen(self) -> dict[str, str]:
        """Name und Entität; ein neuer Kessel ohne Entität nimmt die Kesselleistung vom Bus."""
        if not str(self._stand.get("name") or "").strip():
            return {"name": "name_fehlt"}
        if (self._stand.get("bedingung") or {}).get("quelle"):
            return {}
        # Nur bei der Vorgabe des Formulars oder schon gewählter Schwelle; eine andere Art bleibt.
        art = (self._stand.get("bedingung") or {}).get("art")
        vorschlag = art in (bedingung.ART_ZUSTAND, bedingung.ART_SCHWELLE)
        if not self._aendern and vorschlag and self._stand.get("art") == QUELLE_KESSEL:
            leistung = waermequelle.kessel_am_bus(
                self.hass, self._get_entry(), self._host, "kesselleistung"
            )
            if leistung:
                self._stand["bedingung"] = {
                    "art": bedingung.ART_SCHWELLE,
                    "quelle": leistung,
                    "ein": LEISTUNG_EIN,
                }
                return {}
        return {"quelle": "quelle_fehlt"}

    async def async_step_regel(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Wann die Quelle liefert. Jede Bedingungsart fragt eigene Felder ab, dazu die Leitung."""
        regel = dict(self._stand.get("bedingung") or {})
        leitung = hat_leitung(self._stand.get("art"))
        buch = self._stand.get("art") in MIT_BUCH
        errors: dict[str, str] = {}
        if user_input is not None:
            eingabe = {**stand_als_eingabe(self._stand), **user_input}
            # Ein geleertes Feld fehlt in der Eingabe; es darf den alten Wert nicht stehen lassen.
            eingabe.update({feld: user_input.get(feld) for feld in ("aus", "zustaende")})
            if leitung:
                eingabe.update({feld: user_input.get(feld) for feld in LEITUNG_TEMPERATUREN})
            if buch:
                eingabe.update({feld: user_input.get(feld) for feld in waermequelle.BUCH_FELDER})
            quelle, errors = quelle_aus_eingabe(
                eingabe, woerterbuch_des_eintrags(self.hass, self._get_entry())
            )
            if quelle is not None:
                return self._sichern(quelle)
            # Nach einem Fehler steht wieder da, was eingegeben wurde.
            self._stand = stand_zusammenfuehren(self._stand, eingabe)
            self._stand["bedingung"].update({feld: eingabe[feld] for feld in ("aus", "zustaende")})
            regel = dict(self._stand.get("bedingung") or {})

        schema = regel_schema(
            str(regel.get("art") or ""),
            self._stand,
            zustandsvorschlaege(self.hass, regel.get("quelle")),
            woerterbuch_des_eintrags(self.hass, self._get_entry()),
        )
        if leitung:
            schema = schema.extend(leitung_schema(self._stand).schema)
        if buch:
            schema = schema.extend(buch_schema(self._stand).schema)
        return self.async_show_form(
            step_id="regel",
            data_schema=schema,
            errors=errors,
            description_placeholders={"quelle": self._quellenname(regel.get("quelle"))},
        )

    def _quellenname(self, entity_id: str | None) -> str:
        """Wie die Entität heißt, die über die Quelle entscheidet."""
        zustand = self.hass.states.get(entity_id) if entity_id else None
        if zustand is None:
            return str(entity_id or "")
        return str(zustand.attributes.get("friendly_name") or entity_id)

    def _sichern(self, quelle: dict[str, Any]) -> SubentryFlowResult:
        """Die fertige Quelle ablegen und die Anlage neu laden.

        Die Plattformen lesen die Subeinträge beim Einrichten. Ohne Neuladen
        entstünde die Entität der Quelle erst beim nächsten Start.
        """
        eintrag = self._get_entry()
        vorhanden = dict(self._get_reconfigure_subentry().data or {}) if self._aendern else {}
        daten = {
            CONF_HOST: self._host,
            "id": vorhanden.get("id") or waermequelle.quelle_id(self._vorhandene_quellen()),
            "art": quelle["art"],
            "pumpe": quelle["pumpe"],
            "bedingung": quelle["bedingung"],
        }
        daten.update({feld: quelle[feld] for feld in QUELLEN_TEMPERATUREN if quelle[feld]})
        daten.update({f: quelle[f] for f in waermequelle.BUCH_FELDER if quelle.get(f)})
        if self._aendern:
            waermequelle.abgewaehlte_entfernen(
                self.hass, eintrag, self._get_reconfigure_subentry().subentry_id, daten
            )
            ergebnis = self.async_update_and_abort(
                eintrag,
                self._get_reconfigure_subentry(),
                title=quelle["name"],
                data=daten,
            )
        else:
            ergebnis = self.async_create_entry(title=quelle["name"], data=daten)
        self.hass.config_entries.async_schedule_reload(eintrag.entry_id)
        return ergebnis
