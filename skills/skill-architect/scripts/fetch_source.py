#!/usr/bin/env python3
"""Deterministic, read-only source fetcher for Create and Update modes.

Uses Python 3.9+ standard library only:
- For official web documentation: extracts canonical main-content text cleanly
  (stripping scripts, styles, navigation chrome, banners) so Create and Update
  produce reproducible snapshots without raw HTML noise.
- For GitHub skill directories: detects authenticated GitHub CLI (`gh`) across
  macOS, Linux, and Windows and prefers it to avoid the 60 req/hr anonymous
  GitHub API rate limit, falling back seamlessly to unauthenticated HTTPS when
  `gh` is unavailable or unauthenticated. Always records exact commit SHA
  (`source_ref`) and rejects symlinks.
- Classifies permanent removals (HTTP 404/410 -> exit 2, status='removed') vs
  transient network errors (5xx/timeout -> exit 3, status='unreachable').
"""

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
import urllib.parse
import urllib.request

SCRIPT_DIR = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from curation_common import (  # noqa: E402
    compute_sha256,
    is_prohibited_leaderboard_url,
    is_valid_https_url,
)


USER_AGENT = "skill-architect-fetcher/1.0 (+https://agentskills.io)"
GITHUB_TREE_RE = re.compile(
    r"^https?://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+?)(?:\.git)?(?:/tree/(?P<ref>[^/]+)(?:/(?P<subpath>.*))?)?/?$"
)

SKIP_TAGS = {"script", "style", "nav", "header", "footer", "aside", "noscript", "svg", "template", "form"}
BLOCK_TAGS = {
    "p", "div", "section", "article", "main", "h1", "h2", "h3", "h4", "h5", "h6",
    "li", "ul", "ol", "pre", "blockquote", "tr", "td", "th", "br", "hr", "dt", "dd",
}
HEADING_PREFIX = {"h1": "# ", "h2": "## ", "h3": "### ", "h4": "#### ", "h5": "##### ", "h6": "###### "}


class _MainContentExtractor(HTMLParser):
    """Deterministic HTML-to-clean-text extractor preferring <main>/<article>."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._main_depth = 0
        self._all_chunks: List[str] = []
        self._main_chunks: List[str] = []

    def _emit(self, text: str) -> None:
        self._all_chunks.append(text)
        if self._main_depth > 0:
            self._main_chunks.append(text)

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        if t in SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if t in {"main", "article"}:
            self._main_depth += 1
        if t in BLOCK_TAGS:
            self._emit("\n")
        if t in HEADING_PREFIX:
            self._emit(HEADING_PREFIX[t])
        elif t == "li":
            self._emit("- ")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0:
            return
        if t in BLOCK_TAGS:
            self._emit("\n")
        if t in {"main", "article"} and self._main_depth > 0:
            self._main_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        if data:
            self._emit(data)

    def extract_text(self) -> str:
        raw = "".join(self._main_chunks)
        if len(raw.strip()) < 100:
            raw = "".join(self._all_chunks)
        return normalize_extracted_text(raw)


def normalize_extracted_text(text: str) -> str:
    """Normalize whitespace deterministically so offline diffs stay noise-free."""
    lines: List[str] = []
    blank_streak = 0
    for raw_line in text.replace("\r\n", "\n").replace("\r", "\n").splitlines():
        cleaned = re.sub(r"[ \t]+", " ", raw_line).strip()
        if not cleaned:
            blank_streak += 1
            if blank_streak <= 1 and lines:
                lines.append("")
        else:
            blank_streak = 0
            lines.append(cleaned)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines) + ("\n" if lines else "")


def extract_clean_text_from_html(html_content: str) -> str:
    """Convert raw HTML into deterministic clean main-content text."""
    parser = _MainContentExtractor()
    parser.feed(html_content)
    parser.close()
    return parser.extract_text()


def find_authenticated_gh() -> Optional[str]:
    """Detect an authenticated GitHub CLI (`gh`) on macOS, Linux, or Windows."""
    gh_bin = shutil.which("gh")
    if not gh_bin:
        candidates = [
            Path("/opt/homebrew/bin/gh"),
            Path("/usr/local/bin/gh"),
            Path("/usr/bin/gh"),
            Path("C:/Program Files/GitHub CLI/gh.exe"),
            Path("C:/Program Files (x86)/GitHub CLI/gh.exe"),
            Path.home() / "scoop" / "shims" / "gh.exe",
        ]
        for candidate in candidates:
            if candidate.is_file():
                gh_bin = str(candidate)
                break
    if not gh_bin:
        return None

    proc = subprocess.run(
        [gh_bin, "auth", "status"],
        capture_output=True,
        text=True,
        check=False,
    )
    return gh_bin if proc.returncode == 0 else None


def _http_get(url: str, timeout: int = 20, accept: Optional[str] = None) -> Tuple[int, Dict[str, str], bytes]:
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        status = getattr(resp, "status", 200)
        resp_headers = {k.lower(): v for k, v in resp.headers.items()}
        body = resp.read()
        return status, resp_headers, body


def _classify_http_error(exc: Exception) -> Tuple[str, Optional[int], str, int]:
    if isinstance(exc, urllib.error.HTTPError):
        code = exc.code
        if code in {404, 410}:
            return "removed", code, f"HTTP {code}: resource permanently removed or unavailable.", 2
        return "unreachable", code, f"HTTP {code}: transient or access error.", 3
    return "unreachable", None, f"Network error: {exc}", 3


def _classify_gh_error(stderr_text: str) -> Tuple[str, Optional[int], str, int]:
    lowered = (stderr_text or "").lower()
    if "404" in lowered or "not found" in lowered or "410" in lowered:
        return "removed", 404, f"GitHub CLI reported resource not found: {stderr_text.strip()[:200]}", 2
    return "unreachable", None, f"GitHub CLI request error: {stderr_text.strip()[:200]}", 3


def _github_api_get(
    gh_bin: Optional[str],
    api_path: str,
    timeout: int = 20,
    accept: str = "application/vnd.github+json",
) -> Tuple[Optional[bytes], Optional[Tuple[Dict[str, Any], int]]]:
    """Fetch a GitHub REST API path using authenticated `gh api` when available, else HTTPS."""
    clean_path = api_path.lstrip("/")
    if gh_bin:
        proc = subprocess.run(
            [gh_bin, "api", "-H", f"Accept: {accept}", clean_path],
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0:
            return proc.stdout, None
        status, code, msg, exit_code = _classify_gh_error(proc.stderr.decode("utf-8", errors="replace"))
        return None, ({"ok": False, "status": status, "http_status": code, "error": msg}, exit_code)

    url = f"https://api.github.com/{clean_path}"
    try:
        _, _, body = _http_get(url, timeout=timeout, accept=accept)
        return body, None
    except Exception as exc:
        status, code, msg, exit_code = _classify_http_error(exc)
        return None, ({"ok": False, "status": status, "http_status": code, "error": msg}, exit_code)


def fetch_official_doc(
    out_dir: Path,
    url: Optional[str] = None,
    local_html: Optional[Path] = None,
    timeout: int = 20,
) -> Tuple[Dict[str, Any], int]:
    """Fetch official web documentation and extract deterministic clean text."""
    out_dir.mkdir(parents=True, exist_ok=True)
    source_ref: Optional[str] = None
    http_status: Optional[int] = None

    if local_html is not None:
        raw_bytes = local_html.read_bytes()
        content_type = "text/html" if local_html.suffix.lower() in {".html", ".htm"} else "text/plain"
    else:
        if not url or not is_valid_https_url(url):
            return {"ok": False, "status": "error", "error": f"Invalid URL: '{url}'."}, 1
        if is_prohibited_leaderboard_url(url):
            return {"ok": False, "status": "blocked", "error": f"Prohibited leaderboard URL: '{url}'."}, 1
        try:
            http_status, headers, raw_bytes = _http_get(url, timeout=timeout)
        except Exception as exc:
            status, code, msg, exit_code = _classify_http_error(exc)
            return {"ok": False, "status": status, "http_status": code, "error": msg}, exit_code
        content_type = headers.get("content-type", "text/html").lower()
        source_ref = headers.get("etag") or headers.get("last-modified")

    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="replace")

    if "html" in content_type or "<html" in decoded[:1024].lower() or "<body" in decoded[:4096].lower():
        clean_text = extract_clean_text_from_html(decoded)
    else:
        clean_text = normalize_extracted_text(decoded)

    out_file = out_dir / "content.txt"
    out_file.write_text(clean_text, encoding="utf-8")
    digest = compute_sha256(out_file)

    return (
        {
            "ok": True,
            "status": "fetched",
            "snapshot_format": "extracted_text",
            "source_ref": source_ref or f"sha256:{digest[:16]}",
            "http_status": http_status,
            "files": ["content.txt"],
        },
        0,
    )


def _parse_github_tree_url(url: str) -> Optional[Tuple[str, str, Optional[str], str]]:
    match = GITHUB_TREE_RE.match(url.strip())
    if not match:
        return None
    owner = match.group("owner")
    repo = match.group("repo")
    ref = match.group("ref")
    subpath = (match.group("subpath") or "").strip("/")
    return owner, repo, ref, subpath


def fetch_github_skill(url: str, out_dir: Path, timeout: int = 20) -> Tuple[Dict[str, Any], int]:
    """Fetch a GitHub skill directory tree verbatim (prefers authenticated `gh`, falls back to HTTPS)."""
    if not is_valid_https_url(url):
        return {"ok": False, "status": "error", "error": f"Invalid URL: '{url}'."}, 1
    if is_prohibited_leaderboard_url(url):
        return {"ok": False, "status": "blocked", "error": f"Prohibited leaderboard URL: '{url}'."}, 1

    parsed = _parse_github_tree_url(url)
    if parsed is None:
        return {
            "ok": False,
            "status": "error",
            "error": f"Unsupported GitHub skill URL format: '{url}'. Expected https://github.com/<owner>/<repo>/tree/<ref>/<path>.",
        }, 1

    owner, repo, ref, subpath = parsed
    gh_bin = find_authenticated_gh()
    auth_mode = "gh-authenticated" if gh_bin else "unauthenticated-https"
    repo_prefix = f"repos/{owner}/{repo}"

    if not ref:
        repo_raw, err = _github_api_get(gh_bin, repo_prefix, timeout=timeout)
        if err is not None:
            return err
        assert repo_raw is not None
        ref = json.loads(repo_raw.decode("utf-8")).get("default_branch", "main")

    commit_raw, err = _github_api_get(
        gh_bin,
        f"{repo_prefix}/commits/{urllib.parse.quote(ref, safe='')}",
        timeout=timeout,
    )
    if err is not None:
        return err
    assert commit_raw is not None
    commit_sha = json.loads(commit_raw.decode("utf-8"))["sha"]

    out_dir.mkdir(parents=True, exist_ok=True)
    downloaded_files: List[str] = []

    def _walk(remote_path: str, rel_prefix: Path) -> Optional[Tuple[Dict[str, Any], int]]:
        encoded = urllib.parse.quote(remote_path, safe="/")
        api_endpoint = (
            f"{repo_prefix}/contents/{encoded}?ref={commit_sha}"
            if encoded
            else f"{repo_prefix}/contents?ref={commit_sha}"
        )
        listing_raw, walk_err = _github_api_get(gh_bin, api_endpoint, timeout=timeout)
        if walk_err is not None:
            return walk_err
        assert listing_raw is not None

        items = json.loads(listing_raw.decode("utf-8"))
        if isinstance(items, dict):
            items = [items]

        for entry in items:
            entry_type = entry.get("type")
            name = entry.get("name", "")
            if entry_type == "symlink":
                return (
                    {
                        "ok": False,
                        "status": "blocked",
                        "error": f"Refusing to fetch symlink '{entry.get('path')}' inside candidate skill.",
                    },
                    1,
                )
            if entry_type == "dir":
                sub_err = _walk(entry["path"], rel_prefix / name)
                if sub_err is not None:
                    return sub_err
            elif entry_type == "file":
                content: Optional[bytes] = None
                dl_url = entry.get("download_url")
                if dl_url:
                    try:
                        _, _, content = _http_get(dl_url, timeout=timeout)
                    except Exception:
                        content = None
                if content is None:
                    encoded_file = urllib.parse.quote(entry["path"], safe="/")
                    file_raw, file_err = _github_api_get(
                        gh_bin,
                        f"{repo_prefix}/contents/{encoded_file}?ref={commit_sha}",
                        timeout=timeout,
                        accept="application/vnd.github.raw",
                    )
                    if file_err is not None:
                        return file_err
                    content = file_raw
                assert content is not None
                dest = out_dir / rel_prefix / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(content)
                downloaded_files.append((rel_prefix / name).as_posix())
        return None

    walk_err = _walk(subpath, Path("."))
    if walk_err is not None:
        return walk_err

    return (
        {
            "ok": True,
            "status": "fetched",
            "auth_mode": auth_mode,
            "snapshot_format": "verbatim_tree",
            "source_ref": commit_sha,
            "files": sorted(downloaded_files),
        },
        0,
    )


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Deterministic, read-only fetcher for official docs and GitHub skill trees."
    )
    parser.add_argument("--kind", required=True, choices=["skill", "official_documentation"])
    parser.add_argument("--url", help="Canonical HTTPS URL to fetch.")
    parser.add_argument("--local-html", help="Local HTML/text file for deterministic offline extraction.")
    parser.add_argument("--out-dir", required=True, help="Staging output directory.")
    parser.add_argument("--timeout", type=int, default=20, help="HTTP timeout in seconds.")
    args = parser.parse_args(argv)

    out_dir = Path(args.out_dir)
    if args.kind == "official_documentation":
        result, code = fetch_official_doc(
            out_dir,
            url=args.url,
            local_html=Path(args.local_html) if args.local_html else None,
            timeout=args.timeout,
        )
    else:
        if not args.url:
            print(json.dumps({"ok": False, "error": "--url is required for kind=skill"}, indent=2), file=sys.stderr)
            return 1
        result, code = fetch_github_skill(args.url, out_dir, timeout=args.timeout)

    stream = sys.stdout if code == 0 else sys.stderr
    print(json.dumps(result, indent=2), file=stream)
    return code


if __name__ == "__main__":
    sys.exit(main())
