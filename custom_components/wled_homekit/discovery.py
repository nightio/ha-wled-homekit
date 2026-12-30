"""Registry-based WLED discovery, independent of HA imports."""
from dataclasses import dataclass
from collections import defaultdict


@dataclass(frozen=True)
class Strip:
    device: str
    name: str
    light: str
    preset: str
    options: tuple[str, ...]
    master: str | None = None
    segments: tuple[str, ...] = ()


def selection(value):
    """Also accept the scalar stored by versions 0.1.x."""
    return [value] if isinstance(value, str) else list(dict.fromkeys(value or ()))


def selection_error(values, choices):
    if not values:
        return "empty"
    if "*" in values and len(values) > 1:
        return "mixed"
    if not set(values).issubset(choices):
        return "missing"
    return None


def discover(rows, get_state, device_name, chosen="*", previous=None):
    """Match WLED's MAC_preset to MAC_0. Never use a playlist or palette."""
    selected = set(selection(chosen))
    by_device = defaultdict(dict)
    for row in rows:
        if row.disabled_by is not None:
            continue
        if row.platform != "wled" or not row.device_id:
            continue
        # The firmware update and master light share the same WLED unique ID.
        # Only index lights and preset selectors, regardless of registry order.
        if row.entity_id.startswith("light.") or (
            row.entity_id.startswith("select.") and row.unique_id.endswith("_preset")
        ):
            by_device[row.device_id][row.unique_id] = row.entity_id
    result = {}
    for device, entities in by_device.items():
        if selected != {"*"} and device not in selected:
            continue
        for uid, preset in entities.items():
            if not (uid.endswith("_preset") and preset.startswith("select.")):
                continue
            primary = entities.get(uid.removesuffix("_preset") + "_0")
            if not primary or not primary.startswith("light."):
                continue
            light = primary
            prefix = uid.removesuffix("_preset")
            master = entities.get(prefix)
            if master and not master.startswith("light."):
                master = None
            segments = tuple(sorted(e for k, e in entities.items()
                                    if e.startswith("light.") and k.startswith(prefix + "_")
                                    and k[len(prefix)+1:].isdigit()))
            old = (previous or {}).get(light)
            if get_state(light) is None:
                if old:
                    result[light] = old
                continue
            state = get_state(preset)
            if state is None or state.state == "unavailable":
                opts = old.options if old else ()
            else:
                opts = tuple(sorted({s for s in state.attributes.get("options", ())
                                     if isinstance(s, str) and s.strip()}))
            result[light] = Strip(device, device_name(device) or primary.split(".")[1],
                                  light, preset, opts, master, segments)
    return result


NAME_FORMATS = ("device_first", "preset", "preset_first")


def _short(text, size):
    return text.encode("utf-8")[:size].decode("utf-8", "ignore").rstrip()


def display_labels(options, device="", style="preset"):
    """Keep the original WLED identifiers; simplify only the Apple-facing labels."""
    result = {}
    used = set()
    device = " ".join("".join(c if c.isalnum() else " " for c in device).split())
    device = _short(device, 30) or ("WLED" if style != "preset" else "")
    for option in sorted(set(options)):
        words = "".join(c if c.isalnum() else " " for c in option).split()
        stem = " ".join(words) or "Preset"
        suffix = ""
        number = 1
        while True:
            size = 64 - len(suffix)
            if style == "preset":
                part = _short(stem, size)
            else:
                preset = _short(stem, size - len(device.encode("utf-8")) - 3)
                part = (f"{device} - {preset}" if style == "device_first"
                        else f"{preset} - {device}")
            label = part + suffix
            if label.casefold() not in used:
                break
            number += 1
            suffix = f" {number}"
        used.add(label.casefold())
        result[option] = label
    return result


def target(strip, get):
    if strip.master and (state := get(strip.master)) and state.state in ("on", "off"):
        return strip.master
    return strip.light


def commands(strip, get, service, params):
    """Plan actions using only currently available lights of this device."""
    power = target(strip, get)
    data = dict(params, entity_id=power)
    if service != "turn_on" or not {"hs_color", "rgb_color", "rgbw_color",
            "rgbww_color", "color_temp_kelvin", "white"}.intersection(params):
        return [(service, data)]
    active = [key for key in strip.segments
              if (s := get(key)) and s.state in ("on", "off")]
    if not active:
        return []
    data.update(entity_id=active, effect="Solid")
    if power == strip.light:
        return [(service, data)]
    level = {"entity_id": power}
    for key in ("brightness_pct", "brightness"):
        if key in data:
            level[key] = data.pop(key)
    data["brightness"] = 255
    return [(service, level), (service, data)]
