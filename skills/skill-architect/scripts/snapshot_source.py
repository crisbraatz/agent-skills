#!/usr/bin/env python3
"""Snapshot a curated source into <skill-dir>/upstream/<source-id>/.

Enforces symlink blocking, the strict 4-criterion curation metadata check, and
the zero-execution static security scan BEFORE copying a single byte.
"""

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from curation_common import (  # noqa: E402
    compute_sha256,
    find_symlinks,
    iter_relative_files,
    utc_now_iso,
    validate_source_metadata,
)
from security_scan import scan_path  # noqa: E402


def snapshot_source(
    skill_dir: Path,
    staged_source_path: Path,
    metadata: Dict[str, Any],
) -> Dict[str, Any]:
    """Validate, security-scan, and snapshot an approved source atomically."""
    skill_dir = skill_dir.resolve()
    manifest_path = skill_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found at '{manifest_path}'. Run scaffold_skill.py first.")
    if staged_source_path.is_symlink():
        raise ValueError(f"Symlink source path is not permitted: '{staged_source_path}'.")
    if not staged_source_path.exists():
        raise FileNotFoundError(f"Staged source path does not exist: '{staged_source_path}'.")

    staged_resolved = staged_source_path.resolve()
    symlinks = find_symlinks(staged_resolved)
    if symlinks:
        raise ValueError(
            f"Symlinks are prohibited in candidate sources: {[rel for rel, _ in symlinks]}."
        )

    # Gate 1 & 2: Strict 4-criterion authority & anti-leaderboard validation
    meta_errors = validate_source_metadata(metadata)
    if meta_errors:
        raise ValueError("Curation metadata validation failed: " + "; ".join(meta_errors))

    # Gate 3: Zero-execution static security scan
    scan_result = scan_path(staged_resolved)
    if not scan_result["passed"]:
        summary = "; ".join(
            f"{f['rule_id']} ({f['file']}:{f.get('line', 0)})"
            for f in scan_result["findings"]
            if f["severity"] in {"critical", "high"}
        )
        raise ValueError(f"Static security scan blocked source '{metadata['id']}': {summary}")

    source_id = metadata["id"]
    upstream_root = skill_dir / "upstream"
    upstream_root.mkdir(parents=True, exist_ok=True)
    target_snapshot_dir = upstream_root / source_id

    # Copy into an adjacent temp directory first, then swap atomically
    tmp_dir = Path(tempfile.mkdtemp(prefix=f".staging-{source_id}-", dir=str(upstream_root)))
    try:
        if staged_resolved.is_file():
            shutil.copy2(staged_resolved, tmp_dir / staged_resolved.name)
        else:
            for rel_path, full_path in iter_relative_files(staged_resolved):
                dest_file = tmp_dir / rel_path
                dest_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(full_path, dest_file)

        file_records: Dict[str, Dict[str, Any]] = {}
        for rel_path, full_path in iter_relative_files(tmp_dir):
            file_records[rel_path] = {
                "sha256": compute_sha256(full_path),
                "bytes": full_path.stat().st_size,
            }

        if not file_records:
            raise ValueError(f"Staged source '{source_id}' contains no files to snapshot.")

        if target_snapshot_dir.exists():
            shutil.rmtree(target_snapshot_dir)
        tmp_dir.rename(target_snapshot_dir)
    except Exception:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    now = utc_now_iso()
    default_format = "verbatim_tree" if metadata["kind"] == "skill" else "extracted_text"
    source_entry: Dict[str, Any] = {
        "id": source_id,
        "kind": metadata["kind"],
        "title": metadata["title"].strip(),
        "criterion": metadata["criterion"],
        "authority": metadata["authority"],
        "proof": metadata["proof"],
        "canonical_urls": metadata["canonical_urls"],
        "snapshot_path": f"upstream/{source_id}",
        "snapshot_format": metadata.get("snapshot_format") or default_format,
        "retrieved_at": metadata.get("retrieved_at") or now,
        "covered_areas": list(metadata["covered_areas"]),
        "active_modules": list(metadata.get("active_modules") or []),
        "files": file_records,
    }
    if metadata.get("source_ref"):
        source_entry["source_ref"] = metadata["source_ref"]
    if metadata.get("license"):
        source_entry["license"] = metadata["license"].strip()
    if metadata.get("usage_mode"):
        source_entry["usage_mode"] = metadata["usage_mode"]
    if metadata.get("runtime_requirements") is not None:
        source_entry["runtime_requirements"] = metadata["runtime_requirements"]
    if metadata.get("account_requirements") is not None:
        source_entry["account_requirements"] = metadata["account_requirements"]

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    existing_sources = [s for s in manifest.get("sources", []) if s.get("id") != source_id]
    existing_sources.append(source_entry)
    manifest["sources"] = sorted(existing_sources, key=lambda item: item["id"])

    # Keep coverage_areas synchronized with approved sources
    areas_by_id = {area["id"]: area for area in manifest.get("coverage_areas", [])}
    for area_id in source_entry["covered_areas"]:
        if area_id not in areas_by_id:
            areas_by_id[area_id] = {
                "id": area_id,
                "title": " ".join(part.capitalize() for part in area_id.split("-")),
                "status": "covered",
                "source_ids": [source_id],
                "active_modules": list(source_entry["active_modules"]),
            }
        else:
            area_obj = areas_by_id[area_id]
            area_obj["status"] = "covered"
            if source_id not in area_obj["source_ids"]:
                area_obj["source_ids"].append(source_id)
                area_obj["source_ids"].sort()
            for mod in source_entry["active_modules"]:
                if mod not in area_obj["active_modules"]:
                    area_obj["active_modules"].append(mod)
                    area_obj["active_modules"].sort()

    manifest["coverage_areas"] = list(areas_by_id.values())
    manifest["updated_at"] = now

    tmp_manifest = manifest_path.with_suffix(".json.tmp")
    tmp_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp_manifest.replace(manifest_path)

    return {
        "ok": True,
        "source_id": source_id,
        "snapshot_path": f"upstream/{source_id}",
        "snapshot_format": source_entry["snapshot_format"],
        "file_count": len(file_records),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Statically scan, validate, and snapshot an approved source."
    )
    parser.add_argument("skill_dir", help="Target generated skill directory.")
    parser.add_argument("--source-dir", required=True, help="Staged local directory or file to snapshot.")
    parser.add_argument("--metadata", required=True, help="Path to source metadata JSON file.")
    args = parser.parse_args(argv)

    try:
        metadata = json.loads(Path(args.metadata).read_text(encoding="utf-8"))
        result = snapshot_source(Path(args.skill_dir), Path(args.source_dir), metadata)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
