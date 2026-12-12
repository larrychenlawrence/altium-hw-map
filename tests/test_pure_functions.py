"""Unit tests for deterministic helper functions. No altium_monkey required.

Run from the repo root:
    python -m unittest discover -s tests -v
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from extract_hw_facts import (  # noqa: E402
    _layer_name,
    classify_jumpers,
    extract_pcb_facts,
    fix_mojibake,
    natural_key,
    parse_mils,
)
from render_panel_svg import (  # noqa: E402
    _is_bottom,
    _normalize_overrides,
    _norm_role,
    generate_panel_svg,
)


class FakeComp:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakePcb:
    def __init__(self, comps):
        self.components = comps


class TestMojibake(unittest.TestCase):
    def test_legit_latin1_preserved(self):
        for s in ("4.7µF", "100µH", "25°C", "±5%", "NetC14_2", "MOT_2_A", ""):
            with self.subTest(s=s):
                self.assertEqual(fix_mojibake(s), s)

    def test_pure_ascii_preserved(self):
        self.assertEqual(fix_mojibake("SGM66051-3.3"), "SGM66051-3.3")

    def test_real_mojibake_repaired(self):
        # "显示器" encoded GBK then misread as latin-1.
        garbled = "显示器".encode("gbk").decode("latin1")
        self.assertEqual(fix_mojibake(garbled), "显示器")

    def test_ambiguous_high_bytes_left_verbatim(self):
        # A latin-1 string that would decode to non-CJK must not be changed.
        self.assertEqual(fix_mojibake("éclair"), "éclair")


class TestMils(unittest.TestCase):
    def test_units(self):
        self.assertEqual(parse_mils("100mil"), 100.0)
        self.assertEqual(parse_mils("2.54mm"), 100.0)
        self.assertEqual(parse_mils(123.456), 123.46)
        self.assertIsNone(parse_mils("nonsense"))
        self.assertIsNone(parse_mils(None))


class TestNaturalKey(unittest.TestCase):
    def test_numeric_order(self):
        seq = sorted(["D10", "D2", "D1"], key=natural_key)
        self.assertEqual(seq, ["D1", "D2", "D10"])


class TestLayer(unittest.TestCase):
    def test_variants(self):
        for v in ("Bottom Layer", "BottomLayer", "BOTTOM", "bottom_layer"):
            with self.subTest(v=v):
                self.assertEqual(_layer_name(v), "BOTTOM")
                self.assertTrue(_is_bottom(v))
        self.assertEqual(_layer_name("Top Layer"), "TOP")
        self.assertFalse(_is_bottom("TopLayer"))


class TestRotationZero(unittest.TestCase):
    def test_zero_preserved(self):
        pcb = FakePcb([
            FakeComp(designator="D1", rotation=0, layer="Bottom Layer",
                     x="100mil", y="200mil", footprint="LED0805",
                     source_lib_reference="", description=""),
            FakeComp(designator="D2", rotation=0.0, layer="Top Layer",
                     x=0, y=0, footprint="LED0805",
                     source_lib_reference="", description=""),
        ])
        placements = extract_pcb_facts(pcb)["placements"]
        self.assertEqual(placements[0]["rotation_deg"], 0.0)
        self.assertEqual(placements[1]["rotation_deg"], 0.0)
        self.assertEqual(placements[0]["layer"], "BOTTOM")


class TestJumperClassification(unittest.TestCase):
    def test_categories(self):
        comps = [
            {"designator": "JP1", "footprint": "SolderBridge", "value": "",
             "pins": [{"pin": "1", "net": "BOOT"}, {"pin": "2", "net": "GND"}]},
            {"designator": "SB2", "footprint": "", "value": "",
             "pins": [{"pin": "1", "net": "A"}, {"pin": "2", "net": "B"}]},
            {"designator": "R5", "footprint": "R0805", "value": "0R",
             "pins": [{"pin": "1", "net": "A"}, {"pin": "2", "net": "B"}]},
            {"designator": "J9", "footprint": "Conn_01x04", "value": "",
             "description": "jumpers",
             "pins": [{"pin": "1", "net": "A"}]},
            {"designator": "D3", "footprint": "LED0805", "value": "LED",
             "pins": [{"pin": "1", "net": "A"}, {"pin": "2", "net": "B"}]},
        ]
        jumpers = classify_jumpers(comps)
        bydesig = {j["designator"]: j for j in jumpers}
        self.assertEqual(bydesig["JP1"]["category"], "short_point")
        self.assertEqual(bydesig["SB2"]["category"], "short_point")
        self.assertEqual(bydesig["R5"]["category"], "zero_ohm_link")
        self.assertEqual(bydesig["J9"]["category"], "multi_pin_header")
        self.assertEqual(bydesig["J9"]["physical_pin_count"], 4)
        self.assertNotIn("D3", bydesig)
        self.assertTrue(bydesig["JP1"]["pin_count_is_connected_only"])


class TestOverrides(unittest.TestCase):
    def test_new_schema_normalization(self):
        ov = _normalize_overrides({
            "mirror_bottom": True,
            "rotation_deg": 90,
            "components": {
                "LED1": {"label": "PWR", "role": "indicator"},
                "SW1": {"label": "MODE", "role": "button"},
            },
        })
        self.assertTrue(ov["mirror_x"])
        self.assertEqual(ov["labels"]["LED1"], "PWR")
        self.assertEqual(ov["roles"]["LED1"], "icon")
        self.assertEqual(ov["roles"]["SW1"], "key")

    def test_legacy_schema_normalized_too(self):
        ov = _normalize_overrides({"roles": {"D4": "indicator", "D5": "Icon"}})
        self.assertEqual(ov["roles"], {"D4": "icon", "D5": "icon"})

    def test_role_aliases(self):
        self.assertEqual(_norm_role("led"), "icon")
        self.assertEqual(_norm_role("digit_v"), "digit_v")
        self.assertEqual(_norm_role("hidden"), "hidden")
        self.assertIsNone(_norm_role(None))

    def test_non_dict_raises(self):
        with self.assertRaises(ValueError):
            _normalize_overrides(["not", "a", "dict"])


class TestPanelSvg(unittest.TestCase):
    def _facts(self):
        return {
            "source_file": "/secret/local/path/board.PrjPcb",
            "schematic": {"components": [
                {"designator": "D1", "lib_reference": "LED", "value": "GREEN",
                 "description": "", "footprint": "LED0603", "pins": []},
                {"designator": "SW1", "lib_reference": "SW", "value": "KEY",
                 "description": "", "footprint": "SW_PUSH", "pins": []},
            ]},
            "pcb": {"placements": [
                {"designator": "D1", "layer": "BOTTOM", "x_mil": 0, "y_mil": 0,
                 "rotation_deg": 0.0, "footprint": "LED0603",
                 "lib_reference": "LED", "description": ""},
                {"designator": "SW1", "layer": "TOP", "x_mil": 300, "y_mil": 0,
                 "rotation_deg": 0.0, "footprint": "SW_PUSH",
                 "lib_reference": "SW", "description": ""},
            ]},
        }

    def test_generate_and_no_local_path_leak(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "PANEL_LAYOUT.svg"
            res = generate_panel_svg(self._facts(), out)
            self.assertIsNotNone(res)
            text = out.read_text(encoding="utf-8")
            self.assertIn("<svg", text)  # valid svg root present
            self.assertNotIn("/secret/local/path", text)
            self.assertIn("board.PrjPcb", text)  # basename only

    def test_role_overrides_promote_and_hide(self):
        facts = self._facts()
        # Hide the only LED -> gate fails (no LED left).
        ov = _normalize_overrides({"roles": {"D1": "hidden", "D2": "indicator"}})
        self.assertIsNone(generate_panel_svg(facts, "unused.svg", overrides=ov))
        # Promote D2 as LED -> gate passes.
        facts["pcb"]["placements"].append({
            "designator": "D2", "layer": "TOP", "x_mil": 150, "y_mil": 100,
            "rotation_deg": 0.0, "footprint": "LED0603",
            "lib_reference": "LED", "description": "",
        })
        ov = _normalize_overrides({"roles": {"D1": "hidden", "D2": "indicator"}})
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "PANEL_LAYOUT.svg"
            self.assertIsNotNone(generate_panel_svg(facts, out, overrides=ov))

    def test_en_prose(self):
        ov = _normalize_overrides({"lang": "en"})
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "PANEL_LAYOUT.svg"
            generate_panel_svg(self._facts(), out, overrides=ov)
            text = out.read_text(encoding="utf-8")
            self.assertIn("Panel LED", text)
            self.assertNotIn("面板 LED", text)


if __name__ == "__main__":
    unittest.main()
