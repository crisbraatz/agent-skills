"""Tests for scaffolding, strict upstream/references separation, and selective loading."""

from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
SKILL_ARCHITECT_DIR = SCRIPTS_DIR.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from scaffold_skill import scaffold_skill  # noqa: E402
from snapshot_source import snapshot_source  # noqa: E402
from validate_skill import validate_generated_skill  # noqa: E402


class TestScaffoldAndSeparation(unittest.TestCase):
    def test_scaffold_refuses_writing_inside_skill_architect(self):
        with self.assertRaises(ValueError) as ctx:
            scaffold_skill(
                SKILL_ARCHITECT_DIR,
                "leaked-skill",
                "Should never be created inside skill-architect.",
            )
        self.assertIn("stateless", str(ctx.exception).lower())

    def test_scaffold_enforces_english_kebab_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad_name in ("CamelCase", "with_underscore", "com-açento", ""):
                with self.assertRaises(ValueError):
                    scaffold_skill(Path(tmp), bad_name, "Valid English description.")

    def test_validator_catches_separation_orphan_and_untracked_violations(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "ddd-guide",
                "Apply Domain-Driven Design patterns cleanly.",
                areas=[{"id": "aggregates", "title": "Aggregates"}],
            )
            staged = root / "staged-ddd"
            staged.mkdir()
            (staged / "ddd.md").write_text("# Official DDD Reference\nProtect aggregate invariants.\n", encoding="utf-8")
            snapshot_source(
                skill_dir,
                staged,
                {
                    "id": "ddd-official-ref",
                    "kind": "official_documentation",
                    "title": "DDD Official Reference",
                    "criterion": 4,
                    "authority": {"organization": "Domain Language", "author": "Eric Evans", "role": "Creator"},
                    "proof": [
                        {
                            "type": "official_documentation",
                            "url": "https://www.domainlanguage.com/ddd/reference/",
                            "summary": "Official Domain-Driven Design reference published by its creator.",
                        }
                    ],
                    "canonical_urls": ["https://www.domainlanguage.com/ddd/reference/"],
                    "covered_areas": ["aggregates"],
                    "active_modules": ["references/aggregates.md"],
                },
            )

            # Create active module + an ORPHAN module + an upstream link violation + untracked upstream file
            (skill_dir / "references" / "aggregates.md").write_text(
                "# Aggregates\nSee [bad link](../upstream/ddd-official-ref/ddd.md).\n",
                encoding="utf-8",
            )
            (skill_dir / "references" / "orphan-module.md").write_text(
                "# Orphan\nNot routed anywhere.\n", encoding="utf-8"
            )
            (skill_dir / "upstream" / "stray.txt").write_text("untracked", encoding="utf-8")
            (skill_dir / "SKILL.md").write_text(
                "---\nname: ddd-guide\ndescription: Apply Domain-Driven Design patterns cleanly.\n---\n\n"
                "# DDD Guide\n"
                "- [Aggregates](references/aggregates.md)\n"
                "- [Bad Upstream](upstream/ddd-official-ref/ddd.md)\n"
                "- [Broken](references/missing.md)\n",
                encoding="utf-8",
            )

            res = validate_generated_skill(skill_dir)
            self.assertFalse(res["valid"])
            joined = "\n".join(res["errors"])
            self.assertIn("never to load files under 'upstream/'", joined)
            self.assertIn("Separation violation: SKILL.md links to archival upstream path", joined)
            self.assertIn("Separation violation: 'references/aggregates.md' links to", joined)
            self.assertIn("Selective-loading violation: active module 'references/orphan-module.md' is orphaned", joined)
            self.assertIn("Broken relative link in SKILL.md: 'references/missing.md'", joined)
            self.assertIn("Untracked file(s) found inside upstream/", joined)

    def test_validator_catches_internal_broken_links_orphan_script_unmapped_ref_and_non_english(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "api-standards",
                "Guide REST API specification and governance.",
                areas=[{"id": "schemas", "title": "Schemas"}],
            )
            staged = root / "stage-openapi"
            staged.mkdir()
            (staged / "content.txt").write_text("# OpenAPI\nDefine schemas cleanly.\n", encoding="utf-8")
            snapshot_source(
                skill_dir,
                staged,
                {
                    "id": "openapi-spec",
                    "kind": "official_documentation",
                    "title": "OpenAPI Specification",
                    "criterion": 4,
                    "authority": {"organization": "OpenAPI Initiative", "author": None, "role": "Maintainer"},
                    "proof": [
                        {
                            "type": "official_documentation",
                            "url": "https://spec.openapis.org/oas/latest.html",
                            "summary": "Official OpenAPI Initiative specification defining the OpenAPI REST standard.",
                        }
                    ],
                    "canonical_urls": ["https://spec.openapis.org/oas/latest.html"],
                    "covered_areas": ["schemas"],
                    "active_modules": ["references/schemas.md"],
                },
            )
            (skill_dir / "references" / "schemas.md").write_text(
                "# Schemas\nSee [missing sibling](nonexistent.md).\nEste módulo tem configuração em português.\n",
                encoding="utf-8",
            )
            # Routed in SKILL.md, but NOT mapped in manifest.json coverage_areas
            (skill_dir / "references" / "extra-unmapped.md").write_text(
                "# Extra\nUnmapped active module.\n", encoding="utf-8"
            )
            # Orphan script not referenced anywhere
            (skill_dir / "scripts").mkdir()
            (skill_dir / "scripts" / "unused_helper.py").write_text("def ok():\n    return True\n", encoding="utf-8")
            # Invalid JSON file in active directory
            (skill_dir / "assets").mkdir()
            (skill_dir / "assets" / "broken.json").write_text("{not valid json", encoding="utf-8")

            (skill_dir / "SKILL.md").write_text(
                "---\nname: api-standards\ndescription: Guide REST API specification and governance.\n---\n\n"
                "# API Standards\n"
                "- [Schemas](references/schemas.md)\n"
                "- [Extra](references/extra-unmapped.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )
            res = validate_generated_skill(skill_dir)
            self.assertFalse(res["valid"])
            joined = "\n".join(res["errors"])
            self.assertIn("Broken relative link in 'references/schemas.md'", joined)
            self.assertIn("English-only violation in 'references/schemas.md'", joined)
            self.assertIn("Manifest mapping violation", joined)
            self.assertIn("Orphan script violation: 'scripts/unused_helper.py'", joined)
            self.assertIn("Invalid JSON syntax in 'assets/broken.json'", joined)

    def test_validator_requires_automated_tests_in_generated_skill(self):
        import shutil

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "needs-tests",
                "Verify that missing tests/ fails validation.",
                areas=[{"id": "core", "title": "Core"}],
            )
            self.assertTrue((skill_dir / "tests" / "test_skill_integrity.py").is_file())

            # Remove tests/ directory -> validator MUST fail
            shutil.rmtree(skill_dir / "tests")
            res_missing = validate_generated_skill(skill_dir, auto_install_scanner=False)
            self.assertFalse(res_missing["valid"])
            self.assertTrue(any("Missing required tests/ directory" in e for e in res_missing["errors"]))

            # Create empty tests/ directory without test_*.py -> validator MUST still fail
            (skill_dir / "tests").mkdir()
            res_empty = validate_generated_skill(skill_dir, auto_install_scanner=False)
            self.assertFalse(res_empty["valid"])
            self.assertTrue(any("Missing required automated test files under tests/" in e for e in res_empty["errors"]))


if __name__ == "__main__":
    unittest.main()
