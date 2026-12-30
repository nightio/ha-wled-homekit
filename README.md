<img src="custom_components/wled_homekit/brand/icon.png" width="82" alt="WLED HomeKit">

# WLED HomeKit

Control a WLED strip and its presets from one accessory in Apple Home.
Each controller gets a dimmable color light and a named switch for each preset.
A dedicated local bridge runs inside Home Assistant alongside any existing bridges.

<img src="docs/04B021F4-A556-4CEB-8B9E-08F11431572F_1_201_a.jpeg" width="320" alt="Apple Home showing the Desk ambient light, color picker and Flow Stripe Rainbow preset switch">

*Apple Home groups the light and its preset switches under one accessory. The layout may vary by device.*

## Before you install

- Target platform is Home Assistant Core 2026.12.4 or newer. This community integration uses internal HomeKit Bridge classes. Check compatibility after Core upgrades.
- Configure [WLED](https://www.home-assistant.io/integrations/wled/) in Home Assistant. Enable the segment 0 light and preset selector. Give each saved preset a unique name.
- Allow HomeKit discovery via mDNS and access to the bridge TCP port (default 21187) from your Apple devices and home hubs. No separate Homebridge server or WLED API token is needed.

## Installation

1. In Marketplace, add the following GitHub repository by link as an integration and install WLED HomeKit.

   https://github.com/nightio/ha-wled-homekit

   For a manual installation, download the source archive from [Releases](https://github.com/nightio/ha-wled-homekit/releases) and copy only `custom_components/wled_homekit` into your configuration directory under `custom_components/`.
2. Restart Home Assistant Core. Open **Settings → Devices & services → Add integration → WLED HomeKit**.
3. Choose one or more controllers. Select **All WLED** alone to include future controllers automatically.
4. Open the pairing notification in Home Assistant. In Apple Home, choose **Add Accessory** and scan the bridge code. Keep the code private.
5. Assign each accessory to a room. If the same lights appear twice, check which other bridges expose them before changing any filters.

## Preset controls

Open **Settings → Devices & services → WLED HomeKit → Reconfigure**.

- **Preset name format** applies to the whole bridge. Choose **Light - Preset** (default, including upgrades), **Preset only** for the original labels, or **Preset - Light**. Apple Home may retain previously saved names.
- **Lights without presets** hides all preset switches for the checked controllers. Power, brightness and color remain available. Clear a checkbox to restore the switches. An empty list exposes presets for all selected controllers, including new ones in All WLED mode.
- The exclusions use Home Assistant device IDs. They never add an unselected light. Review any scenes and automations using switches before hiding them.

## Daily use

| Action | Result |
| --- | --- |
| Turn on a preset switch | The bridge powers on the light if needed and selects the original WLED preset. |
| Turn off a preset switch | The switch returns to its reported state. Use the light to turn the strip off. |
| Adjust brightness | The bridge uses the master light where available and leaves the effect alone. |
| Choose a color | Available segment lights receive the Solid effect and the selected color. Segment boundaries stay intact. |
| Add or rename a preset | After Home Assistant sees the change, the bridge refreshes the services. A periodic scan also runs every minute. |

Apple Home shows switches for presets. Color feedback comes from segment 0.
A preset can leave part of the strip dark if it omits some LEDs. Check segment coverage in WLED.
Renaming a preset recreates its switch and can affect scenes.

## Changes and upgrades

Use **Reconfigure** on the existing integration entry to change the selection.
Removing a controller can affect Apple Home scenes and automations.
For upgrades from 0.3.0, back up your configuration, update the files and restart Core.
Keep the existing entry and pairing. To uninstall, remove only the WLED HomeKit bridge
from Apple Home, remove its integration entry, uninstall its files and restart Core.

## Verification and support

Run `python3 -m unittest discover -s tests -v` for offline tests.
CI also checks imports and selected HomeKit interfaces against the minimum and stable Core images.
These checks do not exercise live pairing. After an upgrade, verify switching presets in both directions,
changing brightness during an effect, setting a solid color and reconnecting a controller.

[Report an issue](https://github.com/nightio/ha-wled-homekit/issues) with Core and WLED versions,
reproduction steps and redacted logs. Omit pairing codes, network addresses and device identifiers.

[Changelog](CHANGELOG.md) · [MIT license](LICENSE)
