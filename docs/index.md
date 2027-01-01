---
titel: Windhager-Heizungen in Home Assistant
beschreibung: HeatNexus zeigt und steuert Kessel, Heizkreise und Warmwasser im eigenen Netz, ohne Cloud und ohne Konto.
---

{% assign anleitung = '/ANLEITUNG' | relative_url %}
{% assign hacs = 'https://my.home-assistant.io/redirect/hacs_repository/?owner=xIceTea&amp;repository=HeatNexus&amp;category=integration' %}

<section class="auftakt" markdown="0">
  <div class="huelle">
    <h1>Windhager-Heizungen in Home Assistant</h1>
    <p class="unter">HeatNexus zeigt und steuert Kessel, Heizkreise und Warmwasser. Alles bleibt im eigenen Netz, ohne Cloud und ohne Konto.</p>
    <div class="tasten">
      <a class="taste voll" href="{{ hacs }}">Im Marketplace öffnen</a>
      <a class="weg" href="#anlagen">Passt meine Anlage?</a>
    </div>
    <div class="geraete">
      <div class="computer"><img class="nur-hell" src="{{ '/assets/bilder/uebersicht-computer-hell.webp' | relative_url }}" alt="Übersicht am Computer: Schaubild der Anlage, Systemstatus, Heizkreis und Warmwasser" width="1280" height="800" loading="lazy">
<img class="nur-dunkel" src="{{ '/assets/bilder/uebersicht-computer-dunkel.webp' | relative_url }}" alt="Übersicht am Computer: Schaubild der Anlage, Systemstatus, Heizkreis und Warmwasser" width="1280" height="800" loading="lazy"></div>
      <div class="tablet"><img class="nur-hell" src="{{ '/assets/bilder/automatik-tablet-hell.webp' | relative_url }}" alt="Automatik am Tablet mit Sonnenquote, Raumtemperaturen und Tagesverlauf" width="820" height="1180" loading="lazy">
<img class="nur-dunkel" src="{{ '/assets/bilder/automatik-tablet-dunkel.webp' | relative_url }}" alt="Automatik am Tablet mit Sonnenquote, Raumtemperaturen und Tagesverlauf" width="820" height="1180" loading="lazy"></div>
      <div class="handy"><img class="nur-hell" src="{{ '/assets/bilder/steuerung-handy-hell.webp' | relative_url }}" alt="Steuerung am Handy: Raumtemperatur, Solltemperatur und Warmwasser" width="390" height="844" loading="lazy">
<img class="nur-dunkel" src="{{ '/assets/bilder/steuerung-handy-dunkel.webp' | relative_url }}" alt="Steuerung am Handy: Raumtemperatur, Solltemperatur und Warmwasser" width="390" height="844" loading="lazy"></div>
    </div>
  </div>
</section>

<section class="themen" id="funktionen" markdown="0">
  <div class="huelle">
    <div class="thema breit" id="oberflaeche">
      <div class="thema-text">
        <h2>Deine Anlage im Bild</h2>
        <p>Das Schaubild entsteht aus den Teilen, die an der Steuerung hängen. Es zeigt Temperaturen, laufende Pumpen und wie warm der Puffer ist.</p>
        <a class="weg" href="{{ anleitung }}#karte">Schaubild als Karte</a>
      </div>
      <div class="schaubild nur-breit">
        <img class="nur-hell" src="{{ '/assets/bilder/schaubild-computer-hell.webp' | relative_url }}" alt="Schaubild einer Anlage mit Kessel, Puffer, Heizkreis, Warmwasser und Zirkulation" width="726" height="233" loading="lazy">
        <img class="nur-dunkel" src="{{ '/assets/bilder/schaubild-computer-dunkel.webp' | relative_url }}" alt="Schaubild einer Anlage mit Kessel, Puffer, Heizkreis, Warmwasser und Zirkulation" width="726" height="233" loading="lazy">
      </div>
      <div class="schaubild nur-schmal-bild">
        <img class="nur-hell" src="{{ '/assets/bilder/schaubild-handy-hell.webp' | relative_url }}" alt="Schaubild einer Anlage mit Kessel, Puffer, Heizkreis, Warmwasser und Zirkulation" width="358" height="715" loading="lazy">
        <img class="nur-dunkel" src="{{ '/assets/bilder/schaubild-handy-dunkel.webp' | relative_url }}" alt="Schaubild einer Anlage mit Kessel, Puffer, Heizkreis, Warmwasser und Zirkulation" width="358" height="715" loading="lazy">
      </div>
    </div>

    <div class="thema">
      <div class="thema-text">
        <h2>Zeitprogramme ändern</h2>
        <p>Heizung, Warmwasser und Zirkulation laufen nach den Zeitprogrammen der Steuerung. HeatNexus liest und ändert sie.</p>
        <a class="weg" href="{{ anleitung }}#oberflaeche">Zur Oberfläche</a>
      </div>
      <div class="handy"><img class="nur-hell" src="{{ '/assets/bilder/zeitprogramme-handy-hell.webp' | relative_url }}" alt="Zeitprogramm eines Heizkreises am Handy" width="390" height="844" loading="lazy">
<img class="nur-dunkel" src="{{ '/assets/bilder/zeitprogramme-handy-dunkel.webp' | relative_url }}" alt="Zeitprogramm eines Heizkreises am Handy" width="390" height="844" loading="lazy"></div>
    </div>

    <div class="thema">
      <div class="thema-text">
        <h2>Wartung im Blick behalten</h2>
        <p>HeatNexus zeigt, in wie vielen Tagen Ascheentleerung, Hauptreinigung und Wartung fällig sind und wie lange der Brennstoff noch reicht.</p>
        <a class="weg" href="{{ anleitung }}#auswertung">Zur Auswertung</a>
      </div>
      <div class="handy"><img class="nur-hell" src="{{ '/assets/bilder/wartung-handy-hell.webp' | relative_url }}" alt="Tage bis zur Ascheentleerung, Hauptreinigung und Wartung am Handy" width="390" height="844" loading="lazy">
<img class="nur-dunkel" src="{{ '/assets/bilder/wartung-handy-dunkel.webp' | relative_url }}" alt="Tage bis zur Ascheentleerung, Hauptreinigung und Wartung am Handy" width="390" height="844" loading="lazy"></div>
    </div>

    <div class="thema breit">
      <div class="thema-text">
        <h2>Weniger heizen, wenn die Sonne scheint</h2>
        <p>Die Automatik senkt an sonnigen Tagen ab und legt an milden Tagen eine Heizpause ein. Am Anfang beobachtet sie nur.</p>
        <a class="weg" href="{{ anleitung }}#automatik">So entscheidet die Automatik</a>
      </div>
      <div class="computer nur-breit"><img class="nur-hell" src="{{ '/assets/bilder/automatik-computer-hell.webp' | relative_url }}" alt="Automatik mit Sonnenquote, Raumtemperaturen und Tagesverlauf" width="1280" height="800" loading="lazy">
<img class="nur-dunkel" src="{{ '/assets/bilder/automatik-computer-dunkel.webp' | relative_url }}" alt="Automatik mit Sonnenquote, Raumtemperaturen und Tagesverlauf" width="1280" height="800" loading="lazy"></div>
      <div class="handy nur-schmal-bild">
        <img class="nur-hell" src="{{ '/assets/bilder/automatik-handy-hell.webp' | relative_url }}" alt="Automatik am Handy mit Sonnenquote und Betriebsart" width="390" height="844" loading="lazy">
        <img class="nur-dunkel" src="{{ '/assets/bilder/automatik-handy-dunkel.webp' | relative_url }}" alt="Automatik am Handy mit Sonnenquote und Betriebsart" width="390" height="844" loading="lazy">
      </div>
    </div>
  </div>
</section>

<section class="ausserdem" markdown="0">
  <div class="huelle">
    <h2 class="titel">Weitere Funktionen</h2>
    <dl>
      <div><dt><a href="{{ anleitung }}#fehlersuche">Störungen</a></dt><dd>Code, Klartext und Handlungsempfehlung, dazu die Meldungsliste des Bediengeräts</dd></div>
      <div><dt><a href="{{ anleitung }}#auswertung">Brennstoff</a></dt><dd>Reichweite des Vorrats und Kosten je Jahr aus den eingetragenen Lieferungen</dd></div>
      <div><dt><a href="{{ anleitung }}#automatik">Heizkurve</a></dt><dd>Folgt auf Wunsch den Raumthermostaten</dd></div>
      <div><dt><a href="{{ anleitung }}#auswertung">Abgastemperatur</a></dt><dd>Zeigt, ob das Abgas seit der letzten Reinigung wärmer geworden ist</dd></div>
      <div><dt><a href="{{ anleitung }}#einrichtung">Mehrere Gebäude</a></dt><dd>Mehrere Steuerungen in einem Eintrag, jede mit eigenem Namen</dd></div>
      <div><dt><a href="{{ anleitung }}#einrichtung">Weitere Wärmequellen</a></dt><dd>Solaranlage, Heizstab, Fernwärme oder Ofen, auch wenn sie nicht an der Steuerung hängen</dd></div>
      <div><dt><a href="{{ anleitung }}#vorlagen">Vorlagen</a></dt><dd>Blueprints für Störungsmeldung, Wartungserinnerung und Vorratswarnung</dd></div>
      <div><dt><a href="{{ anleitung }}#oberflaeche">Darstellung</a></dt><dd>Fünf Farbsätze, hell und dunkel, auf Deutsch, Englisch und Niederländisch</dd></div>
    </dl>
  </div>
</section>

<section class="anlagen" id="anlagen" markdown="0">
  <div class="huelle">
    <div class="abschnitt-kopf">
      <h2 class="titel">Unterstützte Anlagen</h2>
      <p>Nötig sind ein <strong>InfoWIN Touch</strong> oder <strong>InfoWIN Plus</strong> mit Netzwerkanschluss und das Passwort der Steuerung, ab Werk <code>123</code>. Öffne <code>http://&lt;IP der Anlage&gt;</code> im Browser. Erscheint die Weboberfläche, passt es.</p>
    </div>

    <table class="tabelle kessel">
      <thead class="nur-vorlesen"><tr><th>Baureihe</th><th>Brennstoff</th><th>Stand</th></tr></thead>
      <tbody>
        <tr><td>PuroWIN</td><td>Hackgut, wahlweise Pellets</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
        <tr><td>BioWIN</td><td>Pellets, auch BioWIN 2</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
        <tr><td>LogWIN</td><td>Scheitholz</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
        <tr><td>DuoWIN</td><td>Pellets und Scheitholz</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
        <tr><td>AeroWIN</td><td>Wärmepumpe</td><td><span class="stand geprueft">Unterstützt</span></td></tr>
      </tbody>
    </table>

    <details class="alle">
      <summary>Alle Baureihen und Module</summary>
      <div class="alle-innen">
        <div>
          <h3>Wärmeerzeuger</h3>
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
          <h3>Bediengeräte, Module und Kreise</h3>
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
  </div>
</section>

<section class="ende" id="installation" markdown="0">
  <div class="huelle">
    <div>
      <h2 class="titel">Installation</h2>
      <a class="taste voll" href="{{ hacs }}">Im Marketplace öffnen</a>
    </div>
    <div>
      <ol class="schritte">
        <li><span><b>Marketplace öffnen</b>Unter Einstellungen, Marketplace nach HeatNexus suchen. Bis Home Assistant 2026.10 heißt der Katalog HACS.</span></li>
        <li><span><b>Herunterladen</b>Mit HACS danach Home Assistant neu starten.</span></li>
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
      <h2 class="titel">Anleitung</h2>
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
