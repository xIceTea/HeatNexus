"""LON-Netzwerkvariablen: benannte Werte vom Bus statt aus einer OID-Tabelle.

**Warum es das gibt.** Eine OID bedeutet nur etwas, wenn für ihren
Funktionstyp eine Tabelle vorliegt – `2/59` heißt am Kessel etwas anderes als
am Heizkreis. Ein Name aus dem LON-Adressraum trägt seine Bedeutung dagegen
selbst: `FS_nviMfoerder` ist die Fördermenge, an welcher Baureihe auch immer
er hängt. Deshalb ist diese Tabelle nach **Namen** geschlüsselt und nicht nach
Adresse, und deshalb trägt sie über Baureihen hinweg, die hier nie standen.

Gemessen an einem Vollabzug einer fremden BioWIN: 201 Einträge über fünf
Knoten, 99 verschiedene Namen, 95 als Sensor brauchbar, 49 davon ohne
Entsprechung im OID-Raum.

**Was hier bewusst fehlt.** Benannt wird nur, was die Abkürzung eindeutig
hergibt oder der Hersteller im Klartext nennt. Ein geratener Name wäre
schlimmer als der Rohname, weil er eine Bedeutung behauptet, die niemand
geprüft hat. Was nicht hier steht, wird trotzdem angelegt: mit dem Namen der
Anlage und ab Werk deaktiviert.

Ein kanonischer Schlüssel steht nur dort, wo der Wert **derselbe Begriff** ist
wie sein OID-Gegenstück. Er entscheidet, ob der LON-Wert ab Werk aktiv ist:
Führt ein Datenpunkt denselben Schlüssel bereits, bleibt der LON-Wert
deaktiviert, statt dieselbe Größe ein zweites Mal anzuzeigen.
"""

from __future__ import annotations

import re

# Der Index steht am Namen (`LX_nvoPump[0]`) und nennt den Kreis.
_INDEX = re.compile(r"^(?P<name>.+?)\[(?P<index>\d+)\]$")

# Name ohne Index -> Klarname und, wo der Begriff derselbe ist, kanonischer
# Schlüssel. Alles Weitere (Einheit, Geräteklasse, Genauigkeit) kommt vom
# Gerät und läuft durch `helpers.messgroesse` wie bei jedem anderen Wert.
LON_NAMEN: dict[str, dict] = {
    # Wärmeerzeuger. `nvo` ist der Ausgang des Knotens, `nvi` der Eingang;
    # beide führen denselben Messwert, deshalb bekommt nur der Ausgang den
    # kanonischen Schlüssel.
    "WET_nvoTist": {"name": "Kesseltemperatur Ist", "kanonisch": "boiler_temperature"},
    "WET_nvoTsoll": {
        "name": "Kesseltemperatur Soll",
        "kanonisch": "boiler_temperature_target",
    },
    "WET_nviTist": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "WET_nviTsoll": {"name": "Kesseltemperatur Soll (Bus-Eingang)"},
    # Verbrennungsregler PMX.
    "PMX_eeBetrStd": {
        "name": "Betriebsstunden",
        "state_class": "total_increasing",
        "kanonisch": "operating_hours",
    },
    "PMX_eeNbrAnhz": {"name": "Anzahl Anheizungen", "state_class": "total_increasing"},
    "PMX_nvoLstg": {"name": "Kesselleistung", "kanonisch": "boiler_power"},
    "PMX_nviLstg": {"name": "Kesselleistung Vorgabe"},
    "PMX_PwrAvg": {"name": "Kesselleistung Mittelwert"},
    "PMX_InModTmr": {"name": "Zeit in Modulation"},
    # Gebläse.
    "GB_nvoNist": {"name": "Gebläsedrehzahl"},
    "GB_nvoNsoll": {"name": "Gebläsedrehzahl Soll"},
    "GB_nviNsoll": {"name": "Gebläsedrehzahl Vorgabe"},
    # Lambdasonde.
    "OXY_nvoHeating": {"name": "Lambdasonde Heizung"},
    # Brennstoffförderung und Vorrat.
    "FS_nviMfoerder": {"name": "Fördermenge", "state_class": "measurement"},
    "FS_nviMsoll": {"name": "Fördermenge Soll", "state_class": "measurement"},
    "PZS_Restmenge": {"name": "Pelletsvorrat Restmenge", "state_class": "measurement"},
    # Wartung. Eine Restlaufzeit zählt herunter – als Zählerstand geführt
    # ergäbe sie einen Verlauf, der bei jeder Reinigung zurückspringt.
    "FWN_nviRunTm2Cln": {
        "name": "Restlaufzeit bis Reinigung",
        "state_class": "measurement",
        "kanonisch": "maintenance_cleaning_hours",
    },
    # Puffer: oben, Mitte, unten.
    "WVF_nviTPO": {"name": "Puffer oben", "kanonisch": "buffer_top"},
    "WVF_nviTPM": {"name": "Puffer Mitte", "kanonisch": "buffer_middle"},
    "WVF_nviTPU": {"name": "Puffer unten", "kanonisch": "buffer_bottom"},
    # Raum und Außen.
    "nvoTa": {"name": "Außentemperatur", "kanonisch": "outdoor_temperature"},
    "nviTaFb": {"name": "Außentemperatur (Rückmeldung)"},
    "nvoTi": {"name": "Raumtemperatur", "kanonisch": "room_temperature"},
    "nvoTiStpt": {"name": "Raumtemperatur Soll", "kanonisch": "room_temperature_target"},
    # Mischerkreis. Pumpe und Ventil tragen die Schlüssel ihrer
    # Datenpunkt-Gegenstücke, damit sie schweigen, wo es die schon gibt.
    "M_nvoPump": {
        "name": "Mischerkreis Pumpe",
        "kanonisch": "circuit_pump",
    },
    "M_nvoValve": {
        "name": "Mischerventil",
        "kanonisch": "mixer_position",
    },
    "M_nviTVist": {"name": "Vorlauftemperatur Mischerkreis"},
    "M_nviTVsoll": {"name": "Vorlauftemperatur Soll Mischerkreis"},
    # --- an der eigenen PuroWIN gemessen (14.08.2026) -------------------
    # Die Anlage führt 133 Namen, teils andere als die BioWIN. Aufgenommen ist,
    # was die Abkürzung eindeutig hergibt und wofür ein Wert anlag.
    #
    # Puffer. `B1` ist der Wärmeerzeuger-Block, `TPO`/`TPM`/`TPU` sind die
    # Fühler oben, Mitte, unten – dieselbe Schreibweise wie bei `WVF`.
    "B1_nviTPO": {"name": "Puffer oben", "kanonisch": "buffer_top"},
    "B1_nviTPM": {"name": "Puffer Mitte"},
    "B1_nviTKist": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "B1_nviTKsoll": {"name": "Kesseltemperatur Soll (Bus-Eingang)"},
    "B1_nvoPump": {"name": "Kesselpumpe"},
    "B1_nvoHeat": {"name": "Kesselanforderung"},
    "PTF_nvoTPO2": {"name": "Puffer oben (Transfer)", "kanonisch": "buffer_top"},
    "PTF_nvoTPM": {"name": "Puffer Mitte (Transfer)"},
    "PTF_nvoPump": {"name": "Transferpumpe"},
    "WVF_nvoTPO": {"name": "Puffer oben (Verteiler)", "kanonisch": "buffer_top"},
    "WVF_nvoTPU": {"name": "Puffer unten (Verteiler)", "kanonisch": "buffer_bottom"},
    # Der Ladezustand des Puffers in Prozent, wie ihn der Bus meldet.
    "BUF_nvoLoadLvl": {"name": "Beladegrad (Bus)", "state_class": "measurement"},
    "BUF_nvoPumpXfer": {"name": "Umladepumpe"},
    # Rücklaufhochhaltung.
    "RLH_nviTemp": {"name": "Rücklaufanhebung Temperatur"},
    "RLH_nvoStpt": {"name": "Rücklaufanhebung Sollwert"},
    "RLH_nvoValve": {"name": "Rücklaufanhebung Ventil"},
    # Warmwasser-Zirkulation.
    "WZP_nvoPump": {
        "name": "Zirkulationspumpe",
        "kanonisch": "dhw_circulation_pump",
    },
    "WZP_nviTemp": {
        "name": "Zirkulationstemperatur",
        "kanonisch": "dhw_circulation_temperature",
    },
    "WZP_nvoStpt": {"name": "Zirkulation Sollwert"},
    # Raumtemperatur je Kreis.
    "TVSTPT_nvoTi": {"name": "Raumtemperatur", "kanonisch": "room_temperature"},
    "TVSTPT_nvoTiStpt": {
        "name": "Raumtemperatur Soll",
        "kanonisch": "room_temperature_target",
    },
    # Verteiler.
    "WVF_nvoPump": {"name": "Verteilerpumpe"},
    "WVF_nvoValve": {"name": "Verteilerventil"},
    "WVF_nvoTKsoll": {"name": "Kesseltemperatur Soll (Verteiler)"},
    # Kreise mit Index. `LX` ist am Namen nicht eindeutig einem Heizkreis
    # zuzuordnen – der Index nennt den Kreis, der Begriff bleibt neutral und
    # ohne kanonischen Schlüssel, bis eine zweite Anlage ihn belegt.
    "LX_nvoPump": {"name": "Kreis Pumpe", "kanonisch": "circuit_pump"},
    "LX_nvoValve": {
        "name": "Kreis Ventil",
        "kanonisch": "mixer_position",
    },
    "LX_nviTist": {"name": "Kreis Temperatur Ist"},
    "LX_nviTsoll": {"name": "Kreis Temperatur Soll"},
    "LX_nvoSetPt": {"name": "Kreis Sollwert"},
    # --- an einer fremden BioWIN gemessen (22.08.2026) ------------------
    # Wo es das Gegenstück im OID-Raum gibt, trägt der Eintrag dessen
    # kanonischen Schlüssel; die Brennkammertemperatur gibt es nur hier.
    "PMX_avgTb_Tk": {
        "name": "Brennkammertemperatur Mittelwert",
        "kanonisch": "combustion_chamber_temperature",
    },
    # Rauchgas. `RG_nviSetP` steht ohne Anforderung auf der Ungültig-Marke.
    "RG_nvoTemp": {"name": "Abgastemperatur", "kanonisch": "flue_gas_temperature"},
    "RG_nviSetP": {"name": "Abgastemperatur Sollwert"},
    # Kesselkreis TK. `nvoTemp` ist derselbe Fühler wie `WET_nvoTist`.
    "TK_nvoTemp": {"name": "Kesseltemperatur Ist (Kesselkreis)"},
    "TK_nviSetP": {"name": "Kesseltemperatur Sollwert (Kesselkreis)"},
    "TK_nviExtSetP": {"name": "Kesseltemperatur Sollwert extern"},
    "TK_Stpt": {"name": "Kesseltemperatur Sollwert (gültig)"},
    # Der Ausgang zur Kesselpumpe, in Prozent.
    "TK_nvoNSollBP": {"name": "Kesselpumpe"},
    # Reglerplatine. Nicht die Anlage, sondern die Elektronik selbst.
    "NIC_nvoTboard": {"name": "Platinentemperatur"},
    # Brennstoffsumme in Hundertstel Tonnen – dieselbe Zahl wie am Datenpunkt.
    "FS_ioMsum": {"name": "Brennstoffmenge gesamt", "state_class": "total_increasing"},
    # --- nach den Klartexten des Herstellers zu den Netzwerkvariablen ---
    # Namen ohne Messwert (Zustand, Störcode, Einstellung, Zeit) tragen einen Namen,
    # bleiben aber ab Werk aus: Jeder eingeschaltete Wert kostet Abfragen am Bus.
    "B1_nviPmxSta": {"name": "FMP-Status (Bus-Eingang)", "ab_werk": False},
    "B1_nvoHeatOutput": {"name": "Brenner"},
    "B1_OprHour": {
        "name": "Betriebsstunden",
        "state_class": "total_increasing",
        "kanonisch": "operating_hours",
    },
    "B1_Starts": {"name": "Brennerstarts", "state_class": "total_increasing"},
    "B_nviBetrStd": {"name": "Betriebsstunden (Bus-Eingang)"},
    "B_nviBrStarts": {"name": "Brennerstarts (Bus-Eingang)"},
    "B_nviTKmin": {"name": "Minimale Kesseltemperatur (Bus-Eingang)"},
    "B_nviWeModeGp1": {"name": "Betriebsart Wärmeerzeuger Gruppe 1 (Bus-Eingang)"},
    "B_nvoBetrPh": {"name": "Betriebsphase", "ab_werk": False},
    "B_nvoHeat": {"name": "Brenner"},
    "B_nvoTKist": {"name": "Kesseltemperatur Ist"},
    "B_nvoTKSoll": {"name": "Kesseltemperatur Soll"},
    "BD_nviTPO": {"name": "Puffer oben"},
    "BD_nviTPU": {"name": "Puffer unten"},
    "ECS_nvoAlarm": {"name": "Summenstörung", "ab_werk": False},
    "ECS_nvoErrors": {"name": "Aktive Störquelle", "ab_werk": False},
    "EHR_nvoStpt": {"name": "Kesseltemperatur Sollwert extern"},
    "ERGY_nviFaSta": {"name": "FMF-Status (Bus-Eingang)"},
    "ERGY_nviPmpCtl": {"name": "Pumpe Kaskade (Bus-Eingang)"},
    "EXTWA_nvoStpt": {"name": "Sollwert externe Wärmeanforderung"},
    "FA_nviTsoll": {"name": "Kesseltemperatur Soll (Feuerungsautomat)"},
    "FA_nviTVsoll": {"name": "Kesseltemperatur Soll (Feuerungsautomat)"},
    "FA_nvoError": {"name": "Störcode Feuerungsautomat", "ab_werk": False},
    "FA_nvoTk": {"name": "Kesselvorlauftemperatur (Feuerungsautomat)"},
    "FA_nvoTr": {"name": "Kesselrücklauftemperatur (Feuerungsautomat)"},
    "FA_nvoTsoll": {"name": "Kesseltemperatur Soll (Feuerungsautomat)"},
    "FMF_nviTKist": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "FMF_nviTKsoll": {"name": "Kesseltemperatur Soll (Bus-Eingang)"},
    "FMF_nvo_g_dist": {"name": "Gebläsedrehzahl"},
    "FMF_nvo_g_dsoll": {"name": "Gebläsedrehzahl Soll"},
    "FMF_nvoAlarm": {"name": "Störcode", "ab_werk": False},
    "FMF_nvoAnheiz": {"name": "Anheizprogramm ein", "ab_werk": False},
    "FMF_nvoError": {"name": "Fehlermeldung", "ab_werk": False},
    "FMF_nvoFEST_flag": {"name": "Festbrennstoffbetrieb", "ab_werk": False},
    "FMF_nvoPrimStlng": {"name": "Stellung Primärluftklappe"},
    "FMF_nvoSekStlng": {"name": "Stellung Sekundärluftklappe"},
    "FMF_nvoStatus": {"name": "FMF-Status", "ab_werk": False},
    "FMF_nvoTBKist": {"name": "Brennkammertemperatur"},
    "FMF_nvoTIRist": {"name": "Platinentemperatur", "ab_werk": False},
    "FMF_nvoTKist": {"name": "Kesseltemperatur Ist"},
    "FMF_nvoTKRist": {"name": "Kesselrücklauftemperatur"},
    "FMF_nvoTRGist": {"name": "Abgastemperatur"},
    "FMx_status": {"name": "Betriebszustand", "ab_werk": False},
    "FS_nciCO2": {"name": "Korrektur Brennstoff", "ab_werk": False},
    "FS_nviMsumFill": {"name": "Pelletsbefüllung", "ab_werk": False},
    "FS_nvoAvgTb_Tk": {"name": "Brennkammertemperatur Mittelwert"},
    "FS_nvoMotor": {"name": "Förderschnecke"},
    "FS_nvoRotation": {"name": "Förderschnecke Überwachung", "ab_werk": False},
    "FS_nvoTaus": {"name": "Förderschnecke Pausenzeit", "ab_werk": False},
    "FS_nvoTein": {"name": "Förderschnecke Laufzeit", "ab_werk": False},
    "FWN_nvoRFP": {"name": "Rücklaufpumpe"},
    "FWN_RT2Clean": {"name": "Restlaufzeit bis Hauptreinigung", "state_class": "measurement"},
    "FWN_RT2ClnFakt": {"name": "Faktor Hauptreinigung", "ab_werk": False},
    "FWN_RT2Deash": {"name": "Restlaufzeit bis Reinigung", "state_class": "measurement"},
    "FWN_RT2Maintn": {"name": "Restlaufzeit bis Wartung", "state_class": "measurement"},
    "GB_nviNSpuel": {"name": "Gebläsedrehzahl Vorspülen"},
    "HMX_eeBetrStd": {
        "name": "Betriebsstunden",
        "state_class": "total_increasing",
        "kanonisch": "operating_hours",
    },
    "HMX_eeNbrAnhz": {"name": "Anzahl Anheizungen", "state_class": "total_increasing"},
    "HMX_nviLstgSoll": {"name": "Kesselleistung Vorgabe"},
    "HMX_nviTKist": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "HMX_nviTKneustrt": {"name": "Kesseltemperatur Soll Neustart"},
    "HMX_nviTKRist": {"name": "Kesselrücklauftemperatur (Bus-Eingang)"},
    "HMX_nviTKsoll": {"name": "Kesseltemperatur Soll (Bus-Eingang)"},
    "HMX_nviTRGist": {"name": "Abgastemperatur (Bus-Eingang)"},
    "HMX_nvoFEST_flag": {"name": "Festbrennstoffbetrieb", "ab_werk": False},
    "HMX_nvoLstgSoll": {"name": "Kesselleistung Soll"},
    "HMX_nvoLzKlein": {"name": "Laufzeit Kleinlast", "state_class": "total_increasing"},
    "HMX_nvoLzMittel": {"name": "Laufzeit Mittellast", "state_class": "total_increasing"},
    "HMX_nvoLzNenn": {"name": "Laufzeit Nennlast", "state_class": "total_increasing"},
    "HMX_nvoNbrAnhz": {"name": "Anzahl Anheizungen", "state_class": "total_increasing"},
    "HMX_nvoTKist": {"name": "Kesseltemperatur Ist"},
    "HSM_nviTK": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "HSM_nviTKmin": {"name": "Minimale Kesseltemperatur (Bus-Eingang)"},
    "HSM_nvoPump1": {"name": "Pumpe Heizkreis 1"},
    "HSM_nvoPump2": {"name": "Pumpe Heizkreis 2"},
    "KAS_nviRequest": {"name": "Anforderung Kaskade (Bus-Eingang)"},
    "KAS_nviStatus": {"name": "FMF-Status (Bus-Eingang)"},
    "KAS_nvoRequest": {"name": "Kaskadenstatus", "ab_werk": False},
    "KAS_nvoStatus": {"name": "Meldung an Kaskade", "ab_werk": False},
    "KMX_nviDlyOffTmr": {"name": "Ausschaltverzögerung"},
    "KMX_nviDlyOnTmr": {"name": "Einschaltverzögerung"},
    "KMX_nvoPmpLvl": {"name": "Stellgrad Pumpe"},
    "KMX_nvoPwrWez": {"name": "Leistung Einzelkessel"},
    "KMX_nvoState": {"name": "Kaskadenstatus", "ab_werk": False},
    "KMX_nvoTPA": {"name": "Puffertemperatur Austritt"},
    "KMX_nvoTPE": {"name": "Puffertemperatur Eintritt"},
    "KMX_nvoWez": {"name": "Verfügbarkeit Wärmeerzeuger", "ab_werk": False},
    "LPC_nvoState": {"name": "Druckschalter", "ab_werk": False},
    "M_nvoMode": {"name": "Betriebsphase Mischerkreis", "ab_werk": False},
    "M_nvoTVsoll": {"name": "Vorlauftemperatur Soll Mischerkreis"},
    "MSX_nviTksoll": {"name": "Kesseltemperatur Soll (Bus-Eingang)"},
    "MSX_nvoBetriebPh": {"name": "Betriebsphase", "ab_werk": False},
    "MSX_nvoError": {"name": "Störcode", "ab_werk": False},
    "MSX_nvoFlammenfu": {"name": "Ionisationsspannung"},
    "MSX_nvoGeblaeseI": {"name": "Gebläsedrehzahl"},
    "MSX_nvoGeblaeseS": {"name": "Gebläsedrehzahl Soll"},
    "MSX_nvoKaminfeg": {"name": "Kaminkehrerfunktion", "ab_werk": False},
    "MSX_nvoLeistung": {"name": "Kesselleistung"},
    "MSX_nvoOelFPump": {"name": "Ölförderpumpe"},
    "MSX_nvoPTFrost": {"name": "Kesseltemperatur Frostschutz", "ab_werk": False},
    "MSX_nvoPTKaus": {"name": "Maximale Kesseltemperatur", "ab_werk": False},
    "MSX_nvoPTKesselS": {"name": "Kesseltemperatur Sollwert extern"},
    "MSX_nvoPTkmin": {"name": "Minimale Kesseltemperatur", "ab_werk": False},
    "MSX_nvoReglFreig": {"name": "Externe Regleranforderung", "ab_werk": False},
    "MSX_nvoTAbgas": {"name": "Abgastemperatur"},
    "MSX_nvoTk": {"name": "Kesseltemperatur Ist"},
    "MSX_nvoTKBrOff": {"name": "Kesseltemperatur Brenner aus", "ab_werk": False},
    "MSX_nvoTKBrOn": {"name": "Kesseltemperatur Brenner ein", "ab_werk": False},
    "MSX_nvoTSTB": {"name": "Kesseltemperatur Sicherheitstemperaturbegrenzer"},
    "MSX_nvoTVormKam": {"name": "Temperatur Vormischkammer"},
    "MSX_nvoTZuluft": {"name": "Zulufttemperatur"},
    "MSX_nvoVormKHeiz": {"name": "Heizung Vormischkammer"},
    "MSX_nvoZuendung": {"name": "Zündung"},
    "NIC_nvoAvgVal": {"name": "Brennkammertemperatur Mittelwert"},
    "NIC_nvoValue": {"name": "Brennkammertemperatur"},
    "nviBwEnergyHold": {"name": "EnergyHold Warmwasser (Bus-Eingang)"},
    "nviCtrlMode": {"name": "Betriebswahl (Bus-Eingang)"},
    "nviEnergyMode": {"name": "Betriebsart Wärmeerzeuger Gruppe 1 (Bus-Eingang)"},
    "nviError": {"name": "Störcode (Bus-Eingang)"},
    "nviRelais3": {"name": "Lambdasonde Heizung"},
    "nviTRIACAusgang": {"name": "Drehzahlregelung"},
    "nviWE_ModeGp1": {"name": "Betriebsart Wärmeerzeuger Gruppe 1 (Bus-Eingang)"},
    "nviWE_ModeGp2": {"name": "Betriebsart Wärmeerzeuger Gruppe 2 (Bus-Eingang)"},
    "nviWE_ModeGp3": {"name": "Betriebsart Wärmeerzeuger Gruppe 3 (Bus-Eingang)"},
    "nviWE_ModeGp4": {"name": "Betriebsart Wärmeerzeuger Gruppe 4 (Bus-Eingang)"},
    "nviWvEnergyHold": {"name": "EnergyHold Heizkreise (Bus-Eingang)"},
    "nvoBwEnergyHold": {"name": "EnergyHold Warmwasser", "ab_werk": False},
    "nvoCtrlMode": {"name": "Betriebswahl", "ab_werk": False},
    "nvoError": {"name": "Störcode", "ab_werk": False},
    "nvoFehlercode": {"name": "Störcode Lambdasonde", "ab_werk": False},
    "nvoHeizstrom": {"name": "Heizstrom Lambdasonde"},
    "nvoLambda_mV": {"name": "Lambdasonde Spannung"},
    "nvoLambda_O2": {"name": "Sauerstoffgehalt"},
    "nvoLps": {"name": "Druckschalter", "ab_werk": False},
    "nvoOprMode": {"name": "Betriebsphase", "ab_werk": False},
    "nvoWE_ModeGp1": {"name": "Betriebsart Wärmeerzeuger Gruppe 1", "ab_werk": False},
    "nvoWE_ModeGp2": {"name": "Betriebsart Wärmeerzeuger Gruppe 2", "ab_werk": False},
    "nvoWE_ModeGp3": {"name": "Betriebsart Wärmeerzeuger Gruppe 3", "ab_werk": False},
    "nvoWvEnergyHold": {"name": "EnergyHold Heizkreise", "ab_werk": False},
    "OX_nviB1Timer": {"name": "Zeit Brennerstufe 1 (Bus-Eingang)"},
    "OX_nviB2Timer": {"name": "Zeit Brennerstufe 2 (Bus-Eingang)"},
    "OX_nviTKist": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "OX_nviTKsoll": {"name": "Kesseltemperatur Soll (Bus-Eingang)"},
    "OX_nvoB1": {"name": "Brennerstufe 1"},
    "OX_nvoB2": {"name": "Brennerstufe 2"},
    "OX_nvoError": {"name": "Störcode", "ab_werk": False},
    "OX_nvoSecB1": {"name": "Laufzeit Brennerstufe 1", "ab_werk": False},
    "OX_nvoSecB2": {"name": "Laufzeit Brennerstufe 2", "ab_werk": False},
    "OXY_nviError": {"name": "Störcode Lambdasonde (Bus-Eingang)"},
    "OXY_nviHeatCur": {"name": "Heizstrom Lambdasonde"},
    "OXY_nviValRaw": {"name": "Lambdasonde Spannung"},
    "OXY_nviValue": {"name": "Sauerstoffgehalt"},
    "PCL_nviTsollFb": {"name": "Kesseltemperatur Soll Rückmeldung"},
    "PLK_nvoActPoint": {"name": "Stellung Primärluftklappe"},
    "PMPC_nvoCtrl": {"name": "Pumpensteuerung Status", "ab_werk": False},
    "PMPC_nvoPmpCont": {"name": "Pumpe Stellgrad"},
    "PMPC_nvoPmpDisc": {"name": "Pumpe"},
    "PMPC_nvoStpt": {"name": "Pumpe Solltemperatur"},
    "PMPC_nvoTk": {"name": "Pumpe Isttemperatur"},
    "PMX_CntLong": {"name": "Anzahl lange Ausbrände", "ab_werk": False},
    "PMX_CntLowTb": {"name": "Brennkammertemperatur zu tief (Anzahl)", "ab_werk": False},
    "PMX_CntShort": {"name": "Anzahl kurze Ausbrände", "ab_werk": False},
    "PMX_nviFromPzs": {"name": "Steuerung Pelletszuführung (Bus-Eingang)"},
    "PMX_nviTKist": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "PMX_nviTKRist": {"name": "Kesselrücklauftemperatur (Bus-Eingang)"},
    "PMX_nviTKsoll": {"name": "Kesseltemperatur Soll (Bus-Eingang)"},
    "PMX_nviTRGist": {"name": "Abgastemperatur (Bus-Eingang)"},
    "PMX_nvoLps": {"name": "Druckschalter", "ab_werk": False},
    "PMX_nvoToPzs": {"name": "Steuerung Pelletszuführung", "ab_werk": False},
    "PMX_state": {"name": "Zustand Brenner", "ab_werk": False},
    "PMX_Status": {"name": "FMP-Status", "ab_werk": False},
    "PZS_nviFromPmx": {"name": "Steuerung Brenner (Bus-Eingang)"},
    "PZS_nviStart": {"name": "Freigabe Beginn (Bus-Eingang)"},
    "PZS_nviStop": {"name": "Freigabe Ende (Bus-Eingang)"},
    "PZS_nvoToPmx": {"name": "Steuerung Brenner", "ab_werk": False},
    "PZS_status": {"name": "Betriebszustand Pelletszuführung", "ab_werk": False},
    "RC_nviError": {"name": "Störcode Bediengerät (Bus-Eingang)"},
    "RC_nviSolarEnrgy": {"name": "Solarertrag (Bus-Eingang)"},
    "RC_nviSolarTemp": {"name": "Kollektoraustrittstemperatur (Bus-Eingang)"},
    "RC_nvoBoilSetPt": {"name": "Warmwassertemperatur Soll"},
    "RC_nvoMode": {"name": "Betriebsart Bediengerät", "ab_werk": False},
    "RC_nvoSpaceTemp": {"name": "Raumtemperatur"},
    "RUE_cntEntaZue": {"name": "Störungen Warmstart", "ab_werk": False},
    "RUE_cntError": {"name": "Störungen Entaschung", "ab_werk": False},
    "RUE_status": {"name": "Zustand Entaschung", "ab_werk": False},
    "SLK_nvoActPoint": {"name": "Stellung Sekundärluftklappe"},
    "SND_nvoPosition": {"name": "Stellung Sondenumschaltung"},
    "SO_nviTbsoll": {"name": "Warmwassertemperatur Soll (Bus-Eingang)"},
    "SO_nviTPU": {"name": "Puffer unten (Bus-Eingang)"},
    "SO_nviTSA": {"name": "Kollektoraustrittstemperatur"},
    "SO_nviTSE": {"name": "Kollektoreintrittstemperatur"},
    "SO_nviTWE": {"name": "Temperatur Solarspeicher"},
    "SO_nvoDayEnergy": {"name": "Solarertrag heute"},
    "SO_nvoEnergy": {"name": "Solarertrag"},
    "SO_nvoPump": {"name": "Solarpumpe"},
    "SO_nvoTSA": {"name": "Kollektoraustrittstemperatur"},
    "SO_nvoTSAmax": {"name": "Kollektoraustrittstemperatur Maximum", "ab_werk": False},
    "SO_nvoUlv2": {"name": "Umschaltventil"},
    "SQZ_nviRunTime": {"name": "Laufzeit Sequenzumschaltung (Bus-Eingang)"},
    "SQZ_nvoSequenz": {"name": "Reihenfolge Wärmeerzeuger", "ab_werk": False},
    "ST_nvoTurbine": {"name": "Saugturbine"},
    "TK_nvoAvgVal": {"name": "Kesseltemperatur Mittelwert"},
    "TK_nvoRist": {"name": "Kesselrücklauftemperatur"},
    "TVB_nvoValue": {"name": "Temperatur Schneckenrohr"},
    "U_nviTIist": {"name": "Raumtemperatur (Bus-Eingang)"},
    "U_nviTIsoll": {"name": "Raumtemperatur Soll (Bus-Eingang)"},
    "U_nviTVist": {"name": "Vorlauftemperatur (Bus-Eingang)"},
    "U_nviTVsoll": {"name": "Vorlauftemperatur Soll (Bus-Eingang)"},
    "U_nvoPump": {"name": "Pumpe Heizkreis"},
    "U_nvoTVsoll": {"name": "Vorlauftemperatur Soll"},
    "WET_nviTsollFb": {"name": "Kesseltemperatur Soll Rückmeldung"},
    "WET_nvoFaStpt": {"name": "Kesseltemperatur Soll (Feuerungsautomat)"},
    "WET_nvoIntTsoll": {"name": "Kesseltemperatur Soll intern"},
    "WM_nviExtStpt": {"name": "Kesseltemperatur Sollwert extern"},
    "WM_nviTkx": {"name": "Temperatur Weiche"},
    "WM_nvoPwrStpt": {"name": "Leistung Soll"},
    "WM_nvoTkxStpt": {"name": "Sollwert Kaskade"},
    "WVF_nviFBflag": {"name": "Festbrennstoffbetrieb (Bus-Eingang)"},
    "WVF_nviFBOGdt": {"name": "Sperrzeit Umschaltventil (Bus-Eingang)"},
    "WVF_nviMode": {"name": "Betriebsart Verteiler (Bus-Eingang)"},
    "WVF_nviStaFmf": {"name": "FMF-Status (Bus-Eingang)"},
    "WVF_nviTEsoll": {"name": "Kesseltemperatur Soll (Bus-Eingang)"},
    "WVF_nviTiBlockWp": {"name": "Blockierzeit Festbrennstoffbetrieb (Bus-Eingang)"},
    "WVF_nviTiSperr": {"name": "Sperrzeit Umschaltventil (Bus-Eingang)"},
    "WVF_nviTiStaUsa": {"name": "Sperrzeit Umschaltventil (Bus-Eingang)"},
    "WVF_nviTiStaWe": {"name": "Sperrzeit Festbrennstoffbetrieb (Bus-Eingang)"},
    "WVF_nviTiUlvPos": {"name": "Stellzeit Umschaltventil (Bus-Eingang)"},
    "WVF_nviTK": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "WVF_nviTKext": {"name": "Kesseltemperatur Ist (Bus-Eingang)"},
    "WVF_nviTPOmin": {"name": "Puffer oben Minimum (Bus-Eingang)"},
    "WVF_nviTRG": {"name": "Abgastemperatur (Bus-Eingang)"},
    "WVF_nviUmschverz": {"name": "Sperrzeit Umschaltventil (Bus-Eingang)"},
    "WVF_nviZeitGdt": {"name": "Sperrzeit Festbrennstoffbetrieb (Bus-Eingang)"},
    "WVF_nvoBwEngyHld": {"name": "EnergyHold Warmwasser", "ab_werk": False},
    "WVF_nvoEngyHldBw": {"name": "EnergyHold Warmwasser", "ab_werk": False},
    "WVF_nvoEngyHldHk": {"name": "EnergyHold Heizkreise", "ab_werk": False},
    "WVF_nvoFaTsoll": {"name": "Kesseltemperatur Soll (Feuerungsautomat)"},
    "WVF_nvoFbFlag": {"name": "Festbrennstoffbetrieb", "ab_werk": False},
    "WVF_nvoFmfMode": {"name": "Betriebsart Wärmeerzeuger Gruppe 2", "ab_werk": False},
    "WVF_nvoKxMode": {"name": "Betriebsart Wärmeerzeuger Gruppe 1", "ab_werk": False},
    "WVF_nvoMode": {"name": "Betriebswahl", "ab_werk": False},
    "WVF_nvoPKsoll": {"name": "Kesselleistung Soll"},
    "WVF_nvoTsollFa": {"name": "Kesseltemperatur Soll (Feuerungsautomat)"},
    "WVF_nvoWvEngyHld": {"name": "EnergyHold Heizkreise", "ab_werk": False},
    "ZG_nvoHeat": {"name": "Zündung Heizung"},
    "ZG_nvoVent": {"name": "Zündung Gebläse"},
}


# Begriffe, die auch ohne den Bus-Schalter aus dem Adressraum kommen. Ob eine
# Anlage ihre Heizkreispumpe als Datenpunkt führt, hängt am Modul; ohne sie
# fehlte im Schaubild ein Bauteil, das es gibt. Neue Zeilen nur zum Aufbau.
GRUNDUMFANG: frozenset[str] = frozenset(
    {
        # Aufbau: die Bauteile, die das Schaubild zeichnet.
        "circuit_pump",
        "mixer_position",
        "dhw_charge_pump",
        "dhw_circulation_pump",
        "pump_speed",
        # Temperaturen, ohne die ein gezeichnetes Bauteil leer bliebe.
        "buffer_top",
        "buffer_bottom",
        "flow_temperature",
        "dhw_temperature",
        "dhw_circulation_temperature",
        # Kernmesswerte des Wärmeerzeugers.
        "boiler_temperature",
        "boiler_power",
        "flue_gas_temperature",
        "combustion_chamber_temperature",
    }
)


def im_grundumfang(kanonisch: str | None) -> bool:
    """Ob ein Begriff auch ohne den Bus-Schalter angelegt wird."""
    return kanonisch in GRUNDUMFANG


# Typen des LonMark-Standards. Sie stehen an jedem Eintrag als `snvtName` und
# sagen, **was für eine Größe** der Wert ist – ohne dass sein Name bekannt sein
# muss. Im Abzug tragen 161 von 201 Einträgen einen. Das ist die automatische
# Hälfte der Erschließung: Einheit und Statistik kommen von hier, der Begriff
# aus `LON_NAMEN`.
#
# `verwaltung` heißt: kein Messwert, sondern Innenleben des Bus.
SNVT_TYPEN: dict[str, dict] = {
    "SNVT_temp_p": {"unit": "°C"},
    "SNVT_temp": {"unit": "°C"},
    "SNVT_lev_cont": {"unit": "%"},
    "SNVT_lev_percent": {"unit": "%"},
    "SNVT_rpm": {"unit": "rpm"},
    "SNVT_mass_kilo": {"unit": "kg", "state_class": "measurement"},
    "SNVT_time_hour": {"unit": "Std"},
    "SNVT_time_min": {"unit": "min"},
    "SNVT_time_sec": {"unit": "s"},
    "SNVT_power_kilo": {"unit": "kW"},
    "SNVT_amp": {"unit": "A"},
    "SNVT_amp_mil": {"unit": "mA"},
    "SNVT_volt_mil": {"unit": "mV"},
    # Ein Zähler zählt nach oben – ohne Statistikklasse führt der Rekorder
    # keinen Langzeitverlauf.
    "SNVT_count": {"state_class": "total_increasing"},
    # Zustandsbericht des Knotenobjekts: `in_alarm`, `comm_failure`,
    # `out_of_service` und weitere Bits. Kein Messwert, aber die einzige
    # Auskunft mancher Knoten über sich selbst – deshalb Diagnose statt
    # Wegwerfen. Am Bedienteil ist es der einzige Eintrag überhaupt.
    "SNVT_obj_status": {"diagnose": True},
    "SNVT_state": {"diagnose": True},
    # Reines Innenleben: ein Dateiverzeichnis und ein Anforderungs-Eingang.
    # Beide tragen für niemanden etwas bei.
    "SNVT_address": {"verwaltung": True},
    "SNVT_obj_request": {"verwaltung": True},
}


def snvt(snvt_name: str | None) -> dict:
    """Was der LonMark-Typ über einen Wert sagt. Leer, wenn er unbekannt ist."""
    return SNVT_TYPEN.get(str(snvt_name or "").strip(), {})


# Die Ungültig-Marken des Standards. Ein nicht angeschlossener Fühler meldet
# nicht „nichts", sondern den größten darstellbaren Wert seines Typs:
# 0x7FFF bei 0,01 °C Auflösung ergibt 327,67, 0xFFFF bei 0,0025 % ergibt
# 163,835. An der eigenen Anlage standen so vier Pufferfühler und zwei
# Raumtemperaturen – als Messwert gelesen ein Alarm ohne Anlass.

# Am unteren Ende dasselbe: -274,0 und -3276,8 sind die Kleinstwerte der
# Temperaturtypen und liegen unter dem absoluten Nullpunkt.
UNGUELTIG = (327.67, 163.835, 3276.7, -274.0, -3276.8)

# Ältere Fernsteller melden einen defekten Raumfühler als −51 °C. Die Marke gilt nur für
# Temperaturen; bei anderen Größen kann −51 ein echter Wert sein.
UNGUELTIG_TEMPERATUR = (-51.0,)


# Wie weit ein Wert von der Marke abweichen darf und sie trotzdem meint. Über
# den lookup-Endpunkt kommt dieselbe Marke auf eine Stelle gekürzt (327,6), und
# keiner der Messwerte dahinter erreicht diesen Bereich je im Betrieb.
UNGUELTIG_TOLERANZ = 0.1


def ungueltig(wert, temperatur: bool = False) -> bool:
    """Ob ein Rohwert eine Ungültig-Marke trägt; ``temperatur`` nimmt die Fühlermarke dazu."""
    try:
        zahl = float(str(wert).strip())
    except (TypeError, ValueError):
        return False
    marken = UNGUELTIG + UNGUELTIG_TEMPERATUR if temperatur else UNGUELTIG
    return any(abs(zahl - marke) < UNGUELTIG_TOLERANZ for marke in marken)


def _rumpf(nv_name: str | None) -> str:
    """Der Name als Kennungsteil: klein, ohne Sonderzeichen."""
    return re.sub(r"[^a-z0-9]+", "-", str(nv_name or "").lower()).strip("-")


# Rückweg vom Kennungsteil zum kanonischen Schlüssel. Gebraucht von
# `kanonisch.schluessel`: Schaubild und Kennwerte kennen nur die `unique_id`
# einer Entität, nicht den Deskriptor, aus dem sie entstanden ist.
_RUMPF_ZU_SCHLUESSEL = {
    _rumpf(name): eintrag["kanonisch"]
    for name, eintrag in LON_NAMEN.items()
    if eintrag.get("kanonisch")
}


def schluessel_aus_kennung(unique_id: str | None) -> str | None:
    """Der kanonische Schlüssel einer Netzwerkvariablen aus ihrer Kennung.

    Die Kennung lautet `<neuronId>-nv-<ebene>-<index>-<name>`. Ebene und Index
    fallen weg, der Name entscheidet. Ein indizierter Name trägt seinen Index
    hinten (`lx-nvopump-0`) – für die Bedeutung zählt er nicht, für die
    Unterscheidung der Kreise schon.
    """
    if not unique_id or "-nv-" not in str(unique_id):
        return None
    teile = str(unique_id).split("-nv-", 1)[1].split("-")
    if len(teile) < 3:
        return None
    rumpf = "-".join(teile[2:])
    if (treffer := _RUMPF_ZU_SCHLUESSEL.get(rumpf)) is not None:
        return treffer
    kopf, _, letztes = rumpf.rpartition("-")
    return _RUMPF_ZU_SCHLUESSEL.get(kopf) if letztes.isdigit() else None


def kennungsteil(nv_name: str | None, menu_id: str, index) -> str:
    """Der Teil der Kennung, der eine Netzwerkvariable unterscheidbar macht.

    **Warum nicht die Adresse.** Eine Kennung aus vier Zahlen liest
    `kanonisch.gnmn` als Datenpunktadresse: Aus `…-32-0-7-0` würde `0/7`, die
    Kesseltemperatur – an einer Netzwerkvariablen, die nichts damit zu tun
    hat. Schaubild und Kennwerte hingen sich daran. Der Name unterbricht den
    Zahlenlauf und ist zugleich das Beständigere: Er benennt den
    Funktionsblock, während der Index von der Firmware vergeben wird.
    """
    rumpf = _rumpf(nv_name)
    return f"nv-{menu_id}-{index}-{rumpf}" if rumpf else f"nv-{menu_id}-{index}"


def ab_werk(eintrag: dict | None) -> bool:
    """Ob ein Eintrag ab Werk eingeschaltet sein darf: benannt und nicht ausdrücklich aus."""
    return bool(eintrag) and eintrag.get("ab_werk", True)


def ist_eingang(nv_name: str | None) -> bool:
    """Ob der Name einen Bus-**Eingang** benennt (`nvi`) statt einen Ausgang.

    Ein Knoten führt dieselbe Größe zweimal: als Ausgang, den er meldet, und
    als Eingang, den er von einem anderen Knoten bekommt. `WET_nviTist` und
    `WET_nvoTist` standen im Abzug beide auf 78,27 °C. Beide ab Werk zu lesen
    kostet die Anlage jede Stunde Anfragen für Zahlen, die schon dastehen –
    der Eingang wird deshalb angelegt, aber nicht eingeschaltet.
    """
    rumpf = _INDEX.sub(r"\g<name>", str(nv_name or "").strip())
    return rumpf.rsplit("_", 1)[-1].lower().startswith("nvi")


def zuordnen(nv_name: str | None) -> dict | None:
    """Kuratierter Eintrag zu einem Namen aus dem LON-Adressraum.

    Gibt ``None`` zurück, wenn der Name nicht in der Tabelle steht – dann
    bleibt es beim Namen der Anlage. Der Index in eckigen Klammern zählt den
    Kreis; er gehört zum Namen, nicht zur Bedeutung, und wird für den
    Tabellenzugriff abgeschnitten.

    Der Takt steht nur dort, wo die Tabelle ihn nennt. Sonst fehlt er
    absichtlich: Die Einstufung aus Einheit, Typ und Zustandsklasse ist die
    allgemeine Regel des Clients, und eine Tabelle mit Vorgabewert für jeden
    Eintrag würde sie für den ganzen LON-Raum abschalten.
    """
    if not nv_name:
        return None
    rest = str(nv_name).strip()
    index = None
    if treffer := _INDEX.match(rest):
        rest = treffer["name"]
        index = int(treffer["index"])
    eintrag = LON_NAMEN.get(rest)
    if eintrag is None:
        return None
    ergebnis = dict(eintrag)
    if index is not None:
        ergebnis["name"] = f"{eintrag['name']} {index + 1}"
    return ergebnis
