"""Small offline contract tests; no running HA instance or network required."""
import asyncio
import ast
from functools import partial
import logging
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock

src = Path(__file__).resolve().parents[1] / "custom_components" / "wled_homekit"
sys.path.insert(0, str(src))
from discovery import target, commands, discover, display_labels, selection, selection_error

# Run the real service builder against stand-ins for HA and pyhap.
tree = ast.parse((src / "__init__.py").read_text())
tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "attach"]
callback = cleanup_name_for_homekit = lambda x: x
async_track_state_change_event = Mock()
_LOGGER = logging.getLogger("test")
exec(compile(tree, "attach", "exec"))


class Test(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        def row(uid, entity, device="dev", platform="wled"):
            return NS(disabled_by=None, unique_id=uid, entity_id=entity,
                      device_id=device, platform=platform)
        self.rows = [row("aa_0", "light.test"), row("aa_1", "light.test_1"),
                     row("aa_preset","select.a"), row("aa_playlist","select.b"),
                     row("wled_homekit_test","light.wrap",None,"template"),
                     row("bb_preset","select.second","other"), row("bb_0","light.two","other")]
        self.data = {"light.test":NS(state="on"),
                     "light.two":NS(state="off"),
                     "select.a":NS(state="A",attributes={"options":["B","A","A"]})}
        self.lookup = lambda **kw: discover(self.rows,self.data.get,str,**kw)

    def test_labels(self):
        names = ["Android / Candy2", "Android / Splash", "Palette / Magenta",
                 "Railway / Pastel", "Rocktaves / Temperature", "Wipe / Magenta"]
        self.assertEqual(list(display_labels(names).values()), [n.replace(" / ", " ") for n in names])
        variants = ["A / B", "A-B", "A B", "a b", "✨", "Ś" * 60, "Ś" * 61]
        labels = display_labels(variants)
        self.assertEqual(len(set(n.casefold() for n in labels.values())), len(variants))
        self.assertTrue(all(0 < len(n.encode()) <= 64 for n in labels.values()))
        self.assertEqual(labels, display_labels(reversed(variants)))

    def test_device(self):
        self.assertEqual(set(self.lookup()), {"light.test","light.two"})
        self.assertEqual(set(self.lookup(chosen="dev")), {"light.test"})
        self.assertFalse(self.lookup(chosen="gone"))
        self.assertEqual(self.lookup()["light.test"].preset,"select.a")

    def test_selection(self):
        self.assertEqual(selection("dev"), ["dev"])
        self.assertEqual(selection("*"), ["*"])
        self.assertEqual(selection(["other","dev","other"]), ["other","dev"])
        self.assertEqual(self.lookup(chosen=["*"]),self.lookup())
        self.assertEqual(self.lookup(chosen=["dev"]),self.lookup(chosen="dev"))
        self.rows.extend([NS(disabled_by=None,unique_id="cc_"+s,entity_id=e,
            device_id="new", platform="wled") for s,e in [("0","light.three"),("preset","select.third")]])
        self.data["light.three"]=NS(state="on")
        self.assertEqual(set(self.lookup(chosen=["dev","other"])),{"light.test","light.two"})
        self.assertEqual(len(self.lookup(chosen=["*"])),3)

    def test_invalid_selection(self):
        choices=["*","dev","other"]
        self.assertEqual(selection_error([], choices),"empty")
        self.assertEqual(selection_error(["*","dev"], choices),"mixed")
        self.assertEqual(selection_error(["x"], choices),"missing")
        self.assertIsNone(selection_error(["dev","other"],choices))
        self.assertFalse(self.lookup(chosen=[]))

    def test_native(self):
        strip = self.lookup()["light.test"]
        self.assertEqual(commands(strip,self.data.get,"turn_on",{"hs_color":(0,100)}),
            [("turn_on",{"entity_id":["light.test"],"effect":"Solid","hs_color":(0,100)})])
        self.rows.append(NS(disabled_by=None,unique_id="aa",entity_id="light.master",
                            device_id="dev",platform="wled"))
        self.data["light.master"]=NS(state="on")
        self.data["light.test_1"]=NS(state="off")
        strip = self.lookup()["light.test"]
        self.assertEqual(commands(strip,self.data.get,"turn_off",{}),[("turn_off",{"entity_id":"light.master"})])
        b = {"brightness_pct":45}
        self.assertEqual(commands(strip,self.data.get,"turn_on",b),[("turn_on",dict(b,entity_id="light.master"))])
        self.assertEqual(commands(strip,self.data.get,"turn_on",dict(b,hs_color=(35,70))),
            [("turn_on",dict(b,entity_id="light.master")),("turn_on",{"effect":"Solid",
                "brightness":255,"hs_color":(35,70),"entity_id":["light.test","light.test_1"]})])
        self.data["light.master"].state="unavailable"
        self.assertEqual(target(strip,self.data.get),"light.test")

    def test_change(self):
        old = self.lookup()
        self.assertEqual(old["light.test"].options, ("A","B"))
        self.data["select.a"].state = "unavailable"
        self.data["select.a"].attributes = {}
        self.assertEqual(self.lookup(previous=old), old)
        self.data["select.a"] = NS(state="unknown",attributes={"options":["C","A2"]})
        self.assertEqual(self.lookup()["light.test"].options, ("A2","C"))

    async def test_switch(self):
        loop = asyncio.get_running_loop()
        calls = AsyncMock()
        hass = NS(states=NS(get=self.data.get,is_state=lambda k,v:self.data[k].state==v),
                  loop=loop,async_create_task=loop.create_task, services=NS(async_call=calls))
        acc = Mock(hass=hass, _subscriptions=[])
        acc.add_preload_service.side_effect=lambda *a, **k: Mock()
        refresh=Mock()
        attach(acc,self.lookup()["light.test"],refresh)
        self.assertEqual(acc.add_preload_service.call_count,2)
        acc.set_primary_service.assert_called_once_with(acc.char_on.service)
        sync=async_track_state_change_event.call_args.args[2]
        self.data["select.a"].attributes["options"].append("C")
        sync(NS(data={"entity_id":"select.a"}))
        refresh.assert_called_once()
        acc=Mock(hass=hass,_subscriptions=[])
        attach(acc,self.lookup()["light.test"],refresh)
        write=acc.add_preload_service.return_value.configure_char.call_args.kwargs["setter_callback"]
        write(False)
        await asyncio.sleep(0)
        calls.assert_not_awaited()
        self.data["light.test"].state="off"
        write(True)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        self.assertEqual(calls.await_count,2)
        self.assertEqual(calls.await_args_list[0].args,("light","turn_on",{"entity_id":"light.test"}))
        self.assertEqual(calls.await_args.args,("select","select_option",{"entity_id":"select.a","option":"C"}))

    def test_preset_style(self):
        for style, name in [("device_first", "Desk - Blue"), ("preset", "Blue"),
                            ("preset_first", "Blue - Desk")]:
            self.assertEqual(display_labels(["Blue"], "Desk", style)["Blue"], name)
            labels = display_labels(["Ż" * 50 + v for v in "AB"], "Ć" * 50, style)
            self.assertEqual(len(set(labels.values())), 2)
            self.assertTrue(all(len(v.encode()) <= 64 for v in labels.values()))

    def test_preset_exclusion(self):
        strip = self.lookup()["light.test"]
        acc = Mock(hass=NS(states=NS(get=self.data.get)), _subscriptions=[])
        attach(acc, strip, Mock(), "device_first", ["dev"])
        acc.add_preload_service.assert_not_called()
        self.assertFalse(acc._subscriptions)
        self.assertEqual(target(strip, self.data.get), "light.test")
        attach(acc, strip, Mock(), "preset_first", ["other"])
        self.assertEqual(acc.add_preload_service.call_count, 2)
        self.assertEqual(acc.add_preload_service.call_args.kwargs["unique_id"], "preset:B")
        self.assertEqual(acc.add_preload_service.return_value.display_name, "B - dev")

    def test_master_and_firmware_share_unique_id(self):
        def entity(name):
            return NS(platform="wled", device_id="dev", disabled_by=None,
                      unique_id="aa", entity_id=name)

        self.data["light.master"] = NS(state="off")
        self.data["light.test_1"] = NS(state="on")
        pair = [entity("light.master"), entity("update.firmware")]
        for extra in (pair, pair[::-1]):
            with self.subTest(last=extra[-1].entity_id):
                strip = discover(self.rows + extra, self.data.get, str)["light.test"]
                self.assertEqual(strip.master, "light.master")
                for action, args in (("turn_on", {}), ("turn_off", {}),
                                     ("turn_on", {"brightness_pct": 45})):
                    self.assertEqual(commands(strip, self.data.get, action, args),
                                     [(action, dict(args, entity_id="light.master"))])
                self.assertEqual(strip.segments, ("light.test", "light.test_1"))
                self.assertEqual(strip.options, ("A", "B"))
