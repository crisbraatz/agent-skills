#!/usr/bin/env python3
"""Bundle an approved curated skill AS IS (full or partial) into references/bundled/<source-id>/.

Copies verbatim files from <skill-dir>/upstream/<source-id>/ into
<skill-dir>/references/bundled/<source-id>/ without rewriting scripts or assets.
Renames nested SKILL.md to GUIDE.md with YAML frontmatter stripped so agent
harnesses never accidentally discover a duplicate nested skill.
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
    find_symlinks,
    iter_relative_files,
    parse_frontmatter,
    utc_now_iso,
)


def _copy_entry(src_file: Path, dest_dir: Path, rel_path: str) -> str:
    """Copy a file verbatim, turning top-level SKILL.md into frontmatter-free GUIDE.md."""
    if rel_path == "SKILL.md":
        text = src_file.read_text(encoding="utf-8")
        _, body = parse_frontmatter(text)
        out_path = dest_dir / "GUIDE.md"
        out_path.write_text(body.lstrip("\n"), encoding="utf-8")
        return "GUIDE.md"

    out_path = dest_dir / rel_path
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_file, out_path)
    return rel_path


def bundle_skill(
    skill_dir: Path,
    source_id: str,
    mode: str = "full_as_is",
    include_paths: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Copy an approved curated skill from upstream/ into references/bundled/<source-id>/ AS IS."""
    if mode not in {"full_as_is", "partial_as_is"}:
        raise ValueError(f"Invalid bundle mode '{mode}': expected 'full_as_is' or 'partial_as_is'.")
    if mode == "partial_as_is" and not include_paths:
        raise ValueError("partial_as_is mode requires at least one relative path in include_paths.")

    skill_dir = skill_dir.resolve()
    manifest_path = skill_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found at '{manifest_path}'.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    matching = [s for s in manifest.get("sources", []) if s.get("id") == source_id]
    if not matching:
        raise KeyError(f"Approved source '{source_id}' not found in manifest.json.")

    source_entry = matching[0]
    if source_entry.get("kind") != "skill":
        raise ValueError(
            f"Source '{source_id}' has kind '{source_entry.get('kind')}': only curated skills are bundled AS IS; official docs are synthesized."
        )

    upstream_dir = (skill_dir / source_entry["snapshot_path"]).resolve()
    if not upstream_dir.is_dir():
        raise FileNotFoundError(f"Upstream snapshot directory missing: '{upstream_dir}'.")

    symlinks = find_symlinks(upstream_dir)
    if symlinks:
        raise ValueError(f"Refusing to bundle snapshot containing symlinks: {[r for r, _ in symlinks]}.")

    all_files = iter_relative_files(upstream_dir)
    if mode == "full_as_is":
        selected = all_files
    else:
        normalized_includes = [p.strip("/") for p in (include_paths or []) if p.strip("/")]
        selected = []
        matched_patterns = set()
        for rel, full_path in all_files:
            for inc in normalized_includes:
                if rel == inc or rel.startswith(inc + "/"):
                    selected.append((rel, full_path))
                    matched_patterns.add(inc)
                    break
        missing = sorted(set(normalized_includes) - matched_patterns)
        if missing:
            raise FileNotFoundError(
                f"Requested include path(s) not found in upstream/{source_id}: {missing}."
            )

    if not selected:
        raise ValueError(f"No files selected to bundle for source '{source_id}'.")

    bundled_root = skill_dir / "references" / "bundled"
    bundled_root.mkdir(parents=True, exist_ok=True)
    target_bundle_dir = bundled_root / source_id

    tmp_dir = Path(tempfile.mkdtemp(prefix=f".bundle-{source_id}-", dir=str(bundled_root)))
    bundled_files: List[str] = []
    try:
        for rel, full_path in selected:
            placed_rel = _copy_entry(full_path, tmp_dir, rel)
            bundled_files.append(placed_rel)

        if target_bundle_dir.exists():
            shutil.rmtree(target_bundle_dir)
        tmp_dir.rename(target_bundle_dir)
    except Exception:
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        raise

    # Determine primary active entry module(s) for manifest synchronization
    if "GUIDE.md" in bundled_files:
        primary_modules = [f"references/bundled/{source_id}/GUIDE.md"]
    else:
        md_entries = sorted(f for f in bundled_files if f.lower().endswith(".md"))
        if md_entries:
            primary_modules = [f"references/bundled/{source_id}/{f}" for f in md_entries]
        else:
            primary_modules = [f"references/bundled/{source_id}/{sorted(bundled_files)[0]}"]

    source_entry["usage_mode"] = mode
    source_entry["active_modules"] = primary_modules

    for area in manifest.get("coverage_areas", []):
        if source_id in area.get("source_ids", []):
            existing_mods = list(area.get("active_modules") or [])
            for mod in primary_modules:
                if mod not in existing_mods:
                    existing_mods.append(mod)
            area["active_modules"] = sorted(existing_mods)

    manifest["updated_at"] = utc_now_iso()
    tmp_manifest = manifest_path.with_suffix(".json.tmp")
    tmp_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp_manifest.replace(manifest_path)

    return {
        "ok": True,
        "source_id": source_id,
        "usage_mode": mode,
        "bundle_path": f"references/bundled/{source_id}",
        "active_modules": primary_modules,
        "bundled_files": sorted(bundled_files),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bundle an approved curated skill AS IS (full or partial) into references/bundled/<source-id>/."
    )
    parser.add_argument("skill_dir", help="Target generated skill directory.")
    parser.add_argument("source_id", help="Approved skill source ID present in manifest.json and upstream/.")
    parser.add_argument(
        "--mode",
        choices=["full_as_is", "partial_as_is"],
        default="full_as_is",
        help="Bundle the entire skill AS IS or only selected paths + their scripts/assets.",
    )
    parser.add_argument(
        "--include",
        nargs="+",
        help="Relative file or directory paths inside upstream/<source-id>/ to include (required for partial_as_is).",
    )
    args = parser.parse_args(argv)

    try:
        result = bundle_skill(
            Path(args.skill_dir),
            args.source_id,
            mode=args.mode,
            include_paths=args.include,
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
