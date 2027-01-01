"""Die Suche im Hilfe-Reiter.

Gefiltert wird im Browser, geprüft wird deshalb in Node — dieselbe Rechnung,
dieselbe Datei. Zwei Fälle tragen den Rest: Die Suche muss auch im Text
greifen, nicht nur im Titel (wer einen Begriff sucht, kennt die Überschrift
meist nicht), und Groß- und Kleinschreibung darf keine Rolle spielen.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

MODUL = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "heatnexus"
    / "frontend"
    / "teile"
    / "hilfe.js"
)

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node nicht vorhanden")


@pytest.fixture(scope="module")
def rechnung(tmp_path_factory) -> dict:
    """Die reine Filterfunktion einmal in Node ausführen."""
    skript = tmp_path_factory.mktemp("hilfe") / "pruefung.mjs"
    adresse = MODUL.resolve().as_uri()
    skript.write_text(
        f"""
import {{ filtern, zusammenfassen }} from "{adresse}";

const eintraege = [
  {{ titel: "Serviceausbrand", hilfe: "Brennt den Kessel gezielt aus." }},
  {{ titel: "Warmwasser", hilfe: "Der eingestellte Wert ist der Ausschaltpunkt.", suchwoerter: "duschen, Boiler, as" }},
];

console.log(
  JSON.stringify({{
    leer: filtern(eintraege, "").length,
    nur_leerzeichen: filtern(eintraege, "   ").length,
    im_titel: filtern(eintraege, "service").map((e) => e.titel),
    im_text: filtern(eintraege, "ausschaltpunkt").map((e) => e.titel),
    gross_klein: filtern(eintraege, "SERVICE").map((e) => e.titel),
    ohne_treffer: filtern(eintraege, "Dampfmaschine").length,
    geordnet: zusammenfassen(
      ["Mode", "Underfloor", "Boiler", "Überhitzung", "Vorlauf"].map((titel) => ({{ titel, hilfe: titel }})), "de"
    ).map((e) => e.titel),
    leere_liste: filtern([], "service").length,
    suchwort: filtern(eintraege, "Dusche").map((e) => e.titel),
    gebeugt: filtern(eintraege, "boilers").map((e) => e.titel),
    kurz_kein_stamm: filtern(eintraege, "asche").length,
    wortgruppe: filtern([{{ titel: "Raumtemperatur", suchwoerter: "zu warm, zu kalt" }}, eintraege[1]], "Warmwasser").map((e) => e.titel),
    mehrere: filtern(eintraege, "boiler eingestellte").map((e) => e.titel),
    eines_fehlt: filtern(eintraege, "boiler service").length,
    kopf_zuerst: filtern(
      [{{ titel: "A", hilfe: "Urlaub im Text" }}, {{ titel: "B", hilfe: "x", suchwoerter: "Urlaub" }}],
      "urlaub"
    ).map((e) => e.titel),
  }})
);
""",
        encoding="utf-8",
    )
    ausgabe = subprocess.run(
        ["node", str(skript)], capture_output=True, text=True, encoding="utf-8", check=True
    )
    return json.loads(ausgabe.stdout)


def test_die_liste_folgt_dem_angezeigten_titel(rechnung):
    """Der Server ordnet nach dem deutschen Titel; auf Englisch stünde „Mode“ sonst vor „Boiler“."""
    assert rechnung["geordnet"] == ["Boiler", "Mode", "Überhitzung", "Underfloor", "Vorlauf"]


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_waermer_fuehrt_nicht_zum_warmwasser(sprache):
    """Ein Suchwort ab vier Zeichen gilt als Wortstamm; „warm“ träfe auch „warmer“."""
    texte = json.loads(
        (MODUL.parents[2] / "sprachen" / f"{sprache}.json").read_text(encoding="utf-8")
    )
    worte = texte["duschen, Dusche, baden, Boiler, Speicher, heißes Wasser"]
    assert "warm" not in worte.replace(",", " ").split()


def test_ohne_suche_bleibt_alles_stehen(rechnung):
    assert rechnung["leer"] == 2
    assert rechnung["nur_leerzeichen"] == 2


def test_die_suche_greift_im_titel(rechnung):
    assert rechnung["im_titel"] == ["Serviceausbrand"]


def test_die_suche_greift_auch_im_text(rechnung):
    """Wer nach einem Begriff sucht, kennt die Überschrift nicht."""
    assert rechnung["im_text"] == ["Warmwasser"]


def test_gross_und_kleinschreibung_spielt_keine_rolle(rechnung):
    assert rechnung["gross_klein"] == ["Serviceausbrand"]


def test_ohne_treffer_bleibt_die_liste_leer(rechnung):
    assert rechnung["ohne_treffer"] == 0
    assert rechnung["leere_liste"] == 0


def test_alltagswoerter_finden_die_erklaerung(rechnung):
    """Auch gebeugt und zu mehreren; jedes Wort muss vorkommen."""
    assert rechnung["suchwort"] == ["Warmwasser"]
    assert rechnung["gebeugt"] == ["Warmwasser"]
    assert rechnung["kurz_kein_stamm"] == 0
    assert rechnung["mehrere"] == ["Warmwasser"]
    assert rechnung["eines_fehlt"] == 0


def test_treffer_im_titel_und_suchwort_stehen_vorn(rechnung):
    assert rechnung["kopf_zuerst"] == ["B", "A"]


def test_ein_wort_aus_einer_wortgruppe_ist_kein_wortstamm(rechnung):
    """„zu warm“ gehört zur Raumtemperatur und darf „Warmwasser“ nicht treffen."""
    assert rechnung["wortgruppe"] == ["Warmwasser"]
