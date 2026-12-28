#!/usr/bin/env python3
"""Deterministic validator for generated skills and for skill-architect itself.

Enforces:
- Agent Skills open-standard SKILL.md frontmatter & lean entrypoint
- Strict 4-criterion authority metadata, anti-leaderboard & anti-boilerplate rules
- Circular Criterion 2 proof warning
- Zero-execution static security scan via NVIDIA SkillSpector + policy pre-checks
- Strict separation between active references/ (including references/bundled/) and archival upstream/
- Selective loading (no orphan synthesized modules, every bundled skill routed, no orphan custom scripts)
- No phantom nested SKILL.md inside references/bundled/ (must be GUIDE.md)
- Bidirectional manifest.json <-> references/ consistency
- Exact SHA-256 snapshot integrity and zero untracked upstream files
- English-only structural naming (preserving verbatim third-party filenames in upstream/ & references/bundled/)
- Lightweight English prose check on generated SKILL.md and synthesized references/
- Static JSON syntax check across active files
- Statelessness of skill-architect (--self mode)
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
from typing import Any, Dict, List, Optional, Set

SCRIPT_DIR = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from curation_common import (  # noqa: E402
    ENGLISH_FILENAME_RE,
    FORBIDDEN_MANIFEST_KEYS,
    TIER1_RUNTIMES,
    check_circular_criterion2_proof,
    compute_sha256,
    detect_non_english_tokens,
    is_valid_kebab_case,
    iter_relative_files,
    parse_frontmatter,
    validate_source_metadata,
)
from security_scan import scan_path  # noqa: E402


MARKDOWN_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
UPSTREAM_REF_PATH_RE = re.compile(r"(?:\./|\.\./)upstream/|\bupstream/[a-z0-9_-]+/")
UPSTREAM_PROHIBITION_RE = re.compile(
    r"(?:never|do\s+not|must\s+not)\s+[^\n]{0,60}`?upstream/?`?",
    re.IGNORECASE,
)

ALLOWED_SELF_TOP_LEVEL = {"SKILL.md", "references", "scripts", "tests"}


def _extract_relative_links(markdown_text: str) -> List[str]:
    links: List[str] = []
    for match in MARKDOWN_LINK_RE.finditer(markdown_text):
        target = match.group(1).strip()
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        target = target.split("#", 1)[0]
        if target:
            links.append(target)
    return links


def _check_english_naming(skill_dir: Path) -> List[str]:
    errors: List[str] = []
    for path in sorted(skill_dir.rglob("*")):
        rel = path.relative_to(skill_dir)
        parts = rel.parts
        if not parts:
            continue
        if parts[0] == "upstream":
            continue
        # Preserve verbatim AS IS filenames inside references/bundled/<source-id>/
        if len(parts) >= 3 and parts[0] == "references" and parts[1] == "bundled":
            if len(parts) == 3 and path.is_dir():
                if not is_valid_kebab_case(path.name):
                    errors.append(
                        f"Bundled directory '{rel.as_posix()}' must use ASCII lowercase kebab-case source ID."
                    )
            continue
        if any(part == "__pycache__" for part in parts) or path.name == ".DS_Store":
            continue
        name = path.name
        if name in {"SKILL.md", "manifest.json"}:
            continue
        if path.is_dir():
            if not is_valid_kebab_case(name):
                errors.append(f"Directory '{rel.as_posix()}' must use ASCII lowercase kebab-case English naming.")
        else:
            if parts[0] in {"scripts", "tests"}:
                if not re.fullmatch(r"[a-z0-9_]+(?:\.[a-z0-9]+)?", name):
                    errors.append(f"Python/test file '{rel.as_posix()}' must use ASCII lowercase English naming.")
            elif not ENGLISH_FILENAME_RE.fullmatch(name):
                errors.append(f"File '{rel.as_posix()}' must use ASCII lowercase kebab-case English naming.")
    return errors


def validate_generated_skill(skill_dir: Path, auto_install_scanner: bool = True) -> Dict[str, Any]:
    """Validate a generated skill against all hard invariants."""
    skill_dir = skill_dir.resolve()
    errors: List[str] = []
    warnings: List[str] = []

    if not skill_dir.is_dir():
        return {
            "valid": False,
            "target": str(skill_dir),
            "error_count": 1,
            "errors": ["Target skill directory does not exist."],
            "warnings": [],
        }

    skill_md_path = skill_dir / "SKILL.md"
    manifest_path = skill_dir / "manifest.json"
    references_dir = skill_dir / "references"
    bundled_dir = references_dir / "bundled"
    scripts_dir = skill_dir / "scripts"
    tests_dir = skill_dir / "tests"
    upstream_dir = skill_dir / "upstream"

    all_active_markdown_texts: List[str] = []
    synthesized_reference_md_files: Set[str] = set()
    bundled_source_ids: Set[str] = set()

    # Pre-read manifest usage_mode map so partial_as_is bundles allow intentionally omitted sibling links as warnings
    partial_bundled_ids: Set[str] = set()
    if manifest_path.is_file():
        try:
            pre_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(pre_manifest, dict):
                for src in pre_manifest.get("sources") or []:
                    if isinstance(src, dict) and src.get("usage_mode") == "partial_as_is" and isinstance(src.get("id"), str):
                        partial_bundled_ids.add(src["id"])
        except json.JSONDecodeError:
            pass

    # 1. SKILL.md frontmatter, structure & English check
    skill_md_text = ""
    if not skill_md_path.is_file():
        errors.append("Missing required SKILL.md.")
    else:
        skill_md_text = skill_md_path.read_text(encoding="utf-8")
        all_active_markdown_texts.append(skill_md_text)
        frontmatter, _ = parse_frontmatter(skill_md_text)
        if frontmatter is None:
            errors.append("SKILL.md is missing valid YAML frontmatter delimited by '---'.")
        else:
            fm_name = frontmatter.get("name", "")
            fm_desc = frontmatter.get("description", "")
            if not is_valid_kebab_case(fm_name):
                errors.append(f"SKILL.md frontmatter 'name' ('{fm_name}') must be ASCII lowercase kebab-case.")
            elif fm_name != skill_dir.name:
                errors.append(
                    f"SKILL.md frontmatter 'name' ('{fm_name}') must match directory name ('{skill_dir.name}')."
                )
            if not fm_desc.strip():
                errors.append("SKILL.md frontmatter 'description' must be non-empty.")

        line_count = len(skill_md_text.splitlines())
        if line_count > 500:
            errors.append(f"SKILL.md exceeds progressive-disclosure limit ({line_count} > 500 lines).")

        if not UPSTREAM_PROHIBITION_RE.search(skill_md_text):
            errors.append("SKILL.md must explicitly instruct agents never to load files under 'upstream/'.")

        non_en = detect_non_english_tokens(skill_md_text)
        if non_en:
            errors.append(f"English-only violation in SKILL.md: detected non-English tokens {non_en[:5]}.")

    # 2. Selective loading, internal links, bundled AS IS hygiene & strict separation
    linked_targets: Set[str] = set()
    if skill_md_text:
        for link in _extract_relative_links(skill_md_text):
            normalized = link[2:] if link.startswith("./") else link
            if normalized.startswith("upstream/") or "/upstream/" in f"/{normalized}":
                errors.append(f"Separation violation: SKILL.md links to archival upstream path '{link}'.")
                continue
            resolved = (skill_dir / normalized).resolve()
            if not resolved.exists():
                errors.append(f"Broken relative link in SKILL.md: '{link}'.")
            else:
                try:
                    linked_targets.add(resolved.relative_to(skill_dir).as_posix())
                except ValueError:
                    errors.append(f"Relative link in SKILL.md escapes skill directory: '{link}'.")

        if UPSTREAM_REF_PATH_RE.search(skill_md_text):
            errors.append("Separation violation: SKILL.md references a concrete path inside 'upstream/'.")

    if bundled_dir.is_dir():
        for entry in sorted(bundled_dir.iterdir()):
            if entry.is_dir():
                bundled_source_ids.add(entry.name)

    if references_dir.is_dir():
        for rel_path, full_path in iter_relative_files(references_dir):
            mod_rel = f"references/{rel_path}"
            is_bundled = rel_path.startswith("bundled/")

            if is_bundled:
                # Forbid literal SKILL.md inside references/bundled/ to prevent phantom duplicate skill discovery
                if full_path.name == "SKILL.md":
                    errors.append(
                        f"Bundled naming violation: '{mod_rel}' must be named 'GUIDE.md' (without YAML frontmatter) to prevent duplicate skill discovery."
                    )
            else:
                if full_path.suffix.lower() == ".md":
                    synthesized_reference_md_files.add(mod_rel)
                    if mod_rel not in linked_targets:
                        errors.append(
                            f"Selective-loading violation: active module '{mod_rel}' is orphaned (not routed in SKILL.md)."
                        )

            if full_path.suffix.lower() == ".md":
                mod_text = full_path.read_text(encoding="utf-8", errors="replace")
                all_active_markdown_texts.append(mod_text)

                for link in _extract_relative_links(mod_text):
                    if "upstream/" in link:
                        errors.append(f"Separation violation: '{mod_rel}' links to '{link}'.")
                        continue
                    resolved = (full_path.parent / link).resolve()
                    if not resolved.exists():
                        rel_parts = Path(rel_path).parts
                        bundle_id = rel_parts[1] if is_bundled and len(rel_parts) >= 2 else None
                        if bundle_id and bundle_id in partial_bundled_ids:
                            warnings.append(
                                f"Partial bundle omitted link in '{mod_rel}': '{link}' (target intentionally omitted in partial_as_is mode)."
                            )
                        else:
                            errors.append(f"Broken relative link in '{mod_rel}': '{link}'.")
                    else:
                        try:
                            resolved.relative_to(skill_dir)
                        except ValueError:
                            errors.append(f"Relative link in '{mod_rel}' escapes skill directory: '{link}'.")

                if UPSTREAM_REF_PATH_RE.search(mod_text):
                    errors.append(f"Separation violation: '{mod_rel}' references a path inside 'upstream/'.")

                if not is_bundled:
                    non_en = detect_non_english_tokens(mod_text)
                    if non_en:
                        errors.append(
                            f"English-only violation in '{mod_rel}': detected non-English tokens {non_en[:5]}."
                        )

    # Every bundled skill directory must have at least one file routed from root SKILL.md
    for b_id in sorted(bundled_source_ids):
        prefix = f"references/bundled/{b_id}/"
        if not any(target.startswith(prefix) for target in linked_targets):
            errors.append(
                f"Selective-loading violation: bundled skill '{prefix}' is orphaned (no entry file routed in SKILL.md)."
            )

    # 3. Mandatory tests/ directory, orphan custom script detection & static JSON check
    if not tests_dir.is_dir():
        errors.append("Missing required tests/ directory: every skill generated by skill-architect must include automated tests.")
    else:
        test_files = [
            rel
            for rel, full_path in iter_relative_files(tests_dir)
            if full_path.name.startswith("test_") and full_path.suffix == ".py"
        ]
        if not test_files:
            errors.append("Missing required automated test files under tests/ (expected at least one 'tests/test_*.py').")

    if scripts_dir.is_dir():
        combined_md = "\n".join(all_active_markdown_texts)
        for rel_path, _ in iter_relative_files(scripts_dir):
            script_rel = f"scripts/{rel_path}"
            if script_rel not in combined_md and Path(rel_path).name not in combined_md:
                errors.append(
                    f"Orphan script violation: '{script_rel}' is not referenced in SKILL.md or any references/*.md file."
                )

    for rel_path, full_path in iter_relative_files(skill_dir):
        if rel_path.startswith("upstream/") or rel_path == "manifest.json":
            continue
        if full_path.suffix.lower() == ".json":
            try:
                json.loads(full_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                errors.append(f"Invalid JSON syntax in '{rel_path}': {exc}.")

    # 4. English-only structural naming
    errors.extend(_check_english_naming(skill_dir))

    # 5. manifest.json & upstream/ snapshot integrity
    if not manifest_path.is_file():
        errors.append("Missing required manifest.json.")
    else:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in manifest.json: {exc}.")
            manifest = None

        if isinstance(manifest, dict):
            forbidden_present = sorted(FORBIDDEN_MANIFEST_KEYS & set(manifest.keys()))
            if forbidden_present:
                errors.append(
                    f"Policy violation: manifest.json must not persist discarded candidates (found keys: {forbidden_present})."
                )

            if manifest.get("skill_name") != skill_dir.name:
                errors.append("manifest.json 'skill_name' must match skill directory name.")

            desc_non_en = detect_non_english_tokens(manifest.get("description", ""))
            if desc_non_en:
                errors.append(f"English-only violation in manifest.json description: {desc_non_en[:5]}.")

            sources = manifest.get("sources")
            if not isinstance(sources, list):
                errors.append("manifest.json 'sources' must be a list.")
                sources = []

            approved_source_ids: Set[str] = set()
            expected_upstream_files: Set[str] = set()
            proof_summary_counts: Dict[str, int] = {}

            for src in sources:
                errors.extend(validate_source_metadata(src))
                c2_warning = check_circular_criterion2_proof(src)
                if c2_warning:
                    warnings.append(c2_warning)

                # Warn on non-Tier-1 runtimes so user approval is visible
                rt_reqs = src.get("runtime_requirements") or {}
                if isinstance(rt_reqs, dict):
                    for rt in rt_reqs.get("runtimes") or []:
                        if isinstance(rt, str) and rt.strip().lower() not in TIER1_RUNTIMES:
                            warnings.append(
                                f"Source '{src.get('id')}': declares non-Tier-1 runtime '{rt}'; confirm explicit domain approval."
                            )

                src_id = src.get("id", "")
                if src_id in approved_source_ids:
                    errors.append(f"Duplicate source id '{src_id}' in manifest.json.")
                approved_source_ids.add(src_id)

                for proof_item in src.get("proof") or []:
                    if isinstance(proof_item, dict) and isinstance(proof_item.get("summary"), str):
                        norm_summary = " ".join(proof_item["summary"].strip().lower().split())
                        if norm_summary:
                            proof_summary_counts[norm_summary] = proof_summary_counts.get(norm_summary, 0) + 1

                expected_snap = f"upstream/{src_id}"
                snap_path_str = src.get("snapshot_path")
                if snap_path_str != expected_snap:
                    errors.append(f"Source '{src_id}': snapshot_path must be '{expected_snap}'.")

                snap_dir = skill_dir / expected_snap
                if not snap_dir.is_dir():
                    errors.append(f"Source '{src_id}': missing local snapshot directory '{expected_snap}'.")
                    continue

                files_map = src.get("files")
                if not isinstance(files_map, dict) or not files_map:
                    errors.append(f"Source '{src_id}': files checksum map must be a non-empty object.")
                    continue

                for rel_file, meta in files_map.items():
                    full_snap_file = snap_dir / rel_file
                    expected_upstream_files.add(f"{src_id}/{rel_file}")
                    if not full_snap_file.is_file():
                        errors.append(f"Source '{src_id}': missing snapshotted file '{expected_snap}/{rel_file}'.")
                        continue
                    actual_hash = compute_sha256(full_snap_file)
                    if meta.get("sha256") != actual_hash:
                        errors.append(
                            f"Checksum mismatch for '{expected_snap}/{rel_file}': expected {meta.get('sha256')}, got {actual_hash}."
                        )

            # Reject copy-pasted identical boilerplate proof summaries across 3+ distinct sources
            for repeated_summary, count in sorted(proof_summary_counts.items()):
                if count >= 3:
                    errors.append(
                        f"Boilerplate proof violation: identical proof summary repeated across {count} sources ('{repeated_summary[:80]}')."
                    )

            # Ensure no untracked files exist in upstream/
            if upstream_dir.is_dir():
                actual_upstream_files = {rel for rel, _ in iter_relative_files(upstream_dir)}
                untracked = sorted(actual_upstream_files - expected_upstream_files)
                if untracked:
                    errors.append(f"Untracked file(s) found inside upstream/: {untracked}.")
            elif sources:
                errors.append("Missing required upstream/ directory for approved sources.")

            # Validate coverage_areas consistency (bidirectional with synthesized refs & bundled skills)
            areas = manifest.get("coverage_areas")
            mapped_reference_modules: Set[str] = set()
            if not isinstance(areas, list):
                errors.append("manifest.json 'coverage_areas' must be a list.")
            else:
                for area in areas:
                    area_id = area.get("id", "")
                    if not is_valid_kebab_case(area_id):
                        errors.append(f"Invalid coverage_areas id '{area_id}'.")
                    status = area.get("status")
                    if status not in {"covered", "uncovered"}:
                        errors.append(f"Coverage area '{area_id}': invalid status '{status}'.")
                    if status == "covered":
                        area_sources = area.get("source_ids") or []
                        area_modules = area.get("active_modules") or []
                        if not area_sources:
                            errors.append(f"Covered area '{area_id}' must reference at least one approved source_id.")
                        for sid in area_sources:
                            if sid not in approved_source_ids:
                                errors.append(f"Covered area '{area_id}' references unknown source_id '{sid}'.")
                        if not area_modules:
                            errors.append(f"Covered area '{area_id}' must map to at least one active module in references/.")
                        for mod in area_modules:
                            mapped_reference_modules.add(mod)
                            if not (skill_dir / mod).is_file():
                                errors.append(f"Covered area '{area_id}' references missing active module '{mod}'.")

                unmapped_refs = sorted(synthesized_reference_md_files - mapped_reference_modules)
                if unmapped_refs:
                    errors.append(
                        f"Manifest mapping violation: active reference module(s) not mapped in coverage_areas: {unmapped_refs}."
                    )
                for b_id in sorted(bundled_source_ids):
                    prefix = f"references/bundled/{b_id}/"
                    if not any(mod.startswith(prefix) for mod in mapped_reference_modules):
                        errors.append(
                            f"Manifest mapping violation: bundled skill '{prefix}' is not mapped in coverage_areas."
                        )

    # 6. Zero-execution static security scan via NVIDIA SkillSpector + policy pre-checks
    sec_result = scan_path(skill_dir, auto_install=auto_install_scanner)
    warnings.extend(sec_result.get("warnings") or [])
    if not sec_result["passed"]:
        for finding in sec_result["findings"]:
            if finding["severity"] in {"critical", "high"}:
                errors.append(
                    f"Security violation [{finding['rule_id']}] in {finding['file']}:{finding.get('line', 0)} - {finding['message']}"
                )

    return {
        "valid": len(errors) == 0,
        "target": str(skill_dir),
        "error_count": len(errors),
        "errors": errors,
        "warnings": warnings,
    }


def validate_self(skill_architect_dir: Path, auto_install_scanner: bool = True) -> Dict[str, Any]:
    """Validate skill-architect itself for statelessness, routing, and script safety."""
    root = skill_architect_dir.resolve()
    errors: List[str] = []
    warnings: List[str] = []

    if not root.is_dir():
        return {"valid": False, "target": str(root), "errors": ["skill-architect directory does not exist."]}

    # 1. Statelessness: ONLY SKILL.md, references/, scripts/, tests/ allowed at top level
    top_entries = {
        entry.name
        for entry in root.iterdir()
        if entry.name not in {".DS_Store", "__pycache__"}
    }
    unexpected = sorted(top_entries - ALLOWED_SELF_TOP_LEVEL)
    if unexpected:
        errors.append(
            f"Statelessness violation: skill-architect must not persist extra files/directories: {unexpected}."
        )
    missing_required = sorted(ALLOWED_SELF_TOP_LEVEL - top_entries)
    if missing_required:
        errors.append(f"Missing required skill-architect entries: {missing_required}.")

    # 2. SKILL.md frontmatter & routing integrity
    skill_md_path = root / "SKILL.md"
    if skill_md_path.is_file():
        text = skill_md_path.read_text(encoding="utf-8")
        fm, _ = parse_frontmatter(text)
        if fm is None:
            errors.append("skill-architect SKILL.md missing YAML frontmatter.")
        else:
            if fm.get("name") != "skill-architect":
                errors.append(f"skill-architect frontmatter name must be 'skill-architect' (got '{fm.get('name')}').")
            if not fm.get("description", "").strip():
                errors.append("skill-architect frontmatter description must be non-empty.")

        if len(text.splitlines()) > 300:
            errors.append(f"skill-architect SKILL.md should stay concise (<=300 lines, got {len(text.splitlines())}).")

        linked_refs: Set[str] = set()
        for link in _extract_relative_links(text):
            norm = link[2:] if link.startswith("./") else link
            target = (root / norm).resolve()
            if not target.exists():
                errors.append(f"Broken link in skill-architect SKILL.md: '{link}'.")
            else:
                linked_refs.add(target.relative_to(root).as_posix())

        refs_dir = root / "references"
        if refs_dir.is_dir():
            for rel_path, _ in iter_relative_files(refs_dir):
                ref_key = f"references/{rel_path}"
                if ref_key not in linked_refs:
                    errors.append(f"Orphan reference in skill-architect: '{ref_key}' is not routed in SKILL.md.")

    # 3. Static safety check of skill-architect's own source scripts via NVIDIA SkillSpector + policy
    scripts_dir = root / "scripts"
    if scripts_dir.is_dir():
        with tempfile.TemporaryDirectory(prefix="skill-architect-self-scan-") as tmp_scan_dir:
            tmp_root = Path(tmp_scan_dir)
            for rel_path, full_path in iter_relative_files(scripts_dir):
                dest = tmp_root / rel_path
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(full_path, dest)
            scan_res = scan_path(tmp_root, auto_install=auto_install_scanner)
        warnings.extend(scan_res.get("warnings") or [])
        if not scan_res["passed"]:
            for finding in scan_res["findings"]:
                if finding["severity"] in {"critical", "high"}:
                    errors.append(
                        f"Script safety issue [{finding['rule_id']}] in {finding['file']}: {finding['message']}"
                    )

    return {
        "valid": len(errors) == 0,
        "target": str(root),
        "error_count": len(errors),
        "errors": errors,
        "warnings": warnings,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate a generated skill or skill-architect itself."
    )
    parser.add_argument("target", nargs="?", help="Generated skill directory to validate.")
    parser.add_argument("--self", dest="self_dir", help="Validate skill-architect directory for statelessness & integrity.")
    parser.add_argument("--no-install", action="store_true", help="Do not auto-install skillspector if missing.")
    args = parser.parse_args(argv)

    if args.self_dir:
        result = validate_self(Path(args.self_dir), auto_install_scanner=not args.no_install)
    elif args.target:
        result = validate_generated_skill(Path(args.target), auto_install_scanner=not args.no_install)
    else:
        parser.error("Specify either <target> or --self <skill-architect-dir>.")
        return 2

    print(json.dumps(result, indent=2))
    return 0 if result["valid"] else 1


if __name__ == "__main__":
    sys.exit(main())
