---
titel: Build the bridge
beschreibung: Parts and circuit of the LON bridge.
lonbridge: true
kennung: bridge
sprache: en
---

# Build the bridge

> **Not a finished building guide and not a buying recommendation.** Neither setup has been tested on a heating system
> yet. The ground of the bridge is connected to the ground of the bus; there is no galvanic isolation.

## Supported boards
{: #supported-boards}

Both boards use the same firmware.

{% include lon_boards.html %}

## ESP32 board

| Part | Requirement |
|---|---|
| Board | ESP32 with WROOM-32E and 4 MB of memory, for example the ESP32-DevKitC |
| RS-485 module | For 3.3 V, with a defined level on an idle bus (“fail-safe” in the transceiver data sheet), DE and /RE on separate pins. Without a 120 Ω termination resistor and without a resistor from DE to plus |
| Capacitor | 1 µF, X7R, at least 16 V |
| Resistors | 1 kΩ and 22 kΩ |
| Diode | 1N5817, the ring points to DE |
| LON cable to the boiler | Sheathed cable with three stranded wires, shorter than 30 cm. At the bridge, a three-pin plug that cannot be inserted the wrong way round. Windhager specifies 0.6 mm² for the LON bus |
| Enclosure | Closed and made of plastic, so that the Wi-Fi gets through |
| Power | Its own USB power supply without an earth contact (protection class II, symbol with two nested squares) |

The capacitor, resistors and diode form a timeout circuit, which is meant to take the transmitter off the bus if the
board hangs. Its timing has been calculated but not measured yet, not even at the temperatures near a boiler. A resistor
from DE to plus would disable this circuit.

**To rule that out, measure between DE and VCC before wiring**, with the module unpowered. If the meter shows less than
100 kΩ, there is probably such a resistor. Do not use the module in that case.

Measure between A and B in the same way. About 120 Ω means that a termination resistor is fitted. The module is unsuitable
in that case too.

{% include lon_aufbau.html %}

The LON cable goes through the plug to A, B and GND of the RS-485 module. Leave the end at the boiler free until you [connect it to
the boiler](wiring).

### Measure the wiring
{: #measure-the-wiring}

Measure again after wiring, with the USB cable unplugged and no connection to the boiler:

- Only these have continuity: 3V3 and VCC, GPIO 34 and RO, GPIO 25 and DI, and GND, /RE and GND on the module.
- In the LON cable, each wire only has continuity with its own terminal A, B or GND. Label the free ends accordingly.
  If the cable is already connected to the boiler, unplug it and measure at the socket of the bridge.
- There is no continuity between 3V3 and GND, between GPIO 26 and DE, or between DE (red lead) and GND.
- Diode: with the red lead on GND and the black lead on DE, the diode test shows a small value of about 0.2 V. If it shows that
  value the other way round, the diode is fitted backwards.

## M5Stack Core2

The second option is an M5Stack Core2 with COMMU module. It is only meant for trying things out, because it has no
timeout circuit. For this reason, its transmitter is off after every restart, including after a power cut or a firmware
update. Turn it on again on the bridge page.

**Remove the bottom with the battery before you stack the module**, as [M5Stack](https://docs.m5stack.com/en/core/core2)
requires. With a battery, the bridge keeps running after you unplug the power supply and can keep transmitting. Check this
before wiring: unplug the USB cable, and the bridge page must stop responding.

With the module in its original state, the bridge can only listen and no values reach Home Assistant. Leave the transmitter
turned off then, because the bridge cannot detect the conversion. The position of A, B and GND on the module is not
described here yet. To request values, pin 4 (DI) of the SP3485 must be lifted from its pad and connected to GPIO 19. The
screen shows nothing from the bridge.
