---
titel: Windhager-Heizungen in Home Assistant
beschreibung: HeatNexus zeigt und steuert Windhager-Heizungen in Home Assistant.
start: true
---
{::nomarkdown}
<section class="held"><div class="huelle"><h1>HeatNexus</h1><p>Windhager-Heizungen in Home&nbsp;Assistant</p><div class="tasten"><a class="taste voll" href="#installation">Installieren</a><a class="weg" href="#anlagen">Unterstützte Anlagen</a></div></div><div class="schaubild">{% include bild.html name="schaubild-film" stand="schaubild-stand" schmal="schaubild-film-schmal" schmalstand="schaubild-stand-schmal" breite=1200 hoehe=472 alt="Schaubild einer Anlage mit PuroWIN, Puffer, Heizkreis, Warmwasser und Zirkulation samt Temperaturen" %}</div>
</section>
<div class="huelle kacheln">
<section class="k" id="funktionen">
<h2>Mobil und am PC</h2>
<div class="trio">
<div class="ger pc">{% include bild.html name="uebersicht-computer" breite=1280 hoehe=800 alt="Übersicht am PC" %}</div>
<div class="ger tab">{% include bild.html name="automatik-tablet" breite=820 hoehe=1180 alt="Automatik am Tablet" %}</div>
<div class="ger hdy">{% include bild.html name="steuerung-handy" breite=390 hoehe=844 alt="Steuerung am Handy" %}</div></div>
</section>
<section class="k k4 breit">
<h2>Automatik</h2><p>Senkt die Heizung ab, wenn die Sonne scheint.</p>
<div class="tag"><svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><defs>
<linearGradient id="sonne" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--sonne2)"/><stop offset="1" style="stop-color:var(--sonne)"/></linearGradient></defs><path d="M0.00 100.00C2.08 100.00 4.17 100.00 6.25 100.00C8.33 99.58 10.42 100.00 12.50 97.50C14.58 94.38 16.67 88.12 18.75 81.25C20.83 74.38 22.92 64.58 25.00 56.25C27.08 47.92 29.17 38.54 31.25 31.25C33.33 23.96 35.42 17.29 37.50 12.50C39.58 7.71 41.67 4.58 43.75 2.50C45.83 0.42 47.92 -0.83 50.00 0.00C52.08 0.83 54.17 3.33 56.25 7.50C58.33 11.67 60.42 17.92 62.50 25.00C64.58 32.08 66.67 41.25 68.75 50.00C70.83 58.75 72.92 69.79 75.00 77.50C77.08 85.21 79.17 92.50 81.25 96.25C83.33 100.00 85.42 99.38 87.50 100.00C89.58 100.00 91.67 100.00 93.75 100.00C95.83 100.00 97.92 100.00 100.00 100.00L100 100L0 100Z" fill="url(#sonne)"/></svg><p><strong>68&nbsp;%</strong>Sonne heute</p></div>
<div class="band"><i style="width:12.50%"></i><b style="width:59.69%">Absenkung auf 19,5&nbsp;°C</b><i style="flex:1"><span>Heizprogramm</span></i></div>
<div class="zeiten"><span style="left:12.50%">7:00</span><span style="left:72.19%">16:33</span></div>
</section>
<section class="k k2">
<h2>Wartung</h2>
<div class="pan">{% include bild.html name="pflege" breite=352 hoehe=410 alt="Pflege mit Tagen bis Asche, Hauptreinigung und Wartung" %}</div>
</section>
<section class="k" id="stoerungen">
<h2>Störungen</h2><p>Im Klartext mit Abhilfe, auf Wunsch auch als Nachricht aufs Handy.</p>
<div class="stoer">
<div class="jetzt"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2 1 21h22L12 2m0 4 7.5 13h-15L12 6m-1 4v4h2v-4h-2m0 6v2h2v-2h-2"/></svg><div><h3>Ascheaustragung blockiert</h3><small>PuroWIN · Fehler 209 · heute, 13:20</small><p><b>Abhilfe</b>Aschebox entleeren.</p></div></div>
<div class="frueher"><h3>Meldungsliste</h3>
<ul>
<li><b>Deckel Vorratsbehälter offen</b><small>PuroWIN · Fehler 241</small><time>3.12.</time></li>
<li><b>Außentemperaturfühler defekt</b><small>Erdgeschoss · Fehler 302</small><time>18.11.</time></li>
<li><b>Zuführung saugt keinen Brennstoff an</b><small>PuroWIN · Fehler 238</small><time>2.11.</time></li></ul></div></div>
</section>
<section class="k k2">
<h2>Weitere Funktionen</h2>
<ul class="liste">
<li><a href="OBERFLAECHE#steuerung">Warmwasser</a></li>
<li><a href="OBERFLAECHE#lager">Brennstoffvorrat</a></li>
<li><a href="AUTOMATIK#adaptive-heizkurve">Heizkurve</a></li>
<li><a href="EINRICHTUNG#ablauf">Mehrere Gebäude</a></li>
<li><a href="VORLAGEN">Automationen</a></li></ul>
</section>
<section class="k k4 breit">
<h2>Zeitprogramme</h2><p>Schaltzeiten lesen und ändern.</p>
<div class="pan quer">{% include bild.html name="zeitprogramm" schmal="zeitprogramm-schmal" breite=582 hoehe=285 alt="Zeitprogramm des Heizkreises Erdgeschoss" %}</div>
</section>
<section class="k anlagen" id="anlagen">
<h2>Unterstützte Anlagen</h2><p>Nötig ist ein InfoWIN Touch oder InfoWIN Plus mit Netzwerkanschluss.</p>{% include kessel.html %}<a class="weg" href="ANLAGEN">Alle Baureihen</a>
</section>
<section class="k" id="installation">
<h2>Installation</h2>
<ol class="schritte">
<li><b><a href="https://my.home-assistant.io/redirect/hacs_repository/?owner=xIceTea&amp;repository=HeatNexus&amp;category=integration">HeatNexus im Marketplace herunterladen</a></b><span>Bis Home Assistant 2026.10 in HACS herunterladen und danach neu starten.</span></li>
<li><b>Integration HeatNexus hinzufügen</b><span>Unter Einstellungen, Geräte &amp; Dienste</span></li>
<li><b>Adresse und Passwort der Steuerung eingeben</b><span>Ab Werk lautet das Passwort 123.</span></li></ol><a class="weg" href="EINRICHTUNG">Zur Anleitung</a>
</section>
</div>
{:/nomarkdown}
