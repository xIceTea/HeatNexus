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
  before you leave. If the COMMU module has not been converted, leave the transmitter off.
- **If in doubt, unplug it.** If the heating system reports a fault, unplug the power supply of the bridge. Then
  follow the operating manual of the boiler. Do not cut its power while it is burning. If the fault remains, the
  qualified person has to take the bridge off the bus.
- **Warranty:** modifications by unauthorised companies can void the warranty. Ask Windhager or your heating
  engineer first.
- **Home network only:** the bridge transmits without encryption. Do not make it reachable from the internet.

## Before the appointment

- Ask Windhager whether the [120 Ω resistor](#terminals) has to be removed on your boiler and whether it has to go back in
  if the bridge is removed later. The bridge must not be connected until this is clear.
- Have the wiring diagram of the boiler, a USB power supply and the name and password of the bridge ready.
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

For all other boilers, the terminals are not listed here yet. The details come from the installation manuals and have not been
tried out.

- **ModA and ModB:** these terminals carry Modbus. Do not connect the bridge there, even if the block has the same
  name.
- **120 Ω resistor:** there is often one between LON A and LON B from the factory. According to Windhager, it has to be
  removed as soon as something is connected to the terminals. Whether this also applies to the short cable of the bridge
  is still open.

## At the appointment
{: #connect}

These steps are for the qualified person.

1. Turn the boiler off at its control panel and wait until the fire has burned out completely. This takes up to an hour
   depending on the boiler; its operating manual describes the procedure.
2. Isolate the heating system from the mains, secure it against being switched back on and check that it is dead. Unplug
   the power supply of the bridge as well.
3. Mount the enclosure on the outside of the boiler, away from mains voltage and hot parts. If a 30 cm cable does not
   reach the outside, do not connect the bridge.
4. Remove the 120 Ω resistor if Windhager says it has to be removed, and keep it near the boiler.
5. Connect the three wires as drawn. Leave the 12 V terminals unconnected.
6. Close the casing of the boiler.
7. Power the bridge from a USB power supply, neither from the 12 V of the bus nor from a computer.
8. Turn the heating system on and check that it starts without a fault.

## Turn the transmitter on

1. In your home network, open the bridge page, for example `http://heatnexus-lon-1a2b.local`, and sign in as `admin`
   with its password.
2. Wait until “LON bus detected” appears under “Heating system”. If the heating system is running without a fault, click
   “Turn on transmitter”. The first time, the bridge listens for another ten minutes and only transmits after that.
3. Stay at the boiler until the transmitter is running. You can close the page in the meantime. Once you open it again, it
   searches for devices, and your boiler is shown next to “Heating system”. Only leave once the heating system still runs without a fault.

{% include bild.html name="lon-seite" zusatz="_en" breite=420 hoehe=567 alt="Bridge page: LON bus detected, with the button “Turn on transmitter” below" %}

If the bridge receives nothing or finds no device, see [Troubleshooting](troubleshooting#on-the-lon-bus).
