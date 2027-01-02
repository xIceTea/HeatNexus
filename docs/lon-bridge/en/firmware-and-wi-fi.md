---
titel: Firmware and Wi-Fi
beschreibung: Install the firmware of the LON bridge and connect it to your Wi-Fi.
lonbridge: true
kennung: firmware
sprache: en
---

# Firmware and Wi&#8209;Fi

Keep the board disconnected from the heating system.

## Firmware

Connect the board via USB.

{% include lon_installer.html %}

If the window asks about “Erase device”, tick the box. On a bridge that is already set up, the button says “Update”.
Wi-Fi and password are kept then.

## Supported boards
{: #supported-boards}

The file is the same for all boards. None of them has been tested on a heating system yet.

{% include lon_boards.html %}

## Wi-Fi

After the installation, **Configure Wi-Fi** appears in the same window. Choose your Wi-Fi, enter its password and click
**Connect**. If it says “Unable to connect”, check the password and whether the Wi-Fi uses 2.4 GHz.

## Password

Every bridge has its own password. After the Wi-Fi step, click **Skip** to see it in the overview of the
window:
`Connected to heatnexus-lon-1a2b, User: admin, Password: …`

If the Wi-Fi step failed, **Skip** or **Back** takes you there as well.

Write down the name and the password. You need them for the page of the bridge and for Home Assistant. If you have
already closed the window, the “Install” button opens it again. Once the bridge is connected to the boiler, the qualified
person has to disconnect it first, because it must not be connected to a computer there.

**Visit Device** leads to the page of the bridge. Sign in there as `admin` with this password. If the page asks which
board the bridge is, select it.

The page then asks you to connect the bridge to the LON bus. **Leave this to the qualified person**, see
[Connection to the boiler](wiring). Unplug the USB cable from the computer first.

## Wi-Fi without USB
{: #wi-fi-without-usb}

You only need this if the bridge is not in your home network. It then opens its own Wi-Fi.

1. Connect your phone to the Wi-Fi that has the same name as the bridge. The Wi-Fi password is the password of the
   bridge. If your phone reports that there is no internet, stay connected.
2. In the browser, open its name followed by `.local`, for example `http://heatnexus-lon-1a2b.local`. If your phone
   cannot find the name, the details of this Wi-Fi show the address as “Router” or “Gateway”.
3. Under “Wi-Fi”, choose your network, enter its password and click “Connect”. If it does not work, the page gives the
   reason.

The bridge closes its own Wi-Fi five minutes after connecting.
