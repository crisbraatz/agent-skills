"""Tests for AS IS bundling (full & partial) into references/bundled/<source-id>/."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from bundle_skill import bundle_skill  # noqa: E402
from remove_source import remove_source  # noqa: E402
from scaffold_skill import scaffold_skill  # noqa: E402
from snapshot_source import snapshot_source  # noqa: E402
from validate_skill import validate_generated_skill  # noqa: E402


def _skill_meta(src_id: str, area_id: str, usage_mode: str = "full_as_is"):
    return {
        "id": src_id,
        "kind": "skill",
        "title": f"Official {src_id}",
        "criterion": 1,
        "authority": {
            "organization": "Official Maintainer Org",
            "author": None,
            "role": "Official Maintainer",
        },
        "proof": [
            {
                "type": "official_maintainer",
                "url": f"https://github.com/official-org/{src_id}",
                "summary": "Official maintainer repository publishing this first-party Agent Skill.",
            }
        ],
        "canonical_urls": [f"https://github.com/official-org/{src_id}"],
        "usage_mode": usage_mode,
        "runtime_requirements": {
            "runtimes": ["python3"],
            "system_clis": [],
            "packages": [],
        },
        "account_requirements": [],
        "covered_areas": [area_id],
        "active_modules": [],
    }


class TestBundledAsIs(unittest.TestCase):
    def _create_staged_skill(self, root: Path, name: str) -> Path:
        staged = root / f"stage-{name}"
        (staged / "references").mkdir(parents=True)
        (staged / "scripts").mkdir(parents=True)
        (staged / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: First-party skill.\n---\n\n"
            "# Official Skill Guide\n\n"
            "See [detail](references/detail.md) and run `scripts/format_data.py`.\n",
            encoding="utf-8",
        )
        (staged / "references" / "detail.md").write_text(
            "# Detail Module\nFollow exact formatting rules.\n", encoding="utf-8"
        )
        (staged / "references" / "extra.md").write_text(
            "# Extra Module\nOptional extra rules.\n", encoding="utf-8"
        )
        (staged / "scripts" / "format_data.py").write_text(
            "import json\n\ndef format_obj(data):\n    return json.dumps(data, indent=2)\n",
            encoding="utf-8",
        )
        return staged

    def test_full_as_is_bundle_preserves_scripts_strips_frontmatter_and_validates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "composite-skill",
                "Composite skill combining bundled AS IS skills.",
                areas=[{"id": "formatting", "title": "Formatting"}],
            )
            staged = self._create_staged_skill(root, "official-fmt")
            snapshot_source(skill_dir, staged, _skill_meta("official-fmt", "formatting", "full_as_is"))

            b_res = bundle_skill(skill_dir, "official-fmt", mode="full_as_is")
            self.assertTrue(b_res["ok"])
            self.assertEqual(b_res["bundle_path"], "references/bundled/official-fmt")
            self.assertIn("GUIDE.md", b_res["bundled_files"])
            self.assertIn("scripts/format_data.py", b_res["bundled_files"])
            self.assertNotIn("SKILL.md", b_res["bundled_files"])

            guide_text = (skill_dir / "references" / "bundled" / "official-fmt" / "GUIDE.md").read_text(encoding="utf-8")
            self.assertFalse(guide_text.startswith("---"))
            self.assertIn("# Official Skill Guide", guide_text)

            # Upstream keeps literal SKILL.md intact for offline diffs
            self.assertTrue((skill_dir / "upstream" / "official-fmt" / "SKILL.md").is_file())

            (skill_dir / "SKILL.md").write_text(
                "---\nname: composite-skill\ndescription: Composite skill combining bundled AS IS skills.\n---\n\n"
                "# Composite Skill\n\n"
                "- [Formatting](references/bundled/official-fmt/GUIDE.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )
            val = validate_generated_skill(skill_dir, auto_install_scanner=False)
            self.assertTrue(val["valid"], val["errors"])

            # Removing the source must also remove references/bundled/official-fmt/
            rem = remove_source(skill_dir, "official-fmt")
            self.assertTrue(rem["ok"])
            self.assertFalse((skill_dir / "references" / "bundled" / "official-fmt").exists())

    def test_partial_as_is_bundle_copies_only_selected_blocks_and_scripts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "partial-skill",
                "Skill using partial AS IS bundle.",
                areas=[{"id": "detail-rules", "title": "Detail Rules"}],
            )
            staged = self._create_staged_skill(root, "official-partial")
            snapshot_source(skill_dir, staged, _skill_meta("official-partial", "detail-rules", "partial_as_is"))

            b_res = bundle_skill(
                skill_dir,
                "official-partial",
                mode="partial_as_is",
                include_paths=["references/detail.md", "scripts/format_data.py"],
            )
            self.assertTrue(b_res["ok"])
            self.assertEqual(b_res["bundled_files"], ["references/detail.md", "scripts/format_data.py"])
            self.assertFalse((skill_dir / "references" / "bundled" / "official-partial" / "references" / "extra.md").exists())
            self.assertTrue((skill_dir / "references" / "bundled" / "official-partial" / "scripts" / "format_data.py").is_file())

            (skill_dir / "SKILL.md").write_text(
                "---\nname: partial-skill\ndescription: Skill using partial AS IS bundle.\n---\n\n"
                "# Partial Skill\n\n"
                "- [Detail Rules](references/bundled/official-partial/references/detail.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )
            val = validate_generated_skill(skill_dir, auto_install_scanner=False)
            self.assertTrue(val["valid"], val["errors"])

    def test_validator_rejects_nested_skill_md_and_orphan_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "bad-bundle",
                "Test bundled validation errors.",
                areas=[{"id": "formatting", "title": "Formatting"}],
            )
            staged = self._create_staged_skill(root, "official-fmt")
            snapshot_source(skill_dir, staged, _skill_meta("official-fmt", "formatting", "full_as_is"))
            bundle_skill(skill_dir, "official-fmt", mode="full_as_is")

            # Introduce phantom nested SKILL.md and omit routing from root SKILL.md
            (skill_dir / "references" / "bundled" / "official-fmt" / "SKILL.md").write_text(
                "---\nname: phantom\ndescription: Bad.\n---\n# Phantom\n", encoding="utf-8"
            )
            (skill_dir / "SKILL.md").write_text(
                "---\nname: bad-bundle\ndescription: Test bundled validation errors.\n---\n\n"
                "# Bad Bundle\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )
            val = validate_generated_skill(skill_dir, auto_install_scanner=False)
            self.assertFalse(val["valid"])
            joined = "\n".join(val["errors"])
            self.assertIn("must be named 'GUIDE.md'", joined)
            self.assertIn("bundled skill 'references/bundled/official-fmt/' is orphaned", joined)

    def test_partial_as_is_omitted_sibling_link_warns_while_full_as_is_broken_link_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # 1. partial_as_is including SKILL.md (which links to omitted references/detail.md) -> valid with warning
            partial_dir = scaffold_skill(
                root,
                "partial-with-guide",
                "Partial AS IS bundle that keeps GUIDE.md and omits sibling docs.",
                areas=[{"id": "detail-rules", "title": "Detail Rules"}],
            )
            staged = self._create_staged_skill(root, "official-partial-guide")
            snapshot_source(partial_dir, staged, _skill_meta("official-partial-guide", "detail-rules", "partial_as_is"))
            bundle_skill(
                partial_dir,
                "official-partial-guide",
                mode="partial_as_is",
                include_paths=["SKILL.md", "scripts/format_data.py"],
            )
            (partial_dir / "SKILL.md").write_text(
                "---\nname: partial-with-guide\ndescription: Partial AS IS bundle that keeps GUIDE.md and omits sibling docs.\n---\n\n"
                "# Partial With Guide\n\n"
                "- [Detail Rules](references/bundled/official-partial-guide/GUIDE.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )
            partial_val = validate_generated_skill(partial_dir, auto_install_scanner=False)
            self.assertTrue(partial_val["valid"], partial_val["errors"])
            self.assertTrue(any("Partial bundle omitted link" in w for w in partial_val["warnings"]))

            # 2. full_as_is with missing internal target -> MUST still fail validation
            full_dir = scaffold_skill(
                root,
                "full-broken-link",
                "Full AS IS bundle with broken internal link must fail.",
                areas=[{"id": "formatting", "title": "Formatting"}],
            )
            snapshot_source(full_dir, staged, _skill_meta("official-full-broken", "formatting", "full_as_is"))
            bundle_skill(full_dir, "official-full-broken", mode="full_as_is")
            (full_dir / "references" / "bundled" / "official-full-broken" / "references" / "detail.md").unlink()
            (full_dir / "SKILL.md").write_text(
                "---\nname: full-broken-link\ndescription: Full AS IS bundle with broken internal link must fail.\n---\n\n"
                "# Full Broken Link\n\n"
                "- [Formatting](references/bundled/official-full-broken/GUIDE.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )
            full_val = validate_generated_skill(full_dir, auto_install_scanner=False)
            self.assertFalse(full_val["valid"])
            self.assertTrue(any("Broken relative link" in e for e in full_val["errors"]))


if __name__ == "__main__":
    unittest.main()
