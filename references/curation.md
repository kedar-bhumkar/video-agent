# Choosing shots

`find_shots.py` produces candidates and contact sheets. You choose the final set by looking
at every contact sheet. The footage is atmosphere: do not try to match shots to the lyrics
or to lip movement.

## How many

`plan_edit.py <beats.json> --count` prints how many slots the edit needs. Aim for that many
entries in `shots.json`, counting close-up crops as entries of their own. If the source does
not have that many good shots, pick what is good: the edit reuses shots when it runs out,
never back to back, and reports that it did. With fewer than 10 usable shots, tell the user
the source is thin, then continue.

## What to reject

Look at each tile and drop it if it has any of these:

- a channel logo, watermark or on-screen handle that covers the picture (a small fixed
  corner logo is handled for all shots at once with `--safe-area`; see SKILL.md step 4)
- subtitles, captions, credits or title text
- a mostly black, white or blurred frame the scoring missed
- a frame in the middle of a transition (two images blended)
- content the user would not want in their video

## What to pick

- **Spread.** Take shots from the start, middle and end of the source, not one stretch.
- **Variety.** Mix wide shots, mid shots and details. Avoid three similar shots in a row.
- **Stills.** Make about one third of the picks stills (`"kind": "still"`). A still uses one
  frame, so set `start` and `end` to the same time, usually the middle of the candidate.
  Stills get a slow camera move in the edit.
- **Clips.** Use the candidate's `start` and `end`. A clip must be at least 1 second long.

## Close-ups

Close-ups are crops of a wider shot. Give `crop` as `[x, y, w, h]` in fractions of the
frame, measured from the top-left corner.

- Put the box around a face, hands or a detail you can see in the tile.
- Keep the box at least `0.4` wide and `0.4` tall. A smaller crop of a 1080p source looks
  soft once it is scaled back up. If the source is 720p or lower, do not crop below `0.6`.
- The box is widened to 16:9 automatically, so do not worry about its shape.
- The same candidate can be used twice: once full frame and once as a close-up. Do not
  place them next to each other in the list.
- Leave `crop` as `null` for a full-frame shot.

## The file to write

`analysis/shots.json`, a list in any order (the edit shuffles it):

```json
[
  {"id": "s007", "start": 41.2, "end": 46.9, "kind": "clip", "crop": null},
  {"id": "s007", "start": 44.0, "end": 44.0, "kind": "still", "crop": [0.3, 0.1, 0.45, 0.45]},
  {"id": "s012", "start": 80.5, "end": 80.5, "kind": "still", "crop": null}
]
```

`id`, `start` and `end` come from `analysis/candidates.json`.
