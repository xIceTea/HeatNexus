"""Regeln im Stil der Oberfläche, die sich ohne Browser prüfen lassen."""

from __future__ import annotations

from pathlib import Path
import re

import pytest

WURZEL = Path(__file__).resolve().parents[1]
FRONTEND = WURZEL / "custom_components" / "heatnexus" / "frontend"
# Die Teilstile liegen in `frontend/stil/`; `stil.js` setzt sie zusammen.
STIL = "".join(
    datei.read_text(encoding="utf-8") for datei in sorted((FRONTEND / "stil").glob("*.js"))
)


def _regel(auswahl: str) -> str:
    """Der Rumpf einer CSS-Regel."""
    treffer = re.search(re.escape(auswahl) + r"\s*\{([^}]*)\}", STIL)
    assert treffer, f"Regel {auswahl} fehlt"
    return treffer.group(1)


def test_laufendes_rad_bekommt_eigene_ebene():
    """Ohne eigene Ebene rastert WebKit das Rad im skalierten Elternkasten neu."""
    assert "will-change: transform" in _regel(".schaubild .pumpe.laeuft .rad")


def test_verborgene_elemente_bleiben_verborgen():
    """Eine Klasse mit eigenem `display` schlägt sonst die Browserregel für `hidden`."""
    treffer = re.search(r"(?m)^\s*\[hidden\]\s*\{([^}]*)\}", STIL)
    assert treffer, "Regel [hidden] fehlt"
    assert "display: none !important" in treffer.group(1)


def test_stehende_pumpe_folgt_dem_farbsatz():
    """Ein fester dunkler Grund wirkt im hellen Farbsatz wie ein Loch."""
    assert "var(--hn-karte" in _regel(".schaubild .pumpe")


def test_safari_vergroessert_lange_zeilen_nicht():
    """iOS-Safari hebt die Schrift langer Zeilen sonst eigenmächtig an."""
    assert "text-size-adjust: 100%" in STIL


def test_kopf_der_automatik_bricht_um():
    """Name, Zustand und Einrichtung passen auf dem Telefon nicht in eine Zeile."""
    assert "flex-wrap: wrap" in _regel(".karte.automatik > .kartenkopf")


def test_anlagenmarke_bricht_am_telefon_um():
    """Unter „Alle“ trägt die Marke einer verschmolzenen Karte mehrere Anlagennamen."""
    regel = _regel(".karten-anlage")
    assert "white-space: nowrap" not in regel
    assert "min-width: 0" in regel
    assert "overflow-wrap: anywhere" in regel


def test_werkzeugmenue_steht_am_telefon_in_der_kopfzeile():
    """Die Anlagenwahl bekommt eine eigene Zeile; das Menü bleibt oben rechts neben der Marke."""
    regel = _regel(".kopfleiste > .waehler")
    assert "order: 1" in regel
    assert "flex-basis: 100%" in regel


@pytest.mark.parametrize(
    "auswahl",
    [".schaubild .marke-wert", ".schaubild .speicher", ".schaubild .marke-wert.fuellgrad"],
)
def test_wertmarken_schrumpfen_mit_der_zeichnung(auswahl):
    """Die Untergrenze der Schrift folgt der Zeichnung; eine feste Pixelgrenze läge am Handy über den Nachbarteilen."""
    assert re.search(r"font-size:\s*clamp\(\s*min\(", _regel(auswahl))


def test_am_handy_zeigt_eine_quelle_nur_ihre_temperatur():
    handy = re.findall(r"@media \(max-width: 700px\) \{(.*?)\n  \}", STIL, re.S)
    regeln = "".join(handy)
    assert re.search(r"\.marke-wert\.quelle-neben\s*\{\s*display: none", regeln)
    assert re.search(r"\.marke-wert\.quelle-haupt \.marke-name\s*\{\s*display: none", regeln)


def test_ein_gesperrtes_feld_hat_platz_fuer_seinen_grund():
    """Der Platzhalter „nur am Liefertag“ braucht mehr Platz als ein Zahlenfeld; es nimmt die Spalte der Einheit dazu."""
    regel = _regel(".befund-felder .dialog-zahl:disabled:not(.befund-datum)")
    assert "grid-column: 2 / 4" in regel
    assert "display: none" in _regel(
        ".befund-felder .dialog-zahl:disabled:not(.befund-datum) + span"
    )


def test_im_lieferdialog_sind_alle_felder_gleich_breit():
    """Liefertag, Lieferant und Zahlenfelder teilen eine Breite, am Rechner wie am Handy."""
    handy = "".join(re.findall(r"@media \(max-width: 700px\) \{(.*?)\n  \}", STIL, re.S))
    for regeln in (STIL, handy):
        assert re.search(r"\.befund-felder \.dialog-zahl \{[^}]*width: \d+px", regeln)
        for klasse in ("befund-datum", "befund-text"):
            eigene = re.findall(rf"\.befund-felder \.{klasse} \{{([^}}]*)\}}", regeln)
            assert not any(re.search(r"(?<![-\w])width:", r) for r in eigene), klasse


def test_am_handy_zeigt_ein_schatten_dass_die_reiterleiste_rollt():
    """Ein Schatten am Rand erscheint nur, solange in diese Richtung noch Reiter folgen."""
    handy = "".join(re.findall(r"@media \(max-width: 700px\) \{(.*?)\n  \}", STIL, re.S))
    reiter = re.search(r"\.reiter \{([^}]*)\}", handy)
    assert reiter, "Regel für die Reiterleiste am Handy fehlt"
    assert reiter.group(1).count(" local") == 2
    assert reiter.group(1).count(" scroll") == 2


def test_die_gruppen_der_auswertung_nutzen_die_breite_und_brechen_am_handy_um():
    """Gruppen stehen nebeneinander, sobald zwei Platz haben; unter der Mindestbreite bleibt eine Spalte."""
    regel = _regel(".befund-gruppen")
    assert "repeat(auto-fit, minmax(min(100%, 440px), 1fr))" in regel
    assert "grid-column: 1 / -1" in _regel(".befund-ganz")


# Schrift im Akzent nur, wo der Nutzer wählt oder bedient oder wo gerade etwas läuft.
# Werte und Marken tragen die Rollen `--hn-wert` (Text) und `--hn-marke` (gedämpft), in jedem Satz.
AKZENT_ERLAUBT = {
    # Auswahl
    '.spaltenwahl button[aria-pressed="true"]',
    '.automatik-tagwahl button[aria-pressed="true"]',
    '.waehler button[aria-selected="true"]',
    '.reiter button[aria-selected="true"]',
    '.eb-menues button[aria-selected="true"]',
    # Die Vorschau im Fenster „Darstellung“ wiederholt den gewählten Reiter.
    ".dv-reiter span.an",
    ".linie",
    # Bedienbares
    ".automatik-knopf.umriss",
    ".automatik-verweis",
    ".befund-quelle",
    ".befund-feldkopf.klickbar",
    ".befund-sprung",
    ".befund-plus",
    ".befund-kachel.plus",
    ".befund-band-taste",
    ".taste.an",
    ".eb-oeffnen",
    # Laufendes
    ".automatik-korrekturmarke.wirkt",
    ".rueckmeldung.laeuft",
    ".schaubild .pumpe.laeuft",
    ".zp-aktiv",
    ".zp-karte.aktiv .zp-kartensymbol",
    ".zp-jetzt",
}


def _schrift_im_akzent() -> set[str]:
    """Die Auswahlen aller Regeln, deren Schrift `--hn-akzent` trägt."""
    funde: set[str] = set()
    for treffer in re.finditer(r"([^{}]*)\{([^{}]*)\}", STIL):
        if not re.search(r"(?<![-\w])color:\s*var\(--hn-akzent(?:-schrift)?\)", treffer.group(2)):
            continue
        kopf = re.split(r"\*/|`", treffer.group(1))[-1]
        funde.update(" ".join(teil.split()) for teil in kopf.split(","))
    return funde


def test_schrift_im_akzent_nur_fuer_auswahl_bedienung_und_laufendes():
    assert _schrift_im_akzent() - AKZENT_ERLAUBT == set()


def test_die_rolle_marke_ist_ueberall_eine_farbe():
    """`--hn-marke` färbt Marken; eine gleichnamige Größe nähme den Marken im Schaubild die Farbe."""
    werte = re.findall(r"--hn-marke:\s*([^;]+);", STIL)
    assert werte
    assert [wert for wert in werte if not wert.startswith(("var(--hn-", "#"))] == []


def test_die_angeheftete_taste_ist_gefuellt():
    """Gedrückt steht die Taste „In Übersicht“ auf einer Fläche im Akzent, nicht nur in anderer Schrift."""
    regel = _regel('.zp-taste.befund-leisetaste[aria-pressed="true"]')
    assert "background:" in regel
    assert "border-color:" in regel


def test_fertig_ist_die_haupttaste_der_leiste():
    """Eine feste Farbe für „Fertig“ passte zu keinem Farbsatz; die Rolle folgt ihm."""
    regel = _regel(".anordnen-taste.fertig")
    assert "var(--hn-haupttaste)" in regel and "var(--hn-haupttaste-text)" in regel
    assert "#cfe6ff" not in STIL


def test_leiste_und_griffe_beim_bearbeiten_tragen_keine_akzentflaeche():
    """Im Windhager-Stil wäre jede Fläche im Akzent rot."""
    for auswahl in (".anordnen-leiste", ".anordner-griff"):
        assert "--hn-akzent" not in _regel(auswahl), auswahl


# Feste Farben stehen nur in `grund.js` (Rollen) und `schaubild.js` (Medienfarben der Leitungen).
OHNE_ROLLEN = ("grund.js", "schaubild.js")
# Die Wortmarke nimmt ihre Werte in Abschnitt D aus `zeichen.js` (Spec C15).
AUSNAHMEN = (".wortmarke.farbig .heat", ".wortmarke.farbig .nexus")
# Alle Farbnamen aus CSS Color 4; `transparent`, `currentColor` und `inherit` sind keine festen Farben.
# Eine relative Farbe (`color(from var(--hn-…) …)`) leitet sich aus einer Rolle ab und zählt nicht.
FARBNAMEN = (
    "aliceblue|antiquewhite|aqua|aquamarine|azure|beige|bisque|black|blanchedalmond|blue|blueviolet|"
    "brown|burlywood|cadetblue|chartreuse|chocolate|coral|cornflowerblue|cornsilk|crimson|cyan|darkblue|"
    "darkcyan|darkgoldenrod|darkgray|darkgreen|darkgrey|darkkhaki|darkmagenta|darkolivegreen|darkorange|"
    "darkorchid|darkred|darksalmon|darkseagreen|darkslateblue|darkslategray|darkslategrey|darkturquoise|"
    "darkviolet|deeppink|deepskyblue|dimgray|dimgrey|dodgerblue|firebrick|floralwhite|forestgreen|"
    "fuchsia|gainsboro|ghostwhite|gold|goldenrod|gray|green|greenyellow|grey|honeydew|hotpink|indianred|"
    "indigo|ivory|khaki|lavender|lavenderblush|lawngreen|lemonchiffon|lightblue|lightcoral|lightcyan|"
    "lightgoldenrodyellow|lightgray|lightgreen|lightgrey|lightpink|lightsalmon|lightseagreen|"
    "lightskyblue|lightslategray|lightslategrey|lightsteelblue|lightyellow|lime|limegreen|linen|magenta|"
    "maroon|mediumaquamarine|mediumblue|mediumorchid|mediumpurple|mediumseagreen|mediumslateblue|"
    "mediumspringgreen|mediumturquoise|mediumvioletred|midnightblue|mintcream|mistyrose|moccasin|"
    "navajowhite|navy|oldlace|olive|olivedrab|orange|orangered|orchid|palegoldenrod|palegreen|"
    "paleturquoise|palevioletred|papayawhip|peachpuff|peru|pink|plum|powderblue|purple|rebeccapurple|red|"
    "rosybrown|royalblue|saddlebrown|salmon|sandybrown|seagreen|seashell|sienna|silver|skyblue|slateblue|"
    "slategray|slategrey|snow|springgreen|steelblue|tan|teal|thistle|tomato|turquoise|violet|wheat|white|"
    "whitesmoke|yellow|yellowgreen"
)
FESTE_FARBE = re.compile(
    r"#[0-9a-fA-F]{3,8}\b|rgba?\(|var\(--[a-z-]+-color\b"
    r"|(?<![\w-])(?:oklch|oklab|hsla?|lab|lch|color)\((?!\s*from\b)"
    rf"|(?<![\w.#-])(?:{FARBNAMEN})(?![\w-])",
    re.IGNORECASE,
)


def _leer(text: str) -> str:
    """Nur die Zeilenumbrüche bleiben, damit die Zeilennummern stimmen."""
    return "\n" * text.count("\n")


def _ohne_schatten(css: str) -> str:
    """Kommentare, Schatten und Keyframes tragen eigene Farben (Spec C0)."""
    css = re.sub(r"/\*.*?\*/", lambda t: _leer(t[0]), css, flags=re.S)
    while (start := css.find("@keyframes")) >= 0:
        tiefe, stelle = 0, css.index("{", start)
        while True:
            tiefe += {"{": 1, "}": -1}.get(css[stelle], 0)
            if tiefe == 0:
                break
            stelle += 1
        css = css[:start] + _leer(css[start : stelle + 1]) + css[stelle + 1 :]
    css = re.sub(r"(?:box|text)-shadow:[^;{}]*", lambda t: _leer(t[0]), css)
    return re.sub(r"drop-shadow\([^()]*(?:\([^()]*\)[^()]*)*\)", "", css)


@pytest.mark.parametrize(
    "datei",
    [d for d in sorted((FRONTEND / "stil").glob("*.js")) if d.name not in OHNE_ROLLEN],
    ids=lambda datei: datei.name,
)
def test_teilstile_lesen_farben_nur_aus_rollen(datei):
    funde = [
        f"{datei.name}:{nummer}: {zeile.strip()}"
        for nummer, zeile in enumerate(
            _ohne_schatten(datei.read_text(encoding="utf-8")).splitlines(), 1
        )
        if FESTE_FARBE.search(zeile) and not zeile.strip().startswith(AUSNAHMEN)
    ]
    assert not funde, "\n".join(funde)


@pytest.mark.parametrize(
    "angabe",
    [
        "background: oklch(0.55 0.16 252);",
        "color: oklab(0.5 0.1 0.1);",
        "color: hsl(10 50% 50%);",
        "color: hsla(10, 50%, 50%, 0.5);",
        "color: lab(50% 20 20);",
        "color: lch(50% 20 20);",
        "color: color(srgb 1 0 0);",
        "color: red;",
        "border: 1px solid White;",
    ],
)
def test_der_waechter_erkennt_jede_schreibweise_fester_farben(angabe):
    assert FESTE_FARBE.search(angabe), angabe


@pytest.mark.parametrize(
    "angabe",
    [
        "background: color-mix(in srgb, var(--hn-akzent) 14%, transparent);",
        "color: currentColor;",
        "color: inherit;",
        "white-space: nowrap;",
        "color: color(from var(--hn-karte) srgb-linear r g b);",
        "background: var(--hn-rot0);",
        ".zp-reiter button.gilt { background: var(--hn-gilt-flaeche); }",
    ],
)
def test_der_waechter_laesst_rollen_und_schluesselwoerter_stehen(angabe):
    assert not FESTE_FARBE.search(angabe), angabe


def test_die_betonte_dialogtaste_schreibt_in_der_rolle_fuer_verwerfen():
    """Der Windhager-Stil setzt die Schrift auf Rot in Textfarbe; die betonte Taste folgt ihm wie „Verwerfen“."""
    regel = _regel(".dialog-taste.betont")
    assert "color: var(--hn-verwerfen-text)" in regel
    assert "fehler-schrift" not in regel


def test_die_marke_unter_dem_mauszeiger_liest_ihren_grund_aus_einer_rolle():
    regel = _regel(".schaubild .marke-wert.klickbar:hover")
    assert "var(--hn-marke-grund-hover)" in regel
    assert not FESTE_FARBE.search(regel), regel
    assert "--hn-marke-grund-hover:" in (FRONTEND / "stil" / "grund.js").read_text(encoding="utf-8")
