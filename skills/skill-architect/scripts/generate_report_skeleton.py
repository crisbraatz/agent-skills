#!/usr/bin/env python3
"""Generate policy-enforced report payloads for Create and Update modes.

- Create mode: emits ONLY kept approved sources, active modules, and coverage status.
  Structurally incapable of emitting analyzed-and-discarded candidates.
- Update mode: emits ONLY diffs (additions, edits, removals with explicit partial/complete
  scope) across sources, coverage areas, AND automatically detected active files
  (SKILL.md, references/*, scripts/*, assets/*) via `--before-state`, plus optional
  transient network warnings. Never emits unchanged items or discarded candidates.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from diff_sources import compute_active_file_diffs  # noqa: E402


def build_create_report(skill_dir: Path) -> Dict[str, Any]:
    """Build kept-only report payload for Create mode."""
    skill_dir = skill_dir.resolve()
    manifest = json.loads((skill_dir / "manifest.json").read_text(encoding="utf-8"))

    areas = manifest.get("coverage_areas", [])
    covered_areas = [
        {
            "id": area["id"],
            "title": area.get("title", area["id"]),
            "source_ids": area.get("source_ids", []),
            "active_modules": area.get("active_modules", []),
        }
        for area in areas
        if area.get("status") == "covered"
    ]
    uncovered_gaps = [
        {
            "id": area["id"],
            "title": area.get("title", area["id"]),
        }
        for area in areas
        if area.get("status") == "uncovered"
    ]

    total = len(areas)
    covered_count = len(covered_areas)
    pct = round((covered_count / total) * 100, 1) if total else 0.0

    kept_sources: List[Dict[str, Any]] = []
    for src in manifest.get("sources", []):
        entry: Dict[str, Any] = {
            "id": src["id"],
            "title": src["title"],
            "kind": src["kind"],
            "criterion": src["criterion"],
            "authority": src["authority"],
            "proof": src["proof"],
            "snapshot_path": src["snapshot_path"],
            "covered_areas": src.get("covered_areas", []),
            "active_modules": src.get("active_modules", []),
        }
        for optional_key in ("source_ref", "license", "usage_mode", "runtime_requirements", "account_requirements"):
            if src.get(optional_key) is not None:
                entry[optional_key] = src[optional_key]
        kept_sources.append(entry)

    active_modules_map: Dict[str, List[str]] = {}
    for area in covered_areas:
        for mod in area["active_modules"]:
            active_modules_map.setdefault(mod, []).append(area["id"])

    active_modules = [
        {"path": mod_path, "areas": sorted(set(area_ids))}
        for mod_path, area_ids in sorted(active_modules_map.items())
    ]

    return {
        "mode": "create",
        "skill_name": manifest["skill_name"],
        "destination": str(skill_dir),
        "coverage": {
            "covered_count": covered_count,
            "total_count": total,
            "percentage": pct,
            "covered_areas": covered_areas,
            "uncovered_gaps": uncovered_gaps,
        },
        "active_modules": active_modules,
        "kept_sources": kept_sources,
    }


def build_update_report(
    skill_dir: Path,
    diff_data: Dict[str, Any],
    before_state: Dict[str, Any],
) -> Dict[str, Any]:
    """Build strict diff-only report payload for Update mode from before_state."""
    skill_dir = skill_dir.resolve()
    after_manifest = json.loads((skill_dir / "manifest.json").read_text(encoding="utf-8"))
    before_manifest = before_state["manifest"]

    added: List[Dict[str, Any]] = []
    edited: List[Dict[str, Any]] = []
    removed: List[Dict[str, Any]] = []
    transient_warnings: List[Dict[str, Any]] = []

    # 1. Source diffs (strictly skip 'unchanged')
    for src in diff_data.get("sources", []):
        status = src.get("status")
        if status == "unchanged":
            continue
        if status == "unreachable":
            transient_warnings.append(
                {
                    "source_id": src["id"],
                    "warning": src.get("warning", "Transient network error; local snapshot preserved."),
                }
            )
            continue
        if status == "added":
            added.append(
                {
                    "category": "source",
                    "id": src["id"],
                    "scope": src.get("scope") or "complete",
                    "files_added": src.get("files_added", []),
                }
            )
        elif status == "removed":
            removed.append(
                {
                    "category": "source",
                    "id": src["id"],
                    "scope": src.get("scope") or "complete",
                }
            )
        elif status in {"modified_partial", "modified_complete"}:
            scope = "complete" if status == "modified_complete" else "partial"
            edited.append(
                {
                    "category": "source",
                    "id": src["id"],
                    "scope": scope,
                    "files_added": src.get("files_added", []),
                    "files_removed": src.get("files_removed", []),
                    "files_modified": src.get("files_modified", []),
                }
            )

    # 2. Coverage area & source-set diffs
    before_areas = {a["id"]: a for a in before_manifest.get("coverage_areas", [])}
    after_areas = {a["id"]: a for a in after_manifest.get("coverage_areas", [])}

    for area_id in sorted(set(after_areas) - set(before_areas)):
        added.append(
            {
                "category": "coverage_area",
                "id": area_id,
                "scope": "complete",
                "status": after_areas[area_id].get("status"),
            }
        )
    for area_id in sorted(set(before_areas) - set(after_areas)):
        removed.append(
            {
                "category": "coverage_area",
                "id": area_id,
                "scope": "complete",
            }
        )
    for area_id in sorted(set(before_areas) & set(after_areas)):
        b_area = before_areas[area_id]
        a_area = after_areas[area_id]
        if b_area == a_area:
            continue
        if b_area.get("status") == "covered" and a_area.get("status") == "uncovered":
            removed.append(
                {
                    "category": "coverage_area_coverage",
                    "id": area_id,
                    "scope": "complete",
                    "detail": "Coverage dropped to uncovered.",
                }
            )
        elif b_area.get("status") == "uncovered" and a_area.get("status") == "covered":
            added.append(
                {
                    "category": "coverage_area_coverage",
                    "id": area_id,
                    "scope": "complete",
                    "source_ids": a_area.get("source_ids", []),
                }
            )
        else:
            edited.append(
                {
                    "category": "coverage_area",
                    "id": area_id,
                    "scope": "partial",
                    "before_sources": b_area.get("source_ids", []),
                    "after_sources": a_area.get("source_ids", []),
                }
            )

    # Catch newly added or removed sources committed after diff_sources ran
    diff_source_ids = {s["id"] for s in diff_data.get("sources", [])}
    before_source_ids = {s["id"] for s in before_manifest.get("sources", [])}
    after_source_ids = {s["id"] for s in after_manifest.get("sources", [])}
    for new_sid in sorted(after_source_ids - before_source_ids - diff_source_ids):
        added.append({"category": "source", "id": new_sid, "scope": "complete"})
    already_removed = {r["id"] for r in removed if r["category"] == "source"}
    for del_sid in sorted(before_source_ids - after_source_ids - already_removed):
        removed.append({"category": "source", "id": del_sid, "scope": "complete"})

    # 3. Automatic active-file diffs (SKILL.md, references/*, scripts/*, assets/*)
    for auto_change in compute_active_file_diffs(before_state.get("active_files") or {}, skill_dir):
        entry = {
            "category": "active_module",
            "id": auto_change["path"],
            "scope": auto_change["scope"],
            "detail": auto_change["detail"],
        }
        if auto_change["action"] == "added":
            added.append(entry)
        elif auto_change["action"] == "edited":
            edited.append(entry)
        elif auto_change["action"] == "removed":
            removed.append(entry)

    no_changes = not added and not edited and not removed
    return {
        "mode": "update",
        "skill_name": after_manifest["skill_name"],
        "destination": str(skill_dir),
        "no_changes": no_changes,
        "changes": {
            "added": added,
            "edited": edited,
            "removed": removed,
        },
        "transient_warnings": transient_warnings,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build policy-enforced report payloads for Create and Update modes."
    )
    sub = parser.add_subparsers(dest="mode", required=True)

    p_create = sub.add_parser("create", help="Build kept-only Create mode report.")
    p_create.add_argument("skill_dir", help="Generated skill directory.")

    p_update = sub.add_parser("update", help="Build diff-only Update mode report.")
    p_update.add_argument("skill_dir", help="Updated skill directory.")
    p_update.add_argument("--diff", required=True, help="JSON diff file produced by diff_sources.py.")
    p_update.add_argument(
        "--before-state",
        required=True,
        help="Pre-update state JSON captured by diff_sources.py --capture-before.",
    )

    args = parser.parse_args(argv)
    try:
        if args.mode == "create":
            report = build_create_report(Path(args.skill_dir))
        else:
            diff_data = json.loads(Path(args.diff).read_text(encoding="utf-8"))
            before_state = json.loads(Path(args.before_state).read_text(encoding="utf-8"))
            report = build_update_report(Path(args.skill_dir), diff_data, before_state=before_state)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
