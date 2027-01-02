"""Eine LON-Bridge samt Anlage nachbilden, ohne Gerät.

Die Werte einer Testanlage werden durch Prüfwerte ungleich null ersetzt und in Antworten des Busses
verpackt. Gerechnet wird hier eigenständig, damit ein Fehler im Umrechnen nicht auf beiden Seiten steht.
"""

from __future__ import annotations

import asyncio
import contextlib
import copy
import datetime as dt
from decimal import Decimal
import hashlib
import hmac
import json
from pathlib import Path
import secrets
import struct

PAKET = Path(__file__).parent.parent / "custom_components" / "heatnexus"
KATALOG = Path(__file__).parent / "daten" / "anlagen"
# Je Geräteklasse und Fassung die Nummern, die ein Kessel nicht kennt.
FASSUNGEN = json.loads((KATALOG.parent / "lon_fassungen.json").read_text("utf-8"))
_GRENZEN = json.loads((PAKET / "lon_grenzen.json").read_text("utf-8"))
_NUMMERN = json.loads((PAKET / "lon_dap.json").read_text("utf-8"))

ZEITPUNKT = dt.datetime(2019, 3, 2, 17, 34, 51)
# Zustand 1011 mit Phase 0510 heißt „Automatik, Ausbrand“: Betriebsart 4, Phase 17.
ZUSTAND = {2: b"\x10\x11", 3: b"\x05\x10"}
FEST = {
    "2/1": "17", "2/59": "4", "20/108": "10110510", "2/70": "02.03.2019", "2/72": "17:34",
    "4/5": "Kessel", "12/38": "BWE 152", "20/109": "1001", "20/110": "A2F0", "4/92": "3.22",
}  # fmt: skip
PROGRAMM = [
    {
        "switchPoints": [{"time": "06:00", "value": 21}, {"time": "22:30", "value": 16.5}],
        "weekdays": ["Mo", "Tu", "We", "Th", "Fr"],
    },
    {"switchPoints": [{"time": "08:15", "value": 20}], "weekdays": ["Sa", "Su"]},
]
TAGE = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
FEHLT = bytes.fromhex("FF1F0000000000000000")
# Umrechnung → Format, Faktor, Versatz, Leermarke.
_KESSEL = {
    "temp_p": (">h", 100, 0, 32767), "temp": (">H", 10, 2740, 65535), "lev_cont": (">B", 2, 0, 255),
    "lev_percent": (">h", 200, 0, 32767), "zahl": (">H", 1, 0, 65535), "zehntel": (">H", 10, 0, 65535),
    "zehntel_vz": (">h", 10, 0, 32767), "hundertstel": (">H", 100, 0, 65535),
    "byte": (">B", 1, 0, 255), "byte_vz": (">b", 1, 0, 127), "zaehler": (">I", 10, 0, 4294967295),
}  # fmt: skip
# Typ → Format, Nachkommastellen, Leermarke.
_MODUL = {
    0: ("<B", 0, 255), 1: ("<b", 0, -128), 2: ("<B", 0, 255), 3: ("<h", 0, -32768), 4: ("<H", 0, 65535),
    5: ("<i", 0, -(2**31)), 6: ("<I", 0, 2**32 - 1), 13: ("<h", 1, -32768), 14: ("<h", 2, -32768),
    15: ("<H", 1, None), 16: ("<H", 2, None), 17: ("<H", 3, None),
}  # fmt: skip


# --- Prüfanlage -------------------------------------------------------------------------------


def _gnmn(oid: str) -> str:
    return "/".join(oid.split("/")[4:6])


def _stellen(satz: dict) -> int:
    return len(str(satz.get("maxValue") or satz.get("step") or "").partition(".")[2])


def _pruefwert(oid: str, satz: dict, klasse: str | None) -> str | None:
    """Ein Wert innerhalb der Grenzen: Mitte, untere und obere Grenze, dazwischen eine Leermarke."""
    kessel = klasse in _NUMMERN["klassen"]
    if kessel and _gnmn(oid) in FEST:
        return FEST[_gnmn(oid)]
    if kessel and _gnmn(oid).startswith("39/"):
        return "0"
    if satz.get("unitId") in (20, 21):
        return "02.03.2019" if satz["unitId"] == 20 else "17:34"
    if satz.get("enum"):
        return str(json.loads(satz["enum"])[-1])
    if satz["typeId"] in (29, 30):
        return satz.get("value")
    stellen, wahl = _stellen(satz), sum(map(int, oid.split("/")[1:])) % 5
    unten, oben = (_zahl(satz.get(f), v) for f, v in (("minValue", "1"), ("maxValue", "40")))
    ohne_leer = satz["typeId"] in _MODUL and _MODUL[satz["typeId"]][2] is None
    if wahl == 4 and not ohne_leer and not (kessel and _art(klasse, oid)[0].endswith("_grenzen")):
        return "-.-" if stellen else "-"
    if kessel and _art(klasse, oid)[0] in ("temp_p", "lev_percent"):
        # Mehr trägt der Kanal nicht, auch wenn der Datenpunkt weitere Grenzen nennt.
        unten, oben = max(unten, Decimal(-150)), min(oben, Decimal(150))
    wert = {0: unten, 1: oben}.get(wahl, unten + min(oben - unten, Decimal(37)) / 2)
    if not kessel and satz["typeId"] in _MODUL and wert == _MODUL[satz["typeId"]][2]:
        # Als Wert heißt diese Zahl am Bus „leer“.
        wert = unten
    return f"{wert:.{stellen}f}"


def _zahl(text: object, ersatz: str) -> Decimal:
    return Decimal(ersatz if text in (None, "-", "-.-") else str(text))


def _art(klasse: str, oid: str) -> tuple:
    """Umrechnung, Typ, Einheit und Quellen eines Kesselpunkts."""
    for punkte in _NUMMERN["klassen"][klasse]["ebenen"].values():
        if schluessel := punkte.get(_gnmn(oid)):
            return tuple(_NUMMERN["punkte"][schluessel])
    return ("", 0, 0, ())


def pruefanlage(name: str) -> dict:
    """Eine Testanlage mit erfundenen Seriennummern, Namen und Prüfwerten."""
    daten = json.loads((KATALOG / f"{name}.json").read_text("utf-8"))
    for knoten in daten["struktur"]:
        knoten["neuronId"] = f"02a4c6e8{knoten['nodeId']:04x}"
        knoten["name"] = ""
        for f in knoten["functions"]:
            f["name"] = f"Kreis {knoten['nodeId']}" if f["fctType"] in (14, 15) else ""
    werte: dict[str, str | None] = {}
    saetze = [(o, s) for f in daten["funktionen"].values() for o, s in f["datapoints"].items()]
    saetze += [(o, s) for o, (s, status) in daten["einzel"].items() if status == 200]
    for oid, satz in saetze:
        if oid.split("/")[3] == "32" or not isinstance(satz, dict) or "typeId" not in satz:
            continue
        if oid not in werte:
            werte[oid] = _pruefwert(oid, satz, _klasse(daten, int(oid.split("/")[2])))
        if satz.get("value") is not None:
            satz["value"] = werte[oid]
        if satz["typeId"] == 30:
            # Nicht zu jedem Text liegt der Testanlage ein Inhalt bei.
            daten["objekte"].setdefault(oid, {"status": 200, "data": dict(satz)})
    for oid, objekt in daten["objekte"].items():
        if objekt["status"] == 200 and oid.split("/")[3] != "32":
            objekt["data"]["value"] = _objektwert(daten, oid, objekt["data"])
    return daten


def _objektwert(daten: dict, oid: str, objekt: dict) -> object:
    if objekt["subtypeId"] == 14:
        return copy.deepcopy(PROGRAMM)
    if ist_kessel(daten, oid):
        return FEST[_gnmn(oid)]
    if _gnmn(oid) == "4/5":
        # Die Steuerung nennt als Namen der Funktion denselben Text.
        _, _, knoten, fct, *_ = oid.split("/")
        return next(
            f["name"]
            for k in daten["struktur"]
            for f in k["functions"]
            if (str(k["nodeId"]), str(f["fctId"])) == (knoten, fct)
        )
    return {"4/92": "V 3.22"}.get(_gnmn(oid), "Regler für Prüfung")


def kesselanlage(klasse: str) -> dict:
    """Die Testanlage BioWIN mit einem Kessel dieser Klasse; er führt alle Datenpunkte der Tabelle."""
    daten = pruefanlage("biowin-1403")
    for teil in ("einzel", "objekte"):
        daten[teil] = {o: s for o, s in daten[teil].items() if not o.startswith("/1/60/")}
    knoten = next(k for k in daten["struktur"] if k["nodeId"] == 60)
    knoten["programId"] = f"000000{klasse}000000"
    knoten["functions"] = [{"fctId": 0, "fctType": 9, "lock": False, "name": ""}]
    daten["funktionen"] = {
        p: f for p, f in daten["funktionen"].items() if not p.startswith("/1/60/")
    }
    punkte: dict[str, dict] = {}
    vergeben: dict[tuple, str] = {}
    for ebene, liste in _NUMMERN["klassen"][klasse]["ebenen"].items():
        for gnmn in liste:
            oid = f"/1/60/0/{gnmn}/0"
            _, _, einheit, quellen, *_ = _art(klasse, oid)
            typ, schritt, unten, oben, auswahl, geschuetzt = _GRENZEN[klasse][gnmn]
            satz = {"typeId": typ, "stepId": schritt, "unitId": einheit, "writeProt": geschuetzt}
            satz |= {} if unten is None else {"minValue": unten, "maxValue": oben}
            satz |= {} if auswahl is None else {"enum": json.dumps(auswahl)}
            # Datum und Uhrzeit kommen aus einer Nummer, sonst gilt je Nummer der erste Wert.
            fest = _gnmn(oid) in FEST
            wert = _pruefwert(oid, satz, klasse)
            satz["value"] = wert if fest else vergeben.setdefault(tuple(quellen), str(wert))
            punkte[oid] = satz | {"_menu": ebene}
    daten["funktionen"]["/1/60/0"] = {"datapoints": punkte}
    return daten


def modulanlage(klasse: str, fct_type: int, ebenen: dict[str, str], einzeln: tuple = ()) -> dict:
    """Ein einzelnes Modul; `ebenen` nennt je Datenpunkt die Ebene, `einzeln` steht in keiner."""
    praefix = "/1/16/0"

    satz = {"typeId": 3, "unitId": 1, "writeProt": True, "value": "42"}
    satz |= {"minValue": "0", "maxValue": "90"}

    punkte = {f"{praefix}/{g}/0": {**satz, "_menu": ebene} for g, ebene in ebenen.items()}
    funktion = {"fctId": 0, "fctType": fct_type, "lock": False, "name": ""}
    knoten = {"nodeId": 16, "neuronId": "02a4c6e80010", "programId": f"000000{klasse}000000"}
    return {
        "struktur": [{**knoten, "name": "", "functions": [funktion]}],
        "funktionen": {praefix: {"datapoints": punkte}},
        "einzel": {f"{praefix}/{g}/0": (dict(satz), 200) for g in einzeln},
        "objekte": {},
    }


def _klasse(daten: dict, knoten: int) -> str:
    return next(k["programId"][6:10] for k in daten["struktur"] if k["nodeId"] == knoten)


def ist_kessel(daten: dict, oid: str) -> bool:
    return _klasse(daten, int(oid.split("/")[2])) in _NUMMERN["klassen"]


# --- Bus --------------------------------------------------------------------------------------


class Bus:
    """Die Geräte einer Prüfanlage: beantwortet Leseanfragen und quittiert Schreibbefehle an Module."""

    def __init__(self, daten: dict) -> None:
        """Die Datensätze der Anlage nach Knoten, Funktion und Ebene ordnen."""
        self.daten = daten
        self.anfragen: list[tuple[int, bytes]] = []
        # Ein Gerät, das den Schreibbefehl quittiert, den Wert aber nicht übernimmt.
        self.uebernimmt = True
        self.saetze: dict[str, dict] = {}
        self.ebenen: dict[tuple[int, int], dict[int, list[str]]] = {}
        for praefix, funktion in daten["funktionen"].items():
            _, _, knoten, fct = praefix.split("/")
            je_ebene = self.ebenen.setdefault((int(knoten), int(fct)), {})
            for oid, satz in funktion["datapoints"].items():
                self.saetze[oid] = satz
                je_ebene.setdefault(int(satz["_menu"]), []).append(oid)
        for oid, (satz, status) in daten["einzel"].items():
            if status == 200 and isinstance(satz, dict) and "typeId" in satz:
                self.saetze.setdefault(oid, satz)
        for oid, objekt in daten["objekte"].items():
            # Manche Zeitprogramme liegen der Testanlage nur als Objekt bei.
            if objekt["status"] == 200 and objekt["data"].get("subtypeId") == 14:
                self.saetze.setdefault(oid, objekt["data"])
        self.kessel: dict[int, dict[int, bytes]] = {}
        for oid, satz in self.saetze.items():
            if ist_kessel(daten, oid) and oid.split("/")[3] == "0":
                self._kesselpunkt(oid, satz)

    def knoten(self) -> list[str]:
        """Die Zeilen der Knotensuche."""
        return [f"{k['nodeId']} {k['neuronId']} {k['programId']}" for k in self.daten["struktur"]]

    def antwort(self, knoten: int, apdu: bytes) -> bytes | None:
        """Die Antwort eines Geräts; `None` heißt, dass es schweigt."""
        self.anfragen.append((knoten, apdu))
        if apdu[:2] == b"\x0b\x02" and len(apdu) == 3:
            if knoten not in self.kessel:
                return None
            roh = self.kessel[knoten].get(apdu[2])
            return b"\x0b\x04" + apdu[2:] if roh is None else b"\x0b\x01" + apdu[2:] + roh
        if apdu[0] == 0x0E and any(k[0] == knoten for k in self._module()):
            if apdu[3] == 0x23:
                return self._uebernehmen(knoten, apdu[5:])
            nutz = {0x20: self._zaehlen, 0x21: self._beschreiben, 0x22: self._lesen}[apdu[3]]
            daten = nutz(knoten, apdu[5:])
            return None if daten is None else bytes((*apdu[:4], len(daten))) + daten
        return None

    def _module(self) -> list[tuple[int, int]]:
        return [
            (k["nodeId"], f["fctId"])
            for k in self.daten["struktur"]
            for f in k["functions"]
            if f["fctType"] >= 0 and not ist_kessel(self.daten, f"/1/{k['nodeId']}")
        ]

    # Kessel: höchstes Byte zuerst, je Nummer eine Antwort.

    def _kesselpunkt(self, oid: str, satz: dict) -> None:
        art, _, _, quellen, *_ = _art(_klasse(self.daten, int(oid.split("/")[2])), oid)
        roh = self.kessel.setdefault(int(oid.split("/")[2]), dict(ZUSTAND))
        if not quellen or quellen[0] in ZUSTAND:
            return
        wert = FEST["12/38"] if _gnmn(oid) == "12/38" else satz.get("value")
        neu = self._kesselbytes(art, str(wert), satz)
        assert roh.setdefault(quellen[0], neu) == neu, (oid, art, wert)

    def _kesselbytes(self, art: str, wert: str, satz: dict) -> bytes:
        if art.endswith("_grenzen"):
            werte = (wert, satz["minValue"], satz["maxValue"])
            return b"".join(self._kesselbytes(art.removesuffix("_grenzen"), w, satz) for w in werte)
        if art in _KESSEL:
            form, faktor, versatz, leer = _KESSEL[art]
            return struct.pack(
                form, leer if wert in ("-", "-.-") else int(Decimal(wert) * faktor) + versatz
            )
        if art == "zaehler_kurz":
            return b"\0\0" + self._kesselbytes("zehntel", wert, satz)
        if art == "uhrzeit":
            return b"\x7f\xff" if wert == "-" else bytes(map(int, wert.split(":")))
        if art == "fassung":
            return bytes(map(int, wert.split("."))) + b"\0\0"
        if art == "zeitstempel":
            z = ZEITPUNKT
            return struct.pack(">HBBBBB", z.year, z.month, z.day, z.hour, z.minute, z.second)
        return bytes.fromhex(wert) if art == "hex" else wert.encode().ljust(10, b"\0")

    # Module: niedrigstes Byte zuerst, die Antwort nennt die Adresse.

    def _zaehlen(self, knoten: int, daten: bytes) -> bytes:
        je_ebene = self.ebenen.get((knoten, daten[1]), {})
        return bytes(len(je_ebene.get(daten[0] * 8 + i, ())) for i in range(8))

    def _adresse(self, knoten: int, daten: bytes) -> str | None:
        fct = daten[3] >> 1 & 0x1F
        if not daten[3] & 0x40:
            punkte = self.ebenen.get((knoten, fct), {}).get(daten[0], [])
            platz = daten[1] & 0x7F
            return punkte[platz] if platz < len(punkte) else None
        idx = daten[2] >> 4 | (daten[3] & 1) << 4
        return f"/1/{knoten}/{fct}/{daten[0]}/{daten[1] & 0x7F}/{idx}"

    def _beschreiben(self, knoten: int, daten: bytes) -> bytes:
        oid = self._adresse(knoten, daten)
        satz = self.saetze.get(oid or "")
        if satz is None or not oid:
            return FEHLT
        gn, mn = map(int, _gnmn(oid).split("/"))
        schritt, einheit = max(satz.get("stepId", 0), 0), max(satz.get("unitId", 0), 0)
        kopf = bytes(
            (
                mn | (gn & 1) << 7,
                gn >> 1
                | satz.get("_sicherheit", False) << 5
                | satz.get("_pruefen", False) << 6
                | bool(satz["writeProt"]) << 7,
                satz["typeId"] | (schritt & 3) << 6,
                schritt >> 2 | einheit << 1,
            )
        )
        return kopf + self._inhalt(satz)

    def _uebernehmen(self, knoten: int, daten: bytes) -> bytes | None:
        """Wie ein Modul: Wert mit Vorzeichen in Zehntel übernehmen; die Quittung trägt keine Daten."""
        satz = self.saetze.get(self._adresse(knoten, daten) or "")
        if satz is None or satz["typeId"] != 13 or len(daten) != 6:
            return None
        if self.uebernimmt:
            satz["value"] = f"{struct.unpack('<h', daten[4:])[0] / 10:.1f}"
        return b""

    def _inhalt(self, satz: dict) -> bytes:
        typ, wert = satz["typeId"], satz.get("value")
        if typ == 30:
            return struct.pack("<H", satz["subtypeId"])
        if typ == 9:
            maske = sum(1 << w for w in json.loads(satz["enum"]))
            return struct.pack("<IH", maske, int(wert))
        if typ == 29:
            return struct.pack("<H", satz["subtypeId"]) + bytes.fromhex(wert)
        if typ in (5, 6):
            return bytes(6)
        breite = struct.calcsize(_MODUL[typ][0])
        felder = (satz["maxValue"], satz["minValue"], wert)
        return b"".join(self._modulbytes(satz, f).ljust(2, b"\0") for f in felder)[: 4 + 2 * breite]

    def _modulbytes(self, satz: dict, wert: str) -> bytes:
        form, stellen, leer = _MODUL[satz["typeId"]]
        if wert in ("-", "-.-"):
            return struct.pack(form, leer)
        if satz["unitId"] == 20:
            tage = (dt.datetime.strptime(wert, "%d.%m.%Y") - dt.datetime(1899, 12, 30)).days - 1
            return struct.pack(form, tage)
        if satz["unitId"] == 21:
            stunde, minute = map(int, wert.split(":"))
            return struct.pack(form, stunde * 60 + minute)
        return struct.pack(form, int(Decimal(wert).scaleb(stellen)))

    def _lesen(self, knoten: int, daten: bytes) -> bytes | None:
        oid, block = self._adresse(knoten, daten), daten[2] & 0xF
        if oid is None:
            return None
        if _gnmn(oid) == "4/1":
            return self._funktionsliste(knoten)
        satz = self.saetze.get(oid)
        if satz is None:
            return None
        if satz["typeId"] in (5, 6):
            felder = (satz["value"], satz["maxValue"], satz["minValue"])
            return b"".join(self._modulbytes(satz, f) for f in felder)
        inhalt = self.daten["objekte"][oid]["data"]["value"]
        roh = _programmbytes(inhalt) if satz["subtypeId"] == 14 else inhalt.encode() + b"\0"
        return roh.ljust(100, b"\0")[block * 10 : block * 10 + 10]

    def _funktionsliste(self, knoten: int) -> bytes:
        roh = bytearray(b"\xff" * 10)
        for f in next(k for k in self.daten["struktur"] if k["nodeId"] == knoten)["functions"]:
            if f["fctType"] >= 0:
                roh[f["fctId"]] = f["fctType"] | bool(f["lock"]) << 7
        return bytes(roh)


def _programmbytes(bloecke: list[dict]) -> bytes:
    roh = b""
    for nr in range(7):
        block = bloecke[nr] if nr < len(bloecke) else {"weekdays": [], "switchPoints": []}
        tage = sum(0x80 >> TAGE.index(t) for t in block["weekdays"])
        punkte = b""
        for p in block["switchPoints"]:
            stunde, minute = map(int, p["time"].split(":"))
            punkte += bytes((stunde * 4 + minute // 15, int(p["value"] * 2)))
        roh += bytes((tage,)) + punkte.ljust(12, b"\x60")
    return roh


# --- Bridge -----------------------------------------------------------------------------------


# Wie die Firmware ihren Sender in `STAT` nennt, je Grund der Absage.
SENDERSTAND = {
    "TXOFF": "off",
    "WAIT": "listening",
    "SILENT": "silent",
    "RATE": "rate",
    "TAKEN": "taken",
    "FAULT": "fault",
}


class Nachbildung:
    """Der TCP-Server der Bridge. `stoerung` gibt je Anfrage eine Absage oder `stumm` vor."""

    def __init__(self, bus: Bus, passwort: str) -> None:
        """Anlage und Passwort festlegen; der Server läuft erst nach `starten`."""
        self.bus, self.passwort = bus, passwort
        self.stoerung = None
        self.sender_an = True
        self.sperrgrund = "TXOFF"
        self.begruessung = "HNLON 1 0.1.0 {zufall}"
        self.zeilen: list[str] = []
        self.anmeldungen = 0
        self._angemeldet: asyncio.StreamWriter | None = None
        self._offen: set[asyncio.StreamWriter] = set()
        self._server: asyncio.Server | None = None

    async def starten(self, host: str = "127.0.0.1", port: int = 0) -> int:
        self._server = await asyncio.start_server(self._bedienen, host, port)
        return self._server.sockets[0].getsockname()[1]

    async def beenden(self) -> None:
        if self._server:
            self._server.close()
        self.trennen()
        await asyncio.sleep(0)

    def trennen(self) -> None:
        """Alle Verbindungen fallen lassen, der Server bleibt erreichbar."""
        for schreiber in list(self._offen):
            schreiber.close()

    async def _bedienen(self, leser: asyncio.StreamReader, schreiber: asyncio.StreamWriter) -> None:
        self._offen.add(schreiber)
        zufall = secrets.token_hex(16)
        angemeldet = False
        with contextlib.suppress(ConnectionError):
            self._schreiben(schreiber, self.begruessung.format(zufall=zufall))
            while zeile := (await leser.readline()).decode("ascii").strip():
                self.zeilen.append(zeile)
                art, *teile = zeile.split()
                if art == "AUTH":
                    soll = hmac.new(self.passwort.encode(), bytes.fromhex(zufall), hashlib.sha256)
                    angemeldet = teile == [soll.hexdigest()]
                    self._schreiben(schreiber, "OK" if angemeldet else "ERR AUTH")
                    if angemeldet:
                        self._abloesen(schreiber)
                elif not angemeldet:
                    self._schreiben(schreiber, "ERR AUTH")
                else:
                    self._befehl(schreiber, art, teile)
        self._offen.discard(schreiber)
        schreiber.close()

    def _abloesen(self, schreiber: asyncio.StreamWriter) -> None:
        self.anmeldungen += 1
        if self._angemeldet:
            self._angemeldet.close()
        self._angemeldet = schreiber

    def _befehl(self, schreiber: asyncio.StreamWriter, art: str, teile: list[str]) -> None:
        if art == "SCAN":
            zeilen = [f"N {k}" for k in self.bus.knoten()] + ["OK"]
            self._schreiben(schreiber, *(zeilen if self.sender_an else [f"ERR {self.sperrgrund}"]))
        elif art == "Q":
            self._frage(schreiber, *teile)
        elif art == "STAT":
            sender = "on" if self.sender_an else SENDERSTAND[self.sperrgrund]
            self._schreiben(schreiber, f"S sender={sender} frames=12 crc=1 sent=9 timeouts=2")
        else:
            self._schreiben(schreiber, "OK")

    def _frage(self, schreiber: asyncio.StreamWriter, nummer: str, knoten: str, roh: str) -> None:
        apdu = bytes.fromhex(roh)
        grund = self.stoerung(int(knoten), apdu) if self.stoerung else None
        if not self.sender_an:
            grund = self.sperrgrund
        if grund == "stumm":
            return
        antwort = None if grund else self.bus.antwort(int(knoten), apdu)
        if antwort is None:
            self._schreiben(schreiber, f"E {nummer} {grund or 'TIMEOUT'}")
        else:
            # Ein mitgelesener Rahmen dazwischen darf die Zuordnung nicht stören.
            zeile = f"A {nummer} {antwort.hex().upper()}" if antwort else f"A {nummer}"
            self._schreiben(schreiber, "F 12 0100", zeile)

    @staticmethod
    def _schreiben(schreiber: asyncio.StreamWriter, *zeilen: str) -> None:
        schreiber.write("".join(f"{z}\r\n" for z in zeilen).encode("ascii"))
