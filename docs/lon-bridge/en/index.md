---
titel: Install the LON bridge
beschreibung: Install the LON bridge firmware on an ESP32 from the browser and connect the bridge to Wi-Fi.
lonbridge: true
lang: en
andere_sprache: /lon-bridge/
---

<section id="installation" class="teil" markdown="1">

# LON bridge

For boilers without a network connection.

> **The firmware has not been tested on any heating system yet.** Only connecting it will show whether your
> boiler answers.

## Requirements

- A [boiler with a LON bus](guide#boilers) whose control unit has no network connection
- A computer with Chrome, Edge or Firefox 151 or later
- A USB cable that also carries data
- Wi-Fi with 2.4 GHz

Keep the board disconnected from the heating system during the installation. Read [Safety](guide#safety) before wiring.

## 1. Firmware
{: #firmware}

Connect the board via USB and choose it here.

{% include lon_installer.html %}

If the window asks about “Erase device”, tick the box the first time. On a bridge that is already set up, this
deletes its Wi-Fi settings and password.

## 2. Password
{: #password}

Every bridge creates its own password on first start. It is only shown on the USB port:

1. After the installation, open **Logs & Console** in the same window. If you have already closed it, the
   “Install” button takes you back there.
2. Click **Reset Device**. The board restarts and prints a line like this (“Benutzer” is the user name,
   “Passwort” the password):

   ```text
   heatnexus-lon-1a2b, Benutzer: admin, Passwort: …
   ```

3. Write down the name and the password. You need both for the Wi-Fi, the page of the bridge and Home Assistant.

## 3. Wi-Fi
{: #wi-fi}

1. Connect your phone or computer to the Wi-Fi that has the same name as the bridge. The Wi-Fi password is the
   password of the bridge. If your phone reports that there is no internet, stay connected.
2. In the browser, open its name followed by `.local`, for example `http://heatnexus-lon-1a2b.local`, and sign in
   as `admin` with the same password. If your phone cannot find the name, the details of this Wi-Fi show the
   address as “Router” or “Gateway”. That opens the page as well.
3. Under “Wi-Fi”, choose your network, enter its password and click “Connect”. The page shows whether it worked and
   otherwise gives the reason.
4. Write down the address that is shown there afterwards. In your home network, the page of the bridge opens at this
   address and under its name.

The bridge closes its own Wi-Fi five minutes after connecting.

## Next

[Wiring to the heating system](guide#wiring), then [Home Assistant](guide#home-assistant).

</section>
