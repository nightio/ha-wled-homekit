# Changelog

## 1.0.2

Fix multi-segment power and brightness control when the WLED firmware update
entity shares the master light's unique ID. Existing pairings and preset settings
are preserved. Restart Home Assistant Core after updating.

## 1.0.1

Include the controller name in preset labels by default. Choose either order or the
original preset-only labels. Hide preset switches for individual controllers while
keeping their light controls. The original preset keys and accessory IDs stay unchanged.

## 1.0.0

First public distribution. Includes English and Polish setup, Marketplace metadata,
local brand icons, automated validation and Core API compatibility checks.
Existing 0.3.0 bridge entries require no data migration.

## 0.3.0

Use native WLED lights for power, brightness and solid color across available segments.

## 0.2.0

Support multiple selected controllers and reconfiguration of an existing bridge.

## 0.1.1

Publish readable preset names via ConfiguredName.

## 0.1.0

Introduce a dedicated bridge with a light and preset switches per controller.
