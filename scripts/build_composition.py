"""Generate the HyperFrames composition for a music video project.

Usage: python build_composition.py <project> --look <name> --title T --artist A --song <path>
                                   [--script latin|devanagari|arabic] [--waveform corner|none]

Reads <project>/analysis/{edit,lyrics-timing,beats}.json, copies the song and the shots
into <project>/hyperframes/media/, and writes <project>/hyperframes/index.html.
When <project>/analysis/bands.json exists (from extract_bands.py) a waveform visualiser is
drawn in the bottom letterbox bar, or in the bottom-right corner for looks without bars.
When <project>/facts.json exists (a list of {"kicker", "text", "source"}) the facts are
shown one at a time, spread evenly, in the top letterbox bar or the top-left corner.
"""
from __future__ import annotations

import argparse
import html
import json
import math
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

SKILL_ROOT = Path(__file__).resolve().parent.parent
LOOKS_DIR = SKILL_ROOT / "references" / "looks"
TEMPLATE = SKILL_ROOT / "templates" / "composition.html"

LYRIC_STYLES = ("rise-fade", "word-stagger", "mask-reveal", "slide-blur")
FEATURES = ("light-leak", "whip-blur", "zoom-through", "glitch-split")
BEAT_RESPONSES = ("accent-glow", "accent-line")
WAVEFORMS = ("corner", "none")
LETTERBOX_BAR = 138          # px top and bottom: 2.39:1 inside 1920x1080
WAVE_W, WAVE_H = 440, 72     # waveform canvas, px
FACT_HOLD, FACT_MIN_HOLD = 8.0, 3.0   # seconds a fact stays up
FACT_MIN_GAP = 4.0           # seconds of nothing between two facts
CARD_SECONDS = 4.0
MIN_CARD_SECONDS = 2.0
MIN_LYRIC_PX = 64            # also the size used for long lines
LONG_LINE_CHARS = 44

# Non-Latin scripts: one family name per script, declared with @font-face and resolved from
# fonts installed on the machine (Windows first, then macOS, then a real Noto install).
SCRIPT_FONTS = {
    "latin": None,
    "devanagari": ("Noto Sans Devanagari", ("Nirmala UI", "Mangal", "Kohinoor Devanagari", "Noto Sans Devanagari")),
    "arabic": ("Noto Naskh Arabic", ("Segoe UI", "Geeza Pro", "Arial", "Noto Naskh Arabic")),
}


def _script_font_css(script_hint: str) -> tuple[str, str]:
    """(@font-face block, font-family value) for a non-Latin script."""
    family, local_names = SCRIPT_FONTS[script_hint]
    src = ", ".join(f'local("{n}")' for n in local_names)
    face = f'      @font-face {{ font-family: "{family}"; src: {src}; }}\n'
    return face, f'"{family}", sans-serif'


def load_look(name: str) -> dict:
    path = LOOKS_DIR / f"{name}.json"
    if not path.exists():
        names = ", ".join(sorted(p.stem for p in LOOKS_DIR.glob("*.json")))
        raise ValueError(f"Unknown look {name!r}; choose from {names}")
    return json.loads(path.read_text(encoding="utf-8"))


def load_all_looks() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(LOOKS_DIR.glob("*.json"))]


def _num(x: float) -> str:
    """Seconds as a short decimal string: 12.4, 3, 0.25."""
    return f"{round(float(x), 3):.3f}".rstrip("0").rstrip(".") or "0"


def _font_stack(name: str, fallback: str) -> str:
    return f'"{name}", {fallback}'


def _link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    try:
        dst.hardlink_to(src)      # no extra disk space when on the same drive
    except OSError:
        shutil.copy2(src, dst)


def _write_grain(path: Path) -> None:
    """A fixed 256x256 noise tile (seeded, so every build is identical)."""
    rng = np.random.default_rng(7)
    noise = np.clip(rng.normal(128, 46, (256, 256)), 0, 255).astype(np.uint8)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(noise).save(path)


def _validate(look: dict) -> None:
    if look.get("lyric_style") not in LYRIC_STYLES:
        raise ValueError(f"look.lyric_style must be one of {LYRIC_STYLES}")
    if look.get("feature_transition") not in FEATURES:
        raise ValueError(f"look.feature_transition must be one of {FEATURES}")
    if look.get("beat_response") not in BEAT_RESPONSES:
        raise ValueError(f"look.beat_response must be one of {BEAT_RESPONSES}")


def build(project: Path, look: dict, title: str, artist: str, song: Path,
          script_hint: str = "latin", waveform: str = "corner") -> list[Path]:
    if script_hint not in SCRIPT_FONTS:
        raise ValueError(f"script_hint must be one of {', '.join(SCRIPT_FONTS)}")
    if waveform not in WAVEFORMS:
        raise ValueError(f"waveform must be one of {', '.join(WAVEFORMS)}")
    _validate(look)
    project, song = Path(project), Path(song)
    analysis = project / "analysis"
    edit = json.loads((analysis / "edit.json").read_text(encoding="utf-8"))
    lyrics = json.loads((analysis / "lyrics-timing.json").read_text(encoding="utf-8")).get("lines", [])
    beats = json.loads((analysis / "beats.json").read_text(encoding="utf-8")).get("beats", [])
    duration = float(edit["duration"])
    slots = edit["slots"]
    if not slots:
        raise ValueError("edit.json has no slots")

    hf = project / "hyperframes"
    media = hf / "media"
    song_name = "song" + song.suffix.lower()
    _link_or_copy(song, media / song_name)
    for rel in sorted({s["file"] for s in slots}):
        _link_or_copy(project / rel, media / rel)
    _write_grain(media / "grain.png")

    # --- footage: one element per slot, tiled exactly on one track ---
    starts = [round(float(s["start"]), 3) for s in slots] + [round(duration, 3)]
    shot_rows, stills, features = [], [], []
    for i, s in enumerate(slots):
        start, dur = starts[i], round(starts[i + 1] - starts[i], 3)
        src = html.escape("media/" + s["file"], quote=True)
        timing = (f'class="clip" data-role="shot" data-start="{_num(start)}" data-duration="{_num(dur)}" '
                  f'data-track-index="0" src="{src}"')
        if s["kind"] == "still":
            shot_rows.append(f'        <div class="shot-wrap" id="sw{i}"><img id="shot{i}" {timing} alt="" /></div>')
            stills.append({"i": i, "start": start, "dur": dur, "move": s.get("move", "push-in")})
        else:
            shot_rows.append(f'        <video id="shot{i}" {timing} muted playsinline></video>')
        if s.get("transition_in") == "feature" and 0.25 <= start <= duration - 0.25:
            features.append(start)

    # --- lyrics: one timed element per line ---
    non_latin = script_hint != "latin"
    text_dir = ' dir="rtl"' if script_hint == "arabic" else ""
    # title and end cards give way to lyrics, but never drop below MIN_CARD_SECONDS;
    # lyrics are then clipped to the space between the cards so no line sits under a card
    timed = [(float(l["start"]), min(float(l["end"]), duration)) for l in lyrics
             if float(l["start"]) < duration and min(float(l["end"]), duration) - float(l["start"]) > 0.05]
    card = min(CARD_SECONDS, duration / 3)
    floor = min(MIN_CARD_SECONDS, card)
    first_lyric = min((s for s, _ in timed), default=duration)
    last_lyric = max((e for _, e in timed), default=0.0)
    title_dur = round(min(card, max(floor, first_lyric)), 3)
    end_start = round(min(max(duration - card, last_lyric), duration - floor), 3)
    end_dur = round(duration - end_start, 3)

    lyric_rows, lyric_data = [], []
    for i, line in enumerate(lyrics):
        start = round(max(float(line["start"]), title_dur), 3)
        dur = round(min(float(line["end"]), end_start) - start, 3)
        if dur <= 0.05 or start >= duration:
            continue
        text = str(line["text"])
        if look["lyric_style"] == "word-stagger":
            words = text.split()
            inner = "".join(f'<span class="w">{html.escape(w)}{" " if k < len(words) - 1 else ""}</span>'
                            for k, w in enumerate(words))
        else:
            inner = html.escape(text)
        size = f' style="font-size:{MIN_LYRIC_PX}px"' if len(text) > LONG_LINE_CHARS else ""
        lyric_rows.append(
            f'      <div id="ly{i}" class="clip lyric" data-role="lyric" data-start="{_num(start)}" '
            f'data-duration="{_num(dur)}" data-track-index="2"{text_dir}{size}>{inner}</div>')
        lyric_data.append({"i": i, "start": start, "dur": dur, "out": round(min(0.25, dur / 4), 3)})

    # --- accent mark: shown while lyrics are up (gaps under 1 s are bridged) ---
    accent_spans: list[dict] = []
    for l in lyric_data:
        end = round(l["start"] + l["dur"], 3)
        if accent_spans and l["start"] - accent_spans[-1]["end"] < 1.0:
            accent_spans[-1]["end"] = end
        else:
            accent_spans.append({"start": l["start"], "end": end})

    # --- beat response: every second beat, only while the accent mark is visible ---
    pulses = []
    for a, b in zip(beats[::2], beats[2::2] + [duration]):
        if any(span["start"] <= a < span["end"] for span in accent_spans):
            pulses.append({"t": round(a, 3), "dur": round(max(0.12, min(0.45, (b - a) * 0.8)), 3)})

    overlays = look.get("overlays", [])
    overlay_rows = []
    if "vignette" in overlays:
        overlay_rows.append('      <div id="vignette" class="overlay" data-layout-ignore></div>')
    if "grain" in overlays:
        overlay_rows.append('      <div id="grain" class="overlay" data-layout-ignore></div>')
    bar = LETTERBOX_BAR if "letterbox" in overlays else 0
    if bar:
        overlay_rows.append('      <div id="bar-top" class="bar" data-layout-ignore></div>')
        overlay_rows.append('      <div id="bar-bottom" class="bar" data-layout-ignore></div>')

    # --- waveform: per-frame band levels drawn on one canvas ---
    wave = None
    bands_file = analysis / "bands.json"
    if waveform != "none" and bands_file.exists():
        b = json.loads(bands_file.read_text(encoding="utf-8"))
        wave = {"fps": b["fps"], "bands": b["bands"], "frames": b["frames"], "levels": b["levels"],
                "color": look["palette"]["accent"]}
        place = "in-bar" if bar else "corner"
        overlay_rows.append(f'      <canvas id="wave" class="wave {place}" width="{WAVE_W}" height="{WAVE_H}" '
                            'data-layout-ignore></canvas>')

    # --- facts: spread evenly between the title and end cards; drop what does not fit ---
    facts_file = project / "facts.json"
    facts = json.loads(facts_file.read_text(encoding="utf-8")) if facts_file.exists() else []
    fact_rows, fact_data = [], []
    lo, hi = title_dur + 1.0, end_start - 0.5
    span = hi - lo
    # each fact owns hold + spacing; half the spacing sits at each end, so gaps are >= spacing
    n = min(len(facts), max(0, int(span // (FACT_MIN_HOLD + FACT_MIN_GAP))))
    if n:
        hold = min(FACT_HOLD, span / n - FACT_MIN_GAP)
        spacing = span / n - hold
        place = "in-bar" if bar else "corner"
        for k, fact in enumerate(facts[:n]):
            start = round(lo + spacing / 2 + k * (hold + spacing), 3)
            fact_rows.append(
                f'      <div id="fact{k}" class="clip fact {place}" data-role="fact" data-start="{_num(start)}" '
                f'data-duration="{_num(hold)}" data-track-index="5" data-layout-ignore>'
                f'<span class="kicker">{html.escape(str(fact.get("kicker", "")))}</span>'
                f'<span class="fact-text">{html.escape(str(fact["text"]))}</span></div>')
            fact_data.append({"i": k, "start": start, "dur": round(hold, 3)})

    data = {
        "duration": round(duration, 3), "titleDur": title_dur, "endStart": end_start,
        "stills": stills, "features": features, "feature": look["feature_transition"],
        "lyrics": lyric_data, "lyricStyle": look["lyric_style"],
        "pulses": pulses, "beatResponse": look["beat_response"],
        "accentSpans": accent_spans, "rtl": script_hint == "arabic",
        "grainRepeats": max(0, math.ceil(duration / 0.5) - 1),
        "wave": wave,
        "facts": fact_data,
    }
    if non_latin:
        font_faces, lyric_font = _script_font_css(script_hint)
        display_font = lyric_font
    else:
        font_faces = ""
        lyric_font = _font_stack(look["fonts"]["lyric"], "sans-serif")
        display_font = _font_stack(look["fonts"]["display"], "serif")
    fields = {
        "BG": look["palette"]["bg"], "TEXT": look["palette"]["text"], "ACCENT": look["palette"]["accent"],
        "FONT_FACES": font_faces, "FONT_DISPLAY": display_font, "FONT_LYRIC": lyric_font, "BAR": str(bar),
        "LYRIC_WEIGHT": str(look.get("lyric_weight", 700)), "LYRIC_SIZE": str(max(MIN_LYRIC_PX, int(look.get("lyric_size", 72)))),
        "DISPLAY_WEIGHT": str(look.get("display_weight", 700)),
        "LETTER_SPACING": "0" if non_latin else look.get("letter_spacing", "0"),
        "ARTIST_SPACING": "0" if non_latin else "0.32em",
        "TEXT_TRANSFORM": "uppercase" if look.get("uppercase") and not non_latin else "none",
        "DURATION": _num(duration), "TITLE_DUR": _num(title_dur), "END_START": _num(end_start), "END_DUR": _num(end_dur),
        "SHOTS": "\n".join(shot_rows), "OVERLAYS": "\n".join(overlay_rows + fact_rows), "LYRICS": "\n".join(lyric_rows),
        "FEATURE": look["feature_transition"], "BEAT_RESPONSE": look["beat_response"],
        "TEXT_DIR": text_dir, "TITLE": html.escape(title), "ARTIST": html.escape(artist),
        "SONG_SRC": html.escape("media/" + song_name, quote=True),
        "DATA_JSON": json.dumps(data, separators=(",", ":")).replace("</", "<\\/"),
    }
    doc = TEMPLATE.read_text(encoding="utf-8")
    for key, value in fields.items():
        doc = doc.replace("{{" + key + "}}", value)
    out = hf / "index.html"
    out.write_text(doc, encoding="utf-8", newline="\n")
    return [out]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate the HyperFrames composition for a music video project.")
    ap.add_argument("project", type=Path)
    ap.add_argument("--look", required=True, help="one of: " + ", ".join(sorted(p.stem for p in LOOKS_DIR.glob("*.json"))))
    ap.add_argument("--title", required=True)
    ap.add_argument("--artist", default="")
    ap.add_argument("--song", required=True, type=Path)
    ap.add_argument("--script", default="latin", choices=sorted(SCRIPT_FONTS))
    ap.add_argument("--waveform", default="corner", choices=WAVEFORMS)
    a = ap.parse_args()
    try:
        written = build(a.project, load_look(a.look), a.title, a.artist, a.song, a.script, a.waveform)
    except ValueError as e:
        sys.exit(str(e))
    print(f"wrote {written[0]}")
