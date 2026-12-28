"""Offline regression checks for brand coverage, routing and written instructions.

These assertions check the documented contract, not model responses or rendered art.
"""
import json
from pathlib import Path
import re
import sys
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]

REQUIRED_AREAS = set("""
brief-discovery brand-strategy naming-tagline brand-voice creative-direction
visual-references creative-iteration preview-approval logo-system typography
color-system theme-variants visual-accessibility illustration-mascot graphic-language
favicon-app-icons social-assets brand-applications production-formats brand-guidelines
interactive-guide asset-management asset-validation digital-delivery motion-branding
""".split())


class TestBrandCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
        cls.areas = data["coverage_areas"]
        cls.sources = data["sources"]

    def test_required_areas_are_covered_once(self):
        ids = [area["id"] for area in self.areas]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate coverage ID")
        self.assertFalse(REQUIRED_AREAS - set(ids), REQUIRED_AREAS - set(ids))
        for area in self.areas:
            if area["id"] in REQUIRED_AREAS:
                with self.subTest(area=area["id"]):
                    self.assertEqual(area["status"], "covered")
                    self.assertIn(f"references/{area['id']}.md", area["active_modules"])

    def test_source_mappings_agree_in_both_directions(self):
        sources = {s["id"]: s for s in self.sources}
        self.assertEqual(len(sources), len(self.sources), "Duplicate source ID")
        by_area = {(a["id"], sid) for a in self.areas for sid in a["source_ids"]}
        by_source = {(aid, s["id"]) for s in self.sources for aid in s["covered_areas"]}
        self.assertSetEqual(by_area, by_source)
        for area in self.areas:
            with self.subTest(area=area["id"]):
                supported = {m for sid in area["source_ids"]
                             for m in sources[sid]["active_modules"]}
                self.assertFalse(set(area["active_modules"]) - supported)

    def test_router_links_each_brand_intent_to_its_own_module(self):
        router = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        routes = re.findall(r"\[([a-z0-9-]+)\]\((references/[^)]+)\)", router)
        for name in sorted(REQUIRED_AREAS):
            with self.subTest(module=name):
                self.assertEqual([path for label, path in routes if label == name],
                                 [f"references/{name}.md"])


class TestBrandInstructions(unittest.TestCase):
    def check_clauses(self, module, *patterns):
        path = ROOT / ("SKILL.md" if module == "router" else f"references/{module}.md")
        text = " ".join(path.read_text(encoding="utf-8").lower().split())
        for pattern in patterns:
            with self.subTest(module=module, clause=pattern):
                self.assertRegex(text, pattern)

    def test_favorites_and_approval_are_distinct(self):
        self.check_clauses("creative-iteration", r"distinguish [^.]*favorite[^.]*approved",
                           r"restore[s]? the exact saved asset")
        self.check_clauses("preview-approval", r"wait for the user.s decision",
                           r"preserve explicit approvals")

    def test_html_default_and_single_asset_exception(self):
        self.check_clauses("router", r"responsive[^.]*html guide by default",
                           r"skip it for isolated asset requests")
        self.check_clauses("interactive-guide", r"standalone brand-guide\.html by default",
                           r"embed artwork and downloads[^.]*offline",
                           r"embed fonts[^.]*when permitted")

    def test_individual_delivery_without_zip(self):
        self.check_clauses("digital-delivery", r"deliver [^.]*individual files",
                           r"do not create zip archives")

    def test_maintenance_protects_manual_edits(self):
        self.check_clauses("asset-management", r"preserve manual edits",
                           r"authorized [^.]*removal of superseded copies",
                           r"protect [^.]*manually changed files")


if __name__ == "__main__":
    unittest.main()
