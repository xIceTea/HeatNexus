---
titel: LON bridge in Home Assistant
beschreibung: Pair the LON bridge with HeatNexus.
lonbridge: true
kennung: home-assistant
sprache: en
---

# Home Assistant

Start here only once the step “Heating system” is ticked off on the page of the bridge. Otherwise you still have to
[turn the transmitter on](wiring#turn-the-transmitter-on).

1. In Home Assistant, open *Settings → Devices & services*. The bridge is listed as “LON-Bridge” among the discovered
   devices.
2. Click *Add* and enter its password.
3. Give the controller a name, for example “Basement”, and finish the setup.

HeatNexus then reads in the boiler. Meanwhile the *Settings* of the HeatNexus panel show the bridge as “Reading the boiler”, then as
“Connected”, and the values appear in the panel.

## Backup

Now create a [backup](settings#back-up-and-replace-the-bridge) with passwords on the page of the bridge. If the
bridge breaks, a replacement device takes over the Wi-Fi and the password from it. Write down the current
password with the file, because the replacement device asks for it. Create a new backup whenever the Wi-Fi or the password
changes.

## The bridge does not appear

Add the HeatNexus integration manually. Use the address of the bridge as the IP address. Your router lists it under
`heatnexus-lon-…`. The password is the password of the bridge.
