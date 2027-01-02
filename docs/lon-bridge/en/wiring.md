---
titel: Connection to the boiler
beschreibung: Connect the LON bridge to the terminals of the LON bus.
lonbridge: true
kennung: anschluss
sprache: en
---

# Connection to the boiler

A qualified person connects the bridge. After that, you turn the transmitter on and stay at the boiler while you do so.

## Safety

- **There is mains voltage inside the boiler and the controller.** Work there belongs in the hands of an
  electrician or your heating engineer. Disconnect the heating system and the bridge from power before wiring.
- **The bridge is connected to the bus of the controller.** A transmitter that hangs can block the bus and put the
  heating system into a fault. The first time, only turn the transmitter on while you are standing next to it, and
  not on a frosty day. If the heating system runs normally, you may leave the transmitter on with the
  ESP32 board.
- **The M5Stack Core2 is only meant for trying things out.** It has no timeout circuit. Turn the transmitter off again
  before you leave. If the COMMU module has not been converted, leave the transmitter off. On the Core2, the [bottom with
  the battery](bridge#m5stack-core2) must be removed, otherwise the bridge keeps running without the power supply.
- **If in doubt, unplug it.** If the heating system reports a fault, unplug the power supply of the bridge. Then
  follow the operating manual of the boiler. Do not cut its power while it is burning. If the fault remains, the
  qualified person has to take the bridge off the bus.
- **Warranty:** modifications by unauthorised companies can void the warranty. Ask Windhager or your heating
  engineer first.
- **Home network only:** the bridge transmits without encryption. Do not make it reachable from the internet.

## Before the appointment

- Ask Windhager whether the [120 Ω resistor](#terminals) has to be removed on your boiler and whether it has to go back in
  if the bridge is removed later. Mention that the bridge uses a cable shorter than 30 cm and has no termination resistor of
  its own. The bridge must not be connected until this is clear.
- Have the wiring diagram of the boiler, the [power supply](bridge#esp32-board) and the name and password of the bridge ready.
- Show this page to the qualified person.

## Terminals

{% include lon_klemme.html %}

Go by the wiring diagram of your boiler and the labels on the terminals, not by number or wire colour. Without a wiring
diagram, ask your heating engineer instead of guessing.

| Boiler | Block | Terminals |
|---|---|---|
| [PuroWIN](https://www.windhager.com/fileadmin/PDF_Documents/Bedienungsanleitungen/Montageanleitung_PuroWIN-DELUXE.pdf) | `-X5` | 1: 12V<br>2: GND<br>3: LON A<br>4: LON B |
| [BioWIN 2 Touch](https://documents.unidomo.de/de/Bedienungsanleitung/Windhager/Windhager-1090147860.pdf) | `-XB`, in newer diagrams `-XB1` | 1: +12V<br>2: GND<br>3: LON+<br>4: LON− |
| [BioWIN 2 DELUXE 382 to 632](https://www.windhager.com/fileadmin/user_upload/023963_06_MA_BioWIN2_DELUXE_382-632_DE_7pdf.pdf) | `-XB1` | 1: +12V<br>2: GND<br>3: LON A<br>4: LON B |
| FireWIN | `-XV` in the boiler<br>`-XZ` at the suction turbine | 6 and 7: GND<br>8: LON+<br>9: LON−<br>10 and 11: 12V |

For all other boilers, the terminals are not listed here yet. The details come from the installation manuals, which are in German, and have not been tried out.

- **LogWIN Klassik:** the [wiring diagram in
  French](https://www.windhager.com/fileadmin/PDF_Documents/Bedienungsanleitungen/Franz%C3%B6sisch/BA_FR_LogWIN-Klassik_11.2024.pdf)
  only shows connectors for LON and no free terminal.
- **ModA and ModB:** these terminals carry Modbus. Do not connect the bridge there, even if the block has the same
  name.
- **120 Ω resistor:** there is often one between LON A and LON B from the factory. According to Windhager, it has to be
  removed as soon as something is connected to the terminals. Whether this also applies to the short cable of the bridge
  is still open. If a controller is already connected there and no resistor is fitted, leave everything as it is.

## At the appointment
{: #connect}

These steps are for the qualified person.

1. Take the boiler out of operation as described in its operating manual and wait until the fire is out.
   - **PuroWIN:** select the service burnout (“Serviceausbrand”). This takes up to an hour.
   - **LogWIN and other log boilers:** do not add any more wood, and only turn the boiler off once it shows “Standby”. On
     the LogWIN, the fan otherwise stops immediately, which can damage the boiler, see its [operating manual in German, page
     14](https://www.windhager.com/fileadmin/PDF_Documents/Produktprospekte/Bedienungsanleitung_Logwin_Klassik.pdf).
2. Disconnect every supply: the boiler, the controller modules, the agitator or suction feed and any other boiler on the same
   bus. Secure them against being switched back on and check that they are dead. Unplug the power supply of the bridge as well.
3. Mount the enclosure on the outside of the boiler, away from mains voltage and hot parts. If a 30 cm cable does not
   reach the outside, do not connect the bridge.
4. Remove the 120 Ω resistor if Windhager says it has to be removed, and keep it near the boiler.
5. Connect the three wires according to the labels: GND to GND, A to LON A or LON+, B to LON B or LON−. If the labels do not
   match the wiring diagram, do not connect the bridge. No wire of the bridge goes to 12 V.
   Existing wires stay connected. Only add the bridge if the terminal is approved for two wires.
6. Keep the cable away from 230 V wiring, protect it from sharp edges where it leaves the boiler and secure both ends
   against pulling.
7. Close the casing of the boiler.
8. Power the bridge from its own USB power supply, not from the 12 V of the bus and not through a computer, router or USB
   hub.
9. Turn the heating system on and check that it starts without a fault.

## Turn the transmitter on

1. In your home network, open the bridge page, for example `http://heatnexus-lon-1a2b.local`, and sign in as `admin`
   with its password.
2. Wait until “LON bus detected” appears under “Heating system”. If the heating system is running without a fault, click
   “Turn on transmitter”. The first time, the bridge listens for another ten minutes and only transmits after that.
3. Stay at the boiler until the transmitter is running. The remaining time is shown under “Transmitter”, and you can close
   the page in the meantime. Once you open it again, it searches for devices. It is done when “Heating system” is ticked off and
   your boiler is shown next to it. Only leave once the heating system still runs without a fault.

{% include bild.html name="lon-seite" zusatz="_en" breite=420 hoehe=567 alt="Bridge page: LON bus detected, with the button “Turn on transmitter” below" %}

If the bridge receives nothing or finds no device, see [Troubleshooting](troubleshooting#on-the-lon-bus).
