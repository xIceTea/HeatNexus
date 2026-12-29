"""Die Wörterbücher der Oberfläche.

Der deutsche Text ist der Schlüssel. Ein Eintrag, der nicht mehr im Quelltext
steht, fällt niemandem auf; ein fehlender lässt die Stelle deutsch. Geprüft
wird deshalb beides gegen die Texte, die die Oberfläche wirklich setzt.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re

import pytest

from .conftest import load_standalone

ORDNER = Path(__file__).parent.parent / "custom_components" / "heatnexus" / "sprachen"
PLATZHALTER = re.compile(r"\{(\w+)\}")


@pytest.fixture(scope="module")
def texte():
    """Das Modul kommt ohne Home Assistant aus."""
    return load_standalone("texte")


def test_jede_sprache_ist_eine_flache_zuordnung():
    """Ein verschachtelter Eintrag würde stumm nie greifen."""
    for datei in ORDNER.glob("*.json"):
        inhalt = json.loads(datei.read_text(encoding="utf-8"))
        assert all(isinstance(v, str) and v for v in inhalt.values()), datei.name


def test_kein_schluessel_steht_doppelt():
    """JSON behält still den letzten; der erste Eintrag wäre wirkungslos."""
    doppelt: list[str] = []

    def pruefen(paare: list[tuple[str, object]]) -> dict[str, object]:
        schluessel = [k for k, _ in paare]
        doppelt.extend(f"{datei.name}: {k}" for k in set(schluessel) if schluessel.count(k) > 1)
        return dict(paare)

    komponente = ORDNER.parent
    for datei in (
        *ORDNER.glob("*.json"),
        komponente / "strings.json",
        *(komponente / "translations").glob("*.json"),
    ):
        json.loads(datei.read_text(encoding="utf-8"), object_pairs_hook=pruefen)
    assert not doppelt, sorted(doppelt)


def test_deutsch_bleibt_ohne_woerterbuch(texte):
    """Die Quellsprache schlägt nichts nach."""
    assert texte.Woerterbuch("de")("Übersicht") == "Übersicht"
    assert texte.Woerterbuch("de").fuer_frontend == {}


def test_englisch_uebersetzt(texte):
    """Ein bekannter Text kommt englisch zurück, ein unbekannter unverändert."""
    englisch = texte.Woerterbuch("en")
    assert englisch("Übersicht") == "Overview"
    assert englisch("Nebengelass") == "Nebengelass"


@pytest.mark.parametrize("sprache", ["en", "nl"])
@pytest.mark.parametrize(("kurz", "lang"), [("Asche", "Bis Ascheentleerung")])
def test_badge_nennt_den_begriff_ihres_sensors(texte, sprache, kurz, lang):
    """Kurzname der Badge und Name des Sensors verwenden denselben Begriff."""
    woerter = texte.Woerterbuch(sprache)
    assert woerter(lang).lower().endswith(woerter(kurz).lower())


def test_unbekannte_sprache_faellt_auf_englisch(texte):
    """Wer fremd wählt, versteht die deutsche Quelle meist nicht."""
    assert texte.Woerterbuch("it")("Übersicht") == "Overview"


def test_eigene_sprache_liegt_ueber_dem_englischen(texte):
    """Niederländisch nimmt seine eigenen Einträge, für Fehlendes gilt Englisch."""
    niederlaendisch = texte.Woerterbuch("nl")
    assert niederlaendisch("heute") == "vandaag"
    assert texte.Woerterbuch("fr")("heute") == "today"


@pytest.mark.parametrize("sprache", ["nl"])
def test_namenszusaetze_gibt_es_in_jeder_sprache_der_datenpunkte(sprache):
    """Diese Texte setzt HeatNexus selbst in Namen; ohne eigene Fassung entstünden Mischnamen."""
    englisch = json.loads((ORDNER / "en.json").read_text(encoding="utf-8"))
    eigene = json.loads((ORDNER / f"{sprache}.json").read_text(encoding="utf-8"))
    namen = {
        "heute",
        "seit Start",
        "seit Heizstart",
        "zurücksetzen",
        "Laufzeit Zyklus",
        "Laufzeit heute",
        "Werte jetzt abfragen",
        "Datenpunkt {gnmn}",
        "Wert {wert}",
        "Unbekannt ({wert})",
        "Anforderungstemperatur",
        "Einschaltpunkt",
        "Einschaltpunkt Delta",
        "WW-Einschaltpunkt",
        "WW-Einschaltpunkt Delta",
    }
    assert namen <= set(englisch)
    assert sorted(namen - set(eigene)) == []


def test_nur_bekannte_felder_werden_uebersetzt(texte):
    """Ein selbst vergebener Name steht in denselben Feldern und darf nicht wandern."""
    baum = {"titel": "Übersicht", "entity": "sensor.uebersicht", "kinder": [{"titel": "Wartung"}]}
    ergebnis = texte.uebersetze_baum(baum, texte.Woerterbuch("en"))
    assert ergebnis["titel"] == "Overview"
    assert ergebnis["entity"] == "sensor.uebersicht"
    assert ergebnis["kinder"][0]["titel"] == "Maintenance"


@pytest.mark.parametrize(
    ("deutsch", "englisch"),
    [
        ("Sonnentag – 21,0\u202f°C bis 16:54.", "Sunny day – 21.0\u202f°C until 16:54."),
        (
            "Heizt nach Programm – gedämpfte AT 16,8\u202f°C, Raum 21,3\u202f°C. Die Räume fordern Wärme an.",
            "Heating by program – damped outdoor temp. 16.8\u202f°C, room 21.3\u202f°C. The rooms call for heat.",
        ),
        (
            "Absenkung von Hand beendet. Pausiert bis 05:00.",
            "Setback ended by hand. Paused until 05:00.",
        ),
        ("Außen 3,0\u202f°C – zurück ins Programm.", "Outdoor 3.0\u202f°C – back to the program."),
        ("Räume −0,6 K – zurück ins Programm.", "Rooms −0.6 K – back to the program."),
        (
            "Estrich an der Steuerung – keine Eingriffe.",
            "Screed drying at the controller – no interventions.",
        ),
        (
            "Heizgrenzen der Steuerung: Heizbetrieb 18,0\u202f°C, Absenkbetrieb 5,0\u202f°C.",
            "Controller heating limits: Heating mode 18.0\u202f°C, setback mode 5.0\u202f°C.",
        ),
        (
            "Solaranlage liefert – 21,0\u202f°C bis 16:54.",
            "Solar thermal system delivers – 21.0\u202f°C until 16:54.",
        ),
    ],
)
def test_saetze_mit_zahlen_kommen_uebersetzt(texte, deutsch, englisch):
    """Ein Satz mit Werten trifft sein Muster; die Werte bleiben, eingebettete Sätze werden mit übersetzt."""
    assert texte.Woerterbuch("en").satz(deutsch) == englisch


def test_franzoesisch_behaelt_das_dezimalkomma(texte):
    """Französisch schreibt Dezimalzahlen mit Komma, Englisch mit Punkt."""
    satz = "Sonnentag – 21,0\u202f°C bis 16:54."
    assert "21,0" in texte.Woerterbuch("fr").satz(satz)
    assert "21.0" in texte.Woerterbuch("en").satz(satz)


def test_fuellen_ersetzt_jeden_platzhalter_einmal(texte):
    """Ein Wert, der selbst wie ein Platzhalter aussieht, bleibt Text; Unbekanntes bleibt stehen."""
    satz = texte.fuellen("{name} von {alt} auf {neu}", name="Wert {neu}", alt="1", neu="2")
    assert satz == "Wert {neu} von 1 auf 2"
    assert texte.fuellen("{a} und {b}", a="1") == "1 und {b}"


def test_unbekannter_satz_bleibt_deutsch(texte):
    """Ohne passendes Muster bleibt der Satz stehen, auf Deutsch sowieso."""
    assert texte.Woerterbuch("en").satz("Etwas ganz anderes 12 %.") == "Etwas ganz anderes 12 %."
    assert (
        texte.Woerterbuch("de").satz("Sonnentag – 21,0 °C bis 16:54.")
        == "Sonnentag – 21,0 °C bis 16:54."
    )


@pytest.mark.parametrize(("sprache", "komma"), [("en", "."), ("nl", ",")])
def test_jedes_satzmuster_trifft_nur_sich_selbst(texte, sprache, komma):
    """Mit Beispielwerten gefüllt, übersetzt jedes Muster zu seiner eigenen Fassung.

    Ein anderes Muster mit längerem festem Anteil darf den Satz nicht an sich ziehen.
    """
    woerterbuch = texte.Woerterbuch(sprache)
    for deutsch, fremd in json.loads(
        (ORDNER / f"{sprache}.json").read_text(encoding="utf-8")
    ).items():
        namen = PLATZHALTER.findall(deutsch)
        fest = PLATZHALTER.sub("", deutsch).strip()
        if not namen or len(fest) < texte.MUSTER_MIN_ZEICHEN:
            continue
        beispiel, erwartet = deutsch, fremd
        for nummer, name in enumerate(namen):
            beispiel = beispiel.replace("{" + name + "}", f"{nummer + 1},5")
            erwartet = erwartet.replace("{" + name + "}", f"{nummer + 1}{komma}5")
        assert woerterbuch.satz(beispiel) == erwartet, deutsch


# Sprachen, die jeden Eintrag des Englischen selbst führen; ein Rückfall wäre dort ein Mischtext.
VOLLSTAENDIG = ("nl",)


@pytest.mark.parametrize("sprache", VOLLSTAENDIG)
def test_vollstaendige_sprache_fuehrt_jeden_englischen_eintrag(sprache):
    """Ein neuer Text mit englischer Fassung erschiene sonst englisch mitten im Niederländischen."""
    englisch = json.loads((ORDNER / "en.json").read_text(encoding="utf-8"))
    eigene = json.loads((ORDNER / f"{sprache}.json").read_text(encoding="utf-8"))
    assert sorted(set(englisch) - set(eigene)) == []


def test_jede_uebersetzung_traegt_die_platzhalter_ihres_schluessels():
    """Ein vergessener oder umbenannter Platzhalter ließe einen Wert verschwinden."""
    for datei in ORDNER.glob("*.json"):
        for deutsch, fremd in json.loads(datei.read_text(encoding="utf-8")).items():
            assert sorted(PLATZHALTER.findall(deutsch)) == sorted(PLATZHALTER.findall(fremd)), (
                datei.name,
                deutsch,
            )


def test_jede_kachelbeschriftung_ist_uebersetzt(texte):
    """Ein neuer Text ohne Eintrag bliebe in jeder Sprache deutsch."""
    muster = load_standalone("panel.muster")
    beschriftungen = {
        zeile[1]
        for name in dir(muster)
        if not name.startswith("_") and isinstance(tabelle := getattr(muster, name), tuple)
        for zeile in tabelle
        if isinstance(zeile, tuple) and len(zeile) >= 2 and isinstance(zeile[1], str)
    }
    # Diese Begriffe lauten auf Englisch gleich und brauchen keinen Eintrag.
    GLEICH = {"HeatNexus", "Eco", "Comfort", "Auto", "Name", "SG Ready"}
    englisch = texte.Woerterbuch("en")
    fehlen = sorted(b for b in beschriftungen - GLEICH if englisch(b) == b)
    assert not fehlen, f"ohne englische Fassung: {fehlen}"


class _Eintrag:
    """Ein Konfigurationseintrag, so weit die Sprachwahl ihn braucht."""

    def __init__(self, optionen):
        self.options = optionen


class _Hass:
    """Home Assistant, so weit die Sprachwahl es braucht."""

    def __init__(self, sprache, eintraege):
        self.config = type("Konfig", (), {"language": sprache})()
        self.config_entries = type(
            "Eintraege", (), {"async_entries": staticmethod(lambda _domain: eintraege)}
        )()


def test_ohne_eintrag_bleibt_es_deutsch(texte):
    """Ohne eingerichtete Anlage gibt es nichts zu übersetzen."""
    assert texte.sprache_der_oberflaeche(_Hass("en", [])) == "de"


def test_die_gewaehlte_sprache_sticht(texte):
    """Eine feste Wahl gilt, auch wenn Home Assistant anders steht."""
    hass = _Hass("en", [_Eintrag({"sprache": "de"})])
    assert texte.sprache_der_oberflaeche(hass) == "de"


def test_automatisch_folgt_home_assistant(texte):
    """Ohne Wahl gilt die Sprache von Home Assistant."""
    assert texte.sprache_der_oberflaeche(_Hass("en", [_Eintrag({"sprache": "auto"})])) == "en"
    assert texte.sprache_der_oberflaeche(_Hass("nl", [_Eintrag({})])) == "nl"


def test_eine_sprache_ohne_woerterbuch_erscheint_englisch(texte):
    """Oberfläche und Namen sprechen dieselbe Sprache; HeatNexus führt kein Französisch."""
    assert texte.sprache_der_oberflaeche(_Hass("fr", [_Eintrag({})])) == "en"


def test_regionalkennung_faellt_weg(texte):
    """„en-GB" ist Englisch; das Wörterbuch kennt nur den Sprachteil."""
    assert texte.sprache_der_oberflaeche(_Hass("en-GB", [_Eintrag({})])) == "en"


# Texte, die HeatNexus selbst als Geräte-, Modell- oder Auswahlnamen vergibt.
EIGENE_BEZEICHNUNGEN = (
    "Heizungsanlage",
    "HeatNexus Automatik",
    "Automatik {name}",
    "Automatik-System",
    "Wärmelieferung",
    "Wärmequelle",
    "Heizung",
    "Anlage {nummer}",
)


def _vorlagen() -> set[str]:
    """Die Kennungen der mitgelieferten Blueprints; der Optionsdialog zeigt sie zur Auswahl."""
    return {
        d.stem for d in (ORDNER.parent / "blueprints" / "automation" / "heatnexus").glob("*.yaml")
    }


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_jede_vorlage_hat_einen_namen_in_jeder_sprache(sprache):
    """Home Assistant beschriftet die Vorlagen in der Sprache des Nutzers über `selector.vorlagen`."""
    datei = ORDNER.parent / "translations" / f"{sprache}.json"
    namen = json.loads(datei.read_text(encoding="utf-8"))["selector"]["vorlagen"]["options"]
    assert set(namen) == _vorlagen()


def _lon_namen() -> set[str]:
    """Die gepflegten Begriffe der Busentitäten."""
    lon = load_standalone("lon")
    tabellen = [
        wert
        for wert in vars(lon).values()
        if isinstance(wert, dict)
        and wert
        and all(isinstance(e, dict) and "name" in e for e in wert.values())
    ]
    return {e["name"] for tabelle in tabellen for e in tabelle.values()} | {
        "Netzwerkvariable {index}",
        "Knoten {knoten}",
    }


def test_jede_eigene_bezeichnung_hat_eine_englische_fassung():
    """Modelle, Quellenarten, Gruppen und feste Gerätenamen erscheinen auf Englisch."""
    geraete = load_standalone("geraete")
    const = load_standalone("const")
    englisch = json.loads((ORDNER / "en.json").read_text(encoding="utf-8"))
    texte = {
        *geraete.MODELLE.values(),
        *geraete.MODELLE_JE_KLASSE.values(),
        *const.QUELLEN_ARTEN.values(),
        *const.ZUSATZGRUPPEN.values(),
        *(begriff for begriffe in geraete.NUR_BUS.values() for begriff in begriffe),
        *EIGENE_BEZEICHNUNGEN,
        *_lon_namen(),
    }
    fehlend = sorted(t for t in texte if t not in englisch)
    assert not fehlend, fehlend


CLIENT = ORDNER.parent / "client"


def _client_baeume() -> dict[str, ast.Module]:
    return {
        datei.name: ast.parse(datei.read_text(encoding="utf-8")) for datei in CLIENT.glob("*.py")
    }


def _namenstabellen(baeume: dict[str, ast.Module]) -> dict[str, list[tuple]]:
    """Modulkonstanten aus Tupeln fester Werte, etwa `MELDUNGS_SENSOREN`."""
    tabellen = {}
    for baum in baeume.values():
        for knoten in baum.body:
            if not (isinstance(knoten, ast.Assign) and isinstance(knoten.value, ast.Tuple)):
                continue
            try:
                zeilen = ast.literal_eval(knoten.value)
            except ValueError:
                continue
            if zeilen and all(isinstance(z, tuple) for z in zeilen):
                for ziel in knoten.targets:
                    if isinstance(ziel, ast.Name):
                        tabellen[ziel.id] = zeilen
    return tabellen


def _feste_namen_der_erkennung() -> tuple[set[str], list[str]]:
    """Feste Namen, die der Client selbst vergibt, und Stellen ohne Wörterbuch.

    Ein Name aus einer Tabelle oder als Literal muss über `_eigener_name` laufen.
    """
    baeume = _client_baeume()
    tabellen = _namenstabellen(baeume)
    namen: set[str] = set()
    vorbei: list[str] = []

    def aus_tabelle(wert: ast.expr, spalten: dict[str, list[str]]) -> list[str] | None:
        if isinstance(wert, ast.Constant) and isinstance(wert.value, str) and wert.value:
            return [wert.value]
        return spalten.get(wert.id) if isinstance(wert, ast.Name) else None

    for datei, baum in baeume.items():
        spalten: dict[str, list[str]] = {}
        for schleife in ast.walk(baum):
            if (
                isinstance(schleife, ast.For)
                and isinstance(schleife.iter, ast.Name)
                and schleife.iter.id in tabellen
                and isinstance(schleife.target, ast.Tuple)
            ):
                for i, ziel in enumerate(schleife.target.elts):
                    if isinstance(ziel, ast.Name):
                        werte = [z[i] for z in tabellen[schleife.iter.id] if len(z) > i]
                        spalten[ziel.id] = [w for w in werte if isinstance(w, str)]
        for knoten in ast.walk(baum):
            if not isinstance(knoten, ast.Call):
                continue
            funktion = getattr(knoten.func, "attr", getattr(knoten.func, "id", ""))
            if funktion == "_eigener_name" and knoten.args:
                namen.update(aus_tabelle(knoten.args[0], spalten) or [])
            for wort in knoten.keywords:
                if wort.arg == "name" and (treffer := aus_tabelle(wort.value, spalten)):
                    namen.update(treffer)
                    vorbei.append(f"{datei}:{wort.value.lineno}")
    return namen, vorbei


def test_kein_fester_name_der_erkennung_geht_am_woerterbuch_vorbei():
    """Ein fester Name als `name=` bliebe in jeder Sprache deutsch."""
    assert _feste_namen_der_erkennung()[1] == []


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_jeder_feste_name_der_erkennung_steht_in_jeder_sprache(sprache):
    """Meldungssensoren, Abfragetaste und andere eigene Namen erscheinen übersetzt."""
    woerter = json.loads((ORDNER / f"{sprache}.json").read_text(encoding="utf-8"))
    namen = _feste_namen_der_erkennung()[0]
    assert "Meldung Klartext" in namen
    assert sorted(n for n in namen if n not in woerter) == []


def _uebersetzungsaufrufe(baum: ast.Module):
    """Jeder Text, den der Code durch ein Wörterbuch schickt, als Literal oder Modulkonstante."""
    konstanten = {
        ziel.id: knoten.value.value
        for knoten in baum.body
        if isinstance(knoten, ast.Assign) and isinstance(knoten.value, ast.Constant)
        for ziel in knoten.targets
        if isinstance(ziel, ast.Name) and isinstance(knoten.value.value, str)
    }

    def ist_woerterbuch(f: ast.expr) -> bool:
        if isinstance(f, ast.Name):
            return f.id == "uebersetzt"
        if isinstance(f, ast.Call):
            innen = f.func
            name = innen.attr if isinstance(innen, ast.Attribute) else getattr(innen, "id", "")
            return name in {"woerterbuch", "woerterbuch_zu", "Woerterbuch"}
        return False

    for knoten in ast.walk(baum):
        if isinstance(knoten, ast.Call) and ist_woerterbuch(knoten.func) and knoten.args:
            arg = knoten.args[0]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                yield knoten.lineno, arg.value
            elif isinstance(arg, ast.Name) and arg.id in konstanten:
                yield knoten.lineno, konstanten[arg.id]


def test_jeder_uebersetzte_text_steht_im_woerterbuch():
    """Ein Text ohne Eintrag bliebe auf Englisch stumm deutsch."""
    englisch = json.loads((ORDNER / "en.json").read_text(encoding="utf-8"))
    fehlend = [
        f"{datei.relative_to(ORDNER.parent).as_posix()}:{zeile} {text!r}"
        for datei in sorted(ORDNER.parent.rglob("*.py"))
        for zeile, text in _uebersetzungsaufrufe(ast.parse(datei.read_text(encoding="utf-8")))
        if text not in englisch
    ]
    assert not fehlend, fehlend


def test_jede_fehlermeldung_steht_in_jeder_sprache():
    """`mit_text` verweist auf `exceptions` in translations/; ein fehlender Schlüssel zeigt nur ihn selbst."""
    uebersetzungen = {
        datei.stem: json.loads(datei.read_text(encoding="utf-8")).get("exceptions", {})
        for datei in (ORDNER.parent / "translations").glob("*.json")
    }
    fehlend = []
    for datei in sorted(ORDNER.parent.rglob("*.py")):
        for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            if not (
                isinstance(knoten, ast.Call)
                and getattr(knoten.func, "id", None) == "mit_text"
                and len(knoten.args) >= 2
                and isinstance(knoten.args[1], ast.Constant)
            ):
                continue
            schluessel = knoten.args[1].value
            werte = sorted(k.arg for k in knoten.keywords)
            for sprache, eintraege in uebersetzungen.items():
                text = eintraege.get(schluessel, {}).get("message")
                if text is None or sorted(PLATZHALTER.findall(text)) != werte:
                    fehlend.append(f"{sprache}: {schluessel} ({datei.name}:{knoten.lineno})")
    assert not fehlend, fehlend


# Module, deren ValueError-Text als Antwort im Panel erscheint.
MELDENDE_MODULE = ("automatik/verwaltung.py", "automatik/laufzeit.py", "bezeichnung.py")


def _als_muster(knoten: ast.expr) -> str | None:
    if isinstance(knoten, ast.Constant) and isinstance(knoten.value, str):
        return knoten.value
    if isinstance(knoten, ast.JoinedStr):
        teile = []
        for teil in knoten.values:
            if isinstance(teil, ast.Constant):
                teile.append(teil.value)
            elif isinstance(teil, ast.FormattedValue) and isinstance(teil.value, ast.Name):
                teile.append("{" + teil.value.id + "}")
            else:
                return None
        return "".join(teile)
    return None


def test_jede_ablehnung_an_das_panel_steht_im_woerterbuch():
    """Fehlertexte aus Automatik und Bezeichnungen gehen übersetzt an die Oberfläche."""
    englisch = json.loads((ORDNER / "en.json").read_text(encoding="utf-8"))
    fehlend = []
    for datei in sorted(ORDNER.parent.rglob("*.py")):
        pfad = datei.relative_to(ORDNER.parent).as_posix()
        for knoten in ast.walk(ast.parse(datei.read_text(encoding="utf-8"))):
            text = None
            if isinstance(knoten, ast.Call) and getattr(knoten.func, "id", None) == "_ablehnen":
                text = _als_muster(knoten.args[-1])
            elif (
                pfad in MELDENDE_MODULE
                and isinstance(knoten, ast.Raise)
                and isinstance(knoten.exc, ast.Call)
                and getattr(knoten.exc.func, "id", None) == "ValueError"
            ):
                text = _als_muster(knoten.exc.args[0])
            if text is not None and text not in englisch:
                fehlend.append(f"{pfad}:{knoten.lineno} {text!r}")
    assert not fehlend, fehlend


def test_jeder_dienst_ist_in_jeder_sprache_beschrieben():
    """Dienste und ihre Felder tragen Name und Beschreibung in jeder Übersetzung."""
    import yaml

    dienste = yaml.safe_load((ORDNER.parent / "services.yaml").read_text(encoding="utf-8"))
    erwartet = {name: sorted(d.get("fields") or {}) for name, d in dienste.items()}
    for datei in (ORDNER.parent / "translations").glob("*.json"):
        uebersetzt = json.loads(datei.read_text(encoding="utf-8")).get("services", {})
        vorhanden = {
            name: sorted(d.get("fields", {}))
            for name, d in uebersetzt.items()
            if d.get("name") and d.get("description")
        }
        assert vorhanden == erwartet, datei.name


def test_nur_am_touch_schliesst_sich_die_meldung_am_bediengeraet():
    """Das InfoWIN Plus führt seine Anzeige selbst; dort bleibt sie stehen."""
    komponente = ORDNER.parent
    texte = {
        name: json.loads((komponente / name).read_text(encoding="utf-8"))["services"][
            "stoerung_quittieren"
        ]["description"]
        for name in ("strings.json", *(f"translations/{s}.json" for s in ("de", "en", "nl")))
    }
    for sprache in ("en", "nl"):
        for deutsch, text in json.loads(
            (ORDNER / f"{sprache}.json").read_text(encoding="utf-8")
        ).items():
            if re.search(r"schließt sie sich|schließt sich", deutsch) and "Meldung" in deutsch:
                texte[f"{sprache}: {deutsch}"] = text
                texte[deutsch] = deutsch
    assert len(texte) == 10
    for stelle, text in texte.items():
        assert "InfoWIN Touch" in text, stelle


def _formularschritte(daten: dict):
    yield from (("config", s, v) for s, v in daten.get("config", {}).get("step", {}).items())
    yield from (("options", s, v) for s, v in daten.get("options", {}).get("step", {}).items())
    for art, unter in daten.get("config_subentries", {}).items():
        yield from ((art, s, v) for s, v in unter.get("step", {}).items())


def test_jedes_formularfeld_ist_in_jeder_sprache_beschrieben():
    """Jedes Feld eines Einrichtungs-, Options- oder Unterschritts trägt eine Feldbeschreibung."""
    komponente = ORDNER.parent
    fehlend = [
        f"{datei.name}: {bereich}.{schritt}.{feld}"
        for datei in [komponente / "strings.json", *(komponente / "translations").glob("*.json")]
        for bereich, schritt, inhalt in _formularschritte(
            json.loads(datei.read_text(encoding="utf-8"))
        )
        for feld in inhalt.get("data", {})
        if not (inhalt.get("data_description", {}).get(feld) or "").strip()
    ]
    assert not fehlend, fehlend


def _blaetter(daten: dict, pfad: str = ""):
    for schluessel, wert in daten.items():
        voll = f"{pfad}.{schluessel}" if pfad else schluessel
        if isinstance(wert, dict):
            yield from _blaetter(wert, voll)
        else:
            yield voll, wert


# Namen, die in jeder Sprache gleich lauten.
EIGENNAMEN = {"Home Assistant", "Modbus TCP"}


def test_keine_uebersetzung_ist_der_deutsche_text():
    """Ein aus dem Deutschen kopierter Eintrag fällt auf Englisch oder Französisch nicht auf."""
    ordner = ORDNER.parent / "translations"
    deutsch = dict(_blaetter(json.loads((ordner / "de.json").read_text(encoding="utf-8"))))
    kopiert = [
        f"{datei.stem}: {pfad}"
        for datei in ordner.glob("*.json")
        if datei.stem != "de"
        for pfad, wert in _blaetter(json.loads(datei.read_text(encoding="utf-8")))
        if wert == deutsch.get(pfad) and " " in wert.strip() and wert not in EIGENNAMEN
    ]
    assert not kopiert, kopiert


# Ein Begriff in Anführungszeichen, so wie ein Erklärtext eine Auswahl nennt.
_ZITAT = re.compile(r"[„“\"]([^„“”\"]{2,60})[“”\"]")


def _auswahlnamen(daten: dict) -> set[str]:
    """Die Beschriftungen der Auswahllisten, ohne den Zusatz nach dem Gedankenstrich."""
    return {
        text.split(" – ")[0]
        for liste in daten.get("selector", {}).values()
        for text in liste.get("options", {}).values()
    }


def test_eine_genannte_auswahl_heisst_wie_in_der_eigenen_sprache():
    """Ein Erklärtext nennt eine Auswahl wie der Dialog derselben Sprache; ein deutscher Name blieb stehen."""
    ordner = ORDNER.parent / "translations"
    deutsch = _auswahlnamen(json.loads((ordner / "de.json").read_text(encoding="utf-8")))
    falsch = []
    for datei in ordner.glob("*.json"):
        if datei.stem == "de":
            continue
        daten = json.loads(datei.read_text(encoding="utf-8"))
        nur_deutsch = deutsch - _auswahlnamen(daten)
        falsch += [
            f"{datei.stem}: {pfad} „{zitat}“"
            for pfad, wert in _blaetter(daten)
            for zitat in _ZITAT.findall(wert)
            if zitat in nur_deutsch
        ]
    assert not falsch, falsch


def test_strings_json_ist_die_englische_fassung():
    """`strings.json` ist die Quelle der englischen Übersetzung; ein zweiter Stand veraltet unbemerkt."""
    komponente = ORDNER.parent
    assert json.loads((komponente / "strings.json").read_text(encoding="utf-8")) == json.loads(
        (komponente / "translations" / "en.json").read_text(encoding="utf-8")
    )


def test_platzhalter_in_uebersetzungen_sind_bezeichner():
    """Die Prüfung hassfest lehnt `{time, value}` ab; jede geschweifte Klammer muss ein Platzhaltername sein."""
    ordner = ORDNER.parent
    falsch = [
        f"{datei.name}: {pfad}"
        for datei in [ordner / "strings.json", *(ordner / "translations").glob("*.json")]
        for pfad, wert in _blaetter(json.loads(datei.read_text(encoding="utf-8")))
        if any(
            not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", inhalt)
            for inhalt in re.findall(r"\{([^{}]*)\}", wert)
        )
    ]
    assert not falsch, falsch


@pytest.mark.parametrize(
    ("sprache", "erwartet"),
    [("de", "Aktiv"), ("en", "Active"), ("nl", "Actief")],
)
def test_automatik_status_bereit_heisst_aktiv(sprache, erwartet):
    """Der Zustand `bereit` bleibt als Schlüssel bestehen und wird als „Aktiv“ angezeigt."""
    datei = ORDNER.parent / "translations" / f"{sprache}.json"
    entitaeten = json.loads(datei.read_text(encoding="utf-8"))["entity"]["sensor"]
    zustaende = entitaeten["automatik_system_status"]["state"]
    assert zustaende["bereit"] == erwartet


def test_vorladen_fuellt_den_speicher_jeder_fremdsprache(texte):
    texte._laden.cache_clear()
    texte.vorladen()
    assert texte._laden.cache_info().currsize == len(texte.SPRACHEN) - 1
    texte.Woerterbuch("nl")
    assert texte._laden.cache_info().misses == len(texte.SPRACHEN) - 1


@pytest.mark.parametrize("sprache", ["en", "nl"])
def test_kein_wort_einer_funktion_faellt_mit_einem_anderen_zusammen(sprache):
    """Zwei deutsche Datenpunktnamen derselben Funktion brauchen verschiedene Fassungen.

    Sonst trennt der deutsche Name sie nicht mehr, und der Name trägt seine Adresse.
    """
    db = json.loads((ORDNER.parent / "device_db.json").read_text(encoding="utf-8"))
    woerter = json.loads((ORDNER / f"{sprache}.json").read_text(encoding="utf-8"))
    gleich = set()
    for fct, ebene in db["layers"].items():
        adressen = {a for teil in ebene.get("groups", {}).values() for a in teil}
        adressen |= {
            a
            for schluessel, teil in ebene.items()
            if schluessel not in ("groups", "devices")
            for a in teil
        }
        namen = sorted(
            {db["names"][a] for a in adressen if a in db["names"] and db["names"][a] in woerter}
        )
        for i, erster in enumerate(namen):
            for zweiter in namen[i + 1 :]:
                if woerter[erster].casefold() == woerter[zweiter].casefold():
                    gleich.add((fct, erster, zweiter, woerter[erster]))
    assert not gleich, sorted(gleich)


# Wo „Vorrang“ ein Begriff des Herstellers oder eine Bedienregel ist, bleibt das Wort.
VORRANG_WORT = {
    "de": re.compile(r"vorrang", re.IGNORECASE),
    "en": re.compile(r"\bpriority\b", re.IGNORECASE),
    "nl": re.compile(r"voorrang", re.IGNORECASE),
}
VORRANG_ERLAUBT = re.compile(
    r"ladevorrang|ww-vorrang|p-vorrang|vorrang wärmepumpe|hat vorrang|heeft voorrang|"
    r"takes precedence|dhw priority",
    re.IGNORECASE,
)
# Gespeicherte Protokolleinträge können diese Texte tragen; das Wörterbuch übersetzt sie weiter.
ALTE_PROTOKOLLTEXTE = (
    "Vorrangquelle",
    "Keine Wärme aus den Vorrangquellen seit {zeit} – Absenkung beendet.",
)


def _alle_texte(knoten):
    """Jeder Text eines verschachtelten JSON-Baums."""
    if isinstance(knoten, dict):
        for wert in knoten.values():
            yield from _alle_texte(wert)
    elif isinstance(knoten, str):
        yield knoten


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_kein_nutzertext_nennt_fremdwaerme_vorrang(sprache):
    """Fremdwärme sperrt nichts und hat keinen Vorrang; das Wort bleibt Herstellerbegriffen vorbehalten."""
    texte = list(_alle_texte(_json(ORDNER.parent / "translations" / f"{sprache}.json")))
    woerter = _json(ORDNER / "en.json")
    if sprache == "de":
        texte += [t for t in woerter if t not in ALTE_PROTOKOLLTEXTE]
    else:
        texte += list(_json(ORDNER / f"{sprache}.json").values())
    treffer = [
        t for t in texte if VORRANG_WORT[sprache].search(VORRANG_ERLAUBT.sub("", t)) is not None
    ]
    assert not treffer, treffer


@pytest.mark.parametrize("sprache", ["en", "nl"])
@pytest.mark.parametrize(
    "eintrag",
    [
        "Vorrangquelle liefert – 18,0 °C bis 14:00.",
        "Vorrangquelle liefert",
        "Keine Wärme aus den Vorrangquellen seit 10:00 – Absenkung beendet.",
    ],
)
def test_alte_protokolleintraege_zur_fremdwaerme_bleiben_uebersetzt(texte, sprache, eintrag):
    uebersetzt = texte.Woerterbuch(sprache).satz(eintrag)
    assert "Vorrang" not in uebersetzt, uebersetzt
    assert VORRANG_WORT[sprache].search(uebersetzt) is None, uebersetzt


@pytest.mark.parametrize("sprache", ["en", "nl"])
@pytest.mark.parametrize(
    "eintrag",
    [
        "Bis zum Horizont um 14:00 bleibt keine Stunde – zurück ins Programm.",
        "Heizpause in Sicht (1 von 3): Sonne",
        "Heizkurve −0,5 K am Spielraum.",
        "Betriebswahl nicht gelesen, „Nur Warmwasser“ nicht geschrieben. HeatNexus neu laden.",
    ],
)
def test_gespeicherte_protokolltexte_bleiben_uebersetzt(texte, sprache, eintrag):
    """Das Protokoll behält den Wortlaut, mit dem es geschrieben wurde."""
    assert texte.Woerterbuch(sprache).satz(eintrag) != eintrag


def _json(pfad: Path):
    return json.loads(pfad.read_text(encoding="utf-8"))


class _EintragMitSprache:
    def __init__(self, sprache: str) -> None:
        self.options = {"sprache_anlage": sprache}


def _benannt(texte, schluessel: str, sprache: str, attr_name: str | None = None):
    """Eine eigene Entität mit `translation_key` in einem Eintrag der gewählten Sprache, HA auf Englisch."""
    from types import SimpleNamespace

    class Basis:
        @property
        def name(self):
            return "Name aus Home Assistant"

    class Entitaet(texte.NameInSpracheDesEintrags, Basis):
        translation_key = schluessel

    entitaet = Entitaet()
    entitaet.hass = SimpleNamespace(config=SimpleNamespace(language="en"))
    entitaet.platform = SimpleNamespace(domain="sensor", config_entry=_EintragMitSprache(sprache))
    if attr_name is not None:
        entitaet._attr_name = attr_name
    return entitaet


def test_eigene_entitaeten_heissen_in_der_sprache_des_eintrags(texte):
    """Wie die Datenpunkte folgt der Name der Anlage, nicht der Systemsprache."""
    texte.vorladen()
    assert _benannt(texte, "befund_vorlauf", "de").name == "Auswertung Vorlauf unter Soll"
    assert _benannt(texte, "anlagenzustand", "nl").name != "Name aus Home Assistant"


def test_ohne_eintrag_oder_mit_eigenem_namen_bleibt_der_name_von_home_assistant(texte):
    assert _benannt(texte, "gibt_es_nicht", "de").name == "Name aus Home Assistant"
    assert (
        _benannt(texte, "befund_vorlauf", "de", attr_name="Eigen").name == "Name aus Home Assistant"
    )
