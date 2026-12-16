# Phase 1 — Repository & Brand Discovery

Extract real signal from the codebase before writing a single word of script or copy. Generic marketing fails immediately with developers; specific, verifiable facts earn saves and shares.

## 1. Non-Destructive Multi-Branch Audit

Never switch branches or disturb uncommitted work in the target repository. Inspect other branches directly with Git plumbing:

```sh
git status --short
git branch -a
git ls-tree -r --name-only main
git show main:README.md
git show main:CHANGELOG.md
```

If the repository has a separate website or docs branch (e.g., `gh-pages`, `docs`, `site`), inspect its copy, design docs, and static assets too.

## 2. Extract the 4 Launch Pillars

Collect these concrete facts into your working notes before drafting the plan:

1. **Core Promise (1 sentence):** What painful status quo does the project replace, and what outcome does it deliver?
2. **Top 4–5 Scroll-Stopping Differentiators:** Prioritize mechanisms with concrete numbers, architectural clarity, or "wait, really?!" utility (e.g., exact size budgets, cross-tool portability, zero-config install, live verification catches, zero telemetry, MIT license).
3. **Undeniable Proof / Receipts:** Look for real evidence already in the repo — benchmarks, live interactive demos, public CI logs, or "meta-proof" (e.g., a tool that built its own website or docs, with artifacts inspectable on GitHub).
4. **Real Visual Identity & Assets:**
   - Exact color palette tokens (surface, ink, accent, muted, semantic pass/fail colors).
   - Typography stack (display, body, monospace).
   - Signature visual motif (grid, hairline rules, stitched borders, geometric badges, window chrome).
   - Existing vector assets (`*.svg` logos, product marks, partner/ecosystem marks, OpenGraph art). **Always reuse the project's real SVGs** instead of redrawing or approximating them.

## 3. Tool & Runtime Reality Check

Check what is already available on the machine so the plan is grounded in zero-friction tooling:

- `node`, `npm`, `npx` (for Remotion — Remotion bundles its own Chromium Headless Shell, `ffmpeg`, and `ffprobe`).
- Existing `playwright` installation in the project (reuse it via `createRequire` to avoid redundant browser downloads).
- `python3` (for an isolated `.venv` running `edge-tts` and pure-Python WAV SFX synthesis).

## 4. Production Tool Decision Matrix

Present an honest recommendation when aligning with the user:

| Approach | Best Use | Pitfalls |
|---|---|---|
| **Hybrid: Remotion + Playwright Live Capture *(Recommended)*** | Software demos, CLIs, dev tools, SaaS products | Slight setup to trim captures cleanly — solved in `video-pipeline.md` |
| **Pure Remotion Motion Graphics** | Abstract architectures, libraries without a UI, ultra-fast iteration | Less visual proof that a real UI exists |
| **Founder-Led (Camera/Voice + Remotion Cutaways)** | High-trust personal founder launches | Requires user recording time; harder to localize |
| **Still Image Generators (e.g., Nano Banana / Imagen / Midjourney)** | Static poster textures or conceptual editorial stills **only** | Cannot generate video; never use for UI/text frames |
| **Generative AI Video (Veo / Runway / Kling / Sora)** | Optional 2s non-text atmospheric B-roll only | **Avoid for software:** warps text, hallucinates terminals, drifts logos |
