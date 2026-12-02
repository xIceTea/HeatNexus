"""Der Modbus-Lesemodus der Sonde gegen einen eingebauten Modbus-TCP-Server.

Der Test stellt einen kleinen Server, der Werte und die Ausnahmen 02/03/04
liefert, und prüft, dass die Sonde jede Antwort festhält und nur liest.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import socket
import struct
import threading
import time

import pytest

WERKZEUG = Path(__file__).parent.parent / "tools" / "heatnexus_probe.py"


@pytest.fixture(autouse=True)
def _sockets_erlauben():
    """Die Home-Assistant-Testumgebung sperrt Sockets; der eingebaute Server braucht einen."""
    try:
        import pytest_socket
    except ImportError:
        yield
        return
    pytest_socket.enable_socket()
    yield


# Nachbildung einer Klasse-2016-Basis (AeroWIN DELUXE) an Basis 1000. Erfundene
# Werte, keine echte Anlage. Jede nicht gelistete Adresse beantwortet der
# Server mit Ausnahme 02.
BASIS = 1000
TABELLE = {
    BASIS + 0: ("wert", -50),  # Außentemperatur, roh 0xFFCE -> int16 -50
    BASIS + 126: ("wert", 2),  # Betriebsphase, Signaturoffset der Klasse 2016
    BASIS + 250: ("wert", 521),  # Softwareversion, bei allen Klassen an fctId 0
    BASIS + 208: ("ausnahme", 3),  # Alarmcode „-" -> Ausnahme 03
    BASIS + 209: ("ausnahme", 4),  # Puffer-Alarm, Knoten still -> Ausnahme 04
}


def _recv_genau(conn: socket.socket, anzahl: int) -> bytes | None:
    teile = b""
    while len(teile) < anzahl:
        try:
            stueck = conn.recv(anzahl - len(teile))
        except OSError:
            return None
        if not stueck:
            return None
        teile += stueck
    return teile


class FakeModbusServer:
    """Minimaler Modbus-TCP-Server: beantwortet FC3/FC4 je ein Register."""

    def __init__(
        self,
        tabelle: dict[int, tuple[str, int]],
        kurz: bool = False,
        spaet: dict[int, float] | None = None,
    ) -> None:
        """Server an einem freien Port binden, aber noch nicht bedienen."""
        self.tabelle = tabelle
        self.kurz = kurz
        self.spaet = spaet or {}
        self.geschrieben: list[tuple[int, int]] = []
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(1)
        self.port = self._sock.getsockname()[1]
        self._laeuft = True
        self._thread = threading.Thread(target=self._bedienen, daemon=True)

    def __enter__(self) -> FakeModbusServer:
        """Bedienschleife starten."""
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        """Server schließen und auf das Ende der Schleife warten."""
        self._laeuft = False
        self._sock.close()
        self._thread.join(timeout=2)

    def _bedienen(self) -> None:
        self._sock.settimeout(0.3)
        while self._laeuft:
            try:
                conn, _ = self._sock.accept()
            except OSError:
                break
            with conn:
                self._dialog(conn)

    def _dialog(self, conn: socket.socket) -> None:
        conn.settimeout(1.0)
        while self._laeuft:
            kopf = _recv_genau(conn, 7)
            if kopf is None:
                return
            tid, _proto, laenge, unit = struct.unpack(">HHHB", kopf)
            rumpf = _recv_genau(conn, laenge - 1)
            if rumpf is None:
                return
            adresse = struct.unpack(">H", rumpf[1:3])[0] if len(rumpf) >= 3 else -1
            if adresse in self.spaet:
                time.sleep(self.spaet[adresse])
            conn.sendall(self._antwort(tid, unit, rumpf))

    def _antwort(self, tid: int, unit: int, rumpf: bytes) -> bytes:
        if self.kurz:
            # Rahmen mit Länge 1: kein Rumpf, der Leser liefe sonst in einen IndexError.
            return struct.pack(">HHHB", tid, 0, 1, unit)
        fc = rumpf[0]
        if fc in (3, 4):
            adresse, _anzahl = struct.unpack(">HH", rumpf[1:5])
            art, inhalt = self.tabelle.get(adresse, ("ausnahme", 2))
            if art == "ausnahme":
                pdu = struct.pack(">BB", fc | 0x80, inhalt)
            else:
                pdu = struct.pack(">BBH", fc, 2, inhalt & 0xFFFF)
        else:
            # Schreiben oder Unbekanntes darf nie ankommen: Ausnahme 01.
            self.geschrieben.append((fc, rumpf[1] if len(rumpf) > 1 else -1))
            pdu = struct.pack(">BB", fc | 0x80, 1)
        return struct.pack(">HHHB", tid, 0, len(pdu) + 1, unit) + pdu


@pytest.fixture(scope="module")
def probe_modul():
    spec = importlib.util.spec_from_file_location("heatnexus_probe_modbus", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def _register(modul: dict, offset: int) -> dict:
    for eintrag in modul["register"]:
        if eintrag["offset"] == offset:
            return eintrag
    raise AssertionError(f"Offset {offset} fehlt im Abzug")


def test_leser_dekodiert_fc3_und_fc4_gleich(probe_modul):
    with (
        FakeModbusServer(TABELLE) as server,
        probe_modul.ModbusLeser(f"127.0.0.1:{server.port}") as leser,
    ):
        drei = leser.lese(BASIS + 0, fc=3)
        vier = leser.lese(BASIS + 0, fc=4)
    assert drei["wert"] == -50, "roh 0xFFCE wird als vorzeichenbehaftetes int16 gelesen"
    assert vier["wert"] == -50, "FC4 liefert denselben Wert wie FC3"


def test_abtasten_findet_nur_die_belegte_basis(probe_modul):
    with (
        FakeModbusServer(TABELLE) as server,
        probe_modul.ModbusLeser(f"127.0.0.1:{server.port}") as leser,
    ):
        befund = probe_modul.modbus_abtasten(leser, melden=lambda *_: None)
    assert befund["basen_belegt"] == [BASIS]
    assert len(befund["module"]) == 1
    assert befund["module"][0]["klasse"] == "2016"


def test_abtasten_haelt_wert_und_ausnahmen_je_register_fest(probe_modul):
    with (
        FakeModbusServer(TABELLE) as server,
        probe_modul.ModbusLeser(f"127.0.0.1:{server.port}") as leser,
    ):
        befund = probe_modul.modbus_abtasten(leser, melden=lambda *_: None)
    modul = befund["module"][0]
    assert _register(modul, 0)["wert"] == -50
    assert _register(modul, 250)["wert"] == 521
    assert _register(modul, 208)["ausnahme"] == 3, "ein fehlender Fuehlerwert ergibt Ausnahme 03"
    assert _register(modul, 209)["ausnahme"] == 4, "stiller Knoten ergibt Ausnahme 04"
    assert _register(modul, 5)["ausnahme"] == 2, "Offset nicht in der Tabelle ergibt Ausnahme 02"


def test_abtasten_schreibt_nie(probe_modul):
    with (
        FakeModbusServer(TABELLE) as server,
        probe_modul.ModbusLeser(f"127.0.0.1:{server.port}") as leser,
    ):
        probe_modul.modbus_abtasten(leser, melden=lambda *_: None)
    assert server.geschrieben == [], "die Sonde sendet nur Lesefunktionen (FC3/FC4)"


def test_leser_weist_schreibende_funktionscodes_ab(probe_modul):
    with (
        FakeModbusServer(TABELLE) as server,
        probe_modul.ModbusLeser(f"127.0.0.1:{server.port}") as leser,
        pytest.raises(ValueError),
    ):
        leser.lese(BASIS + 0, fc=6)


def test_leser_vermerkt_zu_kurze_antwort_als_fehler(probe_modul):
    with (
        FakeModbusServer(TABELLE, kurz=True) as server,
        probe_modul.ModbusLeser(f"127.0.0.1:{server.port}") as leser,
    ):
        eintrag = leser.lese(BASIS + 0, fc=3)
    assert "fehler" in eintrag, "ein zu kurzer Rahmen bricht den Lauf nicht ab"
    assert "wert" not in eintrag


def test_leser_verwirft_verspaetete_antwort_einer_abgelaufenen_anfrage(probe_modul):
    # Offset 0 antwortet erst nach Ablauf der Wartezeit; die Antwort kommt dann
    # vor der auf Offset 250 an und darf ihr nicht zugeordnet werden.
    with (
        FakeModbusServer(TABELLE, spaet={BASIS + 0: 0.5}) as server,
        probe_modul.ModbusLeser(f"127.0.0.1:{server.port}", timeout=0.2) as leser,
    ):
        erste = leser.lese(BASIS + 0, fc=3)
        leser._sock.settimeout(2.0)
        zweite = leser.lese(BASIS + 250, fc=3)
    assert "fehler" in erste, "die abgelaufene Anfrage gilt als Fehler"
    assert zweite.get("wert") == 521, "die nächste Anfrage bekommt ihren eigenen Wert"


def test_befehl_schreibt_den_abzug(probe_modul, tmp_path):
    with FakeModbusServer(TABELLE) as server:
        code = probe_modul.modbus_befehl([f"127.0.0.1:{server.port}"], tmp_path)
    assert code == 0
    dateien = list(tmp_path.glob("*_modbus.json"))
    assert dateien, "der Lauf legt einen maschinenlesbaren Abzug an"
    befund = json.loads(dateien[0].read_text(encoding="utf-8"))
    assert befund["basen_belegt"] == [BASIS]
    assert list(tmp_path.glob("*_modbus-uebersicht.md")), "dazu eine knappe Übersicht"


def test_auto_wege_trennt_nach_erreichbarkeit(probe_modul, monkeypatch):
    monkeypatch.setattr(probe_modul, "reachable", lambda host, **_: host == "192.0.2.10")
    rest, modbus = probe_modul._auto_wege(["192.0.2.10", "192.0.2.20"])
    assert rest == ["192.0.2.10"]
    assert modbus == ["192.0.2.20"]


def test_auto_nimmt_modbus_wenn_rest_fehlt(probe_modul, tmp_path, monkeypatch):
    monkeypatch.setattr(probe_modul, "reachable", lambda host, **_: False)
    gerufen = []
    with FakeModbusServer(TABELLE) as server:
        # Der Port in „ip:port" gilt dem REST-Weg; Modbus geht auf den Modbus-Port.
        monkeypatch.setattr(probe_modul, "MODBUS_PORT", server.port)
        ergebnisse = probe_modul.auto_befehl(
            ["127.0.0.1:8080"], tmp_path, lambda _host: gerufen.append("pw") or "pw"
        )
    assert gerufen == [], "ohne REST-Anlage wird kein Passwort erfragt"
    assert len(ergebnisse) == 1
    assert ergebnisse[0]["ok"] and ergebnisse[0]["weg"] == "modbus"
    assert list(tmp_path.glob("*_modbus.json"))


def test_auto_folgt_vorab_bestimmten_wegen(probe_modul, tmp_path, monkeypatch):
    def nicht_erneut(host, **_):
        raise AssertionError("die Erreichbarkeit wird nicht ein zweites Mal geprüft")

    monkeypatch.setattr(probe_modul, "reachable", nicht_erneut)
    monkeypatch.setattr(probe_modul, "run_host", lambda host, *_a, **_k: {"host": host, "ok": True})
    ergebnisse = probe_modul.auto_befehl(
        ["192.0.2.10"], tmp_path, lambda _host: "pw", wege=(["192.0.2.10"], [])
    )
    assert ergebnisse == [{"host": "192.0.2.10", "ok": True}]


def test_gefuehrter_modus_waehlt_ohne_eingabe_die_automatik(probe_modul, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda *_: "")
    assert probe_modul._modus_erfragen() == "auto"


def test_auto_nimmt_rest_wenn_erreichbar(probe_modul, tmp_path, monkeypatch):
    monkeypatch.setattr(probe_modul, "reachable", lambda host, **_: True)
    gerufen = {}

    def stub_run_host(host, passwort, actions, out_dir, workers, username=probe_modul.USERNAME):
        gerufen["host"] = host
        gerufen["passwort"] = passwort
        return {
            "host": host,
            "ok": True,
            "datapoints": 0,
            "seconds": 0.0,
            "files": [],
            "ersatz": [],
        }

    monkeypatch.setattr(probe_modul, "run_host", stub_run_host)
    ergebnisse = probe_modul.auto_befehl(["192.0.2.10"], tmp_path, lambda _host: "geheim")
    assert gerufen["host"] == "192.0.2.10"
    assert gerufen["passwort"] == "geheim", "das Passwort wird nur für den REST-Weg geholt"
    assert ergebnisse[0]["ok"]
    assert not list(tmp_path.glob("*_modbus.json")), "eine erreichbare Anlage geht über REST"


def test_ohne_jede_antwort_gilt_der_lauf_als_gescheitert(probe_modul, tmp_path):
    # Jede Antwort ist ein zu kurzer Rahmen: Die Verbindung steht, keine Anfrage gelingt.
    with FakeModbusServer(TABELLE, kurz=True) as server:
        ergebnis = probe_modul._modbus_host_lauf(f"127.0.0.1:{server.port}", tmp_path)
        code = probe_modul.modbus_befehl([f"127.0.0.1:{server.port}"], tmp_path)
    assert ergebnis["ok"] is False, "null Antworten sind kein gelungener Lauf"
    assert ergebnis.get("hinweis"), "der Nutzer bekommt einen Hinweis"
    assert code == 1
    assert not list(tmp_path.glob("*_modbus.json")), "kein leerer Abzug"


def test_abschluss_zeigt_den_hinweis(probe_modul, tmp_path, capsys):
    log = tmp_path / "sonde.log"
    log.write_text("", encoding="utf-8")
    fehlschlag = {"host": "192.0.2.20", "ok": False, "weg": "modbus", "hinweis": "Prüfhinweis"}
    assert probe_modul._abschluss([fehlschlag], tmp_path, log) == 1
    assert "Prüfhinweis" in capsys.readouterr().out


def test_automatik_fragt_je_rest_anlage_ihr_passwort(probe_modul, tmp_path, monkeypatch):
    monkeypatch.delenv("HEATNEXUS_PW", raising=False)
    monkeypatch.setattr("builtins.input", lambda *_: "n")
    antworten = iter(["pw-heizhaus", "pw-wohnhaus"])
    monkeypatch.setattr(probe_modul.getpass, "getpass", lambda *_: next(antworten))
    gerufen = []

    def stub_run_host(host, passwort, *_a, **_k):
        gerufen.append((host, passwort))
        return {"host": host, "ok": True}

    monkeypatch.setattr(probe_modul, "run_host", stub_run_host)
    hosts = ["192.0.2.10", "192.0.2.11"]
    wege = (hosts, [])
    passwoerter = probe_modul._gefuehrt_passwoerter("auto", hosts, wege)
    actions = {name for name, _ in probe_modul.ACTIONS.values()}
    probe_modul._gefuehrt_lauf("auto", hosts, actions, tmp_path, passwoerter, wege)
    assert gerufen == [("192.0.2.10", "pw-heizhaus"), ("192.0.2.11", "pw-wohnhaus")]
