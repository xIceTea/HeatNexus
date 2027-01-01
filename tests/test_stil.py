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
    """Der Rumpf einer CSS-Regel; eine Regel nur für diese Auswahl geht einer längeren vor."""
    muster = re.escape(auswahl) + r"\s*\{([^}]*)\}"
    treffer = re.search(r"(?m)^\s*" + muster, STIL) or re.search(muster, STIL)
    treffer = treffer or re.search(re.escape(auswahl) + r",[^{}]*\{([^}]*)\}", STIL)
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


def test_tasten_im_fenster_sind_fuer_den_finger_hoch_genug():
    """„Abbrechen“ und „Speichern“ gleichen in jedem Fenster den übrigen Tasten."""
    assert "min-height: 44px" in _regel(".dialog-taste")


def test_stehende_pumpe_folgt_dem_farbsatz():
    """Ein fester dunkler Grund wirkt im hellen Farbsatz wie ein Loch."""
    assert "var(--hn-karte" in _regel(".schaubild .pumpe")


def test_safari_vergroessert_lange_zeilen_nicht():
    """iOS-Safari hebt die Schrift langer Zeilen sonst eigenmächtig an."""
    assert "text-size-adjust: 100%" in STIL


# Eigener Ring nur, wo ihn ein anderes Element trägt als das mit dem Fokus.
RING_AM_ELTERNTEIL = {
    ".zahl-feld:has(input:focus-visible)": "die ganze Pille trägt den Ring des Felds",
    ".schnellzugriff-huelle .auswahl-huelle:has(> select:focus-visible)": "das Auswahlfeld selbst ist unsichtbar",
    ".falt-taste:focus-visible::after": "die Tippfläche über dem Kopf trägt den Ring",
    ".falt-taste:focus-visible": "schaltet dafür den eigenen Ring ab",
    ".zp-gruppe .ohne-rahmen:focus-visible": "nach einem Mausklick per Skript gesetzter Fokus; die nächste Taste zeigt ihn",
}


def test_jedes_bedienelement_traegt_mit_der_tastatur_denselben_ring():
    """Ohne die gemeinsame Regel zeigt der Browser seinen eigenen Ring; Einzelregeln ändern nur Abstand oder Farbe."""
    css = _ohne_kommentare(STIL)
    ringe = {}
    for treffer in re.finditer(r"([^{}`;]*:focus-visible[^{}]*)\{([^{}]*)\}", css):
        if re.search(r"(?<![-\w])outline\s*:", treffer.group(2)):
            ringe[" ".join(treffer.group(1).split())] = " ".join(treffer.group(2).split())
    gemeinsam = ringe.pop(":focus-visible", "")
    assert "outline: 2px solid var(--hn-akzent)" in gemeinsam
    assert set(ringe) == set(RING_AM_ELTERNTEIL)


def test_tasten_antworten_ohne_bewegung_wenn_der_nutzer_sie_abschaltet():
    assert "@media (prefers-reduced-motion: reduce) { :host { --hn-dauer: 0ms; } }" in STIL
    druck = STIL.index("transform: scale(0.98)")
    assert "prefers-reduced-motion: no-preference" in STIL[druck - 400 : druck]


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


@pytest.mark.parametrize("regel", ["@media (max-width: 700px)", "@container (max-width: 660px)"])
def test_schmal_zeigt_eine_quelle_nur_ihre_temperatur(regel):
    """Am Handy und in einer schmalen Karte im breiten Fenster."""
    handy = re.findall(re.escape(regel) + r" \{(.*?)\n  \}", STIL, re.S)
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
    assert "repeat(auto-fit, minmax(min(100%, 280px), 1fr))" in regel
    assert "@container (min-width: 620px) { .befund-gruppe.weit" in STIL
    assert "grid-column: 1 / -1" in _regel(".befund-ganz")


def test_die_kachelform_ist_rahmenlos_und_ihr_fuss_gross_genug_fuer_den_finger():
    """Fläche statt Rand, Fuß und Stelltasten mindestens 44 px, die große Zahl trägt die Stufe 32."""
    rahmen = _regel(".kachel-rahmen")
    assert "border:" not in rahmen
    assert "border-radius: var(--hn-radius-karte)" in rahmen
    assert "background: var(--hn-flaeche)" in rahmen
    assert "border: 0" in _regel(".kachel-rahmen > .befund-kachel")
    assert "min-height: 44px" in _regel(".kachel-fuss, .kachel-stell")
    stell = _regel(".kachel-stell button")
    assert "width: 44px" in stell and "height: 44px" in stell
    assert "var(--hn-zahl-32)" in _regel(".kachel-rahmen .befund-kachelzahl")


def test_jede_programmgruppe_ist_eine_kachel():
    """Auch eine einzelne Gruppe und auch auf schmalen Karten; sonst sähen Karten nebeneinander verschieden aus."""
    gruppe = _regel(".zp-gruppe")
    assert "border-radius: var(--hn-radius-karte)" in gruppe
    assert "background: var(--hn-flaeche)" in gruppe
    assert ".zp-gruppe:not(:only-child) {" not in STIL


def test_zwischen_zahl_und_fuss_einer_kreiskachel_bleibt_abstand():
    """Ein verborgenes Abzeichen dazwischen darf den Abstand nicht schlucken."""
    assert "margin-top: 10px" in _regel(".kreiskachel > :is(.kachel-stell, .kachel-fuss)")


def test_beide_zeilen_einer_kreiskachel_halten_abstand_zum_symbol():
    """Auch lange Texte auf Englisch und Niederländisch brechen vor dem Symbol um."""
    abstand = _regel(".kreiskachel > .befund-kachel > :is(.kreiskachel-name, .kreiskachel-unter)")
    assert "padding-right: 28px" in abstand
    assert "overflow-wrap: anywhere" in _regel(".kreiskachel-unter")


def test_schnellzugriff_steht_in_der_kachelform_der_heizkreise():
    """Tasten und Auswahlfelder teilen Fläche und Raster; die Bedienfläche ist mindestens 44 px hoch."""
    kachel = _regel(".schnellzugriff-huelle :is(.taste, .feld)")
    assert "var(--hn-radius-karte)" in kachel and "var(--hn-flaeche)" in kachel
    auswahl = _regel(".schnellzugriff-huelle .auswahl-huelle")
    assert "min-height: 44px" in auswahl
    # Mittig wie die Beschriftung der Tasten daneben.
    assert "justify-content: center" in auswahl
    # Die Fläche ist durchscheinend; ein Rand in derselben Farbe stünde dunkler um die Taste.
    assert "border: 1px solid transparent" in _regel(".taste")
    fragezeichen = _regel(".schnellzugriff-huelle .fragezeichen.auf-taste")
    assert "width: 18px" in fragezeichen
    assert "width: 18px" in _regel(".feld > .beschriftung .fragezeichen")
    assert "height: 44px" in _regel(".schnellzugriff-huelle .taste > :first-child")
    assert "auto-fit, minmax(138px, 1fr)" in _regel(".schnellzugriff-huelle > .gitter")
    # Die leere Zeile hält ihren Platz; sonst springt die Kachel mit jeder Rückmeldung.
    assert "min-height: 1.4em" in _regel(".schnellzugriff-huelle .rueckmeldung")
    # Lange Werte brechen um, statt abgeschnitten zu werden.
    assert "overflow-wrap: anywhere" in _regel(".schnellzugriff-huelle .auswahl-text")


def test_schatten_ueber_der_fensterleiste_nur_beim_scrollen():
    """Ohne die Klasse `scrollt` trägt keine Leiste einen Schatten."""
    regeln = re.findall(r"([^{}]*)\{[^{}]*var\(--hn-schatten-leiste\)", _ohne_kommentare(STIL))
    assert regeln and all(".scrollt" in teil for regel in regeln for teil in regel.split(","))


# Schrift im Akzent nur, wo der Nutzer wählt oder bedient oder wo gerade etwas läuft.
# Werte und Marken tragen die Rollen `--hn-wert` (Text) und `--hn-marke` (gedämpft), in jedem Satz.
AKZENT_ERLAUBT = {
    # Auswahl
    # Eigene Wahl in der Anordnung: „Angepasst“ an der Karte, „Hinzugefügt“ am Eintrag.
    ".karte-angepasst",
    ".marke-dazu",
    '.spaltenwahl button[aria-pressed="true"]',
    '.automatik-tagwahl button[aria-pressed="true"]',
    '.waehler button[aria-selected="true"]',
    '.reiter button[aria-selected="true"]',
    # Die Vorschau im Fenster „Darstellung“ wiederholt den gewählten Reiter.
    ".dv-reiter span.an",
    ".linie",
    # Bedienbares
    ".automatik-knopf.umriss",
    ".automatik-verweis",
    ".befund-quelle",
    ".bf-haupt",
    ".befund-sprung",
    ".befund-plus",
    ".befund-kachel.plus",
    ".kachel-fuss",
    ".zp-zeilenwort",
    ".zp-detailtasten .zp-taste",
    ".zp-geltend .zp-aktivieren",
    ".schnellzugriff-huelle .taste > :first-child",
    ".befund-band-taste",
    ".taste.an",
    ".eb-oeffnen",
    ".ab-link",
    ".es-lonhilfe > a",
    ".es-lonseite",
    ".es-tun ha-icon",
    ".hilfe-kachel ha-icon",
    # Laufendes
    ".automatik-korrekturmarke.wirkt",
    ".rueckmeldung.laeuft",
    ".schaubild .pumpe.laeuft",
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


def _ohne_kommentare(css: str) -> str:
    """Kommentare fallen weg; Schatten und Keyframes lesen ihre Farben wie alles andere aus Rollen."""
    return re.sub(r"/\*.*?\*/", lambda t: _leer(t[0]), css, flags=re.S)


@pytest.mark.parametrize(
    "datei",
    [d for d in sorted((FRONTEND / "stil").glob("*.js")) if d.name not in OHNE_ROLLEN],
    ids=lambda datei: datei.name,
)
def test_teilstile_lesen_farben_nur_aus_rollen(datei):
    funde = [
        f"{datei.name}:{nummer}: {zeile.strip()}"
        for nummer, zeile in enumerate(
            _ohne_kommentare(datei.read_text(encoding="utf-8")).splitlines(), 1
        )
        if FESTE_FARBE.search(zeile)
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


def test_die_wortmarke_nimmt_ihre_verlaeufe_aus_dem_zeichen():
    kopfleiste = (FRONTEND / "stil" / "kopfleiste.js").read_text(encoding="utf-8")
    assert 'import { VERLAUF_HEAT, VERLAUF_NEXUS } from "../zeichen.js";' in kopfleiste
    assert ".wortmarke.farbig .heat { background-image: ${VERLAUF_HEAT}; }" in kopfleiste
    assert ".wortmarke.farbig .nexus { background-image: ${VERLAUF_NEXUS}; }" in kopfleiste


@pytest.mark.parametrize(
    ("datei", "vorsatz"),
    [
        ("kopfleiste.js", ""),
        ("darstellung.js", ".kopf-vorschau "),
        ("darstellung.js", ".dv-flaeche "),
    ],
)
def test_die_wortmarke_ist_schlicht_und_farbig_gleich_gross(datei, vorsatz):
    """Die Vorschauen geben die Kopfleiste wieder; die Marke hat in jeder Form eine Größe."""
    css = (FRONTEND / "stil" / datei).read_text(encoding="utf-8")
    for auswahl in (".wortmarke .marke", ".wortmarke.farbig .marke"):
        regel = re.search(rf"(?m)^\s*{re.escape(vorsatz + auswahl)}\s*\{{([^}}]*)\}}", css)
        assert regel, vorsatz + auswahl
        assert "font-size: var(--hn-schrift-17);" in regel.group(1), vorsatz + auswahl
    assert ".markenblock.kurz .wortmarke .marke" not in css


def test_kleine_tasten_haben_dieselbe_form():
    regel = _regel(".befund-sprung")
    for angabe in (
        "min-height: 24px;",
        "border-radius: var(--hn-radius-taste);",
        "font-weight: 600;",
    ):
        assert angabe in regel
    assert "stoerspeicher-leeren" not in STIL
    assert "dialog-schliessen" not in STIL


def test_karten_mit_tippzeilen_haben_einen_innenabstand():
    auswahl = ".karte:is(.es-karte, .es-liste, .es-vorlage, .hilfe-karte)"
    assert "padding: var(--hn-abstand-tippkarte);" in _regel(auswahl)
    for einzeln in (r"\.es-karte", r"\.es-liste", r"\.es-vorlage", r"\.hilfe-karte"):
        assert not re.search(einzeln + r" \{[^}]*padding", STIL), einzeln


@pytest.mark.parametrize("auswahl", [".darstellung-gruppe", ".dv-kopf", ".empfehlung-titel"])
def test_gruppentitel_stehen_ohne_grossbuchstaben(auswahl):
    regel = _regel(auswahl)
    assert "font-size: var(--hn-schrift-13); font-weight: 600;" in regel
    assert "uppercase" not in regel and "letter-spacing" not in regel


def test_kaestchen_haben_eine_gemeinsame_form():
    assert "width: 18px; height: 18px;" in _regel('input[type="checkbox"]')
    assert not re.search(r"(haken|spar)[\w-]* input\b[^{]*\{", STIL), "eigene Form für Kästchen"


def test_die_rote_dialogtaste_schreibt_in_der_rolle_fuer_verwerfen():
    """Der Windhager-Stil setzt die Schrift auf Rot in Textfarbe; die rote Taste folgt ihm."""
    regel = _regel(".dialog-taste.verwerfen")
    assert "color: var(--hn-verwerfen-text)" in regel
    assert "fehler-schrift" not in regel


def test_die_marke_behaelt_unter_dem_mauszeiger_ihre_gewaehlte_flaeche():
    """Dunkle Schrift auf hellgrauer Marke verschwand sonst im dunklen Hervorheben."""
    regel = _regel(".schaubild .marke-wert.klickbar:hover")
    assert "background: var(--hn-marke-grund, var(--hn-marke-grund-hover))" in regel


@pytest.mark.parametrize("auswahl", [".reiter button", ".automatik-stunde"])
def test_in_rollenden_reihen_liegt_der_fokusring_innen(auswahl):
    """Eine Reihe mit `overflow-x` schneidet einen Ring außerhalb der Taste ab."""
    assert "outline-offset: -2px" in _regel(auswahl + ":focus-visible")


def test_pfeile_und_schaubild_ruhen_bei_reduzierter_bewegung():
    """Die Dauer der Pfeile kommt aus der Rolle, die bei reduzierter Bewegung null ist."""
    css = "".join(p.read_text(encoding="utf-8") for p in (FRONTEND / "stil").glob("*.js"))
    assert not re.search(r"\.pfeil \{[^}]*transition: transform [0-9.]+m?s", css)
    assert ".schaubild .pumpe, .schaubild .mischer .zeiger { transition: none; }" in css


def test_die_marke_unter_dem_mauszeiger_liest_ihren_grund_aus_einer_rolle():
    regel = _regel(".schaubild .marke-wert.klickbar:hover")
    assert "var(--hn-marke-grund-hover)" in regel
    assert not FESTE_FARBE.search(regel), regel
    assert "--hn-marke-grund-hover:" in (FRONTEND / "stil" / "grund.js").read_text(encoding="utf-8")


# Formen (Spec C5, C7–C9, C13, C14, C17): Radien und Schatten stehen nur als Rollen in `grund.js`.
RADIUS_ROLLE = r"var\(--hn-radius-[a-z]+\)"
# Ein innerer Radius folgt dem äußeren: Stufe minus Innenabstand.
RADIUS_WERT = re.compile(rf"0|inherit|{RADIUS_ROLLE}|calc\({RADIUS_ROLLE} - \d+px\)")
# Die Marken im Schaubild wachsen mit ihrer Schrift; ihr Radius in `em` wächst mit (wie Spec D).
RADIUS_MIT_SCHRIFT = re.compile(r"\d*\.?\d+em")
RADIUS = re.compile(r"(?<![-\w])border(?:-[a-z]+)*-radius\s*:\s*([^;{}]+)")
# Ein Schein oder eine Kontur auf der Zeichnung ist kein Schatten einer Fläche; je Stelle mit Grund.
SCHEIN_STATT_SCHATTEN = {
    "schaubild.js: .schaubild .mischer .zeiger": "Kontur hebt den Zeiger von der Zeichnung ab",
    "schaubild.js: .schaubild .lampe.betrieb": "Lampe leuchtet im Betrieb",
    "schaubild.js: .schaubild .lampe.klemme": "Lampe leuchtet an der Klemme",
    "schaubild.js: .schaubild .hybrid-teil.lampe": "Lampe leuchtet im Betrieb",
    "schaubild.js: .schaubild .pumpe.laeuft": "laufende Pumpe leuchtet in der Akzentfarbe",
    "schaubild.js: .schaubild .marke-wert.fuellgrad": "Kontur hält die Zahl auf der Zeichnung lesbar",
}
SCHATTEN = re.compile(
    r"(?<![-\w])(?:box-shadow|text-shadow)\s*:\s*([^;{}]+)|(?<![-\w])drop-shadow\("
)
TEILSTILE = [d for d in sorted((FRONTEND / "stil").glob("*.js")) if d.name != "grund.js"]


def _teile(wert: str, trenner: str) -> list[str]:
    """Teilt an `trenner` außerhalb von Klammern."""
    teile, tiefe, anfang = [], 0, 0
    for stelle, zeichen in enumerate(wert):
        tiefe += {"(": 1, ")": -1}.get(zeichen, 0)
        if zeichen == trenner and tiefe == 0:
            teile.append(wert[anfang:stelle])
            anfang = stelle + 1
    teile.append(wert[anfang:])
    return [teil.strip() for teil in teile if teil.strip()]


def _zeilen(datei: Path):
    return enumerate(_ohne_kommentare(datei.read_text(encoding="utf-8")).splitlines(), 1)


@pytest.mark.parametrize("datei", TEILSTILE, ids=lambda datei: datei.name)
def test_radien_kommen_aus_rollen(datei):
    funde = []
    for nummer, zeile in _zeilen(datei):
        for treffer in RADIUS.finditer(zeile):
            for teil in _teile(treffer.group(1).replace("/", " "), " "):
                if RADIUS_WERT.fullmatch(teil):
                    continue
                if datei.name == "schaubild.js" and RADIUS_MIT_SCHRIFT.fullmatch(teil):
                    continue
                funde.append(f"{datei.name}:{nummer}: {zeile.strip()}")
    assert not funde, "\n".join(dict.fromkeys(funde))


def _schatten_ohne_rolle(wert: str) -> bool:
    """Ein weicher Schatten ohne Rolle; ein harter Ring oder Strich (Unschärfe 0) zeichnet eine Form."""
    for schatten in _teile(wert, ","):
        if schatten == "none" or re.fullmatch(r"var\(--hn-schatten-[a-z]+\)", schatten):
            continue
        laengen = [
            teil
            for teil in _teile(schatten, " ")
            if teil != "inset" and re.fullmatch(r"-?\d*\.?\d+(?:px|em|rem)?|calc\(.*\)", teil)
        ]
        if len(laengen) >= 3 and not re.fullmatch(r"0(?:px|em|rem)?", laengen[2]):
            return True
    return False


def _klammer(text: str, anfang: int) -> str:
    """Inhalt der Klammer, die bei `anfang` öffnet."""
    tiefe = 0
    for stelle in range(anfang, len(text)):
        tiefe += {"(": 1, ")": -1}.get(text[stelle], 0)
        if tiefe == 0:
            return text[anfang + 1 : stelle]
    return text[anfang + 1 :]


def _schatten(css: str):
    """Jeder Schatten als (Zeile, Auswahl, Wert); ein Wert über mehrere Zeilen zählt als einer."""
    css = _ohne_kommentare(css)
    for treffer in SCHATTEN.finditer(css):
        vorher = css[: treffer.start()]
        davor = vorher[: vorher.rfind("{")]
        kopf = davor[max(davor.rfind("{"), davor.rfind("}"), davor.rfind("`")) + 1 :]
        wert = treffer.group(1)
        if wert is None:
            wert = _klammer(css, treffer.end() - 1)
        yield vorher.count("\n") + 1, " ".join(kopf.split()), " ".join(wert.split())


@pytest.mark.parametrize("datei", TEILSTILE, ids=lambda datei: datei.name)
def test_weiche_schatten_kommen_aus_rollen(datei):
    funde = [
        f"{datei.name}:{zeile}: {auswahl} {{ {wert} }}"
        for zeile, auswahl, wert in _schatten(datei.read_text(encoding="utf-8"))
        if _schatten_ohne_rolle(wert) and f"{datei.name}: {auswahl}" not in SCHEIN_STATT_SCHATTEN
    ]
    assert not funde, "\n".join(funde)


def test_jeder_schein_statt_schatten_steht_noch_im_stil():
    for stelle, grund in SCHEIN_STATT_SCHATTEN.items():
        name, auswahl = stelle.split(": ")
        css = (FRONTEND / "stil" / name).read_text(encoding="utf-8")
        assert grund, stelle
        assert any(
            gefunden == auswahl and _schatten_ohne_rolle(wert)
            for _, gefunden, wert in _schatten(css)
        ), stelle


def test_der_schattenwaechter_liest_jede_schreibweise():
    css = """
  .a { box-shadow:
    0 2px 8px rgba(0, 0, 0, 0.2); }
  .b, .c { text-shadow: 0 1px 2px black; }
  .d { filter: drop-shadow(0 0 0.5em var(--hn-text)); }
  .e { filter: drop-shadow(var(--hn-schatten-kontur)); }
  .f { transition: box-shadow 0.4s ease; }
"""
    funde = [
        (zeile, auswahl) for zeile, auswahl, wert in _schatten(css) if _schatten_ohne_rolle(wert)
    ]
    assert funde == [(2, ".a"), (4, ".b, .c"), (5, ".d")]


@pytest.mark.parametrize(
    ("wert", "ohne_rolle"),
    [
        ("0 18px 50px rgba(0, 0, 0, 0.5)", True),
        ("0 -10px 12px -10px var(--hn-rollschatten)", True),
        ("0 0 0.5em rgba(0, 0, 0, 0.5)", True),
        ("0 0 12px color-mix(in srgb, var(--hn-akzent) 60%, transparent)", True),
        ("inset 0 0 0 1.5px var(--hn-gewaehlt-rand), var(--hn-schatten-angehoben)", False),
        ("0 0 0 2px var(--hn-grund)", False),
        ("0 0 0 0.1rem var(--hn-grund)", False),
        ("var(--hn-schatten-schwebend)", False),
        ("none", False),
    ],
)
def test_der_schattenwaechter_trennt_schatten_und_ring(wert, ohne_rolle):
    assert _schatten_ohne_rolle(wert) is ohne_rolle


def test_schattenrollen_stehen_in_grund():
    grund = (FRONTEND / "stil" / "grund.js").read_text(encoding="utf-8")
    for rolle in ("angehoben", "schwebend", "leiste", "kontur"):
        assert f"--hn-schatten-{rolle}:" in grund, rolle


@pytest.mark.parametrize(
    "auswahl",
    [
        ".karte",
        ".karte.automatik",
        ".automatik-wert",
        ".karte.automatik-verlauf",
        ".automatik-protokollkarte",
        ".automatik-einladungskarte",
    ],
)
def test_jede_karte_hat_denselben_innenabstand(auswahl):
    regel = re.search(rf"(?m)^\s*{re.escape(auswahl)}\s*\{{([^}}]*)\}}", STIL)
    assert regel, auswahl
    assert "padding: var(--hn-abstand-karte);" in regel.group(1)


@pytest.mark.parametrize(
    "auswahl",
    [
        ".automatik-einstellungskopf",
        ".automatik-einstellungstasten",
        ".automatik-gruppen",
        ".automatik-leiste",
    ],
)
def test_die_einstellungskarte_rueckt_wie_jede_karte_ein(auswahl):
    """Die Teile der Einstellungskarte rücken so weit ein wie jede Karte; die Textkanten fluchten."""
    regel = re.search(rf"(?m)^\s*{re.escape(auswahl)}\s*\{{([^}}]*)\}}", STIL)
    assert regel, auswahl
    assert "var(--hn-abstand-karte-x)" in regel.group(1)
    assert "20px" not in regel.group(1)


# Schriftgrößen sind die Stufen aus `grund.js` (C11); sie wachsen mit der Schriftgröße von HA.
SCHRIFTSTUFEN = re.findall(
    r"(--hn-(?:schrift|zahl)-\d+):", (FRONTEND / "stil" / "grund.js").read_text(encoding="utf-8")
)
# `font-size` und die Kurzschrift `font`; eine Kurzschrift ohne Größe ist ein Schlüsselwort wie `inherit`.
SCHRIFT = re.compile(r"(?<![-\w])font(-size)?\s*:\s*([^;{}]+)")
SCHRIFT_OHNE_GROESSE = {"inherit", "initial", "unset", "revert"}
# Im Schaubild wächst die Schrift mit der Zeichnung: `clamp`, ein Vielfaches von `--hn-schrift`, `em`.
SCHRIFT_MIT_ZEICHNUNG = re.compile(r"clamp\(.*\)|calc\(\d+px \* var\(--hn-schrift\)\)|\d*\.?\d+em")
SCHRIFT_MIT_ZEICHNUNG_STELLEN = {
    "schaubild.js: .schaubild .speicher": "Ladezustand des Puffers wächst mit der Zeichnung",
    "schaubild.js: .schaubild .marke-wert": "Werte auf der Zeichnung wachsen mit ihr",
    "schaubild.js: .schaubild .marke-wert .marke-name": "Name folgt der Schrift seiner Marke",
    "schaubild.js: .schaubild .marke-wert.fuellgrad": "Füllgrad im Behälter wächst mit der Zeichnung",
    'schaubild.js: .schaubild .vorrat[data-stufe="fehler"]::after': "Warnzeichen am Vorrat wächst mit der Zeichnung",
    "schaubild.js: .wertleiste": "Werte unter dem Bild folgen der Schriftwahl des Schaubilds",
    "schaubild.js: .leiste-name": "Name folgt der Schrift seiner Spalte",
}
# Schriftgrößen gehören in den Stil; ein Teil setzt sie weder inline noch als SVG-Attribut.
SCHRIFT_IM_TEIL = re.compile(
    r"\.style\.font(?:Size)?\b|fontSize|setProperty\(\s*[\"']font(?:-size)?[\"']|font-size\s*[:=]|(?<![-\w])font\s*:"
)


def _schrift_ohne_stufe(wert: str, kurzschrift: bool = False) -> bool:
    wert = " ".join(wert.split())
    stufen = {f"var({stufe})" for stufe in SCHRIFTSTUFEN}
    if kurzschrift:
        teile = [teil for stueck in _teile(wert, " ") for teil in stueck.split("/")]
        return wert not in SCHRIFT_OHNE_GROESSE and not stufen.intersection(teile)
    return wert != "0" and wert not in stufen


def _schriften(css: str):
    """Jede Schriftangabe als (Zeile, Auswahl, Wert, Kurzschrift); ein Wert über mehrere Zeilen zählt als einer."""
    css = _ohne_kommentare(css)
    for treffer in SCHRIFT.finditer(css):
        vorher = css[: treffer.start()]
        davor = vorher[: vorher.rfind("{")]
        kopf = davor[max(davor.rfind("{"), davor.rfind("}"), davor.rfind("`")) + 1 :]
        wert = " ".join(treffer.group(2).split())
        yield vorher.count("\n") + 1, " ".join(kopf.split()), wert, treffer.group(1) is None


def _mit_zeichnung(datei: str, auswahl: str, wert: str) -> bool:
    return f"{datei}: {auswahl}" in SCHRIFT_MIT_ZEICHNUNG_STELLEN and bool(
        SCHRIFT_MIT_ZEICHNUNG.fullmatch(wert)
    )


@pytest.mark.parametrize("datei", TEILSTILE, ids=lambda datei: datei.name)
def test_schriftgroessen_kommen_aus_stufen(datei):
    funde = [
        f"{datei.name}:{zeile}: {auswahl} {{ font{'' if kurz else '-size'}: {wert} }}"
        for zeile, auswahl, wert, kurz in _schriften(datei.read_text(encoding="utf-8"))
        if _schrift_ohne_stufe(wert, kurz) and not _mit_zeichnung(datei.name, auswahl, wert)
    ]
    assert not funde, "\n".join(funde)


def test_jede_mitwachsende_schrift_steht_noch_im_schaubild():
    for stelle, grund in SCHRIFT_MIT_ZEICHNUNG_STELLEN.items():
        name, auswahl = stelle.split(": ")
        css = (FRONTEND / "stil" / name).read_text(encoding="utf-8")
        assert grund, stelle
        assert any(
            gefunden == auswahl and _mit_zeichnung(name, auswahl, wert)
            for _, gefunden, wert, _ in _schriften(css)
        ), stelle


@pytest.mark.parametrize(
    "datei", sorted((FRONTEND / "teile").glob("*.js")), ids=lambda datei: datei.name
)
def test_teile_setzen_keine_schriftgroesse(datei):
    funde = [
        f"{datei.name}:{nummer}: {zeile.strip()}"
        for nummer, zeile in enumerate(datei.read_text(encoding="utf-8").splitlines(), 1)
        if SCHRIFT_IM_TEIL.search(zeile)
    ]
    assert not funde, "\n".join(funde)


def test_schriftstufen_stehen_in_grund():
    erwartet = [
        *(f"--hn-schrift-{n}" for n in (11, 12, 13, 14, 17)),
        *(f"--hn-zahl-{n}" for n in (20, 30, 32, 44)),
    ]
    assert erwartet == SCHRIFTSTUFEN


@pytest.mark.parametrize(
    ("wert", "kurzschrift", "ohne_stufe"),
    [
        ("13px", False, True),
        ("0.8rem", False, True),
        ("var(--hn-schrift-15)", False, True),
        ("calc(var(--hn-schrift-13) * 1.2)", False, True),
        ("var(--hn-schrift-13)", False, False),
        ("var(--hn-zahl-44)", False, False),
        ("0", False, False),
        ("inherit", True, False),
        ("600 var(--hn-schrift-13)/1.2 sans-serif", True, False),
        ("600 13px/1.2 sans-serif", True, True),
        ("italic 1rem serif", True, True),
    ],
)
def test_der_schriftwaechter_kennt_nur_die_stufen(wert, kurzschrift, ohne_stufe):
    assert _schrift_ohne_stufe(wert, kurzschrift) is ohne_stufe


@pytest.mark.parametrize(
    ("datei", "auswahl", "wert"),
    [
        (
            "schaubild.js",
            ".schaubild .marke-wert",
            "clamp(8px, calc(var(--hn-einheit) * 13), 15px)",
        ),
        ("schaubild.js", ".leiste-name", "0.85em"),
    ],
)
def test_nur_an_genannten_stellen_waechst_die_schrift_mit_der_zeichnung(datei, auswahl, wert):
    assert _mit_zeichnung(datei, auswahl, wert)
    assert not _mit_zeichnung(datei, ".schaubild .neu", wert)
    assert not _mit_zeichnung("karten.js", auswahl, wert)


# Gewählt (C5): Segmente heben die gewählte Taste an, Pillen und Tage tragen einen Hauch; beide mit Akzentrand.
GEWAEHLT_SEGMENT = (
    '.zp-reiter button[aria-selected="true"]',
    ".befund-umschalt.aktiv",
    '.automatik-segment button[aria-pressed="true"]',
    '.automatik-tagwahl button[aria-pressed="true"]',
    '.darstellung-wahl.kompakt .darstellung-muster[aria-pressed="true"]',
)
GEWAEHLT_PILLE = (
    '.waehler button[aria-selected="true"]',
    '.spaltenwahl button[aria-pressed="true"]',
    '.zp-tagwahl[aria-pressed="true"]',
    '.zp-tag[aria-pressed="true"]',
)


@pytest.mark.parametrize("auswahl", GEWAEHLT_SEGMENT)
def test_gewaehltes_segment_ist_angehoben_mit_akzentrand(auswahl):
    regel = _regel(auswahl)
    assert "var(--hn-gewaehlt-flaeche)" in regel
    assert "var(--hn-gewaehlt-rand)" in regel
    assert "var(--hn-schatten-angehoben)" in regel


@pytest.mark.parametrize("auswahl", GEWAEHLT_PILLE)
def test_gewaehlte_pille_traegt_hauch_und_akzentrand(auswahl):
    regel = _regel(auswahl)
    assert "var(--hn-gewaehlt-hauch)" in regel
    assert "var(--hn-gewaehlt-rand)" in regel
    assert "color: var(--hn-text)" in regel


@pytest.mark.parametrize("auswahl", [".zp-tipp", ".befund-blase", ".automatik-tipp"])
def test_ein_tooltip_ist_invertiert(auswahl):
    """Grund in Textfarbe, Schrift im Grund: hält in beiden Erscheinungsbildern den vollen Kontrast (C14)."""
    regel = _regel(auswahl)
    assert "background: var(--hn-text)" in regel
    assert "color: var(--hn-grund)" in regel
    assert "border-radius: var(--hn-radius-feld)" in regel
    assert "var(--hn-schatten-schwebend)" in regel


@pytest.mark.parametrize(
    "auswahl",
    [
        ".linie-weg:hover",
        "  .fragezeichen:hover",
    ],
)
def test_zeichen_auf_getoenter_flaeche_stehen_in_textfarbe(auswahl):
    """Marken- und Akzentfarbe fallen dort je nach Farbsatz unter 4,5:1."""
    assert re.search(r"(?<![-\w])color: var\(--hn-text\)", _regel(auswahl))


def test_gesperrte_bedienelemente_nehmen_die_rolle():
    """Gesperrt heißt überall dieselbe Deckkraft (C17); `anordnen.js` blendet im Anordnen-Modus anders ab."""
    funde = []
    for treffer in re.finditer(r"([^{}]*)\{([^{}]*)\}", _ohne_kommentare(STIL)):
        kopf, rumpf = treffer.group(1), treffer.group(2)
        if not re.search(r":disabled|\[disabled\]|\.gesperrt\b", kopf.split("`")[-1]):
            continue
        for wert in re.findall(r"(?<![-\w])opacity:\s*([^;]+)", rumpf):
            if wert.strip() not in ("var(--hn-gesperrt)", "1"):
                funde.append(f"{' '.join(kopf.split())}: opacity {wert.strip()}")
    assert not funde, "\n".join(funde)


def test_nur_das_panel_fuellt_den_bildschirm():
    """Unter einem kurzen Reiter bliebe sonst Home Assistants Grund stehen; die Karte wächst nicht mit."""
    stil = (FRONTEND / "stil.js").read_text(encoding="utf-8")
    panel = (FRONTEND / "heatnexus-panel.js").read_text(encoding="utf-8")
    karte = (FRONTEND / "heatnexus-schaubild-karte.js").read_text(encoding="utf-8")
    grund = (FRONTEND / "stil" / "grund.js").read_text(encoding="utf-8")

    assert "min-height: 100dvh" in stil.split("export const PANEL_STIL", 1)[1]
    assert "replaceSync(PANEL_STIL)" in panel and "textContent = PANEL_STIL" in panel
    assert "PANEL_STIL" not in karte and "vh" not in grund.split(":host {")[-1]


def test_vor_einem_trenner_steht_keine_zweite_linie():
    """Zeile und Trenner ziehen sonst zwei Linien dicht untereinander."""
    treffer = re.search(r"([^{}]*\.status-zeile:has\(\+ \.trenner\)[^{}]*)\{([^}]*)\}", STIL)
    assert treffer, "Regel für die Zeile vor einem Trenner fehlt"
    assert "border-bottom-color: transparent" in treffer.group(2)


def test_felder_und_segmente_sind_ueberall_gleich_hoch():
    """Eine Rolle für alle; kleinere Ziele trifft ein Finger schlecht."""
    hoehe = "var(--hn-hoehe-feld)"
    assert "--hn-hoehe-feld: 44px;" in STIL
    assert f"width: 44px; height: {hoehe};" in _regel(".zahl-taste")
    for auswahl in (
        ':where(select, input:not([type="checkbox"], [type="range"], [type="color"]))',
        ".darstellung-wahl.kompakt .darstellung-muster",
        ".zahl-feld",
        ".hilfe-suchfeld",
    ):
        assert f"height: {hoehe};" in _regel(auswahl), auswahl


def test_die_rueckmeldung_verschiebt_die_tasten_am_zahlenfeld_nicht():
    """Neben dem Feld schöbe sie die Tasten unter dem Finger weg."""
    assert "flex-wrap: wrap" in _regel(".status-zeile:has(> .zahl-feld)")
    assert "flex-basis: 100%" in _regel(".zahl-feld + .rueckmeldung")


def test_langer_titel_weicht_dem_zahlenfeld_aus():
    """Neben dem Fragezeichen bricht ein langes Wort um, statt auf die Pfeiltasten zu ragen."""
    regel = _regel(".titel.mit-hilfe > span")
    assert "min-width: 0" in regel
    assert "overflow-wrap: anywhere" in regel


def test_kleine_ziele_sind_am_finger_44_pixel_gross():
    """Die Tippfläche wächst über das Zeichen hinaus; die sichtbare Größe bleibt."""
    assert "--hn-tippziel: 24px" in STIL
    assert "@media (pointer: coarse) { :host { --hn-tippziel: 44px; } }" in STIL
    for auswahl in (
        ".linie-weg::after",
        "button.automatik-feldtitel::before",
        ".schaubild .mischer::after",
        ".schaubild .pumpenflaeche",
    ):
        assert "var(--hn-tippziel)" in _regel(auswahl), auswahl


def test_der_feldtitel_nimmt_dem_eingabefeld_keinen_tipp_weg():
    """Am schmalen Handy rutscht das Feld unter den Titel; wo sich beide berühren, liegt es oben."""
    assert "z-index: 1" in _regel(".automatik-feldtext + *")
    assert "min-width: min-content" in _regel("\n  .automatik-feldtext")
    assert "flex-wrap: wrap" in _regel("\n  .automatik-feld")


def test_tippflaechen_stossen_nicht_aneinander():
    """Im Schaubild begrenzt die Zeichnung sie, im Verlauf der Abstand der Zeilen."""
    for auswahl in (".schaubild .mischer::after", ".schaubild .pumpenflaeche"):
        assert "calc(var(--hn-einheit) *" in _regel(auswahl), auswahl
    assert "@media (pointer: coarse) { .linienwahl { row-gap: 16px; } }" in STIL


def test_der_name_einer_statuszeile_bleibt_ganz():
    """Gekürzt wird nur der Wert; sein Tooltip und die Detailansicht nennen ihn ganz."""
    regel = _regel("\n  .status-zeile .titel")
    assert "text-overflow" not in regel and "nowrap" not in regel
    assert "min-width: min-content" in regel


def test_wortmarke_steht_mittig_und_passt_in_die_schmale_kachel():
    """Am Handy bleiben für Zeichen und Name nur rund 108 px; feste 17 px Schrift stießen an den Rand."""
    stil = (FRONTEND / "stil" / "darstellung.js").read_text(encoding="utf-8")
    kachel = re.search(r"\n  \.kopf-vorschau \{([^}]*)\}", stil).group(1)
    assert "justify-content: center" in kachel
    assert "container-type: inline-size" in kachel
    schmal = re.search(r"@container \(max-width: 135px\) \{\s*(.*?)\}", stil, re.DOTALL).group(1)
    assert ".wortmarke .marke" in schmal and ".wortmarke.farbig .marke" in schmal
    assert "--hn-schrift-14" in schmal


def test_fussleiste_im_fenster_darstellung_ist_ganz_zu_sehen():
    """Am Desktop rollt das Fenster ohne Innenabstand; mit `bottom: -22px` war „Schließen“ abgeschnitten."""
    stil = (FRONTEND / "stil" / "darstellung.js").read_text(encoding="utf-8")
    breit, schmal = stil.split("@container dv-platz (width < 868px)")
    regel = r"\.dialog\.mit-vorschau > \.d-inhalt > \.dialog-leiste \{ bottom: (-?\d+)(?:px)?; \}"
    assert re.search(regel, breit).group(1) == "0"
    assert re.search(regel, schmal).group(1) == "-22"
