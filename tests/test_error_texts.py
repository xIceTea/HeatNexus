"""Dekodierung der Geräte-Meldungen (FE01msg)."""

from __future__ import annotations

import re

import pytest


def test_ok_message_has_no_faults(error_texts):
    assert error_texts.parse_messages("PUR 09  OK") == []


@pytest.mark.parametrize("platzhalter", ["FMP 09I OK", "MB 00I OK"])
def test_ein_platzhalter_mit_i_ist_keine_meldung(error_texts, platzhalter):
    assert error_texts.parse_messages(platzhalter) == []


def test_single_fault_is_decoded(error_texts):
    msgs = error_texts.parse_messages("PUR 09E346")
    assert len(msgs) == 1
    assert msgs[0]["code"] == 346
    assert msgs[0]["kind"] == "Fehler"
    assert msgs[0]["text"]


def test_multiple_faults_are_collected(error_texts):
    msgs = error_texts.parse_messages("PUR 09E346  PUR 09E322")
    assert [m["code"] for m in msgs] == [346, 322]


def test_duplicate_codes_appear_once(error_texts):
    msgs = error_texts.parse_messages("PUR 09E346  PCM 00E346")
    assert [m["code"] for m in msgs] == [346]


@pytest.mark.parametrize(
    ("letter", "kind"),
    [("E", "Fehler"), ("A", "Alarm"), ("I", "Info")],
)
def test_message_kinds(error_texts, letter, kind):
    msgs = error_texts.parse_messages(f"PUR 09{letter}322")
    assert msgs[0]["kind"] == kind


def test_unknown_code_falls_back(error_texts):
    msgs = error_texts.parse_messages("PUR 09E9999")
    assert msgs == [] or msgs[0]["text"]


def test_none_input(error_texts):
    assert error_texts.parse_messages(None) == []


def test_zusatztabelle_schlaegt_die_mitgelieferte(error_texts):
    """Die Steuerung benennt ihre Störungen selbst und in ihrer Sprache."""
    meldungen = error_texts.parse_messages("XXX 01E346", zusatz={346: "Casing door open"})

    assert meldungen[0]["text"] == "Casing door open"


def test_zusatztabelle_aus_dem_erkennungsstand_hat_textschluessel(error_texts):
    """Nach dem Ablegen als JSON sind die Schlüssel Text, nicht Zahl."""
    meldungen = error_texts.parse_messages("XXX 01E346", zusatz={"346": "Casing door open"})

    assert meldungen[0]["text"] == "Casing door open"


def test_zusatztabelle_ohne_treffer_aendert_nichts(error_texts):
    ohne = error_texts.parse_messages("XXX 01E346")
    mit = error_texts.parse_messages("XXX 01E346", zusatz={999: "irgendwas"})

    assert ohne == mit


def test_englische_meldung_ohne_texte_der_steuerung(error_texts):
    """Ohne Textdatei der Steuerung kommen Text und Abhilfe aus der englischen Tabelle."""
    meldung = error_texts.parse_messages("PUR 09E346", sprache="en")[0]

    assert meldung["text"] == "Cladding door open"
    assert meldung["info"].startswith("Close cladding door")


def test_niederlaendisch_nimmt_die_eigene_tabelle(error_texts):
    meldung = error_texts.parse_messages("PUR 09E346", sprache="nl")[0]

    assert meldung["text"] == "Voordeur open"
    assert meldung["kind"] == "Fout"


def test_der_geraetetext_geht_der_englischen_tabelle_vor(error_texts):
    meldung = error_texts.parse_messages("PUR 09E346", {346: "Door open"}, "en")[0]

    assert meldung["text"] == "Door open"
    assert meldung["info"].startswith("Close cladding door")


def test_sprache_ohne_tabelle_nimmt_die_deutsche(error_texts):
    meldung = error_texts.parse_messages("PUR 09E346", sprache="fr")[0]

    assert meldung["text"] == "Verkleidungstür offen"


def test_unbekannter_code_auf_englisch(error_texts):
    meldung = error_texts.parse_messages("PUR 09E9999", sprache="en")[0]

    assert meldung["text"] == "Unknown code"


def test_jede_sprache_hat_ihre_tabelle(error_texts):
    for sprache in error_texts.SPRACHEN:
        assert error_texts._table(sprache), sprache


@pytest.mark.parametrize(
    ("letter", "kind"),
    [("E", "Error"), ("A", "Alarm"), ("I", "Info")],
)
def test_message_kinds_in_english(error_texts, letter, kind):
    msgs = error_texts.parse_messages(f"PUR 09{letter}322", sprache="en")
    assert msgs[0]["kind"] == kind


def test_die_behebung_aus_der_anleitung_kommt_mit(error_texts):
    meldung = error_texts.parse_messages("PUR 09E346")[0]

    assert meldung["behebung"]
    assert meldung["behebung"] != meldung["info"]


def test_ohne_tabelleneintrag_ist_die_behebung_leer(error_texts):
    tabelle = error_texts._table("de")
    ohne = next(
        int(code[2:])
        for code, eintrag in tabelle.items()
        if code.startswith("FE") and "behebung" not in eintrag
    )

    assert error_texts.parse_messages(f"PUR 09E{ohne}")[0]["behebung"] is None


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_andere_sprachen_bekommen_ihre_eigene_behebung(error_texts, sprache):
    deutsch = error_texts.parse_messages("PUR 09E346")[0]
    meldung = error_texts.parse_messages("PUR 09E346", sprache=sprache)[0]

    assert meldung["behebung"]
    assert meldung["behebung"] not in (deutsch["behebung"], meldung["info"])


def _behebungen(error_texts, sprache):
    return {c: e["behebung"] for c, e in error_texts._table(sprache).items() if "behebung" in e}


def _geruest(text):
    """Zahlen samt Einheit (ohne „O2“), Zeilenzahl und Aufzählung."""
    zahlen = re.findall(r"(?<!O)\d+(?:[.,]\d+)?(?:\s?(?:°C|%))?", text)
    return (
        sorted(zahl.replace(",", ".") for zahl in zahlen),
        text.count("\n"),
        re.findall(r"^\w\)", text, re.M),
    )


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_jede_deutsche_behebung_hat_eine_fassung_in_der_sprache(error_texts, sprache):
    deutsch, fremd = _behebungen(error_texts, "de"), _behebungen(error_texts, sprache)

    assert not deutsch.keys() ^ fremd.keys(), (
        "tools/abhilfe_sprachen.json ergänzen, Generator laufen lassen"
    )
    assert not [c for c in deutsch if fremd[c] == deutsch[c]]


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_die_uebersetzte_behebung_verliert_nichts(error_texts, sprache):
    """Zahlen, Schritte und Verweise an den Fachmann stehen in jeder Fassung."""
    verweise = {
        "Heizungsfachmann": {"en": "heating specialist", "nl": "verwarmingsinstallateur"},
        "Vorhängeschloss": {"en": "padlock", "nl": "hangslot"},
        "noch Glut": {"en": "embers", "nl": "gloeiende as"},
    }
    fremd = _behebungen(error_texts, sprache)
    for code, text in _behebungen(error_texts, "de").items():
        assert _geruest(fremd[code]) == _geruest(text), code
        for wort, je_sprache in verweise.items():
            assert fremd[code].count(je_sprache[sprache]) == text.count(wort), (code, wort)


@pytest.mark.parametrize(
    ("sprache", "wahl"),
    [
        ("de", r"bzw\. Meldung|\bstecken Meldung|kontrollieren bzw\."),
        ("en", r"\bor reset or delete|\bcheck or adjust"),
        ("nl", r"\bof reset of verwijder|\bcontroleer of verstel"),
    ],
)
def test_ein_pflichtschritt_steht_nicht_zur_wahl(error_texts, sprache, wahl):
    """Entriegeln, Prüfen und Zurücksetzen folgen aufeinander und ersetzen einander nicht."""
    behebungen = _behebungen(error_texts, sprache)
    assert not [c for c, text in behebungen.items() if re.search(wahl, text, re.I)]


@pytest.mark.parametrize(
    ("sprache", "andere", "warnungen"),
    [
        ("de", "Andere Kessel:", ("spannungslos", "noch Glut")),
        ("en", "Other boilers:", ("power supply", "embers")),
        ("nl", "Andere ketels:", ("spanningsloos", "gloeiende as")),
    ],
)
def test_die_blockierte_ascheaustragung_warnt_bei_jeder_baureihe(
    error_texts, sprache, andere, warnungen
):
    zeilen = _behebungen(error_texts, sprache)["FE209"].split("\n")
    (purowin,) = [z for z in zeilen if z.startswith("PuroWIN:")]
    (uebrige,) = [z for z in zeilen if z.startswith(andere)]

    assert all(wort in uebrige for wort in warnungen)
    assert warnungen[1] in purowin


def test_der_notschalter_der_heizung_ist_englisch_kein_notheizbetrieb(error_texts):
    assert "heating emergency stop switch" in _behebungen(error_texts, "en")["AL71"]


def test_jede_behebung_ist_bereinigter_text(error_texts):
    """Bildverweise und Abschnittsnummern der Anleitung tragen ohne das Heft nichts."""
    behebungen = _behebungen(error_texts, "de")

    assert behebungen
    for code, text in behebungen.items():
        assert text.strip() == text and text, code
        assert "Fig." not in text and "Pkt." not in text and "WARNUNG" not in text, code


def _text(error_texts, code, sprache):
    """Der Text zu einem Code aus der Tabelle genau dieser Sprache, ohne Rückfall auf Deutsch."""
    tabelle = error_texts._table(sprache)
    return next(
        (tabelle[k]["text"] for c in ("FE", "AL", "IN") if (k := f"{c}{code}") in tabelle), None
    )


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_code_107_traegt_den_text_von_code_17(error_texts, sprache):
    assert _text(error_texts, 107, sprache) == _text(error_texts, 17, sprache)
    assert _text(error_texts, 107, sprache)


@pytest.mark.parametrize(
    ("sprache", "text"),
    [
        ("de", "Brennraumtemperatur zu gering"),
        ("en", "Combustion chamber temperature too low"),
        ("nl", "Branderkamertemperatuur te laag"),
    ],
)
def test_fehler_333_hat_einen_text_in_jeder_sprache(error_texts, sprache, text):
    assert _text(error_texts, 333, sprache) == text


def test_info_604_hat_einen_text(error_texts):
    assert _text(error_texts, 604, "de") == "Fataler Fehler WE Status = 3"
    assert _text(error_texts, 604, "en") == "Fatal error heat generator status = 3"
