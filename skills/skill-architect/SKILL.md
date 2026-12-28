---
name: skill-architect
description: >-
  Create or update a unified, selectively-loaded Agent Skill for any domain by
  researching existing skills and official documentation under a strict
  four-criterion authority curation policy and zero-execution NVIDIA SkillSpector
  static security validation. Use when the user asks to generate, compose,
  architect, curate, or update a skill from authoritative sources.
---

# Skill Architect

Domain-agnostic meta-skill for creating and updating unified, modular, selectively-loaded Agent Skills from strictly curated, statically verified authoritative sources.

## Non-Negotiable Invariants

1. **Language Boundary**:
   - Conduct interviews, approval checkpoints, and final chat reports in the **user's preferred language**.
   - Produce **100% of on-disk outputs in English**: directory names, filenames, YAML frontmatter, Markdown instructions, `manifest.json`, scripts, comments, and tests.
2. **Tiered Authority Curation — Skills First, Higher Criteria First (Zero Violations)**:
   - Accept a candidate source **only** if it satisfies at least one of the 4 criteria in [references/curation-policy.md](references/curation-policy.md) with specific, verifiable proof: (1) official maintainer, (2) reference company with proof, (3) distinguished individual from a maintainer or reference company with proof, or (4) official documentation.
   - Search in **two mandatory passes** without upfront bias against external accounts/integrations so Pass 1 always surfaces the best authoritative candidates: **Pass 1** hunts for existing authoritative **skills** across Criteria 1 -> 2 -> 3; **Pass 2** uses Criterion 4 official documentation/specifications to complement formal specs or cover areas where Pass 1 found no qualifying skill.
   - **Never** use skill leaderboards, "most starred", "most downloaded", trending rankings, or popularity-ranked skill marketplaces as discovery channels or authority justification.
   - Aim for 100% coverage of relevant domain areas, but **never** relax the policy to fill a gap.
3. **Mandatory Human Approval Gate Before Downloading or Writing**:
   - In Create mode (and in Update mode whenever new replacement/expansion sources are proposed), **STOP** after lightweight discovery and present the **Curated Source Proposal** (qualifying sources only — never discarded candidates) showing Type & Usage Mode (`Full AS IS`, `Partial AS IS`, `Synthesized Doc`), Criterion (`C1–C4`), Authority, Canonical URL, Proof, Runtime/System CLIs (passively checked via `which`), Accounts/Integrations Required, and Coverage Mapping.
   - If any proposed source requires an account, API key, subscription, or external integration, explicitly offer after the table to search for account-free/integration-free alternatives to replace it.
   - **Wait for explicit user approval** before downloading full source contents, snapshotting to `upstream/`, bundling into `references/bundled/`, scaffolding `<destination>/`, composing modules, or running validations/tests.
4. **Zero-Execution Static Security Validation (NVIDIA SkillSpector)**:
   - **Never execute** any candidate skill or any script inside a candidate skill during discovery, curation, snapshotting, bundling, or updating.
   - Ensure the pinned **NVIDIA SkillSpector (`v2.14.0`)** is installed beforehand via `scripts/security_scan.py --ensure-deps` (non-fail-closed; never auto-pulls `latest`) and run `scripts/security_scan.py` statically on every staged source AS IS and on the generated skill before completion. If any candidate skill (including any script) fails static security validation AS IS, condemn and discard the **entire** skill.
5. **Stateless Generator & Strict Write Boundary**:
   - **Never** persist backups, caches, curated upstream copies, or generated-skill manifests inside `skill-architect/`. This directory holds only its own logic and automated tests.
   - Write **only** inside `<destination>/<skill-name>/` (and OS temporary directories cleaned up before finishing). **Never** modify external files (such as a parent repository's `README.md`, `.gitignore`, or agent symlinks) without explicit user permission.
6. **AS IS Bundling for Curated Skills, Synthesis for Docs, Mandatory Tests, & Strict Snapshot Separation**:
   - Store complete verbatim snapshots of approved skills (and clean main-content snapshots of approved web documentation) inside `<destination>/upstream/<source-id>/` for offline update diffing only.
   - Bundle curated skills **AS IS** (full or partial, including the scripts/assets invoked by selected blocks — never rewriting clean scripts!) into `<destination>/references/bundled/<source-id>/` via `scripts/bundle_skill.py` (`SKILL.md` placed as frontmatter-free `GUIDE.md`).
   - Synthesize **only** official documentation into `<destination>/references/<area>.md`.
   - Every generated skill **must** include an automated English test suite under `<destination>/tests/test_*.py` (scaffolded with structural/integrity tests and expanded with tests for any custom helpers in `<destination>/scripts/`), verified passing via `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s <destination>/tests -v` before completion.
   - Route everything selectively from `<destination>/SKILL.md` and **never** load or reference `upstream/` during normal execution.
7. **Strict Reporting**:
   - **Create mode**: Report **only what stays**. Never mention analyzed-and-discarded candidates.
   - **Update mode**: Report **only diffs** (additions, edits, removals — partial or complete). Never mention unchanged items or analyzed-and-discarded candidates.

## Mode Selection

Determine the active mode before loading mode-specific references:

- **Create Mode**: The user wants a new skill, or no `manifest.json` + `upstream/` created by `skill-architect` exists at the target destination.
- **Update Mode**: An existing `skill-architect`-generated skill (`SKILL.md`, `manifest.json`, `upstream/`) exists at the target destination, or the user asks to update an existing generated skill.

## Selective Reference Loading

Read **only** the reference files required for the active mode and current phase:

| Reference | Load When |
| :--- | :--- |
| [references/interview-protocol.md](references/interview-protocol.md) | Create mode (Phase 1): conducting the user interview and building the English Domain Blueprint & Coverage Matrix. |
| [references/curation-policy.md](references/curation-policy.md) | Create mode (Phase 2A), or Update mode **only** if coverage drops or scope expands and new sources must be vetted. |
| [references/create-workflow.md](references/create-workflow.md) | Create mode: full end-to-end creation sequence including the mandatory approval gate and AS IS bundling. |
| [references/generated-skill-architecture.md](references/generated-skill-architecture.md) | Create mode (composition phase), or Update mode when modifying the target skill's structure, routing, or `manifest.json`. |
| [references/update-workflow.md](references/update-workflow.md) | Update mode: offline snapshot verification, upstream refresh, diffing, coverage-drop recovery, and selective updates. |
| [references/reporting-rules.md](references/reporting-rules.md) | Final phase of both Create and Update modes, right before presenting the chat report. |

## Deterministic Helper Scripts

Execute these zero-dependency Python 3.9+ scripts rather than reimplementing their logic manually:

- `scripts/security_scan.py [--ensure-deps] <path>` — Zero-execution static security orchestrator backed by pinned **NVIDIA SkillSpector (`v2.14.0`, `--no-llm`)** + local policy pre-checks (symlink blocking, compiled binary blocking, prohibited leaderboard URLs). Verifies/installs the exact pinned release via `uv` without auto-pulling `latest` or failing closed.
- `scripts/fetch_source.py --kind <skill|official_documentation> --url <url> --out-dir <staging-dir>` — Deterministic read-only fetcher for canonical web documentation text extraction and GitHub skill tree downloads (records `source_ref`, rejects symlinks, classifies 404/410 vs transient errors).
- `scripts/scaffold_skill.py <destination> <skill-name> --description "<text>"` — Initializes the generated skill skeleton and refuses to write inside `skill-architect/`.
- `scripts/snapshot_source.py <skill-dir> --source-dir <staged-path> --metadata <meta.json>` — Statically security-scans via NVIDIA SkillSpector, validates curation metadata, copies snapshots into `upstream/<source-id>/`, records SHA-256 hashes, `source_ref`, `snapshot_format`, `usage_mode`, `runtime_requirements`, `account_requirements`, and optional `license`.
- `scripts/bundle_skill.py <skill-dir> <source-id> --mode <full_as_is|partial_as_is> [--include <paths...>]` — Copies an approved curated skill **AS IS** from `upstream/<source-id>/` into `references/bundled/<source-id>/` (renaming nested `SKILL.md` to frontmatter-free `GUIDE.md`) and updates `manifest.json`.
- `scripts/remove_source.py <skill-dir> <source-id>` — Atomically deletes a removed/disqualified source from `upstream/`, `references/bundled/`, and `manifest.json`, downgrading orphaned areas to `uncovered`.
- `scripts/diff_sources.py <skill-dir> --capture-before <state.json>` / `--staging-root <temp-dir>` — Captures pre-update state (manifest + active file hashes) and compares staged upstream refreshes against local `upstream/` snapshots to detect partial/complete diffs and coverage drops.
- `scripts/validate_skill.py <skill-dir>` (or `--self <skill-architect-dir>`) — Enforces all structural, curation, separation, selective-loading, bundled AS IS hygiene, bidirectional manifest mapping, internal link, orphan script, checksum, English-only, security, and statelessness invariants.
- `scripts/generate_report_skeleton.py create <skill-dir>` / `update <skill-dir> --diff <diff.json> --before-state <state.json>` — Produces a policy-filtered report payload (kept-only for create; automatic diffs-only across sources, areas, and active modules for update) for rendering in the user's language.
