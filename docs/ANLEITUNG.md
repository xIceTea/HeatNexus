---
titel: Anleitung
beschreibung: Installation, Bedienung und Fehlersuche von HeatNexus.
anleitung: true
---

<script>
  // Früher stand die ganze Anleitung auf dieser Seite; alte Sprungmarken führen zum neuen Platz.
  (function () {
    var ziel = {{ site.data.anker | jsonify }}[decodeURIComponent(location.hash.slice(1))];
    if (ziel) location.replace(ziel);
  })();
</script>

# Anleitung

<div class="oft">
<a href="EINRICHTUNG#installation">Installation</a>
<a href="EINRICHTUNG#passwort-herausfinden">Passwort herausfinden</a>
<a href="OBERFLAECHE#zeitprogramme">Zeitprogramme</a>
<a href="AUTOMATIK">Automatik</a>
<a href="OBERFLAECHE#stoerung">Störungen</a>
</div>

<div class="uebersicht">
{% for g in site.data.kapitel %}<section><h2>{{ g.gruppe }}</h2>
{% for k in g.kapitel %}<a id="{{ k.kennung }}" href="{{ k.seite }}">{{ k.titel }}<span>{{ k.text }}</span></a>
{% endfor %}{% if forloop.first %}<a href="lon-bridge/">LON-Bridge<span>Für Kessel ohne Netzwerkanschluss</span></a>
{% endif %}</section>
{% endfor %}</div>
