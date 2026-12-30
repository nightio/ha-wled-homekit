"""Check packaging and localization without loading Home Assistant."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / "wled_homekit"


def keys(data, prefix=""):
    for name, value in data.items():
        path = f"{prefix}.{name}"
        if isinstance(value, dict):
            yield from keys(value, path)
        else:
            yield path


class ReleaseTests(unittest.TestCase):
    def test_metadata(self):
        manifest = json.loads((COMPONENT / "manifest.json").read_text())
        hacs = json.loads((ROOT / "hacs.json").read_text())
        self.assertEqual(manifest["domain"], COMPONENT.name)
        self.assertEqual(hacs["name"], manifest["name"])
        self.assertIn(manifest["version"], (ROOT / "CHANGELOG.md").read_text())
        self.assertTrue((COMPONENT / "brand/icon.png").read_bytes().startswith(b"\x89PNG"))

    def test_translations(self):
        strings = json.loads((COMPONENT / "strings.json").read_text())
        for lang in ("en", "pl"):
            translated = json.loads((COMPONENT / f"translations/{lang}.json").read_text())
            self.assertEqual(set(keys(strings)), set(keys(translated)))
            if lang == "en":
                self.assertEqual(strings, translated)
