# Examples

This folder contains no audio. **Bring your own song** for every video you make.

## What you need for each video

| Input | Example | Notes |
|---|---|---|
| YouTube link | `https://www.youtube.com/watch?v=<VIDEO_ID>` | Used for **footage only**. Its audio is discarded. |
| Your song | `D:/music/my-song.mp3` or a direct download URL | `.mp3`, `.wav`, `.m4a`, `.flac`. This is the soundtrack, and the edit is cut to its beats. |
| Your lyrics | [`lyrics.txt`](lyrics.txt) (sample) | Plain text, `.lrc` or `.srt` |
| Song title + artist | `"Stay a Little Longer"`, `"<Artist>"` | Shown on the title and end cards. The artist is optional. |

## `lyrics.txt` format

The sample [`lyrics.txt`](lyrics.txt) is original placeholder text. Replace it with the
words of your own song.

- One **sung** line per row.
- A blank row between sections.
- Rows that are only a bracket tag such as `[Chorus]` are skipped. Any other label would appear on screen.
- Remove anything that isn't sung: credits, `x2`, stray text from a paste.
- Write a repeated chorus out each time, or write it once. Either way, the aligner shows it every time it is sung.

If you already have timed lyrics, give an `.lrc` file (`[mm:ss.xx] line`) or an `.srt` file.
Transcription is skipped and your timings are used as given.

## Example run

```
/music-video https://www.youtube.com/watch?v=<VIDEO_ID> "D:/music/my-song.mp3" "D:/music/lyrics.txt"
```

Or in plain words:

```
Make a music video for "Stay a Little Longer".
Footage: https://www.youtube.com/watch?v=<VIDEO_ID>
Song: D:/music/my-song.mp3
Lyrics: D:/music/lyrics.txt (English)
```

Claude copies your song and lyrics into `music-videos/<song-slug>/` and works there. Your
original files are never changed.
