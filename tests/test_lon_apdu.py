"""Anfragen an den LON-Bus und ihre Umrechnung in den Datensatz der REST-Schnittstelle."""

from __future__ import annotations

import json
from pathlib import Path
import struct

import pytest

from .conftest import requires_ha

pytestmark = requires_ha()

DATEN = Path(__file__).parent / "daten" / "anlagen"
KESSEL = pytest.mark.parametrize(
    ("anlage", "node", "klasse"), [("biowin-1403", 60, "1403"), ("logwin-puffer", 65, "1409")]
)
FELDER = [
    "typeId",
    "subtypeId",
    "unitId",
    "unit",
    "stepId",
    "step",
    "minValue",
    "maxValue",
    "enum",
    "writeProt",
]


@pytest.fixture(scope="module")
def apdu():
    from custom_components.heatnexus.client import lon_apdu

    return lon_apdu


def _wert(apdu, klasse: str, gnmn: str, *antworten: str) -> dict:
    """Einen Kesselpunkt aus Nutzdaten in Hex wandeln, je Quelle eine Angabe."""
    punkt = apdu.dap_punkt(klasse, gnmn)
    quellen = (*punkt.quellen, *([punkt.drehzahl] if punkt.drehzahl else []))
    gelesen = {q: bytes.fromhex(a) for q, a in zip(quellen, antworten, strict=False)}
    return apdu.dap_satz(f"/1/60/0/{gnmn}/0", klasse, punkt, gelesen)


# --- Belegte Rahmen ---------------------------------------------------------------------------


def test_leistung_aus_einem_belegten_rahmen(apdu):
    nutz = apdu.dap_nutzdaten(bytes.fromhex("0B010AC8"), 10)
    satz = apdu.dap_satz("/1/60/0/0/9/0", "1403", apdu.dap_punkt("1403", "0/9"), {10: nutz})
    assert (satz["value"], satz["unit"], satz["writeProt"]) == ("100", "%", True)


def test_datum_aus_einem_belegten_rahmen(apdu):
    frage = apdu.punkt_anfrage(0, 2, 70, 0)
    assert frage == bytes.fromhex("0E0006210402C60040")
    nutz = apdu.ebus_nutzdaten(bytes.fromhex("0E0006210A46010428E8FD000005AA"), frage)
    satz = apdu.ebus_satz("/1/15/0/2/70/0", nutz)
    assert (satz["groupNr"], satz["memberNr"]) == (2, 70)
    assert (satz["typeId"], satz["unitId"], satz["writeProt"]) == (4, 20, False)
    assert satz["value"] == "02.03.2019"
    assert (satz["minValue"], satz["maxValue"]) == ("01.01.1900", "17.12.2077")
    assert "step" not in satz


# --- Kessel: Wert, Leermarke, zu kurze Antwort --------------------------------------------------


@pytest.mark.parametrize(
    ("klasse", "gnmn", "roh", "wert", "leer", "kurz"),
    [
        ("1403", "0/7", "1A9F", "68.15", "7FFF", "1A"),
        ("1403", "1/7", "FE0C", "-5.0", "7FFF", ""),
        ("1403", "0/11", "0C1C", "36.0", "FFFF", "0C"),
        ("1403", "0/11", "0A64", "-8.0", "7FFF", "0A"),
        ("1403", "0/9", "47", "36", "FF", ""),
        ("1409", "0/42", "F63C", "-12.5", "7FFF", "F6"),
        ("1403", "2/81", "1234", "4660", "FFFF", "12"),
        ("1403", "14/22", "01C2", "45.0", "FFFF", "01"),
        ("1409", "23/98", "FFF1", "-1.5", "7FFF", "FF"),
        ("1403", "23/103", "04D2", "12.34", "FFFF", "04"),
        ("1403", "9/75", "03", "3", "FF", ""),
        ("1409", "43/100", "0000007B", "12", "0000FFFF", "00"),
        ("1403", "12/38", "42574520313532002020", "BWE 152", "0000", ""),
        ("1403", "14/10", "0615", "06:21", "7FFF", "06"),
        ("1403", "14/10", "173B", "23:59", "183B", ""),
        ("1403", "2/70", "07E30302112233", "02.03.2019", "FFFF0000000000", "07E3"),
        ("1403", "2/72", "07E30302112233", "17:34", "FFFF0000000000", "07E3"),
        ("1403", "4/92", "03160000", "3.22", None, "03"),
        ("1409", "20/109", "1001", "1001", None, "10"),
    ],
)  # fmt: skip
def test_kesselwert(apdu, klasse, gnmn, roh, wert, leer, kurz):
    satz = _wert(apdu, klasse, gnmn, roh)
    assert satz["value"] == wert
    for keiner in (leer, kurz):
        if keiner is not None:
            assert _wert(apdu, klasse, gnmn, keiner)["value"] in ("-", "-.-")


def test_wert_mit_grenzen_nennt_sie_selbst(apdu):
    satz = _wert(apdu, "1403", "12/98", "044C03B604E2")
    assert (satz["value"], satz["minValue"], satz["maxValue"]) == ("1100", "950", "1250")
    satz = _wert(apdu, "1403", "12/104", "FDFB05")
    assert (satz["value"], satz["minValue"], satz["maxValue"]) == ("-3", "-5", "5")
    satz = _wert(apdu, "1403", "12/104", "7F")
    assert (satz["value"], satz["minValue"], satz["maxValue"]) == ("-", "-5", "5")


def test_alarmcode_ohne_stoerung_ist_leer(apdu):
    assert _wert(apdu, "1403", "2/0", "FFFF")["value"] == "-"
    assert _wert(apdu, "1403", "2/0", "0123")["value"] == "291"


@pytest.mark.parametrize(
    ("klasse", "code", "phase"),
    [("1403", "0220", 4), ("1403", "0427", 8), ("1403", "0999", 255), ("1409", "0000", 9),
     ("1409", "0241", 13), ("1409", "0341", 15), ("1409", "0430", 8), ("1203", "0220", 17)],
)  # fmt: skip
def test_betriebsphase(apdu, klasse, code, phase):
    assert _wert(apdu, klasse, "2/1", code)["value"] == str(phase)


@KESSEL
def test_jede_phase_steht_in_der_auswahl_der_anlage(apdu, anlage, node, klasse):
    daten = json.loads((DATEN / f"{anlage}.json").read_text("utf-8"))
    punkte = daten["funktionen"][f"/1/{node}/0"]["datapoints"]
    erlaubt = json.loads(punkte[f"/1/{node}/0/2/1/0"]["enum"])
    art = {"1403": "pellet", "1409": "holz"}[klasse]
    assert {int(p) for p in apdu.PHASEN[art].values()} <= set(erlaubt)


@pytest.mark.parametrize(
    ("dap2", "dap3", "art"),
    [("0000", "0000", 0), ("0100", "0000", 1), ("1006", "0000", 2), ("1011", "0000", 3), ("1011", "0510", 4),
     ("1011", "0320", 5), ("1020", "0000", 5), ("2011", "0000", 6), ("2011", "0510", 7), ("2011", "0320", 8),
     ("3000", "0000", 9), ("4021", "0010", 10), ("9000", "0000", 11), ("5000", "0000", 255)],
)  # fmt: skip
def test_betriebsart(apdu, dap2, dap3, art):
    assert _wert(apdu, "1403", "2/59", dap2, dap3)["value"] == str(art)


def test_aktortest_beide_richtungen_und_drehzahl(apdu):
    assert _wert(apdu, "1409", "39/4", "4023", "0010")["value"] == "1"
    assert _wert(apdu, "1409", "39/4", "4022", "0010")["value"] == "-1"
    assert _wert(apdu, "1409", "39/4", "4023", "0011")["value"] == "0"
    assert _wert(apdu, "1409", "39/4", "40", "0010")["value"] == "-"
    drehzahl = apdu.dap_punkt("1409", "39/23")
    assert _wert(apdu, "1409", "39/23", "402B", "0010", "05DC")["value"] == "1500"
    assert _wert(apdu, "1409", "39/23", "4020", "0010", "05DC")["value"] == "0"
    # Die Drehzahl kostet nur dann eine Anfrage, wenn der Test läuft.
    laeuft, steht = {2: b"\x40\x2b", 3: b"\x00\x10"}, {2: b"\x00\x00", 3: b"\x00\x00"}
    assert apdu.dap_quellen(drehzahl, {}) == (2, 3)
    assert apdu.dap_quellen(drehzahl, laeuft) == (33,)
    assert apdu.dap_quellen(drehzahl, steht) == ()


def test_betriebszustand_als_hextext(apdu):
    satz = _wert(apdu, "1403", "20/108", "1011", "0ab0")
    assert (satz["value"], satz["typeId"], satz["subtypeId"]) == ("10110AB0", 29, 15)


def test_fehlt_und_fremde_antwort(apdu):
    with pytest.raises(apdu.NichtVorhanden):
        apdu.dap_nutzdaten(bytes.fromhex("0B0463"), 99)
    with pytest.raises(apdu.LonFehler, match="another"):
        apdu.dap_nutzdaten(bytes.fromhex("0B010BC8"), 10)
    with pytest.raises(apdu.LonFehler, match="another"):
        apdu.dap_nutzdaten(bytes.fromhex("0B0405"), 4)
    frage = apdu.punkt_anfrage(7, 63, 127, 0)
    with pytest.raises(apdu.NichtVorhanden):
        apdu.ebus_nutzdaten(bytes.fromhex("0E0706210AFF1F0000000000000000"), frage)
    with pytest.raises(apdu.LonFehler, match="another"):
        apdu.ebus_nutzdaten(bytes.fromhex("0E0806210AFF1F0000000000000000"), frage)
    with pytest.raises(apdu.LonFehler, match="truncated"):
        apdu.ebus_nutzdaten(bytes.fromhex("0E0706210A46"), frage)


# --- Module: je Typ ein Wert und eine Leermarke ------------------------------------------------


def _kopf(
    gn: int, mn: int, typ: int, einheit: int, schritt: int = 0, schutz: bool = False
) -> bytes:
    return bytes(
        (
            mn | (gn & 1) << 7,
            gn >> 1 | schutz << 7,
            typ | (schritt & 3) << 6,
            schritt >> 2 | einheit << 1,
        )
    )


@pytest.mark.parametrize(
    ("typ", "einheit", "roh", "leer", "werte"),
    [
        (0, 4, struct.pack("<BxBxBx", 100, 5, 42), struct.pack("<BxBxBx", 100, 5, 255), ("42", "5", "100")),
        (1, 4, struct.pack("<bxbxbx", 100, -100, -7), struct.pack("<bxbxbx", 1, 0, -128), ("-7", "-100", "100")),
        (3, 4, struct.pack("<hhh", 100, -100, -70), struct.pack("<hhh", 1, 0, -32768), ("-70", "-100", "100")),
        (4, 6, struct.pack("<HHH", 400, 0, 40000), struct.pack("<HHH", 1, 0, 65535), ("40000", "0", "400")),
        (4, 21, struct.pack("<HHH", 1439, 0, 381), struct.pack("<HHH", 1439, 0, 65535), ("06:21", "00:00", "23:59")),
        (13, 1, struct.pack("<hhh", 900, -300, -55), struct.pack("<hhh", 1, 0, -32768), ("-5.5", "-30.0", "90.0")),
        (14, 1, struct.pack("<hhh", 9550, -1050, 6815), struct.pack("<hhh", 1, 0, -32768), ("68.15", "-10.50", "95.50")),
        (15, 45, struct.pack("<HHH", 185, 95, 40000), None, ("4000.0", "9.5", "18.5")),
        (16, 46, struct.pack("<HHH", 65534, 0, 1234), None, ("12.34", "0.00", "655.34")),
    ],
)  # fmt: skip
def test_modulwert(apdu, typ, einheit, roh, leer, werte):
    oid = "/1/15/0/33/20/0"
    satz = apdu.ebus_satz(oid, _kopf(33, 20, typ, einheit, 1, schutz=True) + roh)
    assert (satz["value"], satz["minValue"], satz["maxValue"]) == werte
    assert (satz["typeId"], satz["stepId"], satz["writeProt"]) == (typ, 1, True)
    assert (satz["groupNr"], satz["memberNr"]) == (33, 20)
    if leer is not None:
        assert apdu.ebus_satz(oid, _kopf(33, 20, typ, einheit) + leer)["value"] in ("-", "-.-")
    assert apdu.ebus_satz(oid, _kopf(33, 20, typ, einheit) + roh[:3])["value"] in ("-", "-.-")


@pytest.mark.parametrize(
    ("typ", "schritt", "text"),
    [(13, 0, "0.1"), (13, 1, "0.5"), (13, 2, "1.0"), (13, 3, "10.0"), (14, 0, "0.01"), (4, 0, "1"),
     (4, 2, "10"), (3, 3, "100"), (13, 5, "1.5")],
)  # fmt: skip
def test_schrittweite(apdu, typ, schritt, text):
    satz = apdu.ebus_satz("/1/15/0/3/4/0", _kopf(3, 4, typ, 0, schritt) + bytes(6))
    assert (satz["stepId"], satz["step"]) == (schritt, text)
    assert "unit" not in satz


def test_auswahl_aus_bitfeld_und_einzeln(apdu):
    maske = (0b101111).to_bytes(4, "little")
    satz = apdu.ebus_satz("/1/15/0/3/50/0", _kopf(3, 50, 9, 0) + maske + b"\x03\x00")
    assert (satz["enum"], satz["value"]) == ("[0,1,2,3,5]", "3")
    assert "minValue" not in satz
    satz = apdu.ebus_satz("/1/15/0/3/50/0", _kopf(3, 50, 9, 0) + maske + b"\xff\x00")
    assert satz["value"] == "-"
    satz = apdu.ebus_satz("/1/15/0/3/50/0", _kopf(3, 50, 10, 0) + b"\x01\x04\x09\xff\x04\x00")
    assert (satz["enum"], satz["value"]) == ("[1,4,9]", "4")


def test_vier_byte_kommen_aus_der_wertantwort(apdu):
    kopf = _kopf(43, 100, 5, 9) + bytes(6)
    satz = apdu.ebus_satz("/1/15/0/43/100/0", kopf, struct.pack("<iii", -70000, 9999999, 0))
    assert (satz["value"], satz["minValue"], satz["maxValue"]) == ("-70000", "0", "9999999")
    for wert in (struct.pack("<iii", -(2**31), 1, 0), b"\x01", None):
        assert apdu.ebus_satz("/1/15/0/43/100/0", kopf, wert)["value"] == "-"
    kopf = _kopf(43, 100, 7, 9) + bytes(6)
    satz = apdu.ebus_satz("/1/15/0/43/100/0", kopf, struct.pack("<fff", 1.5, 2, 0))
    assert satz["value"] == "1.500"


def test_zahlen_weit_ausserhalb_ergeben_keinen_wert(apdu):
    from decimal import Decimal

    assert apdu._als_text(Decimal("3.4e38"), 7, 0) == "-.-"
    assert apdu._als_text(Decimal("NaN"), 13, 1) == "-.-"
    assert apdu._als_text(4_000_000_000, 6, apdu.DATUM) == "-"


@pytest.mark.parametrize(
    ("klasse", "gnmn", "nummer"),
    [
        ("1403", "0/7", 4), ("1403", "2/0", 5), ("1403", "0/9", 10), ("1403", "0/11", 9),
        ("1403", "2/81", 11), ("1403", "2/70", 12), ("1409", "0/15", 30), ("1409", "0/16", 31),
        ("1409", "0/17", 80), ("1409", "23/87", 81),
    ],
)  # fmt: skip
def test_nummer_je_datenpunkt(apdu, klasse, gnmn, nummer):
    """Unabhängig von der Nachbildung, die dieselbe Tabelle liest."""
    punkt = apdu.dap_punkt(klasse, gnmn)
    assert nummer in apdu.dap_quellen(punkt, {})


def test_strukturen(apdu):
    satz = apdu.ebus_satz("/1/15/0/4/5/0", _kopf(4, 5, 30, 0) + b"\x09\x00")
    assert (satz["typeId"], satz["subtypeId"]) == (30, 9)
    assert "value" not in satz
    assert [apdu.strukturbloecke(s) for s in (9, 10, 14, 99)] == [2, 1, 10, 0]
    assert apdu.text_aus("Heizkörper\0\0xx".encode()) == "Heizkörper"
    alt = "Heizkörper\0".encode("cp1252")
    assert apdu.text_aus(alt, lambda roh: roh.decode("cp1252")) == "Heizkörper"
    assert apdu.funktionen_aus(bytes((14, 0x80 | 14, 0x7F, 0xFF))) == [
        {"fctId": 0, "fctType": 14, "lock": False},
        {"fctId": 1, "fctType": 14, "lock": True},
    ]


def test_zeitprogramm(apdu):
    woche = bytes((0b11111000, 24, 42, 90, 32, *(96, 0) * 4))
    ende = bytes((0b00000110, 33, 1, *(96, 0) * 5))
    leer = bytes((0, *(96, 0) * 6))
    assert apdu.zeitprogramm_aus(woche + ende + leer * 5) == [
        {
            "switchPoints": [{"time": "06:00", "value": 21}, {"time": "22:30", "value": 16}],
            "weekdays": ["Mo", "Tu", "We", "Th", "Fr"],
        },
        {"switchPoints": [{"time": "08:15", "value": 0.5}], "weekdays": ["Sa", "Su"]},
    ]
    voreinstellung = apdu.zeitprogramm_aus(leer * 7)
    assert voreinstellung[0]["switchPoints"] == [{"time": "00:00", "value": 10}]
    assert len(voreinstellung[0]["weekdays"]) == 7
    with pytest.raises(apdu.LonFehler):
        apdu.zeitprogramm_aus(woche)


# --- Tabelle und Leseschutz --------------------------------------------------------------------


@KESSEL
def test_die_tabelle_kennt_jeden_kesselpunkt_der_anlage(apdu, anlage, node, klasse):
    """Dieselben Ebenen und dieselben Metadaten wie über REST."""
    daten = json.loads((DATEN / f"{anlage}.json").read_text("utf-8"))
    funktion = daten["funktionen"][f"/1/{node}/0"]
    je_ebene: dict[int, set[str]] = {}
    for oid, soll in funktion["datapoints"].items():
        gnmn = "/".join(oid.split("/")[4:6])
        je_ebene.setdefault(int(soll["_menu"]), set()).add(gnmn)
        punkt = apdu.dap_punkt(klasse, gnmn)
        gelesen = dict.fromkeys((*punkt.quellen, punkt.drehzahl), b"")
        ist = apdu.dap_satz(oid, klasse, punkt, gelesen)
        assert {f: ist.get(f) for f in FELDER} == {f: soll.get(f) for f in FELDER}, oid
    ebenen = {e: set(p) for e, p in apdu.dap_ebenen(klasse).items()}
    # Diese Ebene sammelt, was die Steuerung nicht nennt.
    assert ebenen.pop(160)
    # Ein Punkt kann in zwei Ebenen stehen; die Testanlage nennt nur eine davon.
    assert all(punkte <= ebenen[e] for e, punkte in je_ebene.items())
    assert {str(e): len(p) for e, p in ebenen.items()} == funktion["menus"]


def test_jede_klasse_ist_lesbar(apdu):
    for klasse in ("1403", "1404", "1407", "140a", "140b", "140c", "1409", "1203"):
        assert apdu.ist_dap_klasse(klasse)
        for punkte in apdu.dap_ebenen(klasse).values():
            for gnmn in punkte:
                punkt = apdu.dap_punkt(klasse, gnmn)
                gelesen = dict.fromkeys((*punkt.quellen, punkt.drehzahl), bytes(10))
                assert "value" in apdu.dap_satz(f"/1/60/0/{gnmn}/0", klasse, punkt, gelesen)
    assert not apdu.ist_dap_klasse("1415")
    assert not apdu.ist_dap_klasse(None)
    assert apdu.dap_punkt("1403", "3/50") is None


def test_es_entstehen_nur_leseanfragen(apdu):
    anfragen = [apdu.dap_anfrage(n) for n in range(256)]
    anfragen += [apdu.ebenen_anfrage(300, b, 31) for b in apdu.EBENENBEREICHE]
    anfragen += [apdu.eintrag_anfrage(1, 159, 127, 31), apdu.punkt_anfrage(2, 63, 127, 31, 31)]
    anfragen += [apdu.wert_anfrage(3, 63, 127, 31, 31, b) for b in range(10)]
    assert all(apdu.nur_lesend(a) for a in anfragen)
    assert {(a[0], a[1]) for a in anfragen if a[0] == 0x0B} == {(0x0B, 0x02)}
    assert {(a[0], a[2], a[3]) for a in anfragen if a[0] == 0x0E} == {
        (0x0E, 6, b) for b in (0x20, 0x21, 0x22)
    }


@pytest.mark.parametrize(
    "rahmen",
    ["", "0B", "0B010A", "0B010AC8", "0B0302", "0B020AC8", "0E0006230402C60040", "0E0006210602C600400000",
     "0E0007210402C60040", "0E0006", "6201", "0C00", "0E0006210402C600"],
)  # fmt: skip
def test_alles_andere_ist_keine_leseanfrage(apdu, rahmen):
    assert not apdu.nur_lesend(bytes.fromhex(rahmen))


def test_index_und_block_in_der_anfrage(apdu):
    frage = apdu.wert_anfrage(9, 4, 5, 3, 17, 2)
    assert frage == bytes((0x0E, 9, 6, 0x22, 4, 4, 0x85, 0x12, 1 << 6 | 3 << 1 | 1))
    assert apdu.eintrag_anfrage(9, 104, 2, 3)[5:] == bytes((104, 0x82, 0, 3 << 1))
    assert apdu.ebenen(bytes((1, 0, 0, 2, 0, 0, 0, 9)), 12) == {96: 1, 99: 2, 103: 9}


def test_die_hoechste_zahl_ist_als_grenze_ein_wert(apdu):
    """65535 heißt als Messwert „leer“, als obere Grenze nennt die Steuerung die Zahl."""
    satz = apdu.ebus_satz("/1/60/0/42/15/0", _kopf(42, 15, 4, 0) + bytes.fromhex("FFFF0000FFFF"))
    assert (satz["value"], satz["minValue"], satz["maxValue"]) == ("-", "0", "65535")
