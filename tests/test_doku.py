"""Die öffentliche Doku folgt dem Aufbau des Codes."""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest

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
LON_SEITEN = {"index.md": "en/index.md", "anleitung.md": "en/guide.md"}


def _lon(seite: str) -> str:
    return (LON / seite).read_text(encoding="utf-8")


@pytest.mark.parametrize(("deutsch", "englisch"), LON_SEITEN.items())
def test_beide_sprachen_der_lon_bridge_haben_denselben_aufbau(deutsch, englisch):
    """Abschnitte, Tabellenzeilen und Listenpunkte stehen in beiden Sprachen an derselben Stelle."""

    def aufbau(text: str) -> list[str]:
        return re.findall(r"(?m)^(#+ |\| |- |\d\. )", text)

    assert aufbau(_lon(deutsch)) == aufbau(_lon(englisch))


@pytest.mark.parametrize(
    ("seite", "satz"),
    [
        (
            s,
            "noch an keiner Heizung erprobt"
            if s in LON_SEITEN
            else "not been tested on any heating system",
        )
        for paar in LON_SEITEN.items()
        for s in paar
    ],
)
def test_die_lon_seiten_nennen_dass_die_firmware_unerprobt_ist(seite, satz):
    assert satz in _lon(seite)


def test_verweise_zwischen_den_lon_seiten_treffen_eine_ueberschrift():
    """Anker entstehen aus den Überschriften; eine umbenannte ließe den Verweis ins Leere gehen."""
    ziele = {"./": "index.md", "anleitung": "anleitung.md", "guide": "guide.md"}

    def anker(text: str) -> set[str]:
        return {
            re.sub(r"[^\w -]", "", kopf.lower()).replace(" ", "-")
            for kopf in re.findall(r"(?m)^#+ (.+)$", text)
        } | set(re.findall(r"(?m)^#+ .+\n\{: #([\w-]+)\}$", text))

    for seite in [s for paar in LON_SEITEN.items() for s in paar]:
        for ziel, marke in re.findall(r"\]\((\./|anleitung|guide)#([^)]+)\)", _lon(seite)):
            datei = (LON / seite).parent / ziele[ziel]
            assert marke in anker(datei.read_text(encoding="utf-8")), f"{seite}: {ziel}#{marke}"


def test_das_menue_im_panel_oeffnet_vorhandene_seiten():
    menue = (
        WURZEL / "custom_components" / "heatnexus" / "frontend" / "teile" / "lonmenue.js"
    ).read_text(encoding="utf-8")
    assert '"https://xicetea.github.io/HeatNexus/lon-bridge/"' in menue
    assert '"anleitung" : "guide"' in menue
    assert all((LON / s).is_file() for paar in LON_SEITEN.items() for s in paar)


def test_seite_und_menue_lesen_dieselben_manifeste():
    """`paket.py` der Firmware legt je Gerät `manifest-<gerät>.json` ab; beide Leser nennen dieselben Namen."""
    seite = (WURZEL / "docs" / "_includes" / "lon_installer.html").read_text(encoding="utf-8")
    menue = (
        WURZEL / "custom_components" / "heatnexus" / "frontend" / "teile" / "lonmenue.js"
    ).read_text(encoding="utf-8")
    geraete = re.findall(r"/lon-bridge/firmware/manifest-(\w+)\.json", seite)
    assert geraete == re.findall(r'(?m)^  \["(\w+)", t\("Firmware', menue) == ["bridge", "core2"]
    assert "${SEITE}firmware/" in menue and "manifest-${ziel}.json" in menue


@pytest.mark.parametrize("sprache", ["de", "en", "nl"])
def test_die_einrichtung_verweist_auf_die_lon_bridge(sprache):
    """Wer keinen Netzwerkanschluss hat, findet den Weg dort, wo nach der Adresse gefragt wird."""
    datei = WURZEL / "custom_components" / "heatnexus" / "translations" / f"{sprache}.json"
    texte = json.loads(datei.read_text(encoding="utf-8"))
    assert "]({lon_bridge})" in texte["config"]["step"]["user"]["description"]
    assert "]({lon_bridge})" in texte["options"]["step"]["steuerung_neu"]["description"]


def _kennungen(text: str) -> set[str]:
    """Sprungmarken einer Seite, wie GitHub Pages sie bildet: Umlaute und Satzzeichen fallen weg."""
    ohne_code = re.sub(r"(?ms)^```.*?^```", "", text)
    marken = set(re.findall(r'\bid="([^"{]+)"', ohne_code))
    for titel, kennung in re.findall(r"(?m)^#+ (.+)\n(?:\{: #([^}]+)\})?", ohne_code):
        titel = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", titel)
        blank = re.sub(r"[^a-zA-Z0-9 -]", "", re.sub(r"^[^a-zA-Z]+", "", titel))
        marken.add(kennung or blank.replace(" ", "-").lower())
    return marken


def _seiten() -> dict[str, str]:
    """Jede Seite der Projektseite mit ihrem Text; ein Kapitel liegt unter `_includes/`."""
    docs = WURZEL / "docs"
    seiten = {p.stem: p.read_text(encoding="utf-8") for p in docs.glob("*.md")}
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
    namen = {
        name
        for text in _seiten().values()
        for aufruf in re.findall(r"\{% include bild\.html (.+?)%\}", text)
        for name in re.findall(r'\b(?:name|stand|schmal)="([^"]+)"', aufruf)
    }
    vorhanden = {b.name for b in (WURZEL / "docs/assets/bilder").iterdir()}
    assert namen and vorhanden == {f"{n}-{ton}.webp" for n in namen for ton in ("hell", "dunkel")}
