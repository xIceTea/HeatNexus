"""Kennungen der Pflege- und Brennstoff-Entitäten: eingefroren, jede Variante wortgleich."""

from types import SimpleNamespace

from custom_components.heatnexus.befund import brennstofflauf, pflege, pflegelauf, quellenziele
from custom_components.heatnexus.befund.pflegeziele import Ziel

GERAET = "SN1-1-0"
QUELLE = "SN1-waermequelle-q1"


def test_pflege_je_weise(monkeypatch):
    ziele = [
        Ziel("/1/1/0", GERAET, pflege.Pflege("hauptreinigung", pflege.ZAEHLER)),
        Ziel("/1/1/0", GERAET, pflege.Pflege("asche", pflege.KALENDER)),
        Ziel("/1/1/0", GERAET, pflege.Pflege("reinigung", pflege.LAUFZEIT)),
    ]
    monkeypatch.setattr(pflegelauf, "ziele_mit_entitaet", lambda _c: ziele)

    assert pflegelauf.kennungen(None) == {
        "SN1-1-0-befund-pflege-hauptreinigung": "sensor",
        "SN1-1-0-pflege-hauptreinigung-zuletzt": "date",
        "SN1-1-0-befund-pflege-asche": "sensor",
        "SN1-1-0-pflege-asche-zuletzt": "date",
        "SN1-1-0-pflege-asche-erledigt": "button",
        "SN1-1-0-befund-pflege-reinigung": "sensor",
        "SN1-1-0-pflege-reinigung-zuletzt": "date",
        "SN1-1-0-pflege-reinigung-erledigt": "button",
        "SN1-1-0-pflege-reinigung-rest": "number",
    }


def test_brennstoff_je_einstellung_und_saecke(monkeypatch):
    ziele = {"A": "fuellmenge", "B": "heizwert", "C": None}
    monkeypatch.setattr(
        brennstofflauf, "ziele_von", lambda _c: [SimpleNamespace(device_id=d) for d in ziele]
    )
    monkeypatch.setattr(brennstofflauf, "einstellung", lambda _c, z: ziele[z.device_id])
    quelle = SimpleNamespace(device_id=QUELLE, saecke=(15.0, 12.5, 0.8))
    monkeypatch.setattr(quellenziele, "brennstoff", lambda _c: [quelle])

    assert brennstofflauf.kennungen(None) == {
        "A-befund-brennstoff": "sensor",
        "A-brennstoff-energie": "sensor",
        "A-brennstoffvorrat": "number",
        "A-brennstoff-fuellmenge": "number",
        "B-befund-brennstoff": "sensor",
        "B-brennstoff-energie": "sensor",
        "B-brennstoffvorrat": "number",
        "B-brennstoff-heizwert": "number",
        "C-befund-brennstoff": "sensor",
        "C-brennstoff-energie": "sensor",
        "C-brennstoffvorrat": "number",
        f"{QUELLE}-brennstoff-sack-15000": "button",
        f"{QUELLE}-brennstoff-sack-12500": "button",
        f"{QUELLE}-brennstoff-sack-800": "button",
    }


def test_quelle_je_feld():
    saecke = {
        f"{QUELLE}-brennstoff-sack-15000",
        f"{QUELLE}-brennstoffvorrat",
        f"{QUELLE}-befund-brennstoff",
        f"{QUELLE}-brennstoff-energie",
    }
    reinigung = {
        f"{QUELLE}-befund-pflege-reinigung",
        f"{QUELLE}-pflege-reinigung-zuletzt",
        f"{QUELLE}-pflege-reinigung-erledigt",
        f"{QUELLE}-pflege-reinigung-rest",
    }
    assert quellenziele.kennungen(QUELLE, (15.0,), 500.0) == saecke | reinigung
    assert quellenziele.kennungen(QUELLE, (15.0,), None) == saecke
    assert quellenziele.kennungen(QUELLE, (), 500.0) == reinigung
    assert quellenziele.kennungen(QUELLE, (), None) == set()


def test_die_reinigung_einer_quelle_liest_nichts_an_der_steuerung(monkeypatch):
    """Ihr Schlüssel ist keine Adresse der Steuerung; sonst fiele der ganze Abruf des Befunds aus."""
    quelle = quellenziele.QuellenZiel("quelle:q1", QUELLE, "Ofen", "q1", reinigung_h=500.0)
    monkeypatch.setattr(quellenziele, "quellen", lambda _c: [quelle])

    assert pflegelauf.abruf(SimpleNamespace(data={"devices": []})) == set()
