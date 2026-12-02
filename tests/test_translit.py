from translit import devanagari_to_roman, phonetic_key

from align_lyrics import align


def test_simple_words():
    assert devanagari_to_roman("लिखे") == "likhe"
    assert devanagari_to_roman("तुझे") == "tujhe"
    assert devanagari_to_roman("याद") == "yaad"


def test_final_schwa_is_dropped():
    assert devanagari_to_roman("खत") == "khat"
    assert devanagari_to_roman("दिल") == "dil"


def test_medial_schwa_is_dropped_between_vowels():
    assert devanagari_to_roman("नग़मा") == "nagmaa"
    assert devanagari_to_roman("ख़ुशबू") == "khushboo"


def test_nukta_and_anusvara():
    assert devanagari_to_roman("हज़ारों") == "hazaaron"
    assert devanagari_to_roman("कहीं") == "kaheen"


def test_precomposed_nukta_letters_match_combining_form():
    # U+095B is the single code point for ज़; U+091C U+093C is the two-part form
    assert devanagari_to_roman("ज़") == devanagari_to_roman("ज़")


def test_latin_passes_through():
    assert devanagari_to_roman("Likhe Jo Khat") == "Likhe Jo Khat"


def test_spelling_variants_share_a_key():
    pairs = [("Hazaroon", "Hazaaron"), ("Woh", "Wo"), ("sawera", "savera"),
             ("phool", "fool"), ("nazaare", "najare")]
    for a, b in pairs:
        assert phonetic_key(a) == phonetic_key(b), (a, b)


def test_devanagari_and_roman_meet_in_the_middle():
    for dev, rom in [("लिखे", "Likhe"), ("ख़त", "Khat"), ("तुझे", "Tujhe"),
                     ("हज़ारों", "Hazaroon"), ("नज़ारे", "Nazaare"), ("सितारे", "Sitaare")]:
        assert phonetic_key(dev) == phonetic_key(rom), (dev, rom)


def _words(t, text, step=0.4):
    out = []
    for w in text.split():
        out.append({"text": w, "start": t, "end": t + step - 0.05})
        t += step
    return out


def test_roman_lyrics_align_to_devanagari_transcript():
    lyrics = [{"text": "Likhe Jo Khat Tujhe", "section": 0},
              {"text": "Woh teri yaad mein", "section": 0},
              {"text": "Hazaroon rang ke", "section": 0},
              {"text": "Nazaare ban gaye", "section": 0}]
    words = (_words(20.0, "लिखे जो ख़त तुझे") + _words(25.0, "वो तेरी याद में")
             + _words(30.0, "हज़ारों रंग के") + _words(35.0, "नज़ारे बन गए"))
    result = align(lyrics, words, 200.0)
    assert result["mode"] == "sung"
    assert result["match_ratio"] == 1.0
    starts = [l["start"] for l in result["lines"]]
    assert [round(s) for s in starts] == [20, 25, 30, 35]


def test_align_cli_runs_outside_the_scripts_folder(tmp_path):
    import json
    import subprocess
    import sys
    from pathlib import Path
    script = Path(__file__).resolve().parent.parent / "scripts" / "align_lyrics.py"
    (tmp_path / "l.txt").write_text("Likhe Jo Khat Tujhe\n", encoding="utf-8")
    (tmp_path / "t.json").write_text(json.dumps(_words(5.0, "लिखे जो ख़त तुझे"), ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "o.json"
    subprocess.run([sys.executable, "-P", str(script), str(tmp_path / "l.txt"), str(tmp_path / "t.json"),
                    "60", str(out)], check=True, cwd=tmp_path)
    assert json.loads(out.read_text(encoding="utf-8"))["mode"] == "sung"
