---
titel: Connection to the boiler
beschreibung: Connect the LON bridge to the terminals of the LON bus.
lonbridge: true
kennung: anschluss
sprache: en
---

# Connection to the boiler

## Safety

- **There is mains voltage inside the boiler and the controller.** An electrician or your heating engineer does the wiring,
  with the heating system and the bridge disconnected from power.
- **The bridge is connected to the bus of the controller.** A transmitter that hangs can block the bus and put the heating
  system into a fault. Do not turn the transmitter on for the first time on a frosty day. If the heating system runs normally with it, the transmitter can stay on with the ESP32 board.
- **The M5Stack Core2 is only meant for trying things out.** It has no timeout circuit, so do not leave its transmitter on
  unattended. Without the [conversion](bridge#m5stack-core2), do not turn it on at all.
- **If the heating system reports a fault,** unplug the power supply of the bridge and then its LON cable. Do not cut the
  power of the boiler while it is burning.
- **Warranty:** modifications by unauthorised companies can void the warranty. You build and run the bridge at your own
  risk.
- **Home network only:** the bridge transmits without encryption. Do not make it reachable from the internet.

## Terminals

{% include lon_klemme.html %}

Go by the wiring diagram of your boiler and the labels on the terminals, not by number or wire colour.

| Boiler | Block | Terminals |
|---|---|---|
| [PuroWIN](https://www.windhager.com/fileadmin/PDF_Documents/Bedienungsanleitungen/Montageanleitung_PuroWIN-DELUXE.pdf) | `-X5` | 1: 12V<br>2: GND<br>3: LON A<br>4: LON B |
| [BioWIN 2 Touch](https://documents.unidomo.de/de/Bedienungsanleitung/Windhager/Windhager-1090147860.pdf) | `-XB`, in newer diagrams `-XB1` | 1: +12V<br>2: GND<br>3: LON+<br>4: LON− |
| [BioWIN 2 DELUXE 382 to 632](https://www.windhager.com/fileadmin/user_upload/023963_06_MA_BioWIN2_DELUXE_382-632_DE_7pdf.pdf) | `-XB1` | 1: +12V<br>2: GND<br>3: LON A<br>4: LON B |
| FireWIN | `-XV` in the boiler<br>`-XZ` at the suction turbine | 6 and 7: GND<br>8: LON+<br>9: LON−<br>10 and 11: 12V |

For all other boilers, the terminals are not listed here yet. The details come from the installation manuals, which are in
German, and have not been tried out.

- **LogWIN Klassik:** the [wiring diagram in
  French](https://www.windhager.com/fileadmin/PDF_Documents/Bedienungsanleitungen/Franz%C3%B6sisch/BA_FR_LogWIN-Klassik_11.2024.pdf)
  only shows connectors for LON and no free terminal.
- **ModA and ModB:** these terminals carry Modbus. Do not connect the bridge there, even if the block has the same
  name.
- **120 Ω resistor:** there is often one between LON A and LON B from the factory. Leave it in place when you connect the
  bridge. If there is none, do not add one.
  - It terminates the end of the LON bus. When a controller is added, the end is at its module, and the installation manual
    has the resistor at the boiler removed. The short cable of the bridge does not move the end.
  - This is derived from the installation manuals and has not been tried on a boiler yet.
- **Terminals in use:** a terminal that already holds a wire or the resistor must be approved for two conductors. The
  installation manuals do not say whether it is, the data sheet of the terminal does. If it is not approved, do not
  connect the bridge.

## Connect the bridge
{: #connect}

Have the wiring diagram of the boiler, the labelled LON cable, the [power supply](bridge#esp32-board) and the name and password of the bridge ready.

1. Take the boiler out of operation as described in its operating manual and wait until the fire is out.
   - **PuroWIN:** select the service burnout (“Serviceausbrand”). This takes up to an hour.
   - **LogWIN and other log boilers:** do not add any more wood, and only turn the boiler off once it shows “Standby”. On
     the LogWIN, the fan otherwise stops immediately, which can damage the boiler, see its [operating manual in German, page
     14](https://www.windhager.com/fileadmin/PDF_Documents/Produktprospekte/Bedienungsanleitung_Logwin_Klassik.pdf).
2. Disconnect every supply: the boiler, the controller modules, the agitator or suction feed and any other boiler on the same
   bus. Secure them against being switched back on and check that they are dead. Unplug the power supply of the bridge as well.
3. Mount the enclosure on the outside of the boiler, away from mains voltage and hot parts. If a 30 cm cable does not
   reach the outside, do not connect the bridge.
4. Connect the three wires according to the labels: GND to GND, A to LON A or LON+, B to LON B or LON−. If the labels do not
   match the wiring diagram, do not connect the bridge. No wire of the bridge goes to 12 V. Existing wires and the
   resistor stay where they are.
5. Keep the cable away from 230 V wiring, protect it from sharp edges where it leaves the boiler and secure both ends
   against pulling.
6. Close the casing of the boiler.
7. Plug the LON cable into the bridge, then its own USB power supply. Do not power it from the 12 V of the bus, a computer, a
   router or a USB hub.
8. Turn the heating system on and check that it starts without a fault.
9. On the [bridge page](#turn-the-transmitter-on), check that “LON bus detected” is shown under “Heating system”.

## Turn the transmitter on

1. In your home network, open the bridge page, for example `http://heatnexus-lon-1a2b.local`, and sign in as `admin`
   with its password.
2. Wait until “LON bus detected” appears under “Heating system”. If the heating system is running without a fault, click
   “Turn on transmitter”. The first time, the bridge listens for another ten minutes and only transmits after that.
3. The remaining time is shown under “Transmitter”. You can close the page until then. Open it again afterwards, and it
   searches for devices. Once “Heating system” is ticked off and your boiler is shown next to it, check at the boiler that it
   runs without a fault.

{% include bild.html name="lon-seite" zusatz="_en" breite=420 hoehe=567 alt="Bridge page: LON bus detected, with the button “Turn on transmitter” below" %}

If the bridge receives nothing or finds no device, see [Troubleshooting](troubleshooting#on-the-lon-bus).
