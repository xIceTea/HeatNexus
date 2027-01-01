---
titel: Windhager-Heizungen in Home Assistant
beschreibung: HeatNexus liest die Anlage lokal aus, ohne Cloud und ohne Konto — mit Oberfläche, Dashboard, Anlagenschaubild und Zeitprogrammen.
---

{% assign anleitung = '/ANLEITUNG' | relative_url %}
{% assign hacs = 'https://my.home-assistant.io/redirect/hacs_repository/?owner=xIceTea&amp;repository=HeatNexus&amp;category=integration' %}

<section class="buehne" markdown="0">
  <div class="huelle">
    <h1>Die ganze Heizung.<br>Auf einen Blick.</h1>
    <p class="unter">HeatNexus bringt deine Windhager-Anlage lokal in Home Assistant. Ohne Cloud, ohne Konto.</p>
    <div class="tasten">
      <a class="taste voll" href="{{ hacs }}">Im Marketplace öffnen</a>
      <a class="taste leer" href="#anlagen">Passt das zu meiner Anlage?</a>
    </div>
  </div>

  <svg class="ring" viewBox="-110 0 740 540" role="img" aria-label="Kessel, Puffer, Heizkreis und Warmwasser auf einem Ring um Home Assistant, mit Beispielwerten">
    <defs>
      <linearGradient id="ring-verlauf" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="#f28a3a"/><stop offset=".45" stop-color="#e5533d"/><stop offset="1" stop-color="#4ba3e3"/>
      </linearGradient>
    </defs>
    <circle cx="260" cy="270" r="190" fill="none" stroke="url(#ring-verlauf)" stroke-width="10"/>
    <circle class="fluss" cx="260" cy="270" r="190" fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" opacity=".5"/>
    <!-- zeichen:anfang -->
    <defs><linearGradient id="ring-glut" gradientUnits="userSpaceOnUse" x1="0" y1="15.1" x2="0" y2="22.57"><stop offset="0" stop-color="#f7a83b"/><stop offset="1" stop-color="#ef5530"/></linearGradient></defs>
    <g transform="translate(260 270) scale(10) translate(-16 -16.6)" fill="none" stroke-linecap="round" stroke-linejoin="round">
      <g id="ring-haus" fill="none" stroke-width="1.2">
<path class="haus" d="M7.18 14.28L16.0 6.65L24.74 14.41"/>
<path class="haus" d="M7.87 14.28V22.57Q7.87 24.37 9.67 24.37H22.41Q24.21 24.37 24.21 22.57V16.0"/>
</g>
      <g id="ring-heizkoerper" stroke-width="1.6">
<path d="M11.83 15.96V21.76M14.65 15.96V21.76M17.43 15.96V21.76" stroke="url(#ring-glut)"/>
<path d="M20.25 17.18V21.76" stroke="#3bb4f2"/>
<circle cx="20.25" cy="14.57" r="0.98" fill="#3bb4f2" stroke="none"/>
</g>
    </g>
    <!-- zeichen:ende -->
    <g font-size="19">
      <circle class="knoten" cx="260" cy="80" r="15" stroke="#f0703a" stroke-width="6"/>
      <text class="name" x="260" y="28" text-anchor="middle">Kessel</text>
      <text class="wert" x="260" y="50" text-anchor="middle">Modulation, 82 %</text>
      <circle class="knoten" cx="450" cy="270" r="15" stroke="#9b6c9a" stroke-width="6"/>
      <text class="name" x="478" y="264">Puffer</text>
      <text class="wert" x="478" y="288">71 / 48 °C</text>
      <circle class="knoten" cx="260" cy="460" r="15" stroke="#4ba3e3" stroke-width="6"/>
      <text class="name" x="260" y="506" text-anchor="middle">Heizkreis</text>
      <text class="wert" x="260" y="528" text-anchor="middle">Vorlauf 38,5 °C</text>
      <circle class="knoten" cx="70" cy="270" r="15" stroke="#f2a03a" stroke-width="6"/>
      <text class="name" x="42" y="264" text-anchor="end">Warmwasser</text>
      <text class="wert" x="42" y="288" text-anchor="end">52 °C</text>
    </g>
  </svg>
</section>

<section class="leiste" aria-label="Kurz gesagt" markdown="0">
  <div class="huelle">
    <div><b>Lokal</b><span>Nur im eigenen Netz, ohne Cloud</span></div>
    <div><b>Selbst erkannt</b><span>Keine Entitäts-IDs von Hand</span></div>
    <div><b>Dashboard</b><span>Baut sich aus der Anlage</span></div>
    <div><b>Frei</b><span>GPL-3.0, keine Fremdbibliothek</span></div>
  </div>
</section>

<section class="oberflaeche" id="oberflaeche" markdown="0">
  <div class="huelle">
    <div class="abschnitt-kopf">
      <h2 class="titel">Eine eigene Seite<br>in Home Assistant.</h2>
      <p>Schaubild, Kennwerte, Heizkreise, Warmwasser, Wartung, Verlauf, Zeitprogramme, Auswertung und die Menüansicht des Bediengeräts liegen an einem Ort in der Seitenleiste.</p>
    </div>
    <figure class="schirm">
      <img src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/panel_rundgang.gif?v=4"
           alt="Rundgang durch die Oberfläche: Übersicht, Störung, Steuerung, Wartung, Zeitprogramme" loading="lazy">
    </figure>
  </div>
</section>

<section class="kacheln" id="funktionen" markdown="0">
  <div class="huelle">
    <div class="abschnitt-kopf">
      <h2 class="titel">Alles, was die<br>Anlage meldet.</h2>
      <p>Die Steuerung liefert Namen, Einheiten, Wertebereiche und Auswahllisten selbst. HeatNexus übernimmt sie, wie sie kommen.</p>
    </div>

    <div class="raster">
      <a class="k k-gross" href="{{ anleitung }}#karte">
        <h3>Das Schaubild zeigt die echte Anlage.</h3>
        <p>Pumpen drehen sich, solange sie fördern. Der Puffer färbt sich nach seinen Fühlern. Als Karte steht es auch in eigenen Dashboards.</p>
        <div class="bild">
          <img class="nur-dunkel" src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_animation.gif?v=3"
               alt="Anlagenschaubild in Bewegung: der Kessel startet, der Puffer lädt, Heizkreis und Warmwasser werden warm" loading="lazy">
          <img class="nur-hell" src="https://raw.githubusercontent.com/xIceTea/HeatNexus/main/assets/anlagenschema_animation_hell.gif?v=3"
               alt="Anlagenschaubild in Bewegung: der Kessel startet, der Puffer lädt, Heizkreis und Warmwasser werden warm" loading="lazy">
        </div>
      </a>
      <a class="k k-hoch insel" href="{{ anleitung }}#fehlersuche">
        <h3>Störungen im Klartext.</h3>
        <p>Code, Art und Handlungsempfehlung statt einer Zahl, dazu die Meldungsliste des Bediengeräts.</p>
        <div class="meldung" aria-label="Beispiel einer Störungsmeldung">
          <div class="meldung-kopf"><span>Kessel</span><span>06:42</span></div>
          <div class="meldung-titel">Brennraumtemperatur zu gering</div>
          <div class="meldung-rat">Brennraum und Brennraumfühler prüfen.</div>
          <span class="meldung-code">Alarm AL130</span>
        </div>
      </a>
      <a class="k k-halb" href="{{ anleitung }}#oberflaeche">
        <h3>Zeitprogramme als Wochenraster.</h3>
        <p>Heizung, Warmwasser und Zirkulation lesen und schreiben, so wie die Anlage sie führt.</p>
        <div class="woche" aria-hidden="true">
          <b>Mo</b><i></i><i></i><i></i><i></i><i></i><i></i><i class="an"></i><i class="an"></i><i class="an"></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i></i><i></i>
          <b>Sa</b><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i class="an"></i><i></i><i></i>
        </div>
      </a>
      <a class="k k-halb" href="{{ anleitung }}#automatik">
        <h3>Automatik je Heizkreis.</h3>
        <p>Sie lernt das Haus, senkt an sonnigen Tagen ab und legt an milden Tagen eine Heizpause ein. Die adaptive Heizkurve folgt den Raumthermostaten. Sie beginnt im Beobachtungsmodus.</p>
        <div class="pause" aria-hidden="true">
          <i style="height:80%"></i><i style="height:72%"></i><i style="height:55%"></i><i class="ab" style="height:22%"></i><i class="ab" style="height:18%"></i><i style="height:48%"></i><i style="height:66%"></i>
        </div>
      </a>
      <a class="k k-drittel" href="{{ anleitung }}#einrichtung">
        <h3>Drei Sprachen.</h3>
        <p>Oberfläche, Dashboard, Schaubild und Störungstexte.</p>
        <div class="sprachen" aria-label="Deutsch, Englisch, Niederländisch"><span>DE</span><span>EN</span><span>NL</span></div>
      </a>
      <a class="k k-drittel" href="{{ anleitung }}#oberflaeche">
        <h3>Fünf Farbsätze, hell und dunkel.</h3>
        <p>Vor- und Rücklauf bleiben in jedem Satz rot und blau.</p>
        <div class="farben" aria-label="HeatNexus, Terrakotta, Petrol, Pflaume und Windhager-Stil, je dunkel und hell">
          <i style="--a:#1e232b;--b:#5b8def" title="HeatNexus dunkel"></i>
          <i style="--a:#f4f5f7;--b:#2e6de0" title="HeatNexus hell"></i>
          <i style="--a:#242220;--b:#d98e46" title="Terrakotta dunkel"></i>
          <i style="--a:#f7f3ef;--b:#a85a24" title="Terrakotta hell"></i>
          <i style="--a:#192226;--b:#3fa89a" title="Petrol dunkel"></i>
          <i style="--a:#f1f6f5;--b:#1f7a6e" title="Petrol hell"></i>
          <i style="--a:#211b2a;--b:#a878e0" title="Pflaume dunkel"></i>
          <i style="--a:#f6f3f8;--b:#7b4bb0" title="Pflaume hell"></i>
          <i style="--a:#283035;--b:#f86a74" title="Windhager-Stil dunkel"></i>
          <i style="--a:#f2f2f2;--b:#c20012" title="Windhager-Stil hell"></i>
        </div>
      </a>
      <a class="k k-drittel insel" href="{{ anleitung }}#einrichtung">
        <h3>Mehrere Gebäude.</h3>
        <p>Mehrere Steuerungen in einem Eintrag, jede mit eigenem Namen.</p>
        <div class="gebaeude" aria-hidden="true"><span>Haupthaus</span><span>Werkstatt</span></div>
      </a>
      <a class="k k-drittel" href="{{ anleitung }}#auswertung">
        <h3>Pflege, Abgas und Brennstoff.</h3>
        <p>Die Auswertung zeigt fällige Pflege, wärmeres Abgas seit der Reinigung und wie lange der Brennstoff reicht. Eingetragene Lieferungen ergeben die Kosten je Jahr.</p>
      </a>
      <a class="k k-drittel" href="{{ anleitung }}#einrichtung">
        <h3>Eigene Wärmequellen.</h3>
        <p>Solaranlage, Heizstab, Fernwärme oder Ofen hängen nicht an der Steuerung. Angelegt erscheinen sie im Schaubild und melden, wann sie liefern.</p>
      </a>
      <a class="k k-drittel" href="{{ anleitung }}#vorlagen">
        <h3>Fertige Vorlagen.</h3>
        <p>Blueprints für Störungsmeldung, Wartungserinnerung und Vorratswarnung, einzeln abwählbar.</p>
      </a>
    </div>
  </div>
</section>

<section class="anlagen" id="anlagen" markdown="0">
  <div class="huelle">
    <div class="abschnitt-kopf">
      <h2 class="titel">Passt das zu<br>meiner Anlage?</h2>
      <p>Nötig sind ein <strong>InfoWIN Touch</strong> oder <strong>InfoWIN Plus</strong> mit Netzwerkanschluss und das Passwort der Steuerung, ab Werk <code>123</code>. Öffne <code>http://&lt;IP der Anlage&gt;</code> im Browser. Erscheint die Weboberfläche, passt es. Am Touch zählt HeatNexus die Abfragen und sagt im Schongang vorher, wann ein Neustart des Touch fällig wird.</p>
    </div>

    <svg class="symbolvorrat" width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false">
      <symbol id="sym-flamme" viewBox="0 0 24 24"><path d="M12.5 2c.6 3.2-1.8 4.4-3.2 6.6C8 10.6 7 12.5 7 14.5a5 5 0 0 0 10 0c0-2.4-1.4-4-2.4-6.2-.5 1-1 1.6-1.8 2 .5-2.6-.3-6-.3-8.3Z"/></symbol>
      <symbol id="sym-scheit" viewBox="0 0 24 24"><path d="M8 4.5h9a3.5 3.5 0 0 1 0 7H8a3.5 3.5 0 0 1 0-7Z"/><path d="M8 12.5h9a3.5 3.5 0 0 1 0 7H8a3.5 3.5 0 0 1 0-7Z"/></symbol>
      <symbol id="sym-waermepumpe" viewBox="0 0 24 24"><rect x="2.5" y="4.5" width="19" height="15" rx="2"/><circle cx="12" cy="12" r="4.6"/><path d="M12 12 9.2 8.4M12 12l4.5 1.1M12 12l-1.9 4.3"/></symbol>
    </svg>

    <div class="zug">
      <div class="serie"><svg><use href="#sym-flamme"/></svg><h3>PuroWIN</h3><p>Hackgut, wahlweise Pellets</p><span class="stand geprueft">Unterstützt</span></div>
      <div class="serie"><svg><use href="#sym-flamme"/></svg><h3>BioWIN</h3><p>Pellets, auch BioWIN 2</p><span class="stand geprueft">Unterstützt</span></div>
      <div class="serie"><svg><use href="#sym-scheit"/></svg><h3>LogWIN</h3><p>Scheitholz</p><span class="stand geprueft">Unterstützt</span></div>
      <div class="serie"><svg><use href="#sym-scheit"/></svg><h3>DuoWIN</h3><p>Pellets und Scheitholz</p><span class="stand geprueft">Unterstützt</span></div>
      <div class="serie"><svg><use href="#sym-waermepumpe"/></svg><h3>AeroWIN</h3><p>Wärmepumpe</p><span class="stand geprueft">Unterstützt</span></div>
    </div>

    <details class="alle">
      <summary>Alle Baureihen und Module</summary>
      <div class="alle-innen">
        <div>
          <h4>Wärmeerzeuger</h4>
          <table class="tabelle">
            <thead><tr><th>Baureihe</th><th>Brennstoff</th><th>Stand</th></tr></thead>
            <tbody>
              <tr><td>PuroWIN</td><td>Hackgut, wahlweise Pellets</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>BioWIN, BioWIN 2, BioWIN 2 Deluxe</td><td>Pellets</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>LogWIN Klassik und Premium</td><td>Scheitholz</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>DuoWIN</td><td>Pellets und Scheitholz</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>AeroWIN, AeroWIN DELUXE</td><td>Strom</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>BioWIN Alpha</td><td>Pellets</td><td><span class="stand offen">Vorbereitet</span></td></tr>
              <tr><td>FireWIN, VarioWIN, BioWIN XL</td><td>Pellets</td><td><span class="stand offen">Vorbereitet</span></td></tr>
              <tr><td>SilvaWIN</td><td>Scheitholz</td><td><span class="stand offen">Vorbereitet</span></td></tr>
<tr><td>Andere Wärmepumpen</td><td>Strom</td><td><span class="stand offen">Vorbereitet</span></td></tr>
              <tr><td>MultiWIN</td><td>Gas</td><td><span class="stand offen">Vorbereitet</span></td></tr>
              <tr><td>Andere Gas- und Ölkessel, Brennwerttherme</td><td>Gas, Öl</td><td><span class="stand offen">Vorbereitet</span></td></tr>
              <tr><td>E-Heizung, Automatik- und Zusatzkessel</td><td>—</td><td><span class="stand offen">Vorbereitet</span></td></tr>
            </tbody>
          </table>
        </div>
        <div>
          <h4>Bediengeräte, Module und Kreise</h4>
          <table class="tabelle">
            <thead><tr><th>Anlagenteil</th><th>Stand</th></tr></thead>
            <tbody>
              <tr><td>InfoWIN Touch</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
<tr><td>InfoWIN Plus</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
<tr><td>UML / UMLZ Heizkreismodul</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>B-PLMi Pufferlademodul</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>ZSP Pumpen- und Relaismodul</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>Infinity PLUS Wall</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>Infinity PLUS</td><td><span class="stand offen">Vorbereitet</span></td></tr>
              <tr><td>Pufferspeicher am Kessel</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>Hybridmanager der BioWIN Hybrid</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>Umschaltung</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
              <tr><td>Solar, Kaskade, weitere Puffer</td><td><span class="stand offen">Vorbereitet</span></td></tr>
            </tbody>
          </table>
        </div>
      </div>
      <p class="nachsatz">
        „Unterstützt“ heißt: an echten Anlagen geprüft, mit vollständigem Abzug oder Diagnose-Export. Das gilt für die
Baureihe, nicht für jede Ausführung einzeln.
„Vorbereitet“ heißt: Das Gerät steht mit Namen, Einheiten und Auswahlwerten in der
mitgelieferten Datenbank und wird erkannt, geprüft ist es noch an keiner Anlage.
</p>
      <p class="nachsatz">
        Nicht auslesbar sind Geräte ohne InfoWIN: AeroWIN Evolution, AeroWIN XP EDEL, FreshWIN, der
        Solarregler der SolarWIN und die REG-Standardregelung. Die BioWIN Ultegra braucht ein
        InfoWIN Touch.
      </p>
    </details>

    <p class="nachsatz">
      Auch andere Geräte an einem InfoWIN werden erkannt: HeatNexus nimmt jeden Datenpunkt mit, den
      die Steuerung führt. Unsicher? Schreib in den
      <a href="https://github.com/xIceTea/HeatNexus/discussions">Diskussionen</a>, welches Gerät
      du hast. Ein Sondenwerkzeug liest die Anlage aus, ohne etwas zu verändern.
    </p>
    <p class="nachsatz">
      Dein Bediengerät hat keinen Netzwerkanschluss? Für ältere Kessel entsteht die
      <a href="{{ '/lon-bridge/anleitung' | relative_url }}">LON-Bridge</a>. Sie ist noch an keiner Heizung erprobt.
    </p>
  </div>
</section>

<section class="ende" id="installation" markdown="0">
  <div class="huelle">
    <div>
      <h2 class="titel">In vier Schritten eingerichtet.</h2>
      <a class="taste voll" href="{{ hacs }}">Im Marketplace öffnen</a>
    </div>
    <div>
      <ol class="schritte">
        <li><span><b>Marketplace öffnen</b>Unter Einstellungen, Marketplace nach HeatNexus suchen. Bis Home Assistant 2026.10 heißt der Katalog HACS.</span></li>
        <li><span><b>Herunterladen</b>Herunterladen. Mit HACS danach Home Assistant neu starten.</span></li>
        <li><span><b>Einrichten</b>Unter Einstellungen, Geräte &amp; Dienste die Integration HeatNexus hinzufügen. Gebraucht werden die Adresse der Steuerung als IP oder Hostname, bei Bedarf mit Port, und das Passwort, ab Werk <code>123</code>. Ist es geändert, hilft die Anleitung unter „<a href="{{ anleitung }}#passwort-herausfinden">Passwort herausfinden</a>“.</span></li>
        <li><span><b>Warten</b>Der erste Durchlauf liest die ganze Anlage ein. Danach stehen Geräte und Oberfläche bereit. Das Dashboard „Heizung“ lässt sich in den Einstellungen einschalten.</span></li>
      </ol>
      <p class="nachsatz">
        Ohne Marketplace oder HACS: Den Ordner <code>custom_components/heatnexus/</code> aus dem
        <a href="https://github.com/xIceTea/HeatNexus/releases/latest">Release</a> in den
        Konfigurationsordner kopieren und neu starten.
      </p>
    </div>
  </div>
</section>

<section class="weiter" id="weiterlesen" markdown="0">
  <div class="huelle">
    <div class="abschnitt-kopf">
      <h2 class="titel">Die Anleitung.</h2>
      <p>Von der Einrichtung bis zum Aufbau, durchgehend auf einer Seite.</p>
    </div>
    <div class="weiter-gruppen">
      <div>
        <h3>Einstieg</h3>
        <a href="{{ anleitung }}#einrichtung">Einrichtung<span>Bedienebenen, Abruf, InfoWIN Touch</span></a>
        <a href="{{ anleitung }}#fehlersuche">Fehlersuche<span>Wiederkehrende Fälle, nach Symptom sortiert</span></a>
      </div>
      <div>
        <h3>Bedienung</h3>
        <a href="{{ anleitung }}#oberflaeche">Die Oberfläche<span>Jeder Reiter und was er zeigt</span></a>
        <a href="{{ anleitung }}#karte">Schaubild als Karte<span>Einrichtung und Einstellungen</span></a>
        <a href="{{ anleitung }}#automatik">Automatik<span>Wie sie entscheidet</span></a>
        <a href="{{ anleitung }}#vorlagen">Vorlagen und Aktionen<span>Mit Beispielaufruf</span></a>
      </div>
      <div>
        <h3>Referenz</h3>
        <a href="{{ anleitung }}#regelung">Regelung<span>Was eine Einstellung bewirkt</span></a>
        <a href="{{ anleitung }}#datenpunkte">Datenpunkte<span>Welche Werte es je Anlagenteil gibt</span></a>
        <a href="{{ anleitung }}#aufzaehlungen">Auswahlwerte<span>Was hinter den Zustandstexten steckt</span></a>
      </div>
      <div>
        <h3>Innen</h3>
        <a href="{{ anleitung }}#geraeteschnittstelle">Geräteschnittstelle<span>Die HTTP-Schnittstelle der Steuerung</span></a>
        <a href="{{ anleitung }}#aufbau">Aufbau<span>Wie die Integration innen arbeitet</span></a>
      </div>
    </div>
  </div>
</section>
