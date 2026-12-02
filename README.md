# video-agent — a music-video skill for Claude Code

Give Claude a **YouTube link**, a **song file** and a **lyrics file**. It returns a finished
**1920×1080 MP4**: footage cut on the beat, one colour grade, a title card, and lyrics timed
to the singing.

---

## ⚡ Quickstart

> **You supply your own song and lyrics.** Every run needs three inputs: a YouTube link
> (used for footage only), **your song file** (`.mp3`, `.wav`, `.m4a`, given as a local path
> or a direct download link) and **your lyrics file**. The song is the only audio in the
> video, and the cuts, lyric timing and waveform all follow it. This repo contains no
> audio. See [`examples/`](examples) for a sample lyrics file.

```bash
# 1. Install the skill (the folder name must be music-video)
git clone https://github.com/kedar-bhumkar/video-agent.git ~/.claude/skills/music-video

# 2. Start a NEW Claude Code session, then type:
/music-video https://www.youtube.com/watch?v=<VIDEO_ID> "C:/path/to/song.mp3" "C:/path/to/lyrics.txt"
```

On Windows (PowerShell), clone to `"$env:USERPROFILE\.claude\skills\music-video"`.

You can also just ask in plain words: *"Make a music video from this YouTube link with my
song.mp3 and lyrics.txt"*. Claude picks up the skill without the slash command.

Claude asks for anything missing (song title, artist, lyric language), stops at two
checkpoints for your approval, and leaves the video in `music-videos/<song-slug>/output/final.mp4`.

> Check the [prerequisites](#prerequisites) first. The first run needs Node 22+, ffmpeg,
> yt-dlp and Python 3.11+ with numpy and Pillow. Whisper is optional.

---

## Contents

- [What it makes](#what-it-makes)
- [Prerequisites](#prerequisites)
- [Installation](#installation)
- [How to use it](#how-to-use-it)
- [The full workflow](#the-full-workflow)
- [Project folder layout](#project-folder-layout)
- [Looks](#looks)
- [Lyric timing modes](#lyric-timing-modes)
- [Optional extras](#optional-extras)
- [Running the scripts by hand](#running-the-scripts-by-hand)
- [Troubleshooting](#troubleshooting)
- [Running the tests](#running-the-tests)
- [Repository layout](#repository-layout)
- [Notes and limits](#notes-and-limits)

---

## What it makes

| Input | Used for |
|---|---|
| YouTube link | **Footage only.** Its audio is never used. |
| Song file (`.mp3`, `.wav`, `.m4a` …) | The soundtrack, and the source of beats, tempo and energy |
| Lyrics file (`.txt`, `.lrc`, `.srt`) | The words on screen, timed to the singing |

The output has:

- **Cuts on the beat.** Shots are longer in quiet passages (8 beats) and shorter in loud ones (2 beats).
- **Curated shots.** Claude reads contact sheets of the footage and picks wide shots, mid shots, details, stills with a slow camera move, and close-up crops.
- **One colour grade and one type system** from the chosen [look](#looks).
- **Readable lyrics**, at most two lines at a time. Latin, Devanagari and Arabic scripts are supported.
- **A title card and an end card**, plus an optional **waveform visualiser** driven by the song's frequency bands.
- **A 3.5 s studio intro card**, which you can rename or skip ([see below](#studio-intro-card)).
- **Optional on-screen facts** about the film and the song, each checked against two sources.
- A full-quality master, `final.mp4`, and a sharing copy about a third of the size, `final-small.mp4`.

The footage is used as atmosphere. The skill does not attempt lip-sync, and it does not try
to match shots to what the lyrics mean.

---

## Prerequisites

| Tool | Version | Why | Install |
|---|---|---|---|
| [Claude Code](https://claude.com/claude-code) | current | Runs the skill | see the Claude Code docs |
| Python | **3.11+** (every command uses `python -P`, added in 3.11) | Analysis and editing scripts | [python.org](https://www.python.org/downloads/) |
| numpy, Pillow | any recent | Audio analysis, contact sheets | `pip install numpy pillow` |
| yt-dlp | recent (YouTube changes often) | Downloads the footage | `pip install -U yt-dlp` |
| ffmpeg + ffprobe | 6+ | Cutting, grading, probing, joining | [ffmpeg.org](https://ffmpeg.org/download.html), `winget install Gyan.FFmpeg`, or `brew install ffmpeg` |
| Node.js | **22+** | Runs HyperFrames | [nodejs.org](https://nodejs.org/) |
| [HyperFrames](https://www.npmjs.com/package/hyperframes) | 0.9+ (tested up to 0.10) | Builds and renders the HTML video composition | Fetched by `npx hyperframes` on first use |
| whisper.cpp (`whisper-cli`) | optional | Word timestamps, so lyrics follow the singing | See [Whisper setup](#whisper-setup-optional) |
| Disk space | ~5 GB free | On **both** the project drive and the system temp drive | — |
| Internet | at render time | yt-dlp, the first `npx` download, and GSAP from jsDelivr | — |

Check everything at once:

```bash
python -P ~/.claude/skills/music-video/scripts/preflight.py --project <project-folder>
```

It prints `ok` or `MISSING` for each tool and for disk space, and exits 0 when everything is ready.

### Whisper setup (optional)

Without Whisper, lyrics are spread evenly over the sung part of the song (`even` mode).
With Whisper they follow the singing (`sung` mode).

1. **Windows:** download `whisper-bin-x64.zip` from the
   [whisper.cpp releases](https://github.com/ggml-org/whisper.cpp/releases) and unpack it
   into its own folder. **macOS/Linux:** `brew install whisper-cpp`, or build from source.
2. Point HyperFrames at it:

   ```bash
   # bash / zsh
   export HYPERFRAMES_WHISPER_PATH="/path/to/whisper-cli"
   export HYPERFRAMES_CACHE_DIR="/path/with/space/hf-cache"     # models are stored here

   # PowerShell
   $env:HYPERFRAMES_WHISPER_PATH = "C:\tools\whisper\whisper-cli.exe"
   $env:HYPERFRAMES_CACHE_DIR    = "D:\hf-cache"
   ```

3. Download the model once. Claude asks before doing this, because `medium` is a 1.5 GB
   download (`small` is 466 MB and less accurate on singing):

   ```bash
   npx hyperframes transcribe song.mp3 -d _hf --engine whisper --model medium --language <code>
   ```

> **Placeholders:** `<your-apify-token>`, `/path/to/...` and `<code>` in this README are
> placeholders. No keys or tokens are needed for the core workflow, and none are stored in
> this repo.

---

## Installation

Claude Code loads personal skills from `~/.claude/skills/<skill-name>/SKILL.md`. Clone this
repo **into a folder called `music-video`**, the name in the skill's frontmatter:

```bash
# macOS / Linux / Git Bash
git clone https://github.com/kedar-bhumkar/video-agent.git ~/.claude/skills/music-video
```

```powershell
# Windows PowerShell
git clone https://github.com/kedar-bhumkar/video-agent.git "$env:USERPROFILE\.claude\skills\music-video"
```

Then:

```bash
pip install numpy pillow yt-dlp     # Python packages
node --version                      # must be v22 or newer
ffmpeg -version                     # must be on PATH
```

**Open a new Claude Code session.** Sessions that were already open do not see new skills.
Type `/` and `music-video` should be in the list.

To share the skill with a project team instead, clone it into `<repo>/.claude/skills/music-video`.

To update: `git -C ~/.claude/skills/music-video pull`.

---

## How to use it

### The short way

```
/music-video <youtube-link> <song-file> <lyrics-file>
```

### In plain words

```
Make a lyric video for "<Song Title>" by <Artist>.
Footage: https://www.youtube.com/watch?v=<VIDEO_ID>
Song: D:/music/song.mp3
Lyrics: D:/music/lyrics.txt (Hindi, romanised)
Use the cool-night look and skip the checkpoints.
```

### Things you can say

| You say | Effect |
|---|---|
| "use the `mono-contrast` look" | Picks a [look](#looks) instead of letting Claude choose |
| "skip the checkpoints" | Runs straight through and lists every choice in the final report |
| "no artist name" | Shows only the title on the title and end cards |
| "no waveform" | Turns off the visualiser |
| "add facts about the film" | Researches and shows 6–10 sourced facts ([details](#on-screen-facts)) |
| "no intro" / "change the intro to …" | Skips or rewords the studio card ([details](#studio-intro-card)) |
| "put the project on D:" | Creates the project and temp files on another drive |
| "different shot order" | Re-plans the edit with a new random seed |

### Preparing the lyrics file

- One sung line per row, and a blank row between sections.
- Rows that hold only a bracket tag such as `[Chorus]` are skipped. Any other label would appear on screen.
- Remove credits, `x2` and other text that is not sung. Claude also cleans this up.
- If you already have timestamps, pass a `.lrc` or `.srt` file. Transcription is skipped and the timing is used as given.

Example `lyrics.txt`:

```
[Verse 1]
First line of the verse
Second line of the verse

[Chorus]
The chorus line
Another chorus line
```

### Rights

The footage comes from a video you may not own. When you publish the result, the footage
may be flagged or blocked. Use footage you have the rights to use.

---

## The full workflow

```mermaid
flowchart TD
    A[Inputs: YouTube link, song, lyrics] --> B[1. Set up project + preflight]
    B --> C[2. Download footage - picture only]
    B --> D[3. Analyse song - beats, tempo, energy, bands]
    C --> E[4. Find candidate shots + contact sheets]
    E --> F[Claude curates shots, crops out logos]
    D --> G[5. Transcribe with Whisper + align lyrics]
    G --> H{6. Checkpoint 1: lyric timings}
    H --> I[7. Choose a look]
    F --> J[8. Cut + grade shots, plan beat edit, build composition]
    I --> J
    J --> K[9. hyperframes check + snapshots]
    K --> L{10. Checkpoint 2: 20 s preview}
    L -->|changes| J
    L -->|approved| M[11. Final render + verify + intro + small copy]
    M --> N[12. Report]
```

### Step by step

| # | Step | What happens | Script / command |
|---|---|---|---|
| 1 | **Set up** | Creates `music-videos/<slug>/` with `source/ shots/ analysis/ hyperframes/ output/`. Preflight checks tools and disk space. The song and lyrics are copied in, and the lyrics are cleaned. | `setup_project.py`, `preflight.py` |
| 2 | **Download** | Downloads one video (never a playlist), picture only, up to 1080p. | `download.py` (yt-dlp) |
| 3 | **Analyse song** | Duration, tempo, beat times and low/mid/high energy sections. Per-frame frequency bands for the waveform. Prints how many shots the edit needs. | `analyze_song.py`, `extract_bands.py`, `plan_edit.py --count` |
| 4 | **Find shots** | Splits the footage into candidate shots, scores them, removes repeats, and writes contact sheets plus a full-detail `corners.jpg` for spotting logos. Claude reads every sheet and writes its picks (clips, stills, close-up crops) to `shots.json`. | `find_shots.py` + Claude's own review ([curation guide](references/curation.md)) |
| 5 | **Time the lyrics** | Whisper transcribes with `-mc 0`, so it does not repeat earlier lines over later music. The aligner matches lines to the singing by sound, with Devanagari↔Roman support. Lines that are never sung are listed. | `transcribe.py`, `align_lyrics.py`, `translit.py` |
| 6 | **Checkpoint 1** | You see a table of every line with its start, end and whether it matched. Corrections go into `lyrics-timing.json`. | — |
| 6b | *Facts (optional)* | Facts about the film and the song, each agreed by two independent sources, written to `facts.json`. | Claude web research |
| 7 | **Choose look** | The look you named, or one that fits the song's tempo and mood. | `references/looks/*.json` |
| 8 | **Build** | Cuts and grades every shot to 1920×1080 (inside a safe area if there is a logo). Plans the edit with every cut on a beat (seeded). Generates the HyperFrames composition. | `cut_shots.py`, `plan_edit.py`, `build_composition.py` |
| 9 | **Check** | `hyperframes check` must report no errors. Snapshots at five times are reviewed for blank frames, logos, unreadable lyrics, missing glyphs and a static waveform. | `npx hyperframes check`, `npx hyperframes snapshot` |
| 10 | **Checkpoint 2** | A 20 s draft preview around the first feature transition. You ask for changes, and the build repeats until you are happy. | `npx hyperframes render --quality draft` |
| 11 | **Render** | Full render, then ffprobe confirms 1920×1080, H.264, one AAC stream and the song's duration. The intro card is added and a smaller `crf 21` copy is encoded. | `npx hyperframes render`, `add_intro.py`, `ffmpeg` |
| 12 | **Report** | File paths, sizes and duration, lines left out, the look and seed, the lyric mode and match ratio, and whether shots were reused. | — |

### Changing the result

The composition is generated from the inputs, so don't hand-edit `index.html`. Change an
input and re-run the affected steps:

| To change | Edit | Then re-run |
|---|---|---|
| Which shots appear | `analysis/shots.json` | `cut_shots.py` → `plan_edit.py` → `build_composition.py` |
| Shot order | new `--seed` | `plan_edit.py` → `build_composition.py` |
| Lyric timing or wording | `analysis/lyrics-timing.json` | `build_composition.py` |
| Look | `--look` / `--grade` | `cut_shots.py` → `build_composition.py` |

Re-renders are written to new names (`final-v2.mp4`, …), so the previous version is kept.

---

## Project folder layout

```
music-videos/<song-slug>/
├── song.mp3
├── lyrics.txt
├── facts.json                 # optional
├── source/                    # downloaded footage (picture only)
├── shots/
│   ├── sheets/                # contact sheets + corners.jpg
│   └── ...                    # graded 1920x1080 clips and stills
├── analysis/
│   ├── beats.json             # tempo, beats, energy sections
│   ├── bands.json             # waveform levels
│   ├── candidates.json        # every candidate shot
│   ├── shots.json             # Claude's picks
│   ├── transcript.json        # Whisper words + timestamps
│   ├── lyrics-timing.json     # final line timings
│   └── edit.json              # slot-by-slot edit plan
├── hyperframes/
│   ├── index.html             # generated composition
│   └── media/
├── intro/                     # rendered intro card
└── output/
    ├── snapshots/contact-sheet.jpg
    ├── preview.mp4            # 20 s draft
    ├── final-nointro.mp4      # render without the intro
    ├── final.mp4              # master with intro
    └── final-small.mp4        # ~1/3 size, for sharing
```

---

## Looks

Each file in [`references/looks/`](references/looks) defines a palette, fonts, grade,
lyric animation, feature transition, overlays and beat response.

| Look | Feel | Notes |
|---|---|---|
| `warm-film` | nostalgic, romantic, slow to mid tempo | serif type, film grain, vignette, letterbox, light-leak transitions |
| `cool-night` | moody, electronic, late-night | cool grade |
| `mono-contrast` | dramatic, stark | black and white with a red accent |
| `vivid-pop` | upbeat, bright | bold type, saturated colour |

To add a look, copy one of the JSON files, change it, and give it a new `name`. A new
`grade` value also has to exist in `cut_shots.py`'s `GRADES`.

---

## Lyric timing modes

| Mode | Meaning |
|---|---|
| `sung` | Lines were matched to the singing |
| `even` | Fewer than half the lines matched, so lines are spread evenly over the sung part |
| `provided` | The lyrics file had its own timestamps (`.lrc` / `.srt`) |

The aligner:

- shows a section each time it is sung, when the song repeats a chorus more times than the file does;
- reports lines that are never sung (`not sung, left out:`);
- matches **romanised Hindi** against a Devanagari transcript by sound, so loose spellings such as "Hazaroon" and "Hazaaron" still match. Romanised Urdu or Arabic against an Arabic-script transcript is not supported.

Language tips:

- Pass `--language hi` for Hindi, or Whisper may write Urdu script or translate.
- Use a `.en` model only for English lyrics. An `.en` model translates other languages.

---

## Optional extras

### Studio intro card

By default every video starts with a silent 3.5 s card in red and white condensed type
(Teko, SIL OFL) reading **"KSB Journeys / Music / Presents"**. To brand it as your own:

```bash
python -P scripts/add_intro.py <project> --line1 "<Your Studio>" --line2 "Music" --line3 "Presents"
```

Or tell Claude *"no intro"* or *"intro should say …"*. To change the default for every video,
edit `LINES` in [`scripts/add_intro.py`](scripts/add_intro.py) and the matching sentence in
`SKILL.md` step 11.

The script keeps the version without the intro as `final-nointro.mp4`, so running it again
never adds a second intro.

### Waveform visualiser

It is drawn whenever `analysis/bands.json` exists: in the bottom letterbox bar for looks
that have one, otherwise in the bottom-right corner, in the look's accent colour. Turn it
off with `--waveform none` or by saying *"no waveform"*.

### On-screen facts

Ask for trivia and Claude:

- identifies the film from the YouTube title and description;
- researches it on Wikipedia, the year's film list, IMDb trivia and Box Office India;
- keeps only facts that two independent sources agree on;
- writes 6–10 facts to `facts.json` as `{"kicker", "text", "source"}`;
- shows you the list with sources before the final render.

Each fact is shown for 8 s in the top letterbox bar.

IMDb blocks plain fetches. If you have an [Apify](https://apify.com) account, set
`APIFY_TOKEN=<your-apify-token>` in your environment and Claude can read IMDb through Apify.
It asks before spending credit. Without a token, IMDb is skipped.

### Logos and watermarks

Claude checks `shots/sheets/corners.jpg` for channel logos. If it finds one, it passes a
`--safe-area x,y,w,h` (fractions of the frame) to `cut_shots.py`, so every shot and
close-up stays clear of the logo.

---

## Running the scripts by hand

Claude normally runs all of this for you. Every script prints its usage with `--help`.
`SKILL` is the skill folder and `P` the project folder.

```bash
python -P "SKILL/scripts/setup_project.py" "My Song"                         # prints P
python -P "SKILL/scripts/preflight.py" --project "P"
python -P "SKILL/scripts/download.py" "<youtube-link>" "P/source"            # prints the source file
python -P "SKILL/scripts/analyze_song.py" "P/song.mp3" "P/analysis/beats.json"
python -P "SKILL/scripts/extract_bands.py" "P/song.mp3" "P/analysis/bands.json"
python -P "SKILL/scripts/plan_edit.py" "P/analysis/beats.json" --count
python -P "SKILL/scripts/find_shots.py" "<source-file>" "P/shots" "P/analysis/candidates.json"
#   ...write P/analysis/shots.json (see references/curation.md)
python -P "SKILL/scripts/transcribe.py" "P/song.mp3" "P/analysis/transcript.json" --language <code>
python -P "SKILL/scripts/align_lyrics.py" "P/lyrics.txt" "P/analysis/transcript.json" <duration> "P/analysis/lyrics-timing.json"
python -P "SKILL/scripts/cut_shots.py" "<source-file>" "P/analysis/shots.json" "P/shots" --grade warm-film [--safe-area x,y,w,h]
python -P "SKILL/scripts/plan_edit.py" "P/analysis/beats.json" "P/analysis/shots.json" "P/analysis/edit.json" --seed 42
python -P "SKILL/scripts/build_composition.py" "P" --look warm-film --title "My Song" --artist "Artist" --song "P/song.mp3" --script latin

cd "P/hyperframes"
npx hyperframes check
npx hyperframes snapshot --at 12,70,140,210,280 --no-end -o "P/output/snapshots"
npx hyperframes render --quality draft --start 40 --end 60 --output "P/output/preview.mp4"
npx hyperframes render --output "P/output/final.mp4"

python -P "SKILL/scripts/add_intro.py" "P"
ffmpeg -v error -y -i "P/output/final.mp4" -c:v libx264 -preset slow -crf 21 -pix_fmt yuv420p -c:a copy -movflags +faststart "P/output/final-small.mp4"
```

`--script` is `latin` (also for romanised lyrics), `devanagari` (Hindi or Marathi in their
own script) or `arabic` (Arabic or Urdu).

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `preflight` reports `MISSING` | Install the listed tool. Node must be v22+. |
| "Low disk space" on render | Free ~5 GB, or move the project (`--root <other-drive>`) and set `TEMP` / `TMP` to a folder on a drive with room. Snapshots and `check` still work meanwhile. |
| yt-dlp download fails | `pip install -U yt-dlp`. The skill reports yt-dlp's error and stops; it never tries other sites. |
| "whisper not found" | See [Whisper setup](#whisper-setup-optional), or carry on in `even` mode. |
| Transcript in the wrong language | Re-run with the right `--language` and without an `.en` model. |
| Lyrics in `even` mode but you want them on the singing | Supply an `.lrc` / `.srt` file, give the lyrics in the script they are sung in, or correct the starts at Checkpoint 1. |
| First lines start before the singing | Whisper often mis-times words after an instrumental intro. Claude fixes these by hand at Checkpoint 1 and marks them `"estimated": true`. |
| Fewer than 10 usable shots | The source is thin, so the edit reuses shots (never back to back) and says so. |
| A lyric line is too long | Split it into two lines in `lyrics-timing.json`, sharing the time. |
| Full render fails or stalls | Render in ≤60 s sections on slot boundaries and join them with ffmpeg ([render notes](references/render-notes.md)). |
| `probe selected screenshot capture` warnings | Expected on Windows. The renderer falls back automatically and the output is correct. |
| `check` warnings `timeline_track_too_dense`, `nested_structure_needs_subcomposition`, `font_face_local_only` | Expected and harmless. |

**Render times** (Windows 11, RTX 4060 Ti, HyperFrames 0.9.50): a full standard render
takes about 1 to 3.5 times the video's length. A 20 s draft preview takes about 6 minutes
because of fixed setup cost. The master is about 15 Mbps, because film grain changes every
frame. `final-small.mp4` is about a third of that size (SSIM 0.98).

---

## Running the tests

```bash
cd ~/.claude/skills/music-video
pip install pytest
python -m pytest -m "not slow"     # fast unit tests
python -m pytest                   # also the slow tests (need npx hyperframes and network)
```

---

## Repository layout

```
.
├── SKILL.md                 # the skill: instructions Claude follows
├── README.md
├── scripts/                 # Python helpers (each prints usage with --help)
│   ├── setup_project.py  preflight.py  download.py
│   ├── analyze_song.py   extract_bands.py
│   ├── find_shots.py     cut_shots.py   plan_edit.py
│   ├── transcribe.py     align_lyrics.py  translit.py
│   ├── build_composition.py  add_intro.py  common.py
├── templates/               # HyperFrames HTML templates (composition, intro)
├── references/
│   ├── curation.md          # how Claude chooses shots
│   ├── render-notes.md      # render times, disk space, section fallback
│   └── looks/*.json         # the four looks
├── assets/intro/            # Teko font (SIL OFL 1.1) for the intro card
├── examples/                # sample lyrics.txt + input guide (no audio)
└── tests/                   # pytest suite
```

---

## Notes and limits

- The source video's audio is never used.
- Only one built-in visualiser is used. There are no pulsing orbs and no strobing on every beat.
- Source logos, watermarks and subtitles are kept out of the final video by curation and a safe-area crop.
- The skill never installs tools or downloads large models without asking you first.
- Built and tested on Windows 11. The scripts use only portable Python, ffmpeg and Node, so macOS and Linux should work but are less tested.
