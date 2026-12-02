---
name: music-video
description: Make a polished music video from a YouTube link, a finished song file and a lyrics file. Downloads the YouTube video for footage, picks shots and close-ups, cuts them to the beat of the song, and shows the lyrics on screen as they are sung, with a title card, colour grade, transitions and animated type. Use when the user asks to make a music video or lyric video, or gives a YouTube link together with a song and lyrics, even if they do not name this skill.
---

# Music video

Turn three inputs into a finished 1920×1080 MP4:

1. a YouTube link (footage only; its audio is never used),
2. a song file,
3. a lyrics file.

The footage is atmosphere. Do not try to lip-sync, and do not try to match what is on
screen to what the words mean. The finish is the point: cuts on the beat, one colour grade,
one type system, lyrics that are always readable.

## How to read the commands

- `SKILL` stands for this skill's folder and `P` for the project folder of this video.
  They are placeholders, not shell variables: write the real absolute path each time, in
  double quotes, because paths often contain spaces.
- Run the Python scripts with `python -P`, so nothing in the download folder can be imported
  as code. Every script prints its usage with `--help` or when run with no arguments.
- Run `npx hyperframes ...` commands from `P/hyperframes` unless a step says otherwise.

## Before you start

Collect what is missing, in one message:

- the YouTube link, the song (a file path or a direct link) and the lyrics file
- the song title and the artist name, for the title card (the artist may be left empty)
- the language of the lyrics, if it is not obvious from the file

Say this once per run: footage from a video the user does not own may be flagged or blocked
when the result is published. Do not stop for it.

If the user says to skip the checkpoints, run straight through and list your choices (look,
lyric mode, shots reused or not) in the final report.

## Steps

### 1. Set up the project

```
python -P "SKILL/scripts/setup_project.py" "<song title>"
python -P "SKILL/scripts/setup_project.py" "<song title>" --root "<folder>"       # another drive
python -P "SKILL/scripts/setup_project.py" "<song title>" --project "<folder>"    # exactly this folder
python -P "SKILL/scripts/preflight.py" --project "P"
```

The first form creates `music-videos/<slug>/` under the current directory and prints the
path; that path is `P`. If the user names a folder, use `--project` with exactly that folder.

Preflight must exit 0. If it reports low disk space, tell the user which drive is short.
Rendering needs about 5 GB free on the project drive and on the system temp drive. When the
user points you at another drive:

- create the project there with `--root`,
- set `TEMP` and `TMP` to a folder on that drive for every later command,
- set `HYPERFRAMES_CACHE_DIR` to a folder on that drive if models must be downloaded.

Copy or download the song to `P/song.<ext>`.

Save the lyrics as `P/lyrics.txt` and clean them first: one sung line per row, a blank row
between sections. Remove anything that is not sung (credits, "x2", stray text from a paste).
Rows that are only a bracket tag such as `[Verse 1]` are skipped automatically; any other
label would appear on screen.

### 2. Download the footage

```
python -P "SKILL/scripts/download.py" "<youtube link>" "P/source"
```

It downloads one video (never a whole playlist), picture only, up to 1080p, replaces any
earlier download in that folder, and prints the file path. Use that printed path as the
source file below. If it fails, report yt-dlp's message to the user and stop. Do not try
other sites.

### 3. Analyse the song

```
python -P "SKILL/scripts/analyze_song.py" "P/song.mp3" "P/analysis/beats.json"
python -P "SKILL/scripts/extract_bands.py" "P/song.mp3" "P/analysis/bands.json"
python -P "SKILL/scripts/plan_edit.py" "P/analysis/beats.json" --count
```

Note the duration and tempo from the first command. The second writes the per-frame band
levels that drive the waveform visualiser. The third prints how many slots the edit needs:
that is your target number of shots.

### 4. Find and choose the shots

```
python -P "SKILL/scripts/find_shots.py" "<source file>" "P/shots" "P/analysis/candidates.json"
```

If it prints a WARNING that the source is not 16:9, pass it on to the user. Footage that
repeats inside the source is listed once.

Read `P/shots/sheets/corners.jpg` first. It shows the four corners of a frame at full
detail, because a channel logo or watermark is too small to see on the contact sheets. If
there is one, work out a safe area that leaves it out, as `x,y,w,h` in fractions of the
frame (a logo in the left 10% of the frame gives `0.11,0,0.89,1`), and pass it as
`--safe-area` in step 8. Tell the user you are cropping it out.

Then read every contact sheet (`sheet_01.jpg` ...) in `P/shots/sheets/` and choose the
shots by eye. Follow [references/curation.md](references/curation.md). Write your picks to
`P/analysis/shots.json`.

### 5. Time the lyrics

If the lyrics file already has timestamps (`.lrc` or `.srt`), skip the transcription and
pass `none` as the transcript.

Otherwise transcribe the song for word timestamps:

```
python -P "SKILL/scripts/transcribe.py" "P/song.mp3" "P/analysis/transcript.json" --language <code>
```

It runs whisper-cli with no carried-over context (`-mc 0`). Do not use
`npx hyperframes transcribe` for the transcript itself: with the default context Whisper
repeats lines it already heard over later music (seen on a real song: one verse "sung"
three times in a row), which the aligner then trusts. Use the HyperFrames command only
once, to download the model, if `transcribe.py` says the model is missing:

```
npx hyperframes transcribe "P/song.mp3" -d "P/analysis/_hf" --engine whisper --model medium --language <code>
```

- This needs the Whisper tool. If the command says whisper is not found, do not install
  anything yourself: tell the user what it asked for, and offer to carry on with evenly
  paced lyrics (pass `none` below) or to wait for the install. On Windows the simplest
  install is the prebuilt `whisper-bin-x64.zip` from the whisper.cpp releases page,
  unpacked into its own folder, with `HYPERFRAMES_WHISPER_PATH` set to the
  `whisper-cli.exe` inside it.
- Set `HYPERFRAMES_CACHE_DIR` to a folder on a drive with space before the first run; the
  model is downloaded there.
- The `medium` model is a 1.5 GB download the first time. Tell the user before starting it.
  `small` is 466 MB and less accurate on singing.
- Use `--model medium.en` only when the lyrics are English. An `.en` model translates other
  languages into English and ruins the match.
- If the language is unknown, leave out `--language`. For Hindi always pass `--language hi`,
  or Whisper may write Urdu script or translate.
- **Romanised Hindi is supported.** The aligner turns a Devanagari transcript into Roman
  letters and compares both sides by sound, so loose spellings ("Hazaroon"/"Hazaaron",
  "Woh"/"Wo") still match. Romanised Urdu or Arabic against an Arabic-script transcript is
  not supported: expect `even` mode and offer the alternatives in "When things go wrong".
- Before aligning, read the start of the transcript. If it bears no resemblance to the
  lyrics (sung vocals over loud music can defeat Whisper), say so and offer the
  alternatives rather than trusting the alignment.

Then align (`P/analysis/transcript.json`, or `none`):

```
python -P "SKILL/scripts/align_lyrics.py" "P/lyrics.txt" "P/analysis/transcript.json" <duration> "P/analysis/lyrics-timing.json"
```

It prints the mode:

| Mode | Meaning |
|---|---|
| `sung` | lines were matched to the singing |
| `even` | fewer than half the lines matched, so lines are spread evenly over the sung part |
| `provided` | the lyrics file had its own timestamps |

Generated songs often follow the lyrics file loosely: a chorus or verse is sung more times
than written, or a verse is never sung. The aligner shows a section each time it is sung,
and prints `not sung, left out:` for lines that never are (also listed under `unsung` in
the result). Tell the user about every left-out line at Checkpoint 1; whether they stay
off screen is their call.

Whisper often mis-times the first sung words after an instrumental intro (it pins them to
0 s, or stretches one word across many seconds). If the first lines start before the
singing does, place them by hand at Checkpoint 1 from the first reliable timestamps, and
mark them `"estimated": true`.

### 6. Checkpoint 1: lyric timings

Show the user a table of every line with its start, end and whether it matched, and state
the mode. In `even` mode, say plainly that lines will not follow the singing. Apply any
corrections directly to `lyrics-timing.json` (keep lines in order, no overlaps), then
continue.

### 6b. Optional: facts about the film and cast

Only when the user asks for trivia or facts on screen. Identify the source film from the
YouTube title and description (`yt-dlp --skip-download --print title --print description
<link>`), then research it.

- Weight the facts toward the film and the song itself: premise, box-office verdict and
  rank for its year, trivia, the song's story, writer, singer, composer and soundtrack.
  Cast biography comes last, two or three facts at most.
- Look first at the film's Wikipedia page and its year's list ("List of Hindi films of
  1968" has a top-grossers table), then IMDb's trivia page and Box Office India.
- IMDb returns 403 to plain fetches. Optional: if the user has an Apify account
  (`APIFY_TOKEN=<your-apify-token>` in the environment), `apify~website-content-crawler`
  with `crawlerType: playwright:firefox` and the residential proxy reads IMDb. Ask the user
  before using it, since it spends Apify credit. Without it, skip IMDb. Many older films
  have an empty trivia page.
- Box Office India redirects to TollBit, a gate that charges automated readers. Do not
  route around it; use what search results quote from it, and say so.
- Use only facts that at least two independent sources agree on. Leave out anything they
  disagree on (box-office figures, award years, song counts are often disputed). When
  collection figures conflict but the rank agrees, show the rank, not the amount.
- A viewer review is not a source for a production fact such as a shooting location.
- If the user's song is a new version, say "the original" for the original's singer and
  composer, so the video does not credit them with the new recording.
- Write 6 to 10 facts to `P/facts.json` as `[{"kicker", "text", "source"}]`: `kicker` is a
  two- or three-word label ("The film", "Asha Parekh"), `text` one sentence of at most about
  90 characters, `source` the URL it came from.
- Show the user the list with sources before the final render.

The builder shows them one at a time, eight seconds each, spread evenly between the title
and end cards, in the top letterbox bar (or top-left corner). Facts that do not fit with a
four-second gap are dropped, so order the list by importance.

### 7. Choose the look

Each file in `SKILL/references/looks/` is one look, with a `mood` line:

| Look | Feel |
|---|---|
| `warm-film` | nostalgic, romantic; serif type, film grain, letterbox |
| `cool-night` | moody, electronic, late-night; cool grade |
| `mono-contrast` | dramatic, stark; black and white with a red accent |
| `vivid-pop` | upbeat, bright; bold type, saturated colour |

Use the look the user named. Otherwise pick the one whose mood fits the song's tempo and
lyrics, and say which and why in one line. Do not default to the same look every time.

### 8. Build the edit

```
python -P "SKILL/scripts/cut_shots.py" "<source file>" "P/analysis/shots.json" "P/shots" --grade <look's grade> [--safe-area x,y,w,h]
python -P "SKILL/scripts/plan_edit.py" "P/analysis/beats.json" "P/analysis/shots.json" "P/analysis/edit.json" --seed <any integer>
python -P "SKILL/scripts/build_composition.py" "P" --look <look> --title "<title>" --artist "<artist>" --song "P/song.mp3" --script <latin|devanagari|arabic>
```

- The grade name is the `grade` field of the look file.
- Pass `--safe-area` when step 4 found a logo or watermark. Every shot, including your
  close-up crops, is then kept inside that area.
- Pick a new seed each run and note it; the same seed gives the same shot order.
- `--script` follows the script the lyrics are written in. Hindi and Marathi in their own
  script use `devanagari`; Arabic and Urdu use `arabic`; everything else, including
  romanised lyrics, uses `latin`.
- If `plan_edit.py` reports that shots were reused, tell the user in the final report.
- `--artist` is optional. Pass `--artist ""` when the user does not want a name on the
  title and end cards; only the title and its accent rule are shown.
- The waveform visualiser is drawn whenever `P/analysis/bands.json` exists: in the bottom
  letterbox bar for looks that have one, otherwise in the bottom-right corner, in the look's
  accent colour. Pass `--waveform none` if the user does not want it.

To change the result, change the inputs (`shots.json`, `lyrics-timing.json`, the look, the
seed) and run the affected commands again. Do not hand-edit `index.html`; the next build
overwrites it.

### 9. Check the composition

```
npx hyperframes check
npx hyperframes snapshot --at 12,70,140,210,280 --no-end -o "P/output/snapshots"
```

Give `--at` five times spread across the song, separated by commas with no spaces. `check`
must report no errors. These warnings are expected and fine: `timeline_track_too_dense`,
`nested_structure_needs_subcomposition`, `font_face_local_only`.

Read `P/output/snapshots/contact-sheet.jpg` and look for:

- a blank or black frame where footage should be
- a logo, watermark or subtitle from the source that slipped through
- lyrics that are hard to read, cut off, or wrapped onto more than two lines
- non-Latin lyrics showing as empty boxes
- the waveform missing, or identical in every snapshot (it must change with the music)

Fix what you find (usually by removing a shot from `shots.json` or editing a lyric line)
and rebuild.

### 10. Checkpoint 2: preview

Find the first slot in `edit.json` whose `transition_in` is `feature`; call its start `T`.
Render 20 seconds around it. Keep the range inside the song: start is never below 0 and end
never past the duration. If there is no feature slot, use 0 to 20.

```
npx hyperframes render --quality draft --start <T-10> --end <T+10> --output "P/output/preview.mp4"
```

Give the user the full path and ask for changes. Adjust and rebuild until they are happy.

### 11. Render and verify

```
npx hyperframes render --output "P/output/final.mp4"
ffprobe -v error -show_entries format=duration:stream=codec_name,width,height -of csv=p=0 "P/output/final.mp4"
```

For a re-render after changes, write to a new name (`final-v2.mp4`, ...) so the previous
version is kept until the user says it can go.

Confirm from the ffprobe output: 1920×1080, H.264 video, one AAC audio stream, and a
duration within half a second of the song.

Then put the studio intro in front. Every video gets it unless the user says otherwise: a
3.5 s "KSB Journeys Music presents" card in red and white distressed condensed type on black,
silent, ending on black before the title card.

```
python -P "SKILL/scripts/add_intro.py" "P"                       # or --video "P/output/final-v2.mp4"
```

It renames the render to `final-nointro.mp4` (kept as the source, so running it again never
adds a second intro), renders the intro once into `P/intro/`, and writes the joined video
back to `final.mp4`. Its duration is now the song plus 3.5 s; confirm with ffprobe.
`--line1/--line2/--line3` change the wording if the user asks.

Then make a smaller copy for sharing. The render is about 15 Mbps (500 MB for five
minutes) because the film grain changes every frame; this brings it to about a third of the
size with no visible loss (measured SSIM 0.98). Keep the original as the master.

```
ffmpeg -v error -y -i "P/output/final.mp4" -c:v libx264 -preset slow -crf 21 -pix_fmt yuv420p -c:a copy -movflags +faststart "P/output/final-small.mp4"
```

See
[references/render-notes.md](references/render-notes.md) for render times, the low-disk
refusal, and the fallback of rendering in sections if a full-length render fails.

### 12. Report

Tell the user:

- the full paths of `final.mp4` and `final-small.mp4`, their sizes and duration
- any lines left out because they were never sung, and any facts dropped as disputed
- the look and the seed
- the lyric mode, and the match ratio if it was `sung` or `even`
- whether shots were reused
- anything you could not check

## When things go wrong

| Problem | What to do |
|---|---|
| Fewer than 10 usable shots | Tell the user the source is thin, then continue; the edit reuses shots. |
| Lyric mode is `even` but the user wants lines on the singing | Offer: the user supplies an `.lrc` or `.srt` file; or the user gives lyrics in the script the song is sung in; or you correct the starts by hand at Checkpoint 1. Separating the vocals before transcribing would help, but needs a new tool: propose it, do not install it unasked. |
| Whisper is not installed | Report the install the command asked for and let the user decide. Continue in `even` mode if they agree. |
| The transcript is in the wrong language | Transcribe again with the right `--language` and without an `.en` model. |
| Render refused with "Low disk space" | Free space, or move the project and `TEMP` to another drive. Snapshots still work meanwhile. |
| A lyric line is too long to read | Split it into two lines in `lyrics-timing.json`, sharing the time. |

## Never

- Use the source video's audio.
- Add visualisers beyond the one built-in waveform, pulsing orbs, or strobing on every beat.
- Let source logos, watermarks or subtitles into the final video.
- Install new tools or download large models without the user agreeing.
