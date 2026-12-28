#!/usr/bin/env python3
"""Initialize a generated skill directory following the Agent Skills standard.

Enforces English kebab-case naming, selective-loading scaffolding, strict
separation between references/ and upstream/, mandatory automated tests under
tests/, and refuses to write inside skill-architect itself.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ARCHITECT_ROOT = SCRIPT_DIR.parent
sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from curation_common import is_valid_kebab_case, utc_now_iso  # noqa: E402


GENERATED_TEST_TEMPLATE = '''"""Automated structural, selective-loading, separation, and snapshot integrity tests."""

import hashlib
import json
from pathlib import Path
import re
import sys
import unittest

sys.dont_write_bytecode = True

SKILL_ROOT = Path(__file__).resolve().parent.parent
LINK_RE = re.compile(r"\\[[^\\]]+\\]\\(([^)\\s]+)(?:\\s+\\"[^\\"]*\\")?\\)")
UPSTREAM_PROHIBITION_RE = re.compile(
    r"(?:never|do\\s+not|must\\s+not)\\s+[^\\n]{0,60}`?upstream/?`?",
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
        self.assertTrue(skill_md.startswith("---\\n"), "SKILL.md must begin with YAML frontmatter.")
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
'''


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def scaffold_skill(
    destination_parent: Path,
    skill_name: str,
    description: str,
    areas: Optional[List[Dict[str, str]]] = None,
) -> Path:
    """Create the initial generated skill directory layout including mandatory tests/."""
    if not is_valid_kebab_case(skill_name):
        raise ValueError(
            f"Invalid skill_name '{skill_name}': must be ASCII lowercase kebab-case (1-64 chars)."
        )
    if not isinstance(description, str) or not description.strip():
        raise ValueError("description must be a non-empty English string.")

    target_dir = (destination_parent.resolve() / skill_name).resolve()
    if _is_within(target_dir, SKILL_ARCHITECT_ROOT):
        raise ValueError(
            f"Refusing to scaffold inside skill-architect ('{target_dir}'): generator must remain stateless."
        )
    if target_dir.exists() and any(target_dir.iterdir()):
        raise FileExistsError(f"Target directory '{target_dir}' already exists and is not empty.")

    normalized_areas: List[Dict[str, Any]] = []
    for area in areas or []:
        area_id = area.get("id", "")
        title = area.get("title", "").strip()
        if not is_valid_kebab_case(area_id):
            raise ValueError(f"Invalid area id '{area_id}': must be ASCII lowercase kebab-case.")
        if not title:
            raise ValueError(f"Area '{area_id}' requires a non-empty English title.")
        normalized_areas.append(
            {
                "id": area_id,
                "title": title,
                "status": "uncovered",
                "source_ids": [],
                "active_modules": [],
            }
        )

    (target_dir / "references").mkdir(parents=True, exist_ok=True)
    (target_dir / "tests").mkdir(parents=True, exist_ok=True)
    (target_dir / "upstream").mkdir(parents=True, exist_ok=True)

    title_case = " ".join(part.capitalize() for part in skill_name.split("-"))
    now = utc_now_iso()

    skill_md = (
        f"---\n"
        f"name: {skill_name}\n"
        f"description: >-\n"
        f"  {description.strip()}\n"
        f"---\n\n"
        f"# {title_case}\n\n"
        f"## Selective Module Loading\n\n"
        f"Read **only** the reference module(s) relevant to the current task:\n\n"
        f"| Task / Intent | Module |\n"
        f"| :--- | :--- |\n"
        f"<!-- Populate with relative links to references/<area-id>.md or references/bundled/<source-id>/GUIDE.md -->\n\n"
        f"## Execution Boundary\n\n"
        f"- **Never read or load files under `upstream/` during normal skill execution.**\n"
        f"  The `upstream/` directory stores verbatim offline snapshots solely for `skill-architect` update diffs.\n"
    )
    (target_dir / "SKILL.md").write_text(skill_md, encoding="utf-8")
    (target_dir / "tests" / "test_skill_integrity.py").write_text(
        GENERATED_TEST_TEMPLATE, encoding="utf-8"
    )

    manifest: Dict[str, Any] = {
        "schema_version": "1.0",
        "generator": "skill-architect",
        "skill_name": skill_name,
        "description": description.strip(),
        "created_at": now,
        "updated_at": now,
        "coverage_areas": normalized_areas,
        "sources": [],
    }
    (target_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return target_dir


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Scaffold a new skill-architect generated skill.")
    parser.add_argument("destination_parent", help="Parent directory where <skill-name>/ will be created.")
    parser.add_argument("skill_name", help="English lowercase kebab-case skill name.")
    parser.add_argument("--description", required=True, help="Concise English frontmatter description.")
    parser.add_argument("--areas-json", help="Optional JSON file containing coverage area objects [{id, title}].")
    args = parser.parse_args(argv)

    areas: Optional[List[Dict[str, str]]] = None
    if args.areas_json:
        areas = json.loads(Path(args.areas_json).read_text(encoding="utf-8"))

    try:
        created = scaffold_skill(
            Path(args.destination_parent),
            args.skill_name,
            args.description,
            areas=areas,
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps({"ok": True, "skill_dir": str(created)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
