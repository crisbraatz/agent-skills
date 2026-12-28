"""Automated structural, selective-loading, separation, and snapshot integrity tests."""

import hashlib
import json
from pathlib import Path
import re
import sys
import unittest

sys.dont_write_bytecode = True

SKILL_ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
UPSTREAM_PROHIBITION_RE = re.compile(
    r"(?:never|do\s+not|must\s+not)\s+[^\n]{0,60}`?upstream/?`?",
    re.IGNORECASE,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _relative_links(text: str):
    links = []
    for match in LINK_RE.finditer(text):
        target = match.group(1).strip()
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = target.split("#", 1)[0]
        if target:
            links.append(target)
    return links


class TestSkillIntegrity(unittest.TestCase):
    def test_skill_md_frontmatter_and_upstream_boundary(self):
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill_md.startswith("---\n"), "SKILL.md must begin with YAML frontmatter.")
        self.assertIn(f"name: {SKILL_ROOT.name}", skill_md)
        self.assertLessEqual(len(skill_md.splitlines()), 500)
        self.assertRegex(skill_md, UPSTREAM_PROHIBITION_RE)

        for link in _relative_links(skill_md):
            self.assertNotIn("upstream/", link, f"SKILL.md must never link to upstream/: {link}")
            resolved = (SKILL_ROOT / link).resolve()
            self.assertTrue(resolved.exists(), f"Broken relative link in SKILL.md: {link}")

    def test_selective_loading_and_bundled_hygiene(self):
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        routed = {
            (SKILL_ROOT / link).resolve().relative_to(SKILL_ROOT).as_posix()
            for link in _relative_links(skill_md)
            if (SKILL_ROOT / link).exists()
        }
        refs_dir = SKILL_ROOT / "references"
        if refs_dir.is_dir():
            for md_file in sorted(refs_dir.rglob("*.md")):
                rel = md_file.relative_to(SKILL_ROOT).as_posix()
                if rel.startswith("references/bundled/"):
                    self.assertNotEqual(
                        md_file.name,
                        "SKILL.md",
                        f"Bundled skill entry must be GUIDE.md, not SKILL.md: {rel}",
                    )
                else:
                    self.assertIn(rel, routed, f"Active reference module not routed in SKILL.md: {rel}")

                text = md_file.read_text(encoding="utf-8", errors="replace")
                for link in _relative_links(text):
                    self.assertNotIn("upstream/", link, f"{rel} must never link to upstream/: {link}")

            bundled_dir = refs_dir / "bundled"
            if bundled_dir.is_dir():
                for child in sorted(bundled_dir.iterdir()):
                    if child.is_dir():
                        prefix = f"references/bundled/{child.name}/"
                        self.assertTrue(
                            any(item.startswith(prefix) for item in routed),
                            f"Bundled skill {prefix} has no routed entry in SKILL.md.",
                        )

    def test_manifest_coverage_and_upstream_checksums(self):
        manifest = json.loads((SKILL_ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest.get("skill_name"), SKILL_ROOT.name)
        for forbidden in ("rejected_sources", "discarded_sources", "rejected_candidates"):
            self.assertNotIn(forbidden, manifest)

        source_ids = set()
        for src in manifest.get("sources", []):
            source_ids.add(src["id"])
            snap_dir = SKILL_ROOT / src["snapshot_path"]
            self.assertTrue(snap_dir.is_dir(), f"Missing snapshot directory: {src['snapshot_path']}")
            for rel_file, meta in (src.get("files") or {}).items():
                full_file = snap_dir / rel_file
                self.assertTrue(full_file.is_file(), f"Missing snapshot file: {full_file}")
                self.assertEqual(_sha256(full_file), meta.get("sha256"), f"Checksum mismatch: {rel_file}")

        for area in manifest.get("coverage_areas", []):
            if area.get("status") == "covered":
                self.assertTrue(area.get("source_ids"), f"Covered area {area['id']} has no source_ids.")
                for sid in area["source_ids"]:
                    self.assertIn(sid, source_ids)
                for mod in area.get("active_modules") or []:
                    self.assertTrue((SKILL_ROOT / mod).is_file(), f"Missing active module: {mod}")


if __name__ == "__main__":
    unittest.main()
