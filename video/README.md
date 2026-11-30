# Vakyam demo video (1:46)

Watch: https://youtu.be/LBz4I28HkRk

Everything here is reproducible from the real running app (`docker compose up`, port 3000).

| Step | Command (run from `video/`) | Output |
|---|---|---|
| 1. Voice lines (Sarvam bulbul:v3) | `python tools/make_audio.py` | `audio/n01..n11.wav`, `audio/s01..s04.wav` |
| 2. Fresh demo account + seed data | `python tools/setup_demo.py` | `tools/demo-account.json` (git-ignored) |
| 3. Record the real app (fake mic plays the Telugu/Hindi WAVs) | `node tools/capture.mjs hero` · `clarify` · `share` · `list` · `form` | `capture/<take>/` |
| 4. Bundle frame index | see `scenes/frames.js` step in the session log | `scenes/frames.js` |
| 5. Render the composition (HTML, 30 fps) | `node tools/render.mjs frames` | `frames/` |
| 6. Soundtrack (voice + ducked pad) | `node tools/render.mjs timeline > out/timeline.json && python tools/mix.py` | `audio/mix.wav` |
| 7. Encode | `ffmpeg -framerate 30 -i frames/f%05d.jpg -i audio/mix.wav -c:v libx264 -preset slow -crf 18 -pix_fmt yuv420p -c:a aac -b:a 192k -shortest -movflags +faststart out/vakyam-demo.mp4` | `out/vakyam-demo.mp4` |

Script and timings: `tools/script.json` (narration text) and the `T` / `CLIPS` tables in `scenes/index.html`.
Preview any moment: `node tools/render.mjs stills 27 49.5` → `out/still_*.png`.
