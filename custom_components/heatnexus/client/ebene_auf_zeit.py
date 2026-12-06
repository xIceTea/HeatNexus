"""Service- und Werksebene eines Geräts auf Zeit: über die Menüs lesen, Einstellwerte schreiben.

Die Sitzung führt einen eigenen Bestand; Abrufplan und gemeinsamer Bestand bleiben unberührt.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import math
import time
from typing import Any

import aiohttp

from .. import geraete, texte
from ..const import (
    EXTRA_OIDS_BY_FCT,
    FCT_ENTITY_MAP,
    LEVEL_OEM,
    LEVEL_SERVICE,
    MENU_PAGE_SIZE,
    MENU_SEITEN_MAX,
    NACHFASS_ANZAHL,
    NACHFASS_INTERVALL,
)
from ..device_db import get_enum, get_layers, get_name
from ..exceptions import CannotConnect, WindhagerWriteError
from ..helpers import nachkommastellen
from .erkennung import name_override

EBENEN = (LEVEL_SERVICE, LEVEL_OEM)
# Die Anzeige des InfoWIN Touch frischt ein sichtbares Menü etwa alle 30 s auf.
AUFFRISCHEN_S = 30
# Estrichprogramm des Heizkreises: in dieser Fassung nur lesbar.
ESTRICH = frozenset(f"4/{n}" for n in range(60, 68))


class SitzungFehler(Exception):
    """Ein Auftrag an die Sitzung, der nicht auszuführen ist; `code` sagt, warum."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _zahl(text: Any) -> float | None:
    """Eine endliche Zahl aus Text oder Zahl; `bool`, NaN und Unendlich zählen nicht."""
    if isinstance(text, bool):
        return None
    with contextlib.suppress(TypeError, ValueError, OverflowError):
        if math.isfinite(zahl := float(text)):
            return zahl
    return None


def _anzahl(roh: Any) -> int:
    """Einträge eines Menüs laut Anlage; ohne gültige Zahl wird bis zur kurzen Seite gelesen."""
    zahl = _zahl(roh)
    if zahl is None or zahl < 0 or not zahl.is_integer():
        return MENU_SEITEN_MAX * MENU_PAGE_SIZE
    return int(zahl)


def _angeboten(
    m: dict, texte: dict[int, str], unten: float | None, oben: float | None
) -> list[int]:
    """Die Auswahlwerte aus `enum`, ohne `enum` die der Tabelle zwischen `minValue` und `maxValue`."""
    if m.get("enum"):
        try:
            return [int(v) for v in json.loads(m["enum"])]
        except (TypeError, ValueError, OverflowError):
            return []
    if unten is None or oben is None:
        return []
    return [w for w in sorted(texte) if unten <= w <= oben]


def _bereich(m: dict, fct_type: int | None, gnmn: str, texte: dict[int, str]) -> dict:
    """Bereich und Schritt einer Zahl oder die erlaubte Auswahl, so wie die Anlage sie liefert.

    Mit Auswahltabelle ist der Wert eine Auswahl; die Baureihe grenzt sie weiter ein.
    """
    unten, oben, schritt = _zahl(m.get("minValue")), _zahl(m.get("maxValue")), _zahl(m.get("step"))
    if m.get("enum") or texte:
        werte = _angeboten(m, texte, unten, oben)
        if waehlbar := geraete.WAEHLBAR.get(fct_type, {}).get(gnmn):
            werte = [w for w in werte if w in waehlbar]
        if not werte:
            return {}
        return {
            "art": "auswahl",
            "auswahl": [{"wert": w, "text": texte.get(w, str(w))} for w in werte],
        }
    if unten is None or oben is None or unten >= oben or not schritt or schritt <= 0:
        return {}
    return {"art": "zahl", "min": unten, "max": oben, "schritt": schritt}


def _gleich(eintrag: dict, gelesen: str | None, geschrieben: str) -> bool:
    """Ob die Anlage den geschriebenen Wert meldet; Zahlen bis auf einen halben Schritt."""
    a, b = _zahl(gelesen), _zahl(geschrieben)
    if a is None or b is None:
        return gelesen == geschrieben
    return abs(a - b) < (eintrag.get("schritt") or 1) / 2


def schreibwert(eintrag: dict, roh: Any) -> str:
    """Den Wert so, wie ihn die Anlage annimmt; außerhalb von Bereich, Schritt oder Auswahl abgewiesen."""
    zahl = _zahl(roh)
    if zahl is None:
        raise SitzungFehler("ungueltiger_wert")
    if eintrag["art"] == "auswahl":
        if not zahl.is_integer() or int(zahl) not in {a["wert"] for a in eintrag["auswahl"]}:
            raise SitzungFehler("ungueltiger_wert")
        return str(int(zahl))
    unten, oben, schritt = eintrag["min"], eintrag["max"], eintrag["schritt"]
    stufen = (zahl - unten) / schritt
    if not unten <= zahl <= oben or abs(stufen - round(stufen)) > 1e-6:
        raise SitzungFehler("ungueltiger_wert")
    if stellen := nachkommastellen(schritt):
        return f"{zahl:.{stellen}f}"
    return str(int(zahl)) if zahl.is_integer() else f"{zahl:.1f}"


class Sitzung:
    """Service- und Werksebene einer Funktion, gelesen über ihre Menüs, mit eigenem Bestand."""

    def __init__(self, client: Any, praefix: str, fct_type: int | None) -> None:
        self.client = client
        self.praefix = praefix
        self.fct_type = fct_type
        self._menues: dict[str, int] = {}
        self._ebenen_je_menue: dict[str, set[str]] = {}
        self._gelesen: dict[str, tuple[float, float]] = {}
        self._werte: dict[str, dict] = {}
        self._sperre = asyncio.Lock()
        self._pause = asyncio.sleep
        # Ob die Steuerung ein Menü mit `count=-1` in einer Anfrage liefert; offen bis zur ersten Antwort.
        self._sammeln: bool | None = None
        layers = get_layers(fct_type) or {}
        self._ebene_von, self._bereich_von = client._ebenen_und_gruppen(layers)
        self._entitaeten = {
            d["oid"].strip("/").rsplit("/", 1)[0] for d in FCT_ENTITY_MAP.get(fct_type, [])
        } | set(EXTRA_OIDS_BY_FCT.get(fct_type, ()))

    async def oeffnen(self) -> None:
        """Alle Menüs einmal lesen und die behalten, die Werte der Service- oder Werksebene führen."""
        async with self._sperre:
            for menue, anzahl in (await self._menueliste()).items():
                self._menue_uebernehmen(menue, anzahl, await self._menue_lesen(menue, anzahl))

    async def lesen(self, ebene: str) -> None:
        """Die Menüs der Ebene neu lesen, je Menü eine Anfrage; jünger als `AUFFRISCHEN_S` bleibt stehen."""
        async with self._sperre:
            jetzt = time.monotonic()
            for menue, ebenen in self._ebenen_je_menue.items():
                if ebene in ebenen and jetzt - self._gelesen[menue][0] >= AUFFRISCHEN_S:
                    anzahl = self._menues[menue]
                    self._menue_uebernehmen(menue, anzahl, await self._menue_lesen(menue, anzahl))

    def anzahl(self, ebene: str) -> int:
        """Wie viele Werte die Ebene an diesem Gerät führt."""
        return sum(1 for e in self._werte.values() if e["ebene"] == ebene)

    def stand(self, ebene: str) -> float | None:
        """Zeitpunkt (Unix-Zeit) der ältesten Lesung unter den Menüs der Ebene."""
        zeiten = [self._gelesen[m][1] for m, e in self._ebenen_je_menue.items() if ebene in e]
        return min(zeiten) if zeiten else None

    def bereiche(self, ebene: str) -> list[dict]:
        """Die Werte der Ebene nach Bereichen; Werte ohne Bereich kommen zuletzt unter `None`."""
        gruppen: dict[str | None, list[dict]] = {}
        for eintrag in self._werte.values():
            if eintrag["ebene"] == ebene:
                gruppen.setdefault(eintrag["bereich"], []).append(eintrag)
        folge = sorted(gruppen, key=lambda name: name is None)
        return [{"name": name, "werte": gruppen[name]} for name in folge]

    async def _menueliste(self) -> dict[str, int]:
        data, status = await self._abruf(f"{self.client.basis}/api/1.0/lookup{self.praefix}")
        if status != 200 or not isinstance(data, list):
            raise SitzungFehler("ohne_menues")
        menues = {
            str(m["id"]): _anzahl(m.get("count")) for m in data if isinstance(m, dict) and "id" in m
        }
        if not menues:
            raise SitzungFehler("ohne_menues")
        return menues

    async def _abruf(self, url: str) -> tuple[Any, int]:
        try:
            return await self.client._menue_abruf(url)
        except (aiohttp.ClientError, CannotConnect, TimeoutError) as fehler:
            raise SitzungFehler("nicht_erreichbar") from fehler

    async def _menue_lesen(self, menue: str, anzahl: int) -> list[dict]:
        """Ein Menü ganz lesen; wo die Anlage alle Einträge auf einmal liefert, in einer Anfrage."""
        basis = f"{self.client.basis}/api/1.0/lookup{self.praefix}/{menue}"
        if anzahl > MENU_PAGE_SIZE and self._sammeln is not False:
            data, status = await self._abruf(f"{basis}?count=-1&offset=0")
            if (
                status == 200
                and isinstance(data, list)
                and (len(data) > MENU_PAGE_SIZE or self._sammeln)
            ):
                self._sammeln = True
                return data
        eintraege = await self._blaettern(basis, anzahl)
        if len(eintraege) > MENU_PAGE_SIZE:
            # Die Sammelabfrage lieferte weniger als das Blättern: Diese Steuerung kennt sie nicht.
            self._sammeln = False
        return eintraege

    async def _blaettern(self, basis: str, anzahl: int) -> list[dict]:
        """Seitenweise bis zur kurzen Seite oder `anzahl`, höchstens `MENU_SEITEN_MAX` Seiten.

        Eine Seite ohne neue Adresse beendet das Lesen, etwa wenn die Steuerung `offset` übergeht.
        """
        eintraege: dict[str, dict] = {}
        for seite in range(MENU_SEITEN_MAX):
            versatz = seite * MENU_PAGE_SIZE
            data, status = await self._abruf(basis if not versatz else f"{basis}?offset={versatz}")
            if status != 200 or not isinstance(data, list):
                raise SitzungFehler("nicht_lesbar")
            neu = {
                str(m["OID"]): m
                for m in data
                if isinstance(m, dict) and m.get("OID") and str(m["OID"]) not in eintraege
            }
            eintraege.update(neu)
            if not neu or len(data) < MENU_PAGE_SIZE or len(eintraege) >= anzahl:
                break
        return list(eintraege.values())

    def _menue_uebernehmen(self, menue: str, anzahl: int, eintraege: list[dict]) -> None:
        ebenen: set[str] = set()
        for m in eintraege:
            if isinstance(m, dict) and m.get("OID") and (eintrag := self._eintrag(m)):
                self._werte[eintrag["oid"]] = eintrag
                ebenen.add(eintrag["ebene"])
        if ebenen:
            self._menues[menue] = anzahl
            self._ebenen_je_menue[menue] = ebenen
            self._gelesen[menue] = (time.monotonic(), time.time())

    def _eintrag(self, m: dict) -> dict | None:
        """Ein Wert der Service- oder Werksebene aus seinem Metadatensatz; alles andere sind Entitäten."""
        oid = str(m["OID"])
        gnmn = "/".join(oid.strip("/").split("/")[3:5])
        ebene = self._ebene_von.get(gnmn) or (None if gnmn in self._entitaeten else LEVEL_OEM)
        if ebene not in EBENEN:
            return None
        texte = self._auswahltexte(gnmn)
        bereich = _bereich(m, self.fct_type, gnmn, texte)
        wert = self.client._wert_oder_none(m.get("value"))
        eintrag = {
            "oid": oid,
            "name": self._name(gnmn),
            "ebene": ebene,
            "bereich": self._bereichsname(gnmn),
            "wert": wert,
            "text": texte.get(int(_zahl(wert))) if texte and _zahl(wert) is not None else None,
            "einheit": m.get("unit") or None,
            "art": "wert",
            **bereich,
        }
        eintrag["nur_lesen"] = self._nur_lesen(m, oid, gnmn, ebene, bereich)
        eintrag["schreibbar"] = eintrag["nur_lesen"] is None
        return eintrag

    def _nur_lesen(self, m: dict, oid: str, gnmn: str, ebene: str, bereich: dict) -> str | None:
        """Warum ein Wert nur lesbar ist, oder `None`, wenn die Sitzung ihn schreiben darf."""
        if ebene == LEVEL_OEM:
            return "werksebene"
        if m.get("writeProt") is not False:
            return "schreibschutz"
        if gnmn in ESTRICH:
            return "estrich"
        if not bereich:
            return "ohne_bereich"
        try:
            self.client._schreibsperre_pruefen(oid)
        except WindhagerWriteError:
            return "gesperrt"
        return None

    def _bereichsname(self, gnmn: str) -> str | None:
        name = self._bereich_von.get(gnmn)
        return texte.Woerterbuch(self.client.sprache)(name) if name else None

    def _name(self, gnmn: str) -> str:
        gepflegt = name_override(self.fct_type, gnmn)
        rueckfall = f"Datenpunkt {gnmn}"
        return self.client._namensfelder(gnmn, gepflegt or get_name(gnmn), rueckfall, gepflegt)[
            "name"
        ]

    def _auswahltexte(self, gnmn: str) -> dict[int, str]:
        return (
            self.client._enum_texte_fuer(gnmn, self.fct_type)
            or get_enum(gnmn, self.client.sprache)
            or {}
        )

    async def schreiben(self, oid: str, roh: Any) -> dict:
        """Einen Einstellwert schreiben und zurücklesen; eine Ablehnung der Anlage kommt als Ergebnis zurück."""
        async with self._sperre:
            eintrag = self._werte.get(oid)
            if eintrag is None:
                raise SitzungFehler("unbekannter_wert")
            if not eintrag["schreibbar"]:
                raise SitzungFehler("nur_lesbar")
            neu, alt = schreibwert(eintrag, roh), eintrag["wert"]
            try:
                await self.client.update(oid, neu, gemeinsam=False)
            except WindhagerWriteError as fehler:
                return self._abgelehnt(eintrag, fehler)
            except CannotConnect as fehler:
                raise SitzungFehler("nicht_erreichbar") from fehler
            bestaetigt = await self._zuruecklesen(eintrag, neu)
            return {"geschrieben": True, "bestaetigt": bestaetigt, "alt": alt, "wert": eintrag}

    @staticmethod
    def _abgelehnt(eintrag: dict, fehler: WindhagerWriteError) -> dict:
        werte = fehler.translation_placeholders or {}
        status = werte.get("status")
        return {
            "geschrieben": False,
            "status": int(status) if status and str(status).isdigit() else None,
            "grund": werte.get("grund") or None,
            "schluessel": fehler.translation_key,
            "wert": eintrag,
        }

    async def _zuruecklesen(self, eintrag: dict, neu: str) -> bool:
        """Den Wert lesen, bis die Anlage den geschriebenen meldet; sie arbeitet den Auftrag erst ab.

        Eine Rücklesung ohne Antwort zählt als Versuch, danach wird weitergelesen.
        """
        url = f"{self.client.basis}/api/1.0/datapoint{eintrag['oid']}"
        for versuch in range(NACHFASS_ANZAHL):
            if versuch:
                await self._pause(NACHFASS_INTERVALL)
            try:
                data, status = await self._abruf(url)
            except SitzungFehler:
                continue
            if status == 200 and isinstance(data, dict):
                self._wert_setzen(eintrag, self.client._wert_oder_none(data.get("value")))
                if _gleich(eintrag, eintrag["wert"], neu):
                    return True
        return False

    def _wert_setzen(self, eintrag: dict, wert: str | None) -> None:
        eintrag["wert"] = wert
        if eintrag["art"] == "auswahl" and (zahl := _zahl(wert)) is not None:
            texte = {a["wert"]: a["text"] for a in eintrag["auswahl"]}
            eintrag["text"] = texte.get(int(zahl), eintrag.get("text"))
