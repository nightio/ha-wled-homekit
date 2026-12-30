"""One HomeKit accessory per WLED controller. Target: HA Core 2026.12.4."""
import asyncio
from datetime import timedelta
from functools import partial
import logging

from homeassistant.components import homekit as hk, network
from homeassistant.components.homekit.type_lights import Light
from homeassistant.components.homekit.models import HomeKitEntryData
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.event import (
    async_call_later, async_track_state_change_event, async_track_time_interval,
)
from homeassistant.helpers.start import async_at_started
from .discovery import discover, display_labels, target, commands

DOMAIN = "wled_homekit"
_LOGGER = logging.getLogger(__name__)


@callback
def scan(hass, device="*", previous=None):
    devices = dr.async_get(hass)
    def name(key):
        item = devices.async_get(key)
        return (item.name_by_user or item.name) if item else None
    return discover(er.async_get(hass).entities.values(), hass.states.get,
                    name, device, previous)


def attach(acc, strip, refresh, style="device_first", excluded=()):
    """Add services before HAP publishes this accessory. Leave existing bridges unchanged."""
    if strip.device in excluded:
        return
    hass = acc.hass
    switches = {}
    primary = acc.char_on.service
    lock = asyncio.Lock()

    @callback
    def sync(event=None):
        state = hass.states.get(strip.preset)
        light = hass.states.get(target(strip, hass.states.get))
        active = state.state if state and light and light.state == "on" else None
        for option, char in switches.items():
            char.set_value(option == active)
        if event and event.data["entity_id"] == strip.preset:
            if state and state.state != "unavailable":
                opts = set(state.attributes.get("options", ()))
                if opts != set(strip.options):
                    refresh()

    async def activate(option):
        async with lock:
            try:
                current = hass.states.get(strip.preset)
                if (not current or current.state == "unavailable"
                        or option not in current.attributes.get("options", ())):
                    return
                power = target(strip, hass.states.get)
                if hass.states.is_state(power, "off"):
                    await hass.services.async_call("light", "turn_on",
                        {"entity_id": power}, blocking=True)
                await hass.services.async_call("select", "select_option",
                    {"entity_id": strip.preset, "option": option}, blocking=True)
            except Exception:
                _LOGGER.exception("Cannot activate %s on %s", option, strip.light)
            finally:
                sync()

    def set_option(option, value):
        # HAP may call setters off-loop. A false write never powers down a strip.
        if value:
            hass.loop.call_soon_threadsafe(schedule, option)
        else:
            hass.loop.call_soon_threadsafe(sync)

    @callback
    def schedule(option):
        hass.async_create_task(activate(option))

    for option, label in display_labels(strip.options, strip.name, style).items():
        service = acc.add_preload_service("Switch", ["Name", "ConfiguredName"],
                                          unique_id="preset:" + option)
        service.display_name = label
        service.configure_char("Name", value=label)
        service.configure_char("ConfiguredName", value=label,
                               getter_callback=lambda name=label: name)
        switches[option] = service.configure_char(
            "On", value=False, setter_callback=partial(set_option, option))
    acc.set_primary_service(primary)
    acc._subscriptions.append(async_track_state_change_event(
        hass, [strip.preset, strip.light] + ([strip.master] if strip.master else []), sync))
    sync()


class StripLight(Light):
    """Use segment zero for color feedback and the master for power and level."""

    def __init__(self, strip, *args):
        self.strip = strip
        self.write_lock = asyncio.Lock()
        super().__init__(*args)

    @callback
    def async_update_state(self, new_state):
        power = self.hass.states.get(target(self.strip, self.hass.states.get))
        if power and power.entity_id != self.entity_id:
            from homeassistant.core import State
            attrs = dict(new_state.attributes, brightness=power.attributes.get("brightness"))
            new_state = State(self.entity_id, power.state, attrs)
        super().async_update_state(new_state)

    @callback
    def update_master(self, event):
        self.async_update_state_callback(self.hass.states.get(self.entity_id))

    async def async_call_service_and_wait(self, domain, service, service_data, value=None):
        if domain != "light":
            return await super().async_call_service_and_wait(domain, service, service_data, value)
        plan = commands(self.strip, self.hass.states.get, service, service_data)
        async with self.write_lock:
            for action, data in plan:
                if not await super().async_call_service_and_wait(domain, action, data, value):
                    return False
        return bool(plan)


class Bridge(hk.HomeKit):
    """Use Core's pairing, native Light, identifier storage and event handlers."""

    async def async_configure_accessories(self):
        return [s for key in self.strips if (s := self.hass.states.get(key))]

    def add_bridge_accessory(self, state):
        strip = self.strips.get(state.entity_id)
        if strip is None:
            return None
        # Reuse the old HAP identity without reading any template entity.
        key = self.identity(strip.light)
        aid = self.aid_storage.get_or_allocate_aid_for_entity_id(key)
        acc = StripLight(strip, self.hass, self.driver, strip.name, strip.light, aid,
                         {"manufacturer": "WLED"})
        acc.set_info_service(serial_number=key)
        if strip.master:
            acc._subscriptions.append(async_track_state_change_event(
                self.hass, [strip.master], acc.update_master))
        attach(acc, strip, self.schedule_refresh, self.preset_style, self.no_presets)
        self.bridge.add_accessory(acc)
        return acc

    def identity(self, entity_id):
        original = "light.wled_homekit_" + entity_id.split(".", 1)[1]
        if self.aid_storage.get_allocated_aid_for_entity_id(original) is not None:
            return original
        return entity_id

    def _async_remove_accessories_by_entity_id(self, entity_ids):
        keys = {self.identity(e): e for e in entity_ids}
        removed = super()._async_remove_accessories_by_entity_id(keys)
        return [keys[k] for k in removed]

    @callback
    def schedule_refresh(self):
        if not self.closing and self.pending is None:
            self.pending = async_call_later(self.hass, 3, self.refresh)

    async def refresh(self, now=None):
        if self.pending:
            self.pending()
            self.pending = None
        if self.closing or self.status != hk.STATUS_RUNNING:
            return
        async with self._reset_lock:
            if self.closing:
                return
            new = scan(self.hass, self.device, self.strips)
            changed = {key for key in self.strips.keys() | new.keys()
                       if self.strips.get(key) != new.get(key)}
            if not changed:
                return
            self._async_remove_accessories_by_entity_id(changed)
            self.strips = new
            for key in sorted(changed & new.keys()):
                if state := self.hass.states.get(key):
                    if acc := self.add_bridge_accessory(state):
                        acc.run()
            self._async_update_accessories_hash()

    async def async_stop(self, *args):
        self.closing = True
        if self.pending:
            self.pending()
            self.pending = None
        await super().async_stop(*args)


async def async_setup_entry(hass, entry):
    port = entry.data["port"]
    if not hk.async_port_is_available(port):
        raise ConfigEntryNotReady(f"TCP port {port} is occupied")
    bridge = Bridge(hass, entry.title, port, hk._DEFAULT_BIND,
                    hk.FILTER_SCHEMA({}), True, {}, "bridge",
                    await network.async_get_announce_addresses(hass),
                    entry.entry_id, entry.title)
    bridge.device = entry.data["device"]
    bridge.preset_style = entry.data.get("preset_style", "device_first")
    bridge.no_presets = frozenset(entry.data.get("no_presets", ()))
    bridge.pending = None
    bridge.closing = False
    entry.runtime_data = HomeKitEntryData(homekit=bridge)

    async def start(_hass):
        bridge.strips = scan(hass, bridge.device)
        await bridge.async_start()
        if not bridge.closing:
            entry.async_on_unload(async_track_time_interval(
                hass, bridge.refresh, timedelta(seconds=60)))

    entry.async_on_unload(hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP,
                                                    bridge.async_stop))
    entry.async_on_unload(async_at_started(hass, start))
    return True


async def async_unload_entry(hass, entry):
    await hk.async_unload_entry(hass, entry)
    return True


async def async_remove_entry(hass, entry):
    await hk.async_remove_entry(hass, entry)
