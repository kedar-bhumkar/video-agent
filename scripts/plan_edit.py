"""Plan the edit: which shot plays when, with every cut on a beat.

Usage: python plan_edit.py <beats.json> <shots.json> <edit.json> [--seed N]
       python plan_edit.py <beats.json> --count        (how many slots this song needs)
"""
from __future__ import annotations

import argparse
import bisect
import json
import random
import statistics
import sys
from pathlib import Path

BEATS_PER_SLOT = {"low": 8, "mid": 4, "high": 2}
MIN_SLOT, MAX_SLOT = 1.0, 6.0
COMFORT_SLOT = 1.5            # planned cuts are never faster than this, even in loud sections
# Slot lengths inside a section follow this phrase (multiples of the section's base length),
# so the edit does not tick along at one fixed rate.
PHRASE = (1, 1, 2, 1, 1, 0.5, 0.5, 1)
STILL_MOVES = ("push-in", "drift-left", "pull-out", "drift-right")
EPS = 1e-6


class _ShotQueue:
    """Shuffled shots; never the same file twice in a row; reshuffles when exhausted."""

    def __init__(self, shots: list[dict], seed: int):
        self.shots = list(shots)
        self.rng = random.Random(seed)
        self.queue: list[dict] = []
        self.rounds = 0
        self.early_reuse = False
        self.last_file = None

    def _refill(self) -> None:
        self.queue = self.shots[:]
        self.rng.shuffle(self.queue)
        self.rounds += 1

    def take(self, fits) -> dict | None:
        """Next shot that fits: from the current round, else any shot. None when nothing fits."""
        if not self.queue:
            self._refill()
        pick = next((s for s in self.queue if s["file"] != self.last_file and fits(s)), None)
        if pick is not None:
            self.queue.remove(pick)
        else:
            pool = [s for s in self.shots if s["file"] != self.last_file and fits(s)]
            if not pool:
                return None
            pick = self.rng.choice(pool)
            self.early_reuse = True
        self.last_file = pick["file"]
        return pick

    def longest_clip(self) -> dict:
        """Used only when no shot fits the slot: the longest shot that is not a repeat."""
        ok = [s for s in self.shots if s["file"] != self.last_file] or self.shots
        pick = max(ok, key=lambda s: s.get("duration", 0))
        if pick in self.queue:
            self.queue.remove(pick)
        self.early_reuse = True
        self.last_file = pick["file"]
        return pick

    @property
    def reused(self) -> bool:
        return self.rounds > 1 or self.early_reuse


def _base_beats(beat_len: float) -> dict[str, int]:
    """Beats per slot for each energy level, at this tempo."""
    def fit(n: int) -> int:
        while n > 1 and n * beat_len > MAX_SLOT:
            n //= 2
        while n * beat_len < COMFORT_SLOT:
            n *= 2
        return n

    high = fit(BEATS_PER_SLOT["high"])
    mid = max(fit(BEATS_PER_SLOT["mid"]), high)
    low = max(fit(BEATS_PER_SLOT["low"]), mid)
    if low == high and 2 * high * beat_len <= MAX_SLOT:
        low = 2 * high                      # quiet parts hold longer than loud parts
    return {"low": low, "mid": mid, "high": high}


def _phrase_beats(base: int, step: int, beat_len: float) -> int:
    n = int(base * PHRASE[step % len(PHRASE)])
    return n if n >= 1 and COMFORT_SLOT <= n * beat_len <= MAX_SLOT else base


def _clip_fits(shot: dict, length: float) -> bool:
    return shot["kind"] != "clip" or shot.get("duration", 0) + EPS >= length


def plan_edit(analysis: dict, shots: list[dict], seed: int = 0) -> dict:
    if not shots:
        raise ValueError("No shots to plan with")
    duration = float(analysis["duration"])
    beats = sorted(b for b in analysis["beats"] if 0 < b < duration)
    gaps = [b - a for a, b in zip(beats, beats[1:])]
    beat_len = statistics.median(gaps) if gaps else 0.5
    sections = analysis.get("sections") or [{"start": 0.0, "end": duration, "energy": "mid"}]
    base = _base_beats(beat_len)

    queue = _ShotQueue(shots, seed)
    phrase_offset = random.Random(seed).randrange(len(PHRASE))
    slots: list[dict] = []
    still_count = 0
    for index, section in enumerate(sections):
        sec_start = slots[-1]["end"] if slots else 0.0
        sec_end = duration if index == len(sections) - 1 else float(section["end"])
        if sec_end - sec_start <= EPS:
            continue
        t, step = sec_start, 0
        while sec_end - t > EPS:
            lo = bisect.bisect_right(beats, t + EPS)             # first beat after t
            hi = bisect.bisect_left(beats, sec_end - EPS)        # first beat at or after the section end
            inner = beats[lo:hi]                                 # beats strictly inside (t, sec_end)

            def end_for(n_beats: int) -> float:
                return inner[n_beats - 1] if n_beats - 1 < len(inner) else sec_end

            def latest_beat_by(limit: float) -> float:
                ok = [b for b in inner if b - t <= limit + EPS]
                return ok[-1] if ok else (inner[0] if inner else sec_end)

            wanted = _phrase_beats(base.get(section["energy"], base["mid"]), phrase_offset + step, beat_len)
            end = end_for(wanted)
            if 0 < sec_end - end < COMFORT_SLOT:                 # don't leave a sliver behind
                if sec_end - t <= MAX_SLOT:
                    end = sec_end
                else:                                            # split the rest into two fair halves
                    end = min(inner, key=lambda b: abs(b - (t + sec_end) / 2))
            shot = queue.take(lambda s: _clip_fits(s, end - t))
            if shot is None:                                     # only clips, all shorter than the slot
                shot = queue.longest_clip()
                end = latest_beat_by(max(shot.get("duration", 0), 0))
            is_still = shot["kind"] == "still"
            slots.append({
                "start": t, "end": end, "file": shot["file"], "kind": shot["kind"],
                "transition_in": "feature" if step == 0 and slots else "cut",
                "move": STILL_MOVES[still_count % len(STILL_MOVES)] if is_still else "none",
                "section_energy": section["energy"],
            })
            still_count += is_still
            t, step = end, step + 1
    return {"duration": duration, "reused_shots": queue.reused, "slots": slots}


def slots_needed(analysis: dict) -> int:
    """How many slots the edit of this song will have: the target for shot curation."""
    stand_ins = [{"id": f"x{i}", "kind": "still", "file": f"x{i}", "duration": 0} for i in range(3)]
    return len(plan_edit(analysis, stand_ins)["slots"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Plan which shot plays when, with every cut on a beat.")
    ap.add_argument("beats_json", type=Path)
    ap.add_argument("shots_json", type=Path, nargs="?")
    ap.add_argument("edit_json", type=Path, nargs="?")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--count", action="store_true", help="only print how many slots the song needs")
    a = ap.parse_args()
    analysis_data = json.loads(a.beats_json.read_text(encoding="utf-8"))
    if a.count:
        print(f"{slots_needed(analysis_data)} slots needed: curate about this many shots to avoid repeats")
        sys.exit(0)
    if not a.shots_json or not a.edit_json:
        ap.error("shots_json and edit_json are required unless --count is given")
    edit = plan_edit(analysis_data, json.loads(a.shots_json.read_text(encoding="utf-8")), a.seed)
    a.edit_json.write_text(json.dumps(edit, indent=1), encoding="utf-8")
    shortest = min(s["end"] - s["start"] for s in edit["slots"])
    print(f"{len(edit['slots'])} slots over {edit['duration']}s (shortest {shortest:.2f}s); "
          f"shots reused: {edit['reused_shots']}")
