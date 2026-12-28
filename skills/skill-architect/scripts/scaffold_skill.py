#!/usr/bin/env python3
"""Initialize a generated skill directory following the Agent Skills standard.

Enforces English kebab-case naming, selective-loading scaffolding, strict
separation between references/ and upstream/, and refuses to write inside
skill-architect itself.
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
    """Create the initial generated skill directory layout."""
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
        f"<!-- Populate with relative links to references/<area-id>.md -->\n\n"
        f"## Execution Boundary\n\n"
        f"- **Never read or load files under `upstream/` during normal skill execution.**\n"
        f"  The `upstream/` directory stores verbatim offline snapshots solely for `skill-architect` update diffs.\n"
    )
    (target_dir / "SKILL.md").write_text(skill_md, encoding="utf-8")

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
