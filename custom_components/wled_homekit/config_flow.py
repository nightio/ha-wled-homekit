"""Configure the same paired bridge for all or a stable subset of WLEDs."""
import probatio as vol
from homeassistant import config_entries
from homeassistant.components import homekit as hk
from homeassistant.helpers import config_validation as cv

from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig

from . import DOMAIN, scan
from .discovery import NAME_FORMATS, selection, selection_error


class Flow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        return self._form(user_input)

    async def async_step_reconfigure(self, user_input=None):
        return self._form(user_input, self._get_reconfigure_entry())

    def _form(self, user_input, entry=None):
        current = selection(entry.data["device"]) if entry else ["*"]
        choices = {"*": "All WLED / Wszystkie WLED"}
        for strip in sorted(scan(self.hass).values(), key=lambda s: s.name.casefold()):
            choices[strip.device] = f"{strip.name} ({strip.light})"
        defaults = entry.data if entry else {}
        form = defaults if user_input is None else user_input
        excluded = selection(form.get("no_presets", []))
        style = form.get("preset_style", "device_first")
        for key in current + selection(defaults.get("no_presets", [])):
            choices.setdefault(key, f"Offline ({key})")
        lamps = {key: label for key, label in choices.items() if key != "*"}
        errors = {}
        values = current
        if user_input is not None:
            values = selection(user_input.get("device", []))
            settings = {"device": values, "preset_style": style, "no_presets": excluded}
            if error := selection_error(values, choices):
                errors["base"] = error
            elif not set(excluded).issubset(lamps) or style not in NAME_FORMATS:
                errors["base"] = "missing"
            elif entry:
                return self.async_update_reload_and_abort(entry, data_updates=settings)
            elif not hk.async_port_is_available(user_input["port"]):
                errors["port"] = "port_in_use"
            else:
                return self.async_create_entry(title="WLED HomeKit",
                    data={**settings, "port": user_input["port"]})
        schema = {vol.Required("device", default=values): cv.multi_select(choices)}
        schema[vol.Required("preset_style", default=style)] = SelectSelector(
            SelectSelectorConfig(options=list(NAME_FORMATS), translation_key="preset_style")
        )
        schema[vol.Optional("no_presets", default=excluded)] = cv.multi_select(lamps)
        if not entry:
            port = (user_input or {}).get("port", 21187)
            schema[vol.Required("port", default=port)] = vol.All(vol.Coerce(int), vol.Range(min=1024, max=65535))
        return self.async_show_form(step_id="reconfigure" if entry else "user",
                                    errors=errors, data_schema=vol.Schema(schema))
