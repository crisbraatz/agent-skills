---
name: product-launch-kit
description: >-
  Plan and produce a complete, studio-grade software launch kit from any repository
  (and optional website/docs): a programmatic Remotion + live-capture promotional video
  (4:5 social + 16:9 widescreen, multi-language), matching cover art PNGs, synced .srt/.vtt
  captions, short video-first LinkedIn launch posts, and an optional responsive website
  video embed. Use when the user asks to create a promo video, demo reel, product launch
  post, LinkedIn campaign, or video embed for an open-source project, CLI, library, or app.
---

# Product Launch Kit

Turn any software repository into a cohesive, high-signal launch package — **without generic AI video slop, hallucinated UI, or bloated social copy**.

## Core Engineering Rules

1. **Plan before producing.** Never render videos, synthesize audio, or publish copy before the user approves the storyboard, production mode, target languages, audience angle, and workspace path.
2. **Never use generative AI video for software/UI scenes.** Generative video tools warp terminal text, drift logos, and trigger instant skepticism from technical audiences. Still-image generators are for optional static thumbnails/textures only. Build software promo videos programmatically with **Remotion** (React + SVG + Chromium) combined with **trimmed high-DPI Playwright captures** of the real product/site.
3. **Keep the product repository clean.** Create an isolated sibling studio workspace (e.g., `<repo>-promo/`) for Remotion source code, voiceovers, and social post drafts. Never commit social-media copy into the product repository; only copy final web media (`*.mp4`, `*.png`, `*.vtt`, optional `*.srt`) into the website's static folder when explicitly asked.
4. **Stay faithful to the repository.** Extract real copy, real differentiators, real numbers, real design tokens, and real vector logos directly from the repository — never invent claims, features, or fake UI states.
5. **Visual inspection is mandatory.** Before rendering full MP4 masters, render preview stills of key scenes + cover art and inspect them visually to catch squished SVG wordmarks, truncated text, overlapping overlays, or bad crops.
6. **Load references on demand.** Read only the reference file required for the active phase so context stays compact.

---

## Workflow Phases

### Phase 1 — Repository & Brand Audit
Read [references/discovery.md](references/discovery.md).
- Inspect the main branch (`README`, changelog, architecture/docs) and any landing-page branch (e.g., `gh-pages`, `docs/`, `website/`) without modifying the working tree (`git show <branch>:<path>`).
- Extract: core promise, top 4–5 scroll-stopping differentiators (backed by concrete proof/numbers), exact color/typography tokens, reusable SVG brand/partner marks, and any live interactive demo or "meta-proof" artifacts.
- Check local runtimes (`node`, `python3`, `playwright`, `ffmpeg`).

### Phase 2 — Strategy & Storyboard Alignment (Gate 1)
Present a concise, actionable launch plan and ask the user to confirm before creating assets:
- **Production mode:** Hybrid (Remotion motion graphics + real Playwright capture — *recommended*), pure Remotion, or founder-led footage wrapped in Remotion.
- **Languages & scope:** Which locales need videos (e.g., EN, PT-BR, ES) vs. which locales need LinkedIn posts (keep social posts strictly limited to the user's actual social audiences).
- **Primary audience & post angle:** Offer 2–3 distinct hooks grounded in Phase 1 findings.
- **Audio approach:** Mute-first visuals + neural TTS voiceover + subtle SFX, mute-first + SFX/music only, or user-recorded voiceover.
- **Workspace location:** Dedicated sibling studio folder (e.g., `../<repo>-promo/`).

Pause until the user approves the plan or requests storyboard tweaks.

### Phase 3 — Audio, Captions & Live Captures
Read [references/audio-captions.md](references/audio-captions.md) and the capture section of [references/video-pipeline.md](references/video-pipeline.md).
- Generate **per-scene voiceover clips** (e.g., `edge-tts` in a local `.venv`) and measure exact durations via `ffprobe` to produce a single `src/data/timings.json`. Every scene duration derives from its voice clip + padding so multi-language cuts stay 100% synced automatically.
- Synthesize restrained, tactile SFX (transition swish, fail thud, pass chime, subtle ducked ambient bed).
- Generate channel-correct captions from the same timeline: **`.srt`** for LinkedIn and **`.vtt`** (WebVTT) for HTML5 `<video><track>`.
- Capture real UI/site clips at `2x` DPR via Playwright: hide dev toolbars, force `scroll-behavior: auto`, scroll and settle *before* recording the cutpoint timestamp, trim the leading scroll with `ffmpeg -ss`, and **visually verify frame 0** of every clip.

### Phase 4 — Programmatic Video Build & Visual Gate (Gate 2)
Read [references/video-pipeline.md](references/video-pipeline.md).
- Build responsive Remotion compositions sharing one data-driven codebase across all locales and aspect ratios:
  - **`4:5` (`1080×1350`)** for LinkedIn / mobile feed dominance.
  - **`16:9` (`1920×1080`)** for websites, GitHub READMEs, YouTube, and X.
  - Matching **`4:5` and `16:9` cover PNG stills** (`poster` / video thumbnail).
- Render preview stills for every scene + covers and visually inspect them. Fix layout, SVG aspect ratios, text truncation, or cropping before full renders.
- Avoid putting copyable shell commands (like long `curl` lines) on video end cards — viewers cannot copy text from a video; use crisp site/repo URLs instead.
- Render final MP4s and optimize with **H.264 `CRF 23` + `-movflags +faststart`** (~40–45% smaller, instant web playback, fast social uploads).

### Phase 5 — Video-First LinkedIn Copy
Read [references/linkedin-copy.md](references/linkedin-copy.md).
- Write short, punchy posts (~85–110 words) designed to accompany the native `4:5` video — never a wall of text that repeats the video script.
- Match the opening 2-line hook to the video's exact energy and premise.
- Put **zero external links in the post body**; place demo, repo, and proof links in a ready-to-paste **pinned first comment** (posted within 30 seconds).
- Keep social copy inside the promo studio folder (`LINKEDIN-LAUNCH-POSTS.md`) — never inside the product repo.

### Phase 6 — Optional Responsive Website Embed
If the user wants the video embedded on their project website, read [references/web-embed.md](references/web-embed.md).
- Copy only final media assets (`*.mp4`, `*.png`, `*.vtt`, and optionally `*.srt`) into the site's static assets directory (e.g., `public/video/`).
- Implement responsive `16:9` (desktop/tablet) ↔ `4:5` (mobile) source + poster switching via `matchMedia` with `preload="none"` and accessible `<track kind="captions">` (`.vtt`).
- Run the site's full validation/accessibility test suite (`typecheck`, lint, build, Playwright + `axe-core`), serve a local preview URL for user review, and commit/tag/push only after explicit approval.
