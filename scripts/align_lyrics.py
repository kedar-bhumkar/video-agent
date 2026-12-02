"""Time lyric lines to the song.

Usage: python align_lyrics.py <lyrics file> <transcript.json|none> <song duration seconds> <out.json>

Modes in the result:
  provided  the lyrics file carried its own timestamps (.lrc or .srt)
  sung      lines were matched to the transcript's word timestamps; a section the singer
            repeats more often than the file lists it is shown each time it is sung, and a
            section that is never sung is listed under "unsung" instead of being shown
  even      too few lines matched; lines are spread evenly over the sung part of the song
"""
from __future__ import annotations

import json
import re
import sys
import unicodedata
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -P`/`-I`

from translit import phonetic_key  # noqa: E402

MATCH_THRESHOLD = 0.6        # token-level similarity for a line to count as matched
CHAR_THRESHOLD = 0.72        # character-level rescue for mis-heard words
FALLBACK_RATIO = 0.5         # below this share of matched lines, use even pacing
MAX_DISPLAY = 6.0
MIN_DISPLAY = 1.2
TAIL = 0.4                   # hold after the last sung word
LEAD = 0.1                   # show a line slightly before it is sung
DEFAULT_LINE = 3.0
REPEATS = 3                  # how many times over the lyrics may be sung in total
HALLUCINATION_RUN = 3        # this many identical words in a row is a Whisper loop
MATCH_COST = 0.5             # each match pays this, so one whole-line match beats fragments

_SRT_TIME = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{1,3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{1,3})")
_LRC_TIME = re.compile(r"\[(\d{1,3}):(\d\d(?:[.:]\d{1,3})?)\]")
_TAG_ONLY = re.compile(r"^(\[[^\]]*\]\s*)+$")


def _lrc_seconds(minutes: str, seconds: str) -> float:
    return int(minutes) * 60 + float(seconds.replace(":", "."))


def _srt_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse_lyrics(text: str) -> list[dict]:
    """Lyric lines as [{text, section}], plus start (and end) when the file has timestamps."""
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    if _SRT_TIME.search(text):
        out = []
        for block in re.split(r"\n\s*\n", text):
            rows = [r.strip() for r in block.split("\n") if r.strip()]
            for i, row in enumerate(rows):
                m = _SRT_TIME.search(row)
                if m:
                    g = m.groups()
                    body = " ".join(rows[i + 1:]).strip()
                    if body:
                        out.append({"text": body, "section": 0,
                                    "start": _srt_seconds(*g[:4]), "end": _srt_seconds(*g[4:])})
                    break
        return out
    lines, section, seen_in_section = [], 0, False
    for raw in text.split("\n"):
        row = raw.strip()
        if not row:
            if seen_in_section:
                section, seen_in_section = section + 1, False
            continue
        if _LRC_TIME.match(row):
            stamps = []
            body = row
            while (m := _LRC_TIME.match(body)):
                stamps.append(m.groups())
                body = body[m.end():].lstrip()
            if body:
                for mm, ss in stamps:
                    lines.append({"text": body, "section": section, "start": _lrc_seconds(mm, ss)})
                seen_in_section = True
            continue
        if _TAG_ONLY.match(row):
            continue
        lines.append({"text": row, "section": section})
        seen_in_section = True
    if any("start" in l for l in lines):
        lines = sorted((l for l in lines if "start" in l), key=lambda l: l["start"])
    return lines


def _tokens(text: str) -> list[str]:
    """Words as phonetic keys, so Roman-letter lyrics can match a Devanagari transcript."""
    cleaned = "".join(" " if unicodedata.category(c)[0] in "PSZ" else c
                      for c in unicodedata.normalize("NFC", text).casefold())
    return [k for k in (phonetic_key(w) for w in cleaned.split()) if k]


def _similarity(line: list[str], window: list[str]) -> float:
    """Similarity of a lyric line to a transcript window; 0 when below the match thresholds."""
    token_ratio = SequenceMatcher(None, line, window, autojunk=False).ratio()
    if token_ratio >= MATCH_THRESHOLD:
        return token_ratio
    chars = SequenceMatcher(None, " ".join(line), " ".join(window), autojunk=False)
    if chars.quick_ratio() < CHAR_THRESHOLD:
        return 0.0
    char_ratio = chars.ratio()
    return char_ratio if char_ratio >= CHAR_THRESHOLD else 0.0


def _match(line_tokens: list[list[str]], words: list[str]) -> list:
    """Best in-order assignment of lines to transcript windows: (start, length) or None per line."""
    L, T = len(line_tokens), len(words)
    best = [[0.0] * (T + 1) for _ in range(L + 1)]
    choice = [[("skip_line",)] * (T + 1) for _ in range(L + 1)]
    for i in range(L - 1, -1, -1):
        toks = line_tokens[i]
        n = len(toks)
        lens = range(max(1, int(n * 0.6)), int(n * 1.5) + 2) if n else ()
        for j in range(T, -1, -1):
            score, pick = best[i + 1][j], ("skip_line",)
            if j < T:
                if best[i][j + 1] > score:
                    score, pick = best[i][j + 1], ("skip_word",)
                for k in lens:
                    if j + k > T:
                        break
                    s = _similarity(toks, words[j:j + k])
                    if s and s - MATCH_COST + best[i + 1][j + k] >= score:
                        score, pick = s - MATCH_COST + best[i + 1][j + k], ("match", k)
            best[i][j], choice[i][j] = score, pick
    out = [None] * L
    i = j = 0
    while i < L:
        pick = choice[i][j]
        if pick[0] == "match":
            out[i] = (j, pick[1])
            i, j = i + 1, j + pick[1]
        elif pick[0] == "skip_word":
            j += 1
        else:
            i += 1
    return out


def _clean(tw: list[tuple]) -> list[tuple]:
    """Drop runs of identical words: Whisper repeats a token when it loses the vocal."""
    out, i = [], 0
    while i < len(tw):
        j = i
        while j < len(tw) and tw[j][0] == tw[i][0]:
            j += 1
        if j - i < HALLUCINATION_RUN:
            out.extend(tw[i:j])
        i = j
    return out


def _space_out(starts: list[float], duration: float) -> list[float]:
    """Keep starts in order and at least MIN_DISPLAY apart, inside the song where possible."""
    n = len(starts)
    if n * MIN_DISPLAY > duration:
        return [duration * i / n for i in range(n)]
    s = [max(0.0, x) for x in starts]
    for i in range(1, n):
        s[i] = max(s[i], s[i - 1] + MIN_DISPLAY)
    s[-1] = min(s[-1], duration - MIN_DISPLAY)
    for i in range(n - 2, -1, -1):
        s[i] = min(s[i], s[i + 1] - MIN_DISPLAY)
    return s


def _finish(lines: list[dict], starts: list[float], caps: list[float], matched: list[bool],
            duration: float) -> list[dict]:
    out = []
    for i, line in enumerate(lines):
        nxt = starts[i + 1] if i + 1 < len(lines) else duration
        end = min(nxt, starts[i] + MAX_DISPLAY, caps[i], duration)
        end = max(end, min(starts[i] + MIN_DISPLAY, nxt, duration))
        out.append({"text": line["text"], "section": line.get("section", 0),
                    "start": round(starts[i], 3), "end": round(end, 3), "matched": matched[i]})
    return out


def _even(lines: list[dict], span: tuple, duration: float) -> list[dict]:
    lo, hi = span
    weights = [max(len(l["text"]), 4) for l in lines]
    avg = sum(weights) / len(weights)
    breaks = sum(1 for a, b in zip(lines, lines[1:]) if a.get("section", 0) != b.get("section", 0))
    unit = (hi - lo) / (sum(weights) + breaks * avg)
    starts, caps, t = [], [], lo
    for i, line in enumerate(lines):
        if i and lines[i - 1].get("section", 0) != line.get("section", 0):
            t += avg * unit
        starts.append(t)
        t += weights[i] * unit
        caps.append(t)
    return _finish(lines, starts, caps, [False] * len(lines), min(duration, hi))


def align(lines: list[dict], words: list[dict], duration: float) -> dict:
    lines = [l for l in lines if l.get("text", "").strip()]
    if not lines:
        return {"mode": "even", "match_ratio": 0.0, "lines": []}

    if any("start" in l for l in lines):
        timed = sorted((l for l in lines if "start" in l and l["start"] < duration), key=lambda l: l["start"])
        starts = [float(l["start"]) for l in timed]
        caps = [float(l.get("end", duration)) for l in timed]
        return {"mode": "provided", "match_ratio": 1.0,
                "lines": _finish(timed, starts, caps, [True] * len(timed), duration)}

    tw = []  # (token, start, end) for every transcript token
    for w in words:
        for tok in _tokens(str(w.get("text", ""))):
            tw.append((tok, float(w["start"]), float(w["end"])))

    tw = _clean(tw)

    # Match against the lyrics repeated REPEATS times so that sections sung more often than
    # written (common in generated songs) are found each time; the DP may skip any line.
    n_orig = len(lines)
    expanded = [(c, i) for c in range(REPEATS) for i in range(n_orig)]
    toks = [_tokens(l["text"]) for l in lines]
    full = _match([toks[i] for _, i in expanded], [t[0] for t in tw]) if tw else [None] * len(expanded)
    # a line counts as sung when any line with the same words was matched (choruses repeat)
    sung_keys = {tuple(toks[i]) for (c, i), a in zip(expanded, full) if a is not None}
    hit = [tuple(toks[i]) in sung_keys for i in range(n_orig)]
    ratio = sum(hit) / n_orig

    if ratio < FALLBACK_RATIO:
        span = (0.08 * duration, 0.95 * duration)
        if len(tw) >= 2 and tw[-1][2] - tw[0][1] >= 0.3 * duration:
            span = (tw[0][1], min(tw[-1][2], duration))
        return {"mode": "even", "match_ratio": round(ratio, 3), "lines": _even(lines, span, duration),
                "unsung": []}

    # Keep every matched line. An unmatched line is kept when it sits between matched lines of
    # its section in the same pass (Whisper missed it), or, at the edge of a section, when it
    # is matched nowhere else and this is the first pass in which its section was sung.
    sec = lambda k: (expanded[k][0], lines[expanded[k][1]].get("section", 0))
    matched_ks: dict[tuple, list[int]] = {}
    for k, a in enumerate(full):
        if a is not None:
            matched_ks.setdefault(sec(k), []).append(k)
    first_pass = {}
    for (c, s_id) in sorted(matched_ks):
        first_pass.setdefault(s_id, c)
    edge_used: set[int] = set()
    keep = []
    for k, (c, i) in enumerate(expanded):
        if full[k] is not None:
            keep.append(k)
            continue
        ks = matched_ks.get(sec(k))
        if not ks:
            continue
        if ks[0] < k < ks[-1]:
            keep.append(k)
        elif not hit[i] and i not in edge_used and first_pass[sec(k)[1]] == c:
            keep.append(k)
            edge_used.add(i)
    shown = {expanded[k][1] for k in keep}
    unsung = [lines[i]["text"] for i in range(n_orig) if i not in shown]
    lines = [lines[expanded[k][1]] for k in keep]
    assignment = [full[k] for k in keep]
    matched = [a is not None for a in assignment]
    n = len(lines)

    starts = [0.0] * n
    sung_end = [0.0] * n
    for i, a in enumerate(assignment):
        if a:
            j, k = a
            starts[i] = max(0.0, tw[j][1] - LEAD)
            sung_end[i] = tw[j + k - 1][2]
    known = [i for i in range(n) if matched[i]]
    first, last = known[0], known[-1]
    for i in range(first):  # lines before the first match
        starts[i] = max(0.0, starts[first] - (first - i) * DEFAULT_LINE)
    for i in range(last + 1, n):  # lines after the last match
        starts[i] = sung_end[last] + TAIL + (i - last - 1) * DEFAULT_LINE
    for a, b in zip(known, known[1:]):  # unmatched lines share the gap between matched neighbours
        missing = b - a - 1
        if missing:
            gap_start = min(sung_end[a] + TAIL, starts[b])
            step = (starts[b] - gap_start) / missing
            for m in range(missing):
                starts[a + 1 + m] = gap_start + m * step
    spaced = _space_out(starts, duration)
    caps = [(sung_end[i] + TAIL) if matched[i] else spaced[i] + MAX_DISPLAY for i in range(n)]
    return {"mode": "sung", "match_ratio": round(ratio, 3),
            "lines": _finish(lines, spaced, caps, matched, duration), "unsung": unsung}


def _load_words(path: str) -> list[dict]:
    if path.lower() == "none":
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(data, dict):
        data = data.get("words") or [w for seg in data.get("segments", []) for w in seg.get("words", [])]
    return [w for w in data if "start" in w and "end" in w and w.get("text") is not None]


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    lyric_lines = parse_lyrics(Path(sys.argv[1]).read_text(encoding="utf-8-sig"))
    result = align(lyric_lines, _load_words(sys.argv[2]), float(sys.argv[3]))
    Path(sys.argv[4]).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    hit = sum(l["matched"] for l in result["lines"])
    print(f"mode: {result['mode']}, {hit} of {len(result['lines'])} shown lines matched "
          f"(ratio {result['match_ratio']})")
    for text in result.get("unsung", []):
        print(f"not sung, left out: {text}")
