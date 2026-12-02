import json
import shutil
import subprocess

import pytest

from build_composition import build, load_all_looks, load_look
from cut_shots import GRADES, cut_shots

LYRICS = [
    {"text": "First line of the song", "section": 0, "start": 2.0, "end": 5.0, "matched": True},
    {"text": "A much longer second line that should wrap onto two balanced lines", "section": 0,
     "start": 6.0, "end": 9.5, "matched": True},
    {"text": "Third line", "section": 1, "start": 12.4, "end": 15.0, "matched": True},
    {"text": "Last line", "section": 1, "start": 15.5, "end": 18.0, "matched": False},
]


def _make_project(root, four_scene_video, lyrics):
    for d in ("source", "shots", "analysis", "hyperframes", "output"):
        (root / d).mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=20",
                    str(root / "song.wav")], check=True)
    shots = cut_shots(four_scene_video, [
        {"id": "a", "start": 0.3, "end": 2.8, "kind": "clip", "crop": None},
        {"id": "b", "start": 6.3, "end": 8.8, "kind": "clip", "crop": None},
        {"id": "c", "start": 9.3, "end": 11.8, "kind": "clip", "crop": None},
        {"id": "d", "start": 1.0, "end": 1.0, "kind": "still", "crop": None},
        {"id": "e", "start": 7.0, "end": 7.0, "kind": "still", "crop": [0.2, 0.2, 0.5, 0.5]},
        {"id": "f", "start": 10.0, "end": 10.0, "kind": "still", "crop": None},
    ], root / "shots", "none")
    by = {s["id"]: s for s in shots}
    plan = [("d", 0.0, 4.0, "cut", "push-in"), ("a", 4.0, 6.5, "cut", "none"),
            ("e", 6.5, 10.5, "feature", "drift-left"), ("b", 10.5, 13.0, "cut", "none"),
            ("f", 13.0, 17.5, "cut", "pull-out"), ("c", 17.5, 20.0, "cut", "none")]
    slots = [{"start": s, "end": e, "file": by[i]["file"], "kind": by[i]["kind"], "transition_in": t,
              "move": m, "section_energy": "mid"} for i, s, e, t, m in plan]
    beats = [round(i * 0.5, 3) for i in range(40)]
    (root / "analysis" / "edit.json").write_text(
        json.dumps({"duration": 20.0, "reused_shots": False, "slots": slots}), encoding="utf-8")
    (root / "analysis" / "beats.json").write_text(json.dumps(
        {"duration": 20.0, "tempo": 120.0, "beats": beats,
         "sections": [{"start": 0.0, "end": 20.0, "energy": "mid"}]}), encoding="utf-8")
    (root / "analysis" / "lyrics-timing.json").write_text(
        json.dumps({"mode": "sung", "match_ratio": 0.75, "lines": lyrics}, ensure_ascii=False), encoding="utf-8")
    return root


@pytest.fixture
def fixture_project(tmp_path, four_scene_video):
    return _make_project(tmp_path / "proj", four_scene_video, LYRICS)


@pytest.fixture
def fixture_project_with_line(tmp_path, four_scene_video):
    def make(text):
        lyrics = [dict(LYRICS[0], text=text)] + LYRICS[1:]
        return _make_project(tmp_path / "proj_line", four_scene_video, lyrics)
    return make


@pytest.fixture
def look():
    return load_look("warm-film")


def test_build_emits_one_media_element_per_slot(fixture_project, look):
    [html] = build(fixture_project, look, "Title", "Artist", fixture_project / "song.wav")
    assert html == fixture_project / "hyperframes" / "index.html"
    doc = html.read_text(encoding="utf-8")
    assert doc.count('data-role="shot"') == 6
    assert doc.count("<video") == 3 and doc.count("<img") == 3
    assert doc.count("<audio") == 1 and "Math.random" not in doc and "Date.now" not in doc


def test_media_is_copied_next_to_the_composition(fixture_project, look):
    build(fixture_project, look, "Title", "Artist", fixture_project / "song.wav")
    hf = fixture_project / "hyperframes"
    assert (hf / "media" / "song.wav").exists()
    assert (hf / "media" / "shots" / "clips" / "a_1.mp4").exists()
    assert (hf / "media" / "shots" / "stills" / "d_1.jpg").exists()


def test_all_lyric_lines_present_with_timing(fixture_project, look):
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert doc.count('data-role="lyric"') == 4 and 'data-start="12.4"' in doc


def test_title_and_artist_appear(fixture_project, look):
    [html] = build(fixture_project, look, "Midnight Train", "The Artist", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert "Midnight Train" in doc and "The Artist" in doc
    assert 'id="title-card"' in doc and 'id="end-card"' in doc


def test_devanagari_uses_covering_font(fixture_project, look):
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav", script_hint="devanagari")
    assert "Noto Sans Devanagari" in html.read_text(encoding="utf-8")


def test_arabic_is_right_to_left(fixture_project, look):
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav", script_hint="arabic")
    doc = html.read_text(encoding="utf-8")
    assert 'dir="rtl"' in doc and "Noto Naskh Arabic" in doc


def test_unknown_script_hint_raises(fixture_project, look):
    with pytest.raises(ValueError):
        build(fixture_project, look, "T", "A", fixture_project / "song.wav", script_hint="klingon")


def test_text_is_html_escaped(fixture_project_with_line, look):
    project = fixture_project_with_line("<b>hi</b> & bye")
    [html] = build(project, look, "T", "A", project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert "&lt;b&gt;hi&lt;/b&gt; &amp; bye" in doc and "<b>hi</b>" not in doc


def test_no_lyrics_still_builds(fixture_project, look):
    (fixture_project / "analysis" / "lyrics-timing.json").write_text(
        json.dumps({"mode": "even", "match_ratio": 0.0, "lines": []}), encoding="utf-8")
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav")
    assert html.read_text(encoding="utf-8").count('data-role="lyric"') == 0


def test_looks_are_valid_and_distinct():
    looks = load_all_looks()
    assert len(looks) == 4
    assert len({l["lyric_style"] for l in looks}) == 4
    assert len({l["feature_transition"] for l in looks}) == 4
    assert all(l["grade"] in GRADES for l in looks)
    assert all(l["lyric_size"] >= 64 for l in looks)


@pytest.mark.slow
@pytest.mark.parametrize("name", ["warm-film", "cool-night", "mono-contrast", "vivid-pop"])
def test_generated_project_lints_clean(fixture_project, name):
    build(fixture_project, load_look(name), "T", "A", fixture_project / "song.wav")
    npx = shutil.which("npx")
    out = subprocess.run([npx, "hyperframes", "lint", str(fixture_project / "hyperframes"), "--json"],
                         capture_output=True, text=True, encoding="utf-8")
    report = json.loads(out.stdout[out.stdout.index("{"):])
    assert report.get("errorCount", len(report.get("errors", []))) == 0, out.stdout


def _attr(doc, element_id, attr):
    import re
    tag = re.search(r'<div id="%s"[^>]*>' % element_id, doc).group(0)
    return float(re.search(r'%s="([0-9.]+)"' % attr, tag).group(1))


def test_cards_do_not_overlap_lyrics(fixture_project, look):
    # first lyric starts at 2.0 s and the last ends at 18.0 s in a 20 s song
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert _attr(doc, "title-card", "data-duration") == 2.0
    assert _attr(doc, "end-card", "data-start") == 18.0
    assert _attr(doc, "end-card", "data-duration") == 2.0


def test_cards_use_four_seconds_when_lyrics_leave_room(fixture_project, look):
    lines = [{"text": "Only line", "section": 0, "start": 8.0, "end": 11.0, "matched": True}]
    (fixture_project / "analysis" / "lyrics-timing.json").write_text(
        json.dumps({"mode": "sung", "match_ratio": 1.0, "lines": lines}), encoding="utf-8")
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert _attr(doc, "title-card", "data-duration") == 4.0
    assert _attr(doc, "end-card", "data-start") == 16.0


def test_long_lines_get_the_smaller_size(fixture_project, look):
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    import re
    long_tag = re.search(r'<div id="ly1"[^>]*>', doc).group(0)
    short_tag = re.search(r'<div id="ly0"[^>]*>', doc).group(0)
    assert 'style="font-size:64px"' in long_tag and "font-size" not in short_tag


def test_non_latin_text_is_not_letter_spaced(fixture_project, look):
    # wide tracking pulls Devanagari and Arabic letters apart
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav", script_hint="devanagari")
    assert "0.32em" not in html.read_text(encoding="utf-8")
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav")
    assert "0.32em" in html.read_text(encoding="utf-8")


def _data(doc):
    import re
    return json.loads(re.search(r"const DATA = (\{.*?\});\n", doc).group(1))


def _with_bands(project):
    from extract_bands import extract
    (project / "analysis" / "bands.json").write_text(
        json.dumps(extract(project / "song.wav", fps=30, bands=32)), encoding="utf-8")
    return project


def test_waveform_is_embedded_when_bands_exist(fixture_project, look):
    [html] = build(_with_bands(fixture_project), look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert '<canvas id="wave"' in doc
    wave = _data(doc)["wave"]
    assert wave["bands"] == 32 and wave["fps"] == 30
    assert len(wave["levels"]) == wave["frames"] * 32
    assert wave["color"] == look["palette"]["accent"]


def test_waveform_listens_for_runtime_seeks(fixture_project, look):
    # parallel render workers start mid-song; the canvas must redraw from the seek time
    [html] = build(_with_bands(fixture_project), look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert 'addEventListener("hf-seek"' in doc


def test_waveform_sits_in_the_letterbox_bar_when_there_is_one(fixture_project):
    [html] = build(_with_bands(fixture_project), load_look("warm-film"), "T", "A", fixture_project / "song.wav")
    assert 'class="wave in-bar"' in html.read_text(encoding="utf-8")
    [html] = build(fixture_project, load_look("cool-night"), "T", "A", fixture_project / "song.wav")
    assert 'class="wave corner"' in html.read_text(encoding="utf-8")


def test_waveform_can_be_turned_off(fixture_project, look):
    [html] = build(_with_bands(fixture_project), look, "T", "A", fixture_project / "song.wav", waveform="none")
    doc = html.read_text(encoding="utf-8")
    assert '<canvas id="wave"' not in doc and _data(doc)["wave"] is None


def test_no_bands_file_means_no_waveform(fixture_project, look):
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert '<canvas id="wave"' not in doc and _data(doc)["wave"] is None


def test_waveform_uses_no_capture_gate_css(fixture_project, look):
    import re
    [html] = build(_with_bands(fixture_project), look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    rule = re.search(r"\.wave \{[^}]*\}", doc).group(0)
    assert "filter" not in rule and "blend" not in rule


FACTS = [{"kicker": "The film", "text": "Kanyadaan (1968)", "source": "https://example.org/a"},
         {"kicker": "The voice", "text": "Sung by <Rafi> & co", "source": "https://example.org/b"},
         {"kicker": "The music", "text": "Shankar-Jaikishan", "source": "https://example.org/c"}]


def _with_facts(project, facts=FACTS):
    (project / "facts.json").write_text(json.dumps(facts), encoding="utf-8")
    return project


def test_facts_are_shown_one_at_a_time_between_the_cards(fixture_project, look):
    [html] = build(_with_facts(fixture_project), look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    d = _data(doc)
    spans = [(f["start"], f["start"] + f["dur"]) for f in d["facts"]]
    assert len(spans) == 2       # a 20 s song only has room for two; the third is dropped
    assert all(a[1] <= b[0] for a, b in zip(spans, spans[1:]))
    assert spans[0][0] >= d["titleDur"] and spans[-1][1] <= d["endStart"]
    assert doc.count('data-role="fact"') == 2


def test_fact_text_is_escaped(fixture_project, look):
    [html] = build(_with_facts(fixture_project), look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert "Sung by &lt;Rafi&gt; &amp; co" in doc and "<Rafi>" not in doc


def test_facts_sit_in_the_top_bar_or_corner(fixture_project):
    [html] = build(_with_facts(fixture_project), load_look("warm-film"), "T", "A", fixture_project / "song.wav")
    assert 'class="clip fact in-bar"' in html.read_text(encoding="utf-8")
    [html] = build(fixture_project, load_look("cool-night"), "T", "A", fixture_project / "song.wav")
    assert 'class="clip fact corner"' in html.read_text(encoding="utf-8")


def test_no_facts_file_means_no_facts(fixture_project, look):
    [html] = build(fixture_project, look, "T", "A", fixture_project / "song.wav")
    doc = html.read_text(encoding="utf-8")
    assert 'data-role="fact"' not in doc and _data(doc)["facts"] == []


def test_facts_that_do_not_fit_are_dropped_not_crammed(fixture_project, look):
    many = [dict(FACTS[0], text=f"fact {i}") for i in range(20)]
    [html] = build(_with_facts(fixture_project, many), look, "T", "A", fixture_project / "song.wav")
    d = _data(html.read_text(encoding="utf-8"))
    assert 1 <= len(d["facts"]) < 20
    gaps = [b["start"] - (a["start"] + a["dur"]) for a, b in zip(d["facts"], d["facts"][1:])]
    assert all(g >= 4.0 for g in gaps)


def test_no_lyric_is_on_screen_under_the_title_or_end_card(tmp_path, four_scene_video, look):
    # last line runs to the end of the song, which forces the end card to overlap it
    lyrics = [dict(LYRICS[0], start=1.0, end=5.0), dict(LYRICS[3], start=16.0, end=20.0)]
    project = _make_project(tmp_path / "late", four_scene_video, lyrics)
    [html] = build(project, look, "T", "A", project / "song.wav")
    d = _data(html.read_text(encoding="utf-8"))
    for l in d["lyrics"]:
        assert l["start"] >= d["titleDur"] - 1e-6
        assert l["start"] + l["dur"] <= d["endStart"] + 1e-6
