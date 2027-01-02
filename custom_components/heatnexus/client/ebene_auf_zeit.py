"""Menüansicht eines Geräts auf Zeit: Info-, Betreiber-, Service- und Werksebene über die Menüs lesen und stellen.

Die Sitzung führt einen eigenen Bestand; Abrufplan und gemeinsamer Bestand bleiben unberührt.
Ihr Gerüst steht vor der ersten Anfrage nach der Herstellerliste, die Werte kommen Menü für Menü.
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass
import time
from typing import Any

import aiohttp

from .. import geraete, texte
from ..automatik.zahlen import zahl
from ..const import (
    ADVANCED_LEVELS,
    FCT_ENTITY_MAP,
    LEVEL_INFO,
    LEVEL_OEM,
    LEVEL_OPERATE,
    LEVEL_SERVICE,
    MENU_PAGE_SIZE,
    MENU_SEITEN_MAX,
    NACHFASS_ANZAHL,
    NACHFASS_INTERVALL,
)
from ..device_db import get_enum, get_layers, get_name
from ..exceptions import CannotConnect, WindhagerWriteError
from ..helpers import nachkommastellen
from .erkennung import ErkennungMixin, name_override
from .gemeinsam import endliche_zahl, gleicher_wert, gnmn_aus_oid
from .metadaten import angebotene_werte, zahlenbereich

EBENEN = (LEVEL_INFO, LEVEL_OPERATE, LEVEL_SERVICE, LEVEL_OEM)
# Wie am Bediengerät frei zugänglich; Service- und Werksebene nur für Administratoren.
FREIE_EBENEN = frozenset({LEVEL_INFO, LEVEL_OPERATE})
# Die Anzeige des InfoWIN Touch frischt ein sichtbares Menü etwa alle 30 s auf.
AUFFRISCHEN_S = 30
# Der Takt des Panels schwankt um die Laufzeit seiner Anfrage; so viel jünger liest trotzdem.
SPIELRAUM_S = 2
# So lange darf das erste Lesen aller Menüs dauern; danach gilt es als gescheitert.
LESEN_MAX_S = 300
# Seite über `count=<n>` an Steuerungen, die ohne `count` zehn Einträge liefern und `count=-1` nicht kennen.
GROSSE_SEITE = 50
# Anzahl eines Menüs, das keine gültige nennt: Gelesen wird bis zur kurzen Seite.
OHNE_ANZAHL = MENU_SEITEN_MAX * MENU_PAGE_SIZE
# Fehler nach einem Schreiben, das schon hinausging: Der Wert kann stehen, bestätigt ist er nicht.
GESCHRIEBEN = frozenset({"lon_zurueckgelesen", "lon_nicht_zurueckgelesen"})


class SitzungFehler(Exception):
    """Ein Auftrag an die Sitzung, der nicht auszuführen ist; `code` sagt, warum."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class Menue:
    """Ein Menü mit Werten der Ansicht: Anzahl, Ebenen, Stand der Lesung (monoton)."""

    anzahl: int
    ebenen: set[str]
    gelesen: float
    oids: frozenset[str] = frozenset()


def ebene_je_adresse(fct_type: int | None) -> dict[str, str]:
    """Bedienebene je Adresse, wie die Herstellerliste sie für die Funktion führt."""
    ebene_von, _ = ErkennungMixin._ebenen_und_gruppen(get_layers(fct_type) or {})
    return {gnmn: ebene for gnmn, ebene in ebene_von.items() if ebene in EBENEN}


def _anzahl(roh: Any) -> int:
    """Einträge eines Menüs laut Anlage; ohne gültige Zahl wird bis zur kurzen Seite gelesen."""
    wert = endliche_zahl(roh)
    if wert is None or wert < 0 or not wert.is_integer():
        return OHNE_ANZAHL
    return int(wert)


def _bereich(m: dict, fct_type: int | None, gnmn: str, auswahltexte: dict[int, str]) -> dict:
    """Bereich und Schritt einer Zahl oder die erlaubte Auswahl, so wie die Anlage sie liefert.

    Mit Auswahltabelle ist der Wert eine Auswahl; die Baureihe grenzt sie weiter ein.
    """
    if auswahltexte or m.get("enum"):
        werte = angebotene_werte(m, auswahltexte, fct_type, gnmn)
        if not werte:
            return {}
        return {
            "art": "auswahl",
            "auswahl": [{"wert": w, "text": auswahltexte.get(w, str(w))} for w in sorted(werte)],
        }
    unten, oben, schritt = zahlenbereich(m)
    if unten is None or schritt is None:
        return {}
    return {"art": "zahl", "min": unten, "max": oben, "schritt": schritt}


def _gleich(eintrag: dict, gelesen: str | None, geschrieben: str) -> bool:
    """Ob die Anlage den geschriebenen Wert meldet; Zahlen bis auf einen halben Schritt."""
    a, b = endliche_zahl(gelesen), endliche_zahl(geschrieben)
    if a is None or b is None:
        return gleicher_wert(gelesen, geschrieben)
    return abs(a - b) < (eintrag.get("schritt") or 1) / 2


def wert_text(auswahltexte: Mapping[int, str], roh: Any) -> str | None:
    """Der Auswahltext zu einem Rohwert; ohne passenden Eintrag `None`."""
    wert = endliche_zahl(roh)
    if not auswahltexte or wert is None or not wert.is_integer():
        return None
    return auswahltexte.get(int(wert))


def anzeige(eintrag: dict, roh: str | None, sprache: str) -> str:
    """Ein Wert zum Lesen: Auswahl als Text, Zahl in der Schreibweise der Sprache mit Einheit."""
    if eintrag["art"] == "auswahl":
        texte_je_wert = {a["wert"]: a["text"] for a in eintrag["auswahl"]}
        return wert_text(texte_je_wert, roh) or roh or ""
    wert = endliche_zahl(roh)
    if wert is None:
        text = roh or ""
    else:
        stellen = nachkommastellen(eintrag.get("schritt"))
        text = zahl(wert + 0.0, punkt=sprache == "en", stellen=stellen)  # + 0.0: ohne „−0“
    return f"{text} {eintrag['einheit']}" if eintrag.get("einheit") else text


def schreibwert(eintrag: dict, roh: Any) -> str:
    """Den Wert so, wie ihn die Anlage annimmt; außerhalb von Bereich, Schritt oder Auswahl abgewiesen."""
    wert = endliche_zahl(roh)
    if wert is None:
        raise SitzungFehler("ungueltiger_wert")
    if eintrag["art"] == "auswahl":
        if not wert.is_integer() or int(wert) not in {a["wert"] for a in eintrag["auswahl"]}:
            raise SitzungFehler("ungueltiger_wert")
        return str(int(wert))
    unten, oben, schritt = eintrag["min"], eintrag["max"], eintrag["schritt"]
    stufen = (wert - unten) / schritt
    if not unten <= wert <= oben or abs(stufen - round(stufen)) > 1e-6:
        raise SitzungFehler("ungueltiger_wert")
    if stellen := nachkommastellen(schritt):
        return f"{wert:.{stellen}f}"
    return str(int(wert)) if wert.is_integer() else f"{wert:.1f}"


class Sitzung:
    """Die Bedienebenen einer Funktion, gelesen über ihre Menüs, mit eigenem Bestand."""

    def __init__(self, client: Any, praefix: str, fct_type: int) -> None:
        self.client = client
        self.praefix = praefix
        self.fct_type = fct_type
        self._menues: dict[str, Menue] = {}
        self._werte: dict[str, dict] = {}
        self._sperre = asyncio.Lock()
        self._pause = asyncio.sleep
        # Ob die Steuerung ein Menü mit `count=-1` in einer Anfrage liefert; offen bis zur ersten Antwort.
        self._sammeln: bool | None = None
        self._klaeren = asyncio.Lock()
        # Ob die Steuerung Seiten über `count=<n>` liefert; offen bis zur ersten großen Seite.
        self._grosse_seite: bool | None = None
        # Menüs des Geräts und die davon beim Öffnen noch nicht gelesenen samt Anzahl; vor der Menüliste `None`.
        self._menuezahl: int | None = None
        self._ausstehend: dict[str, int] = {}
        self._woerterbuch = texte.Woerterbuch(client.sprache)
        self._ebene_von = ebene_je_adresse(fct_type)
        _, self._bereich_von = client._ebenen_und_gruppen(get_layers(fct_type) or {})
        self._nur_lesen_hier = geraete.NUR_LESEN_AUF_ZEIT.get(fct_type, frozenset())
        self._nur_anzeige_hier = geraete.NUR_ANZEIGE.get(fct_type, frozenset())
        self._geruest()

    def _geruest(self) -> None:
        """Die Werte aller Ebenen laut Herstellerliste, noch ohne Wert und nicht schreibbar."""
        for gnmn, ebene in self._ebene_von.items():
            oid = f"{self.praefix}/{gnmn}/0"
            bereichsname = self._bereich_von.get(gnmn)
            self._werte[oid] = {
                "oid": oid,
                "name": self._name(gnmn),
                "ebene": ebene,
                "bereich": self._woerterbuch(bereichsname) if bereichsname else None,
                "wert": None,
                "text": None,
                "einheit": None,
                "art": "wert",
                "gelesen": False,
                "nur_lesen": self._nur_lesen(None, oid, gnmn, ebene, {}),
                "schreibbar": False,
            }

    async def oeffnen(self) -> None:
        """Die noch nicht gelesenen Menüs lesen, jedes gleich übernehmen; danach fällt weg, was das Gerät nicht führt.

        Nach `LESEN_MAX_S` gilt das Lesen als gescheitert; Gelesenes bleibt, ein neuer Aufruf liest den Rest.
        Ohne die Sperre, damit ein schon gelesener Wert während des Lesens geschrieben werden kann.
        """
        try:
            async with asyncio.timeout(LESEN_MAX_S):
                if self._menuezahl is None:
                    menues = await self._menueliste()
                    self._menuezahl, self._ausstehend = len(menues), dict(menues)
                await self._menues_lesen(dict(self._ausstehend), je_menue=True)
        except TimeoutError:
            raise SitzungFehler("zeitueberschreitung") from None
        self._werte = {oid: eintrag for oid, eintrag in self._werte.items() if eintrag["gelesen"]}

    @property
    def fortschritt(self) -> tuple[int, int | None]:
        """Beim Öffnen gelesene Menüs und wie viele das Gerät hat; vor der Menüliste `(0, None)`."""
        if self._menuezahl is None:
            return 0, None
        return self._menuezahl - len(self._ausstehend), self._menuezahl

    async def lesen(self, ebene: str) -> None:
        """Die Menüs der Ebene neu lesen, je Menü eine Anfrage; jünger als `AUFFRISCHEN_S` bleibt stehen."""
        async with self._sperre:
            jetzt = time.monotonic()
            await self._menues_lesen(
                {
                    name: menue.anzahl
                    for name, menue in self._menues.items()
                    if ebene in menue.ebenen
                    and jetzt - menue.gelesen >= AUFFRISCHEN_S - SPIELRAUM_S
                }
            )

    async def nachlesen(self, ebene: str, bereich: str | None) -> int:
        """Die Menüs mit Werten eines Bereichs sofort lesen, gleich wie alt; die Zahl der gelesenen Menüs."""
        async with self._sperre:
            gesucht = {
                oid
                for oid, e in self._werte.items()
                if e["ebene"] == ebene and e["bereich"] == bereich
            }
            menues = {n: m.anzahl for n, m in self._menues.items() if m.oids & gesucht}
            await self._menues_lesen(menues)
            return len(menues)

    def anzahl(self, ebene: str) -> int:
        """Wie viele Werte die Ebene an diesem Gerät führt."""
        return sum(1 for e in self._werte.values() if e["ebene"] == ebene)

    def stand(self, ebene: str) -> float | None:
        """Zeitpunkt (monoton) der ältesten Lesung unter den Menüs der Ebene."""
        zeiten = [m.gelesen for m in self._menues.values() if ebene in m.ebenen]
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

    async def _menues_lesen(self, menues: dict[str, int], je_menue: bool = False) -> None:
        """Die Menüs gemeinsam lesen und jedes übernehmen, sobald es da ist.

        Die Warteschlange des Clients begrenzt, wie viele gleichzeitig. Ein Menü gilt ab dem Beginn der
        Runde, mit `je_menue` ab seiner eigenen Lesung; scheitert ein anderes, folgt dessen Fehler danach.
        """
        beginn = time.monotonic()

        async def eines(name: str, anzahl: int) -> None:
            eintraege = await self._menue_lesen(name, anzahl)
            stand = time.monotonic() if je_menue else beginn
            self._menue_uebernehmen(name, anzahl, eintraege, stand)
            self._ausstehend.pop(name, None)

        ergebnisse = await asyncio.gather(
            *(eines(name, anzahl) for name, anzahl in menues.items()), return_exceptions=True
        )
        if fehler := next((e for e in ergebnisse if isinstance(e, BaseException)), None):
            raise fehler

    async def _menue_lesen(self, menue: str, anzahl: int) -> list[dict]:
        """Ein Menü ganz lesen; wo die Anlage alle Einträge auf einmal liefert, in einer Anfrage.

        Ob sie das tut, klärt ein langes Menü nach dem anderen; sonst fragten alle zugleich vergeblich.
        """
        basis = f"{self.client.basis}/api/1.0/lookup{self.praefix}/{menue}"
        if anzahl <= MENU_PAGE_SIZE:
            return await self._blaettern(basis, anzahl)
        if self._sammeln is None:
            async with self._klaeren:
                if self._sammeln is None:
                    return await self._lang_lesen(basis, anzahl)
        return await self._lang_lesen(basis, anzahl)

    async def _lang_lesen(self, basis: str, anzahl: int) -> list[dict]:
        """Ein Menü über zehn Einträge: mit `count=-1`, wo die Steuerung es kennt, sonst seitenweise.

        Liefert `count=-1` nur eine Seite, gilt sie als erste, und das Blättern setzt danach fort.
        """
        erste = None
        if self._sammeln is not False:
            data, status = await self._abruf(f"{basis}?count=-1&offset=0")
            if status == 200 and isinstance(data, list):
                if len(data) > MENU_PAGE_SIZE or self._sammeln:
                    self._sammeln = True
                    return data
                erste = data or None
        eintraege = await self._blaettern(basis, anzahl, erste)
        if len(eintraege) > MENU_PAGE_SIZE:
            # Die Sammelabfrage lieferte weniger als das Blättern: Diese Steuerung kennt sie nicht.
            self._sammeln = False
        return eintraege

    async def _blaettern(self, basis: str, anzahl: int, erste: list | None = None) -> list[dict]:
        """Seitenweise bis zur kurzen Seite oder `anzahl`, höchstens `MENU_SEITEN_MAX` Seiten.

        Eine Seite ohne neue Adresse beendet das Lesen, etwa wenn die Steuerung `offset` übergeht.
        Kommt eine große Seite kürzer, obwohl `anzahl` mehr nennt, geht es in Zehnerseiten weiter.
        """
        eintraege: dict[str, dict] = {}
        versatz = 0
        for _ in range(MENU_SEITEN_MAX):
            if not versatz and erste is not None:
                data, groesse = erste, MENU_PAGE_SIZE
            else:
                data, groesse = await self._seite(basis, versatz, anzahl - versatz)
            neu = {
                str(m["OID"]): m
                for m in data
                if isinstance(m, dict) and m.get("OID") and str(m["OID"]) not in eintraege
            }
            eintraege.update(neu)
            gekappt = groesse > MENU_PAGE_SIZE and neu and len(data) < groesse
            if gekappt and anzahl != OHNE_ANZAHL and len(eintraege) < anzahl:
                # Diese Steuerung kappt `count`; der Rest kommt in Zehnerseiten.
                self._grosse_seite = False
                versatz += len(data)
                continue
            versatz += groesse
            if not neu or len(data) < groesse or len(eintraege) >= anzahl:
                break
        return list(eintraege.values())

    async def _seite(self, basis: str, versatz: int, rest: int) -> tuple[list, int]:
        """Eine Seite ab `versatz` und ihre Größe; eine große, solange die Steuerung sie liefert.

        Scheitert die große Seite, oder bringt die erste nicht mehr als zehn Einträge, liest diese
        Stelle in zehn; hat noch keine große Seite getragen oder wurde eine gekappt, bleibt es dabei.
        """
        if rest > MENU_PAGE_SIZE and self._grosse_seite is not False:
            data, status = await self._abruf(f"{basis}?count={GROSSE_SEITE}&offset={versatz}")
            getragen = self._grosse_seite or (isinstance(data, list) and len(data) > MENU_PAGE_SIZE)
            if status == 200 and isinstance(data, list) and getragen:
                self._grosse_seite = True
                return data, GROSSE_SEITE
            self._grosse_seite = self._grosse_seite or False
        data, status = await self._abruf(basis if not versatz else f"{basis}?offset={versatz}")
        if status != 200 or not isinstance(data, list):
            raise SitzungFehler("nicht_lesbar")
        return data, MENU_PAGE_SIZE

    def _menue_uebernehmen(
        self, menue: str, anzahl: int, eintraege: list[dict], stand: float
    ) -> None:
        """Gelesene Werte nur über den Wert auffrischen; neue und solche aus dem Gerüst ganz anlegen."""
        ebenen: set[str] = set()
        oids: set[str] = set()
        for m in eintraege:
            if not (isinstance(m, dict) and m.get("OID")):
                continue
            eintrag = self._werte.get(str(m["OID"]))
            if eintrag is not None and eintrag["gelesen"]:
                self._wert_setzen(eintrag, self.client._wert_oder_none(m.get("value")))
            elif (eintrag := self._eintrag(m)) is not None:
                self._werte[eintrag["oid"]] = eintrag
            else:
                continue
            ebenen.add(eintrag["ebene"])
            oids.add(eintrag["oid"])
        if ebenen:
            self._menues[menue] = Menue(anzahl, ebenen, stand, frozenset(oids))

    def ebene(self, oid: str) -> str | None:
        """Bedienebene einer Adresse, sonst `None`.

        Was die Herstellerliste dort nicht führt, zeigt auch das Bediengerät nicht und bleibt weg.
        """
        gnmn = gnmn_aus_oid(oid)
        return self._ebene_von.get(gnmn) if gnmn is not None else None

    def aufnehmbar(self, oid: str) -> bool:
        """Ob die Erkennung für die Kennung der Adresse eine Entität anlegen kann.

        Eine Taste der Fachebene entfällt ohne Freigabe, eine der Werksebene auch ohne die ganze Ebene
        (`_fachebene_gesperrt`).
        """
        for definition in FCT_ENTITY_MAP.get(self.fct_type, []):
            if definition["platform"] != "button" or definition.keys() & {
                "node_level",
                "key_suffix",
            }:
                continue
            if f"{self.praefix}{definition['oid']}" != oid:
                continue
            ebene = definition.get("ebene") or self.ebene(oid)
            if ebene in ADVANCED_LEVELS and not self.client.writable_advanced:
                return False
            if ebene == LEVEL_OEM and LEVEL_OEM not in self.client.levels:
                return False
        return True

    def _eintrag(self, m: dict) -> dict | None:
        """Ein Wert der Ansicht aus seinem Metadatensatz; was keine Ebene führt, bleibt weg."""
        oid = str(m["OID"])
        if (ebene := self.ebene(oid)) is None:
            return None
        gnmn = gnmn_aus_oid(oid) or ""
        auswahltexte = self._auswahltexte(gnmn)
        bereich = _bereich(m, self.fct_type, gnmn, auswahltexte)
        wert = self.client._wert_oder_none(m.get("value"))
        bereichsname = self._bereich_von.get(gnmn)
        eintrag = {
            "oid": oid,
            "name": self._name(gnmn),
            "ebene": ebene,
            "bereich": self._woerterbuch(bereichsname) if bereichsname else None,
            "wert": wert,
            "text": wert_text(auswahltexte, wert),
            "einheit": m.get("unit") or None,
            "art": "wert",
            "gelesen": True,
            **bereich,
        }
        if eintrag["art"] == "zahl":
            eintrag["bereich_text"] = self._bereich_text(eintrag)
        eintrag["nur_lesen"] = self._nur_lesen(m, oid, gnmn, ebene, bereich)
        eintrag["schreibbar"] = eintrag["nur_lesen"] is None
        return eintrag

    def _bereich_text(self, eintrag: dict) -> str:
        """Bereich und Schritt einer Zahl in der Sprache der Sitzung, für die Eingabe im Panel."""
        sprache = self.client.sprache
        return texte.fuellen(
            self._woerterbuch("{min} bis {max} in Schritten von {schritt}"),
            min=anzeige({**eintrag, "einheit": None}, eintrag["min"], sprache),
            max=anzeige(eintrag, eintrag["max"], sprache),
            schritt=anzeige(eintrag, eintrag["schritt"], sprache),
        )

    def _nur_lesen(
        self, m: dict | None, oid: str, gnmn: str, ebene: str, bereich: dict
    ) -> str | None:
        """Warum ein Wert nur lesbar ist, oder `None`; ohne Metadaten (`m`) nur, was ohne Lesen feststeht."""
        if ebene == LEVEL_OEM:
            return "werksebene"
        if ebene == LEVEL_INFO:
            return "infoebene"
        if getattr(self.client, "nur_lesend", False) and not self.client.stellbar(oid):
            return "bridge"
        if m is not None and m.get("writeProt") is not False:
            return "schreibschutz"
        if gnmn in self._nur_lesen_hier:
            return "estrich"
        if gnmn in self._nur_anzeige_hier:
            return "gesperrt"
        if m is not None and not bereich:
            return "ohne_bereich"
        if self.client.schreibsperre_grund(oid):
            return "gesperrt"
        return None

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
                await self.client._schreiben_roh(oid, neu)
            except WindhagerWriteError as fehler:
                if fehler.translation_key not in GESCHRIEBEN:
                    return self._abgelehnt(eintrag, fehler)
                bestaetigt = False
            except CannotConnect as fehler:
                raise SitzungFehler("nicht_erreichbar") from fehler
            else:
                bestaetigt = await self._zuruecklesen(eintrag, neu)
            # Bis zum nächsten Lesen zeigt die Ansicht den Wert als nicht bestätigt.
            eintrag["unbestaetigt"] = not bestaetigt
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
            # Stand und Höchstwert, wenn ein Gesamtzähler abweist.
            "stand": werte.get("stand"),
            "max": werte.get("max"),
            "wert": eintrag,
        }

    async def _zuruecklesen(self, eintrag: dict, neu: str) -> bool:
        """Den Wert lesen, bis die Anlage den geschriebenen meldet; sie arbeitet den Auftrag erst ab.

        Vor jedem Lesen eine Pause; eine Rücklesung ohne Antwort zählt als Versuch.
        """
        for _ in range(NACHFASS_ANZAHL):
            await self._pause(NACHFASS_INTERVALL)
            try:
                data, status = await self.client._datapoint_lesen(eintrag["oid"])
            except (aiohttp.ClientError, CannotConnect, TimeoutError):
                continue
            if status == 200 and isinstance(data, dict):
                self._wert_setzen(eintrag, self.client._wert_oder_none(data.get("value")))
                if _gleich(eintrag, eintrag["wert"], neu):
                    return True
        return False

    def _wert_setzen(self, eintrag: dict, wert: str | None) -> None:
        eintrag["wert"] = wert
        eintrag["unbestaetigt"] = False
        eintrag["text"] = wert_text(self._auswahltexte(gnmn_aus_oid(eintrag["oid"]) or ""), wert)
