"""Der Generator der Geräte-Datenbank: Zusammenführen der Namenslisten.

Drei Listen liefern Datenpunktnamen, geordnet nach Verlässlichkeit. Geprüft
wird die Regel, nach der sie sich überlagern — ein leerer Eintrag der
verlässlicheren Liste darf einen vorhandenen Namen nicht verdrängen.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType

import pytest

WERKZEUG = Path(__file__).resolve().parents[1] / "tools" / "build_device_db.py"


@pytest.fixture(scope="module")
def generator() -> ModuleType:
    """Den Generator ohne Netzzugriff aus der Datei laden."""
    spec = importlib.util.spec_from_file_location("heatnexus_datenbankbau", WERKZEUG)
    assert spec and spec.loader
    modul = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modul
    spec.loader.exec_module(modul)
    return modul


def test_ein_leerer_name_verdraengt_keinen_vorhandenen(generator):
    """Die reguläre Liste hat Vorrang – aber nur, wo sie etwas zu sagen hat."""
    namen = generator.sammle_namen(
        {"oids": {"52/113": "", "0/7": "Kesseltemperatur"}},
        {"oids_oem": {"52/113": "TerraWIN Heat Circuit Use Excess Energy"}},
    )
    assert namen["52/113"] == "TerraWIN Heat Circuit Use Excess Energy"
    assert namen["0/7"] == "Kesseltemperatur"


def test_die_regulaere_liste_gewinnt_wo_sie_etwas_sagt(generator):
    """Dort steht der Name, der auch am Bedienteil erscheint."""
    namen = generator.sammle_namen(
        {"oids": {"0/7": "Kesseltemperatur Ist"}},
        {"oids_oem": {"0/7": "Boiler temperature"}},
    )
    assert namen["0/7"] == "Kesseltemperatur Ist"


def test_nur_leerzeichen_zaehlt_als_leer(generator):
    namen = generator.sammle_namen(
        {"oids": {"52/0": "   "}},
        {"oids_oem": {"52/0": "AEW Evo Actual power consumtion"}},
    )
    assert namen["52/0"] == "AEW Evo Actual power consumtion"


# Eine Ebenendatei in der Form des Herstellers: Datenpunkte einzeln oder in
# Gruppen, die Merkmale am Eintrag, eine Geräteklasse neben `default`.
EBENEN_MIT_MERKMALEN = {
    "default/9": {
        "info": [
            {"oid": "4/92", "endpoint": "object"},
            {"oid": "23/100", "type": "reset", "reset": "0.00"},
        ],
        "service": [{"group_name": "G", "parameters": [{"oid": "42/18", "restart": True}]}],
    },
    "1415/9": {"operate": [{"oid": "4/93", "endpoint": "object"}]},
}


def test_objekt_datenpunkte_kommen_aus_allen_klassen(generator):
    """Ob ein Datenpunkt ein Objekt ist, hängt an ihm, nicht an der Klasse."""
    ebenen = generator.sammle_ebenen(EBENEN_MIT_MERKMALEN, {})
    assert ebenen["9"]["objekte"] == ["4/92", "4/93"]


def test_ruecksetzwerte_werden_uebernommen(generator):
    ebenen = generator.sammle_ebenen(EBENEN_MIT_MERKMALEN, {})
    assert ebenen["9"]["ruecksetzen"] == {"23/100": "0.00"}


def test_neustart_merkmal_wird_auch_in_gruppen_gefunden(generator):
    ebenen = generator.sammle_ebenen(EBENEN_MIT_MERKMALEN, {})
    assert ebenen["9"]["neustart"] == ["42/18"]


def test_fremdsprache_nimmt_namen_und_auswahltexte_der_herstellerdatei(generator):
    sprache = generator.sammle_sprache(
        {"oids": {"0/0": "Outside temperature", "0/1": " "}, "enums": {"9/75": {"1": "On"}}},
        {"0/1": "Room temperature"},
        "en",
    )
    assert sprache["names"] == {"0/0": "Outside temperature", "0/1": "Room temperature"}
    assert sprache["enums"]["9/75"] == {"1": "On"}
    assert sprache["enums"]["54/21"]["2"] == "Heat pump only"


def test_standby_an_der_heizgrenze_hat_einen_eigenen_text(generator):
    datei = {"enums": {"2/9": {"0": "Standby", "8": "Standby"}}}

    assert generator.sammle_enums(datei)["2/9"] == {"0": "Standby", "8": "Standby Heizgrenze"}
    englisch = generator.sammle_enums({"enums": {"2/9": {"8": "Stand-by"}}}, "en")
    assert englisch["2/9"]["8"] == "Stand-by heating limit"
    niederlaendisch = generator.sammle_enums({"enums": {"2/9": {"8": "Standby"}}}, "nl")
    assert niederlaendisch["2/9"]["8"] == "Standby verwarmingsgrens"


def test_sg_ready_status_nennt_den_betriebszustand(generator):
    datei = {
        "enums": {
            "54/49": {
                "0": "Aus",
                "1": "Zustand 1",
                "2": "Zustand 2",
                "3": "Zustand 3",
                "4": "Zustand 4",
            }
        }
    }

    assert generator.sammle_enums(datei)["54/49"] == {
        "0": "Aus",
        "1": "Sperre",
        "2": "Normalbetrieb",
        "3": "Einschaltempfehlung",
        "4": "Einschaltbefehl",
    }
    assert generator.sammle_enums(datei, "en")["54/49"]["3"] == "Switch-on recommendation"
    assert generator.sammle_enums(datei, "nl")["54/49"]["2"] == "Normaal bedrijf"


def test_hydraulikschema_solar_und_analog_sollwert_tragen_texte(generator):
    """Belegte Werte von `58/86` und `20/106` heißen in allen Sprachen; die übrigen behalten ihren Text."""
    datenbank = json.loads((generator.ZIEL / "device_db.json").read_text(encoding="utf-8"))
    sprachen = {"de": datenbank, **datenbank["sprachen"]}
    analog = {s: [inhalt["enums"]["20/106"][w] for w in "0123"] for s, inhalt in sprachen.items()}
    assert analog == {
        "de": ["Temperatur", "Leistung", "Aus", "Stufe 3"],
        "en": ["Temperature", "Power", "Off", "Stage 3"],
        "nl": ["Temperatuur", "Vermogen", "Uit", "Stand 3"],
    }
    for inhalt in sprachen.values():
        solar = inhalt["enums"]["58/86"]
        assert not any(solar[w].isdigit() for w in "12345")
        assert (solar["0"], solar["6"], solar["21"]) == ("0", "6", "21")
        assert len(set(solar.values())) == 22
    assert datenbank["enums"]["58/86"]["2"] == "Warmwasserbeladung"


def test_die_geraetedatei_der_fremdsprache_liegt_neben_der_deutschen(generator, tmp_path):
    deutsch = tmp_path / "PW_VarIdentTexte_de.xml"
    englisch = tmp_path / "PW_VarIdentTexte_en.xml"
    englisch.write_text(
        '<VarIdentTexte lang="en"><gn id="0"><mn id="1">Actual</mn></gn></VarIdentTexte>',
        encoding="utf-8",
    )
    assert generator.geraetetexte_fuer(deutsch, "en") == englisch
    assert generator.geraetetexte_fuer(deutsch, "it") is None
    assert generator.geraetetexte_fuer(None, "en") is None


def test_jede_erzeugte_stoerungstabelle_wird_gelesen(generator, error_texts):
    assert set(error_texts.SPRACHEN) == {"de", *generator.FREMDSPRACHEN}


def test_die_englischen_stoerungstexte_decken_die_deutschen_ab(error_texts):
    assert set(error_texts._table("en")) == set(error_texts._table("de"))


def test_eine_ergaenzte_stoerung_steht_in_allen_sprachen(generator):
    for sprache in ("de", *generator.FREMDSPRACHEN):
        tabelle: dict = {}
        generator.ergaenze_stoerungen(tabelle, sprache)
        assert set(tabelle["FE242"]) == {"text", "info"}


def test_ein_herstellertext_hat_vorrang_vor_der_ergaenzung(generator):
    tabelle = {"FE242": {"text": "vom Hersteller"}}
    generator.ergaenze_stoerungen(tabelle, "de")
    assert tabelle["FE242"] == {"text": "vom Hersteller"}


def _fassung(text: str, *baureihen: str) -> dict:
    return {"behebung": text, "baureihen": list(baureihen), "quellen": []}


def test_die_behebung_kommt_aus_der_ersten_fassung(generator):
    tabelle = {"AL76": {"text": "Kesselfühler defekt", "info": "Fühler prüfen."}}
    abhilfe = {
        "codes": {
            "AL76": [_fassung("Zurücksetzen.", "PuroWIN"), _fassung("Reset drücken.", "LogWIN")]
        }
    }

    assert generator.ergaenze_behebung(tabelle, abhilfe) == 1
    assert tabelle["AL76"] == {
        "text": "Kesselfühler defekt",
        "info": "Fühler prüfen.",
        "behebung": "Zurücksetzen.",
    }


def test_eine_behebung_ohne_stoerungstext_legt_keinen_eintrag_an(generator):
    tabelle = {"FE346": {"text": "Verkleidungstür offen"}}

    assert (
        generator.ergaenze_behebung(tabelle, {"codes": {"FE999": [_fassung("x", "PuroWIN")]}}) == 0
    )
    assert tabelle == {"FE346": {"text": "Verkleidungstür offen"}}


def test_ohne_abhilfedatei_bleibt_die_tabelle_wie_sie_ist(generator):
    tabelle = {"FE346": {"text": "Verkleidungstür offen"}}

    assert generator.ergaenze_behebung(tabelle, {}) == 0
    assert tabelle == {"FE346": {"text": "Verkleidungstür offen"}}


# Hebungen über die Herstellerebene, für die noch keine Quelle verzeichnet ist.
# Die Liste darf nur schrumpfen: Wer einen Beleg in BELEGE einträgt, nimmt die
# Adresse hier heraus; eine neue Hebung ohne Beleg lässt den Test scheitern.
OHNE_BELEG: frozenset[str] = frozenset(
    {"10:2/0", "10:58/12", "10:58/115"}
    | {f"16:{a}" for a in ("1/7", "1/15", "1/22", "1/100", "22/75", "9/0", "5/1")}
)


def _hebungen(generator) -> set[str]:
    return {
        f"{fct}:{adresse}"
        for fct, je_ebene in generator.UEBERSTEUERUNG.items()
        for adressen in je_ebene.values()
        for adresse in adressen
    }


def _belegt(generator) -> set[str]:
    return {
        f"{fct}:{adresse}"
        for fct, quellen in generator.BELEGE.items()
        for adressen in quellen.values()
        for adresse in adressen
    }


def test_jede_hebung_ueber_die_herstellerebene_hat_einen_beleg(generator):
    unbelegt = _hebungen(generator) - _belegt(generator)
    assert sorted(unbelegt - OHNE_BELEG) == [], "neue Hebung ohne Eintrag in BELEGE"


def test_die_ausnahmeliste_enthaelt_nur_hebungen_ohne_beleg(generator):
    assert sorted(OHNE_BELEG & _belegt(generator)) == [], "belegt: aus OHNE_BELEG streichen"
    assert sorted(OHNE_BELEG - _hebungen(generator)) == [], "keine Hebung mehr: streichen"


def test_kein_beleg_ohne_hebung(generator):
    assert sorted(_belegt(generator) - _hebungen(generator)) == []


def test_der_herstellertext_geht_der_eigenen_uebersetzung_vor(generator):
    sprachen = {"nl": {"names": {"0/7": "Keteltemperatuur"}}}
    eigene = {
        "0/7": {"de": "Kesseltemperatur", "nl": "Temperatuur ketel"},
        "41/15": {"de": "Minimale Laufzeit", "nl": "Minimale looptijd"},
    }
    namen = {"0/7": "Kesseltemperatur", "41/15": "Minimale Laufzeit"}
    ergaenzt, veraltet = generator.ergaenze_eigene_namen(namen, sprachen, eigene)
    assert sprachen["nl"]["names"] == {"0/7": "Keteltemperatuur", "41/15": "Minimale looptijd"}
    assert (ergaenzt, veraltet) == ({"nl": 1}, [])


def test_eine_uebersetzung_mit_geaendertem_deutschen_namen_bleibt_draussen(generator):
    sprachen = {"nl": {"names": {}}}
    eigene = {"41/15": {"de": "Minimale Laufzeit", "nl": "Minimale looptijd"}}
    _, veraltet = generator.ergaenze_eigene_namen(
        {"41/15": "Minimale Laufzeit Schnecke"}, sprachen, eigene
    )
    assert sprachen["nl"]["names"] == {}
    assert veraltet == ["41/15"]


def test_jede_eigene_uebersetzung_steht_in_der_datenbank(generator):
    """Fehlt sie, lief der Generator nach der letzten Änderung nicht."""
    db = json.loads(
        (WERKZEUG.parents[1] / "custom_components/heatnexus/device_db.json").read_text(
            encoding="utf-8"
        )
    )
    eigene = json.loads(generator.EIGENE_NAMEN.read_text(encoding="utf-8"))
    veraltet = sorted(a for a, f in eigene.items() if db["names"].get(a) != f["de"])
    fehlt = sorted(
        f"{sprache} {adresse}"
        for adresse, fassungen in eigene.items()
        for sprache in generator.FREMDSPRACHEN
        if sprache in fassungen and adresse not in db["sprachen"][sprache]["names"]
    )
    assert (veraltet, fehlt) == ([], [])


def test_ein_gruppenschluessel_bekommt_den_herstellertext_gleichen_inhalts(generator):
    eintraege = [{"group_name": "pump_supplementary_boiler", "parameters": [{"oid": "7/21"}]}]
    gruppen = generator._gruppen(eintraege, {"EmStrId_PUMP_FOR_ZSK": "Pumpe ZSK"})
    assert gruppen == {"Pumpe ZSK": ["7/21"]}


def test_ein_gruppenschluessel_ohne_herstellertext_ergibt_keine_gruppe(generator):
    eintraege = [{"group_name": "group-oem-50", "parameters": [{"oid": "51/114"}]}]
    assert generator._gruppen(eintraege, {}) == {}


def test_kein_gruppenname_der_datenbank_ist_ein_roher_schluessel():
    db = json.loads(
        (WERKZEUG.parents[1] / "custom_components/heatnexus/device_db.json").read_text(
            encoding="utf-8"
        )
    )
    roh = sorted(
        name
        for ebenen in db["layers"].values()
        for name in (ebenen.get("groups") or {})
        if name.startswith(("EmStrId_", "group-")) or "_" in name
    )
    assert roh == []


def test_eine_korrektur_ersetzt_nur_den_genannten_herstellertext(generator):
    sprachen = {
        "nl": {
            "names": {"39/76": "Status brandstoreservoir", "11/76": "Cascade nieuw"},
            "enums": {"20/20": {"2": "medium ", "3": "hoog"}},
        }
    }
    korrekturen = {
        "nl": {
            "names": {
                "39/76": ["Status brandstoreservoir", "Status brandstofreservoir"],
                "11/76": ["Casacadefunctie", "Cascadefunctie"],
            },
            "enums": {"20/20": {"2": ["medium", "gemiddeld"]}},
        }
    }
    geaendert, veraltet = generator.korrigiere_herstellertexte(sprachen, korrekturen)
    assert sprachen["nl"]["names"] == {
        "39/76": "Status brandstofreservoir",
        "11/76": "Cascade nieuw",
    }
    assert sprachen["nl"]["enums"]["20/20"] == {"2": "gemiddeld", "3": "hoog"}
    assert geaendert == {"nl": 2}
    assert veraltet == ["nl 11/76"]


def test_jede_korrektur_steht_in_der_datenbank():
    paket = WERKZEUG.parents[1] / "custom_components" / "heatnexus"
    datenbank = json.loads((paket / "device_db.json").read_text(encoding="utf-8"))
    korrekturen = json.loads(
        (WERKZEUG.parent / "herstellerdaten_korrekturen.json").read_text(encoding="utf-8")
    )
    for sprache, art in korrekturen.items():
        tabelle = datenbank["sprachen"][sprache]
        for adresse, (_, eigen) in art.get("names", {}).items():
            assert tabelle["names"][adresse] == eigen
        for adresse, werte in art.get("enums", {}).items():
            for wert, (_, eigen) in werte.items():
                assert tabelle["enums"][adresse][wert] == eigen


def test_eine_neue_nummer_uebernimmt_die_behebung_der_alten(generator):
    tabelle = {
        "FE268": {"text": "Türschalter defekt", "behebung": "Schalter prüfen."},
        "AL68": {"text": "Türschalter defekt"},
        "FE281": {"text": "Fühler defekt"},
        "AL81": {"text": "Fühler defekt"},
    }
    generator.ergaenze_gleiche_behebung(tabelle)
    assert tabelle["AL68"]["behebung"] == "Schalter prüfen."
    assert "behebung" not in tabelle["AL81"]


def test_die_behebung_kommt_nur_zum_passenden_deutschen_text_in_die_sprache(generator):
    tabellen = {
        "de": {
            "FE1": {"behebung": "Tür schließen."},
            "FE2": {"behebung": "Neu gefasst."},
            "FE3": {"text": "ohne Abhilfe"},
        },
        "en": {"FE1": {}, "FE2": {}, "FE3": {}},
    }
    fassungen = {"Tür schließen.": {"en": "Close the door."}, "Alt gefasst.": {"en": "Old."}}

    assert generator.uebersetze_behebung(tabellen, fassungen) == ["FE2"]
    assert tabellen["en"] == {"FE1": {"behebung": "Close the door."}, "FE2": {}, "FE3": {}}


def test_eine_berichtigung_greift_nur_beim_bekannten_wortlaut(generator):
    tabelle = {
        "FE1": {"behebung": "Tür offnen."},
        "FE2": {"behebung": "Neuer Wortlaut."},
        "FE3": {"text": "ohne Abhilfe"},
    }
    korrekturen = {code: [["offnen", "öffnen"]] for code in ("FE1", "FE2", "FE3", "FE4")}

    assert generator.berichtige_behebung(tabelle, korrekturen) == ["FE2"]
    assert tabelle["FE1"]["behebung"] == "Tür öffnen."
    assert tabelle["FE2"]["behebung"] == "Neuer Wortlaut."


def test_die_ausgelieferten_texte_tragen_jede_berichtigung(generator):
    texte = json.loads((generator.ZIEL / "error_texts_de.json").read_text(encoding="utf-8"))
    korrekturen = json.loads(generator.ABHILFE_KORREKTUREN.read_text(encoding="utf-8"))
    for code, paare in korrekturen.items():
        for wortlaut, eigene in paare:
            assert eigene in texte[code]["behebung"], code
            assert wortlaut not in texte[code]["behebung"], code


@pytest.mark.parametrize(
    ("sprache", "tueren"),
    [
        ("de", ("Brennraumtür", "Verkleidungstür")),
        ("en", ("combustion chamber door", "cladding door")),
        ("nl", ("branderkamerdeur", "voordeur")),
    ],
)
def test_die_offene_brennraumtuer_nennt_beide_tueren(error_texts, sprache, tueren):
    (eintrag,) = error_texts.parse_messages("PUR 09E345", sprache=sprache)
    assert all(tuer in eintrag["behebung"] for tuer in tueren)


def test_die_ausgelieferten_texte_nennen_die_behebung_unter_beiden_nummern(generator):
    texte = json.loads((generator.ZIEL / "error_texts_de.json").read_text(encoding="utf-8"))
    for neu, alt in generator.GLEICHE_BEHEBUNG.items():
        assert texte[neu]["behebung"] == texte[alt]["behebung"]


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_die_brennraumtemperatur_verweist_auf_die_hauptreinigung(generator, sprache):
    """FE323 und FE330 nennen den Hinweis des Bediengeräts, nicht den eines anderen Codes."""
    texte = json.loads((generator.ZIEL / f"error_texts_{sprache}.json").read_text(encoding="utf-8"))
    assert texte["FE330"]["info"] == texte["FE323"]["info"] == texte["FE321"]["info"]
    if sprache == "de":
        assert "Hauptreinigung" in texte["FE330"]["info"]
        assert texte["AL188"]["text"] == texte["AL188"]["info"] == "Interner Fehler"


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
@pytest.mark.parametrize("meldung", ["E192", "E201", "E203", "I485"])
def test_codes_aus_den_anleitungen_nennen_text_und_abhilfe(error_texts, meldung, sprache):
    """Auch Codes, die in der Texttabelle des Herstellers fehlen, stehen nicht als Nummer da."""
    (eintrag,) = error_texts.parse_messages(f"PUR 09{meldung}", sprache=sprache)
    assert eintrag["text"] != error_texts._UNBEKANNT[sprache]
    assert eintrag["info"]


def test_die_ausgelieferten_texte_enthalten_jede_ergaenzung(generator, error_texts):
    for sprache in ("de", *generator.FREMDSPRACHEN):
        tabelle = error_texts._table(sprache)
        for code, je_sprache in generator.ERGAENZTE_STOERUNGEN.items():
            for feld, text in je_sprache[sprache].items():
                assert tabelle[code][feld] == text
        for code, vorbild in generator.GLEICHE_STOERUNGEN.items():
            assert tabelle[code] == tabelle[vorbild]
