# Phase 6 — Responsive Website `<video>` Embed

Embed the finished promo videos directly on the project's static site with **zero external tracking (no YouTube/Vimeo embeds)**, zero wasted bandwidth, localized routing, and WCAG 2.2 AA compliance.

## 1. Asset Placement & Clean Repo Boundaries

- Copy **only final media files** into the site's static assets folder (e.g., `public/video/`):
  - Localized `16:9` and `4:5` optimized MP4s (`CRF 23 + faststart`)
  - Matching `16:9` and `4:5` cover PNGs (`poster`)
  - Localized `.vtt` WebVTT caption tracks (and `.srt` alongside if the user prefers keeping one unified media folder — harmless for browsers since `<track>` only points to `.vtt`)
- Never copy social post markdown files or Remotion source code into the website repository.

## 2. Placement & Editorial Framing

- **Best placement:** Dedicated section (`#video`) immediately below the Hero and above the main feature/comparison section, plus an optional header navigation link (`Video`).
  - Preserves a clean Hero while giving arriving visitors an instant passive 1-minute overview before scrolling into details or interactive demos.
- **Framing:** Wrap the `<video>` inside a rounded container styled with the site's exact border/accent tokens and dark surface matching the video background (`object-fit: contain`), capped on mobile at `max-block-size: 78svh` so the full `4:5` player and native controls fit comfortably inside a phone viewport without vertical clipping.

## 3. Responsive `16:9` ↔ `4:5` Source + Poster Swapping

Do **not** rely solely on `<source media="...">` inside `<video>`:
1. HTML `<video poster="...">` lives on `<video>`, not `<source>`, so CSS media attributes cannot swap the `16:9` and `4:5` cover images.
2. Most browsers do not re-evaluate `<source media>` on viewport resize or orientation change.

Use progressive-enhancement HTML (`16:9` SSR fallback) enhanced with a tiny `matchMedia` script and `preload="none"`:

```html
<video
  controls
  playsinline
  preload="none"
  poster="/video/promo-en-16x9.png"
  src="/video/promo-en-16x9.mp4"
  aria-labelledby="video-title"
  data-promo-video
  data-video-wide="/video/promo-en-16x9.mp4"
  data-video-portrait="/video/promo-en-4x5.mp4"
  data-poster-wide="/video/promo-en-16x9.png"
  data-poster-portrait="/video/promo-en-4x5.png"
>
  <track
    kind="captions"
    src="/video/promo-en.vtt"
    srclang="en"
    label="English"
  />
  <p>Your browser does not support HTML5 video playback.</p>
</video>
```

```ts
const portraitMedia = matchMedia("(max-width: 44rem)");
for (const video of document.querySelectorAll<HTMLVideoElement>("[data-promo-video]")) {
  const syncSource = () => {
    const usePortrait = portraitMedia.matches;
    const nextSrc = usePortrait ? video.dataset.videoPortrait : video.dataset.videoWide;
    const nextPoster = usePortrait ? video.dataset.posterPortrait : video.dataset.posterWide;
    if (nextPoster && video.getAttribute("poster") !== nextPoster) {
      video.setAttribute("poster", nextPoster);
    }
    if (!nextSrc || video.getAttribute("src") === nextSrc) return;
    const wasPlaying = !video.paused && !video.ended;
    const resumeAt = video.currentTime;
    video.setAttribute("src", nextSrc);
    if (resumeAt > 0 || wasPlaying) {
      video.load();
      video.addEventListener("loadedmetadata", () => {
        if (resumeAt > 0 && Number.isFinite(video.duration)) {
          video.currentTime = Math.min(resumeAt, video.duration);
        }
        if (wasPlaying) void video.play().catch(() => {});
      }, { once: true });
    }
  };
  syncSource();
  portraitMedia.addEventListener("change", syncSource);
}
```

## 4. Captions & Accessibility (WCAG 2.2 AA)

- Browsers require **WebVTT (`.vtt`)** in `<track kind="captions">`.
- If the MP4 already has burned-in captions (mute-first social cut), **omit `default`** on `<track>` so viewers do not see duplicate captions by default, while still providing a toggleable native `CC` track for screen readers / WCAG 2.2 AA (`axe-core`) compliance.
- If using clean MP4s without burned-in captions, add `default` to `<track>`.

## 5. Automated Verification & Release Gate

1. Add browser tests (Playwright) asserting:
   - Desktop (`1280×900`) selects the localized `16:9` MP4 + `16:9` poster + `.vtt` `<track>` with matching `srclang`.
   - Mobile (`390×844`) swaps to the localized `4:5` MP4 + `4:5` poster with zero horizontal overflow (`scrollWidth <= viewportWidth`).
   - `axe-core` WCAG 2.2 AA scan passes cleanly across all locales.
2. Run the repository's full quality check (`format`, `typecheck`, `lint`, `css lint`, `build`, unit + browser tests, secret/dependency scanners).
3. Start a local preview server and share the URL for explicit owner approval **before** committing, tagging, or pushing. If deployment is tag-triggered, monitor the CI & deploy workflows to completion and smoke-test the live production URLs (`HTTP 200` on HTML, MP4, and `.vtt`).
