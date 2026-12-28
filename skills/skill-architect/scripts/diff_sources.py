#!/usr/bin/env python3
"""Compare locally archived upstream/ snapshots against freshly staged upstream content,
and capture/diff active skill files (SKILL.md, references/, scripts/, assets/).

Deterministically classifies source and active-module changes as unchanged,
partial edit, complete edit, addition, removal, or transient unreachable warning,
and detects any coverage drop that requires curated replacement search.
"""

import argparse
import difflib
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Set, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from curation_common import compute_sha256, iter_relative_files, utc_now_iso  # noqa: E402


COMPLETE_REWRITE_SIMILARITY_THRESHOLD = 0.25
ACTIVE_SUBDIRS = ("references", "scripts", "assets", "tests")


def _read_text_safe(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1", errors="replace")


def collect_active_files(skill_dir: Path) -> Dict[str, Dict[str, Any]]:
    """Collect SHA-256 and text snapshots of active skill files (excluding upstream/ and manifest.json)."""
    skill_dir = skill_dir.resolve()
    records: Dict[str, Dict[str, Any]] = {}

    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_file() and not skill_md.is_symlink():
        records["SKILL.md"] = {
            "sha256": compute_sha256(skill_md),
            "text": _read_text_safe(skill_md),
        }

    for subdir in ACTIVE_SUBDIRS:
        sub_path = skill_dir / subdir
        if not sub_path.is_dir():
            continue
        for rel, full_path in iter_relative_files(sub_path):
            key = f"{subdir}/{rel}"
            raw = full_path.read_bytes()
            is_binary = b"\x00" in raw[:8192]
            records[key] = {
                "sha256": compute_sha256(full_path),
                "text": None if is_binary else _read_text_safe(full_path),
            }

    return records


def capture_before_state(skill_dir: Path) -> Dict[str, Any]:
    """Capture pre-update manifest.json and active file hashes/text for automatic update diffing."""
    skill_dir = skill_dir.resolve()
    manifest_path = skill_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found at '{manifest_path}'.")
    return {
        "captured_at": utc_now_iso(),
        "manifest": json.loads(manifest_path.read_text(encoding="utf-8")),
        "active_files": collect_active_files(skill_dir),
    }


def compute_active_file_diffs(
    before_active: Dict[str, Dict[str, Any]],
    skill_dir: Path,
) -> List[Dict[str, Any]]:
    """Automatically compute added, edited (partial|complete), and removed active files."""
    after_active = collect_active_files(skill_dir)
    changes: List[Dict[str, Any]] = []

    for path_key in sorted(set(after_active) - set(before_active)):
        changes.append(
            {
                "action": "added",
                "path": path_key,
                "scope": "complete",
                "detail": "New active file added.",
            }
        )

    for path_key in sorted(set(before_active) - set(after_active)):
        changes.append(
            {
                "action": "removed",
                "path": path_key,
                "scope": "complete",
                "detail": "Active file removed.",
            }
        )

    for path_key in sorted(set(before_active) & set(after_active)):
        old_rec = before_active[path_key]
        new_rec = after_active[path_key]
        if old_rec.get("sha256") == new_rec.get("sha256"):
            continue
        old_text = old_rec.get("text")
        new_text = new_rec.get("text")
        if isinstance(old_text, str) and isinstance(new_text, str):
            ratio = difflib.SequenceMatcher(None, old_text, new_text).ratio()
            scope = "complete" if ratio < COMPLETE_REWRITE_SIMILARITY_THRESHOLD else "partial"
            diff_lines = list(
                difflib.unified_diff(
                    old_text.splitlines(),
                    new_text.splitlines(),
                    lineterm="",
                    n=0,
                )
            )
            added_lines = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
            removed_lines = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
            detail = f"+{added_lines}/-{removed_lines} lines (similarity {round(ratio, 3)})."
        else:
            scope = "complete"
            detail = "Binary asset replaced."
        changes.append(
            {
                "action": "edited",
                "path": path_key,
                "scope": scope,
                "detail": detail,
            }
        )

    return changes


def _compare_directories(old_dir: Path, new_dir: Path) -> Dict[str, Any]:
    old_files = {rel: path for rel, path in iter_relative_files(old_dir)}
    new_files = {rel: path for rel, path in iter_relative_files(new_dir)}

    added = sorted(set(new_files) - set(old_files))
    removed = sorted(set(old_files) - set(new_files))
    common = sorted(set(old_files) & set(new_files))

    modified_files: List[Dict[str, Any]] = []
    unchanged_count = 0

    for rel in common:
        old_hash = compute_sha256(old_files[rel])
        new_hash = compute_sha256(new_files[rel])
        if old_hash == new_hash:
            unchanged_count += 1
            continue

        old_text = _read_text_safe(old_files[rel])
        new_text = _read_text_safe(new_files[rel])
        ratio = difflib.SequenceMatcher(None, old_text, new_text).ratio()
        diff_lines = list(
            difflib.unified_diff(
                old_text.splitlines(),
                new_text.splitlines(),
                fromfile=f"before/{rel}",
                tofile=f"after/{rel}",
                lineterm="",
                n=1,
            )
        )
        added_lines = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
        removed_lines = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
        file_scope = "complete" if ratio < COMPLETE_REWRITE_SIMILARITY_THRESHOLD else "partial"
        modified_files.append(
            {
                "file": rel,
                "scope": file_scope,
                "similarity": round(ratio, 3),
                "lines_added": added_lines,
                "lines_removed": removed_lines,
            }
        )

    if not added and not removed and not modified_files:
        status = "unchanged"
        scope = None
    elif (
        unchanged_count == 0
        and not common
        and added
        and removed
    ) or (
        unchanged_count == 0
        and modified_files
        and all(item["scope"] == "complete" for item in modified_files)
    ):
        status = "modified_complete"
        scope = "complete"
    else:
        status = "modified_partial"
        scope = "partial"

    return {
        "status": status,
        "scope": scope,
        "files_added": added,
        "files_removed": removed,
        "files_modified": modified_files,
        "unchanged_file_count": unchanged_count,
    }


def diff_sources(
    skill_dir: Path,
    staging_root: Optional[Path] = None,
    removed_sources: Optional[Set[str]] = None,
    unreachable_sources: Optional[Set[str]] = None,
    dropped_area_pairs: Optional[List[Tuple[str, str]]] = None,
) -> Dict[str, Any]:
    """Compare local upstream snapshots against staged refreshes and compute coverage impact."""
    skill_dir = skill_dir.resolve()
    manifest_path = skill_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Manifest not found at '{manifest_path}'.")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    removed_set = removed_sources or set()
    unreachable_set = unreachable_sources or set()
    dropped_pairs = dropped_area_pairs or []

    sources_by_id = {src["id"]: src for src in manifest.get("sources", [])}
    source_diffs: List[Dict[str, Any]] = []

    for src_id in sorted(sources_by_id):
        src = sources_by_id[src_id]
        old_dir = skill_dir / src["snapshot_path"]

        if src_id in removed_set:
            source_diffs.append(
                {
                    "id": src_id,
                    "title": src.get("title", src_id),
                    "status": "removed",
                    "scope": "complete",
                    "covered_areas": src.get("covered_areas", []),
                    "active_modules": src.get("active_modules", []),
                }
            )
            continue

        if src_id in unreachable_set:
            source_diffs.append(
                {
                    "id": src_id,
                    "title": src.get("title", src_id),
                    "status": "unreachable",
                    "scope": None,
                    "covered_areas": src.get("covered_areas", []),
                    "active_modules": src.get("active_modules", []),
                    "warning": "Transient network error; existing local snapshot preserved.",
                }
            )
            continue

        if staging_root is not None:
            staged_dir = staging_root.resolve() / src_id
            if staged_dir.exists():
                comparison = _compare_directories(old_dir, staged_dir)
                source_diffs.append(
                    {
                        "id": src_id,
                        "title": src.get("title", src_id),
                        "covered_areas": src.get("covered_areas", []),
                        "active_modules": src.get("active_modules", []),
                        **comparison,
                    }
                )
                continue

        source_diffs.append(
            {
                "id": src_id,
                "title": src.get("title", src_id),
                "status": "unchanged",
                "scope": None,
                "covered_areas": src.get("covered_areas", []),
                "active_modules": src.get("active_modules", []),
            }
        )

    # Detect newly staged sources not yet present in manifest
    if staging_root is not None and staging_root.exists():
        for child in sorted(staging_root.iterdir()):
            if child.is_dir() and child.name not in sources_by_id:
                new_files = [rel for rel, _ in iter_relative_files(child)]
                if new_files:
                    source_diffs.append(
                        {
                            "id": child.name,
                            "title": child.name,
                            "status": "added",
                            "scope": "complete",
                            "files_added": new_files,
                            "files_removed": [],
                            "files_modified": [],
                        }
                    )

    # Compute coverage drop across all covered areas
    dropped_by_source_area = set(dropped_pairs)
    dropped_areas: List[str] = []
    for area in manifest.get("coverage_areas", []):
        if area.get("status") != "covered":
            continue
        area_id = area["id"]
        remaining_providers = [
            sid
            for sid in area.get("source_ids", [])
            if sid not in removed_set and (sid, area_id) not in dropped_by_source_area
        ]
        if not remaining_providers:
            dropped_areas.append(area_id)

    has_changes = any(
        item["status"] in {"added", "removed", "modified_partial", "modified_complete"}
        for item in source_diffs
    )

    return {
        "skill_name": manifest.get("skill_name"),
        "has_changes": has_changes,
        "coverage_dropped": bool(dropped_areas),
        "dropped_areas": sorted(dropped_areas),
        "sources": source_diffs,
    }


def _parse_csv(raw: Optional[str]) -> Set[str]:
    if not raw:
        return set()
    return {item.strip() for item in raw.split(",") if item.strip()}


def _parse_dropped_pairs(raw: Optional[str]) -> List[Tuple[str, str]]:
    pairs: List[Tuple[str, str]] = []
    if not raw:
        return pairs
    for token in raw.split(","):
        token = token.strip()
        if ":" in token:
            src_id, area_id = token.split(":", 1)
            pairs.append((src_id.strip(), area_id.strip()))
    return pairs


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Diff local upstream/ snapshots against staged upstream updates or capture pre-update state."
    )
    parser.add_argument("skill_dir", help="Target generated skill directory.")
    parser.add_argument(
        "--capture-before",
        help="Capture pre-update manifest.json and active file hashes into this JSON path and exit.",
    )
    parser.add_argument("--staging-root", help="Directory containing staged <source-id>/ folders.")
    parser.add_argument("--removed-sources", help="Comma-separated source IDs permanently removed or disqualified.")
    parser.add_argument("--unreachable-sources", help="Comma-separated source IDs temporarily unreachable.")
    parser.add_argument(
        "--dropped-area-sources",
        help="Comma-separated source_id:area_id pairs where an updated source dropped coverage of an area.",
    )
    parser.add_argument("--output", help="Optional path to write JSON diff output.")
    args = parser.parse_args(argv)

    try:
        if args.capture_before:
            state = capture_before_state(Path(args.skill_dir))
            out_path = Path(args.capture_before)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
            print(
                json.dumps(
                    {
                        "ok": True,
                        "before_state_path": str(out_path),
                        "active_file_count": len(state["active_files"]),
                    },
                    indent=2,
                )
            )
            return 0

        result = diff_sources(
            Path(args.skill_dir),
            staging_root=Path(args.staging_root) if args.staging_root else None,
            removed_sources=_parse_csv(args.removed_sources),
            unreachable_sources=_parse_csv(args.unreachable_sources),
            dropped_area_pairs=_parse_dropped_pairs(args.dropped_area_sources),
        )
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1

    payload = json.dumps(result, indent=2)
    if args.output:
        Path(args.output).write_text(payload + "\n", encoding="utf-8")
    print(payload)
    return 0


if __name__ == "__main__":
    sys.exit(main())
