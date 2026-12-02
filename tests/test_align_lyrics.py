from align_lyrics import align, parse_lyrics


def words_at(t, text):
    """Transcript words, 0.4 s each, starting at t."""
    return [{"text": w, "start": round(t + i * 0.4, 3), "end": round(t + i * 0.4 + 0.4, 3)}
            for i, w in enumerate(text.split())]


def test_exact_match_is_sung():
    lines = parse_lyrics("hello darkness my friend\nI have come to talk again")
    r = align(lines, words_at(10.0, "hello darkness my friend") + words_at(15.0, "I have come to talk again"), 60)
    assert r["mode"] == "sung" and r["match_ratio"] == 1.0
    assert abs(r["lines"][0]["start"] - 10.0) < 0.3 and abs(r["lines"][1]["start"] - 15.0) < 0.3


def test_noisy_transcript_still_matches():
    lines = parse_lyrics("hello darkness my old friend")
    r = align(lines, words_at(10.0, "hello darkest my friend"), 60)
    assert r["lines"][0]["matched"]


def test_repeated_chorus_matches_in_order():
    lines = parse_lyrics("la la love\nverse one here\nla la love")
    w = words_at(5, "la la love") + words_at(10, "verse one here") + words_at(20, "la la love")
    starts = [l["start"] for l in align(lines, w, 60)["lines"]]
    assert abs(starts[0] - 5) < 0.3 and abs(starts[2] - 20) < 0.3


def test_unmatched_line_placed_between_neighbours():
    lines = parse_lyrics("first line here\nmumbled nonsense words\nthird line here")
    w = words_at(5, "first line here") + words_at(15, "third line here")
    r = align(lines, w, 60)
    assert not r["lines"][1]["matched"] and 5 < r["lines"][1]["start"] < 15


def test_poor_match_falls_back_to_even_over_sung_span():
    lines = parse_lyrics("one\ntwo\nthree\nfour")
    r = align(lines, words_at(30, "zzz") + words_at(90, "yyy"), 120)
    assert r["mode"] == "even"
    assert r["lines"][0]["start"] >= 30 and r["lines"][-1]["end"] <= 91


def test_no_transcript_even_uses_8_to_95_percent():
    r = align(parse_lyrics("one\ntwo"), [], 100)
    assert r["mode"] == "even" and r["lines"][0]["start"] >= 8 and r["lines"][-1]["end"] <= 95


def test_devanagari_matches():
    r = align(parse_lyrics("दिल का सफर"), words_at(7, "दिल का सफर"), 60)
    assert r["lines"][0]["matched"]


def test_lrc_is_provided_mode():
    r = align(parse_lyrics("[00:12.50]hello\n[00:16.00]world"), [], 60)
    assert r["mode"] == "provided" and r["lines"][0]["start"] == 12.5
    assert r["lines"][0]["end"] <= 16.0 and r["lines"][1]["end"] <= 60


def test_srt_is_provided_mode():
    srt = "1\n00:00:05,000 --> 00:00:08,500\nhello there\n\n2\n00:00:09,000 --> 00:00:12,000\nworld\n"
    r = align(parse_lyrics(srt), [], 60)
    assert r["mode"] == "provided"
    assert [(l["text"], l["start"], l["end"]) for l in r["lines"]] == [("hello there", 5.0, 8.5), ("world", 9.0, 12.0)]


def test_lines_never_overlap_and_tags_skipped():
    lines = parse_lyrics("[Chorus]\na b c\n\nd e f")
    assert [l["text"] for l in lines] == ["a b c", "d e f"] and lines[1]["section"] == 1
    r = align(lines, words_at(5, "a b c") + words_at(6, "d e f"), 60)
    assert r["lines"][0]["end"] <= r["lines"][1]["start"]


def test_every_line_has_minimum_display_and_stays_in_song():
    lines = parse_lyrics("\n".join(f"line number {i}" for i in range(6)))
    w = []
    for i in range(6):
        w += words_at(10 + i * 3, f"line number {i}")
    r = align(lines, w, 40)
    for a, b in zip(r["lines"], r["lines"][1:]):
        assert a["end"] <= b["start"]
    assert all(0 <= l["start"] < l["end"] <= 40 for l in r["lines"])
    assert all(l["end"] - l["start"] >= 1.2 for l in r["lines"])


def test_first_line_missed_by_transcript_goes_before_second():
    lines = parse_lyrics("totally missed opening\nsecond line here\nthird line here")
    w = words_at(20, "second line here") + words_at(25, "third line here")
    r = align(lines, w, 60)
    assert r["mode"] == "sung" and r["lines"][0]["start"] < 20 and r["lines"][0]["end"] <= 20


def test_empty_lyrics_gives_no_lines():
    r = align(parse_lyrics("\n\n"), words_at(5, "x"), 60)
    assert r["lines"] == []


def _sung(t, text, step=0.5):
    return [{"text": w, "start": t + k * step, "end": t + k * step + step - 0.05}
            for k, w in enumerate(text.split())]


A = ["red sky at morning", "sailor take warning"]
V1 = ["walking down the river road", "carrying a heavy load"]
V2 = ["silver moon above the town", "never let the lantern down"]


def _lines(*sections):
    return [{"text": t, "section": s} for s, sec in enumerate(sections) for t in sec]


def test_sections_sung_more_often_than_written_are_shown_each_time():
    lyrics = _lines(A, V1, V2)
    words = []
    for t0, sec in [(10, A), (20, V1), (30, A), (40, V1), (50, A)]:
        for k, line in enumerate(sec):
            words += _sung(t0 + k * 3, line)
    r = align(lyrics, words, 80.0)
    assert r["mode"] == "sung"
    shown = [(round(l["start"]), l["text"]) for l in r["lines"]]
    assert [t for t, _ in shown] == [10, 13, 20, 23, 30, 33, 40, 43, 50, 53]
    assert r["unsung"] == V2


def test_hallucinated_repeat_runs_are_ignored():
    lyrics = _lines(A)
    words = _sung(5, "blah blah blah blah blah") + _sung(10, A[0]) + _sung(13, A[1])
    r = align(lyrics, words, 30.0)
    assert [round(l["start"]) for l in r["lines"]] == [10, 13]


def test_repeated_chorus_text_is_not_padded_at_the_end():
    # the file writes the chorus out twice; only its first line is sung at the very end
    lyrics = _lines(A, V1, A)
    words = (_sung(10, A[0]) + _sung(13, A[1]) + _sung(20, V1[0]) + _sung(23, V1[1])
             + _sung(30, A[0]) + _sung(33, A[1]) + _sung(60, A[0]))
    r = align(lyrics, words, 70.0)
    assert [round(l["start"]) for l in r["lines"]] == [10, 13, 20, 23, 30, 33, 60]
