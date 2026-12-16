# Phase 3 & 4 — Live Capture, Remotion Build & Optimization

## 1. Glitch-Free Playwright Live Captures (`2x` DPR)

Never hand-record shaky desktop videos when you can drive a deterministic Playwright script against a local preview/dev server of the product or website:

1. **Hide framework dev overlays and fixed chrome** before taking stills or videos:
   ```js
   await page.addStyleTag({
     content: `
       astro-dev-toolbar, nextjs-portal, #vite-plugin-inspector { display: none !important; }
       html { scroll-behavior: auto !important; }
     `,
   });
   ```
2. **Prevent the leading scroll glitch (critical):**
   Playwright's `recordVideo` starts capturing from page load (top of page). If you scroll to an interactive widget mid-recording, the first 1–2 seconds will show an awkward jump from the hero!
   - Record `const recordStartMs = Date.now()` right before creating the recording context.
   - Navigate, hide overlays, scroll to the target widget (`scrollIntoView({ block: "center", behavior: "instant" })`), and wait `~700ms` to settle.
   - Capture `const trimStartSec = (Date.now() - recordStartMs) / 1000` **after** the widget is locked in place.
   - Convert WebM → H.264 MP4 with `-ss <trimStartSec>` so frame 0 opens directly on the settled UI:
     ```sh
     npx remotion ffmpeg -y -ss 1.520 -i input.webm \
       -c:v libx264 -crf 16 -pix_fmt yuv420p -r 30 -an output.mp4
     ```
3. **Verify frame 0 visually:** Extract frame 0 (`ffmpeg -y -i clip.mp4 -vframes 1 frame0.png`) and inspect it before building scenes to confirm zero hero scroll, zero dev toolbars, and crisp contrast.
4. **Capture both motion and Retina stills:** Use recorded MP4s (via Remotion `<OffthreadVideo muted />`) for interactive flows, and `deviceScaleFactor: 2` PNG screenshots (with `reducedMotion: "reduce"`) for smooth Ken Burns pans and clean product framing.

## 2. Remotion Architecture (Single Source → Multi-Format + Multi-Locale)

Keep the studio in a sibling directory (`../<repo>-promo/`) so the product repo stays untouched:

- **Typed props (`type`, not `interface`):** In Remotion v4 TypeScript strict mode, declare component props with `type FooProps = { locale: Locale }` so they satisfy `Record<string, unknown>`.
- **Responsive layout token:** Compute `const isWide = width > height` inside each scene so the exact same 8 scenes render cleanly for both:
  - **`4:5` (`1080×1350`)** — LinkedIn / mobile feed (stacks vertically, generous bottom safe margin for subtitles & scrub bar).
  - **`16:9` (`1920×1080`)** — Website / GitHub / YouTube / X (uses crisp 2-column editorial splits).
- **8-Beat Storyboard Template (~50–75s):**
  1. **Scroll-Stop Hook (0–5s):** Contrast the broken status quo with a crisp visual interruption/stamp.
  2. **The Pain (5–12s):** 3–4 scannable cards naming the exact failure modes users recognize.
  3. **The Reveal (12–18s):** Real SVG brand wordmark + ecosystem/platform compatibility showcase.
  4. **Live Product Proof #1 (18–28s):** Trimmed Playwright recording inside a clean window frame + callout badges locking in on the side.
  5. **Core Technical Differentiator (28–38s):** Animated architectural flow showing a real failure caught → fixed → verified green.
  6. **The "Wait, Really?!" Moment (38–46s):** The project's single most shareable feature (e.g., cross-tool resume, instant migration, sub-second benchmark).
  7. **Trust & Meta-Proof (46–54s):** Real website/repo receipts + 3 trust pills (license, privacy/zero telemetry, compatibility).
  8. **Clean End Card (54–60s+):** Brand wordmark, core promise, and clean site/repo URL pills. **Do NOT put long copyable shell commands (like `curl ... | sh`) on a video end card** — viewers cannot copy-paste from video, and it adds visual clutter.
- **Custom Cover Art (`<Still>`):** Export matching `4:5` and `16:9` cover PNGs per locale (brand wordmark + core headline + ecosystem marks + `▶ WATCH LIVE DEMO` pill) for LinkedIn thumbnails and HTML `<video poster="...">`.

## 3. Mandatory Visual Inspection Gate

Before running full MP4 renders:
1. Run `npx tsc --noEmit`.
2. Render 1 preview PNG per scene (`npx remotion still ... --frame=<N>`) plus covers, and inspect **every image visually**.
3. Check specifically for these 5 common defects:
   - **Wide SVG wordmarks squished into square boxes:** Check aspect ratios of imported SVGs! Self-contained horizontal wordmarks (e.g., `logo-wordmark.svg`) must use `height: 20–24px; width: auto` with NO duplicated text label next to them; only square icon marks get `width === height` + adjacent label.
   - **Floating badges overlapping captured UI:** Place `LIVE DEMO` indicators inside a dedicated top window bar above the `<OffthreadVideo>` rather than floating over the top-right corner of the capture.
   - **Bad cropping on wide screenshots:** Wide banners inside taller frames need `objectFit: "contain"` on a matching background color (not `objectFit: "cover"` which slices off left/right headlines).
   - **Subtitles colliding with bottom elements:** Keep generous bottom padding (`165–180px` on `4:5`, `124–130px` on `16:9`) and localize every micro-label (including small rail headers) across all languages.
   - **Text truncation:** Verify long headlines and URLs never clip with `...` in either aspect ratio or locale.

## 4. Final Render & Web/Social Optimization

Render clean masters (`--codec=h264 --pixel-format=yuv420p`), then optimize in place (keeping only the optimized files if desired) so playback starts instantaneously on the web and uploads stay light on LinkedIn:

```sh
npx remotion ffmpeg -y -i input.mp4 \
  -c:v libx264 -crf 23 -preset slow -pix_fmt yuv420p \
  -c:a aac -b:a 128k \
  -movflags +faststart \
  output.mp4
```

- Typical result: **~40–45% file-size reduction** (e.g., `19 MB → 11 MB` for 1080p 16:9, `16 MB → 9 MB` for 4:5) with virtually indistinguishable visual sharpness and instant HTTP progressive start (`moov` atom moved to front).
- Verify video + audio streams on final outputs with `ffprobe` (`h264` + `aac`).
