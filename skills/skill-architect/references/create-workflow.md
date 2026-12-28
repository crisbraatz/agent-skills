# Create Mode Workflow

Follow this sequence end-to-end when generating a new curated skill. Never persist temporary files, backups, or curated copies inside `skill-architect/`.

## Phase 1: Discovery & Domain Blueprint

1. Read [interview-protocol.md](interview-protocol.md).
2. Interview the user in their preferred language and confirm:
   - Target skill name (English lowercase kebab-case) and destination path.
   - Purpose, scope boundaries, activation triggers, and the complete English **Coverage Matrix** (all core domain areas needed for 100% coverage).

## Phase 2A: Tiered Authoritative Discovery (Lightweight, Unbiased — No Full Downloads Yet)

1. Read [curation-policy.md](curation-policy.md).
2. Execute the **Mandatory Two-Pass Search** using lightweight discovery (search results, official repo listings, metadata inspection — do **not** download full source trees, write to `<dest>/`, or run validation yet):
   - **Do NOT bias or restrict this pass against sources requiring accounts, API keys, or external integrations** — always surface the best authoritative candidate(s) for each coverage area first!
   - **Pass 1 — Existing Skills Hunt (Criteria 1 -> 2 -> 3)**:
     - List the authoritative maintainers (C1), verified reference companies (C2), and verified distinguished individuals (C3) for the target domain.
     - Actively search their official GitHub orgs, official repositories, and official sites for published Agent Skills (`SKILL.md` packages).
     - **NEVER** consult skill leaderboards, "most starred", "most downloaded", or popularity-ranked skill directories.
   - **Pass 2 — Official Documentation & Specs (Criterion 4 & Criterion 2 Guides)**:
     - Only after Pass 1 is exhausted, search for canonical official documentation/specifications (Criterion 4) or verified reference-company guides (Criterion 2) to complement formal specs or cover remaining areas.
     - Never misclassify generic corporate pages as Criterion 4.
3. Verify **Gates 1 & 2** (`curation-policy.md`) and the **Runtime & Dependency Policy** for every candidate:
   - Determine the intended **Usage Mode**:
     - `full_as_is` — curated skill covers the target area(s) completely; bring all its files AS IS into `references/bundled/<source-id>/`.
     - `partial_as_is` — curated skill covers specific blocks/sections; bring those blocks plus every script/asset they invoke AS IS into `references/bundled/<source-id>/`.
     - `synthesized` — official documentation or non-skill guide; synthesize into `references/<area>.md`.
   - Identify required **Runtimes / System CLIs / Packages** (passively check local availability via read-only `which`, never executing candidate code!) and any **Accounts / API Keys / External Integrations** required.
   - Silently discard any candidate that fails Gates 1 or 2.

## MANDATORY HUMAN APPROVAL GATE (HARD STOP)

**STOP HERE before downloading full contents, creating `<dest>/`, saving `upstream/`, bundling into `references/bundled/`, composing modules, or running tests/validators.**

Present the **Curated Source Proposal** to the user in the **user's preferred language** (showing **only** qualifying sources — zero mention of discarded candidates!):
- A concise table listing each proposed source:
  - **Source ID & Title**
  - **Type & Usage Mode** (`Skill — Full AS IS`, `Skill — Partial AS IS (blocks/files)`, or `Official Doc — Synthesized`)
  - **Authority Criterion** (`C1`, `C2`, `C3`, or `C4`), **Authority Org/Author**, and **Scope Note**
  - **Canonical URL** & **Specific Proof Summary**
  - **Runtime / System CLIs** (with passive local `which` status, e.g., `Python 3 (installed)`, `Node.js (not in PATH)`)
  - **Accounts / Integrations Required** (`None`, `Requires OPENAI_API_KEY`, etc.)
  - **Coverage Areas Mapped**
- Summary of overall coverage (e.g., `X/Y areas covered`, mix of `Bundled AS IS Skills` vs `Synthesized Official Docs`, and any `uncovered` policy gaps).
- **Post-Table Account/Integration Offer**: Whenever any proposed source requires an account, API key, subscription, or external integration, explicitly ask right below the table whether the user wants to keep it as proposed **or** have you search for account-free / integration-free alternatives to replace it.
- Ask explicitly for user approval to proceed with downloading, static security scanning, snapshotting, bundling, and composing.

**Do NOT proceed to Phase 2B until the user explicitly approves the final source list.**

## Phase 2B: Deterministic Full Staging & Zero-Execution Static Security Scan (Post-Approval Only)

1. Ensure the pinned NVIDIA SkillSpector release (`v2.14.0`) is installed before scanning (non-fail-closed; never auto-pulls `latest`):
   ```bash
   python3 <skill-architect>/scripts/security_scan.py --ensure-deps
   ```
2. For each **user-approved** source, fetch its contents into an OS temporary staging directory (e.g., `/tmp/skill-architect-stage-<uuid>/<source-id>/`) using the deterministic fetcher so Create and future Update snapshots stay 100% reproducible:
   ```bash
   python3 <skill-architect>/scripts/fetch_source.py \
     --kind <skill|official_documentation> \
     --url "<canonical-url>" \
     --out-dir <staged-source-dir>
   ```
   - Capture the returned `source_ref`, `snapshot_format`, `usage_mode`, `runtime_requirements`, `account_requirements`, and optional `license` into the source's metadata JSON.
3. **Do NOT execute** any fetched skill or script.
4. Run the static security orchestrator (local policy pre-checks + NVIDIA SkillSpector `--no-llm`) on every staged source **AS IS**:
   ```bash
   python3 <skill-architect>/scripts/security_scan.py <staged-source-dir>
   ```
   - **All-or-Nothing Condemnation**: If a skill fails static security scanning AS IS (including because of any script it ships), delete its staged copy immediately, **condemn and discard the entire skill**, never write it to `<dest>/`, and notify the user of the security block and coverage impact to decide whether to proceed without it or search for a replacement.

## Phase 3: Scaffold & Snapshot Approved Sources

1. Read [generated-skill-architecture.md](generated-skill-architecture.md).
2. Initialize the target skill folder:
   ```bash
   python3 <skill-architect>/scripts/scaffold_skill.py <destination-parent> <skill-name> \
     --description "<concise English triggering description>" \
     --areas-json <temp-areas.json>
   ```
3. For each approved, security-verified source, snapshot into `<dest>/upstream/<source-id>/` and register in `<dest>/manifest.json`:
   ```bash
   python3 <skill-architect>/scripts/snapshot_source.py <dest> \
     --source-dir <staged-source-dir> \
     --metadata <temp-source-meta.json>
   ```
4. Clean up all OS temporary staging directories once snapshotting completes.

## Phase 4: Bundle Curated Skills AS IS & Synthesize Official Docs

1. **For every approved curated skill (`kind: "skill"`) — bring AS IS via `bundle_skill.py` (do NOT rewrite clean scripts!)**:
   - **Full AS IS**:
     ```bash
     python3 <skill-architect>/scripts/bundle_skill.py <dest> <source-id> --mode full_as_is
     ```
   - **Partial AS IS** (include the selected block/module files PLUS every script/asset invoked by those blocks):
     ```bash
     python3 <skill-architect>/scripts/bundle_skill.py <dest> <source-id> \
       --mode partial_as_is \
       --include <rel-path-1> <rel-path-2> ...
     ```
   - `bundle_skill.py` copies the files verbatim into `<dest>/references/bundled/<source-id>/`, converts nested `SKILL.md` into frontmatter-free `GUIDE.md` (preventing phantom duplicate skill discovery), and keeps internal relative paths to `references/`, `scripts/`, and `assets/` intact.
2. **For approved official documentation (`kind: "official_documentation"`) — synthesize into `<dest>/references/<area-id>.md`**:
   - Synthesize clean, imperative English modules for documentation-backed areas (deduplicating overlap and resolving conflicts in favor of normative Criterion 1/Criterion 4 specs).
   - Add custom scripts under `<dest>/scripts/` only when genuinely needed for a documentation-backed area (never rewrite clean scripts already bundled in `references/bundled/`).
3. **Compose `<dest>/SKILL.md` and Automated Tests (`<dest>/tests/`)**:
   - Keep `<dest>/SKILL.md` lean and include a crisp **Module Activation Matrix** selectively routing each task intent to either `references/bundled/<source-id>/GUIDE.md` (or the specific bundled block/module for partial AS IS) or `references/<area-id>.md`.
   - Document any required Tier 1 runtimes, system CLIs, or accounts as concise prerequisites in `<dest>/SKILL.md`.
   - Enforce **Complete Separation**: never link to or read from `upstream/` in `SKILL.md` or anywhere inside `references/`.
   - Ensure `active_modules` and `coverage_areas` in `<dest>/manifest.json` accurately map every covered area.
   - Keep `<dest>/tests/test_skill_integrity.py` (created by `scaffold_skill.py`) up to date and add domain/helper unit tests under `<dest>/tests/test_*.py` for any custom scripts created in `<dest>/scripts/` (using Python 3.9+ stdlib `unittest` and `sys.dont_write_bytecode = True`).

## Phase 5: Validate, Test & Report

1. Run the generated skill's own automated test suite AND the full deterministic validator (NVIDIA SkillSpector + policy pre-checks, checksum verification, curation proof & anti-boilerplate checks, separation enforcement, selective-loading & bundled AS IS hygiene checks, mandatory `tests/` check, and English structure check):
   ```bash
   PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s <dest>/tests -v
   python3 <skill-architect>/scripts/validate_skill.py <dest>
   ```
   Fix every reported error or failing test and re-run until both exit with code `0`.
2. Generate the policy-filtered report payload:
   ```bash
   python3 <skill-architect>/scripts/generate_report_skeleton.py create <dest>
   ```
3. Read [reporting-rules.md](reporting-rules.md) and present the final Create report to the user in the **user's preferred language**, reporting **only what stays** (never mentioning discarded candidates).
4. **Write Boundary**: Do **not** edit files outside `<dest>` (such as a parent catalog `README.md` or agent symlinks) unless the user explicitly asks you to.
