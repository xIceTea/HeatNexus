---
titel: Install the LON bridge
beschreibung: Install the LON bridge firmware on an ESP32 from the browser and connect the bridge to Wi-Fi.
lonbridge: true
lang: en
andere_sprache: /lon-bridge/
---

<section id="installation" class="teil" markdown="1">

# Install the LON bridge

The LON bridge is a small board with an ESP32. It listens on the LON bus of the heating system and passes the
values on to HeatNexus in your home network. It is meant for boilers whose control unit has no network
connection. It cannot change any heating settings.

> **The firmware has not been tested on any heating system yet.** Only connecting it will show whether your
> boiler answers.

## Before you start

- Check the table [Which boilers are suitable?](guide#which-boilers-are-suitable) to see whether you need the bridge.
- Read [Safety](guide#safety) before you connect anything to the heating system.
- You need a computer with Chrome, Edge or Firefox and a USB cable that also carries data. Charging cables
  are not enough.
- Keep the board disconnected from the heating system during the installation.

## Install the firmware

Connect the board to the computer via USB and choose it here. The browser then asks which port it is
connected to.

{% include lon_installer.html %}

If the window asks about “Erase device”, tick the box the first time. On a bridge that is already set up, this
deletes its Wi-Fi settings and password.

## Write down name and password

Every bridge creates its own password on first start. It is only shown on the USB port:

1. After the installation, open **Logs & Console** in the same window. If you have already closed it, the
   “Install” button takes you back there.
2. Click **Reset Device**. The board restarts and prints a line like this (“Benutzer” is the user name,
   “Passwort” the password):

   ```text
   heatnexus-lon-1a2b, Benutzer: admin, Passwort: …
   ```

3. Write down the name and the password. You need both for the Wi-Fi, the page of the bridge and Home Assistant.

## Connect it to your home network

1. Connect your phone or computer to the Wi-Fi that has the same name as the bridge. The Wi-Fi password is the
   password of the bridge. If your phone reports that there is no internet, stay connected.
2. In the browser, open its name followed by `.local`, for example `http://heatnexus-lon-1a2b.local`, and sign in
   as `admin` with the same password. If your phone cannot find the name, the details of this Wi-Fi show the
   address as “Router” or “Gateway”. That opens the page as well.
3. Choose your Wi-Fi, enter its password and save. The bridge restarts.
4. Back in your home network, the same name opens the page of the bridge.

Continue in the guide with [Connect it to the heating system](guide#connect-it-to-the-heating-system) and
[Pair it with Home Assistant](guide#pair-it-with-home-assistant).

</section>
