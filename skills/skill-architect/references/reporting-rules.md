# Strict Reporting Rules

Always generate the structured report payload first using `scripts/generate_report_skeleton.py`, then render that exact payload in the **user's preferred conversation language** while keeping all file paths, skill names, area IDs, and source IDs in their exact English forms.

---

## Create Mode Report Contract (Kept Items Only)

### Include ONLY:
1. **Generated Skill Summary**: Skill name, destination path, and overall coverage metric (e.g., `6/6 areas covered (100%)` or `5/6 areas covered (83%)`).
2. **Active Selectively-Loaded Modules**: Each module in `references/` and the coverage area(s) it serves.
3. **Approved Sources Kept**: For each curated source saved into `upstream/` and `manifest.json`, show:
   - Source ID & title
   - Authority criterion met (`Criterion 1–4`) and concise proof citation
   - Snapshot location (`upstream/<source-id>/`)
   - Mapped coverage areas
4. **Uncovered Coverage Gaps (only if < 100%)**: List only areas marked `uncovered` because no authoritative, statically safe source qualified.

### Strictly FORBIDDEN in Create Mode:
- **NEVER** mention any candidate skill, repo, blog, leaderboard, or doc that was inspected and rejected.
- **NEVER** say how many candidates were evaluated or discarded (e.g., do NOT write "I checked 12 skills and discarded 9").
- **NEVER** explain why discarded sources failed curation or security checks.

---

## Update Mode Report Contract (Diffs Only)

### Include ONLY:
1. **Changes Applied** grouped strictly into:
   - **Added** (`partial` or `complete`): New approved sources, newly covered areas, new active modules, or new sections added to existing modules.
   - **Edited** (`partial` or `complete`): Approved sources whose upstream snapshot changed (with whether the change was partial or complete), and active modules/routing entries modified as a result.
   - **Removed** (`partial` or `complete`): Removed/deprecated sources, removed active modules, removed sections, or areas whose coverage dropped to `uncovered`.
2. **Transient Verification Warnings (only if applicable)**: If an approved source experienced a temporary network error and could not be checked, note only that specific warning (snapshot preserved).

### Zero-Change Case:
- If there are **zero** additions, edits, and removals (and zero coverage drops), output a single concise statement confirming that all approved sources are up to date and no changes were made.

### Strictly FORBIDDEN in Update Mode:
- **NEVER** list sources, modules, or coverage areas that already existed and remained unchanged.
- **NEVER** repeat the full inventory of the skill.
- **NEVER** mention any candidate source that was evaluated and discarded during coverage-drop recovery.

---

## Pre-Send Compliance Checklist

Before sending the report to the user, verify:
- [ ] Written in the user's preferred language (with English paths/IDs preserved).
- [ ] Zero mentions of discarded/rejected candidates.
- [ ] (Update mode only) Zero mentions of unchanged sources, areas, or modules.
- [ ] (Update mode only) Every addition, edit, and removal explicitly indicates whether it is **partial** or **complete**.
