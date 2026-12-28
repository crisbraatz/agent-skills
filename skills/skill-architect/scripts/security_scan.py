#!/usr/bin/env python3
"""Zero-execution static security orchestrator backed by pinned NVIDIA SkillSpector.

Combines:
1. Policy pre-checks enforced locally without dereferencing symlinks:
   - Symlink blocking (SYMLINK_NOT_ALLOWED)
   - Compiled executable binary blocking (UNEXPECTED_EXECUTABLE_BINARY)
   - Prohibited skill leaderboard / popularity-ranking URL blocking
2. NVIDIA SkillSpector (Apache 2.0, pinned version) running 100% locally via
   `--no-llm --format json` (YARA, Tree-sitter AST, taint tracking, prompt
   injection & supply-chain rules).

Checks for the pinned `skillspector` version (and `uv` if needed), installs the
exact pinned version when missing or mismatched (never auto-pulling `latest`),
and degrades gracefully with an explicit warning (non-fail-closed) only if local
installation is impossible in an offline environment.
NEVER executes any scanned skill or script.
"""

import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from curation_common import (  # noqa: E402
    find_symlinks,
    is_prohibited_leaderboard_url,
    iter_relative_files,
)


SKILLSPECTOR_PINNED_VERSION = "2.14.0"
SKILLSPECTOR_PYTHON_VERSION = "3.13"
VERSION_RE = re.compile(r"\bv?(\d+\.\d+\.\d+)\b")

BLOCKING_SEVERITIES = {"critical", "high"}

BINARY_MAGIC_PREFIXES = (
    (b"\x7fELF", "ELF executable"),
    (b"\xcf\xfa\xed\xfe", "Mach-O 64-bit binary"),
    (b"\xfe\xed\xfa\xcf", "Mach-O 64-bit binary"),
    (b"\xce\xfa\xed\xfe", "Mach-O 32-bit binary"),
    (b"\xca\xfe\xba\xbe", "Mach-O universal binary"),
    (b"MZ", "PE/Windows executable"),
)

EXECUTABLE_BINARY_EXTENSIONS = {
    ".exe",
    ".dll",
    ".so",
    ".dylib",
    ".bin",
    ".pyc",
    ".pyo",
    ".class",
    ".wasm",
}

URL_EXTRACT_RE = re.compile(r"https?://[^\s<>'\"\)\]]+")


def _make_finding(
    rule_id: str,
    severity: str,
    file_path: str,
    message: str,
    line: Optional[int] = None,
    engine: str = "policy",
) -> Dict[str, Any]:
    finding: Dict[str, Any] = {
        "rule_id": rule_id,
        "severity": severity.lower(),
        "file": file_path,
        "message": message,
        "engine": engine,
    }
    if line is not None:
        finding["line"] = line
    return finding


def find_executable(name: str) -> Optional[str]:
    """Locate an executable on PATH or standard user/Homebrew bin directories."""
    direct = shutil.which(name)
    if direct:
        return direct
    candidates = [
        Path.home() / ".local" / "bin" / name,
        Path("/opt/homebrew/bin") / name,
        Path("/usr/local/bin") / name,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return None


def get_installed_skillspector_version(binary: str) -> Optional[str]:
    """Return installed SkillSpector semver string (e.g. '2.14.0') or None."""
    proc = subprocess.run([binary, "--version"], capture_output=True, text=True, check=False)
    combined = f"{proc.stdout or ''} {proc.stderr or ''}"
    match = VERSION_RE.search(combined)
    return match.group(1) if match else None


def ensure_skillspector(enforce_pin: bool = False) -> Tuple[Optional[str], List[str]]:
    """Ensure the exact pinned NVIDIA SkillSpector version is installed via uv.

    Never auto-pulls `latest`. Non-fail-closed: returns (binary_path_or_None, warnings).
    """
    warnings: List[str] = []
    uv_bin = find_executable("uv")
    existing = find_executable("skillspector")
    if existing:
        installed_ver = get_installed_skillspector_version(existing)
        if installed_ver == SKILLSPECTOR_PINNED_VERSION:
            return existing, warnings
        if not enforce_pin:
            if installed_ver:
                warnings.append(
                    f"Installed SkillSpector v{installed_ver} differs from pinned v{SKILLSPECTOR_PINNED_VERSION}; "
                    f"run with --ensure-deps to sync to the pinned version."
                )
            return existing, warnings

    if not uv_bin:
        brew_bin = find_executable("brew")
        if brew_bin:
            proc = subprocess.run(
                [brew_bin, "install", "uv"],
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0:
                uv_bin = find_executable("uv")
            else:
                warnings.append(f"Automatic `brew install uv` failed (rc={proc.returncode}).")
        else:
            warnings.append("Neither `uv` nor `brew` is available to install pinned NVIDIA SkillSpector.")

    if not uv_bin:
        return existing, warnings

    pinned_spec = f"skillspector=={SKILLSPECTOR_PINNED_VERSION}"
    cmd = [
        uv_bin,
        "tool",
        "install",
        "--force",
        "--python",
        SKILLSPECTOR_PYTHON_VERSION,
        pinned_spec,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        warnings.append(
            f"Pinned install of '{pinned_spec}' via uv did not succeed (rc={proc.returncode})."
        )

    resolved = find_executable("skillspector")
    if not resolved:
        warnings.append(
            f"Pinned NVIDIA SkillSpector ({SKILLSPECTOR_PINNED_VERSION}) is unavailable; "
            f"falling back to local policy pre-checks only."
        )
    return resolved, warnings


def _policy_scan_file(file_path: Path, rel_path: str) -> List[Dict[str, Any]]:
    findings: List[Dict[str, Any]] = []
    if file_path.is_symlink():
        return [
            _make_finding(
                "SYMLINK_NOT_ALLOWED",
                "critical",
                rel_path,
                "Symbolic links are prohibited inside candidate or generated skills.",
            )
        ]

    suffix = file_path.suffix.lower()
    if suffix in EXECUTABLE_BINARY_EXTENSIONS:
        return [
            _make_finding(
                "UNEXPECTED_EXECUTABLE_BINARY",
                "critical",
                rel_path,
                f"Compiled executable or binary extension '{suffix}' is not permitted.",
            )
        ]

    raw = file_path.read_bytes()
    for magic, label in BINARY_MAGIC_PREFIXES:
        if raw.startswith(magic):
            return [
                _make_finding(
                    "UNEXPECTED_EXECUTABLE_BINARY",
                    "critical",
                    rel_path,
                    f"Detected {label} magic header; compiled binaries are not permitted.",
                )
            ]

    if b"\x00" in raw[:8192]:
        return findings

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1", errors="replace")

    for url_match in URL_EXTRACT_RE.finditer(text):
        url = url_match.group(0).rstrip(".,;:")
        if is_prohibited_leaderboard_url(url):
            line_num = text.count("\n", 0, url_match.start()) + 1
            findings.append(
                _make_finding(
                    "PROHIBITED_LEADERBOARD_URL",
                    "high",
                    rel_path,
                    f"Reference to prohibited skill leaderboard/popularity ranking URL: '{url}'.",
                    line=line_num,
                )
            )
    return findings


def _run_skillspector(
    skillspector_bin: str,
    target: Path,
) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, Any]], Optional[str], List[str]]:
    """Invoke NVIDIA SkillSpector in offline static mode (`--no-llm --format json`)."""
    warnings: List[str] = []
    findings: List[Dict[str, Any]] = []
    risk_assessment: Optional[Dict[str, Any]] = None
    version: Optional[str] = None

    proc = subprocess.run(
        [skillspector_bin, "scan", str(target), "--no-llm", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )

    stdout = (proc.stdout or "").strip()
    if not stdout:
        warnings.append(
            f"NVIDIA SkillSpector returned no JSON output (rc={proc.returncode}); stderr: {(proc.stderr or '')[:200]}."
        )
        return findings, risk_assessment, version, warnings

    try:
        payload = json.loads(stdout)
    except json.JSONDecodeError as exc:
        warnings.append(f"Failed to parse NVIDIA SkillSpector JSON output: {exc}.")
        return findings, risk_assessment, version, warnings

    risk_assessment = payload.get("risk_assessment")
    metadata = payload.get("metadata") or {}
    version = metadata.get("skillspector_version")

    for issue in payload.get("issues") or []:
        loc = issue.get("location") or {}
        rel_file = loc.get("file") or target.name
        line = loc.get("start_line")
        sev = str(issue.get("severity") or "medium").lower()
        category = issue.get("category") or "Security"
        pattern = issue.get("pattern") or issue.get("id") or "Finding"
        detail = issue.get("finding") or issue.get("explanation") or pattern
        rule_id = re.sub(r"[^A-Z0-9]+", "_", f"SKILLSPECTOR_{category}_{pattern}".upper()).strip("_")
        findings.append(
            _make_finding(
                rule_id=rule_id,
                severity=sev,
                file_path=rel_file,
                message=f"[{category} / {pattern}] {detail}",
                line=line,
                engine="nvidia-skillspector",
            )
        )

    return findings, risk_assessment, version, warnings


def scan_path(
    target: Path,
    auto_install: bool = True,
    enforce_pin: bool = False,
) -> Dict[str, Any]:
    """Statically scan a file or directory using policy pre-checks + pinned NVIDIA SkillSpector."""
    findings: List[Dict[str, Any]] = []
    warnings: List[str] = []
    scanned_files = 0
    risk_assessment: Optional[Dict[str, Any]] = None
    skillspector_version: Optional[str] = None
    engine = "policy-only"

    if target.is_symlink():
        findings.append(
            _make_finding(
                "SYMLINK_NOT_ALLOWED",
                "critical",
                target.name,
                "Scan target itself is a symbolic link, which is prohibited.",
            )
        )
    elif not target.exists():
        findings.append(
            _make_finding("TARGET_NOT_FOUND", "critical", str(target), "Scan target does not exist.")
        )
    else:
        resolved = target.resolve()
        if resolved.is_file():
            scanned_files = 1
            findings.extend(_policy_scan_file(resolved, target.name))
        else:
            for rel_link, _ in find_symlinks(resolved):
                findings.append(
                    _make_finding(
                        "SYMLINK_NOT_ALLOWED",
                        "critical",
                        rel_link,
                        "Symbolic link detected inside directory; symlinks are prohibited.",
                    )
                )
            for rel_path, full_path in iter_relative_files(resolved):
                scanned_files += 1
                findings.extend(_policy_scan_file(full_path, rel_path))

        has_symlink = any(f["rule_id"] == "SYMLINK_NOT_ALLOWED" for f in findings)
        if not has_symlink:
            skillspector_bin = find_executable("skillspector")
            if (not skillspector_bin and auto_install) or enforce_pin:
                skillspector_bin, install_warnings = ensure_skillspector(enforce_pin=enforce_pin)
                warnings.extend(install_warnings)
            elif not skillspector_bin:
                warnings.append(
                    "NVIDIA SkillSpector is not installed (auto-install disabled); ran local policy pre-checks only."
                )

            if skillspector_bin:
                engine = "nvidia-skillspector+policy"
                sp_findings, risk_assessment, skillspector_version, sp_warnings = _run_skillspector(
                    skillspector_bin, resolved
                )
                findings.extend(sp_findings)
                warnings.extend(sp_warnings)

    blocking_count = sum(1 for item in findings if item["severity"] in BLOCKING_SEVERITIES)
    sp_rejected = bool(
        isinstance(risk_assessment, dict)
        and str(risk_assessment.get("recommendation", "")).upper() == "DO_NOT_INSTALL"
    )
    passed = blocking_count == 0 and not sp_rejected

    result: Dict[str, Any] = {
        "target": str(target),
        "engine": engine,
        "pinned_version": SKILLSPECTOR_PINNED_VERSION,
        "skillspector_version": skillspector_version,
        "scanned_files": scanned_files,
        "passed": passed,
        "blocking_count": blocking_count,
        "findings": findings,
        "warnings": warnings,
    }
    if risk_assessment is not None:
        result["risk_assessment"] = risk_assessment
    return result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Zero-execution static security orchestrator backed by pinned NVIDIA SkillSpector."
    )
    parser.add_argument("path", nargs="?", help="File or directory to scan statically.")
    parser.add_argument(
        "--ensure-deps",
        action="store_true",
        help=f"Verify NVIDIA SkillSpector == {SKILLSPECTOR_PINNED_VERSION} is installed via uv (never pulls latest).",
    )
    parser.add_argument(
        "--no-install",
        action="store_true",
        help="Do not attempt automatic installation if skillspector is missing.",
    )
    args = parser.parse_args(argv)

    if args.ensure_deps and not args.path:
        binary, warnings = ensure_skillspector(enforce_pin=True)
        installed_ver = get_installed_skillspector_version(binary) if binary else None
        print(
            json.dumps(
                {
                    "ok": True,
                    "pinned_version": SKILLSPECTOR_PINNED_VERSION,
                    "installed_version": installed_ver,
                    "skillspector_installed": binary is not None,
                    "skillspector_path": binary,
                    "warnings": warnings,
                },
                indent=2,
            )
        )
        return 0

    if not args.path:
        parser.error("Provide <path> to scan, or --ensure-deps.")
        return 2

    result = scan_path(
        Path(args.path),
        auto_install=not args.no_install,
        enforce_pin=args.ensure_deps,
    )
    print(json.dumps(result, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
