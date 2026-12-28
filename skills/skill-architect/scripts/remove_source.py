#!/usr/bin/env python3
"""Atomically remove a source from a generated skill during Update mode.

Deletes <skill-dir>/upstream/<source-id>/, removes the source from manifest.json,
updates coverage_areas (downgrading any area with zero remaining sources to
'uncovered'), and writes manifest.json atomically.
"""

import argparse
import json
from pathlib import Path
import shutil
import sys
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from curation_common import utc_now_iso  # noqa: E402


def remove_source(skill_dir: Path, source_id: str) -> Dict[str, Any]:
    """Remove an approved source and recalculate coverage_areas atomically."""
    skill_dir = skill_dir.resolve()
    manifest_path = skill_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found at '{manifest_path}'.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    sources = manifest.get("sources", [])
    matching = [s for s in sources if s.get("id") == source_id]
    if not matching:
        raise KeyError(f"Source '{source_id}' not found in manifest.json.")

    target_src = matching[0]
    snap_rel = target_src.get("snapshot_path") or f"upstream/{source_id}"
    snap_dir = (skill_dir / snap_rel).resolve()
    upstream_root = (skill_dir / "upstream").resolve()

    # Safety check: only delete directories strictly inside <skill-dir>/upstream/
    try:
        snap_dir.relative_to(upstream_root)
    except ValueError as exc:
        raise ValueError(f"Refusing to remove path outside upstream/: '{snap_dir}'.") from exc

    if snap_dir.exists():
        shutil.rmtree(snap_dir)

    # Also remove bundled AS IS directory if this source was bundled under references/bundled/<source-id>/
    bundled_dir = (skill_dir / "references" / "bundled" / source_id).resolve()
    bundled_root = (skill_dir / "references" / "bundled").resolve()
    if bundled_dir.exists():
        try:
            bundled_dir.relative_to(bundled_root)
            shutil.rmtree(bundled_dir)
        except ValueError:
            pass

    manifest["sources"] = [s for s in sources if s.get("id") != source_id]

    bundled_prefix = f"references/bundled/{source_id}/"
    newly_uncovered: List[str] = []
    for area in manifest.get("coverage_areas", []):
        area_sources = [sid for sid in area.get("source_ids", []) if sid != source_id]
        area["source_ids"] = area_sources
        area["active_modules"] = [
            mod for mod in (area.get("active_modules") or []) if not mod.startswith(bundled_prefix)
        ]
        if area.get("status") == "covered" and not area_sources:
            area["status"] = "uncovered"
            area["active_modules"] = []
            newly_uncovered.append(area["id"])

    manifest["updated_at"] = utc_now_iso()
    tmp_manifest = manifest_path.with_suffix(".json.tmp")
    tmp_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp_manifest.replace(manifest_path)

    return {
        "ok": True,
        "removed_source_id": source_id,
        "newly_uncovered_areas": sorted(newly_uncovered),
        "remaining_sources_count": len(manifest["sources"]),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Atomically remove a source snapshot and recalculate coverage_areas."
    )
    parser.add_argument("skill_dir", help="Target generated skill directory.")
    parser.add_argument("source_id", help="Source ID to remove.")
    args = parser.parse_args(argv)

    try:
        result = remove_source(Path(args.skill_dir), args.source_id)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
