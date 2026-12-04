"""Energy Pilot umstellen über den Einstellmodus: Reihenfolge, Abbruch, Zurückstellen in jedem Fall."""

from __future__ import annotations

import asyncio
import inspect

import pytest

from .conftest import load_standalone

PRAEFIX = "/1/60/0"


@pytest.fixture(scope="module")
def lauf():
    """Das Modul kommt ohne Home Assistant aus."""
    return load_standalone("energy_pilot_lauf")


def oid(gnmn: str) -> str:
    return f"{PRAEFIX}/{gnmn}/0"


class Schreibfehler(Exception):
    """Wie `WindhagerWriteError`."""


class Anlage:
    """Die AeroWIN, wie der Client sie sieht: `50/3` folgt `50/59` nach einigen Lesevorgängen."""

    host = "192.0.2.10"
    seriennummer = "0000ABCD1234"

    def __init__(self, protokoll: list) -> None:
        """Grundzustand 1, Betriebsart 2, Energy Pilot aus."""
        self.protokoll = protokoll
        self.werte = {oid("50/59"): "1", oid("50/3"): "2", oid("60/5"): "0"}
        # So viele Lesevorgänge von `50/3` nach `50/59` = 3, bis der Einstellungsmodus steht; None: nie.
        self.einstieg_nach: int | None = 2
        self._gelesen_seit_einstieg = 0
        self.fehler_bei: dict[str, int] = {}
        self.uebernimmt_nicht: set[str] = set()

    def _geraetekennung(self, praefix: str) -> str:
        return f"{self.seriennummer}-{praefix.strip('/').split('/')[2]}"

    async def update(self, adresse: str, wert: str) -> None:
        gnmn = "/".join(adresse.split("/")[4:6])
        self.protokoll.append(("schreiben", gnmn, wert))
        if self.fehler_bei.get(gnmn):
            self.fehler_bei[gnmn] -= 1
            raise Schreibfehler(gnmn)
        if gnmn in self.uebernimmt_nicht:
            return
        self.werte[adresse] = wert
        if gnmn == "50/59":
            self._gelesen_seit_einstieg = 0
            if wert == "1":
                self.werte[oid("50/3")] = "2"

    async def nachlesen(self, adresse: str) -> str | None:
        if adresse == oid("50/3") and self.werte[oid("50/59")] == "3":
            self._gelesen_seit_einstieg += 1
            if self.einstieg_nach is not None and self._gelesen_seit_einstieg > self.einstieg_nach:
                self.werte[adresse] = "12"
        return self.werte.get(adresse)


class Merker:
    def __init__(self, protokoll: list, praefix: str | None = None) -> None:
        """Ohne `praefix` steht kein Merker."""
        self.protokoll = protokoll
        self.praefix = praefix

    async def setzen(self, praefix: str) -> None:
        self.protokoll.append(("merker", "setzen"))
        self.praefix = praefix

    async def loeschen(self) -> None:
        self.protokoll.append(("merker", "loeschen"))
        self.praefix = None

    async def lesen(self) -> str | None:
        return self.praefix


class Uhr:
    """Die Pausen vergehen sofort; die Uhr läuft um die Pause weiter."""

    def __init__(self) -> None:
        """Beginnt bei null."""
        self.jetzt = 0.0

    def __call__(self) -> float:
        return self.jetzt

    async def schlafen(self, sekunden: float) -> None:
        self.jetzt += sekunden


def _aufbau(lauf, merker_praefix: str | None = None):
    protokoll: list = []
    anlage, merker, uhr = Anlage(protokoll), Merker(protokoll, merker_praefix), Uhr()
    wechsel: list[bool] = []
    umstellung = lauf.Umstellung(
        anlage,
        merker,
        lambda: wechsel.append(anlage.energy_pilot_umstellung),
        schlafen=uhr.schlafen,
        uhr=uhr,
    )
    return umstellung, anlage, merker, uhr, protokoll, wechsel


def _geschrieben(protokoll: list) -> list:
    return [(g, w) for art, g, *rest in protokoll if art == "schreiben" for w in rest]


async def test_einschalten_laeuft_ueber_den_einstellmodus_und_setzt_den_merker_vor_dem_ersten_schreiben(
    lauf,
):
    umstellung, anlage, merker, _uhr, protokoll, wechsel = _aufbau(lauf)
    await umstellung.ausfuehren(PRAEFIX, 1)
    assert protokoll == [
        ("merker", "setzen"),
        ("schreiben", "50/59", "3"),
        ("schreiben", "60/5", "1"),
        ("schreiben", "50/59", "1"),
        ("merker", "loeschen"),
    ]
    assert anlage.werte[oid("60/5")] == "1"
    assert merker.praefix is None
    assert wechsel == [True, False]
    assert anlage.energy_pilot_umstellung is False


async def test_60_5_wird_erst_im_einstellungsmodus_geschrieben(lauf):
    umstellung, anlage, _merker, uhr, protokoll, _ = _aufbau(lauf)
    anlage.einstieg_nach = 5
    await umstellung.ausfuehren(PRAEFIX, 1)
    assert _geschrieben(protokoll)[1] == ("60/5", "1")
    assert uhr.jetzt == 5 * lauf.ABSTAND_S


async def test_steht_60_5_schon_auf_dem_ziel_wird_nichts_geschrieben(lauf):
    umstellung, anlage, _merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.werte[oid("60/5")] = "1"
    assert await umstellung.vorpruefen(PRAEFIX, 1) is False
    await umstellung.ausfuehren(PRAEFIX, 1)
    assert protokoll == []


@pytest.mark.parametrize("grundzustand", ["2", "3"])
async def test_ohne_grundzustand_1_bricht_der_ablauf_ohne_schreiben_ab(lauf, grundzustand):
    """Steht `50/59` nicht auf 1, wird die Wärmepumpe gerade am Bediengerät eingestellt."""
    umstellung, anlage, merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.werte[oid("50/59")] = grundzustand
    with pytest.raises(lauf.Abbruch) as fehler:
        await umstellung.ausfuehren(PRAEFIX, 1)
    assert fehler.value.grund == "grundzustand"
    assert protokoll == []
    assert merker.praefix is None
    assert anlage.energy_pilot_umstellung is False


@pytest.mark.parametrize("adresse", ["50/59", "60/5"])
async def test_ohne_antwort_meldet_die_vorpruefung_nicht_erreichbar(lauf, adresse):
    umstellung, anlage, _merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.werte[oid(adresse)] = None
    with pytest.raises(lauf.Abbruch) as fehler:
        await umstellung.ausfuehren(PRAEFIX, 1)
    assert fehler.value.grund == "nicht_erreichbar"
    assert protokoll == []


async def test_nach_25_minuten_ohne_einstellungsmodus_wird_zurueckgestellt(lauf):
    umstellung, anlage, merker, uhr, protokoll, _ = _aufbau(lauf)
    anlage.einstieg_nach = None
    with pytest.raises(lauf.Abbruch) as fehler:
        await umstellung.ausfuehren(PRAEFIX, 1)
    assert fehler.value.grund == "zeitueberschreitung"
    assert uhr.jetzt >= 25 * 60
    assert _geschrieben(protokoll) == [("50/59", "3"), ("50/59", "1")]
    assert anlage.werte[oid("60/5")] == "0"
    assert merker.praefix is None


async def test_ein_schreibfehler_an_60_5_stellt_trotzdem_zurueck(lauf):
    umstellung, anlage, merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.fehler_bei["60/5"] = 1
    with pytest.raises(lauf.Abbruch) as fehler:
        await umstellung.ausfuehren(PRAEFIX, 1)
    assert fehler.value.grund == "fehler"
    assert _geschrieben(protokoll)[-1] == ("50/59", "1")
    assert anlage.werte[oid("50/59")] == "1"
    assert merker.praefix is None


async def test_ein_schreibfehler_an_50_59_stellt_trotzdem_zurueck(lauf):
    umstellung, anlage, merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.fehler_bei["50/59"] = 1
    with pytest.raises(lauf.Abbruch):
        await umstellung.ausfuehren(PRAEFIX, 1)
    assert _geschrieben(protokoll) == [("50/59", "3"), ("50/59", "1")]
    assert merker.praefix is None


async def test_nicht_uebernommenes_60_5_meldet_den_gelesenen_wert(lauf):
    umstellung, anlage, merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.uebernimmt_nicht.add("60/5")
    with pytest.raises(lauf.Abbruch) as fehler:
        await umstellung.ausfuehren(PRAEFIX, 1)
    assert (fehler.value.grund, fehler.value.wert) == ("nicht_uebernommen", "0")
    assert _geschrieben(protokoll)[-1] == ("50/59", "1")
    assert merker.praefix is None


async def test_zurueckstellen_wiederholt_bis_der_grundzustand_zurueckgelesen_wird(lauf):
    umstellung, anlage, merker, _uhr, protokoll, _ = _aufbau(lauf, PRAEFIX)
    anlage.werte[oid("50/59")] = "3"
    anlage.fehler_bei["50/59"] = 3
    assert await umstellung.zurueckstellen(PRAEFIX) is True
    assert _geschrieben(protokoll) == [("50/59", "1")] * 4
    assert merker.praefix is None
    assert anlage.energy_pilot_umstellung is False


async def test_zurueckstellen_mit_frist_laesst_den_merker_stehen(lauf):
    umstellung, anlage, merker, uhr, _protokoll, _ = _aufbau(lauf, PRAEFIX)
    anlage.werte[oid("50/59")] = "3"
    anlage.fehler_bei["50/59"] = 1000
    assert await umstellung.zurueckstellen(PRAEFIX, 20.0) is False
    assert uhr.jetzt == pytest.approx(20.0)
    assert merker.praefix == PRAEFIX


async def test_ein_abbruch_von_aussen_laesst_den_merker_fuer_den_aufrufer_stehen(lauf):
    """Entladen und HA-Stopp brechen die Aufgabe ab; zurück stellt dann der Aufrufer."""
    protokoll: list = []
    anlage, merker = Anlage(protokoll), Merker(protokoll)
    anlage.einstieg_nach = None
    umstellung = lauf.Umstellung(anlage, merker)
    aufgabe = asyncio.ensure_future(umstellung.ausfuehren(PRAEFIX, 1))
    for _ in range(100):
        if _geschrieben(protokoll) == [("50/59", "3")]:
            break
        await asyncio.sleep(0)
    aufgabe.cancel()
    with pytest.raises(asyncio.CancelledError):
        await aufgabe
    assert merker.praefix == PRAEFIX
    assert umstellung.laeuft is True


async def test_waehrend_der_umstellung_lehnt_die_vorpruefung_ab(lauf):
    umstellung, anlage, _merker, _uhr, _protokoll, _ = _aufbau(lauf)
    anlage.energy_pilot_umstellung = True
    with pytest.raises(lauf.Abbruch) as fehler:
        await umstellung.vorpruefen(PRAEFIX, 1)
    assert fehler.value.grund == "laeuft"


class Preise:
    """Wie `stromtarif_lauf.Lieferung`: vermerkt Neutralstellen und Beginn der Umstellung."""

    def __init__(self, protokoll: list, anlage: Anlage, fehler: Exception | None = None) -> None:
        """`fehler` wird vor dem Beginn geworfen."""
        self.protokoll, self.anlage, self.fehler = protokoll, anlage, fehler

    async def vor_der_umstellung(self, neutral: bool, beginnen) -> None:
        self.protokoll.append(("preis", neutral, self.anlage.energy_pilot_umstellung))
        if self.fehler:
            raise self.fehler
        beginnen()
        self.protokoll.append(("preis", "begonnen", self.anlage.energy_pilot_umstellung))

    async def nach_der_umstellung(self) -> None:
        self.protokoll.append(("preis", "nachgeholt", self.anlage.energy_pilot_umstellung))


async def test_ausschalten_stellt_zuerst_die_preiskategorie_neutral(lauf):
    umstellung, anlage, _merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.werte[oid("60/5")] = "1"
    anlage.stromtarif = Preise(protokoll, anlage)
    await umstellung.ausfuehren(PRAEFIX, 0)
    assert protokoll[:4] == [
        ("preis", True, False),
        ("preis", "begonnen", True),
        ("merker", "setzen"),
        ("schreiben", "50/59", "3"),
    ]
    assert anlage.werte[oid("60/5")] == "0"


async def test_auch_das_einschalten_wartet_auf_den_takt_des_stromtarifs(lauf):
    """Die Umstellung gilt erst, wenn kein Takt mehr schreibt; neutral gestellt wird nur beim Ausschalten."""
    umstellung, anlage, _merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.stromtarif = Preise(protokoll, anlage)
    await umstellung.ausfuehren(PRAEFIX, 1)
    assert protokoll[:2] == [("preis", False, False), ("preis", "begonnen", True)]


async def test_scheitert_das_neutralstellen_laeuft_das_ausschalten_weiter(lauf, caplog):
    umstellung, anlage, merker, _uhr, protokoll, _ = _aufbau(lauf)
    anlage.werte[oid("60/5")] = "1"
    anlage.stromtarif = Preise(protokoll, anlage, Schreibfehler("59/103"))
    await umstellung.ausfuehren(PRAEFIX, 0)
    assert anlage.werte[oid("60/5")] == "0"
    assert merker.praefix is None
    assert any(r.levelname == "WARNING" for r in caplog.records)


def test_die_lieferung_des_stromtarifs_bietet_den_beginn_der_umstellung():
    """`Umstellung` findet die Lieferung über `client.stromtarif` und ruft sie beim Namen."""
    lieferung = load_standalone("stromtarif_lauf").Lieferung
    assert inspect.iscoroutinefunction(lieferung.vor_der_umstellung)
    assert inspect.iscoroutinefunction(lieferung.nach_der_umstellung)


async def test_nach_dem_zurueckstellen_holt_der_stromtarif_nach(lauf):
    """Was der Stromtarif während der Umstellung auslassen musste, folgt im Grundzustand."""
    umstellung, anlage, _merker, _uhr, protokoll, _ = _aufbau(lauf, PRAEFIX)
    anlage.stromtarif = Preise(protokoll, anlage)
    anlage.werte[oid("50/59")] = "3"
    await umstellung.zurueckstellen(PRAEFIX)
    assert protokoll[-2:] == [("merker", "loeschen"), ("preis", "nachgeholt", False)]


def test_waehrend_der_umstellung_kennt_der_client_die_funktion(lauf):
    """Die Schreibsperre des Clients gilt nur für die Funktion, die umgestellt wird."""
    umstellung, anlage, *_ = _aufbau(lauf)
    umstellung._laeuft(True, PRAEFIX)
    assert (anlage.energy_pilot_umstellung, anlage.energy_pilot_praefix) == (True, PRAEFIX)
    assert {"50/59", "60/5"} == lauf.FREI_WAEHREND
