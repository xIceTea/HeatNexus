"""Jede bekannte Anlage durch Erkennung, Metadaten und ersten Abruf.

Die Testanlagen in `daten/anlagen/` stammen von PuroWIN, UML, BioWIN älterer und neuerer
Firmware, BioWIN Hybrid, InfoWIN Touch v2 und Plus, DuoWIN, LogWIN mit Puffermodul und den
Herstellerlisten für Baureihen ohne Abzug; Gas-/Ölkessel, Solar ES und IO5500 sind konstruiert.
Geprüft werden Regeln je Anlage und ihr Vertrag.
"""

from __future__ import annotations

import json
import re

import pytest

from .anlagenkatalog import SOLL, UMFAENGE, anlagen, erkennen, soll, vertrag
from .conftest import requires_ha

pytestmark = requires_ha()

FAELLE = [(a, u) for a in anlagen() for u in UMFAENGE]
_ERGEBNISSE: dict[tuple[str, str], dict] = {}


async def _lauf(anlage: str, umfang: str) -> dict:
    """Einmal je Anlage und Umfang: Erkennung, Vollabzug, erster Abruf."""
    if (anlage, umfang) in _ERGEBNISSE:
        return _ERGEBNISSE[(anlage, umfang)]
    client, spiel, daten = await erkennen(anlage, umfang)
    ergebnis = {
        "devices": json.loads(json.dumps(client.devices, default=str)),
        "daten": daten,
        "spiel": spiel,
        "poll": set(client.poll_oids),
        "klasse": {oid: client.abrufklasse(oid) for oid in client.poll_oids},
    }
    _ERGEBNISSE[(anlage, umfang)] = ergebnis
    return ergebnis


def _zulaessig(meta: dict | None) -> list[int]:
    roh = (meta or {}).get("enum")
    if isinstance(roh, str):
        try:
            roh = json.loads(roh)
        except ValueError:
            return []
    return [int(w) for w in roh] if isinstance(roh, list) else []


def _mit_oid(devices):
    return [d for d in devices if d.get("oid")]


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_die_anlage_wird_erkannt(anlage, umfang):
    erg = await _lauf(anlage, umfang)
    assert erg["devices"], "keine einzige Beschreibung"
    freigegeben = {
        f"/1/{k['nodeId']}/{f['fctId']}"
        for k in erg["spiel"].daten["struktur"]
        for f in k.get("functions") or []
        if not f.get("lock")
        and f.get("fctType", -1) >= 0
        and erg["spiel"].funktionen.get(f"/1/{k['nodeId']}/{f['fctId']}", {}).get("datapoints")
    }
    mit_beschreibung = {d.get("prefix") for d in erg["devices"]} | {
        "/".join(d["oid"].split("/")[:4]) for d in _mit_oid(erg["devices"])
    }
    assert freigegeben <= mit_beschreibung, sorted(freigegeben - mit_beschreibung)


def test_jede_anlage_hat_einen_vertrag():
    assert anlagen() == sorted(p.stem for p in SOLL.glob("*.json"))


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_die_anlage_erfuellt_ihren_vertrag(anlage, umfang):
    """Kennung, Plattform, ab Werk an und Wert wie an der Anlage mit echten Werten."""
    erg = await _lauf(anlage, umfang)
    ist, erwartet = vertrag(erg["devices"], erg["daten"]), soll(anlage)[umfang]
    abweichung = [f"fehlt {k}: {erwartet[k]}" for k in sorted(erwartet.keys() - ist.keys())]
    abweichung += [f"neu {k}: {ist[k]}" for k in sorted(ist.keys() - erwartet.keys())]
    abweichung += [
        f"anders {k}: {erwartet[k]} -> {ist[k]}"
        for k in sorted(erwartet.keys() & ist.keys())
        if erwartet[k] != ist[k]
    ]
    assert not abweichung, "\n".join(abweichung)


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_kennungen_sind_eindeutig_und_haengen_an_der_seriennummer(anlage, umfang):
    erg = await _lauf(anlage, umfang)
    kennungen = [d["id"] for d in erg["devices"]]
    doppelt = sorted({k for k in kennungen if kennungen.count(k) > 1})
    assert not doppelt, doppelt
    assert all(re.match(r"^KAT\d\dN\d{3}-", k) for k in kennungen), [
        k for k in kennungen if not re.match(r"^KAT\d\dN\d{3}-", k)
    ][:5]


# Werte, die die Anlage meldet, für die aber auch die Texttabellen von Windhager
# keinen Eintrag führen – je (fctType, Adresse). Zur Laufzeit erscheinen sie
# neutral als „Wert 2“ bzw. „Unbekannt (8)“.
BEKANNTE_LUECKEN: dict[tuple[int, str], frozenset[int]] = {
    (7, "50/7"): frozenset({8, 9}),  # AeroWIN Betriebsart
    (26, "50/7"): frozenset({8, 9}),  # Hybridmanager Betriebsart
    (7, "50/96"): frozenset({2}),  # AeroWIN Kühlen
}


def _bekannte_luecke(d: dict) -> frozenset[int]:
    gnmn = "/".join(d["oid"].split("/")[4:6])
    return BEKANNTE_LUECKEN.get((d.get("fct_type"), gnmn), frozenset())


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_jeder_gemeldete_auswahlwert_hat_einen_text(anlage, umfang):
    from custom_components.heatnexus.helpers import enum_texte

    erg = await _lauf(anlage, umfang)
    fehlend = []
    for d in erg["devices"]:
        if d.get("type") not in ("select", "enum_sensor") or not d.get("allowed"):
            continue
        texte = enum_texte(d)
        if not texte:
            continue
        # Eine Anzeige meldet oft einen Wertebereich; über dem höchsten Eintrag liegt Reserve.
        grenze = max(texte) if d["type"] == "enum_sensor" else max(d["allowed"])
        fehlend += [
            f"{d['oid']} {d['name']}: {w}"
            for w in d["allowed"]
            if w not in texte and w <= grenze and w not in _bekannte_luecke(d)
        ]
    assert not fehlend, fehlend


# Auswahlen, deren Texte schon die Herstellerdatei leer führt – je (fctType, Adresse).
OHNE_TEXTE: frozenset[tuple[int, str]] = frozenset({(27, "59/98")})


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_auswahltexte_sind_eindeutig(anlage, umfang):
    from custom_components.heatnexus.helpers import enum_texte

    erg = await _lauf(anlage, umfang)
    doppelt = []
    for d in erg["devices"]:
        if d.get("type") != "select":
            continue
        if (d.get("fct_type"), "/".join(d["oid"].split("/")[4:6])) in OHNE_TEXTE:
            continue
        texte = enum_texte(d)
        werte = d.get("allowed") or sorted(texte)
        namen = [texte.get(w) for w in werte if w in texte]
        doppelt += [f"{d['oid']} {d['name']}: {n}" for n in set(namen) if namen.count(n) > 1]
    assert not doppelt, doppelt


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_geschriebene_werte_bietet_das_geraet_an(anlage, umfang):
    erg = await _lauf(anlage, umfang)
    falsch = []
    for d in _mit_oid(erg["devices"]):
        erlaubt = _zulaessig(erg["spiel"].metadaten(d["oid"]))
        if not erlaubt:
            continue
        if d.get("type") == "switch":
            werte = [d.get("ein_wert") or "1", d.get("aus_wert") or "0"]
        elif d.get("type") == "button" and d.get("press_value") is not None:
            werte = [d["press_value"]]
        else:
            continue
        falsch += [f"{d['oid']} {d['name']}: {w}" for w in werte if int(w) not in erlaubt]
    assert not falsch, falsch


# Werte, die die Steuerung meldet, aber nicht zur Wahl anbietet – je (fctType, Adresse).
# Die Auswahl zeigt dort keinen Zustand; den Wert führt sie im Attribut `rohwert`.
AUSSERHALB_DER_AUSWAHL: dict[tuple[int, str], frozenset[int]] = {
    (7, "50/5"): frozenset({0}),  # AeroWIN Betriebswahl
    (9, "39/100"): frozenset({0}),  # BioWIN Wartung
    (10, "9/75"): frozenset({19}),  # LogWIN Betriebswahl
    (10, "43/106"): frozenset({2}),  # LogWIN Volumenstromsensor
    (27, "43/106"): frozenset({2}),  # AeroWIN DELUXE Volumenstromsensor
    (14, "4/13"): frozenset({0}),  # Heizkreis Außentemperatur
    (26, "50/5"): frozenset({0}),  # Hybrid-Manager Betriebswahl
}


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_eine_auswahl_kann_ihren_aktuellen_wert_zeigen(anlage, umfang):
    # Ein Wert außerhalb der angebotenen Liste ließe die Auswahl ohne Zustand.
    erg = await _lauf(anlage, umfang)
    falsch = []
    for d in _mit_oid(erg["devices"]):
        if d.get("type") != "select" or not d.get("allowed"):
            continue
        roh = (erg["spiel"].metadaten(d["oid"]) or {}).get("value")
        try:
            wert = int(float(roh))
        except (TypeError, ValueError):
            continue
        gnmn = "/".join(d["oid"].split("/")[4:6])
        if wert in AUSSERHALB_DER_AUSWAHL.get((d.get("fct_type"), gnmn), ()):
            continue
        if wert not in d["allowed"]:
            falsch.append(f"{d['oid']} {d['name']}: {wert} nicht in {d['allowed']}")
    assert not falsch, falsch


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_zahlenfelder_haben_gueltige_grenzen(anlage, umfang):
    erg = await _lauf(anlage, umfang)
    falsch = []
    for d in erg["devices"]:
        if d.get("type") != "number":
            continue
        lo, hi, step = d.get("min"), d.get("max"), d.get("step")
        if lo is not None and hi is not None and float(lo) >= float(hi):
            falsch.append(f"{d['oid']} {d['name']}: {lo}..{hi}")
        if step is not None and float(step) <= 0:
            falsch.append(f"{d['oid']} {d['name']}: Schritt {step}")
    assert not falsch, falsch


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_keine_beschreibung_fuer_fehlende_datenpunkte(anlage, umfang):
    erg = await _lauf(anlage, umfang)
    spiel = erg["spiel"]
    fehlend = [
        f"{d['oid']} {d['name']}"
        for d in _mit_oid(erg["devices"])
        if d.get("type") != "time_program"
        and spiel.metadaten(d["oid"]) is None
        and d["oid"] not in spiel.daten["objekte"]
    ]
    assert not fehlend, fehlend


# Adressen, deren Herstellername an derselben Funktion doppelt vorkommt und
# die deshalb einen eigenen Namen tragen.
EIGENE_NAMEN = ("3/50", "4/14", "5/64", "5/65", "58/48", "58/49", "63/2", "58/52", "59/18")
EIGENE_NAMEN_KESSEL = ("12/38", "39/61", "43/103")


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_doppelte_herstellernamen_tragen_keine_adresse(anlage, umfang):
    erg = await _lauf(anlage, umfang)
    mit_adresse = sorted(
        d["name"]
        for d in _mit_oid(erg["devices"])
        if re.search(r"\((\d+/\d+)\)$", d.get("name") or "")
        and re.search(r"\((\d+/\d+)\)$", d["name"]).group(1) in EIGENE_NAMEN + EIGENE_NAMEN_KESSEL
    )
    assert not mit_adresse, mit_adresse


async def test_nur_die_gezaehlte_brennstoffmenge_bekommt_tageswerte():
    """Restmengen, Grenzen und Sollwerte in kg sind keine Zähler."""
    erg = await _lauf("biowin-1415-puffer", "alles")
    kilogramm = {
        "/".join(d["oid"].split("/")[4:6])
        for d in erg["devices"]
        if d.get("type") in ("zaehler_heute", "zaehler_start") and d.get("unit") == "kg"
    }
    assert kilogramm == {"43/16"}


async def test_benannte_werksebene_der_biowin_2_wird_nicht_schneller_gelesen(monkeypatch):
    """Takt und Bedienung hängen teils am Namen; der Name darf keine Anfragen hinzufügen."""
    from custom_components.heatnexus import geraete

    async def lage() -> dict[str, tuple]:
        client, _, _ = await erkennen("biowin-1415-puffer", "alles")
        rang = client._KLASSEN_RANG
        return {
            d["id"]: (
                d["type"],
                d["oid"],
                d["name"],
                rang[client._klasse_im_profil(d, "schongang")],
            )
            for d in _mit_oid(client.devices)
        }

    benannt = await lage()
    monkeypatch.setitem(geraete.NAMEN, 9, {})
    ohne = await lage()
    # Ein Name kann einen Zähler erst erkennbar machen; dessen Tageswerte kosten keine Anfrage.
    assert ohne.keys() <= benannt.keys()
    assert {benannt[i][0] for i in benannt.keys() - ohne.keys()} <= {
        "zaehler_heute",
        "zaehler_start",
    }
    neu = [i for i in ohne if ohne[i][2].startswith("Datenpunkt ") and ohne[i][2] != benannt[i][2]]
    assert "Solltemperatur Kesselregler" in {benannt[i][2] for i in neu}
    for i in neu:
        assert benannt[i][:2] == ohne[i][:2]
        assert benannt[i][3] >= ohne[i][3], benannt[i]


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_der_abruf_fragt_nur_bekannte_adressen(anlage, umfang):
    erg = await _lauf(anlage, umfang)
    bekannt = {d["oid"] for d in _mit_oid(erg["devices"])}
    fremd = sorted(o for o in erg["poll"] if o not in bekannt and "/0/" not in o[-4:])
    assert erg["daten"]["devices"]
    assert isinstance(erg["daten"]["oids"], dict)
    assert not [o for o in fremd if erg["spiel"].metadaten(o) is None], fremd[:10]


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
async def test_der_kesselschalter_liest_die_betriebsart_im_abruf(umfang):
    """Der Zustand des PuroWIN steht in `2/59`; die Betriebswahl `9/75` meldet dort „-“."""
    erg = await _lauf("purowin-uml-puffer", umfang)
    (schalter,) = [d for d in erg["devices"] if str(d.get("id")).endswith("-9-75-0-ein_aus")]
    assert schalter["zustand_oid"] == schalter["oid"].replace("/9/75/0", "/2/59/0")
    assert schalter["zustand_oid"] in erg["poll"]
    assert erg["daten"]["oids"].get(schalter["zustand_oid"]) is not None


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
async def test_die_e_heizung_der_aerowin_deluxe_zaehlt_nur_ihren_lauf(umfang):
    """`56/6` ist die Phase der E-Heizung; sie läuft nur bei 4 und ersetzt keine Wärmepumpenzähler."""
    erg = await _lauf("aerowin-deluxe", umfang)
    eheizung = {
        d["id"].rsplit("-", 1)[-1] if d["id"].endswith("-heute") else "zyklus": d
        for d in erg["devices"]
        if str(d.get("oid")).endswith("/56/6/0") and d.get("laufphasen")
    }
    assert {k: (d["name"], d["laufphasen"]) for k, d in eheizung.items()} == {
        "zyklus": ("Laufzeit E-Heizung Zyklus", [4]),
        "heute": ("Laufzeit E-Heizung heute", [4]),
    }
    abgeleitet = {
        (d["oid"].split("/", 4)[-1], d["type"])
        for d in erg["devices"]
        if d.get("type") in ("zaehler_heute", "zaehler_start")
    }
    assert {("52/50/0", "zaehler_heute"), ("52/54/0", "zaehler_heute")} <= abgeleitet


async def test_die_betriebswahl_der_waermepumpe_bietet_keinen_aktorentest_an():
    """`50/5` Betriebswahl = 10 ist der Aktorentest; der Touch bietet ihn dort nicht an."""
    erg = await _lauf("biowin-hybrid", "betreiber")
    auswahl = {
        d["fct_type"]: d.get("allowed")
        for d in erg["devices"]
        if str(d.get("oid")).endswith("/50/5/0") and d.get("type") == "select"
    }
    assert auswahl == {7: [1, 2, 5], 26: [1, 2, 3, 4, 7]}


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
async def test_die_aerowin_deluxe_meldet_den_lauf_der_e_heizung(umfang):
    """Wie am Touch: Die E-Heizung läuft bei `56/6` Betriebsphase E-Heizung = 4."""
    erg = await _lauf("aerowin-deluxe", umfang)
    (laeuft,) = [d for d in erg["devices"] if str(d.get("id")).endswith("-56-6-0-e_heizung_laeuft")]
    assert (laeuft["type"], laeuft["name"], list(laeuft["an_bei"])) == (
        "binary_sensor",
        "E-Heizung",
        [4],
    )


async def test_die_anlagenkonfiguration_traegt_texte_nur_an_der_aerowin_deluxe():
    """`59/7` Anlagenkonfiguration: 10 bis 15 sind Wärmepumpen-Schemata; an BioWIN und LogWIN gilt anderes."""
    from custom_components.heatnexus.helpers import enum_texte

    def texte(erg: dict) -> dict[str, dict]:
        return {
            d["oid"]: enum_texte(d) for d in erg["devices"] if str(d.get("oid")).endswith("/59/7/0")
        }

    (aerowin,) = texte(await _lauf("aerowin-deluxe", "alles")).values()
    assert aerowin[10] == "WP" and aerowin[15] == "WP + Kälte-Puffer + Wärme-Puffer + Auto"
    assert aerowin[16] == "WP + Wärme-Puffer + Manuell"
    assert not any(aerowin[wert].isdigit() for wert in range(10, 22))
    for tabelle in texte(await _lauf("duowin", "alles")).values():
        assert "WP" not in tabelle.values()


async def test_die_anlagenkonfiguration_nennt_die_schemata_von_biowin_und_logwin():
    """`59/7`: Jeder Kessel trägt seine eigenen Texte; jeder Wert bleibt eindeutig wählbar."""
    from custom_components.heatnexus.helpers import enum_texte

    erg = await _lauf("duowin", "alles")
    tabellen = {
        d["fct_type"]: enum_texte(d)
        for d in erg["devices"]
        if str(d.get("oid")).endswith("/59/7/0")
    }
    assert set(tabellen) == {9, 10}
    assert tabellen[9][1] == "Auto + Puffer" and tabellen[10][1] == "Manuell + Puffer"
    assert tabellen[10][6] == "Manuell + Puffer + Auto"
    # Bei 6 hängt der Text am BioWIN vom zweiten Erzeuger ab.
    assert tabellen[9][6] == "6"
    for tabelle in tabellen.values():
        assert len(set(tabelle.values())) == len(tabelle)


async def test_das_zufuehrsystem_der_purowin_traegt_auswahltexte():
    """`39/59` heißt am Touch „Zuführsystem“; die Werte 0 bis 2 haben feste Zustandsschlüssel."""
    from custom_components.heatnexus.helpers import enum_texte

    erg = await _lauf("purowin-uml-puffer", "alles")
    (zufuehrung,) = [d for d in erg["devices"] if d.get("oid") == "/1/60/0/39/59/0"]
    assert zufuehrung["name"] == "Zuführsystem"
    assert zufuehrung["type"] == "enum_sensor"
    assert enum_texte(zufuehrung) == {
        0: "direktschnecke",
        1: "saugzufuehrung_hackgut",
        2: "saugzufuehrung_pellets",
    }


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
async def test_die_zaehler_der_waermepumpe_sind_anzeigen(umfang):
    """Zähler der AeroWIN sind Anzeigen, auch wenn die Steuerung sie ohne Schreibschutz meldet."""
    erg = await _lauf("biowin-hybrid", umfang)
    adressen = ("52/50", "52/51", "52/52", "52/53", "52/56", "52/59", "52/60", "52/61", "52/62")
    zaehler = [
        d
        for d in _mit_oid(erg["devices"])
        if d["oid"].startswith("/1/60/1/")
        and "/".join(d["oid"].split("/")[4:6]) in adressen
        and d["type"] in ("sensor", "number")
    ]
    assert len(zaehler) == len(adressen)
    falsch = [f"{d['oid']} {d['type']} {d.get('state_class')}" for d in zaehler]
    assert all(d["type"] == "sensor" for d in zaehler), falsch
    assert all(d.get("state_class") == "total_increasing" for d in zaehler), falsch
    # Die Tageswerte führt die Steuerung selbst; ein zweites „heute" daneben entfällt.
    assert not [d["name"] for d in erg["devices"] if (d.get("name") or "").endswith("heute heute")]


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
async def test_die_waermemengen_behalten_ihren_zuwachs_seit_start(umfang):
    """Die Laufzeit aus der Betriebsphase ersetzt nur Stundenzähler, keine Wärmemengen."""
    erg = await _lauf("biowin-hybrid", umfang)
    seit_start = {
        d["oid"].split("/1/60/1/")[-1].rsplit("/", 1)[0]
        for d in erg["devices"]
        if d.get("type") == "zaehler_start" and d["oid"].startswith("/1/60/1/")
    }
    assert {"52/59", "52/61"} <= seit_start
    assert not {"52/50", "52/52"} & seit_start


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
async def test_seit_start_zaehlt_ab_dem_passenden_start(umfang):
    """Heizen und Warmwasser zählen ab dem letzten Start, nicht ab dem letzten Kühlstart."""
    erg = await _lauf("biowin-hybrid", umfang)
    bezug = {
        d["oid"].split("/1/60/1/")[-1].rsplit("/", 1)[0]: d.get("ausloeser_oid")
        for d in erg["devices"]
        if d.get("type") == "zaehler_start" and d["oid"].startswith("/1/60/1/")
    }
    assert bezug == {"52/59": "/1/60/1/52/56/0", "52/61": "/1/60/1/52/56/0"}


@pytest.mark.parametrize(("anlage", "umfang"), FAELLE)
async def test_ein_messwert_zeigt_die_stellen_seiner_schrittweite(anlage, umfang):
    """Die Schrittweite der Anlage gilt auch für nur lesbare Werte; weniger Stellen gibt es nie."""
    from custom_components.heatnexus.helpers import nachkommastellen

    erg = await _lauf(anlage, umfang)
    zu_grob = []
    for d in erg["devices"]:
        if d.get("type") != "sensor" or not d.get("unit"):
            continue
        meta = erg["spiel"].metadaten(d.get("oid") or "") or {}
        stellen = nachkommastellen(meta.get("step"))
        if stellen and d.get("precision") is not None and d["precision"] < stellen:
            zu_grob.append((d["oid"], meta.get("step"), d["precision"]))
    assert not zu_grob, zu_grob[:10]


@pytest.mark.parametrize("umfang", sorted(UMFAENGE))
async def test_die_wirkleistung_der_aerowin_laeuft_schnell_mit_zwei_stellen(umfang):
    """`52/80` meldet Schritte von 0,01 kW und ändert sich laufend, obwohl ihr Name einen Zähler nennt."""
    erg = await _lauf("aerowin-deluxe", umfang)
    (leistung,) = [d for d in erg["devices"] if str(d.get("oid")).endswith("/52/80/0")]
    assert (leistung["device_class"], leistung["precision"]) == ("power", 2)
    assert erg["klasse"][leistung["oid"]] == "fast"
