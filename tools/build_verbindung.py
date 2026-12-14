"""Das Bild „So hängt es zusammen“ der README erzeugen, dunkel und hell, auf Deutsch und Englisch.

Eine Kette aus drei gleichen Knoten im Bau des Zeichens: Home Assistant, Bediengerät, Anlage.
Zeichen und Verlauf kommen aus `assets/zeichen.svg`, Grund und Schrift aus den Werten von
`tools/build_zeichen.py`, die helle Fassung aus `docs/assets/css/heatnexus.css`. Die Schrift
ist Manrope als Umriss, denn ein SVG im `<img>` lädt keine Schrift nach.

    python tools/build_verbindung.py

Voraussetzung sind fontTools, Playwright und Microsoft Edge; die Laufweite misst der Browser.
"""

from __future__ import annotations

from pathlib import Path
import re
import subprocess
import sys
import tempfile
import types

WURZEL = Path(__file__).resolve().parent.parent
MANROPE = WURZEL / "docs" / "assets" / "fonts" / "Manrope-latin.woff2"
ZEICHEN = re.search(
    r"<svg[^>]*>\n(.*)</svg>", (WURZEL / "assets" / "zeichen.svg").read_text(encoding="utf-8"), re.S
).group(1)
B, H, CY = 860, 214, 78

# Dunkel: build_zeichen.py (Grund, Scheine, Schrift). Hell: heatnexus.css [data-theme="hell"].
FARBEN = {
    "": dict(
        grund=("#1a2430", "#121a24", "#16202b"),
        glut=("247,120,50", 0.22),
        kalt=("59,180,242", 0.16),
        linie="rgba(255,255,255,0.05)",
        knoten="#141c26",
        haus="#eef2f6",
        name="#f2f5f8",
        zeile="#9fb0c0",
    ),
    "_hell": dict(
        grund=("#f4f6f9", "#eef1f5", "#f4f6f9"),
        glut=("229,83,61", 0.16),
        kalt=("75,163,227", 0.10),
        linie="rgba(20,28,39,0.06)",
        knoten="#f4f6f9",
        haus="#141c27",
        name="#141c27",
        zeile="#5f6b7b",
    ),
}
TEXTE = {
    "de": dict(
        stationen=(
            ("Home Assistant", "mit HeatNexus"),
            ("InfoWIN Touch · Plus", "Bediengerät"),
            ("Deine Anlage", "Kessel · Wärmepumpe · Module"),
        ),
        kante="im eigenen Netz",
        titel="So hängt HeatNexus an der Anlage",
        alt="Home Assistant mit HeatNexus spricht im eigenen Netz mit dem Bediengerät InfoWIN Touch oder "
        "InfoWIN Plus. Das Bediengerät führt Kessel, Wärmepumpe und Module.",
    ),
    "en": dict(
        stationen=(
            ("Home Assistant", "with HeatNexus"),
            ("InfoWIN Touch · Plus", "Control panel"),
            ("Your heating system", "Boiler · Heat pump · Modules"),
        ),
        kante="on your own network",
        titel="How HeatNexus connects to the heating system",
        alt="Home Assistant with HeatNexus talks to the InfoWIN Touch or InfoWIN Plus control panel on your own "
        "network. The control panel runs the boiler, heat pump and modules.",
    ),
}
# Name 800 mit -0,03em, Zeile 500 mit 0,01em wie im Banner; zwei Schriftmaße.
SCHRIFT = {"name": (800, -0.03, 24), "zeile": (500, 0.01, 16)}
# Maße des Zeichens im 32er Raster (assets/zeichen.svg); jeder Knoten ist 3 × so groß.
MASS, RING_R, RING_STRICH, HAUS_STRICH, PUNKT_R, PUNKT_RAND, PUNKT_OST = (
    3,
    13.76,
    0.95,
    1.2,
    1.55,
    0.8,
    13.52,
)
SPALTE = 280
ACHSEN = (B / 2 - SPALTE, B / 2, B / 2 + SPALTE)
SYMBOLE = {
    "geraet": '<rect x="2.5" y="4.5" width="19" height="15" rx="2"/><path d="M6.5 9.5h7M6.5 13.5h4"/>'
    '<circle cx="17" cy="14.2" r="1.4" fill="#3bb4f2" stroke="none"/>',
    "flamme": '<path d="M12.5 2c.6 3.2-1.8 4.4-3.2 6.6C8 10.6 7 12.5 7 14.5a5 5 0 0 0 10 0c0-2.4-1.4-4-2.4-6.2'
    '-.5 1-1 1.6-1.8 2 .5-2.6-.3-6-.3-8.3Z"/>',
}


def _brotli_ersatz() -> None:
    """Woff2 braucht brotli für fontTools; fehlt das Paket, entpackt Node."""
    try:
        import brotli  # noqa: F401
    except ImportError:
        skript = (
            "const c=[];process.stdin.on('data',d=>c.push(d)).on('end',()=>"
            "process.stdout.write(require('zlib').brotliDecompressSync(Buffer.concat(c))))"
        )

        def entpacken(daten: bytes) -> bytes:
            return subprocess.run(
                ["node", "-e", skript], input=daten, capture_output=True, check=True
            ).stdout

        sys.modules["brotli"] = types.SimpleNamespace(decompress=entpacken, __version__="node")


class Schrift:
    """Setzt Text als Manrope-Umriss; die Laufweite je Zeichen misst der Browser."""

    MESSEN = """([t, w, ls]) => { const s = document.createElement('span');
      s.style.cssText = `font:${w} 1000px M;letter-spacing:${ls}em;white-space:pre;position:absolute;font-variant-ligatures:none`;
      s.textContent = t; document.body.appendChild(s); const r = document.createRange(), n = s.firstChild, xs = [];
      for (let i = 0; i < t.length; i++) { r.setStart(n, i); r.setEnd(n, i + 1); xs.push(r.getBoundingClientRect().left / 1000); }
      const b = s.getBoundingClientRect().width / 1000 - ls; s.remove(); return [xs, b]; }"""

    def __init__(self) -> None:
        """Lädt Manrope in fontTools und in einen kopflosen Edge zum Messen."""
        _brotli_ersatz()
        from fontTools.ttLib import TTFont
        from playwright.sync_api import sync_playwright

        self.font = TTFont(MANROPE)
        self.upm, self.cmap = self.font["head"].unitsPerEm, self.font.getBestCmap()
        self.pfade: dict[str, str] = {}
        self.benutzt: set[str] = set()
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch(channel="msedge", headless=True)
        self.tmp = tempfile.TemporaryDirectory()
        seite = Path(self.tmp.name) / "s.html"
        seite.write_text(
            f'<style>@font-face{{font-family:M;src:url("{MANROPE.as_uri()}");'
            "font-weight:200 800}</style><body>",
            encoding="utf-8",
        )
        self.seite = self.browser.new_page()
        self.seite.goto(seite.as_uri())
        for gewicht in (500, 800):
            if not self.seite.evaluate(
                f"document.fonts.load('{gewicht} 100px M').then(f => f.length)"
            ):
                raise SystemExit(f"Manrope lädt nicht: {MANROPE}")

    def _glyphe(self, zeichen: str, gewicht: int) -> str:
        from fontTools.pens.svgPathPen import SVGPathPen

        kennung = f"m{gewicht}-{ord(zeichen):x}"
        if kennung not in self.pfade:
            satz = self.font.getGlyphSet(location={"wght": gewicht})
            stift = SVGPathPen(satz, ntos=lambda v: str(round(v)))
            satz[self.cmap[ord(zeichen)]].draw(stift)
            self.pfade[kennung] = stift.getCommands()
        self.benutzt.add(kennung)
        return kennung

    def mittig(self, x: float, y: float, text: str, stil: str, farbe: str) -> str:
        """Text mittig über x als Umriss, Grundlinie bei y."""
        gewicht, sperrung, groesse = SCHRIFT[stil]
        xs, breite = self.seite.evaluate(self.MESSEN, [text, gewicht, sperrung])
        x0, s = x - breite * groesse / 2, groesse / self.upm
        teile = "".join(
            f'<use href="#{self._glyphe(c, gewicht)}" x="{ex * self.upm:.0f}"/>'
            for c, ex in zip(text, xs, strict=True)
            if c != " "
        )
        return f'<g transform="translate({x0:.2f} {y:.2f}) scale({s:.5f} -{s:.5f})" fill="{farbe}">{teile}</g>'

    def defs(self) -> str:
        """Die seit dem letzten Aufruf benutzten Glyphen als `<path>` für `<defs>`."""
        aus = "".join(f'<path id="{k}" d="{self.pfade[k]}"/>' for k in sorted(self.benutzt))
        self.benutzt = set()
        return aus

    def schliessen(self) -> None:
        """Beendet Browser und Playwright."""
        self.browser.close()
        self.pw.stop()
        self.tmp.cleanup()


def grund(f: dict) -> tuple[str, str]:
    """Navy-Verlauf, kühler Schein oben links, warmer unten rechts, flache Bögen unter dem Bild."""
    a, m, z = f["grund"]
    defs = (
        f'<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{a}"/>'
        f'<stop offset=".55" stop-color="{m}"/><stop offset="1" stop-color="{z}"/></linearGradient>'
        f'<clipPath id="c"><rect width="{B}" height="{H}" rx="16"/></clipPath>'
        '<linearGradient id="glut" gradientUnits="userSpaceOnUse" x1="0" y1="3" x2="0" y2="19.5">'
        '<stop offset="0" stop-color="#f7a83b"/><stop offset="1" stop-color="#ef5530"/></linearGradient>'
    )
    bild = f'<g clip-path="url(#c)"><rect width="{B}" height="{H}" fill="url(#g)"/>'
    for kennung, rolle, cx, cy, aus in (
        ("k", "kalt", 0.18 * B, 0, ".72"),
        ("w", "glut", 0.82 * B, H, ".7"),
    ):
        farbe, deckung = f[rolle]
        defs += (
            f'<radialGradient id="{kennung}" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="1" '
            f'gradientTransform="translate({cx:.0f} {cy:.0f}) scale({0.42 * B:.0f} {1.1 * H:.0f})">'
            f'<stop offset="0" stop-color="rgb({farbe})" stop-opacity="{deckung}"/>'
            f'<stop offset="{aus}" stop-color="rgb({farbe})" stop-opacity="0"/></radialGradient>'
        )
        bild += f'<rect width="{B}" height="{H}" fill="url(#{kennung})"/>'
    boegen = "".join(
        f'<circle cx="{B / 2:.0f}" cy="{H + 5 * SPALTE}" r="{5 * SPALTE + i * H / 4:.0f}"/>'
        for i in range(5)
    )
    return defs, bild + f'<g fill="none" stroke="{f["linie"]}">{boegen}</g></g>'


def verlauf(xa: float, xw: float, xo: float, xb: float) -> str:
    """Der obere Ring des Zeichens gespiegelt: Blau im Netz bis xw, Wechsel bis xo, warm bis zur Anlage."""
    oben = re.search(r'id="zeichen-oben".*?</linearGradient>', ZEICHEN, re.S).group(0)
    orange, rot, rose, blau = re.findall(r'stop-color="(#\w+)"', oben)
    stufen = ((xa, blau), (xw, blau), ((xw + xo) / 2, rose), (xo, rot), (xb, orange))
    return (
        f'<linearGradient id="l" gradientUnits="userSpaceOnUse" x1="{xa:.1f}" y1="0" x2="{xb:.1f}" y2="0">'
        + "".join(
            f'<stop offset="{(x - xa) / (xb - xa):.3f}" stop-color="{c}"/>' for x, c in stufen
        )
        + "</linearGradient>"
    )


def knoten(f: dict, x: float, symbol: str | None) -> str:
    """Ein Knoten im Bau des Zeichens; links das Zeichen selbst, sonst Ring mit Symbol und zwei Punkten."""
    e, ost = MASS, PUNKT_OST * MASS
    if symbol is None:
        s = 32 * e / 32
        teil = ZEICHEN.replace("zeichen-", "hz-").replace('class="knoten"', f'fill="{f["knoten"]}"')
        return f'<g transform="translate({x - 16 * s:.2f} {CY - 16 * s:.2f}) scale({s:.4f})" color="{f["haus"]}">{teil}</g>'
    kante, s = 20 * e, 20 * e / 24
    farbe = "url(#glut)" if symbol == "flamme" else f["haus"]
    teile = [
        f'<circle cx="{x:.0f}" cy="{CY}" r="{RING_R * e:.2f}" fill="none" stroke="url(#l)" stroke-width="{RING_STRICH * e:.2f}"/>',
        f'<g transform="translate({x - kante / 2:.2f} {CY - kante / 2:.2f}) scale({s:.4f})" fill="none" stroke="{farbe}" '
        f'stroke-width="{HAUS_STRICH * e / s:.2f}" stroke-linecap="round" stroke-linejoin="round">{SYMBOLE[symbol]}</g>',
    ]
    teile += [
        f'<circle cx="{px:.2f}" cy="{CY}" r="{PUNKT_R * e:.2f}" fill="{f["knoten"]}" stroke="url(#l)" '
        f'stroke-width="{PUNKT_RAND * e:.2f}"/>'
        for px in (x - ost, x + ost)
    ]
    return "".join(teile)


def bild(f: dict, t: dict, schrift: Schrift) -> str:
    x1, x2, x3 = ACHSEN
    ost, r = PUNKT_OST * MASS, RING_R * MASS
    defs, teile = grund(f)
    defs += verlauf(x1 + ost, x2 - r, x2 + r, x3 + r)
    teile += (
        f'<path d="M{x1 + ost:.1f} {CY}H{x2 - ost:.1f}M{x2 + ost:.1f} {CY}H{x3 - ost:.1f}" stroke="url(#l)" '
        f'stroke-width="{RING_STRICH * MASS:.2f}" fill="none"/>'
    )
    teile += "".join(
        knoten(f, x, s) for x, s in zip(ACHSEN, (None, "geraet", "flamme"), strict=True)
    )
    y = CY + 16 * MASS + 34
    for x, (name, zeile) in zip(ACHSEN, t["stationen"], strict=True):
        teile += schrift.mittig(x, y, name, "name", f["name"]) + schrift.mittig(
            x, y + 24, zeile, "zeile", f["zeile"]
        )
    teile += schrift.mittig((x1 + x2) / 2, CY - 13, t["kante"], "zeile", f["zeile"])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {B} {H}" width="{B}" height="{H}" role="img" '
        f'aria-labelledby="t d">\n<title id="t">{t["titel"]}</title>\n<desc id="d">{t["alt"]}</desc>\n'
        f"<defs>{defs}{schrift.defs()}</defs>\n{teile}\n</svg>\n"
    ).replace("><", ">\n<")


def main() -> None:
    schrift = Schrift()
    try:
        for sprache, t in TEXTE.items():
            for endung, f in FARBEN.items():
                name = "verbindung" + ("" if sprache == "de" else f"_{sprache}") + endung
                ziel = WURZEL / "assets" / f"{name}.svg"
                ziel.write_text(bild(f, t, schrift), encoding="utf-8", newline="\n")
                print(
                    f"geschrieben: {ziel.relative_to(WURZEL)} ({ziel.stat().st_size / 1024:.0f} kB)"
                )
    finally:
        schrift.schliessen()


if __name__ == "__main__":
    main()
