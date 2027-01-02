"""Die Felder der Seite „Einstellungen“ im Panel, abgelesen aus den Formularen des Options-Dialogs.

Eine neue Option im Dialog bekommt so von selbst ein Feld; ohne Zuordnung steht es unter „Erweitert“.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from types import SimpleNamespace
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import CONF_PASSWORD
from homeassistant.core import HomeAssistant, valid_entity_id
from homeassistant.helpers import label_registry as lr
from homeassistant.helpers.selector import (
    EntitySelector,
    LabelSelector,
    NumberSelector,
    Selector,
    SelectSelector,
    SelectSelectorConfig,
)
from homeassistant.helpers.translation import async_get_translations
import voluptuous as vol

from . import abrufwahl, pelletpreis_felder, strompreis
from .client.abrufumfang import abrufminuten
from .const import (
    ABRUF_FELDER,
    ABRUFMINUTEN,
    ADVANCED_LEVELS,
    ALL_LEVELS,
    AUTOMATISCH,
    CONF_ABRUF,
    CONF_ABRUF_EINSTELLWERTE,
    CONF_AUSSENTEMPERATUR,
    CONF_DASHBOARD,
    CONF_ENABLE_ADVANCED,
    CONF_HEIZRAUM,
    CONF_HILFE,
    CONF_LABEL,
    CONF_LEVELS,
    CONF_LOESCHEN_NUTZER,
    CONF_LON,
    CONF_MARKEN,
    CONF_MODBUS,
    CONF_MODBUS_PORT,
    CONF_SPRACHE,
    CONF_SPRACHE_ANLAGE,
    CONF_STOERUNG_ZURUECKSETZEN,
    CONF_STROMTARIF_QUELLE,
    CONF_WRITABLE_ADVANCED,
    CONF_ZUSATZGRUPPEN,
    CONF_ZUSATZWERTE,
    DEFAULT_LEVELS,
    DOMAIN,
    LAUFZEITEN_TAGE,
    LEVEL_OEM,
    LEVEL_SERVICE,
    MARKEN_MAX_KARTEN,
    MODBUS_FELDER,
    PROFIL_INDIVIDUELL,
    PROFIL_SCHONGANG,
    PROFIL_STANDARD,
)
from .einzelwerte import EINZELWERTE, ausgesucht
from .erkennungsstand import laufzeit_der_anlage, liest_ein
from .formulare import UEBERSTEUERUNG, WAEHLBAR, zusatzwerte_feld
from .optionsformular import (
    abruffeld,
    allgemein_schema,
    koordinator,
    modbusfelder,
    system_schema,
    zusatzkandidaten,
)
from .preisabruf import kann_tagespreise
from .stilllegung import im_grundbestand
from .stromtarif import faktoren

VERBINDUNG = "verbindung"
ABRUF = "abruf"
WERTE = "werte"
STROMPREIS = "strompreis"
PELLETPREIS = "pelletpreis"
OBERFLAECHE = "oberflaeche"
LAGER = "lager"
ERWEITERT = "erweitert"

UMFANG = "umfang"
INDIVIDUELL = "individuell"
# Je Wahl die Fachebenen und ob ihre Entitäten gleich an sind; alles andere heißt „individuell“.
UMFAENGE: dict[str, tuple[frozenset[str], bool]] = {
    "alltag": (frozenset({LEVEL_SERVICE}), False),
    "fachparameter": (frozenset({LEVEL_SERVICE}), True),
    "herstellerparameter": (frozenset({LEVEL_SERVICE, LEVEL_OEM}), True),
}

# Die Gruppen gehen in den Einzelwerten auf.
OHNE_FELD = frozenset({CONF_ZUSATZGRUPPEN})

BEREICHE = {
    **dict.fromkeys((CONF_LABEL, CONF_LON, CONF_MODBUS, CONF_MODBUS_PORT), VERBINDUNG),
    **dict.fromkeys((CONF_ABRUF, *(s for s, *_ in ABRUFMINUTEN)), ABRUF),
    **dict.fromkeys((UMFANG, CONF_WRITABLE_ADVANCED, CONF_ZUSATZWERTE), WERTE),
    **dict.fromkeys(strompreis.OPTIONEN, STROMPREIS),
    **dict.fromkeys(pelletpreis_felder.OPTIONEN, PELLETPREIS),
    **dict.fromkeys(
        (
            CONF_HILFE,
            CONF_SPRACHE,
            CONF_SPRACHE_ANLAGE,
            *(schluessel for schluessel, *_ in UEBERSTEUERUNG),
            CONF_AUSSENTEMPERATUR,
            CONF_HEIZRAUM,
            CONF_STOERUNG_ZURUECKSETZEN,
            CONF_LOESCHEN_NUTZER,
        ),
        OBERFLAECHE,
    ),
}


def _bereich(kennung: str) -> str:
    """Der Abschnitt der Seite; die Lagerfelder tragen ab dem zweiten Kessel eine Nummer."""
    return LAGER if kennung.startswith("lager_") else BEREICHE.get(kennung, ERWEITERT)


# Felder, die nur bei einer Wahl in anderen Feldern gelten.
NUR_BEI = strompreis.NUR_BEI | {s: {CONF_ABRUF: PROFIL_INDIVIDUELL} for s, *_ in ABRUFMINUTEN}

FALSCHER_TYP = "falscher_typ"
WERT_UNGUELTIG = "wert_ungueltig"
TEXT_HOECHSTENS = 255
TYPEN: dict[str, tuple[type, ...]] = {
    "schalter": (bool,),
    "auswahl": (str,),
    "mehrfach": (list,),
    "label": (list,),
    "text": (str,),
    "entitaet": (str,),
    "zahl": (int, float),
    EINZELWERTE: (dict,),
}


@dataclass(frozen=True)
class Feld:
    """Ein Feld, wie das Panel es bekommt, mit seinem Schlüssel im Formular und dessen Prüfung."""

    schluessel: str
    pflicht: bool
    pruefer: Any
    angaben: dict[str, Any]

    def geaendert(self, wert: Any) -> bool:
        """Ob der Wert vom gespeicherten abweicht; bei einer Mehrfachwahl zählt die Reihenfolge nicht."""
        bisher = self.angaben["wert"]
        if self.angaben["art"] == "mehrfach":
            return set(wert) != set(bisher)
        return wert != bisher

    def fehler(self, wert: Any) -> str | None:
        """Der Schlüssel des Fehlers, wenn dieser Wert nicht in das Feld passt."""
        if wert is None:
            return FALSCHER_TYP if self.pflicht else None
        art = self.angaben["art"]
        if not isinstance(wert, TYPEN[art]) or (art == "zahl" and isinstance(wert, bool)):
            return FALSCHER_TYP
        if isinstance(wert, list) and not all(isinstance(w, str) for w in wert):
            return FALSCHER_TYP
        if isinstance(wert, dict) and not all(isinstance(an, bool) for an in wert.values()):
            return FALSCHER_TYP
        if not self._zulaessig(art, wert):
            return WERT_UNGUELTIG
        try:
            if isinstance(self.pruefer, Selector):
                self.pruefer(wert)
        except vol.Invalid:
            return WERT_UNGUELTIG
        return None

    def _zulaessig(self, art: str, wert: Any) -> bool:
        """Was die Auswahlfelder von Home Assistant selbst nicht prüfen."""
        grenzen = self.angaben["grenzen"] or {}
        if art == "text":
            return 0 < len(wert.strip()) <= TEXT_HOECHSTENS
        if art == "entitaet":
            return valid_entity_id(wert)
        if art == "zahl":
            ganz = float(grenzen.get("schritt") or 0.5).is_integer()
            return math.isfinite(wert) and (not ganz or float(wert).is_integer())
        if art == "label":
            bekannt = {a["wert"] for a in self.angaben["auswahl"]} | set(self.angaben["wert"])
            if set(wert) - bekannt or len(wert) > grenzen.get("hoechstens", len(wert)):
                return False
        return not isinstance(wert, list) or len(set(wert)) == len(wert)


async def texte_laden(hass: HomeAssistant, sprache: str) -> dict[str, str]:
    """Die Texte des Options-Dialogs und seiner Auswahlfelder in dieser Sprache."""
    texte: dict[str, str] = {}
    for bereich in ("options", "selector"):
        texte |= await async_get_translations(hass, sprache, bereich, [DOMAIN])
    return texte


async def ablauftexte_laden(hass: HomeAssistant, sprache: str) -> dict[str, dict[str, str]]:
    """Feldnamen und Meldungen der Abläufe, mit denen Home Assistant Steuerungen ändert und hinzufügt."""
    stellen = {
        "options": {
            "step.steuerung_neu.data.": "felder",
            "step.steuerung_neu.sections.anschluss.data.": "felder",
            "error.": "meldungen",
            "abort.": "meldungen",
        },
        "config": {"error.": "meldungen", "abort.": "meldungen"},
    }
    ergebnis: dict[str, dict[str, str]] = {"felder": {}, "meldungen": {}}
    for bereich, ziele in stellen.items():
        texte = await async_get_translations(hass, sprache, bereich, [DOMAIN])
        for schluessel, text in texte.items():
            stelle = schluessel.removeprefix(f"component.{DOMAIN}.{bereich}.")
            for anfang, ziel in ziele.items():
                if stelle.startswith(anfang):
                    ergebnis[ziel].setdefault(stelle.rpartition(".")[2], text)
    # Kein Feld einer Antwort heißt so; den Namen des Passwortfelds kennt das Panel selbst.
    ergebnis["felder"].pop(CONF_PASSWORD, None)
    return ergebnis


def kennung_von(schluessel: str) -> str:
    """Die feste Kennung; der Dialog führt Abruf und Modbus TCP je Lage unter anderem Namen."""
    if schluessel in ABRUF_FELDER:
        return CONF_ABRUF
    return CONF_MODBUS if schluessel in MODBUS_FELDER else schluessel


def _vorbelegt(marke: vol.Marker) -> Any:
    """Der gespeicherte Wert, mit dem der Dialog das Feld öffnet; leer heißt None."""
    if not isinstance(marke.default, vol.Undefined):
        return marke.default()
    wert = (marke.description or {}).get("suggested_value")
    return None if wert == "" else wert


def _art(pruefer: Any) -> str:
    if pruefer is bool:
        return "schalter"
    if isinstance(pruefer, SelectSelector):
        return "mehrfach" if pruefer.config.get("multiple") else "auswahl"
    arten = {NumberSelector: "zahl", EntitySelector: "entitaet", LabelSelector: "label"}
    return arten.get(type(pruefer), "text")


def _auswahl(hass: HomeAssistant, pruefer: Any, texte: Mapping[str, str]) -> list | None:
    """Die wählbaren Werte mit Text aus translations/, sonst mit der Beschriftung des Dialogs."""
    if isinstance(pruefer, LabelSelector):
        return [
            {"wert": label.label_id, "name": label.name}
            for label in lr.async_get(hass).async_list_labels()
        ]
    if not isinstance(pruefer, SelectSelector):
        return None
    praefix = f"component.{DOMAIN}.selector.{pruefer.config.get('translation_key')}.options."
    optionen = [
        o if isinstance(o, Mapping) else {"value": o, "label": o} for o in pruefer.config["options"]
    ]
    return [
        {"wert": o["value"], "name": texte.get(praefix + o["value"]) or o["label"]}
        for o in optionen
    ]


def _grenzen(kennung: str, pruefer: Any) -> dict[str, Any] | None:
    if kennung == CONF_MARKEN:
        return {"hoechstens": MARKEN_MAX_KARTEN}
    config = getattr(pruefer, "config", {})
    if isinstance(pruefer, NumberSelector):
        return {
            "min": config.get("min"),
            "max": config.get("max"),
            "schritt": config.get("step"),
            "einheit": config.get("unit_of_measurement"),
        }
    if isinstance(pruefer, EntitySelector):
        return {k: config[k] for k in ("domain", "device_class") if k in config}
    return None


def _lager_beschriften(felder: Mapping[str, Feld]) -> None:
    """Der Bereich heißt schon „Brennstofflager“: Namen ohne Vorsatz."""
    lager = {k: f for k, f in felder.items() if _bereich(k) == LAGER}
    zwei_kessel = any(k.endswith("_2") for k in lager)
    for feld in lager.values():
        if not zwei_kessel:
            feld.angaben["name"] = feld.angaben["name"].partition(": ")[2] or feld.angaben["name"]


def _erklaeren(felder: Mapping[str, Feld], schritt: str, texte: Mapping[str, str]) -> None:
    """Lager und Pelletpreis tragen die Erklärung aus dem Dialog, am zweiten Kessel nicht noch einmal."""
    praefix = f"component.{DOMAIN}.options.step.{schritt}.data_description."
    for kennung, feld in felder.items():
        if _bereich(kennung) in (LAGER, PELLETPREIS) and not kennung.endswith("_2"):
            feld.angaben["erklaerung"] = texte.get(praefix + kennung)


def _beschreiben(
    hass: HomeAssistant, schema: vol.Schema, schritt: str, texte: Mapping[str, str]
) -> dict[str, Feld]:
    """Je Option des Formulars ein Feld, nach Kennung."""
    felder: dict[str, Feld] = {}
    for marke, pruefer in schema.schema.items():
        schluessel = str(marke)
        kennung = kennung_von(schluessel)
        if kennung in OHNE_FELD:
            continue
        auswahl = _auswahl(hass, pruefer, texte)
        wert, art = _vorbelegt(marke), _art(pruefer)
        if art == "mehrfach":
            wert = [w for w in wert or [] if w in {a["wert"] for a in auswahl or []}]
        name = CONF_ZUSATZGRUPPEN if kennung == CONF_ZUSATZWERTE else schluessel
        felder[kennung] = Feld(
            schluessel,
            isinstance(marke, vol.Required) or isinstance(wert, (bool, list)),
            pruefer,
            {
                "kennung": kennung,
                "bereich": _bereich(kennung),
                "art": art,
                "name": texte.get(f"component.{DOMAIN}.options.step.{schritt}.data.{name}")
                or texte.get(f"component.{DOMAIN}.selector.einstellungen.options.{name}", name),
                "wert": wert,
                "auswahl": auswahl,
                "grenzen": _grenzen(kennung, pruefer),
                "stand": None,
                "nur_bei": NUR_BEI.get(kennung),
            },
        )
    _lager_beschriften(felder)
    _erklaeren(felder, schritt, texte)
    return felder


def allgemeine_felder(
    hass: HomeAssistant,
    entry: ConfigEntry,
    vorlagen: Mapping[str, str],
    texte: Mapping[str, str],
    nutzer: Mapping[str, str] | None = None,
) -> dict[str, Feld]:
    """Die Felder für alle Steuerungen des Eintrags."""
    schema, _ = allgemein_schema(hass, entry, vorlagen, nutzer)
    felder = _beschreiben(hass, schema, "allgemein", texte)
    # Damit rechnet das Panel den Endpreis schon beim Eintragen.
    if strompreis.CONF_ENTITAET in felder:
        felder[strompreis.CONF_ENTITAET].angaben["stand"] = {
            "faktoren": faktoren(hass.config.currency)
        }
    return felder


def umfang_wahl(je_anlage: Mapping[str, Any]) -> str:
    """Welche Wahl zu Bedienebenen und Aktivierung passt; jede andere Mischung ist „individuell“."""
    ebenen = frozenset(je_anlage.get(CONF_LEVELS, DEFAULT_LEVELS)) & set(WAEHLBAR)
    stand = (ebenen, bool(je_anlage.get(CONF_ENABLE_ADVANCED)))
    return next((name for name, soll in UMFAENGE.items() if soll == stand), INDIVIDUELL)


def _umfang_feld(je_anlage: Mapping[str, Any]) -> dict:
    """Die Wahl des Umfangs; „individuell“ steht nur da, solange es gespeichert ist."""
    wahl = umfang_wahl(je_anlage)
    optionen = [*UMFAENGE, *([INDIVIDUELL] if wahl == INDIVIDUELL else [])]
    return {
        vol.Required(UMFANG, default=wahl): SelectSelector(
            SelectSelectorConfig(options=optionen, translation_key=UMFANG)
        )
    }


def _einzelwerte_feld(
    hass: HomeAssistant, entry: ConfigEntry, host: str, client: Any, texte: Mapping[str, str]
) -> dict[str, Feld]:
    """Die einzelnen Fach- und Herstellerparameter; gespeichert werden Änderungen je Adresse, keine Option."""
    anzahl = None
    if not liest_ein(entry, host):
        anzahl = ausgesucht(hass, entry, client, (entry.options or {}).get(host) or {})
        if anzahl is None:
            return {}
    name = texte.get(f"component.{DOMAIN}.selector.einstellungen.options.{EINZELWERTE}")
    angaben = {
        "kennung": EINZELWERTE,
        "bereich": WERTE,
        "art": EINZELWERTE,
        "name": name or EINZELWERTE,
        "wert": {},
        "auswahl": None,
        "grenzen": None,
        "stand": {"anzahl": anzahl},
        "nur_bei": None,
    }
    return {EINZELWERTE: Feld(EINZELWERTE, True, None, angaben)}


def steuerungsfelder(
    hass: HomeAssistant, entry: ConfigEntry, host: str, texte: Mapping[str, str]
) -> dict[str, Feld]:
    """Die Felder einer Steuerung, mit Stand, soweit sie geladen ist."""
    je_anlage = (entry.options or {}).get(host) or {}
    abruf, abruftext = abruffeld(entry, host)
    modbus, _ = modbusfelder(entry, host, je_anlage)
    kandidaten = zusatzkandidaten(entry, host)
    schema = system_schema(entry, host, abruf, modbus).extend(_umfang_feld(je_anlage))
    schema = schema.extend(zusatzwerte_feld(kandidaten, list(je_anlage.get(CONF_ZUSATZWERTE, []))))
    felder = _beschreiben(hass, schema, "system", texte)
    felder[UMFANG].angaben["stufen"] = {
        name: {"ebenen": [e for e in ALL_LEVELS if e in ebenen], "aktiv": aktiv}
        for name, (ebenen, aktiv) in UMFAENGE.items()
    }
    if CONF_ZUSATZWERTE in felder:
        _gruppen_ergaenzen(felder[CONF_ZUSATZWERTE].angaben["auswahl"], kandidaten, texte)
    if CONF_STROMTARIF_QUELLE in felder:
        felder[CONF_STROMTARIF_QUELLE].angaben["stand"] = _quellenvorschlag(hass, entry)
    client = getattr(koordinator(entry, host), "client", None)
    if client is not None:
        felder[CONF_ABRUF].angaben["stand"] = _abruf_ergaenzen(
            felder[CONF_ABRUF].angaben, client, laufzeit_der_anlage(entry, host), abruftext
        )
        felder[CONF_ABRUF_EINSTELLWERTE].angaben["stand"] = {
            "tage": hinweis_tage(client, je_anlage)
        }
        if CONF_LON in felder:
            felder[CONF_LON].angaben["stand"] = {"liest": bool(client.lon)}
        felder[UMFANG].angaben["stand"] = werte_zahlen(client.devices, client.levels)
        if CONF_MODBUS in felder:
            zustand = client.modbus_zustand()
            felder[CONF_MODBUS].angaben["stand"] = {
                "werte": client.abrufumfang()["adressen_ueber_modbus"],
                **{k: zustand[k] for k in ("liest", "ausfall", "hinweis", "port")},
            }
        if entry.state is ConfigEntryState.LOADED:
            felder |= _einzelwerte_feld(hass, entry, host, client, texte)
    return felder


def hinweis_tage(client: Any, je_anlage: Mapping[str, Any]) -> str | None:
    """Tage bis zum Neustart-Hinweis im Profil „Individuell“ mit diesen Optionen, nur am InfoWIN Touch."""
    tage = abrufwahl.tage_individuell(client, abrufminuten(je_anlage))
    return None if tage is None else abrufwahl.tage_text(tage)


def _quellenvorschlag(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, str] | None:
    """Die Preis-Entität des Hauses für den Energy Pilot, sofern sie die Preise des ganzen Tages führt."""
    entitaet = (entry.options or {}).get(strompreis.CONF_ENTITAET)
    return {"vorschlag": entitaet} if entitaet and kann_tagespreise(hass, entitaet) else None


def _gruppen_ergaenzen(auswahl: list[dict], kandidaten: list[dict], texte: Mapping) -> None:
    """Jedem Zusatzwert seine Gruppe mitgeben, damit das Panel sie gegliedert zeigt."""
    gruppe_von = {k["id"]: k.get("gruppe") for k in kandidaten}
    for angabe in auswahl:
        gruppe = gruppe_von[angabe["wert"]]
        text = texte.get(f"component.{DOMAIN}.selector.zusatzgruppen.options.{gruppe}")
        angabe["gruppe"] = text or gruppe


def _abruf_ergaenzen(
    angaben: dict[str, Any], client: Any, laufzeit: int, platzhalter: Mapping[str, str]
) -> dict[str, Any]:
    """Je Profil das Alter der Werte und die Tage bis zum Hinweis; zurück kommt der Stand."""
    zeilen = _zeilen_touch(platzhalter) if client.ist_touch else _zeilen_plus(platzhalter)
    automatisch = abrufwahl.wahl_wert(client.profil_vorgabe, laufzeit if client.ist_touch else None)
    for option in angaben["auswahl"]:
        entspricht = automatisch if option["wert"] == AUTOMATISCH else option["wert"]
        option |= zeilen[entspricht]
    wahl = angaben["wert"]
    return {
        "wirksam": automatisch if wahl == AUTOMATISCH else wahl,
        "automatisch": automatisch,
        **{k: platzhalter[k] for k in ("anzahl", "seit", "am", "ersparnis") if k in platzhalter},
    }


def _zeile(
    mess: str | None, betrieb: str | None, einstell: str | None, tage: str | None
) -> dict[str, str | None]:
    """Eine Tabellenzeile; vor der Einheit steht wie überall im Panel das schmale Leerzeichen."""
    dauern = {"messwerte": mess, "betriebswerte": betrieb, "einstellwerte": einstell}
    return {k: d and d.replace(" ", "\u202f") for k, d in dauern.items()} | {"tage": tage}


def _zeilen_touch(p: Mapping[str, str]) -> dict[str, dict]:
    """Die Zeilen der Tabelle, die der Dialog am InfoWIN Touch zeigt."""
    zeilen = {
        abrufwahl.wahl_wert(PROFIL_SCHONGANG, tage): _zeile(
            p[f"mess_{tage}"], p[f"betrieb_{tage}"], p[f"einstell_{tage}"], p[f"tage_{tage}"]
        )
        for tage in LAUFZEITEN_TAGE
    }
    standard = p["standard_einstell"]
    zeilen[PROFIL_STANDARD] = _zeile(p["standard_mess"], standard, standard, p["standard_tage"])
    return zeilen | {PROFIL_INDIVIDUELL: _zeile(None, None, None, None)}


def _zeilen_plus(p: Mapping[str, str]) -> dict[str, dict]:
    """Die Profile ohne Zugriffsprotokoll; eigene Minuten stehen in ihren Feldern."""
    mess, betrieb = p["intervall"], p["einstell_standard"]
    return {
        PROFIL_STANDARD: _zeile(mess, betrieb, betrieb, None),
        PROFIL_SCHONGANG: _zeile(
            p["mess_schongang"], p["betrieb_schongang"], p["einstell_schongang"], None
        ),
        PROFIL_INDIVIDUELL: _zeile(None, None, None, None),
    }


def werte_zahlen(beschreibungen: list[dict], ebenen: Sequence[str]) -> dict[str, int | None]:
    """Werte im Alltag und je Fachebene dazu; None heißt, die Ebene ist nicht eingelesen.

    Einzeln aufgenommene Werte sagen über den Umfang einer nicht eingelesenen Ebene nichts.
    """
    alltag, dazu = 0, dict.fromkeys(ADVANCED_LEVELS, 0)
    for d in beschreibungen:
        ebene = d.get("level")
        if ebene in ADVANCED_LEVELS and not im_grundbestand(d):
            dazu[ebene] += ebene in ebenen
        else:
            alltag += bool(d.get("enabled_default", True))
    return {
        "alltag": alltag,
        "fachparameter": dazu[LEVEL_SERVICE] or None,
        "herstellerparameter": dazu[LEVEL_OEM] or None,
    }


def _angepasst(felder: Mapping[str, Feld], schema: vol.Schema) -> int:
    """Wie viele Felder unter „Erweitert“ von der Vorgabe abweichen.

    Das Dashboard zählt nicht mit: Seine Vorgabe hängt davon ab, wann der Eintrag angelegt wurde.
    """
    vorgaben = {kennung_von(str(marke)): _vorbelegt(marke) for marke in schema.schema}
    return sum(
        f.angaben["bereich"] == ERWEITERT
        and kennung != CONF_DASHBOARD
        and f.angaben["wert"] != vorgaben.get(kennung)
        for kennung, f in felder.items()
    )


def _ohne_optionen(entry: ConfigEntry) -> Any:
    """Derselbe Eintrag ohne gespeicherte Wahl; sein Formular zeigt die Vorgaben."""
    return SimpleNamespace(
        data=entry.data, options={}, runtime_data=getattr(entry, "runtime_data", None)
    )


def _text(feld: Feld, wert: str) -> str:
    return next(a["name"] for a in feld.angaben["auswahl"] if a["wert"] == wert)


def kurzwerte_allgemein(
    hass: HomeAssistant, entry: ConfigEntry, felder: Mapping[str, Feld], vorlagen: Mapping[str, str]
) -> dict[str, str | int]:
    """Je Bereich, was hinter seinem Namen steht; „Erweitert“ zählt die Abweichungen."""
    vorgaben, _ = allgemein_schema(hass, entry, vorlagen, nur_vorgaben=True)
    sprache = felder[CONF_SPRACHE]
    return {
        OBERFLAECHE: _text(sprache, sprache.angaben["wert"]),
        ERWEITERT: _angepasst(felder, vorgaben),
    }


def kurzwerte_steuerung(
    entry: ConfigEntry, host: str, adresse: str, felder: Mapping[str, Feld]
) -> dict[str, str | int | None]:
    """Dasselbe für eine Steuerung; ohne geladene Anlage fehlt das Profil."""
    abruf = felder.get(CONF_ABRUF)
    vorgaben = system_schema(_ohne_optionen(entry), host, {}, {})
    return {
        VERBINDUNG: adresse,
        ABRUF: _text(abruf, abruf.angaben["stand"]["wirksam"]) if abruf else None,
        WERTE: _text(felder[UMFANG], felder[UMFANG].angaben["wert"]),
        ERWEITERT: _angepasst(felder, vorgaben),
    }
