"""Zugriff auf eine Anlage über die LON-Bridge.

`LonBridgeClient` beantwortet die Pfade der REST-Schnittstelle aus Anfragen am LON-Bus; alles
darüber bleibt gleich. Leitung, Gerätesuche, Zwischenspeicher und der eine Schreibweg liegen in `lon_*`.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager
from copy import deepcopy
from functools import partial
import json
import time
from typing import Any
from urllib.parse import parse_qs, urlsplit

from ..const import MENU_PAGE_SIZE
from ..exceptions import CannotConnect, InvalidAuth, WindhagerWriteError, mit_text
from ..geraete import geraeteklasse
from . import lon_apdu
from .kern import WindhagerHttpClient
from .lon_fehler import LON_KEINE_GERAETE, Abgewiesen, GeraetRuht, KeineAntwort, ausfallgrund
from .lon_geraete import LonGeraeteMixin
from .lon_leitung import Bridge
from .lon_schreiben import PROTOKOLL_MAX, LonSchreibenMixin
from .lon_speicher import Antwortspeicher
from .transport import wirksamer_port

# So viele Einlesungen in Folge gilt ein Platz ohne Antwort als Lücke, danach als nicht vorhanden.
LUECKE_LAEUFE = 3
# Zeitprogramme, die in keiner Ebene stehen; am Netzwerk nennt sie die Steuerung in einer Datei.
_ZEITPROGRAMME = frozenset(("3/61", "3/62", "3/63", "4/80", "5/61", "5/62", "5/64"))
# Datum und Uhrzeit liest jeder Abruf neu.
_UHR = frozenset(("2/70", "2/72"))


async def geraete_am_bus(host: str, port: int, passwort: str) -> list[dict]:
    """An der Bridge anmelden und die Geräte am Bus samt Funktionen lesen."""
    client = LonBridgeClient(host=host, port=port, password=passwort)
    try:
        return await client.neu_suchen()
    except Abgewiesen as fehler:
        raise InvalidAuth from fehler
    except TimeoutError as fehler:
        raise CannotConnect from fehler
    finally:
        await client.close()


class _Antwort:
    """Das Wenige, was `fetch_object` von einer HTTP-Antwort braucht."""

    def __init__(self, daten: Any, status: int) -> None:
        self.status = status
        self._daten = daten

    async def read(self) -> bytes:
        return json.dumps(self._daten).encode()


class LonBridgeClient(LonSchreibenMixin, LonGeraeteMixin, WindhagerHttpClient):
    """Der Client einer Anlage hinter der LON-Bridge; er liest und schreibt nur `3/58` (`lon_schreiben`)."""

    # Panel, Dashboard und Automatik bieten nichts zum Verstellen an; die Ausnahme nennt `stellbar`.
    nur_lesend = True

    def __init__(
        self, *args: Any, struktur: list[dict] | None = None, seriennummer: str = "", **kwargs: Any
    ) -> None:
        super().__init__(*args, **kwargs)
        self.bridge = Bridge(self.host, wirksamer_port(self.host, self.port), self.password)
        # Das Ergebnis der Knotensuche; `/1` kommt nur daraus.
        self.knoten: list[dict] = deepcopy(list(struktur or []))
        self._seriennummer = seriennummer
        self._lauf = 0
        self._ebenen_je_funktion: dict[str, dict[int, int]] = {}
        # Plätze ohne Antwort: im laufenden Einlesen und je Platz die Läufe in Folge.
        self._platz_stumm: set[str] = set()
        self._platz_fehlt: dict[tuple[str, int], set[int]] = {}
        self._stumme_laeufe: dict[str, int] = {}
        self._strukturart: dict[str, int] = {}
        self._speicher = Antwortspeicher()
        # Nach dem Einlesen warten die Zeitprogramme einen Abruf, damit die Werte gleich erscheinen.
        self.programme_folgen = False
        # Anfragen, an denen die Bridge scheiterte und nicht ein einzelnes Gerät.
        self._bridge_absagen = 0
        self._reihe = asyncio.Lock()
        self._schreibreihe = asyncio.Lock()
        self.schreibprotokoll = deque(maxlen=PROTOKOLL_MAX)
        # Beide Wege führen hier zur selben Antwort; ein zweiter Versuch wäre doppelte Last.
        self._datapoint_statt_lookup = False

    async def close(self) -> None:
        """Verbindung zur Bridge und Sitzung schließen."""
        await super().close()
        await self.bridge.schliessen()

    def steuerung_kennung(self) -> str | None:
        """Die Kennung vom Einrichten; ein später gefundenes Gerät mit kleinerer Nummer ändert sie nicht."""
        if self._seriennummer:
            return f"steuerung-{self._seriennummer}"
        return super().steuerung_kennung()

    # --- Die zwei Stellen des Transports ------------------------------------------------------

    async def _get(self, url: str, semaphore=None, frist: float | None = None):
        """Einen REST-Pfad vom Bus beantworten; ohne Gegenstück dort 404 ohne Anfrage."""
        if self._geschlossen:
            raise mit_text(CannotConnect, "verbindung_geschlossen", anlage=self.host)
        _, _, pfad, suche, _ = urlsplit(str(url))
        art, _, oid = pfad.removeprefix("/api/1.0/").partition("/")
        if art not in ("lookup", "datapoint", "object"):
            return None, 404
        teile = oid.split("/")
        if teile[0] != "1" or not all(t.isdecimal() for t in teile):
            return None, 404
        try:
            antwort = await self._beantworten(art, teile, parse_qs(suche))
        except lon_apdu.NichtVorhanden:
            return None, 404
        except lon_apdu.LonFehler as fehler:
            raise KeineAntwort(str(fehler)) from fehler
        except Abgewiesen:
            self.auth_errors += 1
            return None, 401
        return (None, 404) if antwort is None else (antwort, 200)

    @asynccontextmanager
    async def _anfrage(self, methode: str, url, *, zaehler: str | None = None, **kwargs):
        """Objekte lesen; jedes Schreiben endet hier."""
        if methode != "GET":
            raise mit_text(WindhagerWriteError, "lon_nur_lesen")
        pfad, _, suche = str(url).partition("?")
        oid = parse_qs(suche).get("OID", [""])[0]
        daten, status = await self._get(f"{pfad}{oid}")
        yield _Antwort(daten, status)

    async def _beantworten(self, art: str, teile: list[str], suche: dict) -> Any:
        zahlen = [int(t) for t in teile]
        if len(zahlen) == 1:
            return await self._struktur_holen()
        praefix = "/" + "/".join(teile[:3])
        if len(zahlen) < 3 or not self._funktion_vorhanden(*zahlen[1:3]):
            return None
        if art == "object":
            return await self._objekt(zahlen) if len(zahlen) == 6 else None
        if len(zahlen) == 6:
            satz = await self._datensatz(zahlen)
            return _ohne_inhalt(satz) if satz else None
        if len(zahlen) == 3:
            ebenen = self._ebenen_je_funktion[praefix] = await self._ebenen(*zahlen[1:3])
            return [{"id": ebene, "count": anzahl} for ebene, anzahl in ebenen.items()]
        if len(zahlen) == 4:
            return await self._ebene(praefix, zahlen, suche)
        return None

    async def _bus(
        self, knoten: int, anfrage: bytes, pruefen: Callable[[bytes], bytes], frisch: bool = False
    ) -> bytes:
        """Die geprüften Nutzdaten einer Anfrage; innerhalb eines Durchgangs genügt je Anfrage eine.

        Außerhalb, etwa bei „Werte jetzt abfragen“, und mit `frisch` geht jede an den Bus.
        """
        # Die Bridge stellt ohnehin eine Anfrage zur Zeit; gleiche warten hier auf die erste.
        async with self._reihe:
            try:
                daten = self._speicher.holen(knoten, anfrage, frisch=frisch)
            except LookupError:
                return await self._bus_lesen(knoten, anfrage, pruefen, frisch)
            if daten is None:
                raise lon_apdu.NichtVorhanden("refused before")
            return daten

    async def _bus_lesen(
        self, knoten: int, anfrage: bytes, pruefen: Callable[[bytes], bytes], frisch: bool
    ) -> bytes:
        antwort = await self._bus_fragen(knoten, anfrage)
        try:
            daten = pruefen(antwort)
        except lon_apdu.NichtVorhanden:
            self._speicher.merken(knoten, anfrage, None)
            raise
        if not frisch:
            self._speicher.merken(knoten, anfrage, daten)
        return daten

    async def _bus_fragen(self, knoten: int, anfrage: bytes) -> bytes:
        """Die Anfrage stellen, gezählt und gemessen wie eine REST-Anfrage."""
        self.request_count += 1
        self.anfrage_zaehlen()
        try:
            antwort, dauer = await self.bridge.frage(knoten, anfrage)
        except Exception as fehler:
            self.request_errors += 1
            if not isinstance(fehler, Abgewiesen | GeraetRuht):
                self.messreihe.fehler()
            if ausfallgrund(fehler) not in (None, LON_KEINE_GERAETE):
                self._bridge_absagen += 1
            raise
        self.auth_errors = 0
        self.request_seconds += dauer
        self.messreihe.antwort(dauer)
        return antwort

    async def diagnose(self) -> dict[str, Any]:
        """Zustand am Bus für den Export: je Gerät Nummer, Klasse und Funktionen, ohne Namen und Seriennummer."""
        try:
            zaehler = await self.bridge.zustand()
        except (CannotConnect, Abgewiesen) as fehler:
            zaehler = {"fehler": type(fehler).__name__}
        return {
            "firmware": self.bridge.fassung,
            "bridge": zaehler,
            "geraete": [
                {
                    "nummer": k["nodeId"],
                    "klasse": geraeteklasse(k.get("programId")),
                    "funktionen": [f["fctType"] for f in k.get("functions", [])],
                    "zeitueberschreitungen": self.bridge.stumm_zaehler(k["nodeId"]),
                }
                for k in self.knoten
            ],
            # Je Ebene die Plätze, die es auf diesem Gerät nicht gibt.
            "fehlende_plaetze": {
                f"{praefix}#{ebene}": len(plaetze)
                for (praefix, ebene), plaetze in sorted(self._platz_fehlt.items())
            },
            "stumme_plaetze": len(self._platz_stumm),
            "schreiben": {
                "erlaubt": self.schreiben_erlaubt,
                "protokoll": list(self.schreibprotokoll),
            },
        }

    async def _statische_adressen(self) -> set[str]:
        """Die Adressen außerhalb der Ebenen; eine Datei dazu gibt es am Bus nicht."""
        return set(_ZEITPROGRAMME)

    # --- Ebenen und Datenpunkte ----------------------------------------------------------------

    async def async_init_basic(self) -> None:
        """Die Grunddaten merken: Auf den Abruf danach wartet der Nutzer beim Einrichten."""
        with self._speicher.einlesen():
            await super().async_init_basic()

    async def async_init(self, erzwingen: bool = False) -> None:
        """Einlesen und merken, welche Plätze der Ebenen dabei ohne Antwort blieben."""
        self._platz_stumm = set()
        self._platz_fehlt = {}
        with self._speicher.einlesen():
            await super().async_init(erzwingen)
        # Was das Nachlesen gefunden hat, steht in `oids` und fehlt nicht mehr.
        offen = self._platz_stumm - (self.oids or set())
        self._stumme_laeufe = {p: self._stumme_laeufe.get(p, 0) + 1 for p in offen}
        self.programme_folgen = any(
            p["oid"] not in self._objekte_versucht for p in self.time_programs
        )

    async def fetch_all(self, budget: float | None = None):
        """Abrufen; was das Einlesen eben erst geholt hat, übernimmt genau ein Abruf.

        Antwortet die Bridge nicht, endet der Abruf sofort: Sonst liefe jede Anfrage in ihre Frist.
        """
        begonnen = time.monotonic()
        self._letzter_lesefehler = None
        try:
            await self.bridge.bereitstellen()
        except CannotConnect:
            self.request_count += 1
            self.request_errors += 1
            self.messreihe.fehler()
            raise
        if budget:
            budget = max(1.0, budget - (time.monotonic() - begonnen))
        with self._speicher.abruf():
            return await super().fetch_all(budget)

    async def _fetch_time_programs(self, ende: float | None = None) -> dict:
        """Jedes Programm kostet am Bus Dutzende Anfragen; der erste Abruf nach dem Einlesen lässt sie aus."""
        if self.programme_folgen:
            self.programme_folgen = False
            return self._letzte_objekte
        davor = self._bridge_absagen
        objekte = await super()._fetch_time_programs(ende)
        if self._bridge_absagen > davor:
            # Die Bridge fiel dabei aus; ein nie gelesenes Programm wartete sonst einen trägen Takt.
            self._objekte_versucht -= {p["oid"] for p in self.time_programs} - objekte.keys()
        return objekte

    def _rest_ausfall_pruefen(self, vorher: tuple[int, int]) -> None:
        """Übernommene Antworten zählen nicht als Anfrage; mit ihnen ist der Abruf nicht gescheitert."""
        if self._speicher.uebernommen:
            return
        try:
            super()._rest_ausfall_pruefen(vorher)
        except CannotConnect:
            fehler = self._letzter_lesefehler
            if fehler and ausfallgrund(fehler):
                raise fehler from None
            raise

    async def geraeteinfo_auffrischen(self) -> bool:
        """Nach jedem Laden die Firmware der Bridge auf die Geräteseite nachziehen."""
        return await super().geraeteinfo_auffrischen() or self.bridge.fassung is not None

    @property
    def erkennung_unvollstaendig(self) -> bool:
        """Auch ein Platz ohne Antwort ist eine Lücke; die Steuerung selbst meldet ihn nicht."""
        return super().erkennung_unvollstaendig or any(
            laeufe < LUECKE_LAEUFE for laeufe in self._stumme_laeufe.values()
        )

    def _meldungssensoren_anlegen(self, node_id, device_id: str, primaer: tuple) -> None:
        """Nur wo es einen `2/0` Alarmcode gibt; am Bus meldet sonst nichts eine Störung."""
        adressen = (str(d.get("oid")) for d in self.devices)
        if any(a.startswith(f"{device_id}/") and a.endswith("/2/0/0") for a in adressen):
            super()._meldungssensoren_anlegen(node_id, device_id, primaer)

    def _kurze_ebene(
        self, prefix: str, menu_id: str, items: list, erwartet: int, schluessel: str
    ) -> None:
        """Was das Gerät ausdrücklich nicht kennt, fehlt der Ebene nicht."""
        fehlt = self._platz_fehlt.get((prefix, int(menu_id)), ())
        super()._kurze_ebene(prefix, menu_id, items, erwartet - len(fehlt), schluessel)

    def _platzname(self, praefix: str, knoten: int, ebene: int, platz: int) -> str:
        """Die OID eines Kesselpunkts; bei einem Modul nennt sie erst die Antwort."""
        if klasse := self._kesselklasse(knoten):
            return f"{praefix}/{lon_apdu.dap_ebenen(klasse)[ebene][platz]}/0"
        return f"{praefix}#{ebene}.{platz}"

    async def _ebenen(self, knoten: int, fct: int) -> dict[int, int]:
        if klasse := self._kesselklasse(knoten):
            return {ebene: len(punkte) for ebene, punkte in lon_apdu.dap_ebenen(klasse).items()}
        ebenen: dict[int, int] = {}
        for bereich in lon_apdu.EBENENBEREICHE:
            daten = await self._ebus(knoten, lon_apdu.ebenen_anfrage, bereich, fct)
            ebenen |= lon_apdu.ebenen(daten, bereich)
        return ebenen

    async def _ebene(self, praefix: str, zahlen: list[int], suche: dict) -> list[dict]:
        """Die Datenpunkte einer Ebene, wie REST in Zehnerseiten oder mit `count=-1` alle.

        Ein Platz ohne Antwort bleibt als leerer Satz stehen: Eine kurze Seite gälte als letzte.
        """
        _, knoten, fct, ebene = zahlen
        ebenen = self._ebenen_je_funktion.get(praefix) or await self._ebenen(knoten, fct)
        plaetze = range(ebenen.get(ebene, 0))
        if suche.get("count") != ["-1"]:
            ab = int(suche.get("offset", ["0"])[0])
            plaetze = plaetze[ab : ab + MENU_PAGE_SIZE]
        gelesen: dict[int, bytes] = {}
        saetze: dict[int, dict] = {platz: {} for platz in plaetze}
        stumm: dict[int, KeineAntwort] = {}
        # Was schweigt, kommt am Ende noch einmal dran: Eine verlorene Antwort ist keine Lücke.
        for durchlauf in range(2):
            offen = list(stumm) if durchlauf else plaetze
            stumm = {}
            for platz in offen:
                try:
                    satz = await self._eintrag(praefix, knoten, fct, ebene, platz, gelesen)
                    saetze[platz] = _ohne_inhalt(satz)
                except lon_apdu.NichtVorhanden:
                    self._platz_fehlt.setdefault((praefix, ebene), set()).add(platz)
                except KeineAntwort as fehler:
                    stumm[platz] = fehler
                except lon_apdu.LonFehler as fehler:
                    stumm[platz] = KeineAntwort(str(fehler))
        self._platz_stumm |= {self._platzname(praefix, knoten, ebene, p) for p in stumm}
        if stumm and not any(saetze.values()):
            raise next(iter(stumm.values()))
        return list(saetze.values())

    async def _eintrag(
        self, praefix: str, knoten: int, fct: int, ebene: int, platz: int, gelesen: dict[int, bytes]
    ) -> dict:
        if klasse := self._kesselklasse(knoten):
            gnmn = lon_apdu.dap_ebenen(klasse)[ebene][platz]
            return await self._kesselpunkt(f"{praefix}/{gnmn}/0", knoten, klasse, gnmn, gelesen)
        anfrage = lon_apdu.eintrag_anfrage(self._naechster_lauf(), ebene, platz, fct)
        daten = await self._bus(knoten, anfrage, partial(_eintrag_pruefen, anfrage))
        b = lon_apdu.beschreibung(daten)
        if f"{b.gn}/{b.mn}" not in _UHR:
            # Der Abruf fragt denselben Punkt nach seiner Adresse; die Antwort ist dieselbe.
            einzeln = lon_apdu.punkt_anfrage(0, b.gn, b.mn, fct)
            self._speicher.merken(knoten, einzeln, daten)
        return await self._modulpunkt(
            f"{praefix}/{b.gn}/{b.mn}/0", [knoten, fct, b.gn, b.mn, 0], daten
        )

    async def _datensatz(self, zahlen: list[int]) -> dict | None:
        _, knoten, fct, gn, mn, idx = zahlen
        oid = "/" + "/".join(map(str, zahlen))
        frisch = f"{gn}/{mn}" in _UHR
        if klasse := self._kesselklasse(knoten):
            if idx:
                return None
            return await self._kesselpunkt(oid, knoten, klasse, f"{gn}/{mn}", {}, frisch)
        anfrage = lon_apdu.punkt_anfrage(self._naechster_lauf(), gn, mn, fct, idx)
        pruefen = partial(_eintrag_pruefen, anfrage, adresse=(gn, mn))
        daten = await self._bus(knoten, anfrage, pruefen, frisch)
        return await self._modulpunkt(oid, [knoten, fct, gn, mn, idx], daten)

    async def _kesselpunkt(
        self,
        oid: str,
        knoten: int,
        klasse: str,
        gnmn: str,
        gelesen: dict[int, bytes],
        frisch: bool = False,
    ) -> dict:
        """Ein Datenpunkt des Kessels; mehrere teilen sich über `gelesen` ihre Quellen."""
        if (punkt := lon_apdu.dap_punkt(klasse, gnmn)) is None:
            raise lon_apdu.NichtVorhanden(oid)
        while offen := lon_apdu.dap_quellen(punkt, gelesen):
            for nummer in offen:
                pruefen = partial(lon_apdu.dap_nutzdaten, nummer=nummer)
                anfrage = lon_apdu.dap_anfrage(nummer)
                gelesen[nummer] = await self._bus(knoten, anfrage, pruefen, frisch)
        return lon_apdu.dap_satz(oid, klasse, punkt, gelesen)

    async def _modulpunkt(self, oid: str, ort: list[int], daten: bytes) -> dict:
        """Ein Datenpunkt eines Moduls; nur Werte zu vier Byte brauchen eine zweite Anfrage."""
        knoten, fct, gn, mn, idx = ort
        b = lon_apdu.beschreibung(daten)
        wert = None
        if b.type_id in lon_apdu.VIER_BYTE:
            wert = await self._ebus(knoten, lon_apdu.wert_anfrage, gn, mn, fct, idx)
        satz = lon_apdu.ebus_satz(oid, daten, wert)
        if b.type_id == lon_apdu.LANGSTRUKTUR:
            self._strukturart[oid] = satz["subtypeId"]
        return satz

    def _naechster_lauf(self) -> int:
        self._lauf = (self._lauf + 1) & 0xFF
        return self._lauf

    async def _ebus(self, knoten: int, bauen: Callable[..., bytes], *daten: int) -> bytes:
        anfrage = bauen(self._naechster_lauf(), *daten)
        return await self._bus(knoten, anfrage, partial(lon_apdu.ebus_nutzdaten, anfrage=anfrage))

    # --- Texte und Zeitprogramme ----------------------------------------------------------------

    async def _bloecke_lesen(
        self, knoten: int, fct: int, gnmn: str, art: int, idx: int = 0
    ) -> bytes:
        gn, mn = map(int, gnmn.split("/"))
        roh = b""
        for block in range(lon_apdu.strukturbloecke(art)):
            roh += await self._ebus(knoten, lon_apdu.wert_anfrage, gn, mn, fct, idx, block)
            # Ein Text endet mit der ersten Null; der Rest ist leer.
            if art == lon_apdu.TEXT and b"\x00" in roh:
                break
        return roh

    async def _objekt(self, zahlen: list[int]) -> dict | None:
        """Der Inhalt eines Textes oder Zeitprogramms; andere Strukturen kennt HeatNexus nicht."""
        _, knoten, fct, gn, mn, idx = zahlen
        oid = "/" + "/".join(map(str, zahlen))
        if self._kesselklasse(knoten) or oid not in self._strukturart:
            satz = await self._datensatz(zahlen)
            if satz is None or satz["typeId"] != lon_apdu.LANGSTRUKTUR:
                return None
            if self._kesselklasse(knoten):
                return {**satz, "value": "" if satz["value"] == "-" else satz["value"]}
        art = self._strukturart[oid]
        if art not in (lon_apdu.TEXT, lon_apdu.ZEITPROGRAMM):
            return None
        roh = await self._bloecke_lesen(knoten, fct, f"{gn}/{mn}", art, idx)
        if art == lon_apdu.TEXT:
            wert: Any = lon_apdu.text_aus(roh, self._decode)
        else:
            wert = lon_apdu.zeitprogramm_aus(roh)
        return {"OID": oid, "typeId": lon_apdu.LANGSTRUKTUR, "subtypeId": art, "value": wert}


def _eintrag_pruefen(
    anfrage: bytes, antwort: bytes, adresse: tuple[int, int] | None = None
) -> bytes:
    """Die Nutzdaten einer Beschreibung; `adresse` nennt den gefragten Punkt, ein Platz kennt ihn nicht."""
    daten = lon_apdu.ebus_nutzdaten(antwort, anfrage)
    b = lon_apdu.beschreibung(daten)
    if adresse not in (None, (b.gn, b.mn)):
        raise lon_apdu.LonFehler("answer for another data point")
    return daten


def _ohne_inhalt(satz: dict) -> dict:
    """Texte und Zeitprogramme nennt die Steuerung ohne Inhalt; ihn liefert das Objekt."""
    if satz["typeId"] == lon_apdu.LANGSTRUKTUR:
        satz.pop("value", None)
    return satz
