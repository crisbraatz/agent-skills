#!/usr/bin/env python3
"""Shared validation, hashing, and frontmatter utilities for skill-architect.

Uses Python 3.9+ standard library only. Never executes target code and never
follows symlinks inside scanned/staged trees.
"""

from datetime import datetime, timezone
import hashlib
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse


KEBAB_CASE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ENGLISH_FILENAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*(?:\.[a-z0-9]+)?$")
VALID_CRITERIA = {1, 2, 3, 4}
VALID_SOURCE_KINDS = {"skill", "official_documentation"}
VALID_SNAPSHOT_FORMATS = {"verbatim_tree", "extracted_text"}
VALID_USAGE_MODES = {"full_as_is", "partial_as_is", "synthesized"}
TIER1_RUNTIMES = {"python", "python3", "node", "nodejs", "typescript", "sh", "bash", "zsh", "posix-shell"}

FORBIDDEN_MANIFEST_KEYS = {
    "rejected_sources",
    "discarded_sources",
    "rejected_candidates",
    "discarded_candidates",
    "ignored_sources",
    "evaluated_candidates",
}

PROHIBITED_LEADERBOARD_DOMAINS = (
    "skills.sh",
    "skillsmp.com",
    "skillhub.club",
    "skillhub.dev",
    "claudeskills.info",
    "agentskills.top",
    "topskills.dev",
    "skillrank.io",
)

PROHIBITED_LEADERBOARD_URL_PATTERNS = (
    re.compile(r"/(?:leaderboard|leaderboards|rankings?|top-skills|most-starred|most-downloaded|trending-skills)(?:/|$|\?)", re.IGNORECASE),
    re.compile(r"github\.com/[^/\s]+/awesome-(?:agent-|claude-|ai-|codex-)?skills", re.IGNORECASE),
    re.compile(r"[?&](?:sort|order)=(?:stars|downloads|popularity|rank|trending)\b", re.IGNORECASE),
)

PROHIBITED_POPULARITY_CLAIM_RE = re.compile(
    r"\b(?:\d[\d,\.]*\s*k?\+?\s*(?:github\s+)?stars|"
    r"most[\s-]+starred|most[\s-]+downloaded|"
    r"top[\s-]+ranked|skill\s+leaderboard|leaderboard\s+rank|"
    r"#\s*1\s+(?:skill|ranked)|trending\s+skill)\b",
    re.IGNORECASE,
)

GENERIC_BOILERPLATE_PROOF_RE = re.compile(
    r"^(?:"
    r"[^.\n]{1,60}\s+publishes\s+this\s+(?:primary\s+)?(?:guide|page|doc|documentation)\s+on\s+its\s+official\s+(?:site|website)\.?|"
    r"published\s+on\s+(?:the\s+|its\s+)?official\s+(?:site|website)\.?|"
    r"official\s+(?:site|website|page|guide)\.?|"
    r"from\s+(?:the\s+)?official\s+(?:site|website)\.?)"
    r"$",
    re.IGNORECASE,
)

NON_ENGLISH_STOPWORDS_RE = re.compile(
    r"\b(?:você|não|também|então|porém|configuração|execução|validação|usuário|"
    r"diretório|arquivo|arquivos|habilidade|criação|atualização|relatório|"
    r"para\s+usar\s+esta|este\s+módulo|cuando\s+el\s+usuario|configuración|"
    r"archivo|utilizar\s+esta|avec\s+cette|fichier|utilisateur)\b",
    re.IGNORECASE,
)


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_valid_kebab_case(value: str, max_len: int = 64) -> bool:
    """Validate ASCII lowercase kebab-case identifier."""
    if not isinstance(value, str) or not value or len(value) > max_len:
        return False
    return bool(KEBAB_CASE_RE.fullmatch(value))


def is_valid_https_url(url: str) -> bool:
    """Return True if value is a well-formed http(s) URL with a host."""
    if not isinstance(url, str) or not url.strip():
        return False
    parsed = urlparse(url.strip())
    return parsed.scheme in {"https", "http"} and bool(parsed.netloc)


def extract_host(url: str) -> str:
    """Extract normalized lowercase hostname (without leading www.)."""
    parsed = urlparse((url or "").strip().lower())
    host = parsed.netloc.split(":")[0]
    return host[4:] if host.startswith("www.") else host


def is_prohibited_leaderboard_url(url: str) -> bool:
    """Detect prohibited skill leaderboards and popularity-ranked aggregators."""
    if not isinstance(url, str):
        return False
    host = extract_host(url)
    for domain in PROHIBITED_LEADERBOARD_DOMAINS:
        if host == domain or host.endswith("." + domain):
            return True
    for pattern in PROHIBITED_LEADERBOARD_URL_PATTERNS:
        if pattern.search(url):
            return True
    return False


def has_prohibited_popularity_claim(text: str) -> bool:
    """Detect popularity-based justification claims (stars, downloads, leaderboards)."""
    if not isinstance(text, str):
        return False
    return bool(PROHIBITED_POPULARITY_CLAIM_RE.search(text))


def is_generic_boilerplate_proof(text: str) -> bool:
    """Detect tautological copy-paste proof summaries lacking concrete authority substance."""
    if not isinstance(text, str):
        return True
    cleaned = " ".join(text.strip().split())
    if len(cleaned) < 15:
        return True
    return bool(GENERIC_BOILERPLATE_PROOF_RE.fullmatch(cleaned))


def detect_non_english_tokens(text: str) -> List[str]:
    """Return distinct non-English indicator tokens found in active generated prose."""
    if not isinstance(text, str) or not text:
        return []
    matches = {m.group(0).lower() for m in NON_ENGLISH_STOPWORDS_RE.finditer(text)}
    return sorted(matches)


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file without executing it."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def find_symlinks(root: Path) -> List[Tuple[str, Path]]:
    """Find any symlinks under root without dereferencing them."""
    found: List[Tuple[str, Path]] = []
    if not root.exists() and not root.is_symlink():
        return found
    if root.is_symlink():
        return [(root.name, root)]
    if root.is_dir():
        for path in sorted(root.rglob("*")):
            if path.is_symlink():
                found.append((path.relative_to(root).as_posix(), path))
    return found


def iter_relative_files(root: Path) -> List[Tuple[str, Path]]:
    """List all regular non-symlink files under root sorted by POSIX relative path."""
    results: List[Tuple[str, Path]] = []
    if not root.exists() or root.is_symlink():
        return results
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            continue
        if path.is_file():
            rel = path.relative_to(root).as_posix()
            if any(part == "__pycache__" for part in path.relative_to(root).parts):
                continue
            if path.name == ".DS_Store":
                continue
            results.append((rel, path))
    return results


def parse_frontmatter(markdown_text: str) -> Tuple[Optional[Dict[str, str]], str]:
    """Parse simple YAML frontmatter from SKILL.md without external dependencies."""
    lines = markdown_text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, markdown_text

    end_index: Optional[int] = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_index = idx
            break
    if end_index is None:
        return None, markdown_text

    fm_lines = lines[1:end_index]
    body = "\n".join(lines[end_index + 1 :])
    data: Dict[str, str] = {}

    i = 0
    while i < len(fm_lines):
        line = fm_lines[i]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            i += 1
            continue
        if ":" not in line:
            i += 1
            continue
        key, raw_val = line.split(":", 1)
        key = key.strip()
        val = raw_val.strip()

        if val in {">-", ">", "|-", "|"}:
            block_lines: List[str] = []
            i += 1
            while i < len(fm_lines):
                next_line = fm_lines[i]
                if next_line.startswith((" ", "\t")):
                    block_lines.append(next_line.strip())
                    i += 1
                elif not next_line.strip():
                    block_lines.append("")
                    i += 1
                else:
                    break
            joiner = " " if val.startswith(">") else "\n"
            data[key] = joiner.join(part for part in block_lines if part != "").strip()
            continue

        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        data[key] = val
        i += 1

    return data, body


def validate_source_metadata(source: Dict[str, Any]) -> List[str]:
    """Validate an approved source entry against the strict 4-criterion policy."""
    errors: List[str] = []
    if not isinstance(source, dict):
        return ["Source entry must be a JSON object."]

    src_id = source.get("id")
    if not is_valid_kebab_case(src_id):
        errors.append(f"Invalid source id '{src_id}': must be ASCII lowercase kebab-case.")

    kind = source.get("kind")
    if kind not in VALID_SOURCE_KINDS:
        errors.append(f"Source '{src_id}': invalid kind '{kind}' (expected one of {sorted(VALID_SOURCE_KINDS)}).")

    title = source.get("title")
    if not isinstance(title, str) or not title.strip():
        errors.append(f"Source '{src_id}': title must be a non-empty English string.")

    criterion = source.get("criterion")
    if criterion not in VALID_CRITERIA or isinstance(criterion, bool):
        errors.append(f"Source '{src_id}': criterion must be integer 1, 2, 3, or 4.")

    canonical_urls = source.get("canonical_urls")
    if not isinstance(canonical_urls, list) or not canonical_urls:
        errors.append(f"Source '{src_id}': canonical_urls must be a non-empty list of URLs.")
    else:
        for url in canonical_urls:
            if not is_valid_https_url(url):
                errors.append(f"Source '{src_id}': invalid canonical URL '{url}'.")
            elif is_prohibited_leaderboard_url(url):
                errors.append(
                    f"Source '{src_id}': prohibited leaderboard/popularity-ranking URL '{url}'."
                )

    authority = source.get("authority")
    if not isinstance(authority, dict) or not isinstance(authority.get("organization"), str) or not authority.get("organization", "").strip():
        errors.append(f"Source '{src_id}': authority.organization must be a non-empty string.")
    elif criterion == 3:
        author = authority.get("author")
        if not isinstance(author, str) or not author.strip():
            errors.append(f"Source '{src_id}': Criterion 3 requires a non-empty authority.author.")

    proof = source.get("proof")
    if not isinstance(proof, list) or not proof:
        errors.append(f"Source '{src_id}': proof must be a non-empty list of verifiable evidence objects.")
    else:
        proof_types = set()
        for idx, item in enumerate(proof):
            if not isinstance(item, dict):
                errors.append(f"Source '{src_id}': proof[{idx}] must be an object.")
                continue
            p_type = item.get("type")
            p_url = item.get("url")
            p_summary = item.get("summary")
            if not isinstance(p_type, str) or not p_type.strip():
                errors.append(f"Source '{src_id}': proof[{idx}].type is required.")
            else:
                proof_types.add(p_type.strip())
            if not is_valid_https_url(p_url):
                errors.append(f"Source '{src_id}': proof[{idx}].url must be a valid URL.")
            elif is_prohibited_leaderboard_url(p_url):
                errors.append(
                    f"Source '{src_id}': proof[{idx}].url points to a prohibited leaderboard/popularity aggregator ('{p_url}')."
                )
            if not isinstance(p_summary, str) or len(p_summary.strip()) < 15:
                errors.append(f"Source '{src_id}': proof[{idx}].summary must provide concrete verifiable evidence (>=15 chars).")
            elif has_prohibited_popularity_claim(p_summary):
                errors.append(
                    f"Source '{src_id}': proof[{idx}].summary cites prohibited popularity/leaderboard metrics."
                )
            elif is_generic_boilerplate_proof(p_summary):
                errors.append(
                    f"Source '{src_id}': proof[{idx}].summary is generic boilerplate; explain specifically why this source satisfies the criterion."
                )

        if criterion == 1 and "official_maintainer" not in proof_types:
            errors.append(f"Source '{src_id}': Criterion 1 requires proof with type 'official_maintainer'.")
        elif criterion == 2 and "reference_company_evidence" not in proof_types:
            errors.append(f"Source '{src_id}': Criterion 2 requires proof with type 'reference_company_evidence'.")
        elif criterion == 3:
            missing = {"affiliation", "distinction"} - proof_types
            if missing:
                errors.append(
                    f"Source '{src_id}': Criterion 3 requires both 'affiliation' and 'distinction' proofs (missing: {sorted(missing)})."
                )
        elif criterion == 4 and "official_documentation" not in proof_types:
            errors.append(f"Source '{src_id}': Criterion 4 requires proof with type 'official_documentation'.")

    covered_areas = source.get("covered_areas")
    if not isinstance(covered_areas, list) or not covered_areas:
        errors.append(f"Source '{src_id}': covered_areas must be a non-empty list of area IDs.")
    else:
        for area_id in covered_areas:
            if not is_valid_kebab_case(area_id):
                errors.append(f"Source '{src_id}': invalid covered_areas entry '{area_id}'.")

    active_modules = source.get("active_modules")
    if active_modules is not None:
        if not isinstance(active_modules, list):
            errors.append(f"Source '{src_id}': active_modules must be a list of relative module paths.")
        else:
            for mod in active_modules:
                if not isinstance(mod, str) or not mod.startswith("references/"):
                    errors.append(f"Source '{src_id}': active_modules entry '{mod}' must live under 'references/'.")

    snapshot_format = source.get("snapshot_format")
    if snapshot_format is not None and snapshot_format not in VALID_SNAPSHOT_FORMATS:
        errors.append(
            f"Source '{src_id}': invalid snapshot_format '{snapshot_format}' (expected one of {sorted(VALID_SNAPSHOT_FORMATS)})."
        )

    source_ref = source.get("source_ref")
    if source_ref is not None and not isinstance(source_ref, str):
        errors.append(f"Source '{src_id}': source_ref must be a string when provided.")

    license_id = source.get("license")
    if license_id is not None and (not isinstance(license_id, str) or not license_id.strip()):
        errors.append(f"Source '{src_id}': license must be a non-empty string when provided.")

    usage_mode = source.get("usage_mode")
    if usage_mode is not None and usage_mode not in VALID_USAGE_MODES:
        errors.append(
            f"Source '{src_id}': invalid usage_mode '{usage_mode}' (expected one of {sorted(VALID_USAGE_MODES)})."
        )

    runtime_reqs = source.get("runtime_requirements")
    if runtime_reqs is not None:
        if not isinstance(runtime_reqs, dict):
            errors.append(f"Source '{src_id}': runtime_requirements must be an object.")
        else:
            for field in ("runtimes", "system_clis", "packages"):
                val = runtime_reqs.get(field)
                if val is not None and (not isinstance(val, list) or not all(isinstance(x, str) for x in val)):
                    errors.append(f"Source '{src_id}': runtime_requirements.{field} must be a list of strings.")

    account_reqs = source.get("account_requirements")
    if account_reqs is not None:
        if not isinstance(account_reqs, list) or not all(isinstance(x, str) for x in account_reqs):
            errors.append(f"Source '{src_id}': account_requirements must be a list of strings.")

    return errors


def check_circular_criterion2_proof(source: Dict[str, Any]) -> Optional[str]:
    """Warn if a Criterion 2 proof URL points solely to the same host as canonical_urls."""
    if source.get("criterion") != 2:
        return None
    canonical_hosts = {extract_host(u) for u in (source.get("canonical_urls") or []) if is_valid_https_url(u)}
    if not canonical_hosts:
        return None
    proof_hosts = [
        extract_host(item.get("url", ""))
        for item in (source.get("proof") or [])
        if isinstance(item, dict) and item.get("type") == "reference_company_evidence" and is_valid_https_url(item.get("url", ""))
    ]
    if proof_hosts and all(h in canonical_hosts for h in proof_hosts):
        return (
            f"Source '{source.get('id')}': Criterion 2 proof URL shares the same domain as canonical_urls; "
            f"prefer independent or standards-body evidence to avoid circular self-claims."
        )
    return None
