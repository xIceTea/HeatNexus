"""Die öffentliche Doku folgt dem Aufbau des Codes."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import re

import pytest
import yaml

from custom_components.heatnexus import geraete

WURZEL = Path(__file__).resolve().parents[1]
DASHBOARD = WURZEL / "custom_components" / "heatnexus" / "dashboard"


def test_die_architektur_nennt_jedes_dashboardmodul():
    zeile = next(
        z
        for z in (WURZEL / "docs" / "_includes" / "ARCHITECTURE.md")
        .read_text(encoding="utf-8")
        .splitlines()
        if z.startswith("| `dashboard/` |")
    )
    module = {p.stem for p in DASHBOARD.glob("*.py") if p.stem != "__init__"}
    genannt = set(re.findall(r"`(\w+)`", zeile))
    assert module <= genannt, f"fehlt: {sorted(module - genannt)}"
    assert genannt - {"dashboard", "__init__"} <= module, "nennt ein Modul, das es nicht gibt"


def test_die_anleitung_nennt_jeden_dienst():
    """Ein neuer Dienst in `services.yaml` erscheint auch in der Tabelle der Anleitung."""
    dienste = re.findall(
        r"(?m)^([a-z_]+):\s*$",
        (WURZEL / "custom_components" / "heatnexus" / "services.yaml").read_text(encoding="utf-8"),
    )
    vorlagen = (WURZEL / "docs" / "_includes" / "VORLAGEN.md").read_text(encoding="utf-8")
    tabelle = vorlagen.split("## Dienste", 1)[-1]
    fehlen = [d for d in dienste if f"| `{d}` |" not in tabelle]
    assert dienste and not fehlen, f"fehlt in VORLAGEN.md: {fehlen}"


def test_beide_readmes_fuehren_dieselben_geraete():
    """Deutsch und Englisch nennen dieselben Geräte in der Tabelle."""
    namen = [
        re.findall(r"(?m)^\| \*\*([^*]+)\*\*", (WURZEL / datei).read_text(encoding="utf-8"))
        for datei in ("README.md", "README.en.md")
    ]
    assert namen[0] and namen[0] == namen[1]


def test_die_readmes_nennen_den_brennstoff_jedes_kessels():
    """Die Tabelle nennt je Kessel den Brennstoff, den auch der Code der Geräteklasse zuordnet."""
    begriffe = {
        "README.md": {"pellets": "Pellets", "scheitholz": "Scheitholz"},
        "README.en.md": {"pellets": "Pellets", "scheitholz": "Log wood"},
    }
    falsch = []
    for datei, begriff in begriffe.items():
        text = (WURZEL / datei).read_text(encoding="utf-8").replace("*", "")
        zeilen = re.findall(r"(?m)^\| ([^|]+) \| ([^|]*) \| [^|]+ \|$", text)
        for klasse, modell in geraete.LON_KESSEL.items():
            art = begriff.get(geraete.KESSELART_JE_KLASSE[klasse])
            name = modell.rsplit(" ", 1)[0]
            treffer = [
                stoff
                for namen, stoff in zeilen
                if any(re.fullmatch(rf"{name}( Klassik.*)?", n) for n in namen.split(", "))
            ]
            if art and treffer != [art]:
                falsch.append((datei, name, treffer))
    assert not falsch


def test_die_vorlagen_nennen_die_adresse_der_kopie():
    text = (WURZEL / "docs" / "_includes" / "VORLAGEN.md").read_text(encoding="utf-8")
    treffer = re.search(r"(?ms)^### Dashboard ausgeben\s*$(.*?)(?=^#|\Z)", text)
    assert treffer and "`/heatnexus/`" in treffer.group(1)


def _plaketten(datei: str) -> list[str]:
    """Ziel jedes Bilds im Kopf bis zum ersten Abschnitt: der Link, sonst das Bild."""
    kopf = (WURZEL / datei).read_text(encoding="utf-8").split("\n## ", 1)[0]
    return [
        link or bild
        for link, bild in re.findall(r'(?:<a href="([^"]+)">)?<img src="([^"]+)"', kopf)
    ]


def _ohne_sprache(adresse: str) -> str:
    """Ein Bild ohne Sprachzusatz und Zwischenspeicher-Marke: `x_en_hell.gif?v=2` wird `x_hell.gif`."""
    return re.sub(r"_en(?=[._])", "", adresse.split("?", 1)[0])


def test_beide_readmes_fuehren_dieselben_plaketten():
    """Deutsch und Englisch zeigen im Kopf dieselben Plaketten und Bilder in derselben Reihenfolge."""
    deutsch, englisch = _plaketten("README.md"), _plaketten("README.en.md")
    assert deutsch and list(map(_ohne_sprache, deutsch)) == list(map(_ohne_sprache, englisch))


def test_das_englische_readme_zeigt_englische_bilder():
    """Gibt es ein Bild als `<name>_en`, zeigt `README.en.md` diese Fassung."""
    text = (WURZEL / "README.en.md").read_text(encoding="utf-8")
    deutsch = []
    for name in re.findall(r"/assets/([\w.-]+?)(?:\?[^\"]*)?\"", text):
        datei = WURZEL / "assets" / name
        englisch = datei.with_stem(f"{datei.stem}_en")
        hell = datei.stem.removesuffix("_hell")
        if englisch.exists() or (
            hell != datei.stem and (datei.parent / f"{hell}_en_hell{datei.suffix}").exists()
        ):
            deutsch.append(name)
    assert not deutsch


def test_vorlagen_in_den_seiten_stehen_in_raw():
    """Jekyll wertet `{{ … }}` sonst selbst aus, und auf der Seite stünde nur ein leerer Ausdruck."""
    fehler = []
    for datei in sorted((WURZEL / "docs" / "_includes").glob("*.md")):
        text = re.sub(
            r"\{%\s*raw\s*%\}.*?\{%\s*endraw\s*%\}",
            "",
            datei.read_text(encoding="utf-8"),
            flags=re.S,
        )
        fehler += [f"{datei.name}: {zeile.strip()}" for zeile in text.splitlines() if "{{" in zeile]
    assert not fehler, fehler


LON = WURZEL / "docs" / "lon-bridge"
GLIEDERUNG = yaml.safe_load((WURZEL / "docs" / "_data" / "lon.yml").read_text(encoding="utf-8"))


def _datei(pfad: str) -> str:
    """Ein Pfad aus der Gliederung als Datei; der Ordner selbst heißt dort `index`."""
    return f"{pfad}index.md" if pfad in ("", "en/") else f"{pfad}.md"


LON_SEITEN = {
    _datei(s["de"]["pfad"]): _datei(s["en"]["pfad"]) for g in GLIEDERUNG for s in g["seiten"]
}


def _lon(seite: str) -> str:
    return (LON / seite).read_text(encoding="utf-8")


@pytest.mark.parametrize(("deutsch", "englisch"), LON_SEITEN.items())
def test_beide_sprachen_der_lon_bridge_haben_denselben_aufbau(deutsch, englisch):
    """Abschnitte, Tabellenzeilen und Listenpunkte stehen in beiden Sprachen an derselben Stelle."""

    def aufbau(text: str) -> list[str]:
        return re.findall(r"(?m)^(#+ |\| |- |\d\. )", text)

    assert aufbau(_lon(deutsch)) == aufbau(_lon(englisch))


def test_jede_lon_seite_steht_in_der_gliederung():
    """Eine Seite ohne Eintrag wäre über kein Menü erreichbar, ein Eintrag ohne Seite ein toter Verweis."""
    vorhanden = {p.relative_to(LON).as_posix() for p in LON.rglob("*.md")}
    assert vorhanden == {s for paar in LON_SEITEN.items() for s in paar}
    for gruppe in GLIEDERUNG:
        for eintrag in gruppe["seiten"]:
            for sprache in ("de", "en"):
                assert set(eintrag[sprache]) <= {"pfad", "titel", "text"}, eintrag[sprache]
                kopf = _lon(_datei(eintrag[sprache]["pfad"])).split("---")[1]
                assert (
                    f"kennung: {eintrag['kennung']}\n" in kopf and f"sprache: {sprache}\n" in kopf
                )


@pytest.mark.parametrize(
    ("seite", "satz"),
    [
        ("index.md", "an keiner Heizung erprobt"),
        ("en/index.md", "nor tested on any heating system"),
        ("bridge.md", "Keine fertige Bauanleitung und keine Kaufempfehlung"),
        ("en/bridge.md", "Not a finished building guide and not a buying recommendation"),
    ],
)
def test_die_lon_seiten_nennen_was_unerprobt_ist(seite, satz):
    assert satz in _lon(seite)


def test_verweise_zwischen_den_lon_seiten_treffen_eine_ueberschrift():
    """Anker entstehen aus den Überschriften; eine umbenannte ließe den Verweis ins Leere gehen."""
    for seite in [s for paar in LON_SEITEN.items() for s in paar]:
        for ziel, marke in re.findall(r"\]\(([\w-]+)(?:#([^)]+))?\)", _lon(seite)):
            datei = (LON / seite).parent / f"{ziel}.md"
            assert datei.is_file(), f"{seite}: {ziel}"
            assert not marke or marke in _kennungen(datei.read_text(encoding="utf-8")), (
                f"{seite}: {ziel}#{marke}"
            )


def test_die_zeichnungen_der_lon_bridge_sind_erzeugt():
    spec = importlib.util.spec_from_file_location(
        "build_lon_plan", WURZEL / "tools" / "build_lon_plan.py"
    )
    plan = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plan)
    for name, inhalt in plan.dateien().items():
        assert (plan.ZIEL / name).read_text(encoding="utf-8") == inhalt, name


def test_das_menue_im_panel_oeffnet_vorhandene_seiten():
    menue = (
        WURZEL / "custom_components" / "heatnexus" / "frontend" / "teile" / "lonmenue.js"
    ).read_text(encoding="utf-8")
    assert '"https://xicetea.github.io/HeatNexus/lon-bridge/"' in menue
    nachschlagen = {s["de"]["pfad"]: s["en"]["pfad"] for s in GLIEDERUNG[1]["seiten"]}
    assert all(f'{de}: "{en[3:]}"' in menue for de, en in nachschlagen.items())
    abschnitte = re.findall(r'"(fehlersuche)#([\w-]+)": "(\w+)#([\w-]+)"', menue)
    assert len(abschnitte) == 3
    for de, marke, en, mark in abschnitte:
        assert marke in _kennungen(_lon(f"{de}.md")) and mark in _kennungen(_lon(f"en/{en}.md"))
    assert all((LON / s).is_file() for paar in LON_SEITEN.items() for s in paar)


def test_seite_und_menue_nehmen_die_dateien_der_firmware():
    """`paket.py` der Firmware legt Manifest und Dateien unter diesen Namen ab."""
    seite = (WURZEL / "docs" / "_includes" / "lon_installer.html").read_text(encoding="utf-8")
    menue = (
        WURZEL / "custom_components" / "heatnexus" / "frontend" / "teile" / "lonmenue.js"
    ).read_text(encoding="utf-8")
    assert seite.count("'/lon-bridge/firmware/manifest.json' | relative_url") == 1
    assert "${SEITE}firmware/heatnexus-lon-${neu}-firmware.bin" in menue


def test_die_boardliste_nennt_die_boards_der_firmware():
    """Ein neues Board in der Firmware erscheint auch auf der Installationsseite."""
    liste = yaml.safe_load(
        (WURZEL / "docs" / "_data" / "lon_boards.yml").read_text(encoding="utf-8")
    )["unterstuetzt"]
    for board in liste:
        for sprache in ("de", "en"):
            seite, marke = board[sprache]["ziel"].split("#")
            assert marke in _kennungen(_lon(f"{'en/' if sprache == 'en' else ''}{seite}.md"))
    tabelle = WURZEL / "firmware" / "lon-bridge" / "components" / "kern" / "boards.def"
    if not tabelle.is_file():
        pytest.skip("Die gemeinsame Firmware liegt nicht in diesem Zweig")
    zeilen = re.findall(
        r'(?m)^BOARD\(\w+,\s*"(\w+)",\s*"([^"]+)"', tabelle.read_text(encoding="utf-8")
    )
    assert zeilen == [(board["kennung"], board["name"]) for board in liste]


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_die_einrichtung_verweist_auf_die_lon_bridge(sprache):
    """Wer keinen Netzwerkanschluss hat, findet den Weg dort, wo nach der Adresse gefragt wird."""
    datei = WURZEL / "custom_components" / "heatnexus" / "translations" / f"{sprache}.json"
    texte = json.loads(datei.read_text(encoding="utf-8"))
    assert "]({lon_bridge})" in texte["config"]["step"]["user"]["description"]
    assert "]({lon_bridge})" in texte["options"]["step"]["steuerung_neu"]["description"]


def _kennungen(text: str) -> set[str]:
    """Sprungmarken einer Seite, wie GitHub Pages sie bildet: Satzzeichen fallen weg, Umlaute bleiben."""
    ohne_code = re.sub(r"(?ms)^```.*?^```", "", text)
    marken = set(re.findall(r'\bid="([^"{]+)"', ohne_code))
    for titel, kennung in re.findall(r"(?m)^#+ (.+)\n(?:\{: #([^}]+)\})?", ohne_code):
        titel = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titel)
        blank = re.sub(r"[^\w -]", "", re.sub(r"[*`]", "", titel))
        marken.add(kennung or blank.replace(" ", "-").lower())
    return marken


def _seiten() -> dict[str, str]:
    """Jede Seite der Projektseite mit ihrem Text; ein Kapitel liegt unter `_includes/`."""
    docs = WURZEL / "docs"
    seiten = {p.stem: p.read_text(encoding="utf-8") for p in docs.glob("*.md")}
    start = (docs / "_includes" / "start.html").read_text(encoding="utf-8")
    seiten["index"] = re.sub(r"\{\{ '/([A-Z]+)' \| relative_url \}\}", r"\1", start)
    return seiten | {
        p.stem: p.read_text(encoding="utf-8") for p in (docs / "_includes").glob("*.md")
    }


def _tote_ziele(ziele: list[tuple[str, str]]) -> list[tuple[str, str]]:
    marken = {seite: _kennungen(text) for seite, text in _seiten().items()}
    tot = []
    for herkunft, ziel in ziele:
        seite, _, marke = ziel.partition("#")
        seite = seite or herkunft
        if seite not in marken or (marke and marke not in marken[seite]):
            tot.append((herkunft, ziel))
    return tot


def test_jeder_verweis_der_projektseite_hat_ein_ziel():
    muster = r'(?:\]\(|href=")((?:[A-Z]+)?(?:#[^)"]+)?)[)"]'
    ziele = [
        (seite, ziel)
        for seite, text in _seiten().items()
        for ziel in re.findall(muster, text)
        if ziel
    ]
    assert len(ziele) > 50 and not (tot := _tote_ziele(ziele)), tot


def test_alte_sprungmarken_der_anleitung_fuehren_zum_neuen_platz():
    """Integration, READMEs und fremde Beiträge verweisen auf die frühere Gesamtseite."""
    alt = json.loads((WURZEL / "docs/_data/anker.json").read_text(encoding="utf-8"))
    assert not (tot := _tote_ziele(list(alt.items()))), tot
    dateien = ("README.md", "README.en.md", "custom_components/heatnexus/const.py")
    genutzt = {
        marke
        for datei in (*dateien, ".github/ISSUE_TEMPLATE/config.yml")
        for marke in re.findall(
            r"/ANLEITUNG#([\w-]+)", (WURZEL / datei).read_text(encoding="utf-8")
        )
    }
    assert genutzt and genutzt <= set(alt), sorted(genutzt - set(alt))


def test_jedes_kapitel_steht_in_der_gliederung():
    """Seitenbaum, Übersicht und Weiter-Verweise entstehen aus `_data/kapitel.yml`."""
    gliederung = (WURZEL / "docs/_data/kapitel.yml").read_text(encoding="utf-8")
    genannt = re.findall(r"- seite: (\w+)", gliederung)
    titel = re.findall(r"(?m)^      titel: (.+)$", gliederung)
    kapitel = {p.stem for p in (WURZEL / "docs/_includes").glob("*.md")}
    assert set(genannt) == kapitel and len(genannt) == len(kapitel)
    for name, ueberschrift in zip(genannt, titel, strict=True):
        seite = (WURZEL / "docs" / f"{name}.md").read_text(encoding="utf-8")
        text = (WURZEL / "docs/_includes" / f"{name}.md").read_text(encoding="utf-8")
        assert f"titel: {ueberschrift}\n" in seite and f"{{% include {name}.md %}}" in seite
        assert re.search(r"(?m)^# (.+)$", text).group(1) == ueberschrift


def test_die_bilder_der_projektseite_liegen_bei():
    """Jedes Bild gibt es hell und dunkel; ein fehlendes fiele erst auf der veröffentlichten Seite auf."""
    zusaetze = [texte["bilder"] for texte in _starttexte().values()]
    namen = {
        f"{name}-{ton}{zusatz}.webp"
        for text in [*_seiten().values(), *map(_lon, LON_SEITEN), *map(_lon, LON_SEITEN.values())]
        for aufruf in re.findall(r"\{% include bild\.html (.+?)%\}", text)
        for name in re.findall(r'\b(?:name|stand|schmal|schmalstand)="([^"]+)"', aufruf)
        for ton in ("hell", "dunkel")
        for zusatz in (
            re.findall(r'zusatz="([^"]+)"', aufruf) or (zusaetze if "zusatz=" in aufruf else [""])
        )
    }
    assert namen and namen == {b.name for b in (WURZEL / "docs/assets/bilder").iterdir()}


def _starttexte() -> dict[str, dict]:
    return yaml.safe_load((WURZEL / "docs/_data/start.yml").read_text(encoding="utf-8"))


def test_die_startseite_gibt_es_in_jeder_sprache_der_integration():
    """Jede Sprache hat eine Seite und dieselben Texte, keiner fehlt oder ist leer."""
    texte = _starttexte()
    uebersetzungen = WURZEL / "custom_components/heatnexus/translations"
    assert set(texte) == {p.stem for p in uebersetzungen.glob("*.json")}
    vorlagen = "".join(
        p.read_text(encoding="utf-8")
        for ordner in ("_includes", "_layouts")
        for p in (WURZEL / "docs" / ordner).glob("*.html")
    )
    genutzt = set(re.findall(r"\bt\.([a-z_0-9]+)", vorlagen)) | {"name"}
    for sprache, eintraege in texte.items():
        seite = WURZEL / "docs" / eintraege["pfad"].strip("/") / "index.md"
        assert f"\nsprache: {sprache}\n" in seite.read_text(encoding="utf-8")
        assert set(eintraege) == genutzt
        for bereich in ("nav", "fuss"):
            assert set(eintraege[bereich]) == set(texte["de"][bereich])
        assert len(eintraege["meldungen"]) == len(texte["de"]["meldungen"])
        assert {k for k, wert in eintraege.items() if not wert} <= {"bilder", "weitere_text"}


# Beschriftungen, die nicht von der Seite der Bridge stammen: Fenster der Installation, Handy, Panel, Kessel und Datenblatt.
ANDERE_BESCHRIFTUNGEN = {
    "de": {"Installieren", "Install", "Erase device", "Update", "Unable to connect"}
    | {"Preparing installation", "Connecting", "Keller"}
    | {
        "Router",
        "Gateway",
        "LON-Bridge",
        "Wird eingelesen",
        "Nicht erreichbar",
        "Neu konfigurieren",
        "Adresse oder Passwort ändern",
    }
    | {"Serviceausbrand", "Standby", "fail-safe"},
    "en": {"Install", "Erase device", "Update", "Unable to connect"}
    | {"Preparing installation", "Connecting", "Basement"}
    | {"Router", "Gateway", "LON-Bridge", "LON bridge", "Reading the boiler"}
    | {"Not reachable", "Reconfigure", "Change address or password", "Transmitter starting"}
    | {"Serviceausbrand", "Standby", "fail-safe"},
}


@pytest.mark.parametrize(("sprache", "muster"), [("de", "„([^“]+)“"), ("en", "“([^”]+)”")])
def test_die_lon_anleitung_zitiert_die_seite_der_bridge(sprache, muster):
    """Was die Anleitung in Anführungszeichen nennt, steht so auf der Seite der Bridge."""
    datei = WURZEL / "firmware" / "lon-bridge" / "seite" / "texte" / f"{sprache}.json"
    if not datei.is_file():
        pytest.skip("Die Firmware liegt nicht in diesem Zweig")
    texte = json.loads(datei.read_text(encoding="utf-8"))
    vorhanden = "\n".join(texte.values())
    fremd = {
        (pfad, zitat)
        for pfad in (paar[sprache == "en"] for paar in LON_SEITEN.items())
        for zitat in re.findall(muster, " ".join(_lon(pfad).split()))
        if zitat not in ANDERE_BESCHRIFTUNGEN[sprache]
        and any(teil.strip() not in vorhanden for teil in zitat.split("…"))
    }
    assert not fremd


def test_jeder_baustein_der_projektseite_wird_eingebunden():
    """Fällt ein Baustein aus dem Layout, fehlen Gliederung oder Weg durch die Anleitung ohne Fehlermeldung."""
    docs = WURZEL / "docs"
    quellen = [*docs.rglob("*.md"), *docs.glob("_includes/*.html"), *docs.glob("_layouts/*.html")]
    text = "".join(p.read_text(encoding="utf-8") for p in quellen)
    eingebunden = set(re.findall(r"\{%-?\s*include\s+([\w.-]+)", text))
    assert {p.name for p in (docs / "_includes").iterdir() if p.is_file()} <= eingebunden
