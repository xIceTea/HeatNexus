"""Nutzdaten des Schaubilds – gemeinsame Grundlage von Oberfläche und Karte."""

from __future__ import annotations

import json
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from .conftest import load_standalone

KARTE_JS = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "heatnexus"
    / "frontend"
    / "heatnexus-schaubild-karte.js"
)
DURCHLAUF = Path(__file__).resolve().parent / "js" / "karte-durchlauf.mjs"


@pytest.fixture(scope="module")
def schema():
    """Das Modul kommt ohne Home Assistant aus und wird direkt geladen."""
    return load_standalone("schema")


@pytest.fixture(scope="module")
def farben(schema):
    return schema.farben


@pytest.fixture(scope="module")
def werte(schema):
    return schema.werte


@pytest.fixture(scope="module")
def bauteile(schema):
    return schema.bauteile


@pytest.fixture(scope="module")
def zeichnung(schema):
    return schema.zeichnung


@pytest.fixture(scope="module")
def karte(schema):
    return schema.karte


def _teil(name: str, fct: int, werte: list[tuple[str, str]]) -> dict:
    return {
        "name": name,
        "fct_type": fct,
        "entitaeten": [
            {
                "entity_id": eid,
                "name": n,
                "hat_wert": True,
                "bereich": eid.split(".")[0],
            }
            for eid, n in werte
        ],
    }


@pytest.fixture
def anlage():
    return {
        "id": "anlage-1",
        "name": "Heizhaus",
        "teile": [
            _teil(
                "PuroWIN",
                25,
                [
                    ("sensor.kessel_ist", "Kesseltemperatur Ist"),
                    ("sensor.leistung", "Kesselleistung"),
                ],
            ),
            _teil(
                "B-PLMi PUFFER",
                16,
                [
                    ("sensor.tpe", "Puffer oben Temperatur (TPE)"),
                    ("sensor.tpa", "Puffer unten Temperatur (TPA)"),
                ],
            ),
        ],
    }


FELDER = (
    "schema_svg",
    "schema_farben",
    "schema_werte",
    "schema_pumpen",
    "schema_leitungen",
    "schema_brenner",
    "schema_mischer",
    "schema_heizkoerper",
    "schema_schichtung",
    "schema_lampen",
    "schema_speicher",
)


def test_nutzdaten_fuehren_alle_felder(karte, anlage):
    """Die Karte bekommt dieselben Felder wie die Oberfläche."""
    nutzdaten = karte.schaubild_nutzdaten(anlage)
    for feld in FELDER:
        assert feld in nutzdaten, feld


def test_die_zeichnung_geht_einmal_hinaus(karte, anlage):
    """Welcher Farbsatz gilt, weiß erst der Browser – er stellt selbst um."""
    nutzdaten = karte.schaubild_nutzdaten(anlage)
    assert nutzdaten["schema_svg"].startswith("<svg")
    assert set(nutzdaten["schema_farben"]) == {
        "heatnexus_hell",
        "terrakotta_dunkel",
        "petrol_dunkel",
        "pflaume_dunkel",
        "windhager_hell",
        "windhager_dunkel",
        "terrakotta_hell",
        "petrol_hell",
        "pflaume_hell",
    }


def test_werte_tragen_entitaet_und_lage(karte, anlage):
    """Ohne Lage kann die Karte die Beschriftung nicht setzen."""
    werte = karte.schaubild_nutzdaten(anlage)["schema_werte"]
    assert werte
    for eintrag in werte:
        assert eintrag["entity"]
        assert eintrag["left"].endswith("%")
        assert eintrag["top"].endswith("%")


def test_kartendaten_nennen_jede_anlage(karte, anlage):
    """Die Karte wählt ihre Anlage über die Kennung, nicht über die Reihenfolge."""
    zweite = {"id": "anlage-2", "name": "Wohnhaus", "teile": anlage["teile"]}
    daten = karte.schaubild_daten([anlage, zweite])
    assert [a["id"] for a in daten] == ["anlage-1", "anlage-2"]
    assert [a["name"] for a in daten] == ["Heizhaus", "Wohnhaus"]
    assert all(a["schema_svg"] for a in daten)


def test_kartendaten_ohne_anlage_bleiben_leer(karte):
    assert karte.schaubild_daten([]) == []


def test_anlage_ohne_messwert_bleibt_leer(karte):
    """Ein Bild aus leeren Kästen hilft niemandem."""
    leer = {"id": "anlage-2", "name": "Wohnhaus", "teile": [_teil("PuroWIN", 25, [])]}
    nutzdaten = karte.schaubild_nutzdaten(leer)
    assert nutzdaten["schema_svg"] is None
    assert nutzdaten["schema_werte"] == []
    assert nutzdaten["schema_leitungen"] is None


# ---------------------------------------------------------------------------
# Die Karte im Browser
# ---------------------------------------------------------------------------
@pytest.fixture(scope="module")
def durchlauf(karte, tmp_path_factory):
    """Die Karte einmal in Node aufbauen und die Bilanz zurückgeben."""
    if shutil.which("node") is None:
        pytest.skip("node nicht vorhanden")
    teile = [
        _teil(
            "PuroWIN",
            25,
            [("sensor.kessel", "Kesseltemperatur Ist"), ("sensor.leistung", "Kesselleistung")],
        ),
        _teil(
            "B-PLMi PUFFER",
            16,
            [
                ("sensor.tpe", "Puffer oben Temperatur (TPE)"),
                ("sensor.tpa", "Puffer unten Temperatur (TPA)"),
                ("switch.pufferladepumpe", "Pufferladepumpe"),
            ],
        ),
        _teil(
            "UML Heizkreis",
            14,
            [
                ("sensor.vorlauf", "Vorlauftemperatur Ist"),
                ("switch.heizkreispumpe", "Heizkreispumpe"),
                ("sensor.mischer", "Mischer Stellwert"),
            ],
        ),
    ]
    anlagen = karte.schaubild_daten(
        [
            {"id": "anlage-1", "name": "Heizhaus", "teile": teile},
            {"id": "anlage-2", "name": "Wohnhaus", "teile": teile},
        ]
    )
    daten = tmp_path_factory.mktemp("karte") / "anlagen.json"
    daten.write_text(json.dumps(anlagen), encoding="utf-8")
    ausgabe = subprocess.run(
        ["node", str(DURCHLAUF), KARTE_JS.as_uri(), str(daten)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert ausgabe.returncode == 0, ausgabe.stderr
    return json.loads(ausgabe.stdout)


def test_die_karte_traegt_keine_plaketten_der_uebersicht(durchlauf):
    """Zustand und Verbindung stehen nur im Panel; der Kopf der Karte bleibt Überschrift."""
    assert durchlauf["plaketten"] == 0
    assert durchlauf["kopfInhalt"] == [["H2"]]


def test_die_karte_meldet_sich_beim_laden_an(durchlauf):
    """Home Assistant wartet nicht: Das Element muss sofort dastehen."""
    assert durchlauf["sofortRegistriert"] is True
    assert durchlauf["inKartenauswahl"] is True


def test_die_karte_bringt_eine_erstkonfiguration_mit(durchlauf):
    assert durchlauf["stubHatTyp"] is True


def test_der_editor_stellt_die_anlagen_zur_auswahl(durchlauf):
    """Ein Textfeld zwang zum Abtippen und meldete bei jedem Buchstaben Unsinn."""
    assert durchlauf["editorElement"] == "heatnexus-schaubild-editor"
    assert durchlauf["editorFelder"] == [
        "anlage",
        "allgemein",
        "darstellung",
        "liste_ab",
        "eigene_ab",
        "zeilen_ab",
        "bild_ab",
    ]
    assert durchlauf["editorAnlagen"][1:] == ["Heizhaus", "Wohnhaus"]


def test_der_editor_meldet_einen_fehler_und_fragt_spaeter_noch_einmal(durchlauf):
    assert durchlauf["editorFehler"] == "Die Anlagen konnten nicht geladen werden."
    assert durchlauf["editorSofortNeu"] == 1
    assert durchlauf["editorNachgeholt"] == 2
    assert durchlauf["editorOhneFehler"] is True


def test_die_karte_behaelt_nach_einem_fehler_ihr_bild_und_fragt_spaeter_neu(durchlauf):
    assert durchlauf["bildNachFehler"] is True
    assert durchlauf["karteSofortNeu"] == 1
    assert durchlauf["karteNachgeholt"] == [2, False]


def test_ein_alter_oder_unlesbarer_aufbau_haelt_die_karte_nicht_auf(durchlauf):
    """Bis 1.17 stand der Kessel eines Speichers als einzelner Text im gemerkten Aufbau."""
    assert durchlauf["alterAufbau"] == [1, True]
    assert durchlauf["unlesbarerAufbau"] == [1, True]


def test_die_karte_holt_fehlende_texte_nach(durchlauf):
    assert durchlauf["texteNachgeholt"] == [2, True]


def test_die_karte_fragt_nach_einer_leeren_antwort_spaeter_neu(durchlauf):
    assert durchlauf["bildNachLeererAntwort"] is True
    assert durchlauf["nachLeererAntwort"] == [2, True]


def test_eine_entfernte_anlage_verschwindet_aus_der_karte(durchlauf):
    """Das gemerkte Bild bleibt während des Einlesens stehen, aber nicht auf Dauer."""
    assert durchlauf["nachDemEntfernen"] == [True, False, 0]


def test_die_zeile_nennt_zuerst_den_datenpunkt(durchlauf):
    """Links der Datenpunkt, rechts der Wert, das Anlagenteil klein darunter."""
    assert durchlauf["nameLinks"] == "Kesseltemperatur Ist"
    assert durchlauf["teilAmWert"] == "PuroWIN"
    assert durchlauf["zeileMitSymbol"] is True


def test_der_alte_aufbau_bleibt_waehlbar(durchlauf):
    assert durchlauf["altTeilLinks"] == "PuroWIN"
    assert durchlauf["altNameAmWert"] == "Kesseltemperatur Ist"


def test_je_wert_eigener_name_und_abgewaehltes_anlagenteil(durchlauf):
    assert durchlauf["eigenerName"] == "Leistung oben"
    assert durchlauf["teilAbgewaehlt"] is True


def test_die_liste_nimmt_auch_fremde_entitaeten(durchlauf):
    """Was nicht von der Anlage kommt, behält Namen und Symbol aus dem Zustand."""
    assert durchlauf["zeilenAnzahl"] == 3
    assert durchlauf["fremdeEntitaet"] == "Solarertrag"


def test_das_anlagenteil_laesst_sich_selbst_beschriften(durchlauf):
    """Ein fremder Fühler hängt trotzdem an einem Anlagenteil."""
    assert durchlauf["eigeneBeschriftung"] == "Heizhaus"


def test_ueberschriften_und_pumpen_lassen_sich_abschalten(durchlauf):
    assert durchlauf["ueberschriften"] == ["Meine Werte"]
    assert durchlauf["ohnePumpenmarke"] is True


def test_einheit_farbe_und_klick_je_zeile(durchlauf):
    """Ohne Einheit bleibt die Zahl, ohne Klick bleibt die Detailansicht zu."""
    assert durchlauf["ohneEinheit"] == "68"
    assert durchlauf["ohneKlick"] is True
    assert durchlauf["symbolfarbe"] == "var(--red-color)"


def test_umsortieren_behaelt_die_eigenen_angaben(durchlauf):
    assert durchlauf["umsortiert"] == ["sensor.leistung", "sensor.kessel"]
    assert durchlauf["umsortiertName"] == "Leistung"


def test_eigene_sensoren_behalten_ihren_platz_zwischen_den_werten(durchlauf):
    assert durchlauf["mischungBleibt"] == ["sensor.fremd", "sensor.kessel", "sensor.leistung"]
    assert durchlauf["mischungSortiert"] == ["sensor.fremd", "sensor.leistung", "sensor.kessel"]
    assert durchlauf["mischungErgaenzt"] == ["sensor.fremd", "sensor.kessel", "sensor.neu"]


def test_eine_neue_karte_bleibt_bei_der_ersten_anlage(durchlauf):
    assert durchlauf["neueKarteAnlage"] is True


def test_die_ueberschrift_anordnung_steht_nur_ueber_werten(durchlauf):
    assert durchlauf["listeMitWerten"][0] == "Anordnung"
    assert len(durchlauf["listeMitWerten"]) == 3
    assert durchlauf["listeOhneWerte"] == 0


def test_der_editor_nennt_was_aus_der_darstellung_kommt(durchlauf):
    hinweis = durchlauf["hinweis"]
    assert "Darstellung" in hinweis
    for wahl in ("Bei wenig Platz", "Werte", "Beschriftung"):
        assert wahl in hinweis


def test_zeichnung_je_anlagenteil_waehlbar(durchlauf):
    """Wer am Hackgutkessel die Pelletszeichnung will, bekommt sie."""
    assert durchlauf["zeichnungGefragt"] == "kessel-pellets"
    assert durchlauf["zeichenbareTeile"] == ["PuroWIN", "B-PLMi PUFFER", "UML Heizkreis"]
    assert durchlauf["zeichnungenZurWahl"] > 10


def test_mischer_laesst_sich_abwaehlen(durchlauf):
    assert durchlauf["ohneMischermarke"] is True


def test_groesse_kommt_ohne_hass_aus(durchlauf):
    """`getCardSize` und `getGridOptions` laufen vor dem ersten `hass`."""
    assert durchlauf["groesseOhneHass"] > 0
    # Volle Breite des Rasters: Auf halber Spur bleibt für die Werteliste
    # neben dem Bild nur eine schmale Spalte.
    assert durchlauf["rasterOhneHass"]["columns"] == 24
    assert durchlauf["rasterOhneHass"]["min_columns"] == 12
    assert durchlauf["rasterOhneHass"]["rows"] == "auto"


def test_die_karte_zeigt_das_schaubild(durchlauf):
    assert durchlauf["bildVorhanden"] is True
    assert durchlauf["bildAdresse"].startswith("data:image/svg+xml")


def test_die_ueberlagerungen_haengen_am_massstab_der_zeichnung(durchlauf):
    """Sonst bleibt die Schrift in der schmalen Vorschau so groß wie im Dashboard."""
    assert durchlauf["einheitGesetzt"] is True


def test_das_laufrad_ist_eine_eigene_zeichnung(durchlauf):
    """Der Kasten aus HTML trägt die Drehung, das SVG die Zeichnung."""
    assert durchlauf["laufradIstZeichnung"] is True


def test_die_schriftgroesse_der_marken_ist_einstellbar(durchlauf):
    """Ein Maßstab passt nicht jeder Kartenbreite; der Faktor gehört dem Nutzer."""
    assert durchlauf["schriftmass"] == "1.25"


def test_ein_unbekanntes_schriftmass_wird_abgewiesen(durchlauf):
    """Sonst stünde eine falsche Angabe still auf dem Normalmaß."""
    assert durchlauf["unbekanntesMassWirft"] is True


def test_die_gewaehlte_anlage_gilt(durchlauf):
    assert durchlauf["zweiteAnlageAnders"] is True


def test_ein_unbekannter_farbsatz_wird_abgewiesen(durchlauf):
    """Erst der Fehler lässt Home Assistant auf den YAML-Editor zurückfallen."""
    assert durchlauf["unbekannterSatzWirft"] is True


def test_ohne_anlage_steht_ein_hinweis(durchlauf):
    assert durchlauf["hinweisOhneAnlage"] is True


def test_die_bewegung_laesst_sich_abschalten(durchlauf):
    """Wer es ruhig will, behält trotzdem alle Zustände."""
    assert durchlauf["ohneAnimationRuhig"] is True
    assert durchlauf["mitAnimationBewegt"] is True


def test_die_stichleitungen_kehren_beim_entnehmen_um(durchlauf):
    """Beim Entladen verlässt die Wärme den Speicher oben, nicht andersherum."""
    assert durchlauf["senkrechteVorhanden"] > 0
    assert durchlauf["beimEntnehmenRueckwaerts"] is True
    assert durchlauf["beimLadenVorwaerts"] is True


def test_der_waermeerzeuger_stroemt_nach_oben(durchlauf):
    """Kaltes Wasser kommt von unten herauf, heißes verlässt den Kessel oben.

    Ein Verbraucher macht es umgekehrt: Bei ihm laufen beide Stichleitungen
    abwärts, von der Vorlaufleitung hinein und unten in den Rücklauf.
    """
    assert durchlauf["kesselImmerAufwaerts"] is True
    assert durchlauf["verbraucherAbwaerts"] is True


def test_die_ueberlagerungen_folgen_dem_farbsatz(durchlauf):
    """Mischer, Heizkörper und Schichtung liegen über dem Bild, nicht darin.

    Warm und kalt gehen mit dem Satz; Vor- und Rücklauf bleiben, wo sie sind.
    """
    assert durchlauf["grundfarbenMitgeliefert"] == 4
    assert durchlauf["stutzenVorhanden"] is True
    assert durchlauf["stutzenMitLeitungsfarben"] is True
    assert durchlauf["schichtungOhneDunkelwert"] is True


def test_das_rohr_am_mischer_folgt_der_vorlauftemperatur(durchlauf):
    """Ohne Vorlauf gilt die Stellung von 50 %, mit 65 °C ist das Rohr ganz warm."""
    assert durchlauf["stutzenNachVorlauf"] == [50, 100]


# ---------------------------------------------------------------------------
# Eigene Werteauswahl
# ---------------------------------------------------------------------------
def test_waehlbare_werte_nennen_was_die_anlage_fuehrt(werte, anlage):
    """Die Liste kommt aus der Erkennung, nicht aus einer gepflegten Tabelle."""
    teile = werte.waehlbare_werte(anlage["teile"])
    assert [t["titel"] for t in teile] == ["PuroWIN", "B-PLMi PUFFER"]
    kessel = teile[0]
    assert {w["entity"] for w in kessel["werte"]} == {"sensor.kessel_ist", "sensor.leistung"}
    assert all(w["name"] for w in kessel["werte"])
    assert kessel["id"]


def test_jeder_teil_nennt_seine_vorgabe(werte, anlage):
    """Ohne eigene Auswahl gilt, was das Schaubild bisher gezeigt hat."""
    teile = werte.waehlbare_werte(anlage["teile"])
    assert teile[0]["vorgabe"]
    assert set(teile[0]["vorgabe"]) <= {w["entity"] for w in teile[0]["werte"]}


def test_die_auswahl_bestimmt_die_beschriftungen(werte, karte, anlage):
    """Gewählt heißt gezeichnet – und nichts anderes."""
    teile = werte.waehlbare_werte(anlage["teile"])
    auswahl = {teile[0]["id"]: ["sensor.leistung"]}
    bild = karte.anlagenschema(anlage["teile"], auswahl=auswahl)
    kessel = [e for e in bild["elements"] if e["entity"].startswith("sensor.kessel")]
    assert not kessel
    assert any(e["entity"] == "sensor.leistung" for e in bild["elements"])


def test_ein_abgewaehlter_anlagenteil_verschwindet(werte, karte, anlage):
    teile = werte.waehlbare_werte(anlage["teile"])
    bild = karte.anlagenschema(anlage["teile"], teile_aus=[teile[1]["id"]])
    assert not any(e["entity"].startswith("sensor.tp") for e in bild["elements"])


def test_ohne_auswahl_bleibt_alles_wie_bisher(karte, anlage):
    """Der Gleichstand: Wer nichts einstellt, merkt von alledem nichts."""
    assert karte.anlagenschema(anlage["teile"]) == karte.anlagenschema(
        anlage["teile"], auswahl={}, teile_aus=[]
    )


def _heizkreis(*werte: tuple[str, str]) -> dict:
    kreis = _teil("Heizkreis", 14, [("sensor.vorlauf", "Vorlauftemperatur Ist"), *werte])
    kreis["entitaeten"].append(
        {"entity_id": "climate.kreis", "name": "Heizkreis", "hat_wert": True, "bereich": "climate"}
    )
    return kreis


def test_ohne_raumfuehler_nimmt_das_schaubild_die_temperatur_des_thermostats(werte, karte):
    """`0/1` Raumtemperatur Aktueller Wert ist ab Werk aus; der Thermostat liest sie trotzdem."""
    anlage = {"name": "Anlage", "teile": [_heizkreis()]}
    englisch = {"Raumtemperatur": "Room temperature"}
    nutzdaten = karte.schaubild_nutzdaten(anlage, buch=lambda text: englisch.get(text, text))
    raum = [w for w in nutzdaten["schema_werte"] if w["entity"] == "climate.kreis"]
    assert raum == [{**raum[0], "beschriftung": "Raum", "attribut": "current_temperature"}], (
        "Raumtemperatur vom Thermostat fehlt im Schaubild"
    )
    bild = karte.anlagenschema(anlage["teile"])
    marke = next(e for e in bild["elements"] if e["entity"] == "climate.kreis")
    assert marke["attribute"] == "current_temperature"
    teil = nutzdaten["schema_teile"][0]
    assert "climate.kreis" in teil["vorgabe"]
    assert {"entity": "climate.kreis", "name": "Room temperature"}.items() <= next(
        w for w in teil["werte"] if w["entity"] == "climate.kreis"
    ).items()


def test_mit_raumfuehler_bleibt_seine_entitaet_im_schaubild(karte):
    anlage = {"teile": [_heizkreis(("sensor.raum", "Raumtemperatur Ist"))]}
    eintraege = {e["entity"] for e in karte.anlagenschema(anlage["teile"])["elements"]}
    assert eintraege == {"sensor.vorlauf", "sensor.raum"}


def test_eine_auswahl_ohne_thermostat_zeigt_keine_raumtemperatur(werte, karte):
    teile = [_heizkreis()]
    auswahl = {werte.waehlbare_werte(teile)[0]["id"]: ["sensor.vorlauf"]}
    eintraege = {e["entity"] for e in karte.anlagenschema(teile, auswahl=auswahl)["elements"]}
    assert eintraege == {"sensor.vorlauf"}


def test_ein_abgeschalteter_raumfuehler_laesst_den_thermostat_zeigen(karte):
    """`0/1` aus: Die Entität liegt unter `ruhend`, das Schaubild liest den Thermostat."""
    kreis = _heizkreis()
    kreis["ruhend"] = _teil("", 14, [("sensor.raum", "Raumtemperatur Ist")])["entitaeten"]
    marken = {e["entity"]: e for e in karte.anlagenschema([kreis])["elements"]}
    assert set(marken) == {"sensor.vorlauf", "climate.kreis"}
    assert marken["climate.kreis"]["attribute"] == "current_temperature"


def test_ein_gespeicherter_thermostat_zeigt_den_eingeschalteten_raumfuehler(werte, karte):
    """Die Vorgabe wurde mit dem Thermostat gespeichert, später kam `0/1` dazu."""
    alt = [_heizkreis()]
    auswahl = {werte.waehlbare_werte(alt)[0]["id"]: ["sensor.vorlauf", "climate.kreis"]}
    neu = [_heizkreis(("sensor.raum", "Raumtemperatur Ist"))]
    elemente = karte.anlagenschema(neu, auswahl=auswahl)["elements"]
    assert [e["entity"] for e in elemente] == ["sensor.vorlauf", "sensor.raum"]
    assert not any("attribute" in e for e in elemente)
    # Ist der Fühler zusätzlich gewählt, steht er trotzdem nur einmal im Bild.
    auswahl = {k: [*v, "sensor.raum"] for k, v in auswahl.items()}
    elemente = karte.anlagenschema(neu, auswahl=auswahl)["elements"]
    assert [e["entity"] for e in elemente] == ["sensor.vorlauf", "sensor.raum"]


def test_der_editor_gliedert_nach_anlagenteilen(durchlauf):
    """Überkategorien wie bei den Flusskarten: Abschnitt je Anlagenteil."""
    assert durchlauf["abschnitteJeTeil"] == ["PuroWIN", "B-PLMi PUFFER", "UML Heizkreis"]
    assert durchlauf["werteAuswaehlbar"] is True
    assert durchlauf["vorbelegt"] is True


def test_die_liste_zieht_aus_der_ganzen_anlage(durchlauf):
    """Die Liste behauptet nichts über Rohre – dort darf frei gewählt werden."""
    assert durchlauf["zusatzwerteVorrat"] >= 6


def test_der_editor_belegt_die_ueberschriften_in_der_sprache_vor(durchlauf):
    assert durchlauf["vorbelegtEnglisch"] == ["Plant overview", "Values"]


def test_ein_geleertes_feld_blendet_die_ueberschrift_aus(durchlauf):
    """Das Textfeld meldet ein geleertes Feld ohne Wert; die Karte blendet nur bei leerem Text aus."""
    assert durchlauf["titelGeleert"] == ["", None]


def test_ein_wert_aus_beiden_listen_steht_einmal_in_der_karte(durchlauf):
    assert durchlauf["mischungDoppelt"] == ["sensor.fremd", "sensor.kessel", "sensor.leistung"]


def test_das_symbol_der_anlage_wird_nicht_als_eigene_angabe_gespeichert(durchlauf):
    """Sonst bliebe es stehen, wenn die Integration ihr Symbol ändert, und erschiene trotz „Symbol“ aus."""
    assert durchlauf["symbolGespeichert"] == {
        "vorhanden": True,
        "unveraendert": None,
        "gewaehlt": "mdi:star",
        "eigenes": True,
        "ohneSymbole": None,
    }


def test_der_editor_behaelt_yaml_angaben_und_speichert_keine_vorbelegung(durchlauf):
    """Eine gespeicherte Vorbelegung bliebe nach einem Sprachwechsel in der alten Sprache stehen."""
    bewahrt = durchlauf["editorBewahrt"]
    assert durchlauf["editorWerte"] == {
        "unberuehrt": True,
        "abgewaehlt": {durchlauf["editorWerteTeil"]: []},
    }
    assert bewahrt["zeilen"] == {
        "aufbau": "name_links",
        "teil": "aus",
        "symbol": "an",
        "einheit": False,
        "klick": False,
        "farbe": "red",
    }
    assert bewahrt["vorbelegt"] is None
    assert bewahrt["eigen"] == "Keller"
    assert bewahrt["neu"] == "Messwerte"
    assert bewahrt["geleert"] == ""


def test_die_leertaste_oeffnet_eine_zeile_ohne_zu_blaettern(durchlauf):
    assert durchlauf["listeTasten"] == [[True, True], [True, True], [False, False]]


def test_die_liste_des_editors_folgt_der_gewaehlten_anlage(durchlauf):
    assert "PuroWIN" in durchlauf["listeNachAnlagenwechsel"]


def test_alle_anlagen_stehen_zur_wahl(durchlauf):
    assert durchlauf["editorAnlagen"][0] == "Alle Anlagen"


def test_die_ladung_zaehlt_gegen_den_unteren_fuehler(durchlauf):
    """Im Nachlauf ist der obere Bereich wärmer als der Kessel – geladen wird trotzdem."""
    assert durchlauf["laedtImNachlauf"] is True


def test_ein_kalter_kessel_laedt_nicht(durchlauf):
    assert durchlauf["kalterKesselLaedtNicht"] is True


def test_ohne_eigene_ladepumpe_laden_die_kesselpumpen(durchlauf):
    """Es zählt die Pumpe zusammen mit der Temperatur ihres eigenen Kessels."""
    assert durchlauf["kesselpumpen"] == [[True, True], [False, True], [False, True]]


def test_die_karte_zeichnet_sofort_aus_dem_gemerkten_aufbau(durchlauf):
    """Ohne den gemerkten Stand steht die Karte leer, bis die Abfrage zurück ist."""
    assert durchlauf["sofortAusSpeicher"] is True


def test_eine_anlage_mit_eigener_sprache_beschriftet_ihre_karte(durchlauf):
    """Bild und Liste einer niederländischen Anlage, ohne dass die Karte selbst umstellt."""
    assert durchlauf["eigeneSprache"] == {"lang": ["nl", "nl"], "titel": ["Overzicht", "Waarden"]}


# ---------------------------------------------------------------------------
# Beschriftung in der Sprache der Anlage
# ---------------------------------------------------------------------------
ENGLISCH = {
    "BioWIN Pelletskessel": "BioWIN pellet boiler",
    "Warmwasser": "Domestic hot water",
    "Zirkulation": "Circulation",
}


def _texte_im_bild(svg: str) -> list[str]:
    return re.findall(r"<text[^>]*>([^<]*)</text>", svg)


def _anlage_mit_warmwasser() -> dict:
    return {
        "id": "anlage-3",
        "name": "Anlage",
        "teile": [
            _teil("BioWIN Pelletskessel", 9, [("sensor.kessel", "Kesseltemperatur Ist")]),
            _teil(
                "HK1 OG1/2",
                14,
                [
                    ("sensor.vorlauf", "Vorlauftemperatur Ist"),
                    ("sensor.ww", "Warmwasser Ist-Temperatur"),
                    ("sensor.zirk", "WW-Zirkulationstemperatur"),
                ],
            ),
        ],
    }


def test_das_bild_beschriftet_in_der_sprache_der_anlage(karte):
    """Bauteilnamen und abgeleitete Teile stehen übersetzt im Bild, eigene Namen bleiben."""
    buch = lambda text: ENGLISCH.get(text, text)  # noqa: E731
    nutzdaten = karte.schaubild_nutzdaten(_anlage_mit_warmwasser(), buch=buch)
    texte = _texte_im_bild(nutzdaten["schema_svg"])
    assert "BioWIN pellet boiler" in texte
    assert "Domestic hot water" in texte
    assert "Circulation" in texte
    assert "HK1 OG1/2" in texte
    assert not set(texte) & set(ENGLISCH)


def _name_im_bild(karte, name: str) -> str:
    teile = [_teil(name, 14, [("sensor.vorlauf", "Vorlauftemperatur Ist")])]
    svg = karte.schaubild_nutzdaten({"id": "anlage-1", "name": "Anlage", "teile": teile})[
        "schema_svg"
    ]
    return re.search(r"<text data-teil=.*?</text>", svg).group()


def _zeilen(text: str) -> list[str]:
    return re.findall(r"<tspan[^>]*>([^<]*)</tspan>", text)


def test_ein_kurzer_name_bleibt_einzeilig(karte):
    text = _name_im_bild(karte, "HK1 OG1/2")
    assert "<tspan" not in text
    assert 'y="376"' in text


def test_ein_langer_name_bricht_vor_dem_nachbarn_um(karte):
    text = _name_im_bild(karte, "Sehr langer Name dieses Anlagenteils")
    assert _zeilen(text) == ["Sehr langer Name", "dieses Anlagenteils"]
    assert 'y="365"' in text


def test_ein_bindestrich_erlaubt_den_umbruch(karte):
    text = _name_im_bild(karte, "Warmwasser-Zirkulationspumpe")
    assert _zeilen(text) == ["Warmwasser-", "Zirkulationspumpe"]


def test_mehr_als_zwei_zeilen_werden_gekuerzt(karte):
    zeilen = _zeilen(
        _name_im_bild(karte, "Fußbodenheizung im Erdgeschoss des großen Wohnhauses am Hang")
    )
    assert len(zeilen) == 2
    assert "…" in zeilen[1]


def test_ein_gekuerzter_name_behaelt_seinen_schluss(karte):
    """Zwei Heizkreise, die erst das letzte Wort trennt, heißen auch im Bild verschieden."""
    zeilen = {
        seite: _zeilen(
            _name_im_bild(karte, f"Fußbodenheizung Einliegerwohnung Dachgeschoss {seite}")
        )
        for seite in ("Nord", "Süd")
    }
    assert zeilen == {
        "Nord": ["Fußbodenheizung", "Einliegerwohnu… Nord"],
        "Süd": ["Fußbodenheizung", "Einliegerwohnu… Süd"],
    }


def test_ein_einzelnes_langes_wort_wird_gekuerzt(karte):
    text = _name_im_bild(karte, "Warmwasserbereitungszirkulationspumpensteuerung")
    assert "<tspan" not in text
    assert ">Warmwasse…steuerung</text>" in text


def test_ein_umbrochener_name_bleibt_entschaerft(karte):
    zeilen = " ".join(_zeilen(_name_im_bild(karte, "Heizkreis im Keller <Haus> & Garage")))
    assert "&lt;Haus&gt;" in zeilen
    assert "&amp;" in zeilen


def test_die_karte_beschriftet_jede_anlage_mit_ihrem_woerterbuch(karte):
    """Das feste Bild der Lovelace-Karte trägt dieselben Namen."""
    bild = karte.anlagenschema(
        _anlage_mit_warmwasser()["teile"], buch=lambda text: ENGLISCH.get(text, text)
    )
    assert "Domestic hot water" in _texte_im_bild(bild["svg"])
    assert "Warmwasser" not in _texte_im_bild(bild["svg"])


def test_die_karte_folgt_der_darstellung_der_seitenleiste(durchlauf):
    assert durchlauf["darstellung"]["puffer"] == "drei"
    assert durchlauf["darstellung"]["lage"] == "unter"
    assert durchlauf["darstellung"]["ohne"] == "zwei"
