"""Ebene auf Zeit an einer Testanlage mit InfoWIN Touch: Menüs lesen, schreiben, zurücklesen."""

from __future__ import annotations

import json

import pytest

from .anlagenkatalog import erkennen
from .conftest import requires_ha

pytestmark = requires_ha()

ANLAGE = "biowin-1415-touch2"
KESSEL = "/1/60/0"
HEIZKREIS = "/1/60/5"
HYSTERESE = f"{KESSEL}/9/21/0"  # Zahl -20 … 0 K, Schritt 1, Serviceebene
AUSWAHL = f"{KESSEL}/41/51/0"  # Auswahl [0, 1], Serviceebene
BETREIBER = f"{KESSEL}/14/80/0"  # Heizflächenreinigung Dauer, Zahl 0 … 10, Betreiberebene
WERK = f"{KESSEL}/40/92/0"  # Korrektur Menge Förderschnecke Kaminkehrer, Werksebene ohne Entität


@pytest.fixture(autouse=True)
def _ohne_wartezeit(monkeypatch):
    """Das Zurücklesen wartet vor jedem Lesen; im Test ohne Pause."""
    from custom_components.heatnexus.client import ebene_auf_zeit, transport

    monkeypatch.setattr(ebene_auf_zeit, "NACHFASS_INTERVALL", 0)
    monkeypatch.setattr(transport, "NACHFASS_INTERVALL", 0)


async def _sitzung(praefix: str = KESSEL, fct_type: int = 9):
    from custom_components.heatnexus.client.ebene_auf_zeit import Sitzung

    client, spiel, _ = await erkennen(ANLAGE, "betreiber")
    sitzung = Sitzung(client, praefix, fct_type)
    spiel.anfragen.clear()
    return client, spiel, sitzung


def _menueabrufe(spiel) -> list[str]:
    return [url for url, _ in spiel.anfragen if url.startswith(f"/api/1.0/lookup{KESSEL}/")]


def _put_nachbilden(client, spiel, antwort=(200, "")):
    """PUT an die Nachbildung; ein angenommener Wert steht danach in ihren Einzelantworten."""
    geschrieben: list[tuple[str, str]] = []

    async def _put(url, rumpf, oid):
        daten = json.loads(rumpf)
        geschrieben.append((daten["OID"], daten["value"]))
        if antwort[0] < 400:
            spiel.einzel[daten["OID"]][0]["value"] = daten["value"]
        return antwort

    client._put = _put
    return geschrieben


def _wert(sitzung, ebene: str, oid: str) -> dict:
    return next(w for b in sitzung.bereiche(ebene) for w in b["werte"] if w["oid"] == oid)


async def test_auffrischen_liest_je_menue_der_ebene_eine_anfrage(monkeypatch):
    from custom_components.heatnexus.client import ebene_auf_zeit

    _, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    menues = {n for n, m in sitzung._menues.items() if "service" in m.ebenen}
    assert menues and sitzung.anzahl("service") and sitzung.anzahl("oem")
    spiel.anfragen.clear()

    await sitzung.lesen("service")
    assert not spiel.anfragen, "jünger als die Auffrischung: keine Anfrage"

    monkeypatch.setattr(ebene_auf_zeit, "AUFFRISCHEN_S", 0)
    await sitzung.lesen("service")
    assert sorted(_menueabrufe(spiel)) == sorted(
        f"/api/1.0/lookup{KESSEL}/{m}"
        + ("?count=-1&offset=0" if sitzung._menues[m].anzahl > 10 else "")
        for m in menues
    )
    assert len(spiel.anfragen) == len(menues)


async def test_der_abruf_liest_kein_menue_der_ebene():
    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    spiel.anfragen.clear()
    await client.fetch_all()
    assert not _menueabrufe(spiel)
    fach = {oid for oid, w in sitzung._werte.items() if w["ebene"] in ("service", "oem")}
    assert fach and not fach & client.abrufplan


async def test_vier_ebenen_info_nur_lesbar_betreiber_stellbar():
    """Wie am Bediengerät: Infoebene zeigt nur, Betreiberebene stellt, beide aus denselben Menüs."""
    _, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    assert all(sitzung.anzahl(e) for e in ("info", "operate", "service", "oem"))
    assert {w["nur_lesen"] for b in sitzung.bereiche("info") for w in b["werte"]} == {"infoebene"}
    assert _wert(sitzung, "operate", BETREIBER)["schreibbar"]
    assert sitzung.ebene(BETREIBER) == "operate" and sitzung.ebene(HYSTERESE) == "service"
    gelesen = {url.split("?")[0] for url, _ in spiel.anfragen if "/lookup" in url}
    assert len(gelesen) == len(spiel.funktionen[KESSEL]["menus"]) + 1, "jedes Menü einmal"


async def test_schreiben_liest_zurueck_und_bleibt_aus_dem_gemeinsamen_bestand():
    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    geschrieben = _put_nachbilden(client, spiel)
    gemerkt = []
    client.nach_dem_schreiben = lambda oid, wert: gemerkt.append(oid)
    vorher = dict(client._letzte_werte)

    ergebnis = await sitzung.schreiben(HYSTERESE, -6)

    assert geschrieben == [(HYSTERESE, "-6")]
    assert ergebnis["geschrieben"] and ergebnis["bestaetigt"]
    assert float(_wert(sitzung, "service", HYSTERESE)["wert"]) == -6
    assert (f"/api/1.0/datapoint{HYSTERESE}", 200) in spiel.anfragen
    assert HYSTERESE not in client._vorgemerkt
    assert client._letzte_werte == vorher
    assert not gemerkt


async def test_ein_nachtrag_auf_zeit_verschiebt_die_gespeicherten_staende():
    """Auch über die Menüansicht zieht ein Gesamtzähler die gespeicherten Stände um seinen Sprung mit."""
    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    _put_nachbilden(client, spiel)
    gemeldet = []
    client.nach_dem_nachtrag = lambda oid, sprung, wert, *_: gemeldet.append((oid, sprung, wert))
    stunden = f"{KESSEL}/2/81/0"
    # Diese Anlage führt den Zähler in der Infoebene; am LogWIN steht er schreibbar im Service.
    eintrag = sitzung._werte[stunden]
    eintrag.update(ebene="service", nur_lesen=None, schreibbar=True)

    async def lesen(oid):
        """`datapoint` mit Schreibschutz wie an der Anlage; die Nachbildung liefert nur den Wert."""
        daten, status = spiel.einzel[oid]
        return dict(daten), status

    client._datapoint_lesen = lesen

    ergebnis = await sitzung.schreiben(stunden, 1500)

    assert ergebnis["geschrieben"]
    assert gemeldet == [(stunden, 1500, "1500")]


async def test_abgelehnter_wert_kommt_mit_dem_grund_der_anlage():
    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    rumpf = json.dumps({"code": 409, "message": "Conflict", "reason": "invalid Value"})
    _put_nachbilden(client, spiel, (409, rumpf))

    ergebnis = await sitzung.schreiben(AUSWAHL, 0)

    assert ergebnis["geschrieben"] is False
    assert ergebnis["status"] == 409
    assert ergebnis["grund"] == "invalid Value"
    assert ergebnis["wert"]["wert"] == "1"


async def test_wert_ohne_bereich_ist_nur_lesbar():
    _, _, sitzung = await _sitzung()
    await sitzung.oeffnen()
    meta = {"OID": HYSTERESE, "value": "-5", "writeProt": False, "unit": "K"}
    ohne = sitzung._eintrag(meta)
    assert ohne["schreibbar"] is False and ohne["nur_lesen"] == "ohne_bereich"
    from custom_components.heatnexus.client.ebene_auf_zeit import SitzungFehler

    sitzung._werte[HYSTERESE] = ohne
    with pytest.raises(SitzungFehler, match="nur_lesbar"):
        await sitzung.schreiben(HYSTERESE, -5)


async def test_werksebene_und_estrich_nur_lesbar():
    _, _, sitzung = await _sitzung()
    await sitzung.oeffnen()
    werk = [w for b in sitzung.bereiche("oem") for w in b["werte"]]
    assert werk and all(w["nur_lesen"] == "werksebene" for w in werk)

    _, _, kreis = await _sitzung(HEIZKREIS, 14)
    meta = {
        "OID": f"{HEIZKREIS}/4/63/0",
        "value": "45",
        "writeProt": False,
        "minValue": "20",
        "maxValue": "55",
        "step": "1",
        "unit": "°C",
    }
    assert kreis._eintrag(meta)["nur_lesen"] == "estrich"


async def test_anzeige_der_baureihe_bleibt_auf_zeit_nur_lesbar():
    _, _, kreis = await _sitzung(HEIZKREIS, 1)
    meta = {"OID": f"{HEIZKREIS}/60/26/0", "value": "1", "writeProt": False, "enum": "[0,1]"}
    assert kreis._eintrag(meta)["nur_lesen"] == "gesperrt"


async def test_schreibwert_haelt_bereich_schritt_und_auswahl():
    from custom_components.heatnexus.client.ebene_auf_zeit import SitzungFehler, schreibwert

    zahl = {"art": "zahl", "min": -20.0, "max": 0.0, "schritt": 1.0}
    assert schreibwert(zahl, "-6") == "-6"
    halb = {"art": "zahl", "min": 0.0, "max": 30.0, "schritt": 0.5}
    assert schreibwert(halb, 17.5) == "17.5"
    auswahl = {
        "art": "auswahl",
        "auswahl": [{"wert": 0, "text": "Nein"}, {"wert": 1, "text": "Ja"}],
    }
    assert schreibwert(auswahl, 1) == "1"
    falsch = ((zahl, 1), (zahl, -6.5), (halb, 17.2), (auswahl, 2), (zahl, "x"), (auswahl, True))
    for eintrag, roh in (*falsch, (zahl, "nan"), (zahl, "-inf"), (halb, 10**400)):
        with pytest.raises(SitzungFehler, match="ungueltiger_wert"):
            schreibwert(eintrag, roh)


def _datapoint_wirft(client, bis: int) -> list[str]:
    """Die ersten `bis` Rücklesungen über `datapoint` laufen in eine Zeitüberschreitung."""
    lesen, versuche = client._get, []

    async def _get(url, semaphore=None, frist=None):
        if "/api/1.0/datapoint/" in url:
            versuche.append(url)
            if len(versuche) <= bis:
                raise TimeoutError
        return await lesen(url, semaphore)

    client._get = _get
    return versuche


@pytest.mark.parametrize(("fehler", "bestaetigt"), [(1, True), (None, False)])
async def test_fehler_beim_zuruecklesen_zaehlt_als_versuch(fehler, bestaetigt):
    from custom_components.heatnexus.const import NACHFASS_ANZAHL

    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    _put_nachbilden(client, spiel)
    fehler = fehler or NACHFASS_ANZAHL
    versuche = _datapoint_wirft(client, fehler)

    async def _pause(_dauer):
        return None

    sitzung._pause = _pause

    ergebnis = await sitzung.schreiben(HYSTERESE, -6)

    assert ergebnis["geschrieben"] is True and ergebnis["bestaetigt"] is bestaetigt
    assert len(versuche) == (fehler + 1 if bestaetigt else NACHFASS_ANZAHL)


async def test_unbestaetigt_gilt_bis_zum_naechsten_lesen(monkeypatch):
    """N3: Ohne Rücklesung trägt der Wert die Marke; das nächste Lesen des Menüs nimmt sie weg."""
    from custom_components.heatnexus.client import ebene_auf_zeit
    from custom_components.heatnexus.const import NACHFASS_ANZAHL

    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    _put_nachbilden(client, spiel)
    _datapoint_wirft(client, NACHFASS_ANZAHL)
    ergebnis = await sitzung.schreiben(HYSTERESE, -6)
    assert ergebnis["bestaetigt"] is False and _wert(sitzung, "service", HYSTERESE)["unbestaetigt"]

    monkeypatch.setattr(ebene_auf_zeit, "AUFFRISCHEN_S", 0)
    await sitzung.lesen("service")
    assert _wert(sitzung, "service", HYSTERESE)["unbestaetigt"] is False


async def test_geschlossene_verbindung_beim_schreiben_heisst_nicht_erreichbar():
    from custom_components.heatnexus.client.ebene_auf_zeit import SitzungFehler

    client, _, sitzung = await _sitzung()
    await sitzung.oeffnen()
    del client._ensure_session  # der echte Weg: nach dem Entladen keine neue Sitzung
    client._geschlossen = True
    with pytest.raises(SitzungFehler, match="nicht_erreichbar"):
        await sitzung.schreiben(HYSTERESE, -6)


async def test_auswahl_ohne_liste_der_anlage_folgt_der_tabelle():
    from custom_components.heatnexus.client.ebene_auf_zeit import SitzungFehler

    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    geschrieben = _put_nachbilden(client, spiel)
    oid = f"{KESSEL}/42/18/0"  # Tabelle 1, 2, 10 … 13; 3 … 9 fehlen
    meta = {"OID": oid, "value": "1", "writeProt": False, "minValue": "1", "maxValue": "12"}
    eintrag = sitzung._eintrag({**meta, "step": "1"})
    assert eintrag["art"] == "auswahl" and eintrag["schreibbar"]
    assert [a["wert"] for a in eintrag["auswahl"]] == [1, 2, 10, 11, 12]
    sitzung._werte[oid] = eintrag
    with pytest.raises(SitzungFehler, match="ungueltiger_wert"):
        await sitzung.schreiben(oid, 5)
    assert not geschrieben

    ohne_grenzen = sitzung._eintrag({"OID": oid, "value": "1", "writeProt": False})
    assert ohne_grenzen["nur_lesen"] == "ohne_bereich"
    zahl = {**meta, "OID": HYSTERESE, "minValue": "-20", "maxValue": "0", "step": "1"}
    assert sitzung._eintrag(zahl)["art"] == "zahl"


async def test_wert_der_schreibsperre_ist_gesperrt():
    from custom_components.heatnexus.client import schreibsperre

    _, _, kreis = await _sitzung(HEIZKREIS, 14)
    assert "51/114" in schreibsperre.GESPERRT
    meta = {
        "OID": f"{HEIZKREIS}/51/114/0",
        "value": "0",
        "writeProt": False,
        "minValue": "0",
        "maxValue": "100",
        "step": "1",
    }
    eintrag = kreis._eintrag(meta)
    assert eintrag["ebene"] == "service"
    assert eintrag["nur_lesen"] == "gesperrt" and not eintrag["schreibbar"]


def _seiten_ohne_versatz(client, menue: str) -> list[str]:
    """Die Steuerung übergeht `offset` für dieses Menü und liefert immer die erste Seite."""
    lesen, abrufe = client._get, []

    async def _get(url, semaphore=None, frist=None):
        pfad = url.partition("?")[0]
        if pfad.endswith(f"{KESSEL}/{menue}"):
            abrufe.append(url)
            url = pfad
        return await lesen(url, semaphore)

    client._get = _get
    return abrufe


async def test_blaettern_endet_bei_einer_seite_ohne_neue_adresse():
    client, _, sitzung = await _sitzung()
    sitzung._sammeln = sitzung._grosse_seite = False
    abrufe = _seiten_ohne_versatz(client, "100")
    basis = f"{client.basis}/api/1.0/lookup{KESSEL}/100"
    eintraege = await sitzung._blaettern(basis, 500)
    assert len(eintraege) == 10
    assert len(abrufe) == 2


async def test_blaettern_endet_nach_der_hoechsten_seitenzahl():
    from custom_components.heatnexus.const import MENU_SEITEN_MAX

    _, _, sitzung = await _sitzung()
    sitzung._grosse_seite = False
    abrufe: list[str] = []

    async def _menue_abruf(url):
        abrufe.append(url)
        return [{"OID": f"{KESSEL}/99/{len(abrufe)}/{i}/0"} for i in range(10)], 200

    sitzung.client._menue_abruf = _menue_abruf
    await sitzung._blaettern(f"{sitzung.client.basis}/api/1.0/lookup{KESSEL}/100", 10**6)
    assert len(abrufe) == MENU_SEITEN_MAX


async def test_ungueltige_anzahl_liest_bis_zur_kurzen_seite():
    from custom_components.heatnexus.client.ebene_auf_zeit import GROSSE_SEITE, Sitzung

    client, spiel, sitzung = await _sitzung()
    sitzung._sammeln = False
    await sitzung.oeffnen()
    menue = next(n for n, m in sitzung._menues.items() if m.anzahl > 10 and m.anzahl % GROSSE_SEITE)
    lesen = client._get

    async def _get(url, semaphore=None, frist=None):
        daten, status = await lesen(url, semaphore)
        if url.endswith(f"/api/1.0/lookup{KESSEL}"):
            daten = [{**m, "count": "x" if str(m["id"]) == menue else m["count"]} for m in daten]
        return daten, status

    client._get = _get
    ungueltig = Sitzung(client, KESSEL, 9)
    ungueltig._sammeln = False
    spiel.anfragen.clear()
    await ungueltig.oeffnen()

    assert ungueltig._werte.keys() == sitzung._werte.keys()
    seiten = [u for u, _ in spiel.anfragen if u.partition("?")[0].endswith(f"{KESSEL}/{menue}")]
    assert len(seiten) == -(-sitzung._menues[menue].anzahl // GROSSE_SEITE)


async def test_werte_nan_und_unendlich_der_anlage_brechen_nichts():
    _, _, sitzung = await _sitzung()
    await sitzung.oeffnen()
    oid = f"{KESSEL}/42/18/0"
    for roh in ("nan", "inf", "-1e400"):
        eintrag = sitzung._eintrag({"OID": oid, "value": roh, "writeProt": False, "enum": "[1,2]"})
        assert eintrag["text"] is None
    unendlich = sitzung._eintrag({"OID": oid, "value": "1", "writeProt": False, "enum": "[1e400]"})
    assert unendlich["nur_lesen"] == "ohne_bereich"


async def test_estrich_gilt_nur_am_heizkreis():
    _, _, sitzung = await _sitzung()
    sitzung._ebene_von = {**sitzung._ebene_von, "4/63": "service"}
    meta = {
        "OID": f"{KESSEL}/4/63/0",
        "value": "45",
        "writeProt": False,
        "minValue": "20",
        "maxValue": "55",
        "step": "1",
    }
    assert sitzung._eintrag(meta)["nur_lesen"] is None


async def test_zuruecklesen_wartet_vor_dem_ersten_lesen():
    client, spiel, sitzung = await _sitzung()
    await sitzung.oeffnen()
    _put_nachbilden(client, spiel)
    folge: list[str] = []

    async def _pause(_dauer):
        folge.append("pause")

    lesen = client._get

    async def _get(url, semaphore=None, frist=None):
        if "/api/1.0/datapoint/" in url:
            folge.append("lesen")
        return await lesen(url, semaphore)

    sitzung._pause, client._get = _pause, _get
    assert (await sitzung.schreiben(HYSTERESE, -6))["bestaetigt"]
    assert folge == ["pause", "lesen"]


async def test_sammelabfrage_mit_einer_seite_gilt_als_erste_seite():
    _, _, sitzung = await _sitzung()
    abrufe: list[str] = []

    async def _menue_abruf(url):
        abrufe.append(url.partition("lookup")[2])
        versatz = int(url.rpartition("offset=")[2]) if "offset=" in url else 0
        anzahl = 10 if versatz == 0 else 5
        return [{"OID": f"{KESSEL}/99/{versatz + i}/0"} for i in range(anzahl)], 200

    sitzung.client._menue_abruf = _menue_abruf
    eintraege = await sitzung._menue_lesen("100", 15)
    assert len(eintraege) == 15
    assert abrufe == [f"{KESSEL}/100?count=-1&offset=0", f"{KESSEL}/100?offset=10"]


async def test_oeffnen_liest_die_menues_gleichzeitig():
    import asyncio

    _, _, sitzung = await _sitzung()
    lesen, stand = sitzung.client._menue_abruf, {"laufend": 0, "hoechstens": 0}

    async def _menue_abruf(url):
        stand["laufend"] += 1
        stand["hoechstens"] = max(stand["hoechstens"], stand["laufend"])
        try:
            await asyncio.sleep(0)
            return await lesen(url)
        finally:
            stand["laufend"] -= 1

    sitzung.client._menue_abruf = _menue_abruf
    await sitzung.oeffnen()
    assert stand["hoechstens"] > 1


async def test_lesen_frischt_bekannte_werte_nur_ueber_den_wert_auf(monkeypatch):
    from custom_components.heatnexus.client import ebene_auf_zeit

    _, _, sitzung = await _sitzung()
    await sitzung.oeffnen()
    eintrag = _wert(sitzung, "service", HYSTERESE)
    eintrag["name"] = "gemerkt"
    monkeypatch.setattr(ebene_auf_zeit, "AUFFRISCHEN_S", 0)
    await sitzung.lesen("service")
    assert _wert(sitzung, "service", HYSTERESE) is eintrag
    assert eintrag["name"] == "gemerkt"


async def test_woerterbuch_entsteht_einmal_je_sitzung(monkeypatch):
    from custom_components.heatnexus import texte
    from custom_components.heatnexus.client.ebene_auf_zeit import Sitzung

    erzeugt: list[str | None] = []

    class Zaehlend(texte.Woerterbuch):
        def __init__(self, sprache):
            erzeugt.append(sprache)
            super().__init__(sprache)

    client, _, _ = await _sitzung()
    monkeypatch.setattr(texte, "Woerterbuch", Zaehlend)
    sitzung = Sitzung(client, KESSEL, 9)
    await sitzung.oeffnen()
    assert sitzung.anzahl("service") > 1
    assert len(erzeugt) == 1


def _uhr(monkeypatch, client) -> list[float]:
    """Eine eigene monotone Uhr für die Sitzung; jede Menüanfrage dauert eine halbe Sekunde."""
    from types import SimpleNamespace

    from custom_components.heatnexus.client import ebene_auf_zeit

    uhr = [1000.0]
    monkeypatch.setattr(ebene_auf_zeit, "time", SimpleNamespace(monotonic=lambda: uhr[0]))
    abruf = client._menue_abruf

    async def _langsam(url):
        uhr[0] += 0.5
        return await abruf(url)

    client._menue_abruf = _langsam
    return uhr


async def test_zwei_lesungen_im_takt_des_panels_lesen_beide(monkeypatch):
    from custom_components.heatnexus.client.ebene_auf_zeit import AUFFRISCHEN_S

    client, spiel, sitzung = await _sitzung()
    uhr = _uhr(monkeypatch, client)
    await sitzung.oeffnen()
    menues = [n for n, m in sitzung._menues.items() if "service" in m.ebenen]
    uhr[0] += AUFFRISCHEN_S
    beginn = uhr[0]

    spiel.anfragen.clear()
    await sitzung.lesen("service")
    assert len(spiel.anfragen) == len(menues)
    assert uhr[0] > beginn, "das Lesen dauert"

    uhr[0] = beginn + AUFFRISCHEN_S
    spiel.anfragen.clear()
    await sitzung.lesen("service")
    assert len(spiel.anfragen) == len(menues), "der zweite Takt liest frisch"

    uhr[0] += 10
    spiel.anfragen.clear()
    await sitzung.lesen("service")
    assert not spiel.anfragen, "zehn Sekunden später bleibt es beim Stand"


async def test_ein_gescheitertes_menue_haelt_die_gelesenen_nicht_auf(monkeypatch):
    from custom_components.heatnexus.client.ebene_auf_zeit import AUFFRISCHEN_S, SitzungFehler
    from custom_components.heatnexus.exceptions import CannotConnect

    client, spiel, sitzung = await _sitzung()
    uhr = _uhr(monkeypatch, client)
    await sitzung.oeffnen()
    menues = sorted(n for n, m in sitzung._menues.items() if "service" in m.ebenen)
    assert len(menues) > 1
    kaputt, vorher = menues[0], {n: sitzung._menues[n].gelesen for n in menues}
    abruf = client._menue_abruf

    async def _scheitert(url):
        if url.split("?")[0].endswith(f"{KESSEL}/{kaputt}"):
            raise CannotConnect("weg")
        return await abruf(url)

    client._menue_abruf = _scheitert
    uhr[0] += AUFFRISCHEN_S
    with pytest.raises(SitzungFehler, match="nicht_erreichbar"):
        await sitzung.lesen("service")
    assert sitzung._menues[kaputt].gelesen == vorher[kaputt]
    assert all(sitzung._menues[n].gelesen > vorher[n] for n in menues[1:])

    spiel.anfragen.clear()
    client._menue_abruf = abruf
    await sitzung.lesen("service")
    assert {url.split("?")[0] for url, _ in spiel.anfragen} == {f"/api/1.0/lookup{KESSEL}/{kaputt}"}


async def test_zahlen_bringen_bereich_und_schritt_in_der_sprache_der_sitzung():
    from custom_components.heatnexus.client.ebene_auf_zeit import Sitzung

    client, _, sitzung = await _sitzung()
    await sitzung.oeffnen()
    assert _wert(sitzung, "service", HYSTERESE)["bereich_text"] == (
        "\u221220 bis 0 K in Schritten von 1 K"
    )
    assert "bereich_text" not in _wert(sitzung, "service", AUSWAHL)

    client.sprache = "en"
    englisch = Sitzung(client, KESSEL, 9)
    await englisch.oeffnen()
    assert _wert(englisch, "service", HYSTERESE)["bereich_text"] == (
        "\u221220 to 0 K in steps of 1 K"
    )


async def test_geruest_steht_vor_der_ersten_anfrage_und_wird_zum_bestand():
    _, spiel, sitzung = await _sitzung()
    vorher = {oid: dict(eintrag) for oid, eintrag in sitzung._werte.items()}
    assert not spiel.anfragen
    assert sitzung.anzahl("service") and sitzung.anzahl("oem")
    assert all(
        not e["gelesen"] and not e["schreibbar"] and e["wert"] is None for e in vorher.values()
    )
    assert {e["nur_lesen"] for e in vorher.values() if e["ebene"] == "oem"} == {"werksebene"}
    assert vorher[HYSTERESE]["name"] and vorher[HYSTERESE]["nur_lesen"] is None

    await sitzung.oeffnen()
    assert all(eintrag["gelesen"] for eintrag in sitzung._werte.values())
    assert set(vorher) - set(sitzung._werte), "was das Ger\u00e4t nicht f\u00fchrt, f\u00e4llt weg"
    assert _wert(sitzung, "service", HYSTERESE)["schreibbar"]


async def test_nur_adressen_der_herstellerliste_kommen_in_die_ebene():
    """Was nur im Men\u00fc der Anlage steht, zeigt auch das Bedienger\u00e4t nicht; LON-Netzvariablen ebenso."""
    from custom_components.heatnexus.client.ebene_auf_zeit import Sitzung
    from custom_components.heatnexus.client.erkennung import ErkennungMixin
    from custom_components.heatnexus.client.gemeinsam import gnmn_aus_oid
    from custom_components.heatnexus.device_db import get_layers

    _, spiel, sitzung = await _sitzung()
    gelistet, _ = ErkennungMixin._ebenen_und_gruppen(get_layers(9) or {})
    fremd = {
        oid for oid in spiel.funktionen[KESSEL]["datapoints"] if gnmn_aus_oid(oid) not in gelistet
    }
    assert fremd, "die Testanlage f\u00fchrt Adressen au\u00dferhalb der Herstellerliste"
    await sitzung.oeffnen()
    assert sitzung._werte and not fremd & set(sitzung._werte)

    client, _, _ = await erkennen("purowin-uml-puffer", "betreiber")
    lon = Sitzung(client, "/1/60/32", -1)
    assert not lon._werte
    await lon.oeffnen()
    assert not lon._werte


async def test_werte_kommen_menue_fuer_menue_mit_fortschritt():
    import asyncio

    client, spiel, sitzung = await _sitzung()
    assert sitzung.fortschritt == (0, None)
    menues = spiel.funktionen[KESSEL]["menus"]
    letztes, frei, abruf = max(menues, key=int), asyncio.Event(), client._menue_abruf

    async def _haelt(url):
        if url.partition("?")[0].endswith(f"{KESSEL}/{letztes}"):
            await frei.wait()
        return await abruf(url)

    client._menue_abruf = _haelt
    lauf = asyncio.create_task(sitzung.oeffnen())
    for _ in range(1000):
        if sitzung.fortschritt[0] == len(menues) - 1:
            break
        await asyncio.sleep(0)
    assert sitzung.fortschritt == (len(menues) - 1, len(menues))
    werte = list(sitzung._werte.values())
    assert any(e["gelesen"] for e in werte) and any(not e["gelesen"] for e in werte)
    frei.set()
    await lauf
    assert sitzung.fortschritt == (len(menues), len(menues))


async def test_grosse_seiten_an_einer_steuerung_ohne_sammelabfrage():
    from custom_components.heatnexus.client.ebene_auf_zeit import Sitzung

    client, spiel, _ = await erkennen("purowin-uml-puffer", "betreiber")
    voll = Sitzung(client, KESSEL, 25)
    await voll.oeffnen()
    spiel.ohne_sammelabfrage = True
    sitzung = Sitzung(client, KESSEL, 25)
    spiel.anfragen.clear()

    await sitzung.oeffnen()
    abrufe = [url for url, _ in spiel.anfragen]
    # Wurzel, eine vergebliche Sammelabfrage, je Men\u00fc bis 50 Eintr\u00e4ge eine Seite, dar\u00fcber zwei.
    assert len(abrufe) == 16, abrufe
    assert sum("count=-1" in url for url in abrufe) == 1
    assert sitzung._werte.keys() == voll._werte.keys()


EINTRAEGE_25 = [{"OID": f"{KESSEL}/99/{i}/0"} for i in range(25)]


def _menue_mit(eintraege: list[dict], grosse_seite) -> tuple[list[str], object]:
    """Ein Men\u00fc mit Zehnerseiten; `grosse_seite(versatz)` beantwortet `count=50`."""
    abrufe: list[str] = []

    async def _menue_abruf(url):
        abrufe.append(url.partition("lookup")[2])
        versatz = int(url.rpartition("offset=")[2]) if "offset=" in url else 0
        if "count=50" in url:
            return grosse_seite(versatz)
        return eintraege[versatz : versatz + 10], 200

    return abrufe, _menue_abruf


@pytest.mark.parametrize(
    "grosse_seite",
    [lambda _v: (None, 502), lambda v: (EINTRAEGE_25[v : v + 10], 200), lambda _v: (None, 404)],
    ids=["502", "zehn", "404"],
)
async def test_grosse_seite_faellt_auf_zehn_zurueck(grosse_seite):
    _, _, sitzung = await _sitzung()
    sitzung._sammeln = False
    abrufe, sitzung.client._menue_abruf = _menue_mit(EINTRAEGE_25, grosse_seite)

    assert len(await sitzung._menue_lesen("100", 25)) == 25
    assert abrufe == [
        f"{KESSEL}/100?count=50&offset=0",
        f"{KESSEL}/100",
        f"{KESSEL}/100?offset=10",
        f"{KESSEL}/100?offset=20",
    ]
    assert sitzung._grosse_seite is False


async def test_nach_einer_grossen_seite_faellt_nur_die_gescheiterte_zurueck():
    _, _, sitzung = await _sitzung()
    sitzung._sammeln = False
    eintraege = [{"OID": f"{KESSEL}/99/{i}/0"} for i in range(120)]
    abrufe, sitzung.client._menue_abruf = _menue_mit(
        eintraege, lambda v: (None, 502) if v == 50 else (eintraege[v : v + 50], 200)
    )

    assert len(await sitzung._menue_lesen("100", 120)) == 120
    assert abrufe == [
        f"{KESSEL}/100?count=50&offset=0",
        f"{KESSEL}/100?count=50&offset=50",
        f"{KESSEL}/100?offset=50",
        f"{KESSEL}/100?count=50&offset=60",
        f"{KESSEL}/100?offset=110",
    ]
    assert sitzung._grosse_seite is True


@pytest.mark.parametrize("antwort_nach", [None, 0.5], ids=["nie", "spaet"])
async def test_oeffnen_endet_an_der_zeitgrenze(monkeypatch, antwort_nach):
    import asyncio

    from custom_components.heatnexus.client import ebene_auf_zeit
    from custom_components.heatnexus.client.ebene_auf_zeit import SitzungFehler

    monkeypatch.setattr(ebene_auf_zeit, "LESEN_MAX_S", 0.05)
    client, spiel, sitzung = await _sitzung()
    haengt, abruf = max(spiel.funktionen[KESSEL]["menus"], key=int), client._menue_abruf

    async def _menue_abruf(url):
        if url.partition("?")[0].endswith(f"{KESSEL}/{haengt}"):
            if antwort_nach is None:
                await asyncio.Event().wait()
            await asyncio.sleep(antwort_nach)
        return await abruf(url)

    client._menue_abruf = _menue_abruf
    with pytest.raises(SitzungFehler, match="zeitueberschreitung"):
        await sitzung.oeffnen()
    assert any(eintrag["gelesen"] for eintrag in sitzung._werte.values()), "Gelesenes bleibt"


async def test_nach_der_zeitgrenze_liest_ein_neues_oeffnen_nur_den_rest(monkeypatch):
    import asyncio

    from custom_components.heatnexus.client import ebene_auf_zeit
    from custom_components.heatnexus.client.ebene_auf_zeit import SitzungFehler

    monkeypatch.setattr(ebene_auf_zeit, "LESEN_MAX_S", 0.05)
    client, spiel, sitzung = await _sitzung()
    menues = spiel.funktionen[KESSEL]["menus"]
    haengt, abruf, frei = max(menues, key=int), client._menue_abruf, asyncio.Event()

    async def _menue_abruf(url):
        if url.partition("?")[0].endswith(f"{KESSEL}/{haengt}"):
            await frei.wait()
        return await abruf(url)

    client._menue_abruf = _menue_abruf
    with pytest.raises(SitzungFehler, match="zeitueberschreitung"):
        await sitzung.oeffnen()
    assert sitzung.fortschritt == (len(menues) - 1, len(menues))

    frei.set()
    spiel.anfragen.clear()
    await sitzung.oeffnen()
    assert sitzung.fortschritt == (len(menues), len(menues))
    assert {url.partition("?")[0] for url, _ in spiel.anfragen} == {
        f"/api/1.0/lookup{KESSEL}/{haengt}"
    }, "nur das fehlende Menü, ohne Menüliste"
    assert all(eintrag["gelesen"] for eintrag in sitzung._werte.values())


async def test_nach_langem_ersten_lesen_liest_der_naechste_takt_nichts_nach(monkeypatch):
    """Jedes Menü gilt ab seiner eigenen Lesung, nicht ab dem Beginn des Lesens."""
    import asyncio
    from types import SimpleNamespace

    from custom_components.heatnexus.client import ebene_auf_zeit

    uhr = SimpleNamespace(jetzt=1000.0)
    monkeypatch.setattr(ebene_auf_zeit, "time", SimpleNamespace(monotonic=lambda: uhr.jetzt))
    client, spiel, sitzung = await _sitzung()
    frei, abruf = asyncio.Event(), client._menue_abruf

    async def _haelt(url):
        if not url.partition("?")[0].endswith(f"lookup{KESSEL}"):
            await frei.wait()
        return await abruf(url)

    client._menue_abruf = _haelt
    lauf = asyncio.create_task(sitzung.oeffnen())
    for _ in range(100):
        await asyncio.sleep(0)
    uhr.jetzt += 40  # die Steuerung liefert die Menüs erst nach 40 s
    frei.set()
    await lauf
    spiel.anfragen.clear()

    uhr.jetzt += 1
    await sitzung.lesen("service")
    assert not spiel.anfragen, "der erste Takt nach dem Lesen liest die Ebene nicht noch einmal"


async def test_gekappte_grosse_seite_liest_den_rest_in_zehnerseiten():
    _, _, sitzung = await _sitzung()
    sitzung._sammeln = False
    eintraege = [{"OID": f"{KESSEL}/99/{i}/0"} for i in range(50)]
    abrufe, sitzung.client._menue_abruf = _menue_mit(
        eintraege, lambda v: (eintraege[v : v + 20], 200)
    )

    assert len(await sitzung._menue_lesen("100", 50)) == 50
    assert abrufe == [
        f"{KESSEL}/100?count=50&offset=0",
        f"{KESSEL}/100?offset=20",
        f"{KESSEL}/100?offset=30",
        f"{KESSEL}/100?offset=40",
    ]
    assert sitzung._grosse_seite is False
