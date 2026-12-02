# Render notes

Measured on this machine (Windows 11, RTX 4060 Ti, HyperFrames 0.9.50) on 2026-11-14.

## Render mode: single

Render the whole video as one composition (`index.html`). A test with 40 video clips over
120 seconds rendered in one pass with no errors.

| Quality | Video length | Clips | Render time |
|---|---|---|---|
| draft | 120 s | 40 | 3 min 30 s |
| standard | 291 s (real video, `warm-film`) | 63 | 16 min 20 s |
| standard, second render of the same project | 291 s | 63 | 4 min 36 s |
| draft, 20 s preview range | 20 s (same video) | 63 | 5 min 57 s |

Expect a full standard render to take between 1 and 3.5 times the video length (measured
2026-11-16; a repeat render of the same project was much faster, cause not established). The 20-second preview is slow for its length: about a minute of fixed
setup, plus a fast-capture attempt per chunk that fails on Windows after roughly 30
seconds and is retried in screenshot mode. The retry is automatic and the output is
correct; the `probe selected screenshot capture` warnings in the log are expected.

If a full-length render fails or stalls, the fallback is to render in sections of at most
60 seconds with `--start` and `--end`, then join them:

```
npx hyperframes render --start 0 --end 60 --output output/part_01.mp4
npx hyperframes render --start 60 --end 120 --output output/part_02.mp4
ffmpeg -f concat -safe 0 -i parts.txt -c copy output/joined.mp4
```

Section boundaries must be slot boundaries from `analysis/edit.json`, so a cut never lands
inside a section join. Mux the original song over the joined video once at the end.

## Disk space

HyperFrames refuses to render when either the project folder's drive or the system temp
folder's drive is low on space ("Low disk space"). It refused at 0.6 GB free. Renders write
large temporary files; allow about 5 GB. `preflight.py --project <folder>` checks both.

`npx hyperframes snapshot` and `npx hyperframes check` still work when a render is refused.

## Commands that matter

- Stills for checking: `npx hyperframes snapshot --at 12,45.5,90 --no-end -o <folder>`
  writes PNGs plus `contact-sheet.jpg`.
- Preview range: `npx hyperframes render --quality draft --start 40 --end 60 --output output/preview.mp4`
- Final: `npx hyperframes render --output output/final.mp4`
