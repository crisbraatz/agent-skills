# Phase 3 — Audio, Per-Scene Timings & Captions

Build the video timeline **from measured audio durations**, never from guessed frame counts. This guarantees zero voice clipping, effortless multi-language cuts, and millisecond-accurate captions.

## 1. Per-Scene Neural TTS Architecture

Instead of one monolithic voiceover track, generate **one audio clip per scene per locale** (e.g., `public/audio/en/scene-1-hook.mp3`, `public/audio/pt-br/scene-1-hook.mp3`).

- Install `edge-tts` inside a project-local Python venv (`.venv/bin/pip install edge-tts`) so system Python stays clean.
- Add retry-with-backoff (transient WebSocket `1006` disconnects happen occasionally) and skip files that already exist and are `>= 1 KB` so re-runs are fast and idempotent.
- Good natural baseline neural voices (adjust `+4%` to `+7%` rate for crisp editorial cadence):
  - **en-US:** `en-US-AndrewMultilingualNeural` or `en-US-BrianMultilingualNeural`
  - **pt-BR:** `pt-BR-AntonioNeural` or `pt-BR-ThalitaMultilingualNeural`
  - **es:** `es-MX-JorgeNeural` or `es-ES-AlvaroNeural`
- Always allow swapping in user-recorded or studio TTS MP3s (ElevenLabs, OpenAI TTS) into the exact same file paths.

## 2. Dynamic Timeline (`src/data/timings.json`)

For each generated clip:
1. Probe exact duration using Remotion's bundled `ffprobe`:
   ```sh
   npx remotion ffprobe -v error -show_entries format=duration \
     -of default=noprint_wrappers=1:nokey=1 <clip.mp3>
   ```
2. Compute `durationFrames = ceil((lead_in + audio_dur + tail_pad) * fps)` (typical `lead_in = 0.25–0.35s`, `tail_pad = 0.45–0.55s`, final CTA `tail_pad = 1.5–1.8s`).
3. Accumulate `startFrame` per locale and write `src/data/timings.json`.
4. Read `timings.json` directly in Remotion's `Root.tsx` (`durationInFrames`) and master composition (`<Sequence from={scene.startFrame} durationInFrames={scene.durationFrames}>`). Different languages with different spoken lengths will automatically stay 100% synced.

## 3. Restrained Tactile SFX & Ambient Bed

Audio should feel architectural and editorial — never distracting or loud:
- Synthesize clean mono 44.1 kHz WAV cues in pure Python (`math`, `struct`, `wave`) so there are zero licensing headaches:
  - `stitch.wav` / `swish.wav`: soft filtered transition cue (`~0.28s`, mix at `0.25–0.30` volume).
  - `fail.wav`: restrained low double-thud for bug/failure reveals (`~0.34s`, volume `0.30–0.35`).
  - `pass.wav`: warm fifth-interval harmonic chime for passing tests / handoffs (`~0.48s`, volume `0.32–0.38`).
  - `bed.wav`: subtle loopable low-energy ambient pulse bed ducked far under speech (`volume: 0.12–0.15` with fade-in and fade-out).
- Voiceover stays front and center at `volume: 1.0`.

## 4. Mute-First Visuals + Dual Caption Formats (`.srt` vs. `.vtt`)

Over 70% of social-feed autoplay starts muted:
- Design every scene so its headlines, badges, and UI callouts tell the entire story **without sound**.
- Add a clean, high-contrast bottom `CaptionPill` positioned safely above mobile scrub bars (`bottom: 56px` on `4:5`, `bottom: 36px` on `16:9`), skipping it on the final CTA card if the exact closing line is already displayed large on screen.
- Export **both** caption formats from the exact same `timings.json` timeline:
  - **`.srt` (SubRip):** Required by **LinkedIn** (LinkedIn rejects `.vtt` uploads). Timestamps use comma milliseconds (`00:00:01,200 --> 00:00:04,500`).
  - **`.vtt` (WebVTT):** Required by **HTML5 browsers** (`<video><track kind="captions">`; browsers do not parse `.srt`). Starts with `WEBVTT\n\n` and uses dot milliseconds (`00:00:01.200 --> 00:00:04.500`).
- Keeping both `.srt` and `.vtt` side-by-side in one media folder is harmless for browsers (each file is ~2 KB and HTML only references `.vtt`) while keeping all deliverables in one place.
