"""Transcribe a song for word timestamps with whisper.cpp, without carried-over context.

Usage: python transcribe.py <song> <out transcript.json> --language <code> [--model medium]

Runs whisper-cli directly with `-mc 0`. With the default context, Whisper feeds what it
already wrote back in as a prompt, and on sung vocals that makes it repeat earlier lines
over later music; `-mc 0` decodes every 30 s window on its own. Output is a JSON list of
{"text", "start", "end"} words, the format align_lyrics.py reads.

whisper-cli comes from HYPERFRAMES_WHISPER_PATH, or `whisper-cli` on PATH. The model comes
from HYPERFRAMES_CACHE_DIR/whisper/models (default ~/.cache/hyperframes/whisper/models);
run `npx hyperframes transcribe` once to download it if it is missing.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # works under `python -I`

from common import run


def find_whisper() -> Path:
    env = os.environ.get("HYPERFRAMES_WHISPER_PATH")
    if env and Path(env).exists():
        return Path(env)
    found = shutil.which("whisper-cli")
    if found:
        return Path(found)
    raise SystemExit("whisper-cli not found: set HYPERFRAMES_WHISPER_PATH to whisper-cli.exe")


def find_model(model: str) -> Path:
    root = os.environ.get("HYPERFRAMES_CACHE_DIR")
    base = Path(root) if root else Path.home() / ".cache" / "hyperframes"
    path = base / "whisper" / "models" / f"ggml-{model}.bin"
    if not path.exists():
        raise SystemExit(f"model not found at {path}; run `npx hyperframes transcribe` once "
                         f"with --model {model} to download it")
    return path


def words_from_whisper_json(data: dict) -> list[dict]:
    """whisper-cli -ml 1 -oj output: one segment per word, offsets in milliseconds."""
    out = []
    for seg in data.get("transcription", []):
        text = seg.get("text", "").strip()
        if text:
            out.append({"text": text, "start": seg["offsets"]["from"] / 1000,
                        "end": seg["offsets"]["to"] / 1000})
    return out


def transcribe(song: Path, language: str, model: str = "medium", threads: int = 8) -> list[dict]:
    exe, weights = find_whisper(), find_model(model)
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "song16k.wav"
        run(["ffmpeg", "-v", "error", "-y", "-i", str(song), "-ar", "16000", "-ac", "1",
             "-c:a", "pcm_s16le", str(wav)])
        stem = Path(tmp) / "words"
        run([str(exe), "-m", str(weights), "-f", str(wav), "-l", language, "-mc", "0",
             "-ml", "1", "-sow", "-oj", "-of", str(stem), "-t", str(threads)])
        data = json.loads((Path(tmp) / "words.json").read_text(encoding="utf-8"))
    return words_from_whisper_json(data)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Word timestamps from whisper.cpp with no carried-over context.")
    ap.add_argument("song", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--language", required=True, help="e.g. hi, en, ur; never auto for sung lyrics")
    ap.add_argument("--model", default="medium")
    ap.add_argument("--threads", type=int, default=min(16, os.cpu_count() or 4))
    a = ap.parse_args()
    words = transcribe(a.song, a.language, a.model, a.threads)
    a.out.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    first = next((w["start"] for w in words), None)
    print(f"wrote {a.out}: {len(words)} words, first at {first}s")
