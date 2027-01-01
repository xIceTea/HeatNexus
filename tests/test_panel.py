"""Aufbau der eigenen Oberfläche.

Die Aufteilung entsteht aus Geräte- und Entitätsliste, also aus reinen
Funktionen – prüfbar ohne Anlage und ohne laufende Home-Assistant-Instanz.

Der Anlass für diese Tests: In 1.0.0 blieb die Oberfläche halb leer, weil die
Aufteilung berechnet wurde, während die Anlage noch eingelesen wurde. Die
Entitäten waren da, ihre Werte noch nicht – und ein fehlender Wert schloss die
Zeile aus. Genau das prüft `test_zeilen_entstehen_auch_ohne_werte`.
"""

from __future__ import annotations

from collections import Counter
import re

import pytest

from .conftest import auf_englisch, requires_ha, zurueck_auf_deutsch

pytestmark = requires_ha()


@pytest.fixture(scope="module")
def panel():
    from custom_components.heatnexus import panel as modul

    return modul


def entitaet(entity_id: str, name: str, **rest):
    """Ein Registry-Eintrag in der Form, die `dashboard.anlagen_lesen` liefert."""
    eintrag = {
        "entity_id": entity_id,
        "name": name,
        "kategorie": None,
        "bereich": entity_id.split(".")[0],
        "hat_wert": True,
        "wert": None,
        "state_class": None,
    }
    eintrag.update(rest)
    return eintrag


def anlage(*teile):
    return {"name": "Heizhaus", "teile": list(teile)}


def teil(name: str, fct_type: int, entitaeten: list):
    return {
        "name": name,
        "id": f"geraet_{name}",
        "anlage_id": "steuerung",
        "fct_type": fct_type,
        "rang": 0,
        "symbol": "mdi:fire",
        "entitaeten": entitaeten,
    }


@pytest.fixture
def kessel_und_heizkreis():
    kessel = teil(
        "PuroWIN",
        25,
        [
            entitaet("sensor.kesseltemperatur_ist", "Kesseltemperatur Ist"),
            entitaet("sensor.betriebsphase", "Betriebsphase"),
            entitaet("sensor.kesselleistung", "Kesselleistung"),
            entitaet("button.serviceausbrand", "Serviceausbrand"),
            entitaet("switch.ww_einmalladung", "WW Einmalladung"),
            entitaet("sensor.meldung_klartext", "Meldung Klartext", kategorie="diagnostic"),
        ],
    )
    heizkreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet("climate.umlz_heizkreis", "UMLZ HEIZKREIS"),
            entitaet("sensor.aussentemperatur", "Außentemperatur"),
            entitaet("sensor.vorlauftemperatur_ist", "Vorlauftemperatur Ist"),
            entitaet("sensor.warmwasser_ist", "Warmwasser Ist-Temperatur"),
            entitaet("sensor.warmwasser_soll", "Warmwasser Soll-Temperatur"),
            entitaet("binary_sensor.ww_zirkulationspumpe", "WW-Zirkulationspumpe"),
        ],
    )
    return anlage(kessel, heizkreis)


# ---------------------------------------------------------------------------
# Der Fehler aus 1.0.0
# ---------------------------------------------------------------------------
def test_zeilen_entstehen_auch_ohne_werte(panel, kessel_und_heizkreis):
    """Ohne Wert darf keine Zeile wegfallen – sonst bleibt die Seite leer.

    Beim ersten Aufbau läuft der Vollabzug noch; die Entitäten stehen schon in
    der Registry, ihre Werte kommen erst mit dem nächsten Abruf.
    """
    for anlagenteil in kessel_und_heizkreis["teile"]:
        for e in anlagenteil["entitaeten"]:
            e["hat_wert"] = False

    daten = panel.anlage_daten(kessel_und_heizkreis)

    assert daten["kennwerte"], "Kennwerte fehlen, obwohl die Entitäten existieren"
    assert daten["status"], "Systemstatus fehlt, obwohl die Entitäten existieren"
    assert daten["warmwasser"], "Warmwasser fehlt, obwohl die Entitäten existieren"
    assert daten["heizkreise"], "Heizkreis fehlt, obwohl das Thermostat existiert"
    assert daten["schnellzugriff"], "Schnellzugriff fehlt"


def test_die_oberflaeche_findet_auch_ohne_deutsche_namen(panel):
    """Der eigentliche Zweck der kanonischen Schlüssel.

    Liefert die Anlage ihre Namen in einer anderen Sprache, greift kein
    einziges Muster mehr. Die Adresse bleibt dieselbe – also muss die
    Aufteilung allein daraus entstehen können. Ohne diesen Nachweis fiele die
    Umstellung erst auf, wenn jemand die zweite Sprache einschaltet, und dann
    nur als leere Karte ohne Fehlermeldung.
    """
    kessel = teil(
        "PuroWIN",
        25,
        [
            entitaet(
                "sensor.boiler_temperature",
                "Boiler temperature",
                schluessel="boiler_temperature",
            ),
            entitaet("sensor.operating_phase", "Operating phase", schluessel="operating_phase"),
            entitaet("sensor.boiler_power", "Boiler output", schluessel="boiler_power"),
            entitaet(
                "sensor.outdoor_temperature",
                "Outdoor temperature",
                schluessel="outdoor_temperature",
            ),
        ],
    )

    daten = panel.anlage_daten(anlage(kessel))

    assert [k["untertitel"] for k in daten["kennwerte"]] == ["Kesseltemperatur"]
    assert [z["titel"] for z in daten["status"]] == [
        "Betriebszustand",
        "Außentemperatur",
        "Kesselleistung",
    ]
    assert daten["aussentemperatur"] == "sensor.outdoor_temperature"
    assert "sensor.boiler_temperature" in daten["verlauf"]


def test_die_laufzeit_verdraengt_den_betriebszustand_nicht(panel):
    """Beide sitzen auf derselben Adresse, gesucht ist die Betriebsphase.

    Die Ableitung stand alphabetisch vor ihrer Quelle und hatte einen Wert –
    damit gewann sie die Zeile, und der Betriebszustand zeigte Minuten.
    """
    kessel = teil(
        "PuroWIN",
        25,
        [
            entitaet(
                "sensor.aktuelle_laufzeit",
                "Aktuelle Laufzeit",
                schluessel="operating_phase_runtime",
            ),
            entitaet("sensor.betriebsphase", "Betriebsphase", schluessel="operating_phase"),
        ],
    )

    zeilen = {z["titel"]: z["entity"] for z in panel.anlage_daten(anlage(kessel))["status"]}

    assert zeilen["Betriebszustand"] == "sensor.betriebsphase"


def test_die_stoerung_nennt_ihren_melder(panel):
    """Der Klartext sagt was, der Ja/Nein-Sensor daneben sagt ob."""
    kessel = teil(
        "PuroWIN",
        25,
        [
            entitaet("sensor.meldung_klartext", "Meldung Klartext", kategorie="diagnostic"),
            entitaet(
                "binary_sensor.stoerung_gemeldet",
                "Störung gemeldet",
                kategorie="diagnostic",
            ),
        ],
    )

    stoerungen = panel.anlage_daten(anlage(kessel))["stoerungen"]

    assert stoerungen == [
        {
            "entity": "sensor.meldung_klartext",
            "titel": "Meldung Klartext",
            "melder": "binary_sensor.stoerung_gemeldet",
        }
    ]


def test_ohne_melder_bleibt_die_stoerung_bestehen(panel):
    """Ein Erkennungsstand von vor dem Ja/Nein-Sensor führt ihn nicht."""
    kessel = teil(
        "PuroWIN",
        25,
        [entitaet("sensor.meldung_klartext", "Meldung Klartext", kategorie="diagnostic")],
    )

    stoerungen = panel.anlage_daten(anlage(kessel))["stoerungen"]

    assert stoerungen[0]["melder"] is None


def test_wert_hat_vorrang_vor_wertloser_entitaet(panel):
    """Gibt es beide, gewinnt die Entität mit Wert."""
    anlagenteil = teil(
        "PuroWIN",
        25,
        [
            entitaet("sensor.alt", "Kesseltemperatur Ist", hat_wert=False),
            entitaet("sensor.neu", "Kesseltemperatur Ist", hat_wert=True),
        ],
    )
    treffer = panel.erster(anlagenteil["entitaeten"], r"kesseltemperatur ist")
    assert treffer["entity_id"] == "sensor.neu"


# ---------------------------------------------------------------------------
# Warmwasser hängt am Heizkreis, nicht an einem eigenen Anlagenteil
# ---------------------------------------------------------------------------
def test_warmwasser_wird_am_heizkreis_gefunden(panel, kessel_und_heizkreis):
    daten = panel.anlage_daten(kessel_und_heizkreis)
    namen = [w["titel"] for w in daten["warmwasser"]]
    assert "Warmwasser Ist-Temperatur" in namen
    assert "WW-Zirkulationspumpe" in namen


def test_ohne_warmwasser_bleibt_die_karte_leer(panel):
    """Ein Heizkreis ohne Warmwasserbereitung darf nichts vortäuschen."""
    ohne = anlage(
        teil(
            "Südbau",
            14,
            [
                entitaet("climate.hebebuehne", "Südbau"),
                entitaet("sensor.vorlauftemperatur_ist", "Vorlauftemperatur Ist"),
            ],
        )
    )
    assert panel.anlage_daten(ohne)["warmwasser"] == []


def test_reine_parameter_beweisen_kein_warmwasser(panel):
    """Der Fehler aus 1.1.0-beta.1: Das Heizhaus zeigte eine Warmwasserkarte.

    Ein Heizkreis führt die Warmwasser-*Parameter* auch dann, wenn kein
    Speicher daran hängt – gemessen wird dort aber nichts, und „WW-Kreis"
    steht auf 0. Genau so meldet es die Anlage im Heizhaus.
    """
    ohne = anlage(
        teil(
            "Südbau",
            14,
            [
                entitaet("climate.hebebuehne", "Südbau"),
                entitaet("number.ww_ueberhoehung", "WW-Überhöhung"),
                entitaet("binary_sensor.ww_ladepumpe", "WW-Ladepumpe"),
                entitaet("number.ww_ladevorrang", "WW-Ladung max. Ladevorrang"),
                entitaet("sensor.ww_kreis", "WW-Kreis", wert=0.0),
            ],
        )
    )
    assert panel.anlage_daten(ohne)["warmwasser"] == []


def test_gemeldeter_warmwasserkreis_genuegt(panel):
    """Meldet die Anlage den Kreis, gibt es ihn – auch ohne eigenen Istwert."""
    mit = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet("climate.umlz", "UMLZ HEIZKREIS"),
                entitaet("sensor.ww_kreis", "WW-Kreis", wert=1.0),
                entitaet("binary_sensor.ww_ladepumpe", "WW-Ladepumpe"),
            ],
        )
    )
    assert panel.anlage_daten(mit)["warmwasser"]


def test_warmwasserzeilen_nennen_den_heizkreis_nur_bei_gleichem_titel(panel):
    def kreis(name: str, *mehr):
        soll = entitaet(f"sensor.{name.lower()}_ww_soll", "Warmwasser Soll-Temperatur")
        return teil(name, 14, [entitaet(f"climate.{name.lower()}", name), soll, *mehr])

    ist = entitaet("sensor.hk2_ww_ist", "Warmwasser Ist-Temperatur")
    zwei = panel.anlage_daten(anlage(kreis("HK2", ist), kreis("HK3")))["warmwasser"]
    assert {z["entity"]: z.get("anlagenteil") for z in zwei} == {
        "sensor.hk2_ww_soll": "HK2",
        "sensor.hk2_ww_ist": None,
        "sensor.hk3_ww_soll": "HK3",
    }
    einer = panel.anlage_daten(anlage(kreis("HK2", ist)))["warmwasser"]
    assert not any("anlagenteil" in z for z in einer)


def test_die_warmwasserkarte_zeigt_jeden_speicher_mit_namen(panel):
    """Die Grenze gilt je Warmwasserkreis; Zähler ohne eigenen Speicher teilen sich eine."""
    namen = (
        "Warmwasser Ist-Temperatur",
        "Warmwasser Soll-Temperatur",
        "WW-Ladepumpe",
        "WW-Programm",
    )
    namen += ("Zirkulationspumpe", "Zirkulation Sollwert", "WW-Zirkulation Laufzeit")

    def kreis(name: str):
        return teil(name, 14, [entitaet(f"sensor.{name}_{i}", n) for i, n in enumerate(namen)])

    def zaehler(name: str):
        werte = [entitaet(f"sensor.{name}_{i}", f"Zähler {i} Warmwasser") for i in range(4)]
        return teil(name, 7, werte)

    zeilen = panel.anlage_daten(anlage(zaehler("wp1"), zaehler("wp2"), kreis("hk1"), kreis("hk2")))
    je_teil = Counter(z["entity"].split(".")[1].split("_")[0] for z in zeilen["warmwasser"])
    assert je_teil == {"wp1": 4, "wp2": 2, "hk1": 6, "hk2": 6}
    assert {z.get("anlagenteil") for z in zeilen["warmwasser"]} == {"wp1", "wp2", "hk1", "hk2"}


def test_abgas_rezirkulation_ist_kein_warmwasser(panel):
    """„Rezirkulation" enthält „Zirkulation" – ohne Wortgrenze zählte sie mit."""
    kessel = anlage(
        teil(
            "PuroWIN",
            25,
            [
                entitaet("sensor.warmwasser_ist", "Warmwasser Ist-Temperatur"),
                entitaet("sensor.abgas_rezirkulation", "Abgas-Rezirkulation"),
            ],
        )
    )
    namen = [w["titel"] for w in panel.anlage_daten(kessel)["warmwasser"]]
    assert "Abgas-Rezirkulation" not in namen


def test_thermostat_zaehlt_nicht_als_warmwasser(panel):
    """Ein Heizkreis namens „Warmwasser" ist trotzdem ein Heizkreis."""
    seltsam = anlage(teil("Warmwasser Nord", 14, [entitaet("climate.ww_nord", "Warmwasser Nord")]))
    daten = panel.anlage_daten(seltsam)
    assert daten["warmwasser"] == []
    assert daten["heizkreise"][0]["entity"] == "climate.ww_nord"


# ---------------------------------------------------------------------------
# Reiter „Steuerung" und „Wartung"
# ---------------------------------------------------------------------------
def test_steuerung_findet_heizkreis_und_warmwasser(panel, kessel_und_heizkreis):
    steuerung = panel.anlage_daten(kessel_und_heizkreis)["steuerung"]
    assert steuerung["heizkreise"][0]["entity"] == "climate.umlz_heizkreis"
    assert steuerung["warmwasser"]["ist"] == "sensor.warmwasser_ist"
    assert steuerung["warmwasser"]["laden"] == "switch.ww_einmalladung"


def test_steuerung_ohne_warmwasser_bleibt_leer(panel):
    ohne = anlage(teil("Südbau", 14, [entitaet("climate.hebebuehne", "Südbau")]))
    assert panel.anlage_daten(ohne)["steuerung"]["warmwasser"] is None


def test_steuerung_nimmt_die_betriebswahl_des_kreises(panel):
    mit = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet("climate.umlz", "UMLZ HEIZKREIS"),
                entitaet("select.betriebswahl", "Betriebswahl"),
                entitaet("sensor.heizprogramm", "Heizprogramm 1"),
            ],
        )
    )
    kreis = panel.anlage_daten(mit)["steuerung"]["heizkreise"][0]
    assert kreis["betriebswahl"] == "select.betriebswahl"
    assert kreis["programm"] == "sensor.heizprogramm"


def test_heizkreiskarte_zeigt_nur_heizprogramme(panel):
    """Übersetzte Namen ordnen das WW- und das Zirkulationsprogramm vor „Program 1“ ein."""
    kreis = teil(
        "HK",
        14,
        [
            entitaet("climate.hk", "HK"),
            entitaet("sensor.zirkulation", "WW-Zirkulationsprogramm", adresse="5/64"),
            entitaet("sensor.ww", "WW-Programm", adresse="5/61"),
            entitaet("sensor.programm_1", "Programm 1", adresse="3/61"),
            entitaet("sensor.programm_2", "Programm 2", adresse="3/62"),
            entitaet(
                "select.wahl", "Betriebswahl", adresse="3/50", optionen={1: "Tag", 2: "Nacht"}
            ),
        ],
    )
    karte = panel.anlage_daten(anlage(kreis))["steuerung"]["heizkreise"][0]
    assert karte["programm"] == "sensor.programm_1"
    assert [(p["entity"], p["wirkung"]["muster"]) for p in karte["programme"]] == [
        ("sensor.programm_1", "tag"),
        ("sensor.programm_2", "nacht"),
    ]


@pytest.mark.parametrize("adressen", [("5/64", "5/61"), (None, None)])
def test_warmwasserkarte_zeigt_nicht_das_zirkulationsprogramm(panel, adressen):
    kreis = teil(
        "HK",
        14,
        [
            entitaet("climate.hk", "HK"),
            entitaet("sensor.zirkulation", "WW-Zirkulationsprogramm", adresse=adressen[0]),
            entitaet("sensor.ww", "WW-Programm", adresse=adressen[1]),
            entitaet("sensor.ww_ist", "Warmwasser Ist-Temperatur"),
        ],
    )
    karte = panel.anlage_daten(anlage(kreis))["steuerung"]["warmwasser"]
    assert karte["programm"] == "sensor.ww"


def test_warmwasserkarte_nimmt_den_sollwert_des_kreises_mit_speicher(panel):
    """Auch ein Kreis ohne Speicher meldet einen Warmwasser-Sollwert."""
    ohne = teil("HK2", 14, [entitaet("sensor.hk2_soll", "Warmwasser Soll-Temperatur")])
    mit = teil(
        "HK3",
        14,
        [
            entitaet("sensor.hk3_soll", "Warmwasser Soll-Temperatur"),
            entitaet("sensor.hk3_ist", "Warmwasser Ist-Temperatur"),
        ],
    )
    karte = panel.anlage_daten(anlage(ohne, mit))["steuerung"]["warmwasser"]
    assert (karte["ist"], karte["soll"]) == ("sensor.hk3_ist", "sensor.hk3_soll")


def test_kesselkarte_nennt_bei_gleichem_titel_den_kessel(panel):
    nord = teil("Nord", 25, [entitaet("button.nord", "Reinigung durchgeführt")])
    sued = teil(
        "Süd",
        25,
        [
            entitaet("button.sued", "Reinigung durchgeführt"),
            entitaet("button.ausbrand", "Serviceausbrand"),
        ],
    )
    karten = panel.anlage_daten(anlage(nord, sued))["steuerung"]["kessel"]
    assert {k["entity"]: k.get("anlagenteil") for k in karten} == {
        "button.nord": "Nord",
        "button.sued": "Süd",
        "button.ausbrand": None,
    }


def test_lagerraumkarte_zeigt_den_kessel_ihrer_taste(panel):
    nord = teil("Nord", 25, [entitaet("sensor.nord", "Betriebsphase")])
    sued = teil(
        "Süd",
        25,
        [
            entitaet("sensor.sued", "Betriebsphase"),
            entitaet("button.anfordern", "Lagerraumbefüllung anfordern"),
        ],
    )
    karte = panel.anlage_daten(anlage(nord, sued))["steuerung"]["lagerraum"]
    assert [z["entity"] for z in karte["zeilen"]] == ["sensor.sued"]


def test_ohne_erklaerungen_bleibt_kein_fragezeichen(panel):
    puffer = teil(
        "Puffer",
        15,
        [entitaet("select.p", "Betriebswahl", adresse="20/15", schluessel="buffer_mode_selection")],
    )
    pumpe = teil("WP", 31, [entitaet("select.sm", "Silentmode", adresse="50/11")])
    wasser = teil(
        "Warmwasser",
        2,
        [
            entitaet("sensor.ww", "Warmwasser Ist-Temperatur", adresse="0/4"),
            entitaet("select.ww", "Betriebswahl", adresse="58/38"),
        ],
    )
    daten = panel.anlage_daten(anlage(puffer, pumpe, wasser))
    assert daten["steuerung"]["warmwasser"]["betriebswahl_hilfe"]
    panel._ohne_hilfe(daten)
    steuerung = daten["steuerung"]
    assert "betriebswahl_hilfe" not in steuerung["warmwasser"]
    assert "betriebswahl_hilfe" not in steuerung["puffer"][0]
    assert "silentmode_hilfe" not in steuerung["waermepumpen"][0]


def test_warmwasser_erkennt_standby_in_der_sprache_der_anlage(panel):
    wahl = entitaet("select.ww", "Operating mode selection", adresse="58/38")
    wahl["optionen"] = {1: "Stand-by", 2: "Automatic"}
    wasser = teil("DHW", 2, [entitaet("sensor.ww", "WW-Temperatur aktueller Wert"), wahl])
    muster = panel.anlage_daten(anlage(wasser))["steuerung"]["warmwasser"]["betriebswahl_aus"]
    assert re.search(muster, "Stand-by", re.IGNORECASE)
    assert not re.search(muster, "Automatic", re.IGNORECASE)


def test_steuerung_findet_die_einsteller_von_eco_und_comfort(panel):
    """Ohne sie fehlen Eco, Comfort und die Taste zum Beenden.

    Die Erkennung benennt `3/4` und `2/10` in „Eco/Comfort …" um.
    """
    mit = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet("climate.umlz", "UMLZ HEIZKREIS"),
                entitaet("number.dauer", "Eco/Comfort Dauer"),
                entitaet("number.temperatur", "Eco/Comfort Temperatur"),
            ],
        )
    )
    kreis = panel.anlage_daten(mit)["steuerung"]["heizkreise"][0]
    assert kreis["uebersteuerung_dauer"] == "number.dauer"
    assert kreis["uebersteuerung_temperatur"] == "number.temperatur"


def test_wartung_trennt_restlaufzeit_von_zaehler(panel):
    anlagenteil = teil(
        "PuroWIN",
        25,
        [
            entitaet("sensor.laufzeit_asche", "Laufzeit bis Ascheentleerung"),
            entitaet("sensor.betriebsstunden", "Betriebsstunden", state_class="total_increasing"),
            entitaet("sensor.vorratsbehaelter", "Vorratsbehälter"),
        ],
    )
    wartung = panel.anlage_daten(anlage(anlagenteil))["wartung"]
    assert [z["titel"] for z in wartung["restlaufzeiten"]] == ["Laufzeit bis Ascheentleerung"]
    assert [z["titel"] for z in wartung["zaehler"]] == ["Betriebsstunden"]
    assert [z["titel"] for z in wartung["brennstoff"]] == ["Vorratsbehälter"]


def test_wartung_nennt_je_zeile_das_geraet(panel):
    """Die Karten Pflege und Brennstoff ordnen eine Zeile über die Kennung des Geräts zu."""
    anlagenteil = teil(
        "PuroWIN", 25, [entitaet("sensor.laufzeit_asche", "Laufzeit bis Ascheentleerung")]
    )
    anlagenteil["kennung"] = "SN1-25-0"
    wartung = panel.anlage_daten(anlage(anlagenteil))["wartung"]
    assert [z["geraet"] for z in wartung["restlaufzeiten"]] == ["SN1-25-0"]


def test_wartung_bringt_die_taste_des_vorratsbehaelters_mit(panel):
    """Nur die Taste an `43/45` zählt; eine andere Taste oder derselbe Name ohne Adresse nicht."""
    anlagenteil = teil(
        "BioWIN",
        9,
        [
            entitaet(
                "button.befuellt", "Vorratsbehälter befüllt", adresse="43/45", kategorie="config"
            ),
            entitaet(
                "button.reinigung", "Reinigung bestätigen", adresse="39/94", kategorie="config"
            ),
            entitaet(
                "number.befuellt", "Vorratsbehälter befüllt", adresse="43/45", kategorie="config"
            ),
        ],
    )
    anlagenteil["kennung"] = "SN1-9-0"
    wartung = panel.anlage_daten(anlage(anlagenteil))["wartung"]
    assert wartung["tasten"] == [
        {"entity": "button.befuellt", "titel": "Vorratsbehälter befüllt", "geraet": "SN1-9-0"}
    ]


def test_die_anlage_nennt_die_geraete_fuer_die_service_und_werksebene(panel):
    """Nur Funktionen mit Service- oder Werksebene laut Herstellerliste; Steuerung und LON-Knoten führen keine."""
    kessel = {**teil("BioWIN", 9, []), "kennung": "SN1-9-0"}
    steuerung = {**teil("InfoWIN Touch", 0, []), "kennung": "SN1", "fct_type": None}
    ohne_kennung = teil("Wärmepumpe", 7, [])
    lon_knoten = {**teil("Knoten 90", -1, []), "kennung": "SN1-90-32"}
    daten = panel.anlage_daten(anlage(kessel, steuerung, ohne_kennung, lon_knoten))
    assert daten["geraete"] == [{"kennung": "SN1-9-0", "name": "BioWIN"}]
    assert "geraete" not in daten["wartung"]


# ---------------------------------------------------------------------------
# Zeitprogramme
# ---------------------------------------------------------------------------
def _kreis_mit_programmen():
    return anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet("climate.umlz", "UMLZ HEIZKREIS"),
                entitaet("select.betriebswahl", "Betriebswahl", adresse="3/50"),
                entitaet("sensor.programm_2", "Programm 2", adresse="3/62"),
                entitaet("sensor.programm_3", "Programm 3", adresse="3/63"),
            ],
        )
    )


def test_ein_heizprogramm_nennt_seine_betriebswahl(panel):
    """Sonst sieht man der Karte nicht an, ob dieses Programm gerade gilt."""
    programme = panel.anlage_daten(_kreis_mit_programmen())["zeitprogramme"]
    karte = next(p for p in programme if p["titel"] == "Programm 2")

    assert karte["wirkung"]["entity"] == "select.betriebswahl"
    assert karte["wirkung"]["muster"] == "programm 2"


BETRIEBSWAHL_TEXTE = {0: "Standby", 1: "Programm 1", 2: "Programm 2", 3: "Programm 3"}


def _kreis_mit_texten(betriebswahl_bereich: str = "select"):
    return anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet(
                    f"{betriebswahl_bereich}.betriebswahl",
                    "Betriebswahl",
                    adresse="3/50",
                    optionen=BETRIEBSWAHL_TEXTE,
                ),
                entitaet("sensor.programm_2", "Programm 2", adresse="3/62"),
                entitaet("sensor.ww_programm", "WW-Programm", adresse="5/61"),
            ],
        )
    )


def test_ein_heizprogramm_nennt_sein_ziel(panel):
    """Die Taste „Aktivieren" braucht den Optionstext so, wie die Auswahl ihn führt."""
    programme = {p["titel"]: p for p in panel.anlage_daten(_kreis_mit_texten())["zeitprogramme"]}

    wirkung = programme["Programm 2"]["wirkung"]
    assert wirkung["ziel"] == "Programm 2"
    assert wirkung["wahl_name"] == "Betriebswahl"


def test_das_ww_programm_hat_kein_ziel(panel):
    """Es gilt in jeder Betriebswahl außer Standby; es gibt keinen einzelnen Eintrag."""
    programme = {p["titel"]: p for p in panel.anlage_daten(_kreis_mit_texten())["zeitprogramme"]}

    assert "ziel" not in programme["WW-Programm"]["wirkung"]


def test_eine_schreibgeschuetzte_betriebswahl_hat_kein_ziel(panel):
    programme = {
        p["titel"]: p for p in panel.anlage_daten(_kreis_mit_texten("sensor"))["zeitprogramme"]
    }

    assert "ziel" not in programme["Programm 2"]["wirkung"]


def test_ohne_optionstext_gibt_es_kein_ziel(panel):
    """Der Ersatztext ist geraten; auf ihn schaltet die Taste nicht."""
    programme = panel.anlage_daten(_kreis_mit_programmen())["zeitprogramme"]
    karte = next(p for p in programme if p["titel"] == "Programm 2")

    assert "ziel" not in karte["wirkung"]


def test_der_hinweis_zum_heizprogramm_steht_im_woerterbuch(panel):
    """Ein Text mit eingesetztem Namen träfe keinen Eintrag und bliebe deutsch."""
    from custom_components.heatnexus.texte import Woerterbuch

    programme = panel.anlage_daten(_kreis_mit_programmen())["zeitprogramme"]
    hinweis = next(p for p in programme if p["titel"] == "Programm 2")["wirkung"]["hinweis"]

    assert Woerterbuch("en")(hinweis) != hinweis


def test_das_ww_programm_gilt_ausserhalb_von_standby(panel):
    """„WW-Betrieb" heißt nur Warmwasser, „Programm 1–3" Heizung und Warmwasser.

    Übrig bleibt Standby: Dort nimmt der Kreis nicht einmal einen Ladebefehl an.
    """
    mit = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet("select.betriebswahl", "Betriebswahl", adresse="3/50"),
                entitaet("sensor.ww_programm", "WW-Programm", adresse="5/61"),
            ],
        )
    )
    (karte,) = panel.anlage_daten(mit)["zeitprogramme"]

    assert karte["wirkung"]["entity"] == "select.betriebswahl"
    # Im Absenkbetrieb lädt der Heizkreis kein Warmwasser, wie in der Übersicht.
    assert karte["wirkung"]["muster_nicht"] == ["standby", "absenkbetrieb"]
    assert "Standby" in karte["wirkung"]["hinweis"]
    # Ohne Namen stünde unter „Zeitprogramme“ nur „Nicht aktiv · Standby“.
    assert karte["wirkung"]["wahl_name"] == "Betriebswahl"


ENGLISCHE_BETRIEBSWAHL = {0: "Stand-by", 1: "Program 1", 2: "Program 2", 3: "Program 3"}


def test_die_wirkung_folgt_dem_auswahltext_der_gewaehlten_sprache(panel):
    """Mit übersetzten Datenpunkten trifft kein deutsches Wort den Zustand."""
    kreis = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet(
                    "select.betriebswahl",
                    "Operating mode",
                    adresse="3/50",
                    schluessel="mode_selection",
                    optionen=ENGLISCHE_BETRIEBSWAHL,
                ),
                entitaet("sensor.programm_2", "Programm 2", adresse="3/62"),
                entitaet("sensor.ww_programm", "WW-Programm", adresse="5/61"),
            ],
        )
    )
    programme = {p["titel"]: p for p in panel.anlage_daten(kreis)["zeitprogramme"]}

    assert programme["Programm 2"]["wirkung"]["muster"] == "program 2"
    assert programme["WW-Programm"]["wirkung"]["muster_nicht"][0] == "stand-by"


def test_ein_umbenanntes_heizprogramm_behaelt_seine_betriebswahl(panel):
    """Zugeordnet wird über die Adresse, nicht über den Namen."""
    kreis = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet(
                    "select.betriebswahl",
                    "Betriebswahl",
                    adresse="3/50",
                    optionen={1: "Programm 1", 2: "Programm 2", 3: "Programm 3"},
                ),
                entitaet("sensor.programm_2", "Programm 2 Wochenende", adresse="3/62"),
            ],
        )
    )
    (karte,) = panel.anlage_daten(kreis)["zeitprogramme"]

    assert karte["wirkung"]["muster"] == "programm 2"


def test_die_pufferwirkung_folgt_dem_auswahltext(panel):
    puffer = teil(
        "B-PLMi PUFFER",
        16,
        [
            entitaet("sensor.pufferprogramm", "Zeitprogramm"),
            entitaet(
                "select.puffer_betriebswahl",
                "Betriebswahl",
                schluessel="buffer_mode_selection",
                optionen={0: "Stand-by", 4: "Auto with time program"},
            ),
        ],
    )
    (karte,) = panel.anlage_daten(anlage(puffer))["zeitprogramme"]

    assert karte["wirkung"]["muster"] == "auto with time program"
    assert karte["wirkung"]["ziel"] == "Auto with time program"
    assert karte["gruppe"] == "puffer"
    assert karte["art"] == "wasser"


@pytest.mark.parametrize("fct_type", [21, 4])
def test_pufferspeicher_und_kaskade_nennen_die_betriebswahl_des_pufferprogramms(panel, fct_type):
    """Auch dort gilt `4/82` nur, wenn `20/15` auf „Auto mit Zeitprogramm“ steht."""
    puffer = teil(
        "Buffervat schuur",
        fct_type,
        [
            entitaet("sensor.zeitprogramm", "Zeitprogramm", adresse="4/82"),
            entitaet(
                "select.betriebswahl",
                "Betriebswahl",
                adresse="20/15",
                schluessel="buffer_mode_selection",
                optionen={1: "Automatikbetrieb", 3: "Pufferbetrieb", 4: "Auto mit Zeitprogramm"},
            ),
        ],
    )
    (karte,) = panel.anlage_daten(anlage(puffer))["zeitprogramme"]

    assert karte["wirkung"]["entity"] == "select.betriebswahl"
    assert karte["wirkung"]["muster"] == "auto mit zeitprogramm"
    assert karte["wirkung"]["ziel"] == "Auto mit Zeitprogramm"
    assert karte["wirkung"]["wahl_name"] == "Betriebswahl"
    assert karte["gruppe"] == "puffer"


def test_das_stromtarifprogramm_fuehrt_tarife_statt_temperaturen(panel):
    """`54/7` trägt die Art „tarif“; die Oberfläche zeigt es nur an."""
    hybrid = teil(
        "Hybridmanager",
        26,
        [entitaet("sensor.zeitprogramm_stromtarife", "Zeitprogramm Stromtarife", adresse="54/7")],
    )
    (karte,) = panel.anlage_daten(anlage(hybrid))["zeitprogramme"]

    assert karte["art"] == "tarif"
    assert "gruppe" not in karte
    assert "wirkung" not in karte


@pytest.mark.parametrize(
    ("adresse", "art"),
    [("50/14", "schalt"), ("59/95", "schalt"), ("54/15", "wasser"), ("54/7", "tarif")],
)
def test_die_art_eines_programms_folgt_seiner_adresse(panel, adresse, art):
    """Ob Ein/Aus, Tarif oder Temperatur, sagt die Adresse; eine 0 kann alles drei sein."""
    pumpe = teil(
        "Wärmepumpe", 27, [entitaet("sensor.zeitprogramm", "Zeitprogramm", adresse=adresse)]
    )
    (karte,) = panel.anlage_daten(anlage(pumpe))["zeitprogramme"]

    assert karte["art"] == art


def test_gleich_benannte_anlagenteile_nennen_ihr_modell(panel):
    """Drei Geräte „AeroWIN“ an einer Steuerung: Erst das Modell unterscheidet ihre Karten."""

    def pumpe(kennung: str, modell: str | None):
        programm = entitaet(f"sensor.{kennung}", "Zeitprogramm Silentmode", adresse="50/14")
        return {**teil("AeroWIN", 7, [programm]), "id": kennung, "modell": modell}

    kreis = {**teil("HK", 14, [entitaet("sensor.hk", "Zeitprogramm")]), "modell": "Heizkreis"}
    programme = panel.anlage_daten(
        anlage(pumpe("evo", "AeroWIN EVO Wärmepumpe"), pumpe("aw", "AeroWIN Wärmepumpe"), kreis)
    )["zeitprogramme"]

    assert {p["entity"]: p.get("geraet") for p in programme} == {
        "sensor.evo": "AeroWIN EVO Wärmepumpe",
        "sensor.aw": "AeroWIN Wärmepumpe",
        "sensor.hk": None,
    }


def test_die_zeitsteuerung_der_zirkulation_ist_ein_schaltprogramm(panel):
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [entitaet("sensor.zirkulation", "WW-Zirkulationsprogramm", adresse="5/65")],
    )
    (karte,) = panel.anlage_daten(anlage(kreis))["zeitprogramme"]

    assert karte["gruppe"] == "zirkulation"
    assert karte["art"] == "schalt"


def test_das_zirkulationsprogramm_fuehrt_die_laufzeiten_der_pumpe(panel):
    """Zeitsteuerung taktet mit Ein- und Ausschaltzeit, Temperatursteuerung nur mit der Ausschaltzeit."""
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet(
                "sensor.zeit",
                "WW-Zirkulationsprogramm",
                adresse="5/65",
                schluessel="dhw_circulation_program_time",
            ),
            entitaet(
                "sensor.temperatur",
                "WW-Zirkulationsprogramm",
                adresse="5/64",
                schluessel="dhw_circulation_program_temperature",
            ),
            entitaet("sensor.ww_programm", "WW-Programm", adresse="5/61"),
            entitaet("number.ein", "WW-Zirkulation Einschaltzeit", adresse="5/70"),
            entitaet("number.aus", "WW-Zirkulation Ausschaltzeit", adresse="5/71"),
        ],
    )
    programme = {p["entity"]: p for p in panel.anlage_daten(anlage(kreis))["zeitprogramme"]}

    ein = {"entity": "number.ein", "titel": "Einschaltzeit"}
    aus = {"entity": "number.aus", "titel": "Ausschaltzeit"}
    assert programme["sensor.zeit"]["laufzeiten"] == [ein, aus]
    assert programme["sensor.temperatur"]["laufzeiten"] == [aus]
    assert "laufzeiten" not in programme["sensor.ww_programm"]


def _kreis_mit_allen_programmen():
    return teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet(
                "select.betriebswahl", "Betriebswahl", adresse="3/50", optionen=BETRIEBSWAHL_TEXTE
            ),
            entitaet("sensor.programm_1", "Programm 1", adresse="3/61"),
            entitaet("sensor.programm_3", "Programm 3", adresse="3/63"),
            entitaet("sensor.vorlauf_2", "Programm 2 Vorlauftemperatur", adresse="58/79"),
            entitaet("sensor.ww_programm", "WW-Programm", adresse="5/61"),
            entitaet(
                "sensor.zirkulation_zeit",
                "WW-Zirkulationsprogramm",
                adresse="5/65",
                schluessel="dhw_circulation_program_time",
            ),
            entitaet(
                "sensor.zirkulation_temperatur",
                "WW-Zirkulationsprogramm",
                adresse="5/64",
                schluessel="dhw_circulation_program_temperature",
            ),
            entitaet("sensor.freigabezeit", "Zeitprogramm Freigabezeit", adresse="60/3"),
        ],
    )


def test_zeitprogramme_tragen_gruppe_art_und_nummer(panel):
    """Die Karte je Anlagenteil ordnet nach Gruppe und färbt nach Art."""
    programme = panel.anlage_daten(anlage(_kreis_mit_allen_programmen()))["zeitprogramme"]
    einordnung = {p["entity"]: (p.get("gruppe"), p.get("art"), p.get("nummer")) for p in programme}

    assert einordnung == {
        "sensor.programm_1": ("heizen", "raum", 1),
        "sensor.programm_3": ("heizen", "raum", 3),
        "sensor.vorlauf_2": ("heizen", "vorlauf", 2),
        "sensor.ww_programm": ("warmwasser", "wasser", None),
        "sensor.zirkulation_zeit": ("zirkulation", "schalt", None),
        "sensor.zirkulation_temperatur": ("zirkulation", "wasser", None),
        "sensor.freigabezeit": (None, None, None),
    }
    assert {p["teil"] for p in programme} == {"geraet_UMLZ HEIZKREIS"}


def test_ein_vorlaufprogramm_gilt_bei_der_betriebswahl_seiner_nummer(panel):
    programme = panel.anlage_daten(anlage(_kreis_mit_allen_programmen()))["zeitprogramme"]
    vorlauf = next(p for p in programme if p["entity"] == "sensor.vorlauf_2")

    assert vorlauf["wirkung"]["entity"] == "select.betriebswahl"
    assert vorlauf["wirkung"]["muster"] == "programm 2"
    assert vorlauf["wirkung"]["ziel"] == "Programm 2"


def test_eine_schreibgeschuetzte_betriebswahl_zeigt_das_gueltige_programm(panel):
    """Auch nur lesbar sagt sie, welches Programm gilt."""
    kreis = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet("sensor.betriebswahl", "Betriebswahl", adresse="3/50"),
                entitaet("sensor.programm_2", "Programm 2", adresse="3/62"),
            ],
        )
    )
    (karte,) = panel.anlage_daten(kreis)["zeitprogramme"]

    assert karte["wirkung"]["entity"] == "sensor.betriebswahl"


def test_ohne_betriebswahl_bleibt_das_heizprogramm_ohne_hinweis(panel):
    """Ohne den Datenpunkt ließe sich nicht sagen, wann das Programm greift."""
    ohne = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [entitaet("sensor.programm_2", "Programm 2", adresse="3/62")],
        )
    )
    (karte,) = panel.anlage_daten(ohne)["zeitprogramme"]

    assert "wirkung" not in karte


def test_zeitprogramme_tragen_ihren_anlagenteil(panel):
    """Zwei Anlagen melden gleich benannte Programme.

    „Programm 1" gibt es an jedem Heizkreis. Ohne den Anlagenteil daneben
    stünden im Reiter mehrere gleich beschriftete Karten, und niemand wüsste,
    welche zu welchem Kreis gehört.
    """
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet("sensor.programm_1", "Programm 1"),
            entitaet("sensor.ww_programm", "WW-Programm"),
            entitaet("sensor.vorlauftemperatur_ist", "Vorlauftemperatur Ist"),
        ],
    )
    programme = panel.anlage_daten(anlage(kreis))["zeitprogramme"]
    assert [p["titel"] for p in programme] == ["Programm 1", "WW-Programm"]
    assert {p["anlagenteil"] for p in programme} == {"UMLZ HEIZKREIS"}
    assert programme[0]["entity"] == "sensor.programm_1"


def test_zirkulationsprogramm_sagt_wann_es_wirkt(panel):
    """`5/6` entscheidet, ob die Pumpe dem Programm überhaupt folgt.

    Das Programm gilt bei Zeit- und Impulssteuerung. Bei Temperatursteuerung
    bleibt die Karte sichtbar, damit es sich vorbereiten lässt.
    """
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet("sensor.ww_zirkulationsprogramm", "WW-Zirkulationsprogramm"),
            entitaet("select.ww_zirkulationspumpe", "WW-Zirkulationspumpe"),
            entitaet("sensor.programm_1", "Programm 1"),
        ],
    )
    programme = {p["titel"]: p for p in panel.anlage_daten(anlage(kreis))["zeitprogramme"]}
    wirkung = programme["WW-Zirkulationsprogramm"]["wirkung"]
    assert wirkung["entity"] == "select.ww_zirkulationspumpe"
    assert wirkung["muster"] == "zeitsteuerung"
    assert wirkung["muster_auch"] == "impulssteuerung"
    # Das Heizprogramm hängt an nichts – es wirkt immer.
    assert "wirkung" not in programme["Programm 1"]


def test_jedes_zirkulationsprogramm_nennt_seine_steuerungsart(panel):
    """`5/65` gilt bei Zeitsteuerung, `5/64` bei Temperatursteuerung; beide bleiben sichtbar."""
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet(
                "sensor.zirkulationsprogramm_zeit",
                "WW-Zirkulationsprogramm",
                schluessel="dhw_circulation_program_time",
            ),
            entitaet(
                "sensor.zirkulationsprogramm_temperatur",
                "WW-Zirkulationsprogramm",
                schluessel="dhw_circulation_program_temperature",
            ),
            entitaet(
                "select.ww_zirkulationspumpe",
                "WW-Zirkulationspumpe",
                schluessel="dhw_circulation_mode",
            ),
        ],
    )
    programme = {p["entity"]: p for p in panel.anlage_daten(anlage(kreis))["zeitprogramme"]}
    nach_zeit = programme["sensor.zirkulationsprogramm_zeit"]["wirkung"]
    nach_temperatur = programme["sensor.zirkulationsprogramm_temperatur"]["wirkung"]

    assert "verbergen_bei" not in nach_zeit
    assert "verbergen_bei" not in nach_temperatur
    assert nach_zeit["muster"] == "zeitsteuerung"
    assert nach_temperatur["muster"] == "temperatursteuerung"
    assert "Temperatursteuerung" in nach_temperatur["hinweis"]


def test_warmwasserkarte_kennt_die_wirkung_der_zirkulationsprogramme(panel):
    """Die Übersicht zeigt nur das Zirkulationsprogramm, das bei der Steuerungsart der Pumpe gilt."""
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet("sensor.warmwasser_ist", "Warmwasser Ist-Temperatur"),
            entitaet("sensor.ww_programm", "WW-Programm", adresse="5/61"),
            entitaet(
                "sensor.zirkulationsprogramm_zeit",
                "WW-Zirkulationsprogramm Zeitsteuerung",
                schluessel="dhw_circulation_program_time",
            ),
            entitaet(
                "sensor.zirkulationsprogramm_temperatur",
                "WW-Zirkulationsprogramm Temperatursteuerung",
                schluessel="dhw_circulation_program_temperature",
            ),
            entitaet(
                "select.ww_zirkulationspumpe",
                "WW-Zirkulationspumpe Modus",
                schluessel="dhw_circulation_mode",
            ),
        ],
    )
    zeilen = {z["entity"]: z for z in panel.anlage_daten(anlage(kreis))["warmwasser"]}

    assert zeilen["sensor.zirkulationsprogramm_zeit"]["wirkung"]["muster"] == "zeitsteuerung"
    assert (
        zeilen["sensor.zirkulationsprogramm_temperatur"]["wirkung"]["muster"]
        == "temperatursteuerung"
    )
    # Das WW-Programm hat kein zweites neben sich; es bleibt stehen wie bisher.
    assert "wirkung" not in zeilen["sensor.ww_programm"]


def test_jedes_zirkulationsprogramm_nennt_seine_steuerungsart_als_ziel(panel):
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet(
                "sensor.zirkulationsprogramm_zeit",
                "WW-Zirkulationsprogramm",
                schluessel="dhw_circulation_program_time",
            ),
            entitaet(
                "sensor.zirkulationsprogramm_temperatur",
                "WW-Zirkulationsprogramm",
                schluessel="dhw_circulation_program_temperature",
            ),
            entitaet(
                "select.ww_zirkulationspumpe",
                "WW-Zirkulationspumpe",
                schluessel="dhw_circulation_mode",
                optionen={0: "Aus", 1: "Mit Zeitsteuerung", 2: "Mit Temperatursteuerung"},
            ),
        ],
    )
    programme = {p["entity"]: p for p in panel.anlage_daten(anlage(kreis))["zeitprogramme"]}

    assert programme["sensor.zirkulationsprogramm_zeit"]["wirkung"]["ziel"] == "Mit Zeitsteuerung"
    assert (
        programme["sensor.zirkulationsprogramm_temperatur"]["wirkung"]["ziel"]
        == "Mit Temperatursteuerung"
    )
    assert (
        programme["sensor.zirkulationsprogramm_zeit"]["wirkung"]["wahl_name"]
        == "WW-Zirkulationspumpe"
    )


def test_ein_einzelnes_zirkulationsprogramm_wird_nie_versteckt(panel):
    """Ohne Schlüssel keine Zuordnung – dann bleibt es bei Hinweis statt Verstecken."""
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet("sensor.ww_zirkulationsprogramm", "WW-Zirkulationsprogramm"),
            entitaet("select.ww_zirkulationspumpe", "WW-Zirkulationspumpe"),
        ],
    )
    programme = {p["titel"]: p for p in panel.anlage_daten(anlage(kreis))["zeitprogramme"]}
    assert "verbergen_bei" not in programme["WW-Zirkulationsprogramm"]["wirkung"]


def test_nur_sensoren_kommen_als_zeitprogramm_in_frage(panel):
    """Die Betriebswahl heißt „Programm 1", ist aber eine Auswahl.

    Was am Ende wirklich ein Zeitprogramm ist, entscheidet die Oberfläche am
    Attribut `blocks`; hier fällt schon einmal alles weg, was gar kein Sensor
    ist.
    """
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet("select.betriebswahl", "Betriebswahl"),
            entitaet("number.urlaubsprogramm", "Urlaubsprogramm"),
        ],
    )
    assert panel.anlage_daten(anlage(kreis))["zeitprogramme"] == []


def test_die_bezeichnung_kommt_in_die_programmkarte(panel):
    kreis = anlage(
        teil(
            "UMLZ HEIZKREIS",
            14,
            [
                entitaet(
                    "sensor.programm_2", "Programm 2", adresse="3/62", bezeichnung="Übergangszeit"
                ),
                entitaet("sensor.programm_3", "Programm 3", adresse="3/63", bezeichnung=None),
            ],
        )
    )
    programme = {p["titel"]: p for p in panel.anlage_daten(kreis)["zeitprogramme"]}

    assert programme["Programm 2"]["bezeichnung"] == "Übergangszeit"
    assert "bezeichnung" not in programme["Programm 3"]


# ---------------------------------------------------------------------------
# Rückfragen
# ---------------------------------------------------------------------------
def test_serviceausbrand_fragt_nach(panel, kessel_und_heizkreis):
    daten = panel.anlage_daten(kessel_und_heizkreis)
    eintraege = {e["titel"]: e for e in daten["schnellzugriff"]}
    assert eintraege["Serviceausbrand"]["frage"], "Serviceausbrand muss nachfragen"
    rot = {titel for titel, e in eintraege.items() if e.get("frage_art") == "verwerfen"}
    assert "Serviceausbrand" in rot
    assert not rot & {"Warmwasser laden", "Kaminkehrer", "Brennstoff wählen", "Betriebswahl"}


def test_warmwasserladung_fragt_mit_ladetemperatur_nach(panel, kessel_und_heizkreis):
    """Ein Druck aus Versehen startet keine Ladung; die Rückfrage zeigt die eingestellte Ladetemperatur."""
    daten = panel.anlage_daten(kessel_und_heizkreis)
    eintraege = {e["titel"]: e for e in daten["schnellzugriff"]}
    taste = eintraege["Warmwasser laden"]
    assert taste["frage"] == "Warmwasser jetzt einmal laden?"
    assert "laden_temperatur" in taste
    assert daten["steuerung"]["warmwasser"]["taste"]["frage"] == taste["frage"]


def test_gleiche_bedienungen_nennen_ihren_anlagenteil(panel):
    """Vier Mal „Betriebswahl" ließe sich nicht auseinanderhalten."""
    bio = teil("BioWIN", 9, [entitaet("select.betriebswahl_bio", "Betriebswahl")])
    log = teil("LogWIN", 10, [entitaet("select.betriebswahl_log", "Betriebswahl")])
    ofen = teil("PuroWIN", 25, [entitaet("button.serviceausbrand", "Serviceausbrand")])

    eintraege = panel.anlage_daten(anlage(bio, log, ofen))["schnellzugriff"]

    teile = {e["entity"]: e.get("anlagenteil") for e in eintraege}
    assert teile["select.betriebswahl_bio"] == "BioWIN"
    assert teile["select.betriebswahl_log"] == "LogWIN"
    assert teile["button.serviceausbrand"] is None


def test_hybridanlage_zeigt_nur_die_betriebswahl_des_hybridmanagers(panel):
    """Die Betriebswahl der Wärmepumpe ist neben dem Hybridmanager eine Service-Einstellung."""
    hybrid = teil("Hybrid", 26, [entitaet("select.betriebswahl_hybrid", "Betriebswahl")])
    wp = teil("AeroWIN", 7, [entitaet("select.betriebswahl_aerowin", "Betriebswahl")])

    eintraege = panel.anlage_daten(anlage(hybrid, wp))["schnellzugriff"]

    wahlen = [e for e in eintraege if e["titel"] == "Betriebswahl"]
    assert [e["entity"] for e in wahlen] == ["select.betriebswahl_hybrid"]
    assert "anlagenteil" not in wahlen[0]
    assert wahlen[0]["vorgabe"] is True


def test_waermepumpe_ohne_hybridmanager_behaelt_ihre_betriebswahl(panel):
    wp = teil("AeroWIN", 7, [entitaet("select.betriebswahl_aerowin", "Betriebswahl")])

    eintraege = panel.anlage_daten(anlage(wp))["schnellzugriff"]

    assert [e["entity"] for e in eintraege] == ["select.betriebswahl_aerowin"]
    assert eintraege[0]["vorgabe"] is True


def test_die_vorgabe_zeigt_auch_die_tasten_der_kesselkarte(panel):
    """Kaminkehrer, Reinigung und Serviceausbrand stehen ohne eigene Wahl im Schnellzugriff."""
    kessel = teil(
        "PuroWIN",
        25,
        [
            entitaet("button.reinigung", "Reinigung durchgeführt"),
            entitaet("button.hauptreinigung", "Hauptreinigung durchgeführt"),
            entitaet("button.serviceausbrand", "Serviceausbrand"),
            entitaet("button.kaminkehrer", "Kaminkehrer starten"),
            entitaet("select.brennstoff", "Gewählter Brennstoff"),
            entitaet("select.betriebswahl_kessel", "Betriebswahl"),
        ],
    )
    kaskade = teil("Kaskade", 4, [entitaet("select.betriebswahl_kaskade", "Betriebswahl")])
    puffer = teil("Puffer", 16, [entitaet("select.betriebswahl_puffer", "Betriebswahl")])

    daten = panel.anlage_daten(anlage(kessel, kaskade, puffer))

    vorgabe = [e["entity"] for e in daten["schnellzugriff"] if e["vorgabe"]]
    assert vorgabe == [
        "button.reinigung",
        "button.hauptreinigung",
        "button.serviceausbrand",
        "button.kaminkehrer",
        "select.betriebswahl_kessel",
        "select.brennstoff",
        "select.betriebswahl_kaskade",
        "select.betriebswahl_puffer",
    ]
    kesselkarte = {e["entity"] for e in daten["steuerung"]["kessel"]}
    assert kesselkarte and kesselkarte <= set(vorgabe)


def test_warmwasser_laden_steht_nur_am_warmwasserkreis(panel):
    """Jeder Heizkreis führt `2/16` Freigabe starten; geladen wird am Kreis mit dem Istwert."""

    def kreis(name: str, *mehr):
        ausloeser = entitaet(f"switch.freigabe_{name}", "Freigabe starten", adresse="2/16")
        wahl = entitaet(f"select.betriebswahl_{name}", "Betriebswahl")
        return teil(name, 14, [ausloeser, wahl, *mehr])

    ist = entitaet("sensor.ww_ist", "Warmwasser Ist-Temperatur")
    eintraege = panel.anlage_daten(anlage(kreis("HK1"), kreis("HK2", ist)))["schnellzugriff"]

    laden = [e for e in eintraege if e["titel"] == "Warmwasser laden"]
    assert [e["entity"] for e in laden] == ["switch.freigabe_HK2"]
    assert laden[0]["kennung"] == "geraet_HK2|warmwasser_laden"


def test_schnellzugriff_und_steuerung_laden_ueber_denselben_ausloeser(panel):
    """Eine Auswahl mit dem Namen der Einmalladung ist kein Auslöser; beide Reiter laden am Schalter."""
    auswahl = teil("HK1", 14, [entitaet("select.ww_einmalladung_hk1", "WW Einmalladung")])
    schalter = teil("HK2", 14, [entitaet("switch.ww_einmalladung_hk2", "WW Einmalladung")])
    ist = entitaet("sensor.ww_ist", "Warmwasser Ist-Temperatur")
    daten = panel.anlage_daten(anlage(auswahl, schalter, teil("Speicher", 14, [ist])))

    laden = [e["entity"] for e in daten["schnellzugriff"] if e["titel"] == "Warmwasser laden"]
    assert laden == [daten["steuerung"]["warmwasser"]["laden"]] == ["switch.ww_einmalladung_hk2"]


def test_die_warmwasserkarte_laedt_am_selben_kreis_wie_die_uebersicht(panel):
    """Mehrere Heizkreise führen `2/16`; auch im Reiter Steuerung lädt der Kreis mit dem Istwert."""

    def kreis(name: str, *mehr):
        ausloeser = entitaet(f"switch.freigabe_{name}", "Freigabe starten", adresse="2/16")
        betriebsart = entitaet(f"sensor.betriebsart_{name}", "Betriebsart")
        return teil(name, 14, [ausloeser, betriebsart, *mehr])

    ist = entitaet("sensor.ww_ist", "Warmwasser Ist-Temperatur")
    karte = panel.anlage_daten(anlage(kreis("HK1"), kreis("HK2", ist)))["steuerung"]["warmwasser"]

    assert karte["laden"] == "switch.freigabe_HK2"
    assert karte["taste"]["entity"] == "switch.freigabe_HK2"
    assert karte["betriebsart"] == "sensor.betriebsart_HK2"


def test_die_vorgabe_hat_hoechstens_zwoelf_tasten(panel):
    kreise = [
        teil(f"HK{nr:02}", 14, [entitaet(f"select.betriebswahl_{nr}", "Betriebswahl")])
        for nr in range(14)
    ]

    eintraege = panel.anlage_daten(anlage(*kreise))["schnellzugriff"]

    assert len(eintraege) == 14
    assert [e["vorgabe"] for e in eintraege] == [True] * 12 + [False] * 2


def test_ohne_genug_plaetze_kommen_die_betriebswahlen_zuletzt(panel):
    """Die Taste hinter den Heizkreisen behält ihren Platz; auf der Karte bleibt die Reihenfolge."""
    kreise = [
        teil(f"HK{nr:02}", 14, [entitaet(f"select.betriebswahl_{nr}", "Betriebswahl")])
        for nr in range(12)
    ]
    kessel = teil("PuroWIN", 25, [entitaet("button.serviceausbrand", "Serviceausbrand")])

    def vorgabe(*teile):
        eintraege = panel.anlage_daten(anlage(*teile))["schnellzugriff"]
        return [e["entity"] for e in eintraege if e["vorgabe"]]

    wahlen = [f"select.betriebswahl_{nr}" for nr in range(12)]
    assert vorgabe(*kreise, kessel) == [*wahlen[:11], "button.serviceausbrand"]
    assert vorgabe(*kreise[:11], kessel) == [*wahlen[:11], "button.serviceausbrand"]


def _verlaufskreis(nr: int):
    return teil(
        f"HK{nr}",
        14,
        [
            entitaet(f"sensor.aussen_{nr}", "Außentemperatur"),
            entitaet(f"sensor.kessel_{nr}", "Kesseltemperatur Ist"),
            entitaet(f"sensor.vorlauf_{nr}", "Vorlauftemperatur Ist"),
        ],
    )


def _verlaufskessel():
    return teil(
        "PuroWIN",
        25,
        [
            entitaet("sensor.abgas", "Abgastemperatur"),
            entitaet("number.abgas", "Abgastemperatur maximal"),
            entitaet("sensor.leistung", "Kesselleistung"),
            entitaet("sensor.kessel", "Kesseltemperatur Ist"),
            entitaet("sensor.brennkammer", "Brennkammertemperatur"),
        ],
    )


def test_der_verlauf_vergibt_seine_plaetze_reihum(panel):
    """Jeder Heizkreis kommt mit seinem Vorlauf vor, die Außentemperatur nur einmal."""
    puffer = teil(
        "Puffer",
        16,
        [entitaet("sensor.oben", "Puffer oben"), entitaet("sensor.unten", "Puffer unten")],
    )
    kreise = [_verlaufskreis(nr) for nr in range(4)]
    daten = panel.anlage_daten(anlage(_verlaufskessel(), puffer, *kreise))
    assert daten["verlauf"] == [
        "sensor.abgas",
        "sensor.kessel",
        "sensor.oben",
        "sensor.aussen_0",
        "sensor.vorlauf_0",
        "sensor.vorlauf_1",
        "sensor.vorlauf_2",
        "sensor.vorlauf_3",
    ]


def test_passen_alle_linien_bleibt_der_verlauf_vollstaendig(panel):
    kessel, kreis = _verlaufskessel(), _verlaufskreis(0)
    alle = [e["entity_id"] for t in (kessel, kreis) for e in t["entitaeten"]]
    assert len(alle) == 8
    assert panel.anlage_daten(anlage(kessel, kreis))["verlauf"] == alle


def test_gleiche_linien_nennen_ihren_anlagenteil(panel):
    linien = panel.anlage_daten(anlage(_verlaufskessel(), _verlaufskreis(0), _verlaufskreis(1)))
    teile = {e["entity"]: e.get("anlagenteil") for e in linien["verlauf_moeglich"]}
    assert teile["sensor.kessel"] == "PuroWIN"
    assert teile["sensor.vorlauf_1"] == "HK1"
    assert teile["sensor.abgas"] is None


def test_je_anlagenteil_und_zeile_gilt_der_erste_treffer(panel):
    """Neben `50/68` Betriebswahl bekommt `59/99` Betriebswahl Energy Pilot keine eigene Taste."""
    wp = teil(
        "AeroWIN",
        27,
        [
            entitaet("select.betriebswahl", "Betriebswahl", adresse="50/68"),
            entitaet("select.betriebswahl_ep", "Betriebswahl Energy Pilot", adresse="59/99"),
        ],
    )
    wp["kennung"] = "SN1-27-0"
    kreis = teil("UMLZ", 14, [entitaet("select.betriebswahl_hk", "Betriebswahl")])
    kreis["kennung"] = "SN1-14-0"

    eintraege = panel.anlage_daten(anlage(wp, kreis))["schnellzugriff"]

    assert [(e["entity"], e["kennung"]) for e in eintraege] == [
        ("select.betriebswahl", "SN1-27-0|betriebswahl"),
        ("select.betriebswahl_hk", "SN1-14-0|betriebswahl"),
    ]


def test_jede_taste_nennt_ihr_anlagenteil_fuer_die_auswahl(panel):
    """Die Auswahl im Bearbeiten gliedert nach Anlagenteil, auch wo der Titel eindeutig ist."""
    puffer = teil("Puffer", 16, [entitaet("select.betriebswahl_puffer", "Betriebswahl")])

    eintraege = panel.anlage_daten(anlage(puffer))["schnellzugriff"]

    assert [e["teilname"] for e in eintraege] == ["Puffer"]
    assert "anlagenteil" not in eintraege[0]


def test_eine_abgeschaltete_taste_meldet_ihre_kennung_als_ruhend(panel):
    """Die eigene Wahl behält eine Taste, deren Entität nur abgeschaltet ist."""
    puffer = teil("Puffer", 16, [entitaet("sensor.puffer_oben", "Puffertemperatur oben")])
    puffer["ruhend"] = [entitaet("select.betriebswahl_puffer", "Betriebswahl")]

    daten = panel.anlage_daten(anlage(puffer))

    assert daten["schnellzugriff_ruhend"] == [
        {
            "kennung": "geraet_Puffer|betriebswahl",
            "titel": "Betriebswahl",
            "symbol": "mdi:tune",
            "teilname": "Puffer",
        }
    ]
    assert not any(e["kennung"] == "geraet_Puffer|betriebswahl" for e in daten["schnellzugriff"])


def test_warmwasser_laden_bleibt_in_der_wahl_wenn_der_istwert_abgeschaltet_ist(panel):
    """Ohne sichtbaren Istwert und ohne Warmwasserkreis bietet die Anlage die Taste nicht an."""
    ausloeser = entitaet("switch.freigabe", "Freigabe starten", adresse="2/16")
    kreis = teil("HK1", 14, [ausloeser, entitaet("select.betriebswahl", "Betriebswahl")])
    kreis["ruhend"] = [entitaet("sensor.ww_ist", "Warmwasser Ist-Temperatur")]

    daten = panel.anlage_daten(anlage(kreis))

    assert "geraet_HK1|warmwasser_laden" not in [e["kennung"] for e in daten["schnellzugriff"]]
    ruhend = [e["kennung"] for e in daten["schnellzugriff_ruhend"]]
    assert ruhend == ["geraet_HK1|warmwasser_laden"]


def test_die_kennung_haengt_nicht_am_namen_des_anlagenteils(panel):
    """Umbenennen eines Anlagenteils darf eine gewählte Taste nicht verlieren."""
    eintraege = []
    for name in ("Puffer", "Pufferspeicher Keller"):
        puffer = teil(name, 16, [entitaet("select.betriebswahl_puffer", "Betriebswahl")])
        puffer["kennung"] = "SN1-16-0"
        eintraege += panel.anlage_daten(anlage(puffer))["schnellzugriff"]

    assert {e["kennung"] for e in eintraege} == {"SN1-16-0|betriebswahl"}


# ---------------------------------------------------------------------------
# Störungen und Kennwerte
# ---------------------------------------------------------------------------
def test_stoerungen_kommen_aus_der_diagnose(panel, kessel_und_heizkreis):
    daten = panel.anlage_daten(kessel_und_heizkreis)
    assert [s["entity"] for s in daten["stoerungen"]] == ["sensor.meldung_klartext"]


def test_je_anlagenteil_ein_leitwert(panel, kessel_und_heizkreis):
    """Die linke Spalte zeigt je Anlagenteil **einen** Leitwert, nicht alle.

    Ausnahme sind Warmwasser und Zirkulation: Sie hängen als Datenpunkte am
    Heizkreis, liest man aber täglich und einzeln – sie bekommen deshalb ihre
    eigene Zeile. Ohne die Ausnahme stünde am Heizkreis nur die Raumtemperatur
    und das Warmwasser gar nicht.
    """
    daten = panel.anlage_daten(kessel_und_heizkreis)
    leitwerte = [e for e in daten["kennwerte"] if e["titel"] not in ("Warmwasser", "Zirkulation")]
    assert len(leitwerte) == len(kessel_und_heizkreis["teile"])
    assert daten["kennwerte"][0]["entity"] == "sensor.kesseltemperatur_ist"


def test_die_warmwasserzeile_heisst_warmwasser_und_nennt_das_modul_klein(
    panel, kessel_und_heizkreis
):
    """Der Name des Heizkreismoduls steht schon an dessen Leitwert; WW trägt ihn nur klein."""
    daten = panel.anlage_daten(kessel_und_heizkreis)
    zeile = next(e for e in daten["kennwerte"] if e["entity"] == "sensor.warmwasser_ist")
    assert (zeile["titel"], zeile["untertitel"]) == ("Warmwasser", "UMLZ HEIZKREIS")


def test_ein_eigener_warmwasserspeicher_erscheint_einmal(panel):
    """Ein Warmwasserspeicher als eigenes Anlagenteil hat eine Zeile, nicht zwei.

    Sein Leitwert ist bereits die Warmwassertemperatur; die Zusatzzeile für
    Warmwasser am Heizkreis darf sie nicht ein zweites Mal anhängen.
    """
    kreis = teil(
        "Heizkreis Erdgeschoss",
        1,
        [
            entitaet("climate.heizkreis_erdgeschoss", "Heizkreis Erdgeschoss"),
            entitaet(
                "sensor.vorlauf_erdgeschoss",
                "Vorlauftemperatur Ist",
                schluessel="flow_temperature",
                adresse="0/2",
            ),
        ],
    )
    speicher = teil(
        "Speicher Haus",
        2,
        [
            entitaet(
                "sensor.speicher_ist",
                "WW-Temperatur Aktueller Wert",
                schluessel="dhw_temperature",
                adresse="0/4",
            ),
            entitaet(
                "sensor.speicher_soll",
                "WW-Temperatur Sollwert",
                schluessel="dhw_temperature_target",
                adresse="1/4",
            ),
        ],
    )
    daten = panel.anlage_daten(anlage(kreis, speicher))

    zeilen = [(k["titel"], k["entity"]) for k in daten["kennwerte"]]
    assert zeilen == [
        ("Heizkreis Erdgeschoss", "sensor.vorlauf_erdgeschoss"),
        ("Speicher Haus", "sensor.speicher_ist"),
    ]


def test_leere_anlage_ergibt_leere_aufteilung(panel):
    daten = panel.anlage_daten(anlage())
    assert daten["kennwerte"] == []
    assert daten["heizkreise"] == []
    assert daten["schema_svg"] is None


def test_das_pufferprogramm_nennt_seine_betriebswahl(panel):
    """`20/15` entscheidet, ob der Puffer seinem Zeitprogramm folgt.

    Es kennt Standby, Automatik-, Festbrennstoff-, Puffer-, Hand- und
    Kaminkehrerbetrieb – und „Auto mit Zeitprogramm". Nur dort greift das
    Programm. Versteckt wird die Karte trotzdem nicht: Anders als bei der
    Zirkulation gibt es kein zweites Programm, das stattdessen gälte.
    """
    puffer = teil(
        "B-PLMi PUFFER",
        16,
        [
            # So heißt `4/82` an der Anlage wirklich. „Programm Puffer" stand
            # hier bis 1.5.0-beta.10 und war erfunden.
            entitaet("sensor.pufferprogramm", "Zeitprogramm"),
            entitaet(
                "select.puffer_betriebswahl",
                "Betriebswahl",
                schluessel="buffer_mode_selection",
            ),
        ],
    )
    programme = {p["titel"]: p for p in panel.anlage_daten(anlage(puffer))["zeitprogramme"]}
    wirkung = programme["Zeitprogramm"]["wirkung"]
    assert wirkung["entity"] == "select.puffer_betriebswahl"
    assert wirkung["muster"] == "zeitprogramm"
    # Kein Verstecken – es gibt kein konkurrierendes zweites Programm.
    assert "verbergen_bei" not in wirkung


def test_das_estrichprogramm_ist_kein_zeitprogramm(panel):
    """`4/60` heißt schlicht „Programm" und ist das Estrich-Ausheizprogramm.

    Es kennt *beenden*, *Belegreifheizen* und *Funktionsheizen* – keine
    Schaltzeiten. Mit dem bloßen Teilwort „programm" stand es im Reiter
    Zeitprogramme und verdrängte als erster Treffer die echten Programme aus
    der Steuerungsübersicht, sobald jemand den Datenpunkt einschaltete.
    """
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet("climate.umlz_heizkreis", "UMLZ HEIZKREIS"),
            entitaet("sensor.programm", "Programm"),
            entitaet("sensor.programm_1", "Programm 1"),
        ],
    )
    daten = panel.anlage_daten(anlage(kreis))

    titel = [p["titel"] for p in daten["zeitprogramme"]]
    assert "Programm" not in titel
    assert "Programm 1" in titel
    # Und in der Steuerungsübersicht steht das echte Programm, nicht „beenden".
    assert daten["steuerung"]["heizkreise"][0]["programm"] == "sensor.programm_1"


def test_jedes_zeitprogramm_traegt_sein_eigenes_symbol(panel):
    """Warmwasser und Zirkulation hängen am Heizkreis – nicht sein Symbol.

    Mit dem Symbol des Anlagenteils trugen beide einen Heizkörper; im Reiter
    Zeitprogramme standen drei gleiche Bilder untereinander.
    """
    kreis = teil(
        "UMLZ HEIZKREIS",
        14,
        [
            entitaet("sensor.heizprogramm", "Heizprogramm 1"),
            entitaet("sensor.ww_programm", "WW-Programm"),
            entitaet("sensor.zirkulationsprogramm", "WW-Zirkulationsprogramm"),
        ],
    )
    kreis["symbol"] = "mdi:radiator"
    symbole = {p["titel"]: p["symbol"] for p in panel.anlage_daten(anlage(kreis))["zeitprogramme"]}
    assert symbole["WW-Zirkulationsprogramm"] == "mdi:reload"
    assert symbole["WW-Programm"] == "mdi:water-boiler"
    assert symbole["Heizprogramm 1"] == "mdi:radiator"


# ---------------------------------------------------------------------------
# Kennwert einer fremden Baureihe
# ---------------------------------------------------------------------------
def test_ein_unbekanntes_anlagenteil_bekommt_seinen_leitwert(panel):
    """Der Hersteller sagt selbst, was auf die Übersicht gehört.

    Für Baureihen ohne Namensmuster in `muster.py` bliebe die Zeile sonst leer.
    Die Übersichtsebene der Geräte-Datenbank ist der Rückfall: Was dort für
    diesen Funktionstyp steht, ist die Antwort des Herstellers auf dieselbe
    Frage.
    """
    daten = panel.anlage_daten(
        anlage(
            teil(
                "Fremdkessel",
                9,
                [
                    entitaet("sensor.irgendwas", "Ein Wert ohne Muster", adresse="12/38"),
                    # `2/59` steht in der Übersichtsebene des Funktionstyps 9.
                    entitaet("sensor.leitwert", "Kesselleistung Ist", adresse="2/59", wert=42.0),
                ],
            )
        )
    )
    kennwerte = [k for k in daten["kennwerte"] if k["titel"] == "Fremdkessel"]
    assert [k["entity"] for k in kennwerte] == ["sensor.leitwert"]


def test_das_puffermodul_zeigt_den_puffer_statt_der_kesseltemperatur(panel):
    """Das Modul fct 15 führt auch die Kesseltemperatur; die steht schon beim Kessel."""
    daten = panel.anlage_daten(
        anlage(
            teil(
                "Puffer",
                15,
                [
                    entitaet(
                        "sensor.kessel",
                        "Kesseltemperatur",
                        adresse="0/7",
                        schluessel="boiler_temperature",
                    ),
                    entitaet(
                        "sensor.oben",
                        "Puffertemperatur oben",
                        adresse="0/15",
                        schluessel="buffer_top",
                    ),
                ],
            )
        )
    )
    zeile = next(k for k in daten["kennwerte"] if k["titel"] == "Puffer")
    assert (zeile["entity"], zeile["untertitel"]) == ("sensor.oben", "Puffer oben")


def test_das_namensmuster_geht_der_uebersichtsebene_vor(panel):
    """Es ist an einer echten Anlage entstanden, die Ebene nur abgeleitet."""
    daten = panel.anlage_daten(
        anlage(
            teil(
                "PuroWIN",
                25,
                [
                    entitaet("sensor.leistung", "Kesselleistung Ist", adresse="2/59"),
                    entitaet("sensor.kessel", "Kesseltemperatur Ist", adresse="0/7"),
                ],
            )
        )
    )
    assert [k["entity"] for k in daten["kennwerte"]] == ["sensor.kessel"]


def test_solar_zeigt_den_kollektor_als_leitwert(panel):
    """Auch mit der Instanz im Namen, und nur solange kein Pufferfühler da ist."""
    kollektor = entitaet(
        "sensor.kollektor_1",
        "Kollektortemperatur (Kollektor 1)",
        schluessel="collector_temperature",
    )
    oben = entitaet("sensor.oben", "Puffertemperatur TPE", schluessel="buffer_top")

    [zeile] = panel.anlage_daten(anlage(teil("Solar", 13, [kollektor])))["kennwerte"]
    assert (zeile["entity"], zeile["untertitel"]) == ("sensor.kollektor_1", "Kollektor")

    [zeile] = panel.anlage_daten(anlage(teil("Solar", 5, [kollektor, oben])))["kennwerte"]
    assert zeile["entity"] == "sensor.oben"


def test_der_leitwert_nimmt_lieber_einen_gefuellten_wert(panel):
    """Beim ersten Aufbau ist erst ein Teil der Anlage gelesen.

    Steht der leere Eintrag in der Herstellerliste vorn, zeigte die Zeile
    nichts, obwohl daneben schon ein Wert derselben Liste bereitstand.
    """
    daten = panel.anlage_daten(
        anlage(
            teil(
                "Fremdkessel",
                9,
                [
                    # `2/1` steht in der Übersichtsebene vor `0/7`.
                    entitaet("sensor.leer", "Betriebsphase", adresse="2/1", hat_wert=False),
                    entitaet("sensor.warm", "Kesseltemperatur", adresse="0/7", wert=64.0),
                ],
            )
        )
    )
    assert [k["entity"] for k in daten["kennwerte"]] == ["sensor.warm"]


def test_ohne_uebersichtsebene_bleibt_es_beim_bisherigen(panel):
    """Ein unbekannter Funktionstyp ohne Beleg erfindet nichts."""
    daten = panel.anlage_daten(
        anlage(teil("Unbekannt", 99, [entitaet("sensor.x", "Irgendwas", adresse="99/99")]))
    )
    assert daten["kennwerte"] == []


# ---------------------------------------------------------------------------
# Hilfe-Reiter
# ---------------------------------------------------------------------------
def test_hilfe_liste_zeigt_nur_was_die_anlage_fuehrt(panel):
    """Ein Reiter, der nicht verbaute Technik erklärt, schickt in die Irre."""
    daten = panel.anlage_daten(
        anlage(teil("PuroWIN", 25, [entitaet("button.serviceausbrand", "Serviceausbrand")]))
    )
    titel = [e["titel"] for e in daten["hilfe_liste"]]
    assert "Serviceausbrand" in titel
    # „Lagerraum befüllen" hat einen Kartentext, aber diese Anlage baut die
    # Karte nicht.
    assert "Lagerraum befüllen" not in titel


def test_hilfe_nennt_den_schnellzugriff_sobald_eine_taste_waehlbar_ist(panel):
    """Auch eine Taste der Karte „Kessel“ lässt sich unter „+ Taste“ wählen; ohne Taste fehlt die Karte."""
    kessel = panel.anlage_daten(
        anlage(teil("PuroWIN", 25, [entitaet("button.serviceausbrand", "Serviceausbrand")]))
    )
    ohne = panel.anlage_daten(anlage(teil("PuroWIN", 25, [entitaet("sensor.kessel", "Kessel")])))

    assert "Schnellzugriff" in {e["titel"] for e in kessel["hilfe_liste"]}
    assert not ohne["schnellzugriff"]
    assert "Schnellzugriff" not in {e["titel"] for e in ohne["hilfe_liste"]}


def test_hilfe_nennt_warmwasser_nur_mit_einem_wert_ausserhalb_des_schaubilds():
    """Zeigt das Schaubild jeden Wert der Karte „Warmwasser“, baut die Übersicht sie nicht."""
    from custom_components.heatnexus.panel.hilfe import karte_vorhanden

    wasser = [{"entity": "sensor.ww_ist"}, {"entity": "sensor.ww_soll"}]
    im_bild = [{"entity": "sensor.ww_ist"}, {"entity": "sensor.ww_soll"}]
    mit_bild = {"warmwasser": wasser, "schema_svg": "<svg/>", "schema_werte": im_bild}

    assert not karte_vorhanden("Warmwasser", mit_bild)
    assert karte_vorhanden("Warmwasser", {**mit_bild, "schema_werte": im_bild[:1]})
    assert karte_vorhanden("Warmwasser", {**mit_bild, "schema_svg": None})
    assert not karte_vorhanden("Warmwasser", {"warmwasser": [], "schema_svg": None})


def test_hilfe_erklaert_ansicht_bearbeiten_und_darstellung(panel, kessel_und_heizkreis):
    """Beide stehen im Werkzeugmenü jeder Anlage; die Suche muss sie finden."""
    daten = panel.anlage_daten(kessel_und_heizkreis)
    texte = {e["titel"]: e["hilfe"] for e in daten["hilfe_liste"]}
    assert "Spalten" in texte["Anordnung"]
    assert "Farbsatz" in texte["Darstellung"]


def test_hilfe_liste_ist_sortiert_und_ohne_dubletten(panel, kessel_und_heizkreis):
    daten = panel.anlage_daten(kessel_und_heizkreis)
    titel = [e["titel"] for e in daten["hilfe_liste"]]
    assert titel == sorted(titel)
    assert len(titel) == len(set(titel))
    assert all(set(e) == {"titel", "hilfe", "suchwoerter"} for e in daten["hilfe_liste"])


def test_der_reiter_hilfe_spricht_die_sprache_der_anlage(panel, kessel_und_heizkreis):
    """Titel, Erklärung und Suchwörter laufen durch das Wörterbuch."""
    from custom_components.heatnexus import texte

    deutsch = panel.anlage_daten(kessel_und_heizkreis)["hilfe_liste"]
    fremd = texte.uebersetze_baum(deutsch, texte.Woerterbuch("en"))
    assert deutsch
    assert [
        e["titel"] for e, f in zip(deutsch, fremd, strict=True) if e["hilfe"] == f["hilfe"]
    ] == []


def test_hilfe_liste_bleibt_leer_statt_zu_scheitern(panel):
    """Eine Anlage ohne passende Datenpunkte ist kein Fehlerfall."""
    daten = panel.anlage_daten(anlage(teil("Unbekannt", 99, [])))
    assert isinstance(daten["hilfe_liste"], list)


def test_die_karte_traegt_ihre_fassung_im_pfad():
    """Der Editor wird relativ nachgeladen und braucht denselben Ordner.

    Stünde die Fassung als Anhang, bliebe die Nachbardatei im Zwischenspeicher.
    """
    from custom_components.heatnexus.const import KARTE_VERZEICHNIS, karte_js_pfad

    alt = karte_js_pfad("1.9.0")
    neu = karte_js_pfad("1.10.0")
    assert alt != neu
    assert "?" not in neu
    assert neu.startswith(f"{KARTE_VERZEICHNIS}-1-10-0/")


def test_wartung_zaehlt_tageswerte_zu_den_zaehlerstaenden(panel):
    """Ein Tageswert ist ein Zählerstand; er trägt nur `total` statt `total_increasing`."""
    anlagenteil = teil(
        "PuroWIN",
        25,
        [
            entitaet("sensor.betriebsstunden", "Betriebsstunden", state_class="total_increasing"),
            entitaet("sensor.starts_heute", "Brennerstarts heute", state_class="total"),
            entitaet("sensor.laufzeit_heute", "Laufzeit heute", state_class="total"),
        ],
    )
    wartung = panel.anlage_daten(anlage(anlagenteil))["wartung"]

    assert [z["titel"] for z in wartung["zaehler"]] == [
        "Betriebsstunden",
        "Brennerstarts heute",
        "Laufzeit heute",
    ]
    assert not wartung["weitere"]


def test_ein_abstand_verdraengt_die_warmwassertemperatur_nicht(panel, kessel_und_heizkreis):
    """Dazugewählte Ableitungen gehören nicht in die feste Karte.

    Der Abstand sitzt auf der Adresse des Messwerts und trägt „Warmwasser" im
    Namen; ohne die Kennzeichnung stünde er an dessen Stelle.
    """
    for anlagenteil in kessel_und_heizkreis["teile"]:
        if anlagenteil["fct_type"] != 14:
            continue
        anlagenteil["entitaeten"].insert(
            0,
            entitaet("sensor.ww_einschaltpunkt_delta", "WW-Einschaltpunkt Delta", abgeleitet=True),
        )

    namen = [w["titel"] for w in panel.anlage_daten(kessel_und_heizkreis)["warmwasser"]]

    assert "WW-Einschaltpunkt Delta" not in namen
    assert "Warmwasser Ist-Temperatur" in namen


def test_der_kaminkehrer_fragt_nach_der_leistung(panel, kessel_und_heizkreis):
    """Die Messung gilt für genau diesen Wert, also steht er vorher fest."""
    for anlagenteil in kessel_und_heizkreis["teile"]:
        if anlagenteil["fct_type"] != 25:
            continue
        anlagenteil["entitaeten"] += [
            entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
            entitaet("number.kaminkehrer_leistung", "Kaminkehrer Leistung"),
        ]

    daten = panel.anlage_daten(kessel_und_heizkreis)
    taste = next(e for e in daten["schnellzugriff"] if e["titel"] == "Kaminkehrer")

    assert taste["leistung"] == "number.kaminkehrer_leistung"
    assert "Abgasmessung" in taste["hilfe"]
    assert taste["frage"]


def test_der_kaminkehrer_fragt_auch_nach_der_laufzeit(panel, kessel_und_heizkreis):
    """Die Frist gehört in dieselbe Rückfrage wie die Leistung."""
    for anlagenteil in kessel_und_heizkreis["teile"]:
        if anlagenteil["fct_type"] != 25:
            continue
        anlagenteil["entitaeten"] += [
            entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
            entitaet("number.kaminkehrer_leistung", "Kaminkehrer Leistung"),
            entitaet("number.kaminkehrer_laufzeit", "Kaminkehrer Laufzeit"),
        ]

    daten = panel.anlage_daten(kessel_und_heizkreis)
    taste = next(e for e in daten["schnellzugriff"] if e["titel"] == "Kaminkehrer")

    assert taste["laufzeit"] == "number.kaminkehrer_laufzeit"
    assert taste["leistung"] == "number.kaminkehrer_leistung"


def test_eine_schreibgeschuetzte_laufzeit_bleibt_aus_dem_dialog(panel, kessel_und_heizkreis):
    """Meldet die Anlage Schreibschutz, wird aus der Zahl ein Sensor."""
    for anlagenteil in kessel_und_heizkreis["teile"]:
        if anlagenteil["fct_type"] != 25:
            continue
        anlagenteil["entitaeten"] += [
            entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
            entitaet("sensor.kaminkehrer_laufzeit", "Kaminkehrer Laufzeit"),
        ]

    daten = panel.anlage_daten(kessel_und_heizkreis)
    taste = next(e for e in daten["schnellzugriff"] if e["titel"] == "Kaminkehrer")

    assert "laufzeit" not in taste


def test_das_beenden_eines_eingriffs_kuendigt_sich_an(panel, kessel_und_heizkreis):
    """Ohne zweite Beschriftung beendet der zweite Druck unbemerkt."""
    for anlagenteil in kessel_und_heizkreis["teile"]:
        if anlagenteil["fct_type"] != 25:
            continue
        anlagenteil["entitaeten"] += [
            entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
            entitaet("button.lagerraumbefuellung", "Lagerraumbefüllung anfordern"),
        ]

    daten = panel.anlage_daten(kessel_und_heizkreis)
    kaminkehrer = next(e for e in daten["schnellzugriff"] if e["titel"] == "Kaminkehrer")

    assert kaminkehrer["titel_abbrechen"] == "Kaminkehrer beenden"
    assert "Abgasmessung" in kaminkehrer["frage_abbrechen"]
    assert daten["steuerung"]["lagerraum"]["frage_abbrechen"]


@pytest.fixture
def betriebsart_texte() -> dict[int, str]:
    """Die Herstellertexte der Betriebsart `2/59`."""
    from custom_components.heatnexus import device_db

    return device_db.get_enum("2/59")


def _kesselteil_ergaenzen(zielanlage, *neu) -> None:
    for anlagenteil in zielanlage["teile"]:
        if anlagenteil["fct_type"] == 25:
            anlagenteil["entitaeten"] += list(neu)


def test_die_lagerraumkarte_beendet_ueber_die_gegentaste(
    panel, kessel_und_heizkreis, betriebsart_texte
):
    """Ob die Befüllung läuft, steht in der Betriebsart; beendet wird sie mit der zweiten Taste."""
    _kesselteil_ergaenzen(
        kessel_und_heizkreis,
        entitaet("button.lagerraumbefuellung", "Lagerraumbefüllung anfordern"),
        entitaet("button.lagerraumbefuellung_beenden", "Lagerraumbefüllung beenden"),
        entitaet("sensor.betriebsart", "Betriebsart", adresse="2/59", optionen=betriebsart_texte),
        entitaet("sensor.lagerraum_restlaufzeit", "Lagerraumbefüllung Restlaufzeit"),
        entitaet("sensor.freigabe", "Lagerraum befüllen Freigabe", adresse="39/107"),
    )

    lagerraum = panel.anlage_daten(kessel_und_heizkreis)["steuerung"]["lagerraum"]

    assert lagerraum["anfordern"] == "button.lagerraumbefuellung"
    assert lagerraum["abbrechen"] == "button.lagerraumbefuellung_beenden"
    assert lagerraum["zustand_an"] == "sensor.betriebsart"
    assert lagerraum["titel_abbrechen"]
    assert "Restlaufzeit" in [z["titel"] for z in lagerraum["zeilen"]]
    assert lagerraum["zuletzt"] == "sensor.freigabe"


@pytest.mark.parametrize(
    ("betriebsart", "laeuft"), [(14, True), (15, True), (5, False), (9, False)]
)
def test_die_befuellung_laeuft_laut_betriebsart(
    panel, kessel_und_heizkreis, betriebsart_texte, betriebsart, laeuft
):
    """14 und 15 heißen Lagerraum befüllen (direkt/Saug); 5 ist der Normalbetrieb."""
    _kesselteil_ergaenzen(
        kessel_und_heizkreis,
        entitaet("button.lagerraumbefuellung", "Lagerraumbefüllung anfordern"),
        entitaet("button.lagerraumbefuellung_beenden", "Lagerraumbefüllung beenden"),
        entitaet("sensor.betriebsart", "Betriebsart", adresse="2/59", optionen=betriebsart_texte),
    )

    lagerraum = panel.anlage_daten(kessel_und_heizkreis)["steuerung"]["lagerraum"]

    assert (betriebsart_texte[betriebsart] in lagerraum["zustand_wenn"]) is laeuft


def test_die_lagerraumkarte_liest_die_betriebsart_ihres_kessels(
    panel, kessel_und_heizkreis, betriebsart_texte
):
    """Ein zweiter Kessel führt ebenfalls `2/59`; sein Zustand gehört nicht zur Befüllung."""
    _kesselteil_ergaenzen(
        kessel_und_heizkreis,
        entitaet("button.lagerraumbefuellung", "Lagerraumbefüllung anfordern"),
        entitaet("button.lagerraumbefuellung_beenden", "Lagerraumbefüllung beenden"),
        entitaet("sensor.betriebsart", "Betriebsart", adresse="2/59", optionen=betriebsart_texte),
    )
    zusatz = entitaet(
        "sensor.zusatzkessel_betriebsart", "Betriebsart", adresse="2/59", optionen=betriebsart_texte
    )
    kessel_und_heizkreis["teile"].insert(0, teil("Zusatzkessel", 10, [zusatz]))

    lagerraum = panel.anlage_daten(kessel_und_heizkreis)["steuerung"]["lagerraum"]

    assert lagerraum["zustand_an"] == "sensor.betriebsart"


def test_der_kaminkehrer_endet_ueber_seine_gegentaste(panel, kessel_und_heizkreis):
    """Die Kachel liest den Zustand aus der Betriebsart und drückt zum Beenden die zweite Taste."""
    _kesselteil_ergaenzen(
        kessel_und_heizkreis,
        entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
        entitaet("button.kaminkehrer_beenden", "Kaminkehrer beenden"),
        entitaet(
            "sensor.betriebsart",
            "Betriebsart",
            adresse="2/59",
            optionen={5: "Boiler temperature", 9: "Chimney sweep function"},
        ),
    )

    daten = panel.anlage_daten(kessel_und_heizkreis)
    taste = next(e for e in daten["schnellzugriff"] if e["titel"] == "Kaminkehrer")

    assert taste["entity"] == "button.kaminkehrer_starten"
    assert taste["abbrechen"] == "button.kaminkehrer_beenden"
    assert taste["zustand_an"] == "sensor.betriebsart"
    assert taste["zustand_wenn"] == ["Chimney sweep function", "Kaminkehrerfunktion"]


@pytest.mark.parametrize(("betriebsart", "laeuft"), [(9, True), (5, False), (14, False)])
def test_der_kaminkehrer_laeuft_laut_betriebsart(
    panel, kessel_und_heizkreis, betriebsart_texte, betriebsart, laeuft
):
    """9 heißt Kaminkehrerfunktion, auch wenn die Betriebswahl `9/75` „-“ meldet."""
    _kesselteil_ergaenzen(
        kessel_und_heizkreis,
        entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
        entitaet("button.kaminkehrer_beenden", "Kaminkehrer beenden"),
        entitaet("sensor.betriebsart", "Betriebsart", adresse="2/59", optionen=betriebsart_texte),
        entitaet("sensor.betriebswahl_kessel", "Betriebswahl Kessel", hat_wert=False),
    )

    kessel = panel.anlage_daten(kessel_und_heizkreis)["steuerung"]["kessel"]
    taste = next(e for e in kessel if e["titel"] == "Kaminkehrer")

    assert taste["zustand_an"] == "sensor.betriebsart"
    assert (betriebsart_texte[betriebsart] in taste["zustand_wenn"]) is laeuft


def test_die_betriebswahl_dient_nicht_als_laufanzeige(panel, kessel_und_heizkreis):
    """`9/75` nimmt den Befehl entgegen; ohne Betriebsart bleibt die Laufanzeige leer."""
    _kesselteil_ergaenzen(
        kessel_und_heizkreis,
        entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
        entitaet("button.kaminkehrer_beenden", "Kaminkehrer beenden"),
        entitaet("sensor.betriebswahl_kessel", "Betriebswahl Kessel", optionen={3: "Kaminkehrer"}),
    )

    daten = panel.anlage_daten(kessel_und_heizkreis)
    taste = next(e for e in daten["schnellzugriff"] if e["titel"] == "Kaminkehrer")

    assert taste.get("zustand_an") != "sensor.betriebswahl_kessel"


def test_der_kaminkehrer_steht_auch_in_der_steuerung(panel, kessel_und_heizkreis):
    """Er gehört zu dem, was man an der Anlage wirklich verstellt."""
    for anlagenteil in kessel_und_heizkreis["teile"]:
        if anlagenteil["fct_type"] != 25:
            continue
        anlagenteil["entitaeten"] += [
            entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
            entitaet("number.kaminkehrer_leistung", "Kaminkehrer Leistung"),
        ]

    kessel = panel.anlage_daten(kessel_und_heizkreis)["steuerung"]["kessel"]
    taste = next(e for e in kessel if e["titel"] == "Kaminkehrer")

    assert taste["leistung"] == "number.kaminkehrer_leistung"


async def test_jede_anlage_fuehrt_ihre_labelkarten(hass, panel):
    """Die Karten hängen an der Anlage, nicht am Abzug als Ganzem.

    Global geführt erschien dieselbe Karte an jeder Anlage noch einmal.
    """
    _anlage_ins_register(hass)

    anlagen = panel.panel_daten(hass)["anlagen"]

    assert anlagen and all("marken" in a for a in anlagen)
    assert all(a["marken"] == [] for a in anlagen)


async def test_ohne_auswahl_bekommt_keine_anlage_karten(hass, panel):
    """Ab Werk ist nichts gewählt, also entsteht auch nichts."""
    assert panel._marken_je_anlage(hass) == {}


class OhneRecht:
    """Ein Benutzer, dem Home Assistant jede Adresse verwehrt."""

    class permissions:
        """Die Rechte, die Home Assistant an jedem Benutzer führt."""

        @staticmethod
        def check_entity(entity_id: str, schluessel: str) -> bool:
            return False


def _anlage_ins_register(hass) -> None:
    """Eine Steuerung mit einem Kessel und einem Messwert anlegen."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.const import DOMAIN
    from custom_components.heatnexus.registrierung import uebergeordnet

    eintrag = MockConfigEntry(domain=DOMAIN, entry_id="pruefeintrag", data={}, options={})
    eintrag.add_to_hass(hass)
    geraete = dr.async_get(hass)
    steuerung = geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1")},
        name="Beispielhaus",
    )
    kessel = geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-3-0")},
        name="Beispielhaus · Musterkessel",
        **uebergeordnet(hass, "SN1", eintrag.entry_id),
    )
    registry = er.async_get(hass)
    entitaet = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "SN1-3-0-0-7-0",
        config_entry=eintrag,
        device_id=kessel.id,
        original_name="Kesseltemperatur Ist",
    )
    hass.states.async_set(entitaet.entity_id, "62.0", {"unit_of_measurement": "°C"})
    assert steuerung.id


async def test_die_anmeldung_traegt_keine_anlagendaten(hass, panel, monkeypatch):
    """Die Panel-Konfiguration geht an jeden Benutzer; die Daten holt die Seite selbst."""
    from homeassistant.components.frontend import DATA_PANELS

    from custom_components.heatnexus.const import PANEL_URL

    async def _fassung(_hass, version):
        return version or "1.0.0"

    async def _ausliefern(_hass, _version):
        return None

    monkeypatch.setattr(panel, "async_fassung", _fassung)
    monkeypatch.setattr(panel, "async_dateien_ausliefern", _ausliefern)
    _anlage_ins_register(hass)

    await panel.async_setup_panel(hass, "1.0.0")

    konfiguration = hass.data[DATA_PANELS][PANEL_URL].config
    assert set(konfiguration) == {"_panel_custom"}


async def test_ohne_rechte_bleibt_der_abzug_leer(hass, panel):
    """Die Oberfläche steht auch Nicht-Verwaltern offen.

    Was Home Assistant einem Benutzer verwehrt, darf sie nicht nachreichen.
    """
    _anlage_ins_register(hass)

    assert panel.panel_daten(hass)["anlagen"], "Vorbedingung: mit Rechten steht die Anlage da"
    assert panel.panel_daten(hass, OhneRecht())["anlagen"] == []


# ---------------------------------------------------------------------------
# Wärmequellen ohne Anschluss an die Steuerung
# ---------------------------------------------------------------------------
def quelle(name: str, art: str):
    """Ein Anlagenteil, das seine Bauart statt eines Funktionstyps trägt."""
    eintrag = teil(name, None, [entitaet("binary_sensor.q_waerme", "Wärmelieferung")])
    eintrag["art"] = art
    return eintrag


def test_eine_waermequelle_bekommt_ihre_zeile(panel):
    daten = panel.anlage_daten(anlage(quelle("Solaranlage", "solar")))

    zeilen = daten["kennwerte"]
    assert [z["titel"] for z in zeilen] == ["Solaranlage"]
    assert zeilen[0]["untertitel"] == "Wärme"
    assert zeilen[0]["entity"] == "binary_sensor.q_waerme"


def test_eine_englische_waermequelle_bekommt_ihre_zeile(panel):
    eintrag = quelle("Solar", "solar")
    eintrag["entitaeten"][0].update(name="Heat delivery", name_de="Heat delivery")
    eintrag["entitaeten"][0]["schluessel"] = "heat_delivery"

    zeilen = panel.anlage_daten(anlage(eintrag))["kennwerte"]

    assert [z["entity"] for z in zeilen] == ["binary_sensor.q_waerme"]


def test_jede_bauart_bringt_ihr_eigenes_symbol(panel):
    solar = panel.anlage_daten(anlage(quelle("Solaranlage", "solar")))["kennwerte"][0]
    stab = panel.anlage_daten(anlage(quelle("Heizstab", "heizstab")))["kennwerte"][0]

    assert solar["symbol"] != stab["symbol"]


def test_ohne_lieferungsmeldung_bleibt_die_zeile_weg(panel):
    """Eine Quelle ohne ihre Entität darf keine leere Zeile erzeugen."""
    ohne = quelle("Solaranlage", "solar")
    ohne["entitaeten"] = []

    assert panel.anlage_daten(anlage(ohne))["kennwerte"] == []


def test_englische_namen_ergeben_dieselbe_oberflaeche(panel, kessel_und_heizkreis):
    """Muster, Rückfragen und Hilfetexte greifen am deutschen Namen der Entität."""
    kessel, heizkreis = kessel_und_heizkreis["teile"]
    kessel["entitaeten"] += [
        entitaet("button.kaminkehrer_starten", "Kaminkehrer starten"),
        entitaet("number.kaminkehrer_leistung", "Kaminkehrer Leistung"),
        entitaet("binary_sensor.stoerung_gemeldet", "Störung gemeldet", kategorie="diagnostic"),
    ]
    heizkreis["entitaeten"] += [
        entitaet("sensor.programm_1", "Programm 1"),
        entitaet("sensor.ww_zirkulationsprogramm", "WW-Zirkulationsprogramm"),
        entitaet("select.betriebswahl", "Betriebswahl"),
    ]
    deutsch = panel.anlage_daten(kessel_und_heizkreis)
    englisch, namen = auf_englisch(kessel_und_heizkreis["teile"])

    ergebnis = zurueck_auf_deutsch(panel.anlage_daten(anlage(*englisch)), namen)

    # Hilfeliste und Schaubildwerte sind nach dem angezeigten Namen sortiert.
    for daten in (deutsch, ergebnis):
        daten["hilfe_liste"].sort(key=lambda h: h["titel"])
        for teil in daten["schema_teile"]:
            teil["werte"].sort(key=lambda w: w["entity"])
    assert ergebnis == deutsch
    assert deutsch["zeitprogramme"] and deutsch["stoerungen"] and deutsch["steuerung"]["kessel"]
    assert any(z.get("frage") for z in deutsch["schnellzugriff"])


def test_warmwasser_laden_erkennt_englische_betriebswahl():
    """Standby, WW-Betrieb und laufende Ladung folgen dem Wert, nicht dem deutschen Wort."""
    wahl = entitaet(
        "select.operating_selection",
        "Operating selection",
        name_de="Betriebswahl",
        optionen={0: "Stand-by", 1: "Program 1", 6: "DHW operation"},
    )
    art = entitaet(
        "sensor.operating_mode",
        "Operating mode",
        name_de="Betriebsart",
        optionen={3: "DHW charging", 17: "Hot water hygiene programme", 18: "DHW single charge"},
    )

    from custom_components.heatnexus.panel.steuerung import warmwasser_bedienung

    bedienung = warmwasser_bedienung([art, wahl], [art, wahl])

    assert re.search(bedienung["betriebswahl_aus"], "Stand-by", re.IGNORECASE)
    assert not re.search(bedienung["betriebswahl_aus"], "Program 1", re.IGNORECASE)
    assert re.search(bedienung["betriebswahl_ww"], "DHW operation", re.IGNORECASE)
    assert "DHW single charge" in bedienung["zustand_wenn"]
    # Eine Ladung nach Programm und das Hygiene-Programm sind keine Einmalladung.
    assert not {"DHW charging", "Hot water hygiene programme"} & set(bedienung["zustand_wenn"])
    # Ohne bekannte Texte bleiben die deutschen Muster.
    assert re.search(bedienung["betriebswahl_aus"], "Standby", re.IGNORECASE)
    assert "Warmwasser Einmalladung" in bedienung["zustand_wenn"]
    assert "WW-Ladung" not in bedienung["zustand_wenn"]


@pytest.mark.parametrize(
    ("fct_type", "klasse", "mit_speicher", "gilt"),
    [
        (14, "9", True, True),
        (14, "49", True, True),
        # Infinity PLUS und AeroWIN EVO: eigene Betriebswahl für das Warmwasser.
        (14, "2102", True, False),
        (14, "1417", True, False),
        (2, "2102", True, False),
        (14, "49", False, False),
    ],
)
def test_warmwasser_sperre_nur_am_heizkreismodul_mit_speicher(fct_type, klasse, mit_speicher, gilt):
    """Standby, Absenkbetrieb, Urlaub und Estrich sperren die Ladung; die Texte folgen den Werten."""
    from custom_components.heatnexus.panel.steuerung import warmwasser_sperre

    wahl = entitaet(
        "select.wahl",
        "Betriebswahl",
        optionen={0: "Standby", 1: "Programm 1", 5: "Absenkbetrieb", 6: "WW-Betrieb"},
    )
    art = entitaet(
        "sensor.art",
        "Betriebsart",
        optionen={2: "Absenkbetrieb", 3: "WW-Ladung", 5: "Urlaubsprogramm", 6: "Estrich"},
    )
    speicher = [entitaet("sensor.ww", "Warmwasser Ist-Temperatur")] if mit_speicher else []
    teil = {"fct_type": fct_type, "klasse": klasse, "entitaeten": [wahl, art, *speicher]}

    sperre = warmwasser_sperre(teil)

    assert bool(sperre) is gilt
    if gilt:
        assert sperre["wahl_gesperrt"] == ["Standby", "Absenkbetrieb"]
        # Die Nachtabsenkung eines Programms (2) sperrt nichts.
        assert sperre["art_gesperrt"] == ["Urlaubsprogramm", "Estrich"]
        assert sperre["art_offen"] == ["WW-Ladung"]


@pytest.mark.parametrize(
    ("name", "gesucht"),
    [
        ("Betriebsstunden", "Betriebsstunden"),
        ("Betriebsstunden Warmwasser", None),
        ("Anzahl der Brennerstarts", "Brennerstarts"),
        ("Brennerstarts heute", "Brennerstarts heute"),
    ],
)
def test_zaehlermuster_treffen_nur_den_ganzen_namen(name, gesucht):
    from custom_components.heatnexus.geraete.statuszeilen import EINZELN

    zeilen = [z for z in EINZELN if z.panel]
    treffer = [z.titel for z in zeilen if re.search(z.muster, name.lower())]
    assert treffer[:1] == ([gesucht] if gesucht else [])


def test_die_ladeschwelle_nennt_die_hysterese_als_entitaet(panel):
    """Der Browser rechnet mit dem aktuellen Wert; die Zahl ist nur der Rückfall."""
    from custom_components.heatnexus.panel import steuerung

    kreis = [
        entitaet("sensor.ww_ist", "Warmwasser Ist-Temperatur"),
        entitaet("number.hysterese_ein", "Hysterese EIN", wert="8"),
    ]
    schwelle = steuerung._ladeschwelle(kreis)

    assert schwelle["abstand_entity"] == "number.hysterese_ein"
    assert schwelle["abstand"] == 8.0
    assert steuerung._ladeschwelle(kreis[:1])["abstand_entity"] is None


def test_ein_vorlaufprogramm_ohne_optionstexte_folgt_seiner_nummer(panel):
    """Der Name „Programm 2 Vorlauftemperatur“ taugt nicht als Muster für „Programm 2“."""
    kreis = teil(
        "HEIZKREIS",
        1,
        [
            entitaet("select.betriebswahl", "Betriebswahl", adresse="3/50"),
            entitaet("sensor.vorlauf_2", "Programm 2 Vorlauftemperatur", adresse="58/79"),
        ],
    )
    (karte,) = panel.anlage_daten(anlage(kreis))["zeitprogramme"]
    assert karte["wirkung"]["muster"] == "programm 2"


def test_panel_daten_fuehren_den_kesselzustand(panel):
    """Der Kopf der Übersicht braucht die Beschreibung des Kesselzustands."""
    kessel = teil(
        "PuroWIN",
        25,
        [
            entitaet(
                "sensor.art",
                "Betriebsart",
                adresse="2/59",
                optionen={0: "Ausgeschaltet", 9: "Kaminkehrerfunktion"},
            ),
        ],
    )
    daten = panel.anlage_daten(anlage(kessel))
    assert daten["kesselzustand"]["betriebsart"] == "sensor.art"


async def test_die_automatik_haengt_an_der_kennung_des_heizkreises(hass, panel):
    """Die Automatik kennt den Heizkreis unter seiner HeatNexus-Kennung, das Panel unter der Geräte-ID."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.automatik.verwaltung import unique_id
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, entry_id="automatikeintrag", data={}, options={})
    eintrag.add_to_hass(hass)
    kreis_geraet = dr.async_get(hass).async_get_or_create(
        config_entry_id=eintrag.entry_id, identifiers={(DOMAIN, "SN1-1-0")}, name="Heizkreis"
    )
    register = er.async_get(hass)
    erwartet = {
        art: register.async_get_or_create(
            domaene, DOMAIN, unique_id("SN1-1-0", art), config_entry=eintrag
        ).entity_id
        for art, domaene in (
            ("zustand", "sensor"),
            ("empfehlung", "sensor"),
            ("empfehlung_uebernehmen", "button"),
            ("empfehlung_verwerfen", "button"),
        )
    }
    nutzdaten = {
        "heizkreise": [
            {"titel": "Heizkreis", "geraet": kreis_geraet.id},
            {"titel": "Ohne", "geraet": "fehlt"},
        ]
    }

    panel._automatik_zuordnen(hass, {}, nutzdaten)

    mit, ohne = nutzdaten["heizkreise"]
    assert mit["automatik"] == erwartet["zustand"]
    assert mit["automatik_empfehlung"] == erwartet["empfehlung"]
    assert mit["automatik_tasten"] == {
        "uebernehmen": erwartet["empfehlung_uebernehmen"],
        "verwerfen": erwartet["empfehlung_verwerfen"],
    }
    assert ohne["automatik"] is None and "geraet" not in ohne

    # Abgeschaltet hat der Sensor keinen Zustand; die Übersicht läse daraus „Heizen nach Programm“.
    register.async_update_entity(erwartet["zustand"], disabled_by=er.RegistryEntryDisabler.USER)
    nutzdaten = {"heizkreise": [{"titel": "Heizkreis", "geraet": kreis_geraet.id}]}
    panel._automatik_zuordnen(hass, {}, nutzdaten)
    assert nutzdaten["heizkreise"][0]["automatik"] is None


async def test_automatik_steht_nur_bei_der_anlage_mit_automatik_kreis(hass, panel):
    """Zwei Steuerungen in einem Eintrag: Die Zeile Automatik steht nur dort, wo ein Kreis unter Automatik läuft."""
    from homeassistant.helpers import device_registry as dr
    from homeassistant.helpers import entity_registry as er
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.heatnexus.automatik.verwaltung import system_unique_id, unique_id
    from custom_components.heatnexus.const import DOMAIN

    eintrag = MockConfigEntry(domain=DOMAIN, entry_id="zweianlagen", data={}, options={})
    eintrag.add_to_hass(hass)
    geraete = dr.async_get(hass)
    mit_automatik = geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN2-1-0")},
        name="Heizkreis Wohnhaus",
    )
    ohne_automatik = geraete.async_get_or_create(
        config_entry_id=eintrag.entry_id,
        identifiers={(DOMAIN, "SN1-1-0")},
        name="Heizkreis Heizhaus",
    )
    register = er.async_get(hass)
    register.async_get_or_create(
        "sensor", DOMAIN, unique_id("SN2-1-0", "zustand"), config_entry=eintrag
    )
    status = register.async_get_or_create(
        "sensor", DOMAIN, system_unique_id(eintrag.entry_id, "status"), config_entry=eintrag
    ).entity_id
    leer = {"hybrid": None, "zeilen": []}
    wohnhaus = {
        "regelung": dict(leer),
        "heizkreise": [{"titel": "Wohnhaus", "geraet": mit_automatik.id}],
    }
    heizhaus = {
        "regelung": dict(leer),
        "heizkreise": [{"titel": "Heizhaus", "geraet": ohne_automatik.id}],
    }

    panel._automatik_zuordnen(hass, {"eintrag": eintrag.entry_id}, wohnhaus)
    panel._automatik_zuordnen(hass, {"eintrag": eintrag.entry_id}, heizhaus)

    assert wohnhaus["regelung"]["automatik"] == status
    assert heizhaus["regelung"] is None


def test_das_warmwassermodul_in_standby_laesst_kein_programm_gelten(panel):
    """An `58/38` ist 1 Standby und 0 Aus; bei `3/50` ist 0 Standby."""
    modul = anlage(
        teil(
            "WARMWASSER",
            2,
            [
                entitaet(
                    "select.ww_betriebswahl",
                    "Betriebswahl",
                    adresse="58/38",
                    optionen={0: "Aus", 1: "Standby", 2: "Automatik"},
                ),
                entitaet("sensor.ww_programm", "WW-Programm", adresse="5/61"),
            ],
        )
    )
    (karte,) = panel.anlage_daten(modul)["zeitprogramme"]
    assert karte["wirkung"]["muster_nicht"] == ["aus", "standby"]
    assert "„Aus“ oder „Standby“" in karte["wirkung"]["hinweis"]
